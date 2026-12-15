"""Moteur IA local ultra-léger : llama.cpp (« llama-server ») lancé en tâche de fond.

- Aucun service à installer : un seul binaire + un fichier modèle .gguf.
- Écoute uniquement sur 127.0.0.1, port libre choisi au hasard.
- Pensé pour 4 Go de RAM : contexte réduit, une seule « voie » (-np 1), mmap.
"""
import atexit
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request

from . import system

ROOT = system.app_dir()
HOME = system.DATA
CTX = int(os.environ.get("NDREN_CTX", "3072"))      # petit contexte = peu de RAM
LOG = os.path.join(tempfile.gettempdir(), "ndren-llama.log")
_JOBS = []   # garde ouverts les « jobs » Windows (sinon le lien parent-enfant saute)
PREFERRED = ("qwen3", "qwen2.5", "ministral", "llama", "gemma")

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # jamais de proxy en local


def _exe():
    return "llama-server.exe" if os.name == "nt" else "llama-server"


def find_binary():
    env = os.environ.get("NDREN_LLAMA_SERVER")
    if env and os.path.isfile(env):
        return env
    for d in (os.path.join(ROOT, "bin"), os.path.join(HOME, "bin")):
        p = os.path.join(d, _exe())
        if os.path.isfile(p):
            return p
    return shutil.which("llama-server")


def model_dirs():
    return [os.path.join(ROOT, "models"), os.path.join(HOME, "models")]


def find_model(wanted=None):
    """Chemin d'un .gguf : celui demandé, sinon le plus adapté trouvé dans models/."""
    if wanted:
        if os.path.isfile(wanted):
            return wanted
        for d in model_dirs():
            p = os.path.join(d, wanted)
            if os.path.isfile(p):
                return p
    found = []
    for d in model_dirs():
        if os.path.isdir(d):
            found += [os.path.join(d, f) for f in os.listdir(d) if f.lower().endswith(".gguf")]
    if not found:
        return None

    def rank(p):
        n = os.path.basename(p).lower()
        pref = next((i for i, k in enumerate(PREFERRED) if k in n), len(PREFERRED))
        return (pref, os.path.getsize(p))   # à préférence égale : le plus petit (RAM)
    return sorted(found, key=rank)[0]


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _tail_log(n=300):
    try:
        with open(LOG, encoding="utf-8", errors="ignore") as f:
            return f.read()[-n:].strip()
    except OSError:
        return ""


def _die_with_parent():
    """Linux : le serveur IA meurt si l'application se ferme (même brutalement)."""
    try:
        import ctypes
        ctypes.CDLL("libc.so.6").prctl(1, 15)   # PR_SET_PDEATHSIG, SIGTERM
    except Exception:
        pass


def _bind_to_parent(proc):
    """Windows : « job » qui tue le serveur IA quand l'application se ferme (libère la RAM)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateJobObjectW.restype = wintypes.HANDLE
        k32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
        k32.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD)
        k32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)

        class Basic(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                        ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                        ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                        ("SchedulingClass", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in (
                "ReadOps", "WriteOps", "OtherOps", "ReadBytes", "WriteBytes", "OtherBytes")]

        class Ext(ctypes.Structure):
            _fields_ = [("Basic", Basic), ("Io", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                        ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                        ("PeakJobMemoryUsed", ctypes.c_size_t)]

        job = k32.CreateJobObjectW(None, None)
        info = Ext()
        info.Basic.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        k32.AssignProcessToJobObject(job, int(proc._handle))
        _JOBS.append(job)
    except Exception:
        pass            # au pire, atexit s'en charge dans le cas normal


class Server:
    """Démarre et surveille un llama-server local."""

    # Si une option n'existe pas dans la version installée, on réessaie avec moins d'options.
    # --cache-ram 0 : sans cela le cache de prompts peut grossir jusqu'à 8 Go ! --offline : zéro réseau.
    ARG_SETS = (["--reasoning-budget", "0", "--no-webui", "--cache-ram", "0", "--offline"],
                ["--no-webui"], [])

    def __init__(self, binary, model_path):
        self.binary, self.model_path = binary, model_path
        self.proc, self.port = None, None
        self.state, self.error = "idle", ""      # idle | loading | ready | failed
        self._lock = threading.Lock()
        atexit.register(self.stop)

    # ------------------------------------------------------------ cycle de vie
    def start_async(self):
        with self._lock:
            if self.state != "idle":
                return
            self.state = "loading"
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        for extra in self.ARG_SETS:
            if self._launch(extra):
                self.state = "ready"
                proc = self.proc
                # Ce thread reste en vie tant que le serveur tourne : sous Linux, PDEATHSIG
                # lie la vie du processus à celle du thread qui l'a lancé.
                proc.wait()
                if self.proc is proc:            # arrêt inattendu (et non stop())
                    self.state, self.error = "failed", _tail_log() or "le serveur IA s'est arrêté"
                else:
                    self.state = "idle"
                return
        self.state = "failed"
        self.error = self.error or _tail_log() or "le serveur n'a pas démarré"

    def _launch(self, extra, timeout=240):
        self.port = _free_port()
        cmd = [self.binary, "-m", self.model_path, "--host", "127.0.0.1",
               "--port", str(self.port), "-c", str(CTX), "-np", "1", "--jinja"] + extra
        try:
            with open(LOG, "w", encoding="utf-8") as log:
                self.proc = subprocess.Popen(cmd, stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                                             creationflags=system.NO_WINDOW,
                                             cwd=os.path.dirname(self.binary) or None,
                                             preexec_fn=_die_with_parent if os.name != "nt" else None)
            _bind_to_parent(self.proc)
        except OSError as e:
            self.error = str(e)
            return False
        t0 = time.time()
        while time.time() - t0 < timeout:
            if self.proc.poll() is not None:        # a planté (option inconnue, modèle illisible…)
                self.error = _tail_log()
                return False
            try:
                with _OPENER.open(f"http://127.0.0.1:{self.port}/health", timeout=2) as r:
                    if r.status == 200:
                        return True
            except Exception:
                pass
            time.sleep(0.4)
        self.stop()
        self.error = "délai dépassé au chargement du modèle"
        return False

    def ensure(self, wait=120):
        """Lance si besoin puis attend que le modèle soit prêt. Retourne l'état."""
        self.start_async()
        t0 = time.time()
        while self.state == "loading" and time.time() - t0 < wait:
            time.sleep(0.2)
        return self.state

    def stop(self):
        p, self.proc = self.proc, None
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(3)
            except Exception:
                p.kill()

    # ------------------------------------------------------------------- appel
    def chat(self, payload, timeout=180):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/v1/chat/completions", method="POST",
            data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        with _OPENER.open(req, timeout=timeout) as r:
            return json.loads(r.read().decode())

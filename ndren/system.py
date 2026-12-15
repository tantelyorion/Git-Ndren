"""Intégration système : chemins (installé ou non), réglages, instance unique, sélecteur de dossier."""
import json
import os
import shutil
import socket
import subprocess
import sys

FROZEN = getattr(sys, "frozen", False)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
DATA = os.path.join(os.path.expanduser("~"), ".ndren")


def app_dir():
    """Dossier de l'application : à côté du .exe une fois installé, racine du projet sinon."""
    if FROZEN:
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_git():
    """Git embarqué (MinGit) d'abord, sinon celui du système."""
    exe = "git.exe" if os.name == "nt" else "git"
    for sub in (("git", "cmd"), ("git", "bin")):
        p = os.path.join(app_dir(), *sub, exe)
        if os.path.isfile(p):
            return p
    return shutil.which("git") or "git"


# ------------------------------------------------------------------ réglages
def _settings_path():
    return os.path.join(DATA, "settings.json")


def load_settings():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(**kw):
    s = load_settings()
    s.update(kw)
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(_settings_path(), "w", encoding="utf-8") as f:
            json.dump(s, f, ensure_ascii=False)
    except OSError:
        pass


# ----------------------------------------------------------- instance unique
_LOCK = None


def single_instance(port=47213):
    """True si on est la 1re instance. Évite deux modèles IA en mémoire (4 Go !)."""
    global _LOCK
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
    except OSError:
        s.close()
        return False
    _LOCK = s
    return True


def publish_url(url):
    try:
        os.makedirs(DATA, exist_ok=True)
        with open(os.path.join(DATA, "url.txt"), "w") as f:
            f.write(url)
    except OSError:
        pass


def running_url():
    try:
        with open(os.path.join(DATA, "url.txt")) as f:
            return f.read().strip()
    except OSError:
        return ""


# --------------------------------------------------------- sélecteur de dossier
def pick_dialog(outfile):
    """Appelé par `run.py --pick <fichier>` : ouvre la fenêtre native et écrit le choix."""
    path = ""
    try:
        import tkinter
        from tkinter import filedialog
        root = tkinter.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        path = filedialog.askdirectory(title="Choisissez le dossier de votre projet",
                                       mustexist=False) or ""
        root.destroy()
    except Exception:
        pass
    with open(outfile, "w", encoding="utf-8") as f:
        f.write(path)


def pick_folder():
    """Ouvre le sélecteur dans un processus séparé (fiable sous Windows). '' si annulé/indisponible."""
    import tempfile
    out = os.path.join(tempfile.gettempdir(), f"ndren-pick-{os.getpid()}.txt")
    cmd = [sys.executable, "--pick", out] if FROZEN else \
        [sys.executable, os.path.join(app_dir(), "run.py"), "--pick", out]
    try:
        subprocess.run(cmd, timeout=600, creationflags=NO_WINDOW)
        with open(out, encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


def default_workspace():
    """Dossier-bac-à-sable sûr quand aucun projet n'est choisi (jamais le dossier personnel)."""
    p = os.path.join(os.path.expanduser("~"), "Documents", "Mon-Projet-Ndren")
    os.makedirs(p, exist_ok=True)
    return p

"""Serveur local de Git Ndren : sert l'interface et expose une petite API JSON.

Sécurité : écoute uniquement sur 127.0.0.1, exige un jeton secret (anti-CSRF)
et vérifie l'en-tête Host.
"""
import json
import os
import secrets
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import agent as agent_mod
from . import __author__, __version__, gitops, system

WEB = os.path.join(os.path.dirname(__file__), "web")
TOKEN = secrets.token_urlsafe(24)
LOCK = threading.Lock()
STATIC = {"/logo.png": "logo.png", "/favicon.png": "favicon.png"}   # liste blanche, rien d'autre


class App:
    def __init__(self, repo):
        self.repo = os.path.abspath(repo)
        self.mode = "simple"
        self.agent = agent_mod.Agent(os.environ.get("NDREN_MODEL"))

    def state(self):
        info = {"repo": self.repo, "mode": self.mode, "engine": self.agent.engine,
                "model": self.agent.model, "version": __version__, "author": __author__, "is_repo": gitops.is_repo(self.repo)}
        if info["is_repo"]:
            info.update(branch=gitops.current_branch(self.repo),
                        files=gitops.changes(self.repo),
                        history=gitops.history(self.repo, 30).get("items", []))
        return info


def make_handler(app):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype if ctype.startswith("image/") else ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def _guard(self):
            host = (self.headers.get("Host") or "").split(":")[0]
            return host in ("127.0.0.1", "localhost")

        def do_GET(self):
            if not self._guard():
                return self._send(403, {"error": "forbidden"})
            if self.path in ("/", "/index.html"):
                with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
                    html = f.read().replace("__TOKEN__", TOKEN)
                return self._send(200, html.encode(), "text/html")
            if self.path in STATIC:
                with open(os.path.join(WEB, STATIC[self.path]), "rb") as f:
                    return self._send(200, f.read(), "image/png")
            if self.path == "/api/state":
                if self.headers.get("X-Ndren-Token") != TOKEN:
                    return self._send(403, {"error": "token"})
                with LOCK:
                    return self._send(200, app.state())
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if not self._guard() or self.headers.get("X-Ndren-Token") != TOKEN:
                return self._send(403, {"error": "forbidden"})
            try:
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                return self._send(400, {"error": "bad json"})
            with LOCK:
                try:
                    return self._send(200, self.route(body))
                except gitops.GitError as e:
                    return self._send(200, {"reply": str(e), "actions": [], "pending": []})

        def route(self, body):
            if self.path == "/api/chat":
                app.mode = body.get("mode", app.mode)
                if not str(body.get("text", "")).strip():
                    return {"reply": "", "actions": [], "pending": []}
                return app.agent.handle(app.repo, str(body.get("text", ""))[:2000],
                                        app.mode, body.get("history") or [])
            if self.path == "/api/confirm":
                return app.agent.confirm(str(body.get("id")), bool(body.get("approve")), app.mode)
            if self.path == "/api/repo":
                path = os.path.abspath(os.path.expanduser(str(body.get("path", ""))))
                if not os.path.isdir(path):
                    return {"ok": False, "message": "Ce dossier n'existe pas."}
                app.repo = path
                system.save_settings(last_repo=path)
                return {"ok": True, "message": "Dossier ouvert."}
            if self.path == "/api/pick":
                path = system.pick_folder()
                if not path:
                    return {"ok": False, "message": ""}
                os.makedirs(path, exist_ok=True)
                app.repo = os.path.abspath(path)
                system.save_settings(last_repo=app.repo)
                return {"ok": True, "message": "Dossier ouvert."}
            return {"error": "not found"}

    return H


def serve(repo, port=0):
    app = App(repo)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    return httpd, app

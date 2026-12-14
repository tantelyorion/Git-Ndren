"""Agent Ndren : traduit une phrase en actions Git sûres.

Moteur 1 : modèle local via Ollama (appel d'outils).
Moteur 2 : règles hors-ligne, pour que l'app marche même sans modèle.
"""
import json
import re
import unicodedata
import urllib.error
import urllib.request
import uuid

from . import gitops

OLLAMA = "http://127.0.0.1:11434"
PREFERRED = ("qwen2.5", "qwen3", "llama3.1", "llama3.2", "mistral", "gemma")


def _norm(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def _http(path, payload=None, timeout=120):
    req = urllib.request.Request(
        OLLAMA + path, method="POST" if payload else "GET",
        data=json.dumps(payload).encode() if payload else None,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode())


def list_models():
    try:
        return [m["name"] for m in _http("/api/tags", timeout=2).get("models", [])]
    except Exception:
        return []


def pick_model(wanted=None):
    models = list_models()
    if wanted and wanted in models:
        return wanted
    for p in PREFERRED:
        for m in models:
            if m.startswith(p):
                return m
    return models[0] if models else None


SYSTEM = """Tu es Ndren, un assistant Git pour des personnes qui n'ont jamais utilisé Git.
- Réponds en français, en phrases courtes, sans jargon (dis « sauvegarde » plutôt que « commit »).
- Pour agir, appelle UNIQUEMENT les outils fournis. N'invente jamais un résultat.
- Si la demande est ambiguë ou risquée, pose une seule question courte.
- Pour sauvegarder, écris un message clair en français décrivant les changements.
- Si une action demande confirmation, explique en une phrase ce qu'elle fait et ce qui sera conservé.
{mode}
État actuel du projet : branche « {branch} », {n} fichier(s) non sauvegardé(s)."""

MODE_LEARN = "- Mode apprentissage : après chaque action, explique en une phrase le concept Git derrière (ex. : une branche est une copie parallèle)."
MODE_SIMPLE = "- Mode simple : sois bref, n'explique que si c'est nécessaire à la décision."


class Agent:
    def __init__(self, model=None):
        self.model = pick_model(model)
        self.pending = {}  # id -> (repo, tool, args)

    @property
    def engine(self):
        return "ollama" if self.model else "offline"

    # ------------------------------------------------------------ exécution
    def _execute(self, repo, tool, args, mode):
        res = gitops.run_tool(repo, tool, args)
        action = {"tool": tool, "ok": res["ok"], "message": res["message"]}
        if mode == "learn" and res["ok"]:
            action["git"] = gitops.TOOLS[tool]["cmd"]
        return action, res

    def _call(self, repo, tool, args, mode, actions, pending):
        spec = gitops.TOOLS.get(tool)
        if not spec:
            return {"ok": False, "message": f"Outil inconnu : {tool}"}
        if spec["danger"]:
            pid = uuid.uuid4().hex[:8]
            self.pending[pid] = (repo, tool, args or {})
            pending.append({"id": pid, "tool": tool, "args": args or {}, "explain": spec["desc"]})
            return {"ok": True, "message": "En attente de confirmation de l'utilisateur."}
        action, res = self._execute(repo, tool, args, mode)
        actions.append(action)
        return res

    def confirm(self, pid, approve, mode="simple"):
        item = self.pending.pop(pid, None)
        if not item:
            return {"reply": "Cette action a expiré.", "actions": []}
        if not approve:
            return {"reply": "D'accord, je n'ai rien changé.", "actions": []}
        repo, tool, args = item
        action, _ = self._execute(repo, tool, args, mode)
        return {"reply": "Fait." if action["ok"] else "Je n'ai pas pu terminer.", "actions": [action]}

    # --------------------------------------------------------------- dialogue
    def handle(self, repo, text, mode="simple", history=None):
        actions, pending = [], []
        if self.model:
            try:
                reply = self._ollama(repo, text, mode, history or [], actions, pending)
                return {"reply": reply, "actions": actions, "pending": pending, "engine": "ollama"}
            except Exception as e:  # modèle absent, sans outils, hors-ligne…
                actions.clear(); pending.clear()
                note = f"(Le modèle local n'a pas répondu : {str(e)[:80]}. J'utilise le mode simple.)\n"
        else:
            note = ""
        reply = self._offline(repo, text, mode, actions, pending)
        return {"reply": note + reply, "actions": actions, "pending": pending, "engine": "offline"}

    def _ollama(self, repo, text, mode, history, actions, pending):
        files = gitops.changes(repo) if gitops.is_repo(repo) else []
        system = SYSTEM.format(mode=MODE_LEARN if mode == "learn" else MODE_SIMPLE,
                               branch=gitops.current_branch(repo) if gitops.is_repo(repo) else "aucun dépôt",
                               n=len(files))
        msgs = [{"role": "system", "content": system}]
        msgs += [{"role": m["role"], "content": m["content"]} for m in history[-10:]
                 if m.get("role") in ("user", "assistant") and m.get("content")]
        msgs.append({"role": "user", "content": text})
        for _ in range(5):
            resp = _http("/api/chat", {"model": self.model, "messages": msgs,
                                       "tools": gitops.schemas(), "stream": False,
                                       "options": {"temperature": 0.2}})
            msg = resp["message"]
            msgs.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                return (msg.get("content") or "").strip() or self._summary(actions, pending)
            for c in calls:
                fn = c["function"]
                args = fn.get("arguments") or {}
                if isinstance(args, str):
                    args = json.loads(args or "{}")
                res = self._call(repo, fn["name"], args, mode, actions, pending)
                msgs.append({"role": "tool", "content": json.dumps(res, ensure_ascii=False)})
        return self._summary(actions, pending)

    @staticmethod
    def _summary(actions, pending):
        parts = [a["message"] for a in actions]
        if pending:
            parts.append("Cette action demande votre confirmation avant que je la fasse.")
        return "\n".join(parts) or "C'est fait."

    # ------------------------------------------------------- moteur hors-ligne
    def _plan(self, text):
        t = _norm(text)
        quoted = re.search(r"[\"«'“](.+?)[\"»'”]", text)
        q = quoted.group(1).strip() if quoted else None
        m = re.search(r"\b(?=[0-9a-f]*\d)([0-9a-f]{7,40})\b", t)
        if re.search(r"annul\w*\s+(la\s+|ma\s+)?derniere\s+sauvegarde|defaire\s+la\s+derniere", t):
            return "undo_last_save", {}
        if re.search(r"(abandonn|jette|supprim|annul|efface)\w*\s+(mes\s+|les\s+|toutes\s+)?(modif|changement)", t):
            return "discard_changes", {}
        if re.search(r"(recuper|retrouv)\w*.*(modif|changement)", t):
            return "recover_discarded", {}
        if m and re.search(r"revien|retourn|restaur|revenir", t):
            return "restore_version", {"commit": m.group(1)}
        m2 = re.search(r"(?:fusionn|integr|merge)\w*\s+(?:la\s+branche\s+|l'?experience\s+)?([\w\-/.]+)", t)
        if m2:
            return "merge_branch", {"name": q or m2.group(1)}
        m3 = re.search(r"(?:va\s+sur|passe\s+sur|bascule\s+sur|retourne\s+sur|change\s+de\s+branche\s+pour)\s+(?:la\s+branche\s+)?([\w\-/.]+)", t)
        if m3:
            return "switch_branch", {"name": q or m3.group(1)}
        if re.search(r"nouvelle\s+idee|experiment|tester|essayer|nouvelle\s+branche|sans\s+(rien\s+)?casser", t):
            name = q
            if not name:
                mm = re.search(r"(?:appel\w+|nomm\w+)\s+([\w\-]+)", t)
                name = mm.group(1) if mm else "idee"
            return "start_experiment", {"name": name}
        if re.search(r"\b(mes\s+|les\s+)?(branches|experiences|versions\s+paralleles)\b", t):
            return "list_branches", {}
        if re.search(r"historique|journal|dernieres\s+sauvegardes|liste.*sauvegardes", t):
            return "history", {}
        if re.search(r"quoi\s+de\s+neuf|ce\s+qui\s+a\s+change|modifie|statut|\betat\b|ou\s+en\s+suis|changements", t):
            return "show_changes", {}
        if re.search(r"synchron|envoie|envoyer|publie|\bpush\b|\bpull\b|mets?\s+a\s+jour\s+depuis", t):
            return "sync", {}
        if re.search(r"sauvegard|enregistr|commit|valide", t):
            return "save", {"message": q} if q else {}
        if re.search(r"initialis|demarr\w*\s+(un\s+)?projet|cree\s+un\s+depot", t):
            return "init_repo", {}
        return None

    HELP = ("Je n'ai pas compris. Essayez par exemple :\n"
            "• « Sauvegarde mon travail »\n• « Qu'est-ce qui a changé ? »\n"
            "• « Je veux tester une idée »\n• « Montre l'historique »\n"
            "• « Annule la dernière sauvegarde »\n• « Reviens à la version abc1234 »\n"
            "(Installez Ollama et un modèle pour parler librement.)")

    def _offline(self, repo, text, mode, actions, pending):
        plan = self._plan(text)
        if not plan:
            return self.HELP
        tool, args = plan
        if not gitops.is_repo(repo) and tool != "init_repo":
            return "Ce dossier n'est pas encore suivi par Git. Dites « initialise le projet » pour commencer."
        res = self._call(repo, tool, args, mode, actions, pending)
        if pending:
            return f"Avant de continuer, j'ai besoin de votre accord : {gitops.TOOLS[tool]['desc']}"
        return res["message"]

"""Outils Git sûrs pour Git Ndren.

L'IA n'exécute JAMAIS de commande libre : elle appelle uniquement les fonctions
de ce module. Chaque outil renvoie {"ok": bool, "message": str, ...} et les
actions risquées sont marquées danger=True (confirmation obligatoire) et
restent récupérables.
"""
import inspect
import os
import re
import subprocess
import unicodedata

from . import system

ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C.UTF-8", "LANG": "C.UTF-8"}
_identity_cache = {}
GIT = system.find_git()


class GitError(Exception):
    pass


def ok(message, **data):
    return {"ok": True, "message": message, **data}


def fail(message, **data):
    return {"ok": False, "message": message, **data}


def _has_identity(repo):
    if repo not in _identity_cache:
        p = subprocess.run([GIT, "-C", repo, "config", "user.email"],
                           capture_output=True, text=True, env=ENV,
                           creationflags=system.NO_WINDOW)
        _identity_cache[repo] = bool(p.stdout.strip())
    return _identity_cache[repo]


def _git(repo, *args, check=True):
    if not os.path.isdir(repo):
        raise GitError(f"Le dossier « {repo} » n'existe pas.")
    cmd = [GIT, "-c", "core.quotepath=false"]
    if not _has_identity(repo):
        cmd += ["-c", "user.name=Ndren", "-c", "user.email=ndren@localhost"]
    cmd += ["-C", repo, *args]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=120, env=ENV,
                           creationflags=system.NO_WINDOW)
    except FileNotFoundError:
        raise GitError("Git est introuvable (réinstallez Git Ndren, ou installez Git : https://git-scm.com).")
    except subprocess.TimeoutExpired:
        raise GitError("L'opération a pris trop de temps et a été arrêtée.")
    if check and p.returncode != 0:
        raise GitError((p.stderr or p.stdout).strip() or "Erreur Git inconnue.")
    return p


def is_repo(repo):
    try:
        return _git(repo, "rev-parse", "--is-inside-work-tree", check=False).stdout.strip() == "true"
    except GitError:
        return False


def has_commits(repo):
    return _git(repo, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0


def current_branch(repo):
    return _git(repo, "branch", "--show-current", check=False).stdout.strip() or "(aucune)"


LABELS = {"??": "nouveau", "M": "modifié", "A": "ajouté", "D": "supprimé", "R": "renommé", "U": "conflit"}


def changes(repo):
    """Fichiers modifiés. Format -z : noms bruts (accents, espaces) sans guillemets ni échappements."""
    parts = _git(repo, "status", "--porcelain=v1", "-z", "-uall").stdout.split("\0")
    files, i = [], 0
    while i < len(parts):
        entry = parts[i]
        i += 1
        if len(entry) < 4:
            continue
        code, path = entry[:2].strip() or "M", entry[3:]
        if code[0] in "RC":          # renommage : l'ancien nom suit dans l'entrée suivante
            i += 1
        files.append({"label": LABELS.get(code if code == "??" else code[0], "modifié"), "path": path})
    return files


def _slug(name, default="idee"):
    s = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s[:40] or default


def _auto_message(files):
    names = [os.path.basename(f["path"]) for f in files]
    verb = "Ajout" if all(f["label"] == "nouveau" for f in files) else "Mise à jour"
    shown = ", ".join(names[:3])
    more = len(names) - 3
    return f"{verb} de {shown}" + (f" et {more} autre{'s' if more > 1 else ''}" if more > 0 else "")


# --------------------------------------------------------------------- outils

def init_repo(repo):
    if is_repo(repo):
        return ok("Ce dossier est déjà un projet suivi par Git.")
    os.makedirs(repo, exist_ok=True)
    _git(repo, "init", "-b", "main")
    return ok("Projet initialisé. Dites « sauvegarde mon travail » quand vous êtes prêt.")


def show_changes(repo):
    files = changes(repo)
    if not files:
        return ok("Rien n'a changé depuis la dernière sauvegarde.", files=[])
    lines = [f"• {f['path']} ({f['label']})" for f in files[:25]]
    return ok(f"{len(files)} fichier(s) modifié(s) depuis la dernière sauvegarde :\n" + "\n".join(lines),
              files=files)


def save(repo, message=None):
    files = changes(repo)
    if not files:
        return ok("Rien à sauvegarder : aucun changement depuis la dernière sauvegarde.")
    message = (message or "").strip() or _auto_message(files)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)
    return ok(f"Sauvegardé ({len(files)} fichier(s)) : « {message} ».")


def history(repo, limit=10):
    if not has_commits(repo):
        return ok("Aucune sauvegarde pour l'instant.", items=[])
    limit = max(1, min(int(limit or 10), 100))
    out = _git(repo, "log", f"-n{limit}", "--pretty=format:%h%x1f%ar%x1f%an%x1f%s").stdout
    items = []
    for line in out.splitlines():
        h, when, who, msg = line.split("\x1f")
        items.append({"id": h, "when": when, "author": who, "message": msg})
    text = "\n".join(f"• {i['id']} — {i['message']} ({i['when']})" for i in items)
    return ok("Dernières sauvegardes :\n" + text, items=items)


def list_branches(repo):
    out = _git(repo, "branch", "--format=%(HEAD)|%(refname:short)", check=False).stdout.splitlines()
    br = [{"name": l.split("|", 1)[1], "current": l.startswith("*")} for l in out if "|" in l]
    if not br:
        return ok("Aucune branche pour l'instant (faites d'abord une sauvegarde).", branches=[])
    text = "\n".join(f"{'→' if b['current'] else '•'} {b['name']}" for b in br)
    return ok("Vos versions parallèles (branches) :\n" + text, branches=br)


def start_experiment(repo, name="idee"):
    if not has_commits(repo):
        return fail("Faites d'abord une première sauvegarde avant de tester une idée.")
    base = _slug(name)
    existing = {b["name"] for b in list_branches(repo)["branches"]}
    final, n = base, 2
    while final in existing:
        final, n = f"{base}-{n}", n + 1
    _git(repo, "checkout", "-b", final)
    return ok(f"Espace d'essai « {final} » créé. Vous pouvez tout essayer : votre version principale reste intacte.",
              branch=final)


def switch_branch(repo, name):
    p = _git(repo, "checkout", name, check=False)
    if p.returncode != 0:
        return fail(f"Impossible de changer de version : {p.stderr.strip()}\n"
                    "Astuce : sauvegardez d'abord votre travail en cours.")
    return ok(f"Vous êtes maintenant sur « {name} ».")


def merge_branch(repo, name):
    if changes(repo):
        return fail("Vous avez des changements non sauvegardés. Sauvegardez d'abord, puis je fusionne.")
    p = _git(repo, "merge", "--no-edit", name, check=False)
    if p.returncode != 0:
        conflicts = _git(repo, "diff", "--name-only", "--diff-filter=U", check=False).stdout.split()
        _git(repo, "merge", "--abort", check=False)
        return fail("Conflit : les deux versions ont modifié les mêmes lignes dans : "
                    + ", ".join(conflicts or ["(fichiers inconnus)"])
                    + ".\nJ'ai tout annulé pour ne rien casser. Modifiez ces fichiers puis réessayez.",
                    conflicts=conflicts)
    return ok(f"« {name} » a été fusionnée dans « {current_branch(repo)} ».")


def undo_last_save(repo):
    if not has_commits(repo):
        return fail("Il n'y a aucune sauvegarde à annuler.")
    if _git(repo, "rev-parse", "--verify", "-q", "HEAD~1", check=False).returncode == 0:
        _git(repo, "reset", "--soft", "HEAD~1")
    else:
        _git(repo, "update-ref", "-d", "HEAD")
    return ok("Dernière sauvegarde annulée. Vos fichiers n'ont pas changé : rien n'est perdu.")


def restore_version(repo, commit):
    if _git(repo, "rev-parse", "--verify", "-q", f"{commit}^{{commit}}", check=False).returncode != 0:
        return fail(f"Je ne trouve pas la version « {commit} ».")
    note = ""
    if changes(repo):
        save(repo, "Sauvegarde automatique avant retour en arrière")
        note = " (votre travail en cours a été sauvegardé avant)"
    _git(repo, "read-tree", "--reset", "-u", commit)
    if not changes(repo):
        return ok("Vos fichiers sont déjà identiques à cette version.")
    _git(repo, "commit", "-m", f"Retour à la version {commit}")
    return ok(f"Retour à la version {commit} effectué{note}. L'historique est conservé.")


def discard_changes(repo):
    if not changes(repo):
        return ok("Aucun changement à abandonner.")
    _git(repo, "stash", "push", "-u", "-m", "Ndren: modifications abandonnées")
    return ok("Modifications abandonnées. Elles sont mises de côté : dites « récupère mes modifications » pour les retrouver.")


def recover_discarded(repo):
    p = _git(repo, "stash", "pop", check=False)
    if p.returncode != 0:
        return fail("Rien à récupérer (ou conflit avec vos fichiers actuels) : " + p.stderr.strip())
    return ok("Modifications récupérées.")


def sync(repo):
    if not _git(repo, "remote", check=False).stdout.strip():
        return fail("Ce projet n'est relié à aucun site (GitHub, GitLab…). Ajoutez une adresse distante d'abord.")
    if changes(repo):
        return fail("Sauvegardez d'abord vos changements, puis je synchronise.")
    branch = current_branch(repo)
    if _git(repo, "rev-parse", "--verify", "-q", "@{u}", check=False).returncode == 0:
        p = _git(repo, "pull", "--ff-only", check=False)
        if p.returncode != 0:
            return fail("Les versions ont divergé, je n'ose pas fusionner seul : " + p.stderr.strip())
        p = _git(repo, "push", check=False)
    else:
        p = _git(repo, "push", "-u", "origin", branch, check=False)
    if p.returncode != 0:
        return fail("L'envoi a échoué (connexion ou identifiants ?) : " + p.stderr.strip())
    return ok("Projet synchronisé avec le site distant.")


# ------------------------------------------------------------- registre d'outils

def _tool(fn, desc, props=None, required=(), danger=False, cmd=""):
    return {"fn": fn, "desc": desc, "props": props or {}, "required": list(required),
            "danger": danger, "cmd": cmd}


S = {"type": "string"}
TOOLS = {
    "init_repo": _tool(init_repo, "Démarre le suivi Git dans le dossier.", cmd="git init"),
    "show_changes": _tool(show_changes, "Montre les fichiers modifiés depuis la dernière sauvegarde.", cmd="git status"),
    "save": _tool(save, "Sauvegarde tout le travail en cours (add + commit). Fournir un message clair en français.",
                  {"message": {"type": "string", "description": "Résumé court de ce qui a changé"}},
                  cmd="git add -A && git commit -m \"…\""),
    "history": _tool(history, "Liste les dernières sauvegardes.", {"limit": {"type": "integer"}}, cmd="git log"),
    "list_branches": _tool(list_branches, "Liste les versions parallèles (branches).", cmd="git branch"),
    "start_experiment": _tool(start_experiment, "Crée un espace d'essai (branche) pour tester une idée sans risque.",
                              {"name": {"type": "string", "description": "Nom court de l'idée"}}, cmd="git checkout -b <nom>"),
    "switch_branch": _tool(switch_branch, "Change de version parallèle (branche).", {"name": S}, ["name"], cmd="git checkout <branche>"),
    "merge_branch": _tool(merge_branch, "Fusionne une branche dans la branche actuelle.", {"name": S}, ["name"], cmd="git merge <branche>"),
    "undo_last_save": _tool(undo_last_save, "Annule la dernière sauvegarde en gardant les fichiers intacts.", cmd="git reset --soft HEAD~1"),
    "restore_version": _tool(restore_version, "Revient à une ancienne version (l'historique est conservé).",
                             {"commit": {"type": "string", "description": "Identifiant de la sauvegarde"}}, ["commit"],
                             danger=True, cmd="git read-tree --reset -u <id> && git commit"),
    "discard_changes": _tool(discard_changes, "Abandonne les changements non sauvegardés (mis de côté, récupérables).",
                             danger=True, cmd="git stash push -u"),
    "recover_discarded": _tool(recover_discarded, "Récupère les derniers changements abandonnés.", cmd="git stash pop"),
    "sync": _tool(sync, "Récupère puis envoie le travail vers le site distant (GitHub/GitLab).", cmd="git pull --ff-only && git push"),
}


def schemas():
    return [{"type": "function", "function": {
        "name": n, "description": t["desc"],
        "parameters": {"type": "object", "properties": t["props"], "required": t["required"]}}}
        for n, t in TOOLS.items()]


def run_tool(repo, name, args=None):
    """Exécute un outil du registre, jamais autre chose."""
    t = TOOLS.get(name)
    if not t:
        return fail(f"Outil inconnu : {name}")
    allowed = set(inspect.signature(t["fn"]).parameters) - {"repo"}
    clean = {k: v for k, v in (args or {}).items() if k in allowed}
    try:
        return t["fn"](repo, **clean)
    except TypeError:
        return fail("Il me manque une information pour faire cela.")
    except GitError as e:
        return fail(str(e))

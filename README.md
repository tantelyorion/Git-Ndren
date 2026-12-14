# Git Ndren

Git sans commandes : on parle, une IA **locale** agit. Linux et Windows.

## Installation
1. Python 3.10+ et Git installés.
2. (Recommandé) [Ollama](https://ollama.com) puis un modèle léger : `ollama pull qwen2.5:3b`
3. (Optionnel) fenêtre native : `pip install pywebview`
4. Lancer : `python run.py [dossier_du_projet]`

Sans Ollama, l'app fonctionne en **mode hors-ligne** (phrases simples reconnues par règles).
Choisir un modèle : `NDREN_MODEL=llama3.1:8b python run.py`

## Principes de sécurité
- L'IA n'a accès qu'à 13 outils (`ndren/gitops.py`), jamais à un terminal.
- Actions risquées (retour en arrière, abandon de modifications) : confirmation obligatoire.
- Rien n'est détruit : changements abandonnés → `stash`, retour en arrière → nouvelle sauvegarde, fusion en conflit → annulée proprement.
- Serveur sur 127.0.0.1 uniquement, jeton anti-CSRF.
- Mode « J'apprends » : affiche la commande Git réellement exécutée.

## Structure
- `ndren/gitops.py` outils Git sûrs · `ndren/agent.py` Ollama + moteur hors-ligne
- `ndren/server.py` API locale · `ndren/web/index.html` interface
- `tests/` : `python -m unittest discover -s tests`

## Prochaines étapes
Résolution guidée des conflits, connexion GitHub en un clic, sélecteur de dossier natif, exécutable (`pyinstaller --add-data "ndren/web:ndren/web" run.py`), streaming des réponses.

<p align="center"><img src="assets/logo.png" alt="Logo Git Ndren" width="120"></p>

# Git Ndren

**Créé et développé par M. Tantely Orion.**

Git sans commandes : on parle, une IA **locale et légère** agit. Linux et Windows.
Conçu pour tourner avec **4 Go de RAM**, sans Ollama ni cloud.

## Obtenir l'installateur Windows autonome (`GitNdren-Setup.exe`)
Un seul fichier (~1,5 Go) contenant l'application, Git (MinGit), le moteur IA (llama.cpp) et le modèle
(Qwen3 1,7B). **Aucun téléchargement ni droits administrateur à l'installation.**

**Option A — GitHub Actions (aucun outil à installer)** : poussez le projet sur GitHub, onglet
*Actions* > *Build Windows* > *Run workflow*. Le `.exe` apparaît dans *Artifacts*.

**Option B — sur un PC Windows** : installer Python 3.10+ et Inno Setup 6, puis `./build_windows.ps1`
(résultat : `dist/GitNdren-Setup.exe`).

Les composants embarqués et leurs empreintes SHA-256 sont listés dans `build/assets/manifest.json`.

## Lancer depuis les sources (développement)
1. Python 3.10+ et Git. Optionnel : `pip install pywebview` (fenêtre native).
2. IA locale : `llama-server` dans `bin/` + `python get_model.py` (sinon mode hors-ligne par règles).
3. `python run.py [dossier_du_projet]`

Au premier lancement de l'exe, un sélecteur de dossier s'ouvre ; le choix est mémorisé.
Bouton « Parcourir… » pour changer de projet. Une seconde ouverture ré-affiche l'instance déjà lancée.

## Mémoire (cible 4 Go)
| Modèle | Fichier | RAM estimée en marche |
|---|---|---|
| **Qwen3 1,7B Q4_K_M (défaut)** | ~1,3 Go | ~2 Go |
| Qwen3 4B Q4_K_M | ~2,5 Go | ~3,2 Go (trop juste pour 4 Go) |

Le cache de prompts de llama.cpp est désactivé (`--cache-ram 0`, sinon jusqu'à 8 Go !) et le serveur IA s'arrête avec l'application. Le contexte est limité à 3072 jetons (`NDREN_CTX` pour changer). Le modèle se charge en arrière-plan au démarrage.

Variables utiles : `NDREN_MODEL` (nom ou chemin d'un .gguf), `NDREN_LLAMA_SERVER` (chemin du binaire).

## Principes de sécurité
- L'IA n'a accès qu'à 13 outils (`ndren/gitops.py`), jamais à un terminal.
- Actions risquées (retour en arrière, abandon de modifications) : confirmation obligatoire.
- Rien n'est détruit : changements abandonnés → `stash`, retour en arrière → nouvelle sauvegarde, fusion en conflit → annulée proprement.
- Serveur de l'app et serveur IA sur 127.0.0.1 uniquement, jeton anti-CSRF.
- Mode « J'apprends » : affiche la commande Git réellement exécutée.

## Structure
- `ndren/gitops.py` outils Git sûrs · `ndren/agent.py` dialogue + moteur hors-ligne
- `ndren/llm.py` gestion de llama-server · `ndren/system.py` chemins installés, Git embarqué, réglages, sélecteur de dossier
- `tools/fetch_assets.py` + `ndren.spec` + `installer/ndren.iss` + `.github/workflows/` : fabrication du `.exe`
- `ndren/server.py` API locale · `ndren/web/index.html` interface · `get_model.py` téléchargement du modèle
- `tests/` : `python -m unittest discover -s tests` (le moteur IA est testé avec un faux serveur)

## Prochaines étapes
Résolution guidée des conflits, connexion GitHub en un clic, icône de l'application (`icon=` dans `ndren.spec`), signature du `.exe` (évite l'alerte SmartScreen), streaming des réponses.

## Crédits et licences
Git Ndren est créé et développé par **M. Tantely Orion** (© 2026). Le logo (ampoule orange et réseau de nœuds) est celui du projet.
Les composants libres embarqués (llama.cpp, Qwen3, Git for Windows, Python, pywebview) sont listés avec leurs licences dans
`installer/NOTICES.txt`, affiché à l'installation. Git for Windows est sous GPL v2 : gardez ce fichier dans l'installateur.
Ceci n'est pas un avis juridique ; vérifiez les licences avant toute diffusion commerciale.

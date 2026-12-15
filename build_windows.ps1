# Construit dist\GitNdren-Setup.exe sur un PC Windows (Python 3.10+ et Inno Setup 6 requis).
$ErrorActionPreference = "Stop"
python -m pip install --upgrade pyinstaller pywebview
python -c "import tkinter"
python -m unittest discover -s tests
python tools\fetch_assets.py            # llama-server + MinGit + modèle -> build\assets
python -m PyInstaller ndren.spec --noconfirm
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
& $iscc installer\ndren.iss
Write-Host "Terminé : dist\GitNdren-Setup.exe"

# PyInstaller : python -m PyInstaller ndren.spec   ->  dist/GitNdren/GitNdren.exe
# Mode « dossier » (onedir) : démarrage instantané. Le moteur IA, Git et le modèle sont ajoutés
# à côté du .exe par l'installateur (installer/ndren.iss), pas par PyInstaller.
a = Analysis(
    ["run.py"],
    datas=[("ndren/web", "ndren/web")],
    hiddenimports=["tkinter", "tkinter.filedialog"],
    excludes=["numpy", "pandas", "matplotlib", "PIL", "unittest.mock", "pydoc", "test"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="GitNdren",
          console=False, icon="assets/icon.ico",
          version="installer/version_info.txt")
coll = COLLECT(exe, a.binaries, a.datas, name="GitNdren")

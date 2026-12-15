"""Prépare tout ce qui sera EMBARQUÉ dans l'installateur Windows (à lancer avant PyInstaller) :

  build/assets/bin/     llama-server.exe + DLL   (llama.cpp, version CPU)
  build/assets/git/     MinGit (Git portable)
  build/assets/models/  modèle .gguf (Qwen3 1.7B Q4_K_M par défaut)

Les URL sont lues sur les pages publiques de GitHub (pas de clé API). Un manifeste avec
les empreintes SHA-256 est écrit à côté pour garder une trace de ce qui est embarqué.
"""
import hashlib
import json
import os
import re
import sys
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import get_model  # noqa: E402

OUT = os.path.join(ROOT, "build", "assets")
UA = {"User-Agent": "git-ndren-build"}


def page(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def latest_llama():
    tags = sorted({int(t) for t in re.findall(r"releases/tag/b(\d+)", page("https://github.com/ggml-org/llama.cpp/releases"))},
                  reverse=True)
    for n in tags[:8]:                       # la toute dernière version peut être encore en cours de publication
        html = page(f"https://github.com/ggml-org/llama.cpp/releases/expanded_assets/b{n}")
        m = re.search(r'href="(/ggml-org/llama.cpp/releases/download/b%d/llama-b%d-bin-win-cpu-x64\.zip)"' % (n, n), html)
        if m:
            return "https://github.com" + m.group(1)
    raise SystemExit("Aucune version Windows CPU de llama.cpp trouvée (voir les « Releases » du dépôt).")


def latest_mingit():
    loc = urllib.request.urlopen(urllib.request.Request(
        "https://github.com/git-for-windows/git/releases/latest", headers=UA), timeout=60).geturl()
    tag = loc.rsplit("/", 1)[-1]
    html = page(f"https://github.com/git-for-windows/git/releases/expanded_assets/{tag}")
    m = re.search(r'href="(/git-for-windows/git/releases/download/[^"]+/MinGit-[\d.]+-64-bit\.zip)"', html)
    if not m:
        raise SystemExit("MinGit 64 bits introuvable.")
    return "https://github.com" + m.group(1)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def unzip(zpath, dest):
    os.makedirs(dest, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        z.extractall(dest)


def main():
    os.makedirs(OUT, exist_ok=True)
    manifest = {}

    url = latest_llama()
    z = get_model.download(url, os.path.join(OUT, "_llama.zip"), "llama.cpp")
    unzip(z, os.path.join(OUT, "bin"))
    manifest["llama.cpp"] = {"url": url, "sha256": sha256(z)}
    if not os.path.isfile(os.path.join(OUT, "bin", "llama-server.exe")):
        raise SystemExit("llama-server.exe absent de l'archive : le nom a changé chez llama.cpp ?")

    url = latest_mingit()
    z = get_model.download(url, os.path.join(OUT, "_mingit.zip"), "MinGit")
    unzip(z, os.path.join(OUT, "git"))
    manifest["mingit"] = {"url": url, "sha256": sha256(z)}

    repo, quant = get_model.DEFAULT_REPO, get_model.DEFAULT_QUANT
    m = get_model.fetch(repo, quant, os.path.join(OUT, "models"))
    manifest["model"] = {"repo": repo, "quant": quant, "file": os.path.basename(m), "sha256": sha256(m)}

    for tmp in ("_llama.zip", "_mingit.zip"):
        os.remove(os.path.join(OUT, tmp))
    with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)
    print("Composants prêts dans", OUT)


if __name__ == "__main__":
    main()

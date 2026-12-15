"""Télécharge un petit modèle (par défaut Qwen3 1.7B, ~1,3 Go) dans models/.

Usage : python get_model.py [depot_huggingface] [quantification]
Exemple : python get_model.py ggml-org/Qwen3-4B-GGUF Q4_K_M   (4B : réservé aux PC de 8 Go)
Reprend le téléchargement s'il est interrompu (utile avec une connexion instable).
"""
import json
import os
import sys
import urllib.request

DEFAULT_REPO = "ggml-org/Qwen3-1.7B-GGUF"
DEFAULT_QUANT = "Q4_K_M"


def resolve(repo, quant):
    """Nom du fichier .gguf correspondant dans le dépôt Hugging Face."""
    with urllib.request.urlopen(f"https://huggingface.co/api/models/{repo}", timeout=30) as r:
        files = [f["rfilename"] for f in json.loads(r.read())["siblings"]]
    cands = [f for f in files if f.lower().endswith(".gguf") and quant.lower() in f.lower()]
    if not cands:
        raise SystemExit(f"Aucun fichier {quant} dans {repo}. Fichiers .gguf : "
                         + ", ".join(f for f in files if f.endswith(".gguf")))
    return cands[0]


def download(url, out, label=""):
    """Téléchargement avec reprise (.part)."""
    os.makedirs(os.path.dirname(out), exist_ok=True)
    part = out + ".part"
    done = os.path.getsize(part) if os.path.exists(part) else 0
    req = urllib.request.Request(url, headers={"Range": f"bytes={done}-"} if done else {})
    with urllib.request.urlopen(req, timeout=60) as r:
        if done and r.status != 206:
            done = 0
        total = done + int(r.headers.get("Content-Length") or 0)
        with open(part, "ab" if done else "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                print(f"\r{label} {done >> 20} / {total >> 20} Mo", end="", flush=True)
    os.replace(part, out)
    print()
    return out


def fetch(repo=DEFAULT_REPO, quant=DEFAULT_QUANT, dest=None):
    dest = dest or os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
    name = resolve(repo, quant)
    return download(f"https://huggingface.co/{repo}/resolve/main/{name}",
                    os.path.join(dest, os.path.basename(name)), os.path.basename(name))


if __name__ == "__main__":
    print("Prêt :", fetch(*(sys.argv[1:3])))

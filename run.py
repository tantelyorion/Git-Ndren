"""Lance Git Ndren : python run.py [dossier_du_projet]"""
import os
import sys
import threading
import webbrowser

from ndren.server import serve


def main():
    repo = sys.argv[1] if len(sys.argv) > 1 else os.getcwd()
    httpd, app = serve(repo)
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"Git Ndren : {url}  (moteur : {app.agent.engine}, modèle : {app.agent.model})")
    try:
        import webview  # pip install pywebview : fenêtre native
        webview.create_window("Git Ndren", url, width=1100, height=760)
        webview.start()
    except ImportError:
        webbrowser.open(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()

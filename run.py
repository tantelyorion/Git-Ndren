"""Lance Git Ndren : python run.py [dossier_du_projet]   (ou double-clic sur GitNdren.exe)"""
import os
import sys
import threading
import webbrowser

from ndren import __author__, __version__, system


def main():
    if len(sys.argv) > 2 and sys.argv[1] == "--pick":      # processus du sélecteur de dossier
        return system.pick_dialog(sys.argv[2])

    if "--version" in sys.argv:
        return print(f"Git Ndren {__version__} - créé et développé par M. {__author__}")

    if not system.single_instance():                        # déjà ouvert : on le ré-affiche
        url = system.running_url()
        if url:
            webbrowser.open(url)
        return

    from ndren.server import serve
    repo = sys.argv[1] if len(sys.argv) > 1 else system.load_settings().get("last_repo", "")
    if not repo or not (os.path.isdir(repo) or len(sys.argv) > 1):
        interactive = sys.stdin is not None and sys.stdin.isatty()
        if system.FROZEN or not interactive:
            repo = system.pick_folder() or system.default_workspace()   # jamais le dossier personnel
        else:
            repo = os.getcwd()                                          # lancement depuis un terminal
    os.makedirs(repo, exist_ok=True)
    system.save_settings(last_repo=os.path.abspath(repo))

    httpd, app = serve(repo)
    app.agent.warm()                                        # le modèle se charge pendant qu'on regarde l'écran
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    system.publish_url(url)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    print(f"Git Ndren : {url}  (moteur : {app.agent.engine}, modèle : {app.agent.model})")
    if app.agent.engine == "offline":
        print("Astuce : pour l'IA locale, mettez llama-server dans bin/ et un modèle dans models/ "
              "(voir README, `python get_model.py`).")
    try:
        import webview  # fenêtre native (WebView2 sous Windows)
        webview.create_window("Git Ndren", url, width=1100, height=760)
        webview.start()
    except ImportError:
        webbrowser.open(url)
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
    finally:
        if app.agent.server:
            app.agent.server.stop()


if __name__ == "__main__":
    main()

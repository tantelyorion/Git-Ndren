"""Teste tout le circuit IA avec un FAUX llama-server (aucun vrai modèle requis)."""
import json, os, shutil, stat, sys, tempfile, textwrap, unittest

from ndren import gitops, llm
from ndren.agent import Agent

FAKE = textwrap.dedent('''\
    #!%(py)s
    import json, sys
    from http.server import BaseHTTPRequestHandler, HTTPServer
    port = int(sys.argv[sys.argv.index("--port") + 1])
    if "--no-webui" in sys.argv and %(strict)s:
        sys.exit("error: invalid argument: --no-webui")   # simule une vieille version
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def _j(self, o, c=200):
            b = json.dumps(o).encode(); self.send_response(c)
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        def do_GET(self): self._j({"status": "ok"})
        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            last = req["messages"][-1]
            if last["role"] == "tool":
                self._j({"choices": [{"message": {"role": "assistant", "content": "<think>x</think>Voilà, c'est fait."}}]})
            else:
                self._j({"choices": [{"message": {"role": "assistant", "content": "", "tool_calls": [
                    {"id": "c1", "type": "function", "function": {"name": "show_changes", "arguments": "{}"}}]}}]})
    HTTPServer(("127.0.0.1", port), H).serve_forever()
''')


@unittest.skipIf(os.name == "nt", "faux serveur POSIX")
class FakeLlama(unittest.TestCase):
    def _agent(self, strict):
        self.tmp = tempfile.mkdtemp()
        b = os.path.join(self.tmp, "llama-server")
        with open(b, "w") as f:
            f.write(FAKE % {"py": sys.executable, "strict": strict})
        os.chmod(b, os.stat(b).st_mode | stat.S_IEXEC)
        m = os.path.join(self.tmp, "Qwen3-1.7B-Q4_K_M.gguf")
        with open(m, "wb") as f:
            f.write(b"x")
        os.environ["NDREN_LLAMA_SERVER"] = b
        a = Agent(m)
        os.environ.pop("NDREN_LLAMA_SERVER")
        return a

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, strict):
        a = self._agent(strict)
        self.assertEqual(a.engine, "llama")
        d = tempfile.mkdtemp()
        try:
            gitops.run_tool(d, "init_repo")
            r = a.handle(d, "quoi de neuf ?")
            self.assertEqual(r["engine"], "llama")
            self.assertEqual(r["actions"][0]["tool"], "show_changes")
            self.assertEqual(r["reply"], "Voilà, c'est fait.")   # balises <think> retirées
        finally:
            a.server.stop(); shutil.rmtree(d, ignore_errors=True)

    def test_circuit_complet(self):
        self._run(False)

    def test_vieille_version_sans_option(self):
        self._run(True)       # 1er lancement échoue, 2e (sans options) réussit

    def test_sans_binaire_mode_hors_ligne(self):
        os.environ["NDREN_LLAMA_SERVER"] = "/inexistant"
        try:
            self.tmp = tempfile.mkdtemp()
            if llm.find_binary() is None:
                self.assertEqual(Agent().engine, "offline")
        finally:
            os.environ.pop("NDREN_LLAMA_SERVER")


if __name__ == "__main__":
    unittest.main()

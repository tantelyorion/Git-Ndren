import os, shutil, tempfile, unittest
from ndren import gitops
from ndren.agent import Agent


class Core(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.a = Agent(); self.a.model = None  # force le mode hors-ligne

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def w(self, name, text):
        with open(os.path.join(self.d, name), "w") as f:
            f.write(text)

    def say(self, text):
        return self.a.handle(self.d, text)

    def test_parcours_complet(self):
        self.assertTrue(gitops.run_tool(self.d, "init_repo")["ok"])
        self.w("a.txt", "1")
        r = self.say("Sauvegarde mon travail")
        self.assertIn("Sauvegardé", r["reply"])
        self.w("a.txt", "2")
        self.say('enregistre "deuxieme version"')
        hist = gitops.history(self.d)["items"]
        self.assertEqual(hist[0]["message"], "deuxieme version")
        # expérience puis retour
        self.assertIn("Espace d'essai", self.say('je veux tester une idée appelée "Menu bleu"')["reply"])
        self.assertEqual(gitops.current_branch(self.d), "menu-bleu")
        self.say("retourne sur main")
        self.assertEqual(gitops.current_branch(self.d), "main")
        # annuler la dernière sauvegarde : fichiers intacts
        self.say("annule la dernière sauvegarde")
        self.assertEqual(open(os.path.join(self.d, "a.txt")).read(), "2")
        self.assertEqual(len(gitops.history(self.d)["items"]), 1)

    def test_danger_demande_confirmation_et_recuperable(self):
        gitops.run_tool(self.d, "init_repo"); self.w("a.txt", "1"); self.say("sauvegarde")
        self.w("a.txt", "perdu?")
        r = self.say("abandonne mes modifications")
        self.assertEqual(len(r["pending"]), 1)
        self.assertEqual(open(os.path.join(self.d, "a.txt")).read(), "perdu?")  # rien fait encore
        self.a.confirm(r["pending"][0]["id"], True)
        self.assertEqual(open(os.path.join(self.d, "a.txt")).read(), "1")
        self.say("récupère mes modifications")
        self.assertEqual(open(os.path.join(self.d, "a.txt")).read(), "perdu?")

    def test_restauration(self):
        gitops.run_tool(self.d, "init_repo"); self.w("a.txt", "v1"); self.say("sauvegarde")
        first = gitops.history(self.d)["items"][0]["id"]
        self.w("a.txt", "v2"); self.say("sauvegarde")
        r = self.say(f"reviens à la version {first}")
        self.a.confirm(r["pending"][0]["id"], True)
        self.assertEqual(open(os.path.join(self.d, "a.txt")).read(), "v1")
        self.assertEqual(len(gitops.history(self.d)["items"]), 3)

    def test_conflit_annule_proprement(self):
        gitops.run_tool(self.d, "init_repo"); self.w("a.txt", "base"); self.say("sauvegarde")
        gitops.run_tool(self.d, "start_experiment", {"name": "x"})
        self.w("a.txt", "x"); self.say("sauvegarde")
        gitops.run_tool(self.d, "switch_branch", {"name": "main"})
        self.w("a.txt", "main"); self.say("sauvegarde")
        res = gitops.run_tool(self.d, "merge_branch", {"name": "x"})
        self.assertFalse(res["ok"]); self.assertEqual(res["conflicts"], ["a.txt"])
        self.assertEqual(gitops.changes(self.d), [])

    def test_outil_inconnu_et_phrase_incomprise(self):
        self.assertFalse(gitops.run_tool(self.d, "rm_rf", {})["ok"])
        self.assertIn("Essayez", self.say("blabla")["reply"])


if __name__ == "__main__":
    unittest.main()


class NomsDeFichiers(unittest.TestCase):
    def test_accents_espaces_et_renommage(self):
        d = tempfile.mkdtemp()
        try:
            gitops.run_tool(d, "init_repo")
            for n in ("résumé final.txt", "ancien.txt"):
                with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                    f.write("x")
            gitops.run_tool(d, "save_work", {"message": "base"})
            os.rename(os.path.join(d, "ancien.txt"), os.path.join(d, "nouveau nom.txt"))
            with open(os.path.join(d, "résumé final.txt"), "w", encoding="utf-8") as f:
                f.write("y")
            gitops._git(d, "add", "-A")
            paths = sorted(f["path"] for f in gitops.changes(d))
            self.assertEqual(paths, ["nouveau nom.txt", "résumé final.txt"])
            with open(os.path.join(d, "neuf.txt"), "w") as f:
                f.write("z")
            lab = {f["path"]: f["label"] for f in gitops.changes(d)}
            self.assertEqual(lab["neuf.txt"], "nouveau")          # et non « modifié »
            self.assertTrue(gitops._auto_message([{"label": "nouveau", "path": "neuf.txt"}]).startswith("Ajout"))
        finally:
            shutil.rmtree(d, ignore_errors=True)

import os, shutil, stat, sys, tempfile, unittest
from unittest import mock

from ndren import system, gitops
sys.path.insert(0, os.path.dirname(__file__))
import test_llm


class System(unittest.TestCase):
    def test_git_embarque_prioritaire(self):
        d = tempfile.mkdtemp()
        try:
            exe = "git.exe" if os.name == "nt" else "git"
            os.makedirs(os.path.join(d, "git", "cmd"))
            p = os.path.join(d, "git", "cmd", exe)
            open(p, "w").close()
            with mock.patch.object(system, "app_dir", return_value=d):
                self.assertEqual(system.find_git(), p)
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_reglages_et_instance_unique(self):
        d = tempfile.mkdtemp()
        try:
            with mock.patch.object(system, "DATA", d):
                system.save_settings(last_repo="/x")
                self.assertEqual(system.load_settings()["last_repo"], "/x")
                system.publish_url("http://127.0.0.1:1/")
                self.assertEqual(system.running_url(), "http://127.0.0.1:1/")
            self.assertTrue(system.single_instance(47999))
            self.assertFalse(system.single_instance(47999))   # 2e lancement refusé
        finally:
            system._LOCK.close()
            shutil.rmtree(d, ignore_errors=True)

    def test_selecteur_dossier(self):
        def fake_run(cmd, **kw):                  # simule le sous-processus du sélecteur
            self.assertEqual(cmd[-2], "--pick")
            with open(cmd[-1], "w") as f:
                f.write("/tmp/mon-projet")
        with mock.patch("subprocess.run", fake_run):
            self.assertEqual(system.pick_folder(), "/tmp/mon-projet")
        with mock.patch("subprocess.run", side_effect=OSError):
            self.assertEqual(system.pick_folder(), "")

    def test_dossier_par_defaut_jamais_le_dossier_personnel(self):
        with mock.patch("os.path.expanduser", return_value=tempfile.mkdtemp()):
            p = system.default_workspace()
        self.assertTrue(p.endswith("Mon-Projet-Ndren") and os.path.isdir(p))


@unittest.skipIf(os.name == "nt", "faux serveur POSIX")
class VoieRapide(test_llm.FakeLlama):
    def test_phrase_courte_sans_modele(self):
        a = self._agent(False)
        d = tempfile.mkdtemp()
        try:
            gitops.run_tool(d, "init_repo")
            r = a.handle(d, "sauvegarde mon travail")
            self.assertEqual(r["engine"], "rules")
            self.assertEqual(a.server.state, "idle")          # le modèle n'a même pas été réveillé
            r = a.handle(d, "c'est quoi une sauvegarde ?")
            self.assertEqual(r["engine"], "llama")            # une question va au modèle
        finally:
            if a.server:
                a.server.stop()
            shutil.rmtree(d, ignore_errors=True)

    test_circuit_complet = test_vieille_version_sans_option = test_sans_binaire_mode_hors_ligne = None


if __name__ == "__main__":
    unittest.main()

import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from hushcrew.operations import cleanup


class Removal(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home),
                        XDG_CONFIG_HOME=str(self.home/".config"), HUSHCREW_DIR="", WARDLINE_DIR="")
        self.root = self.home/".hushcrew"
        self.make_workspace(self.root)

    def make_workspace(self, folder):
        folder.mkdir()
        db = sqlite3.connect(folder/"workspace.sqlite")
        db.execute("CREATE TABLE vault(id INTEGER PRIMARY KEY, salt BLOB, payload BLOB, version INTEGER)")
        db.close()
        (folder/"recovery").mkdir()
        (folder/"recovery/daily-2026-12-15.hcrew").write_bytes(cleanup.MAGIC+b"example")
        (folder/"restore.hcrew").write_bytes(cleanup.MAGIC+b"example")
        (folder/"worker.sqlite").touch()

    def launch(self, answer="DELETE"):
        # Redirect preference cleanup to the temporary home even on Windows.
        program = ("import runpy,sys; from pathlib import Path; "
                   "sys.platform='linux'; runpy.run_module('cleanup',run_name='__main__')")
        return subprocess.run([sys.executable, "-B", "-c", program], env=self.env,
                              cwd=Path(__file__).resolve().parents[1], input=answer+"\n",
                              text=True, capture_output=True, timeout=10)

    def test_confirmed(self):
        self.make_workspace(self.home/".wardline")
        pref = self.home/".config/rahasec/hushcrew.conf"
        pref.parent.mkdir(parents=True)
        pref.write_text("dark")
        (self.root/"alerts/app").mkdir(parents=True)
        self.assertNotEqual(self.launch("no").returncode, 0)
        self.assertTrue(pref.exists())
        self.assertTrue((self.root/"workspace.sqlite").exists())
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(pref.exists())
        self.assertFalse(self.root.exists())
        self.assertFalse((self.home/".wardline").exists())
        self.assertEqual(self.launch().returncode, 0)

    def test_custom_and_unrelated(self):
        custom = self.home/"other"
        self.make_workspace(custom)
        self.env["HUSHCREW_DIR"] = str(custom)
        keep = [custom/"notes.txt", self.root/"recovery/other.hcrew", self.root/"report.json"]
        for file in keep:
            file.write_text("user data")
        result = self.launch()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((custom/"workspace.sqlite").exists())
        for file in keep:
            self.assertEqual(file.read_text(),"user data")

    def test_remove_known_branch_vaults_and_keep_unrelated_files(self):
        branch = self.root / "spaces/b-east"
        branch.mkdir(parents=True)
        self.make_workspace(branch / "d-soc")
        self.make_workspace(branch / "d-legal")
        user_file = branch / "d-legal/keep.txt"
        user_file.write_text("outside the vault")
        self.assertEqual(self.launch().returncode, 0)
        self.assertFalse((branch / "d-soc").exists())
        self.assertFalse((branch / "d-legal/workspace.sqlite").exists())
        self.assertEqual(user_file.read_text(), "outside the vault")

    def test_busy_legacy_blocks_both(self):
        old = self.home/".wardline"
        self.make_workspace(old)
        db = sqlite3.connect(old/"worker.sqlite")
        try:
            db.execute("BEGIN IMMEDIATE")
            self.assertNotEqual(self.launch().returncode, 0)
            self.assertTrue((self.root/"workspace.sqlite").exists())
        finally:
            db.close()

    def test_unrecognized_vault(self):
        (self.root/"workspace.sqlite").write_bytes(b"other data")
        self.assertNotEqual(self.launch().returncode, 0)
        self.assertEqual((self.root/"workspace.sqlite").read_bytes(),b"other data")

    @unittest.skipIf(os.name=="nt", "Windows symlink creation requires developer mode")
    def test_link_refused(self):
        (self.home/".wardline").symlink_to(self.root, target_is_directory=True)
        self.assertNotEqual(self.launch().returncode, 0)
        self.assertTrue((self.root/"workspace.sqlite").exists())

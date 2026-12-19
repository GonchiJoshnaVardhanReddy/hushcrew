"""Exercise the packaged release and browser launcher with installed dependencies."""
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.request import urlopen
import venv
import zipfile

from distribution import build_web, setup_web


def local_deps(release, uv):
    venv.EnvBuilder(system_site_packages=True, with_pip=False).create(release/"env")


@contextmanager
def run_site(entry, home, port):
    env = dict(os.environ, HUSHCREW_DIR=str(home/"private"), HUSHCREW_NO_BROWSER="1")
    proc = subprocess.Popen([str(entry), "--port", str(port)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(180):
            if proc.poll() is not None:
                raise AssertionError(proc.stdout.read()[-700:])
            try:
                with urlopen(f"http://127.0.0.1:{port}/api/state",timeout=1) as response:
                    if b'"locked":true' in response.read():
                        break
            except OSError:
                time.sleep(.1)
        else:
            raise AssertionError("Installed app did not become ready")
        yield f"http://127.0.0.1:{port}"
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGINT)
        proc.communicate(timeout=15)


class WebInstall(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory(prefix="Web user ")))
        self.enterContext(patch.object(Path,"home",return_value=self.home))
        self.root=self.home/"apps"/"Hushcrew Web"
        archive=self.home/"test.zip"
        build_web.build(archive)
        with zipfile.ZipFile(archive) as z:
            self.assertIsNone(z.testzip())
            self.assertFalse(any(x.endswith((".sqlite",".key",".env",".hcrew")) for x in z.namelist()))
            with zipfile.ZipFile(build_web.ARCHIVE) as shipped:
                self.assertEqual({k:z.read(k) for k in z.namelist()},
                                 {k:shipped.read(k) for k in shipped.namelist()})
            z.extractall(self.home)
        self.source=self.home/"app"

    def test_owned_directories_and_launchers(self):
        self.root.mkdir(parents=True)
        marker=self.root/"workspace.sqlite"
        marker.write_bytes(b"leave alone")
        with self.assertRaises(SystemExit):
            setup_web.install(self.source,self.root,None)
        self.assertEqual(marker.read_bytes(),b"leave alone")
        text=setup_web.launch_text("a"*16,True)
        self.assertIn(r"env\Scripts\python.exe",text)
        self.assertIn("--web --open",text)
        with self.assertRaises(ValueError):
            setup_web.launch_text("../escape",True)

    def test_failed_release_leaves_previous_launcher(self):
        setup_web.ensure_owned(self.root)
        sentinel=self.root/"hushcrew"
        sentinel.write_text("old")
        with patch.object(setup_web,"provision",side_effect=RuntimeError("Offline")):
            with self.assertRaises(RuntimeError):
                setup_web.install(self.source,self.root,None)
        self.assertFalse(list((self.root/"releases").iterdir()))
        self.assertEqual(sentinel.read_text(),"old")

    @unittest.skipIf(os.name=="nt","Unix launcher")
    def test_local_install_launch_restart_and_conflict(self):
        with patch.object(setup_web,"provision",side_effect=local_deps) as packages:
            entry=setup_web.install(self.source,self.root,None)
            self.assertEqual(entry,setup_web.install(self.source,self.root,None))
            self.assertEqual(packages.call_count,1)
            (self.source/"start.py").write_text("# new release")
            with patch.object(setup_web,"provision",side_effect=RuntimeError("Offline")):
                with self.assertRaises(RuntimeError):
                    setup_web.install(self.source,self.root,None)
        shutil.rmtree(self.source)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1",0))
            port=listener.getsockname()[1]
        for _ in range(2):
            with run_site(entry,self.home,port) as url:
                with urlopen(url+"/assets/shift.js",timeout=3) as response:
                    self.assertIn(b"queue-workflow",response.read())
                with urlopen(url+"/",timeout=3) as page:
                    self.assertIn(b"hushcrew",page.read())
        entry.write_text("# existing shortcut")
        with patch.object(setup_web,"provision",side_effect=local_deps):
            release=next((self.root/"releases").iterdir())
            selected=setup_web.register(self.root,release.name)
            self.assertNotEqual(entry,selected)
            self.assertEqual(entry.read_text(),"# existing shortcut")

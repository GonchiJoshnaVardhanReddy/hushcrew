"""Exercise the packaged release and browser launcher with installed dependencies."""
from contextlib import contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re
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

from distribution import build_web, check_web, setup_web, manifest


class DevelopmentPackage(unittest.TestCase):
    def test_installer_pair_is_pinned_and_documented_separately(self):
        root = build_web.ROOT
        instructions = (root/"README.md").read_text(encoding="utf-8")
        pins = []
        for name in ("install.sh", "install.ps1"):
            data = (root/name).read_bytes().replace(b"\r\n", b"\n")
            text = data.decode()
            [rev] = re.findall(r"/hushcrew/([0-9a-f]{40})/downloads/web/hushcrew-web\.zip", text)
            [checksum] = re.findall(r"checksum\s*=\s*'([0-9a-f]{64})'", text)
            pins.append((rev, checksum))
            self.assertIn(sha256(data).hexdigest(), instructions)
        self.assertEqual(pins[0], pins[1])

    def test_development_zip_matches_clean_build_and_rejects_added_content(self):
        report = build_web.verify()
        self.assertEqual(report["package"], sha256(build_web.ARCHIVE.read_bytes()).hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)/"candidate.zip"
            shutil.copyfile(build_web.ARCHIVE, archive)
            with zipfile.ZipFile(archive, "a") as z:
                z.writestr("app/unexpected.txt", b"fictional")
            with self.assertRaisesRegex(ValueError, "members"):
                build_web.verify(archive)

    def test_incomplete_build_preserves_previous_zip_and_unchanged_build_is_idle(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)/"candidate.zip"
            digest = build_web.build(archive)
            saved = archive.stat().st_mtime_ns
            self.assertEqual(digest, build_web.build(archive))
            self.assertEqual(saved, archive.stat().st_mtime_ns)
            with patch.object(build_web, "ASSETS", ["missing.example"]):
                with self.assertRaises(FileNotFoundError):
                    build_web.build(archive)
            self.assertEqual(digest, sha256(archive.read_bytes()).hexdigest())

    def test_substituted_module_rejected_even_with_same_member_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp)/"candidate.zip"
            with zipfile.ZipFile(build_web.ARCHIVE) as source, zipfile.ZipFile(archive, "w") as target:
                for info in source.infolist():
                    data = source.read(info)
                    if info.filename == "app/start.py":
                        data = b"#" + data[1:]
                    target.writestr(info, data)
            with self.assertRaisesRegex(ValueError, "start.py"):
                build_web.verify(archive)


def local_deps(release, uv):
    venv.EnvBuilder(system_site_packages=True, with_pip=False).create(release/"env")
    wheel = setup_web.native_wheel(release/"app")
    if wheel:
        subprocess.run([release/"env/bin/python", "-m", "pip", "install", "--no-index",
                        "--no-deps", "--ignore-installed", wheel], check=True)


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
                self.assertEqual(sorted(z.namelist()), sorted(shipped.namelist()))
                for name in z.namelist():
                    self.assertTrue(z.read(name) == shipped.read(name), f"Rebuild web bundle for {name}")
            z.extractall(self.home)
        self.source=self.home/"app"

    def test_application_digest_uses_zip_order_on_every_platform(self):
        with zipfile.ZipFile(build_web.ARCHIVE) as package:
            self.assertEqual(check_web.application_id(package), setup_web.digest(self.source))
        for name in ("Zebra.txt", "aardvark.txt"):
            (self.source/name).write_bytes(name.encode())
        with zipfile.ZipFile(self.home/"order.zip", "w") as z:
            for file in self.source.rglob("*"):
                if file.is_file():
                    z.write(file, "app/"+file.relative_to(self.source).as_posix())
        with zipfile.ZipFile(self.home/"order.zip") as package:
            self.assertEqual(check_web.application_id(package), setup_web.digest(self.source))

    def test_native_targets_and_missing_wheel(self):
        for system, machine, libc, expected in [
                ("win-amd64", "AMD64", ("", ""), "win_amd64"),
                ("win-arm64", "ARM64", ("", ""), None),
                ("linux-x86_64", "x86_64", ("glibc", "2.34"), "linux_x86_64"),
                ("linux-x86_64", "x86_64", ("glibc", "2.33"), None),
                ("linux-x86_64", "x86_64", ("musl", "1.2"), None),
                ("linux-aarch64", "aarch64", ("glibc", "2.40"), None),
                ("macosx-15-arm64", "arm64", ("", ""), "macosx_11_0_arm64"),
                ("macosx-15-x86_64", "x86_64", ("", ""), None)]:
            with (self.subTest(system=system, libc=libc),
                    patch("distribution.setup_web.sysconfig.get_platform", return_value=system),
                    patch("distribution.setup_web.sys.platform", system.split("-")[0] if not system.startswith("macosx") else "darwin"),
                    patch("distribution.setup_web.platform.machine", return_value=machine),
                    patch("distribution.setup_web.platform.libc_ver", return_value=libc)):
                wheel = setup_web.native_wheel(self.source)
                if expected:
                    self.assertTrue(wheel.name.endswith(expected + ".whl"))
                else:
                    self.assertIsNone(wheel)
        with patch("distribution.setup_web.sysconfig.get_platform", return_value="win-amd64"):
            with self.assertRaisesRegex(RuntimeError, "Missing native"):
                setup_web.native_wheel(self.home/"empty")

    def test_release_boundaries(self):
        project = Path(__file__).resolve().parents[1]
        sources = {p.relative_to(project).as_posix() for p in (project/"hushcrew").rglob("*.py")}
        self.assertEqual(sources, set(manifest.WEB_MODULES) | set(manifest.DESKTOP_ONLY))
        self.assertTrue(set(manifest.WEB_MODULES).isdisjoint(manifest.DESKTOP_ONLY))
        shipped = {p.relative_to(self.source).as_posix() for p in self.source.rglob("*.py")}
        self.assertEqual(shipped, {*manifest.WEB_MODULES, "watch.py", "start.py"})
        self.assertFalse((self.source/"hushcrew/desktop").exists())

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

"""Verify the development ZIP, install it twice in an empty home, then reopen its launcher."""
import argparse
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from urllib.request import build_opener, ProxyHandler
import zipfile

from . import build_web, setup_web


def application_id(package):
    """Independent reference from canonical archive paths, including case and separators."""
    result = sha256()
    for name in sorted(n for n in package.namelist() if n.startswith("app/")):
        result.update(name[4:].encode()+b"\0"+sha256(package.read(name)).digest())
    return result.hexdigest()


def manager(bundle, work):
    """Fetch only the platform's hash-pinned runtime manager in the disposable test directory."""
    os_tag = {"win32": "win", "darwin": "mac", "linux": "linux"}[sys.platform]
    arch = {"arm64":"arm64", "aarch64":"arm64", "x86_64":"x64", "amd64":"x64"}[platform.machine().lower()]
    url, digest = (bundle/"tools"/f"{os_tag}-{arch}.txt").read_text().splitlines()
    subprocess.run([sys.executable, "-I", "-m", "pip", "--isolated", "install",
                    "--no-deps", "--no-index", "--disable-pip-version-check",
                    "--target", work/"runtime", f"{url}#sha256={digest}"], check=True, timeout=180)
    [uv] = [f for f in (work/"runtime").rglob("uv.exe" if os.name == "nt" else "uv") if f.is_file()]
    return uv


def locations(home):
    if os.name == "nt":
        root = home/"Local"/"Programs"/"HushcrewWeb"
        return root, root/"Hushcrew Web.cmd"
    if sys.platform == "darwin":
        return home/"Library/Application Support/HushcrewWeb", home/"Applications/Hushcrew Web.command"
    return home/".local/share/hushcrew-web", home/".local/bin/hushcrew"


@contextmanager
def launch(entry, env, app, existing):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    address = f"http://127.0.0.1:{port}"
    args = [os.environ["COMSPEC"], "/d", "/c", entry.name] if os.name == "nt" else [entry]
    server = subprocess.Popen(args, cwd=entry.parent, env=dict(env, HUSHCREW_PORT=str(port)),
                              stdin=subprocess.DEVNULL)
    try:
        client = build_opener(ProxyHandler({}))
        for _ in range(240):
            if server.poll() is not None:
                raise RuntimeError("Development launcher exited during startup")
            try:
                with client.open(address+"/api/state", timeout=2) as response:
                    state = json.load(response)
                break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("Development launcher did not become ready")
        if state != {"locked": True, "exists": existing}:
            raise RuntimeError("Unexpected workspace after opening the development launcher")
        for name in ("index.html", "app.js", "shift.js", "studio.js"):
            path = "/" if name == "index.html" else "/assets/"+name
            with client.open(address+path, timeout=5) as response:
                if response.read() != (app/"static"/name).read_bytes():
                    raise RuntimeError("Launcher served a different release")
        yield address
    finally:
        if server.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill", "/PID", str(server.pid), "/T", "/F"],
                               check=True, timeout=15)
            else:
                server.terminate()
        server.wait(timeout=15)


def check(uv=None, browser=False):
    with TemporaryDirectory(prefix="Hushcrew test ") as tmp:
        work = Path(tmp).resolve()
        archive = work/"candidate.zip"
        shutil.copyfile(build_web.ARCHIVE, archive)
        result = build_web.verify(archive)
        bundle = work/"bundle"
        with zipfile.ZipFile(archive) as package:
            expected = application_id(package)
            package.extractall(bundle)
        if setup_web.digest(bundle/"app") != expected:
            raise RuntimeError("Platform-specific or mismatched application identity")
        executable = Path(uv).resolve(strict=True) if uv else manager(bundle, work)
        home = work/"User"
        home.mkdir()
        root, entry = locations(home)
        env = {k:v for k,v in os.environ.items() if not k.startswith(("HUSHCREW_", "WARDLINE_", "UV_", "PYTHON"))}
        env.update(HOME=str(home), USERPROFILE=str(home), LOCALAPPDATA=str(home/"Local"),
                   HUSHCREW_DIR=str(work/"private"), HUSHCREW_NO_BROWSER="1")
        for _ in range(2):
            subprocess.run([sys.executable, "-I", "-B", bundle/"setup_web.py", executable],
                           cwd=work, env=env, check=True, timeout=360)
            [release] = (root/"releases").iterdir()
            if (release.name != expected[:16] or (release/".ready").read_text() != expected
                    or setup_web.digest(release/"app") != expected or not entry.is_file()):
                raise RuntimeError("Installed application differs from the candidate")
        shutil.rmtree(bundle)
        with launch(entry, env, release/"app", False) as url:
            if browser:
                sys.path.insert(0, str(build_web.ROOT/"tests"))
                from check_browser import exercise
                exercise(url)
        with launch(entry, env, release/"app", browser):
            pass
        return dict(result, application=expected, platform=sys.platform, browser=browser,
                    installs=2, launches=2, published=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uv", help="Use this installed uv instead of the pinned bootstrap manager")
    parser.add_argument("--browser", action="store_true", help="Run the fictional Playwright owner walkthrough")
    options = parser.parse_args()
    print(json.dumps(check(options.uv, options.browser), sort_keys=True))

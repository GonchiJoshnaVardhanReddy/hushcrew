"""Install the verified web bundle per user. Never place or delete a workspace here."""
import hashlib
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

MARKER = "Hushcrew Web by RahaSec v1"
REQUIRED = {"start.py", "app.py", "requirements.txt", "static/index.html", "static/shift.js"}


def folder():
    if os.name == "nt":
        return Path(os.environ["LOCALAPPDATA"])/"Programs"/"HushcrewWeb"
    if sys.platform == "darwin":
        return Path.home()/"Library"/"Application Support"/"HushcrewWeb"
    return Path.home()/".local"/"share"/"hushcrew-web"


def linked(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def ensure_owned(root):
    marker = root/".installed"
    if not root.is_absolute() or linked(root) or linked(marker):
        raise SystemExit("Choose an independent application folder.")
    if root.exists():
        if not marker.is_file() or marker.read_text() != MARKER:
            raise SystemExit(f"Unrecognized folder {root}. Nothing was overwritten.")
    else:
        root.mkdir(mode=0o700, parents=True)
        marker.write_text(MARKER)
    if linked(root/"releases"):
        raise SystemExit("Cannot use a linked releases folder.")
    (root/"releases").mkdir(mode=0o700, exist_ok=True)


def digest(source):
    files = sorted(p for p in source.rglob("*") if p.is_file() and "__pycache__" not in p.parts)
    if not REQUIRED <= {p.relative_to(source).as_posix() for p in files}:
        raise SystemExit("Incomplete Hushcrew application bundle.")
    result = hashlib.sha256()
    for path in files:
        result.update(path.relative_to(source).as_posix().encode()+b"\0")
        result.update(hashlib.sha256(path.read_bytes()).digest())
    return result.hexdigest()


def launch_text(version, windows):
    if not re.fullmatch(r"[a-f0-9]{16}", version):
        raise ValueError("Invalid release ID")
    if windows:
        return ("@echo off\r\nsetlocal DisableDelayedExpansion\r\n"
                f'set "HC=%~dp0releases\\{version}"\r\n'
                '"%HC%\\env\\Scripts\\python.exe" -E -s -B "%HC%\\app\\start.py" --web --open\r\n'
                'if errorlevel 1 pause\r\n')
    return ('#!/bin/sh\nset -eu\n'
            'base=$(CDPATH= cd -P "$(dirname "$0")" && pwd)\n'
            f'release="$base/releases/{version}"\n'
            'exec "$release/env/bin/python" -E -s -B "$release/app/start.py" --web --open "$@"\n')


def atomic_text(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(text.encode("utf-8"))
    source = Path(temp.name)
    try:
        source.chmod(0o700)
        source.replace(path)
    finally:
        source.unlink(missing_ok=True)


def register(root, version):
    entry = root/("Hushcrew Web.cmd" if os.name == "nt" else "hushcrew")
    atomic_text(entry, launch_text(version, os.name == "nt"))
    if os.name == "nt":
        # The Windows bootstrap adds a Start menu shortcut after this command succeeds.
        return entry
    if sys.platform == "darwin":
        link = Path.home()/"Applications"/"Hushcrew Web.command"
    else:
        link = Path.home()/".local"/"bin"/"hushcrew"
    link.parent.mkdir(parents=True, exist_ok=True)
    text = '#!/bin/sh\n# '+MARKER+'\nexec '+shlex.quote(str(entry))+' "$@"\n'
    if linked(link) or (link.exists() and (not link.is_file() or link.read_bytes()!=text.encode())):
        print(f"Left existing launcher {link} untouched.")
        return entry
    atomic_text(link, text)
    return link


def verify(release):
    python = release/"env"/("Scripts/python.exe" if os.name == "nt" else "bin/python")
    test = ("from importlib.metadata import version\nfrom pathlib import Path\n"
            "for line in Path('requirements.txt').read_text().splitlines():\n"
            "    if line.strip():\n"
            "        name,pin=line.split('==')\n"
            "        if version(name)!=pin: raise SystemExit('Wrong version of '+name)\n"
            "import app, mcp, jwt, watch\n")
    subprocess.run([python, "-E", "-s", "-B", "-c", test], cwd=release/"app", check=True)


def provision(release, uv):
    env = {k:v for k,v in os.environ.items() if not k.startswith(("UV_","PIP_","PYTHON"))}
    env.update(UV_LINK_MODE="copy", UV_NO_PROGRESS="1")
    subprocess.run([sys.executable, "-I", "-m", "venv", "--without-pip", release/"env"],
                   check=True, env=env)
    python = release/"env"/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    subprocess.run([uv, "pip", "install", "--no-config", "--no-python-downloads",
                    "--only-binary", ":all:", "--python", python, "--default-index",
                    "https://pypi.org/simple", "-r", release/"app"/"requirements.txt"],
                   env=env, check=True)


def install(source, root, uv):
    checksum = digest(source)
    ensure_owned(root)
    version = checksum[:16]
    target = root/"releases"/version
    if linked(target):
        raise SystemExit("Refusing a linked release.")
    if target.exists():
        if not (target/".ready").is_file() or (target/".ready").read_text()!=checksum:
            raise SystemExit(f"Incomplete installation in {target}. Finish or move it aside and retry.")
        if digest(target/"app") != checksum:
            raise SystemExit("Installed files changed. Move the modified release aside and reinstall.")
        verify(target)
    else:
        target.mkdir(mode=0o700)
        try:
            shutil.copytree(source, target/"app", ignore=shutil.ignore_patterns("__pycache__"))
            provision(target, uv)
            verify(target)
            (target/".ready").write_text(checksum)
        except BaseException:
            # Only remove the new, unpublished directory created by this attempt.
            shutil.rmtree(target, ignore_errors=True)
            raise
    return register(root, version)


if __name__ == "__main__":
    source = Path(__file__).resolve().parent/"app"
    path = install(source, folder(), Path(sys.argv[1]).resolve(strict=True))
    print(f"Installed. Reopen with {path}")

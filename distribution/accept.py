"""Run only on clean disposable GitHub-hosted runners. No deployment or live accounts."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
VERSION=json.loads((ROOT/"package.json").read_text())["version"]
OUT=ROOT/"downloads"/VERSION
LABEL="hushcrew-"+VERSION


def run(*cmd, cwd=ROOT):
    print("Running",*cmd,flush=True)
    subprocess.run(cmd,cwd=cwd,check=True,timeout=480)


def verify(name):
    file=OUT/(LABEL+name)
    records=(OUT/(LABEL+"-SHA256.txt")).read_text().splitlines()
    expected=[line.split("  ")[0] for line in records if line.endswith("  "+file.name)]
    if expected!=[hashlib.sha256(file.read_bytes()).hexdigest()]:
        raise RuntimeError("Missing or mismatched package checksum")
    return file


def exercise(app,py,release):
    run(py,"-E","-s","-B",app/"check_install.py")
    for path in app.rglob("*.py"):
        if path.name=="check_install.py":
            continue
        if path.read_bytes().replace(b"\r\n",b"\n")!=(release/path.relative_to(app)).read_bytes().replace(b"\r\n",b"\n"):
            raise RuntimeError("Installer differs from the published source for "+str(path.relative_to(app)))
    run(py,"-m","unittest","discover","-s","tests",cwd=release)
    run(py,"tests/check_native.py",cwd=release)
    run(py,"tests/rehearse.py",cwd=release)


def main():
    if os.environ.get("GITHUB_ACTIONS")!="true" or os.environ.get("RUNNER_ENVIRONMENT")!="github-hosted":
        raise SystemExit("Use the Desktop acceptance workflow on a disposable hosted runner.")
    with tempfile.TemporaryDirectory(prefix="Hushcrew acceptance ") as tmp:
        # macOS gives us /var/folders via a symlink. Resolve only the fresh
        # temporary directory, never an operator-supplied workspace.
        work=Path(tmp).resolve(strict=True)
        # Compare the frozen native installer with the corresponding release,
        # including its tests. The current web source runs in a separate job.
        with zipfile.ZipFile(verify("-Source.zip")) as archive:
            archive.extractall(work/"source")
        release=work/"source"/"hushcrew"
        if json.loads((release/"package.json").read_text())["version"] != VERSION:
            raise RuntimeError("Unexpected desktop source version")
        os.environ["HUSHCREW_DIR"]=str(work/"workspace")
        if sys.platform=="win32":
            root=Path(os.environ["LOCALAPPDATA"])/"Programs"/"hushcrew"
            if root.exists():
                raise RuntimeError("Expected a clean runner")
            try:
                run(verify("-Setup.exe"),"/S")
            except subprocess.CalledProcessError:
                # Repeat the same installer in a console to collect diagnostics.
                with zipfile.ZipFile(verify("-Windows.zip")) as archive:
                    archive.extractall(work)
                subprocess.run(["cmd.exe","/d","/c","Install hushcrew.cmd","/installer"],
                               cwd=work/"hushcrew Windows",timeout=360)
                raise
            py,=root.glob("runtime-*/env/Scripts/python.exe")
            link=Path(os.environ["APPDATA"])/"Microsoft/Windows/Start Menu/Programs/hushcrew Desktop/hushcrew.lnk"
            if not link.is_file():
                raise RuntimeError("Missing Start menu entry")
            exercise(root/"app",py,release)
            return
        home=work/"Home"
        home.mkdir()
        os.environ["HOME"]=str(home)
        if sys.platform=="darwin":
            run("unzip","-q",verify("-macOS.zip"),"-d",work)
            base=home/"Library/Application Support/hushcrew Desktop"
            app=home/"Applications/hushcrew.app/Contents/Resources/app"
            source=work/"hushcrew Mac"
            installer=source/"Install hushcrew.command"
            remove=source/"Uninstall hushcrew.command"
        else:
            run("tar","-xzf",verify("-Linux.tar.gz"),"-C",work)
            base=home/".local/share/hushcrew-desktop"
            app=base/"app"
            installer=work/"hushcrew-Linux/install.sh"
            remove=installer.with_name("uninstall.sh")
        run("sh",installer)
        py,=base.glob("runtime-*/env/bin/python")
        exercise(app,py,release)
        subprocess.run(["sh",remove],input="D\nDELETE\n",text=True,check=True,timeout=60)
        if (work/"workspace/workspace.sqlite").exists():
            raise RuntimeError("Workspace removal incomplete")
        if base.exists() or app.exists():
            raise RuntimeError("Uninstall incomplete")


if __name__=="__main__":
    main()

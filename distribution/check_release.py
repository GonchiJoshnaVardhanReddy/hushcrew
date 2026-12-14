"""Linux CI smoke test. Requires original dependencies in the current system Python."""
from pathlib import Path
import hashlib, json, os, plistlib, re, subprocess, sys, tarfile, tempfile, time, zipfile

output = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[2]
release = "hushcrew-0.11.1"
python = sys.executable
def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def static_checks():
    for record in (output/(release+"-SHA256.txt")).read_text().splitlines():
        sha,name=record.split("  ")
        assert digest(output/name)==sha, name
        if name.endswith(".exe"):
            image=(output/name).read_bytes()
            assert image.startswith(b"MZ") and b"NullsoftInst" in image
            pos=int.from_bytes(image[60:64],"little")
            assert image[pos:pos+4]==b"PE\0\0"
        elif name.endswith(".zip"):
            with zipfile.ZipFile(output/name) as z:
                assert z.testzip() is None
                assert not any(".hcrew" in item or ".sqlite" in item or "__pycache__" in item or ".venv/" in item for item in z.namelist())
        elif name.endswith(".tar.gz"):
            with tarfile.open(output/name) as t:
                assert t.getmember("hushcrew-Linux/install.sh").mode & 0o111
    with zipfile.ZipFile(output/(release+"-macOS.zip")) as z:
        folder="hushcrew Mac/hushcrew.app/Contents/"
        plist=plistlib.loads(z.read(folder+"Info.plist"))
        for item in ("hushcrew Mac/Install hushcrew.command","hushcrew Mac/Uninstall hushcrew.command",
                     folder+"MacOS/"+plist["CFBundleExecutable"]):
            assert z.getinfo(item).external_attr >> 16 & 0o111
        assert z.read(folder+"Resources/"+plist["CFBundleIconFile"]).startswith(b"icns")
    with zipfile.ZipFile(output/(release+"-Windows.zip")) as z:
        names=z.namelist()
        for module in ("cleanup.py","recovery.py","signin.py","notifications.py","watch.py","OPERATIONS.md","alerts.py","planning.py"):
            assert any(name.endswith("/"+module) for name in names),module
        assert z.read("hushcrew Windows/hushcrew.ico").startswith(b"\x00\x00\x01\x00")
        for name in names:
            if name.endswith(".py"): compile(z.read(name),name,"exec")
            if not name.endswith(".cmd"): continue
            data=z.read(name).decode("ascii")
            assert "\r\n" in data and not re.search(r"__[A-Z0-9_]+__",data)
            labels=set(re.findall(r"(?im)^:([a-z0-9]+)",data))
            assert set(re.findall(r"(?i)goto :([a-z0-9]+)",data)) <= labels
        assert "UninstallString" in z.read("hushcrew Windows/register.py").decode()
    print("Checksums, archive integrity, Windows resources, macOS property list and executable modes OK.")

def test(work):
    home=work/"Desktop User"
    home.mkdir()
    workspace=home/".hushcrew"
    db=workspace/"workspace.sqlite"
    env=dict(os.environ, HOME=str(home), HUSHCREW_DIR=str(workspace), QT_QPA_PLATFORM="offscreen",
             XDG_DATA_HOME=str(home/".local/share"),TMPDIR=str(work))
    def run(*cmd,expect=True):
        result=subprocess.run(cmd,env=env,cwd=work,text=True,capture_output=True,timeout=40)
        assert (result.returncode==0) == expect, (cmd,result.stdout,result.stderr)
        return result.stdout+result.stderr
    def launch(launcher,create,uninstall,app):
        req={"action":"unlock","data":{"password":"test workspace only","create":create}}
        result=subprocess.run([python,"-E","-s","-B",app/"engine.py"],input=json.dumps(req)+"\n",env=env,
                    cwd=work,capture_output=True,text=True,timeout=25,check=True)
        assert "state" in json.loads(result.stdout)["result"]
        with (work/"desktop.log").open("wb") as log:
            proc=subprocess.Popen([launcher],env=env,cwd=work,stdout=log,stderr=subprocess.STDOUT)
            try:
                for _ in range(80):
                    if proc.poll() is not None: raise Exception((work/"desktop.log").read_text())
                    if subprocess.run([python,app/"start.py","--check-idle"],env=env,capture_output=True).returncode:
                        break
                    time.sleep(.1)
                else:raise RuntimeError("Native window did not acquire the workspace. "+(work/"desktop.log").read_text()[-600:])
                time.sleep(1.8)
                assert proc.poll() is None,(work/"desktop.log").read_text()
                assert "busy" in run(*uninstall,expect=False)
            finally:
                if proc.poll() is None:proc.terminate()
                proc.wait(timeout=8)
                for _ in range(60):
                    if not subprocess.run([python,app/"start.py","--check-idle"],env=env,capture_output=True).returncode:break
                    time.sleep(.1)
                else:raise RuntimeError("Worker did not release the lock after the window quit")
    run("tar","xzf",output/(release+"-Linux.tar.gz"))
    src=work/"hushcrew-Linux"
    base=home/".local/share/hushcrew-desktop"
    menu=home/".local/share/applications"
    install=["sh",src/"install.sh","--system-python",python]
    remove=[base/"uninstall.sh","--yes"]
    base.mkdir(parents=True)
    (base/"keep-me").write_text("test")
    run(*install,expect=False)
    run("sh",src/"uninstall.sh","--yes",expect=False)
    assert (base/"keep-me").read_text()=="test"
    (base/"keep-me").unlink()
    base.rmdir()
    # Replace only the download client in a temporary, isolated PATH. No network.
    mock=work/"mock"
    mock.mkdir()
    curl=mock/"curl"
    curl.write_text('#!/bin/sh\nwhile [ "$1" != --output ]; do shift; done\nprintf invalid > "$2"\n')
    curl.chmod(0o700)
    path=env["PATH"]
    env["PATH"]=str(mock)+os.pathsep+path
    assert "checksum did not match" in run("sh",src/"install.sh",expect=False)
    env["PATH"]=path
    assert not list(base.glob("runtime-*/.setup")) and not (base/"app").exists()
    run("sh",src/"uninstall.sh","--yes")
    run(*install)
    misplaced=base/"workspace.sqlite"
    misplaced.write_bytes(b"marker")
    run(*remove,expect=False)
    assert misplaced.read_bytes()==b"marker"
    misplaced.unlink()
    assert len(list(menu.glob("*.desktop")))==2
    run("desktop-file-validate",*menu.glob("*.desktop"))
    launch(base/"hushcrew",True,remove,base/"app")
    original=digest(db)
    run(*install)
    assert digest(db)==original
    run(*remove)
    assert not base.exists() and not list(menu.glob("*.desktop")) and digest(db)==original
    run(*install)
    launch(base/"hushcrew",False,remove,base/"app")
    run(*remove)
    assert digest(db)==original
    print("Linux install, menu, native launch, workspace creation, in-use refusal, upgrade, uninstall, reinstall and unlock OK.")

    run("unzip","-q",output/(release+"-macOS.zip"))
    folder=work/"hushcrew Mac"
    program=home/"Applications/hushcrew.app"
    macremove=[home/"Applications/Uninstall hushcrew.command","--yes"]
    run(folder/"Install hushcrew.command","--system-python",python)
    assert (program/"Contents/MacOS/hushcrew").is_file()
    launch(program/"Contents/MacOS/hushcrew",False,macremove,program/"Contents/Resources/app")
    run(*macremove)
    assert not program.exists() and not (home/"Library/Application Support/hushcrew Desktop").exists()
    assert not macremove[0].is_symlink() and digest(db)==original
    print("Mac install, launch and remove shell paths OK in Linux simulation. No macOS UI tested.")

    deb=output/"hushcrew_0.11.1_all.deb"
    if deb.exists():
        run("dpkg-deb","--info",deb)
        run("dpkg-deb","-x",deb,work/"deb")
        run("desktop-file-validate",work/"deb/usr/share/applications/hushcrew.desktop")
        entry=work/"deb/usr/bin/hushcrew"
        app=work/"deb/usr/share/hushcrew"
        assert os.access(entry,os.X_OK)
        # Relocate only the system prefix inside a disposable package extraction.
        entry.write_text(entry.read_text().replace("app=/usr/share/hushcrew",'app="'+str(app)+'"'))
        priv=next(p for p in entry.read_text().splitlines() if p.startswith("runtime=")).split("hushcrew-deb/")[-1].rstrip('"')
        runtime=home/".local/share/hushcrew-deb"/priv
        run("sh",app/"bootstrap.sh",app,runtime,"linux","--system-python",python)
        remove=[entry,"--remove-runtime"]
        launch(entry,False,remove,app)
        cancelled=subprocess.run([entry,"--purge-data"],env=env,input="cancel\n",text=True,capture_output=True)
        assert cancelled.returncode and digest(db)==original and runtime.exists()
        subprocess.run([entry,"--purge-data"],env=env,input="DELETE\n",text=True,check=True)
        assert not runtime.exists() and not workspace.exists()
        print("Debian package extract, desktop registration file, relocated launch and private runtime removal OK.")

if __name__=="__main__":
    static_checks()
    with tempfile.TemporaryDirectory(dir=output) as tmp:
        test(Path(tmp))

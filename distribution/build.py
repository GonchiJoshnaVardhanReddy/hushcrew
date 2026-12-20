"""Build hushcrew network installers on a POSIX computer with Python 3.12."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, os, plistlib, re, shutil, stat, subprocess, sys, tarfile, zipfile

from manifest import WEB_MODULES, DESKTOP_ONLY

HERE=Path(__file__).resolve().parent
SRC=HERE.parent
VER="0.11.1"
LABEL="hushcrew-"+VER
OUT=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else SRC.parent
OUT.mkdir(exist_ok=True, parents=True)
REQUIREMENTS=(SRC/"requirements.txt").read_bytes()+(SRC/"desktop-requirements.txt").read_bytes()
RT=hashlib.sha256(b"3.12.16:"+REQUIREMENTS).hexdigest()[:12]
UV=json.loads((HERE/"uv.json").read_text())
REPLACE={"VERSION":VER,"RUNTIME":RT}
for key,mask in (("LNX64","manylinux2014_x86"),("LNARM","manylinux2014_aar"),
                 ("MAC64","macosx_10"),("MACARM","macosx_11"),("WIN64","win_amd64"),("WINARM","win_arm64")):
    [row]=[v for k,v in UV.items() if mask in k]
    assert row["url"].startswith("https://files.pythonhosted.org/packages/") and re.fullmatch("[a-f0-9]{64}",row["sha"])
    REPLACE[key+"_URL"]=row["url"]
    REPLACE[key+"_SHA"]=row["sha"]
MODULES = [
    "start.py", "watch.py", "desktop.py", "cleanup.py", "engine.py",
    "requirements.txt", "desktop-requirements.txt",
    "documents/HELP.md", "documents/OPERATIONS.md",
    *WEB_MODULES, *DESKTOP_ONLY,
]
ASSETS="members.js members.css coast.js coast.css shift.js shift.ts glass.css glass.js lora-welcome.png folds.jpg marks.png marks.json crew.png sky.png Inter_400Regular.ttf Inter_700Bold.ttf Lucide-LICENSE.txt OFL.txt app.js crew.js drawing.js harbor.css harbor.js icons.js index.html sky.js studio.css studio.js style.css team.js hushcrew.png".split()
def cp(src, dest, files):
    dest.mkdir(exist_ok=True,parents=True)
    for name in files:
        (dest/name).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(src/name,dest/name)

def template(file, dest):
    data=(HERE/file).read_text(encoding="utf-8")
    for key, value in REPLACE.items():
        data=data.replace("__"+key+"__",value)
    assert not re.search(r"__[A-Z0-9_]+__",data), file
    dest.parent.mkdir(exist_ok=True,parents=True)
    if file.endswith(".cmd"):
        data=data.replace("\n","\r\n")
    dest.write_bytes(data.encode())
    if file.endswith((".sh",".command")):
        dest.chmod(0o755)
        subprocess.run(["sh","-n",dest],check=True)

def payload(path, platform):
    cp(SRC,path,MODULES)
    cp(SRC/"static",path/"static",[f for f in ASSETS if not f.endswith((".js",".html",".css",".ts")) and f not in ("crew.png","sky.png")])
    cp(HERE,path,["check_install.py"])
    (path/"hushcrew.release").write_text(f"hushcrew Desktop {platform} v1\n")

def info(root, name):
    cp(SRC,root,["INSTALL.md"])
    cp(SRC/"documents",root,["HELP.md","OPERATIONS.md"])
    (root/"READ ME FIRST.txt").write_text((HERE/(name+".txt")).read_text()+"\n"+(HERE/"common.txt").read_text(),encoding="utf-8")

def archive(root,name):
    archive=OUT/(name+".zip")
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED,compresslevel=9) as z:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                z.write(p,p.relative_to(root.parent))
    return archive

def deb(root):
    data=root/"usr"/"share"
    app=data/"hushcrew"
    payload(app,"linux")
    (app/"system-qt").touch()
    template("bootstrap.sh",app/"bootstrap.sh")
    template("deb.sh",root/"usr/bin/hushcrew")
    info(data/"doc/hushcrew","deb")
    icon=data/"icons/hicolor/256x256/apps"
    cp(SRC/"static",icon,["hushcrew.png"])
    desktop=data/"applications"/"hushcrew.desktop"
    desktop.parent.mkdir(parents=True)
    desktop.write_text("""[Desktop Entry]
Type=Application
Name=hushcrew
Comment=hushcrew by rahasec
Icon=hushcrew
Exec=/usr/bin/hushcrew
Terminal=false
Categories=Utility;
StartupNotify=false
""")
    if shutil.which("desktop-file-validate"):
        subprocess.run(["desktop-file-validate",desktop],check=True)
    (root/"DEBIAN").mkdir()
    size=sum((p.stat().st_size+1023)//1024 for p in root.rglob("*") if p.is_file())
    (root/"DEBIAN/control").write_text(f"""Package: hushcrew
Version: {VER}
Architecture: all
Maintainer: rahasec <maintainer@rahasec.invalid>
Section: utils
Priority: optional
Installed-Size: {size}
Depends: ca-certificates, curl, unzip, coreutils, diffutils, findutils, libc6 (>= 2.28), libx11-6, libxext6, libxss1, libxft2, libxrender1, xdg-utils, python3 (>= 3.10), python3-pyside6.qtwidgets | python3-pyside2.qtwidgets, zenity
Description: hushcrew local security desk
 Native Qt security workspace for one local owner.
 First launch downloads a private Python runtime per user.
 Supported architectures are amd64 and arm64 with glibc.
""")
    for p in [root,*root.rglob("*")]:
        p.chmod(0o755 if p.is_dir() or p.stat().st_mode & stat.S_IXUSR else 0o644)
    output=OUT/f"hushcrew_{VER}_all.deb"
    subprocess.run(["dpkg-deb","-Zxz","--root-owner-group","--build",root,output],check=True,env=dict(os.environ,TMPDIR=str(root.parent)))
    return output

def build(work):
    files=[]
    windows=work/"hushcrew Windows"
    payload(windows/"app","windows")
    info(windows,"windows")
    cp(HERE,windows,["hushcrew.ico"])
    for src,dest in (("install.cmd","Install hushcrew.cmd"), ("uninstall.cmd","Uninstall hushcrew.cmd"),
                     ("open.cmd","Open hushcrew.cmd"),("register.py","register.py")):
        template(src,windows/dest)
    files.append(archive(windows,LABEL+"-Windows"))

    nsis=shutil.which("makensis")
    if nsis:
        setup=OUT/(LABEL+"-Setup.exe")
        subprocess.run([nsis,"-V2","-NOCD",f"-DPAYLOAD={windows}",f"-DDEST={setup}",
                        f"-DVERSION={VER}",str(HERE/"setup.nsi")],check=True)
        files.append(setup)
    else:
        print("Install NSIS to also build the single-file Windows installer.")

    mac=work/"hushcrew Mac"
    contents=mac/"hushcrew.app"/"Contents"
    resources=contents/"Resources"
    payload(resources/"app","mac")
    cp(HERE,resources,["hushcrew.icns"])
    template("mac.sh",contents/"MacOS/hushcrew")
    for verb in ("Install","Uninstall"):
        template("setup-unix.sh",mac/(verb+" hushcrew.command"))
    template("bootstrap.sh",mac/"bootstrap.sh")
    plist=dict(CFBundleName="hushcrew",CFBundleDisplayName="hushcrew",CFBundleExecutable="hushcrew",
               CFBundleIdentifier="com.rahasec.hushcrew",CFBundleIconFile="hushcrew.icns",
               CFBundleInfoDictionaryVersion="6.0", CFBundlePackageType="APPL",
               CFBundleShortVersionString=VER,CFBundleVersion=VER, LSMinimumSystemVersion="13.0",
               NSHighResolutionCapable=True,LSApplicationCategoryType="public.app-category.utilities")
    (contents/"Info.plist").write_bytes(plistlib.dumps(plist))
    info(mac,"mac")
    files.append(archive(mac,LABEL+"-macOS"))

    linux=work/"hushcrew-Linux"
    payload(linux/"app","linux")
    info(linux,"linux")
    template("setup-unix.sh",linux/"install.sh")
    template("setup-unix.sh",linux/"uninstall.sh")
    template("linux.sh",linux/"hushcrew")
    template("bootstrap.sh",linux/"bootstrap.sh")
    cp(HERE,linux,["menu.py"])
    files.append(OUT/(LABEL+"-Linux.tar.gz"))
    with tarfile.open(files[-1],"w:gz") as t:
        def normalize(m):
            m.uid=m.gid=0
            m.uname=m.gname="root"
            return m
        t.add(linux,arcname=linux.name,filter=normalize)
    if shutil.which("dpkg-deb"):
        files.append(deb(work/"deb"))
    source=work/"hushcrew"
    cp(SRC,source,MODULES+["package.json","package-lock.json","tools/__init__.py","tools/evaluate_memory.py","Open-hushcrew.bat","Open-hushcrew.command","INSTALL.md","install.ps1","install.sh"])
    (source/"Open-hushcrew.command").chmod(0o755)
    cp(SRC/"static",source/"static",ASSETS)
    for folder,extensions in (("tests",[".py",".js",".json",".mjs"]),("examples",[".py",".js"]),("docs",[".html"]),
                               ("distribution",[".service",".nsi",".js",".sh",".command",".txt",".cmd",".json",".ico",".icns",".py"])):
        root=SRC/folder
        cp(root,source/folder,[p.name for p in root.iterdir() if p.is_file() and p.suffix in extensions and not p.name.startswith("Wardline") and p.name!="terminal.command"])
    cp(SRC,source,["README.md", "Cargo.lock", "Cargo.toml", "rust/recall/Cargo.toml",
                   "rust/recall/README.md", "rust/recall/pyproject.toml", "rust/recall/src/lib.rs", "downloads/web/hushcrew-web.zip"])
    cp(SRC/"documents", source/"documents",
       [p.name for p in (SRC/"documents").iterdir() if p.suffix in (".md",".pdf")])
    for wheel in json.loads((HERE/"recall.json").read_text())["wheels"]:
        cp(SRC,source,["downloads/web/wheels/"+wheel])
    cp(SRC/"docs/screens",source/"docs/screens",[p.name for p in (SRC/"docs/screens").iterdir() if p.suffix in (".jpg",".png")])
    files.append(archive(source,LABEL+"-Source"))
    sums="".join(hashlib.sha256(f.read_bytes()).hexdigest()+"  "+f.name+"\n" for f in files)
    (OUT/(LABEL+"-SHA256.txt")).write_text(sums)
    print(sums)
if __name__=="__main__":
    with TemporaryDirectory(dir=OUT) as work:
        build(Path(work))

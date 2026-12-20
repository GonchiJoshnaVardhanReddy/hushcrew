"""Register only this user's installation. No admin rights are required."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import winreg

source = Path(__file__).resolve().parent
root = Path(os.environ["LOCALAPPDATA"])/"Programs"/"hushcrew"
menu = Path(os.environ["APPDATA"])/"Microsoft"/"Windows"/"Start Menu"/"Programs"/"hushcrew Desktop"
uninstall = root/"Uninstall hushcrew.cmd"
app = root/"app"
key_path = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\hushcrewDesktop"
if (root/"hushcrew.install").read_text().strip() != "hushcrew Desktop Windows v1":
    raise SystemExit("Not a hushcrew program folder.")
if menu.exists() and (not (menu/"hushcrew.install").is_file() or
                     (menu/"hushcrew.install").read_text().strip() != "hushcrew Desktop Windows v1"):
    raise SystemExit("A different Start menu folder uses this name.")
try:
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
        if Path(winreg.QueryValueEx(key,"InstallLocation")[0]) != root:
            raise SystemExit("A different hushcrew installation is registered.")
except FileNotFoundError:
    pass
# Require explicit re-enrollment after a runtime change.
if (app/"signin.py").is_file() or (app/"hushcrew/operations/signin.py").is_file():
    import sys
    sys.path.insert(0,str(source/"app"))
    from hushcrew.operations import signin
    signin.remove(uninstall=True)
with tempfile.TemporaryDirectory(dir=root) as tmp:
    tmp = Path(tmp)
    shutil.copytree(source/"app", tmp/"new")
    for file in ("Uninstall hushcrew.cmd", "hushcrew.ico", "Open hushcrew.cmd"):
        shutil.copyfile(source/file, root/file)
    menu.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root/"hushcrew.install",menu/"hushcrew.install")
    for name, target in (("hushcrew","Open hushcrew.cmd"), ("Uninstall hushcrew",uninstall.name)):
        env = dict(os.environ, WL_LINK=str(menu/(name+".lnk")),
                   WL_TARGET=str(Path(os.environ["PY"]).with_name("pythonw.exe")) if name=="hushcrew" else str(root/target),
                   WL_ARGS=f'-E -s -B "{app / "desktop.py"}"' if name=="hushcrew" else "",
                   WL_ICON=str(root/"hushcrew.ico"), WL_WORK=str(root))
        script = ("$ErrorActionPreference='Stop'; $s=New-Object -ComObject WScript.Shell; "
                  "$l=$s.CreateShortcut($env:WL_LINK); $l.TargetPath=$env:WL_TARGET; if($env:WL_ARGS){$l.Arguments=$env:WL_ARGS}; "
                  "$l.IconLocation=$env:WL_ICON+',0'; $l.WorkingDirectory=$env:WL_WORK; $l.Save()")
        subprocess.run([os.environ["PWS"],"-NoProfile","-NonInteractive","-Command",script],env=env,check=True)
    cmd = Path(os.environ["SystemRoot"])/"System32"/"cmd.exe"
    values = {"DisplayName":"hushcrew","DisplayVersion":"__VERSION__","Publisher":"rahasec",
              "DisplayIcon":str(root/"hushcrew.ico"),"InstallLocation":str(root),
              "UninstallString":f'"{cmd}" /d /s /c ""{uninstall}""'}
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
        for name,value in values.items():
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        for name in ("NoModify","NoRepair"):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 1)
    if app.exists():
        app.rename(tmp/"old")
    try:
        (tmp/"new").rename(app)
    except OSError:
        if (tmp/"old").exists():
            (tmp/"old").rename(app)
        raise

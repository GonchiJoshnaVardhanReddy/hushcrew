"""User-authorized Windows sign-in for the installed Hushcrew desktop."""
import os
from pathlib import Path
import sys
import tempfile

from domain import require

LABEL="Hushcrew background reviews"
ENTROPY=b"hushcrew-signin-v1"
ROOT=Path(__file__).resolve().parent.parent
BUNDLE=ROOT/"hushcrew-signin.bin"


def supported():
    return installed() and not os.getenv("HUSHCREW_BRANCH") and not os.getenv("HUSHCREW_DIR") and not os.getenv("WARDLINE_DIR")


def installed():
    return (sys.platform=="win32"
            and ROOT==Path(os.environ["LOCALAPPDATA"])/"Programs"/"hushcrew"
            and (ROOT/"hushcrew.install").is_file())


def startup_path():
    from win32com.shell import shell, shellcon
    return Path(shell.SHGetFolderPath(0,shellcon.CSIDL_STARTUP,None,0))/(LABEL+".lnk")


def status():
    if not supported():
        return None
    try:
        return BUNDLE.is_file() and startup_path().is_file()
    except Exception:
        return False


def shortcut(path,create=False):
    import win32com.client
    link=win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(path))
    if path.exists():
        require(link.Description==LABEL and Path(link.WorkingDirectory)==ROOT,
                "Another startup item has this name. Check your Windows Startup folder.")
    if create:
        target=Path(sys.executable).with_name("pythonw.exe")
        require(target.is_file(),"Check the Windows installation.")
        link.TargetPath=str(target)
        link.Arguments=f'-E -s -B "{ROOT / "app" / "watch.py"}" --signin'
        link.Description=LABEL
        link.WorkingDirectory=str(ROOT)
        link.IconLocation=str(ROOT/"hushcrew.ico")+",0"
        link.Save()


def install(key,generation):
    require(supported(),"Available only in the installed Windows desktop with its default workspace.")
    import win32crypt
    path=startup_path()
    if path.exists():
        shortcut(path)
    blob=win32crypt.CryptProtectData(key+generation.encode("ascii"),LABEL,ENTROPY,None,None,1)
    with tempfile.NamedTemporaryFile(dir=BUNDLE.parent,delete=False) as f:
        f.write(blob)
    try:
        os.replace(f.name,BUNDLE)
        shortcut(path,True)
    except Exception:
        BUNDLE.unlink(missing_ok=True)
        raise
    finally:
        Path(f.name).unlink(missing_ok=True)


def remove(*,uninstall=False):
    if not (installed() if uninstall else supported()):
        return
    BUNDLE.unlink(missing_ok=True)
    path=startup_path()
    if path.exists():
        shortcut(path)
        path.unlink()


def load():
    require(status(),"Sign-in is disabled.")
    import win32crypt
    label,data=win32crypt.CryptUnprotectData(BUNDLE.read_bytes(),ENTROPY,None,None,1)
    require(label==LABEL and len(data)==52,"Re-enable Windows sign-in.")
    return data[:32],data[32:].decode("ascii")


if __name__=="__main__" and sys.argv[1:]==["--remove"]:
    remove(uninstall=True)

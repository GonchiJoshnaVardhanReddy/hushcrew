"""Register per-user application entries without invoking a shell."""
import os
import sys
from pathlib import Path

base=Path(sys.argv[1])
data=os.environ.get("XDG_DATA_HOME") or str(Path.home()/".local/share")
if not os.path.isabs(data):
    data=str(Path.home()/".local/share")
menu=Path(data)/"applications"
menu.mkdir(parents=True,exist_ok=True)
if any(ch in str(base)+str(menu) for ch in "\n\r\t"):
    raise SystemExit("Unsupported desktop path.")
def quoted(command):
    # Desktop entries first unescape strings, then parse quoted command lines.
    text="".join(("\\" if c in '"`$\\' else "")+c for c in str(command))
    return '"'+text.replace("\\","\\\\").replace("%","%%")+'"'
owner="X-Hushcrew-Owner=hushcrewDesktop"
items={}
for name, title, exe, description in (
    ("hushcrew-local","hushcrew","hushcrew","hushcrew by rahasec"),
    ("hushcrew-local-remove","Uninstall hushcrew","uninstall.sh","Remove hushcrew and choose whether to delete local data")):
    f=menu/(name+".desktop")
    if f.is_symlink() or (f.exists() and owner not in f.read_text().splitlines()):
        raise SystemExit("An unrelated launcher already exists at "+str(f))
    icon=str(base/"app/static/hushcrew.png").replace("\\","\\\\")
    items[f]=f"""[Desktop Entry]
Type=Application
Name={title}
Comment={description}
Exec={quoted(base/exe)}
Icon={icon}
Terminal={"false" if name=="hushcrew-local" else "true"}
Categories=Utility;
StartupNotify=false
{owner}
"""
(base/"menu-path").write_text(str(menu)+"\n")
for item, contents in items.items():
    item.write_text(contents)
    item.chmod(0o700)

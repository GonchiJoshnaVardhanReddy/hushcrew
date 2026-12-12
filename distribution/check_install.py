"""Check the engine and native assets before exposing shortcuts."""
from pathlib import Path
from importlib.metadata import version
import sys
folder=Path(__file__).resolve().parent
for line in (folder/"requirements.txt").read_text().splitlines():
    if line.strip():
        name,pin=line.strip().split("==")
        if version(name)!=pin:raise SystemExit(f"Expected {name} {pin}. Check your runtime.")
import app, mcp, jwt
for name in ("hushcrew.png","crew.png","sky.png","marks.json","marks.png"):
    if not (app.STATIC/name).is_file():raise SystemExit("Missing artwork. Extract the entire package.")
if sys.platform=="win32":
    from PySide6 import QtWidgets
    if not Path(sys.executable).with_name("pythonw.exe").exists():
        raise SystemExit("Missing windowed Python runtime.")

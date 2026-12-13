"""Rebuild desktop icons with Pillow and an optional separate Qt interpreter."""
from pathlib import Path
from PIL import Image
import subprocess
import sys

def create_icons(repo, dest):
    subprocess.run([sys.argv[1] if len(sys.argv)>1 else sys.executable,"identity.py"],cwd=repo,check=True)
    master=dest/"master.png"
    try:
        with Image.open(master) as canvas:
            canvas.save(dest/"hushcrew.icns")
            canvas.save(dest/"hushcrew.ico",sizes=[(s,s) for s in (16,24,32,48,64,128,256)])
    finally:
        master.unlink(missing_ok=True)

if __name__=="__main__":
    create_icons(Path(__file__).resolve().parents[1],Path(__file__).resolve().parent)

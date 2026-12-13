"""Convert the approved, transparent 512 px master to desktop icon formats."""
from pathlib import Path
from PIL import Image

def create_icons(repo,dest):
    with Image.open(repo/"static"/"hushcrew.png") as master:
        master.save(dest/"hushcrew.icns")
        master.save(dest/"hushcrew.ico",sizes=[(s,s) for s in (16,24,32,48,64,128,256)])

if __name__=="__main__":
    create_icons(Path(__file__).resolve().parents[1],Path(__file__).resolve().parent)

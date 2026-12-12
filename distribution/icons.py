"""Render the existing security chief from the app's own drawing commands."""
from pathlib import Path
import json
import subprocess
from PIL import Image, ImageDraw

def create_icons(repo, dest):
    pixels=json.loads(subprocess.check_output(["node","tests/check_ui.js","--frames"],cwd=repo))[0]
    canvas=Image.new("RGBA",(1024,1024))
    pen=ImageDraw.Draw(canvas)
    pen.rounded_rectangle((8,8,1015,1015),radius=228,fill="#10242b",outline="#365353",width=14)
    for x,y,w,h,col in pixels:
        if len(col)!=7:
            continue
        x=512+(x-16.5)*26
        y=80+y*26
        pen.rectangle((x,y,x+w*26-1,y+h*26-1),fill=col)
    canvas.save(dest/"hushcrew.icns")
    canvas.save(dest/"hushcrew.ico",sizes=[(s,s) for s in (16,24,32,48,64,128,256)])
    canvas.resize((256,256),Image.Resampling.LANCZOS).save(repo/"static"/"hushcrew.png")

if __name__=="__main__":
    create_icons(Path(__file__).resolve().parents[1],Path(__file__).resolve().parent)

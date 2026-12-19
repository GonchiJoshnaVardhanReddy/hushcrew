"""Build the small, deterministic web payload from tracked application files."""
from hashlib import sha256
import json
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"downloads/web/hushcrew-web.zip"
MODULES = """academy alerts app approvals boundaries bridge bulletin case_access connectors
domain gateway handbook intelligence members memory model_policy notifications planning
progression providers recovery runtime signin staff_directory start vault watch""".split()
ASSETS = """Inter_400Regular.ttf Inter_700Bold.ttf Lucide-LICENSE.txt OFL.txt app.js
coast.css coast.js crew.js crew.png drawing.js folds.jpg glass.css glass.js harbor.css
harbor.js hushcrew.png icons.js index.html lora-welcome.png marks.json marks.png members.css
members.js shift.js sky.js sky.png studio.css studio.js style.css team.js""".split()


def build(output):
    parts = {"setup_web.py":ROOT/"distribution/setup_web.py", "app/requirements.txt":ROOT/"requirements.txt"}
    parts.update({"app/"+name+".py":ROOT/(name+".py") for name in MODULES})
    parts.update({"app/static/"+name:ROOT/"static"/name for name in ASSETS})
    assets = json.loads((ROOT/"distribution/uv.json").read_text())
    platforms = {"win-x64":"win_amd64","win-arm64":"win_arm64","mac-x64":"macosx_10",
                 "mac-arm64":"macosx_11","linux-x64":"manylinux2014_x86","linux-arm64":"manylinux2014_aarch64"}
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,"w") as out:
        def add(path, data):
            info = zipfile.ZipInfo(path)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            out.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
        for name,src in sorted(parts.items()):
            data = src.read_bytes()
            if src.suffix in (".js",".css",".py",".html",".txt",".json"):
                data = data.replace(b"\r\n",b"\n")
            add(name,data)
        for key, mask in platforms.items():
            [asset] = [v for k,v in assets.items() if mask in k]
            if not asset["url"].startswith("https://files.pythonhosted.org/packages/"):
                raise ValueError("Untrusted runtime source")
            add("tools/"+key+".txt",(asset["url"]+"\n"+asset["sha"]+"\n").encode("ascii"))
    return sha256(output.read_bytes()).hexdigest()


if __name__ == "__main__":
    print(build(ARCHIVE), ARCHIVE)

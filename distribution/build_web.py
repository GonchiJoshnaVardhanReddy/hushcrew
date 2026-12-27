"""Build or check the development web payload without changing installer pins."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import zipfile

if __package__:
    from .manifest import WEB_MODULES
else:
    from manifest import WEB_MODULES

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT/"downloads/web/hushcrew-web.zip"
ASSETS = """Inter_400Regular.ttf Inter_700Bold.ttf Lucide-LICENSE.txt OFL.txt app.js
coast.css coast.js crew.js crew.png drawing.js folds.jpg glass.css glass.js harbor.css
harbor.js hushcrew.png icons.js index.html lora-welcome.png marks.json marks.png members.css
members.js shift.js sky.js sky.png studio.css studio.js style.css team.js""".split()


def _write(output):
    parts = {"setup_web.py":ROOT/"distribution/setup_web.py", "app/requirements.txt":ROOT/"requirements.txt"}
    parts.update({"app/"+name: ROOT/name for name in (*WEB_MODULES, "start.py", "watch.py")})
    wheels = json.loads((ROOT/"distribution/recall.json").read_text())["wheels"]
    for name, expected in wheels.items():
        wheel = ROOT/"downloads/web/wheels"/name
        if wheel.name != name or wheel.is_symlink() or sha256(wheel.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Invalid Rust wheel {name}")
        parts["app/wheels/"+name] = wheel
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
            if src.is_symlink() or not src.resolve().is_relative_to(ROOT):
                raise ValueError(f"Invalid application source {name}")
            data = src.read_bytes()
            if src.suffix in (".js",".css",".py",".html",".txt",".json"):
                data = data.replace(b"\r\n",b"\n")
            add(name,data)
        for key, mask in platforms.items():
            [asset] = [v for k,v in assets.items() if mask in k]
            if (not re.fullmatch(r"https://files\.pythonhosted\.org/packages/[a-zA-Z0-9_./-]+\.whl", asset["url"])
                    or not re.fullmatch(r"[a-f0-9]{64}", asset["sha"])):
                raise ValueError("Untrusted runtime source")
            add("tools/"+key+".txt",(asset["url"]+"\n"+asset["sha"]+"\n").encode("ascii"))
    return sha256(output.read_bytes()).hexdigest()


def build(output):
    """Publish only a complete build. A failed input check preserves the previous ZIP."""
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as tmp:
        candidate = Path(tmp)/"bundle.zip"
        digest = _write(candidate)
        if output.is_symlink():
            raise ValueError("Refusing a linked output")
        if not output.exists() or output.read_bytes() != candidate.read_bytes():
            candidate.replace(output)
        return digest


def verify(archive=ARCHIVE, *, exact=False):
    """Verify every member before extraction. Different systems can use different zlib versions."""
    if archive.is_symlink():
        raise ValueError("Refusing a linked archive")
    with TemporaryDirectory() as tmp:
        local = Path(tmp)/"rebuilt.zip"
        digest = _write(local)
        if _write(Path(tmp)/"repeat.zip") != digest:
            raise ValueError("Web build is not reproducible")
        with zipfile.ZipFile(archive) as shipped, zipfile.ZipFile(local) as expected:
            if shipped.comment or shipped.namelist() != expected.namelist():
                raise ValueError("Unexpected, missing or duplicate web package members")
            for member in expected.infolist():
                actual = shipped.getinfo(member.filename)
                properties = ("date_time", "file_size", "compress_type", "external_attr",
                              "create_system", "flag_bits", "extra", "comment")
                if (any(getattr(actual, k) != getattr(member, k) for k in properties)
                        or shipped.read(actual) != expected.read(member)):
                    raise ValueError(f"Web bundle differs at {member.filename}")
        package = sha256(archive.read_bytes()).hexdigest()
        if exact and package != digest:
            raise ValueError("Rebuilt bytes differ from the development ZIP")
        return dict(package=package, rebuilt=digest, byteIdentical=package==digest,
                    members=len(expected.infolist()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check without updating the ZIP")
    parser.add_argument("--exact", action="store_true", help="Also require byte-for-byte ZIP equality")
    options = parser.parse_args()
    if options.check or options.exact:
        print(json.dumps(verify(exact=options.exact), sort_keys=True))
    else:
        print(build(ARCHIVE), ARCHIVE)

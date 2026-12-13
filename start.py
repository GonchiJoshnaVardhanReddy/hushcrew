"""One-command startup on a personal computer."""
import os
from pathlib import Path
import subprocess
import sys
import venv
from contextlib import contextmanager


def workspace_dir():
    explicit = os.getenv("HUSHCREW_DIR") or os.getenv("WARDLINE_DIR")
    if explicit:
        return Path(explicit).expanduser()
    preferred, legacy = (Path.home()/name for name in (".hushcrew",".wardline"))
    if not (preferred/"workspace.sqlite").exists() and (legacy/"workspace.sqlite").is_file():
        return legacy
    return preferred


@contextmanager
def workspace_lock():
    """Hold a single OS lock. Even an interrupted session releases it on exit."""
    root = workspace_dir()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (root / "desktop.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise SystemExit("hushcrew is busy. Close any other copy first.") from exc
        yield


def bootstrap(folder):
    env = folder / ".venv"
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        print("Creating hushcrew’s private Python environment…", flush=True)
        venv.EnvBuilder(with_pip=True).create(env)
    reqs = folder / "desktop-requirements.txt"
    marker = env / "hushcrew-installed.txt"
    if not marker.exists() or marker.read_bytes() != reqs.read_bytes()+(folder/"requirements.txt").read_bytes():
        subprocess.run([str(python), "-m", "pip", "install", "-r", str(reqs)], check=True)
        marker.write_bytes(reqs.read_bytes()+(folder/"requirements.txt").read_bytes())
    return subprocess.call([str(python), str(Path(__file__).resolve()), "--desktop"])


if __name__ == "__main__":
    if sys.version_info < (3,11):
        sys.exit("Use Python 3.12.")
    if "--check-idle" in sys.argv:
        with workspace_lock():
            from watch import Busy,mutex
            try:
                with mutex("supervisor"),mutex("worker"):
                    pass
            except Busy:
                sys.exit("Stop monitoring and wait for the worker to exit before continuing.")
    elif "--desktop" in sys.argv:
        from desktop import main
        sys.exit(main())
    elif "--web" in sys.argv:
        import uvicorn
        from app import PORT, app
        with workspace_lock():
            uvicorn.run(app,host="127.0.0.1",port=PORT,access_log=False,proxy_headers=False)
    else:
        sys.exit(bootstrap(Path(__file__).resolve().parent))

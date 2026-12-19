"""One-command startup on a personal computer."""
import os
import re
from pathlib import Path
import subprocess
import sys
import venv
from contextlib import contextmanager


def workspace_base():
    explicit = os.getenv("HUSHCREW_DIR") or os.getenv("WARDLINE_DIR")
    if explicit:
        return Path(explicit).expanduser()
    preferred, legacy = (Path.home()/name for name in (".hushcrew",".wardline"))
    if not os.getenv("HUSHCREW_BRANCH") and not (preferred/"workspace.sqlite").exists() and (legacy/"workspace.sqlite").is_file():
        return legacy
    return preferred


def location():
    """Only process configuration selects a vault. No request data belongs here."""
    branch = os.environ.get("HUSHCREW_BRANCH")
    department = os.environ.get("HUSHCREW_DEPARTMENT")
    if branch is None and department is None:
        return ("private", "owner")
    if (not all(re.fullmatch(r"[a-z][a-z0-9-]{0,31}", part or "")
                for part in (branch, department)) or branch == "private"):
        raise ValueError("Set both branch and department to lowercase slugs. The private branch is reserved.")
    return branch, department


def workspace_dir():
    root = workspace_base()
    branch, department = location()
    if branch != "private":
        for name in ("spaces", "b-" + branch, "d-" + department):
            root = root / name
            if root.is_symlink() or getattr(root, "is_junction", lambda: False)():
                raise OSError("Use an independent workspace directory.")
    return root


@contextmanager
def workspace_lock(root=None):
    """Hold a single OS lock. Even an interrupted session releases it on exit."""
    root = root or workspace_dir()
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
        from watch import Busy,mutex
        with workspace_lock():
            try:
                with mutex("supervisor"),mutex("worker"):
                    pass
            except Busy:
                sys.exit("Stop monitoring and wait for the worker to exit before continuing.")
    elif "--desktop" in sys.argv:
        from desktop import main
        sys.exit(main())
    elif "--web" in sys.argv:
        import argparse
        parser = argparse.ArgumentParser()
        parser.add_argument("--web", action="store_true")
        parser.add_argument("--open", action="store_true", help="Open the local site after the listener starts")
        parser.add_argument("--branch")
        parser.add_argument("--department")
        parser.add_argument("--port", type=int)
        args = parser.parse_args()
        if args.branch is not None or args.department is not None:
            if not args.branch or not args.department:
                parser.error("Specify both --branch and --department.")
            os.environ.update(HUSHCREW_BRANCH=args.branch, HUSHCREW_DEPARTMENT=args.department)
        try:
            location()
        except ValueError as exc:
            parser.error(str(exc))
        if args.port is not None:
            if not 1024 <= args.port <= 65535:
                parser.error("Use a port between 1024 and 65535.")
            os.environ["HUSHCREW_PORT"] = str(args.port)
        import uvicorn
        from app import PORT, app
        with workspace_lock():
            config = uvicorn.Config(app, host="127.0.0.1", port=PORT, access_log=False, proxy_headers=False)
            if args.open and "HUSHCREW_GATEWAY" not in os.environ:
                import asyncio
                import webbrowser

                async def serve_and_open():
                    server = uvicorn.Server(config)
                    task = asyncio.create_task(server.serve())
                    while not server.started and not task.done():
                        await asyncio.sleep(0.05)
                    if server.started and not task.done():
                        url = f"http://127.0.0.1:{PORT}/"
                        print(f"Hushcrew is ready at {url}  Press Ctrl+C to stop.", flush=True)
                        if not os.getenv("HUSHCREW_NO_BROWSER"):
                            asyncio.get_running_loop().run_in_executor(None, webbrowser.open, url)
                    await task

                try:
                    asyncio.run(serve_and_open())
                except KeyboardInterrupt:
                    pass
            else:
                uvicorn.Server(config).run()
    else:
        sys.exit(bootstrap(Path(__file__).resolve().parent))

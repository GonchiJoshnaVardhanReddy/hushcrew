"""One-command startup on a personal computer."""
import os
from pathlib import Path
import subprocess
import sys
import venv
from hushcrew.core.workspace import location, workspace_lock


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
    if sys.argv[1:] == ["--runtime-info"]:
        from hushcrew.agents import intelligence, memory, note_index
        from hushcrew.integrations import connectors, mcp_stream
        from hushcrew.operations import watch
        print("Memory scorer:", memory.scorer_name())
        print("Note and case matching:", "Rust + Python" if intelligence._lexicon is not None else "Python")
        print("Saved note index:", "Rust + Python" if note_index.native_available() else "Python")
        print("MCP text handling:", "Rust + Python" if connectors._native_text is not None else "Python")
        print("MCP event streams:", "Rust" if mcp_stream._native_events is not None else "Python")
        print("Review deadlines:", "Rust + Python" if watch._native_rank is not None else "Python")
        print("Local embeddings configured:", "yes" if os.getenv("HUSHCREW_LOCAL_EMBEDDINGS", "").strip() else "no")
    elif "--check-idle" in sys.argv:
        from hushcrew.operations.watch import Busy,mutex
        with workspace_lock():
            try:
                with mutex("supervisor"),mutex("worker"):
                    pass
            except Busy:
                sys.exit("Stop monitoring and wait for the worker to exit before continuing.")
    elif "--desktop" in sys.argv:
        from hushcrew.desktop.desktop import main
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
        from hushcrew.web.app import PORT, app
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

"""Workspace selection and process locking for all clients."""
import os
import re
from pathlib import Path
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

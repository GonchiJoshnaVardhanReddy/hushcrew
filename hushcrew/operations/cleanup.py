"""Per-user uninstall cleanup. Only remove known files after explicit consent."""
from contextlib import ExitStack, closing, suppress
from pathlib import Path
import errno
import os
import re
import sqlite3
import stat
import sys

from hushcrew.core.workspace import workspace_lock

BACKUP = re.compile(r"(daily-\d{4}-\d{2}-\d{2}|manual-\d{8}-\d{6}-[0-9a-f]{12})\.hcrew")
MAGIC = b"Hushcrew-recovery-v1\0"


def check(path):
    """Reject redirected paths, including Windows junctions, before opening anything."""
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            return False
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise OSError(f"Refusing linked path {part}")
    return True


def candidates():
    home = Path.home()
    roots = [home / ".hushcrew", home / ".wardline"]
    custom = os.getenv("HUSHCREW_DIR") or os.getenv("WARDLINE_DIR")
    if custom:
        path = Path(custom).expanduser()
        if not path.is_absolute() or ".." in path.parts:
            raise OSError("Check the custom workspace path before uninstalling.")
        if path not in roots and check(path / "workspace.sqlite"):
            roots.append(path)
    return roots


def backup(path):
    if check(path) and path.is_file():
        with path.open("rb") as stream:
            return stream.read(len(MAGIC)) == MAGIC
    return False


def prepare(root, custom, stack):
    if not check(root):
        return [], []
    if not root.is_dir():
        raise OSError(f"Unexpected workspace path {root}")
    files, folders = [], []
    db = root / "workspace.sqlite"
    for name in ("desktop.lock", "workspace.sqlite", "supervisor.sqlite", "worker.sqlite",
                 "writer.sqlite", "health.sqlite"):
        path = root / name
        for suffix in ("", "-journal", "-wal", "-shm") if name.endswith(".sqlite") else ("",):
            item = root / (name + suffix)
            if check(item):
                if not item.is_file() or item.stat().st_nlink != 1:
                    raise OSError(f"Unexpected workspace file {item}")
                files.append(item)
    if db.exists():
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True, timeout=0)) as conn:
            columns = [r[1] for r in conn.execute("PRAGMA table_info(vault)")]
            if columns != ["id", "salt", "payload", "version"]:
                raise OSError(f"Unrecognized database {db}")
    elif custom:
        raise OSError("Custom workspace missing")
    if files:
        stack.enter_context(workspace_lock(root))
        if root / "desktop.lock" not in files:
            files.append(root / "desktop.lock")
        for name in ("supervisor", "worker", "writer"):
            path = root / (name + ".sqlite")
            if path in files:
                conn = stack.enter_context(closing(sqlite3.connect(path, timeout=0)))
                conn.execute("BEGIN IMMEDIATE")
                if conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone():
                    raise OSError(f"Unrecognized lock database {path}")
        health = root / "health.sqlite"
        if health in files:
            with closing(sqlite3.connect(health.as_uri()+"?mode=ro", uri=True)) as conn:
                if [r[1] for r in conn.execute("PRAGMA table_info(health)")] != ["id", "body"]:
                    raise OSError(f"Unrecognized database {health}")
    recovery = root / "recovery"
    if check(recovery):
        files.extend(p for p in recovery.iterdir() if BACKUP.fullmatch(p.name) and backup(p))
        folders.append(recovery)
    if backup(root / "restore.hcrew"):
        files.append(root / "restore.hcrew")
    if not custom:
        for source in ("app", "grafana", "alertmanager"):
            folder = root / "alerts" / source
            if check(folder):
                folders.append(folder)
        folders.extend([root / "alerts", root])
    return files, folders


def preferences():
    if sys.platform == "win32":
        import winreg
        location = r"Software\rahasec\hushcrew"
        with suppress(FileNotFoundError):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, location, 0, winreg.KEY_SET_VALUE) as key:
                with suppress(FileNotFoundError):
                    winreg.DeleteValue(key, "theme")
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, location)
        return
    if sys.platform == "darwin":
        path = Path.home() / "Library/Preferences/com.rahasec.hushcrew.plist"
    else:
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home()/".config")
        if not config.is_absolute() or ".." in config.parts:
            raise OSError("Invalid configuration path")
        path = config / "rahasec/hushcrew.conf"
    if check(path):
        path.unlink()


def purge(roots):
    files, folders = [], []
    with ExitStack() as locks:
        for index, root in enumerate(roots):
            spaces = root / "spaces"
            if check(spaces) and spaces.is_dir():
                for branch in spaces.iterdir():
                    if not re.fullmatch("b-[a-z][a-z0-9-]{0,31}", branch.name) or not check(branch):
                        continue
                    for dept in branch.iterdir():
                        if not re.fullmatch("d-[a-z][a-z0-9-]{0,31}", dept.name) or not check(dept / "workspace.sqlite"):
                            continue
                        found, empty = prepare(dept, False, locks)
                        files.extend(found)
                        folders.extend(empty)
                    folders.append(branch)
                folders.append(spaces)
            found, empty = prepare(root, index >= 2, locks)
            files.extend(found)
            folders.extend(empty)
        preferences()
        # Keep both process locks until all vault and recovery files are gone.
        held = {"desktop.lock", "worker.sqlite", "writer.sqlite", "supervisor.sqlite"}
        for path in files:
            if path.name not in held and check(path):
                path.unlink()
    # Windows cannot unlink open SQLite and desktop lock handles.
    for path in files:
        if path.name in held and check(path):
            path.unlink()
    for folder in folders:
        if check(folder):
            try:
                folder.rmdir()
            except OSError as exc:
                if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST):
                    raise
                print("Kept other files in", folder)


def cli():
    try:
        roots = candidates()
        print("Permanently delete local Hushcrew and Wardline cases, settings, saved connections,")
        print("agent memory and local recovery copies? This cannot be undone.")
        for root in roots:
            print("  ", root)
        if input("Type DELETE to confirm, or press Enter to cancel: ").strip() != "DELETE":
            sys.exit("Cancelled. No workspace data removed.")
        purge(roots)
        print("Removed local workspace data and desktop preferences.")
    except (OSError, sqlite3.Error, EOFError) as exc:
        sys.exit(f"Cleanup stopped. Close Hushcrew and stop monitoring, then retry. {exc}")

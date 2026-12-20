"""One local directory per workspace base. Only the private owner can approve links."""
from contextlib import closing, contextmanager
import hashlib
import re
import secrets
import sqlite3
import time

from hushcrew.core.domain import Problem, field, log, now, pick, require, uid
from hushcrew.core.workspace import workspace_base

ADMIN = {"approveLink", "revokePerson"}
UNAVAILABLE = "Directory unavailable. Check the private workspace in this installation."
DENIED = "This account needs an active directory link."
SLUG = re.compile(r"[a-z][a-z0-9-]{0,31}")
LABEL = re.compile(r"[a-z][a-z0-9._-]{2,39}")
HEX = re.compile("[0-9a-f]{64}")


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def central(state):
    return state["boundary"]["branch"] == "private"


def people(state):
    return state["private"].get("directory", [])


def validate(state):
    entries = people(state)
    if not entries:
        return
    require(central(state) and len({p["id"] for p in entries}) == len(entries), DENIED)
    seen = set()
    for person in entries:
        require(person["spaceId"] == state["boundary"]["workspace"] and person["links"], DENIED)
        for link in person["links"]:
            require(HEX.fullmatch(link["digest"]) and link["digest"] not in seen, DENIED)
            seen.add(link["digest"])


def publish(db, state):
    """Publish only random link fingerprints and decisions in the same commit as the vault."""
    if not central(state):
        expected = {m["link"] for m in state["private"].get("members", []) if m["role"] == "managed"}
        if not expected and not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='staff_requests'").fetchone():
            return
        db.execute("CREATE TABLE IF NOT EXISTS staff_requests(digest TEXT PRIMARY KEY)")
        if {r[0] for r in db.execute("SELECT digest FROM staff_requests")} != expected:
            db.execute("DELETE FROM staff_requests")
            db.executemany("INSERT INTO staff_requests VALUES (?)", [(v,) for v in expected])
        return
    if "directory" not in state["private"]:
        return
    db.execute("CREATE TABLE IF NOT EXISTS staff_links(digest TEXT PRIMARY KEY, enabled INTEGER NOT NULL)")
    expected = {link["digest"]: int(not person.get("revoked"))
                for person in people(state) for link in person["links"]}
    if dict(db.execute("SELECT digest,enabled FROM staff_links")) != expected:
        db.execute("DELETE FROM staff_links")
        db.executemany("INSERT INTO staff_links VALUES (?,?)", expected.items())


@contextmanager
def reader(*parts):
    # Keep the read transaction open through a protected local commit. A directory
    # revocation cannot complete between authorization and the branch decision.
    from hushcrew.core import vault
    root = workspace_base().absolute()
    db = None
    try:
        for part in parts:
            root = root / part
            require(not root.is_symlink() and not getattr(root, "is_junction", lambda: False)(), UNAVAILABLE)
        path = root / "workspace.sqlite"
        require(not path.is_symlink() and path.is_file() and path.stat().st_nlink == 1, UNAVAILABLE)
        db = sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=1, isolation_level=None)
        db.execute("BEGIN")
        require(db.execute("PRAGMA journal_mode").fetchone()[0] == "delete", UNAVAILABLE)
        record = db.execute("SELECT substr(payload,1,?) FROM vault WHERE id=1", (vault.TAG_LENGTH,)).fetchone()
        require(record and record[0].startswith(vault.MAGIC), UNAVAILABLE)
        anchor = fingerprint(record[0])
    except (OSError, sqlite3.Error, AttributeError, TypeError, Problem):
        if db is not None:
            db.close()
        raise Problem(UNAVAILABLE) from None
    with closing(db):
        yield db, anchor


def request(state, row):
    require(not central(state) and row["role"] != "managed", "Choose an unlinked branch account.")
    with reader() as (_, anchor):
        b = state["boundary"]
        ticket = "|".join(["HC1", anchor, b["branch"], b["department"], row["handle"],
                           row["spaceId"], row["id"], str(int(time.time())+1800), secrets.token_hex(24)])
    # The reserved role prevents a pre-directory client treating this as a local login.
    row.update(managedRole=row["role"], role="managed", link=fingerprint(ticket.encode()),
               anchor=anchor, grant=uid())
    log(state, "Directory link requested", row["id"])
    return {"linkRequest": ticket}


@contextmanager
def access(row):
    if row["role"] != "managed":
        yield "Local"
        return
    with reader() as (db, anchor):
        require(anchor == row["anchor"], UNAVAILABLE)
        try:
            result = db.execute("SELECT enabled FROM staff_links WHERE digest=?", (row["link"],)).fetchone()
        except sqlite3.OperationalError as exc:
            if str(exc) != "no such table: staff_links":
                raise Problem(UNAVAILABLE) from None
            result = None
        except sqlite3.Error:
            raise Problem(UNAVAILABLE) from None
        yield "Pending" if result is None else "Linked" if result[0] == 1 else "Revoked"


def status(row):
    try:
        with access(row) as result:
            return result
    except Problem:
        return "Unavailable"


def owner_view(state):
    if not central(state):
        return None
    return [dict(id=p["id"], name=p["name"], revoked=p.get("revoked"),
                 links=[{k: link[k] for k in ("branch", "department", "handle", "at")}
                        for link in p["links"]]) for p in people(state)]


def administer(state, action, data, tag):
    require(central(state), "Only the private workspace owner can manage the directory.")
    directory = state["private"].setdefault("directory", [])
    if action == "revokePerson":
        person = pick(directory, data.get("id"))
        require(not person.get("revoked"), DENIED)
        person["revoked"] = now()
        log(state, "Directory access revoked", person["id"])
        return {}
    require(action == "approveLink", DENIED)
    code = field(data, "linkRequest", 400)
    parts = code.split("|")
    require(len(parts) == 9, "Paste the entire branch request.")
    prefix, anchor, branch, dept, handle, scope, account, expiry, nonce = parts
    require(prefix == "HC1" and anchor == fingerprint(tag) and branch != "private"
            and SLUG.fullmatch(branch) and SLUG.fullmatch(dept) and LABEL.fullmatch(handle)
            and re.fullmatch("[0-9a-f]{20}", scope) and re.fullmatch("[0-9a-f]{20}", account)
            and re.fullmatch("[0-9a-f]{48}", nonce) and re.fullmatch("[0-9]{10}", expiry)
            and time.time() < int(expiry) <= time.time()+1800, "Invalid or expired branch request.")
    digest = fingerprint(code.encode())
    require(not any(link["digest"] == digest for p in directory for link in p["links"]),
            "This request has already been processed.")
    with reader("spaces", "b-"+branch, "d-"+dept) as (db, _):
        try:
            require(db.execute("SELECT 1 FROM staff_requests WHERE digest=?", (digest,)).fetchone(),
                    "The branch no longer has this account request.")
        except sqlite3.Error:
            raise Problem("Cannot confirm this branch request.") from None
    if data.get("id"):
        person = pick(directory, data["id"])
        require(not person.get("revoked"), DENIED)
    else:
        name = field(data, "name", 64)
        require(not any(p["name"].casefold() == name.casefold() for p in directory),
                "Choose the existing person or enter a unique employee label.")
        person = dict(id=uid(), spaceId=state["boundary"]["workspace"], name=name, links=[])
        directory.append(person)
    person["links"].append(dict(branch=branch, department=dept, handle=handle, digest=digest, at=now()))
    log(state, "Directory link approved", person["id"]+" · "+branch+"/"+dept)
    return {}

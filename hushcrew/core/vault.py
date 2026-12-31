"""Small, single-owner encrypted workspace with atomic, version-checked writes."""
import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import closing

from pydantic_core import to_json
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from hushcrew.access import boundaries
from hushcrew.access import case_access
from hushcrew.web import bulletin
from hushcrew.access import staff_directory
from hushcrew.core.domain import initial, now, require, Problem
from hushcrew.core.workspace import workspace_dir

# Part of the stored encryption format. Never rename during a brand change.
CONTEXT = b"wardline-local-v1"
MAGIC = b"Hushcrew-vault-v2\0"
TAG_LENGTH = len(MAGIC) + hashlib.sha256().digest_size


def header(state, key):
    # Bind optimistic writes to the exact authenticated vault, including after
    # a directory switch or a restore with an accidentally identical revision.
    identity = json.dumps(state["boundary"], sort_keys=True).encode()
    return MAGIC + hmac.digest(key, MAGIC + identity, "sha256")


def payload(state, key):
    boundaries.validate(state)
    return header(state, key) + seal(state, key)


def upgrade(db, blob, state, key):
    """Caller proved possession of the old key. Never migrate from a worker read."""
    from hushcrew.core import recovery
    from hushcrew.operations import watch
    with watch.mutex("supervisor"), watch.mutex("worker"), watch.mutex("writer"):
        boundaries.migrate(state)
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT payload, version FROM vault WHERE id=1").fetchone()
            require(row == (blob, state["rev"]), "Workspace changed during upgrade.")
            backup = recovery.snapshot(key, upgrade=state)
            restored = recovery.decode(backup.read_bytes(), key)
            require(restored["cases"] == state["cases"] and len(restored["agents"]) == len(state["agents"]),
                    "Could not verify the pre-upgrade recovery copy.")
            state["rev"] += 1
            record = payload(state, key)
            require(read(record, key) == state, "Could not verify the workspace upgrade.")
            db.execute("UPDATE vault SET payload=?, version=? WHERE id=1", (record, state["rev"]))


def database():
    path = workspace_dir()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    file = path / "workspace.sqlite"
    require(not file.is_symlink() and (not file.exists() or file.stat().st_nlink == 1), boundaries.DENIED)
    db = sqlite3.connect(file, isolation_level=None)
    db.execute("CREATE TABLE IF NOT EXISTS vault(id INTEGER PRIMARY KEY, salt BLOB, payload BLOB, version INTEGER)")
    return db


def exists():
    db = database()
    try:
        return bool(db.execute("SELECT 1 FROM vault WHERE id=1").fetchone())
    finally:
        db.close()


def seal(state, key):
    nonce = secrets.token_bytes(12)
    body = to_json(state)
    return nonce + AESGCM(key).encrypt(nonce,body,CONTEXT)


def derive(password,salt):
    require(isinstance(password,str) and 10 <= len(password) <= 512, "Use 10 to 512 characters.")
    return hashlib.scrypt(password.encode(),salt=salt,n=2**16,r=8,p=1,maxmem=128*1024**2,dklen=32)


def legacy():
    with closing(database()) as db:
        row = db.execute("SELECT substr(payload,1,?) FROM vault WHERE id=1", (len(MAGIC),)).fetchone()
        return bool(row and row[0] != MAGIC)


def unlock(password, create, *, restored=None, allow_upgrade=False):
    require(isinstance(password,str) and 10 <= len(password) <= 512, "Use 10 to 512 characters.")
    db = database()
    try:
        row = db.execute("SELECT salt,payload FROM vault WHERE id=1").fetchone()
        require(bool(row) != create,"Workspace changed. Reload this page.")
        salt = row[0] if row else secrets.token_bytes(16)
        key = derive(password,salt)
        if create:
            state = initial() if restored is None else restored
            db.execute("INSERT INTO vault VALUES(1,?,?,0)",(salt,payload(state,key)))
        else:
            state = read(row[1], key)
            if not row[1].startswith(MAGIC):
                require(allow_upgrade, "Stop monitoring in the old version, then upgrade from the web login.")
                upgrade(db, row[1], state, key)
        return key
    finally:
        db.close()


def read(blob, key):
    scoped = blob.startswith(MAGIC)
    offset = TAG_LENGTH if scoped else 0
    try:
        state = json.loads(AESGCM(key).decrypt(blob[offset:offset+12], blob[offset+12:], CONTEXT))
    except (InvalidTag, ValueError):
        raise Problem("Couldn’t unlock this workspace. Check your passphrase.") from None
    if scoped:
        case_access.initialize(state)
        boundaries.validate(state)
        require(hmac.compare_digest(header(state, key), blob[:offset]), boundaries.DENIED)
    return state


def load(key):
    with closing(database()) as db:
        row = db.execute("SELECT payload, version FROM vault WHERE id=1").fetchone()
        require(row and row[0].startswith(MAGIC), boundaries.DENIED)
        state = read(row[0], key)
        require(state["rev"] == row[1], "Workspace revision mismatch.")
        return state


def is_current(state, key):
    """Check a collection snapshot before the next read without decrypting the vault again."""
    with closing(database()) as db:
        row = db.execute("SELECT version, substr(payload,1,?) FROM vault WHERE id=1",
                         (TAG_LENGTH,)).fetchone()
    return bool(row and state["rev"] == row[0] and hmac.compare_digest(header(state, key), row[1]))


def save(state, key):
    from hushcrew.agents import lineage, note_index
    lineage.prune(state)
    note_index.prune(state, now()[:10])
    prev = state["rev"]
    snapshot = dict(state, rev=prev+1, private=state["private"].copy())
    boundaries.validate(snapshot)
    tag = header(snapshot, key)
    with closing(database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        boundaries.sync_reviews(db, snapshot)
        bulletin.sync(db, snapshot)
        staff_directory.publish(db, snapshot)
        result = db.execute("UPDATE vault SET payload=?,version=? WHERE id=1 AND version=? "
                            "AND substr(payload,1,?)=?",
                            (tag + seal(snapshot, key), prev+1, prev, len(tag), tag))
        require(result.rowcount == 1, "Workspace changed elsewhere. Reload before trying again.")
    state["private"]["reviews"] = snapshot["private"]["reviews"]
    state["private"]["bulletins"] = snapshot["private"]["bulletins"]
    state["rev"] = prev+1

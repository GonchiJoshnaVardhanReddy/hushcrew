"""Portable encrypted case history. Import never overwrites a live vault."""
from copy import deepcopy
from pathlib import Path
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
import re
import secrets
import stat
import tempfile

from pydantic_core import to_json
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from hushcrew.core.domain import Problem, log, now, require
from hushcrew.core.workspace import workspace_dir
from hushcrew.core import vault
from hushcrew.access import boundaries, gateway, model_policy
from hushcrew.agents import verification

MAGIC=b"Hushcrew-recovery-v1\0"
LIMIT=256*1024*1024
DAILY=re.compile(r"daily-\d{4}-\d{2}-\d{2}\.hcrew")
_cache=None

# A backup predates any later revocations. Keep its contents local until the
# owner compares the restored cases with the current authorization register.
HELD = "Review restored access in Settings → Recovery before resuming work."
LOCAL_REVIEW = {"reconcileRecovery", "reconcileBudget", "protectCase", "restrictSharing",
                "defaultProtection", "limits", "modelAccess", "backup", "guide", "motion",
                "forget", "clearContext", "archiveRule", "rejectRule", "uninstall", "removeSkill"}


def matrix(state):
    if not state.get("recoveryHold"):
        return None
    rows = [(verification.source_key(c), c["protection"], c.get("sharing", "Delegatable"))
            for c in state["cases"]]
    queue = state["private"].get("watch", {}).get("queue", [])
    # A replacement record or source scope invalidates an old decision even at the same count.
    stamp = sha256(to_json([boundaries.workspace(state), state["rev"], state["defaultProtection"],
                            model_policy.settings(state), rows, queue])).hexdigest()
    return dict(stamp=stamp, cases=len(rows), queued=len(queue))


def reconcile(state, data):
    review = matrix(state)
    require(review and gateway.owner(gateway.current()) and set(data) == {"rev", "stamp", "confirmed"}
            and type(data["rev"]) is int and data["rev"] == state["rev"] and data["confirmed"] is True
            and data["stamp"] == review["stamp"], HELD)
    state["recoveryDecision"] = dict(**review, actor=state["boundary"]["owner"], at=now())
    state.pop("recoveryHold")
    log(state, "Restored access reviewed", f"{review['cases']} cases · {review['queued']} queued · {review['stamp']}")


def incoming():
    return workspace_dir()/"restore.hcrew"


def available():
    path=incoming()
    return path.is_file() and not path.is_symlink()


def offline(s):
    # Work only on a detached copy. Preserve queue consent scopes for reconciliation.
    if "boundary" not in s:
        boundaries.migrate(s)
    from hushcrew.access import case_access
    case_access.initialize(s)
    boundaries.validate(s)
    boundaries.suspend(s)
    queue=s["private"].get("watch",{}).get("queue",[])
    for entry in queue:
        entry.pop("principal", None)
    s.pop("reviewReservation", None)
    private = {"watch": {"queue": queue}}
    if s["private"].get("memberHistory"):
        private["memberHistory"] = s["private"]["memberHistory"]
    if s["private"].get("quarantined"):
        private["quarantined"] = s["private"]["quarantined"]
    s.pop("chatConnection", None)
    s.update(private=private,connectors=[],feeds={},provider="guided",model="",rev=0)
    for agent in s["agents"]:
        agent["models"]={}
    for run in s.get("runs",[]):
        if run["status"]=="Running":
            run.update(status="Interrupted",finished=now())
    return s


def decode(data,key):
    head=len(MAGIC)+16
    require(data.startswith(MAGIC) and head+28<=len(data)<=LIMIT,"Invalid recovery copy.")
    try:
        return json.loads(AESGCM(key).decrypt(data[head:head+12],data[head+12:],data[:head]))
    except (InvalidTag,ValueError):
        raise Problem("Check the original passphrase and recovery file.") from None


def snapshot(key,*,daily=False,upgrade=None):
    global _cache
    root=workspace_dir()/"recovery"
    root.mkdir(mode=0o700,exist_ok=True)
    require(not root.is_symlink() and not getattr(root,"is_junction",lambda:False)(),"Check the recovery folder.")
    stamp=datetime.now(timezone.utc)
    name=stamp.strftime("daily-%Y-%m-%d" if daily else "manual-%Y%m%d-%H%M%S-"+secrets.token_hex(6))
    path=root/(name+".hcrew")
    require(not path.is_symlink(),"Check the recovery file.")
    db=vault.database()
    try:
        salt,blob=db.execute("SELECT salt,payload FROM vault WHERE id=1").fetchone()
    finally:
        db.close()
    if daily and path.is_file():
        st=path.stat()
        marker=(path,salt,st.st_size,st.st_mtime_ns)
        if _cache!=marker:
            require(st.st_size<=LIMIT,"Oversized copy.")
            data=path.read_bytes()
            require(data.startswith(MAGIC+salt),"Recovery workspace changed.")
            decode(data,key)
            _cache=marker
        return path
    state=offline(vault.read(blob,key) if upgrade is None else deepcopy(upgrade))
    head=MAGIC+salt
    nonce=secrets.token_bytes(12)
    body = to_json(state)
    data=head+nonce+AESGCM(key).encrypt(nonce,body,head)
    require(len(data)<=LIMIT,"Recovery copy exceeds 256 MiB.")
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:
        temp=Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        require(decode(temp.read_bytes(),key)==state,"Recovery verification failed.")
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)
    if daily:
        # Rotate exclusively this vault's daily files. Manual copies are owner-managed.
        owned=[]
        for old in sorted(root.iterdir(),reverse=True):
            if DAILY.fullmatch(old.name) and old.is_file() and not old.is_symlink() and old<=path:
                with old.open("rb") as saved:
                    if saved.read(len(head))==head:
                        owned.append(old)
        for old in owned[7:]:
            old.unlink()
    return path


def restore(password):
    from hushcrew.operations import watch
    with watch.mutex("supervisor"), watch.mutex("worker"), watch.mutex("writer"):
        return _restore_idle(password)


def _restore_idle(password):
    require(not vault.exists() and available(),"Restore requires an empty workspace and restore.hcrew.")
    path = incoming()
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_size <= LIMIT and info.st_nlink == 1,
            "Use a single local recovery file.")
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    with os.fdopen(fd, "rb") as f:
        require(os.path.samestat(info, os.fstat(f.fileno())), "Recovery file changed.")
        data=f.read(LIMIT+1)
    require(data.startswith(MAGIC) and len(data)<=LIMIT,"Invalid recovery copy.")
    state=offline(decode(data,vault.derive(password,data[len(MAGIC):len(MAGIC)+16])))
    from hushcrew.agents import lineage
    lineage.isolate(state)
    state["budgetReview"] = True
    state.pop("recoveryDecision", None)
    state["recoveryHold"] = bool(state["cases"] or state["private"]["watch"]["queue"])
    log(state,"Workspace restored","Guided mode. Recheck saved notes, procedures, local skills and queued alerts.")
    return vault.unlock(password,True,restored=state)

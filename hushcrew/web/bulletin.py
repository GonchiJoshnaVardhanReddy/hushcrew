"""Revocable cross-branch checklists. No free-form case content crosses the boundary."""
import hashlib
import json
import re
import secrets
import sqlite3
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from hushcrew.access import boundaries
from hushcrew.agents import planning
from hushcrew.access import staff_directory
from hushcrew.core.domain import Problem, field, log, pick, require, uid

INVALID = "This bulletin is unavailable, expired or addressed to another workspace."
TTL = 900


def active(state):
    versions = {c["id"]: c.get("evidenceVersion", 0) for c in state["cases"] if boundaries.can_delegate(c)}
    return [r for r in state["private"].get("bulletins", []) if r["expires"] > time.time()
            and r["version"] == versions.get(r["case"])]


def view(state):
    return [{k: r[k] for k in ("id","case","destination","expires")} for r in active(state)]


def sync(db, state):
    db.execute("CREATE TABLE IF NOT EXISTS bulletins (digest TEXT PRIMARY KEY, payload BLOB NOT NULL)")
    rows = active(state)
    db.execute("DELETE FROM bulletins WHERE digest NOT IN (" + (",".join("?" for _ in rows) or "''") + ")",
               [r["digest"] for r in rows])
    for row in rows:
        if "payload" in row:
            db.execute("INSERT INTO bulletins VALUES (?,?)", (row["digest"], bytes.fromhex(row["payload"])))
    state["private"]["bulletins"] = [{k:v for k,v in r.items() if k != "payload"} for r in rows]


def reader(branch, dept):
    require(staff_directory.SLUG.fullmatch(branch) and staff_directory.SLUG.fullmatch(dept)
            and branch != "private" and (branch, dept) != boundaries.location(), INVALID)
    return staff_directory.reader("spaces", "b-"+branch, "d-"+dept)


def binding(origin, target):
    return ("hushcrew/checklist/v1/"+origin+"/"+target).encode()


def publish(state, data, tag):
    case = pick(state["cases"], data.get("id"))
    require(set(data) == {"id", "destination", "workflow", "rev"} and boundaries.can_delegate(case)
            and case["group"] == data["workflow"] and case["group"] in planning.CHECKS, INVALID)
    destination = field(data, "destination", 65).split("/")
    require(len(destination) == 2 and len(active(state)) < 50, INVALID)
    with reader(*destination) as (_, target):
        pass
    key = secrets.token_bytes(32)
    nonce = secrets.token_bytes(12)
    expires = int(time.time())+TTL
    body = json.dumps([case["group"],expires]).encode()
    sealed = nonce + AESGCM(key).encrypt(nonce, body, binding(hashlib.sha256(tag).hexdigest(),target))
    row = dict(id=uid(), case=case["id"], version=case.get("evidenceVersion",0),
               spaceId=boundaries.workspace(state), expires=expires, destination="/".join(destination),
               digest=hashlib.sha256(key).hexdigest(), payload=sealed.hex())
    state["private"]["bulletins"] = active(state)+[row]
    log(state, "Checklist shared", row["id"])
    return {"code": "|".join(["HC2", *boundaries.location(), key.hex()])}


def inspect(data, tag):
    parts = field(data, "code", 140).split("|")
    require(len(parts)==4 and parts[0]=="HC2" and re.fullmatch("[a-f0-9]{64}", parts[3]), INVALID)
    key = bytes.fromhex(parts[3])
    try:
        with reader(parts[1], parts[2]) as (db, origin):
            row = db.execute("SELECT payload FROM bulletins WHERE digest=?",
                             (hashlib.sha256(key).hexdigest(),)).fetchone()
            require(row, INVALID)
            blob = row[0]
            body = AESGCM(key).decrypt(blob[:12], blob[12:], binding(origin,hashlib.sha256(tag).hexdigest()))
            group, expires = json.loads(body)
            require(group in planning.CHECKS and time.time() < expires <= time.time()+TTL, INVALID)
            return {"bulletin": dict(workflow=group, check=planning.CHECKS[group], expires=expires),
                    "unchanged":True}
    except (InvalidTag, ValueError, KeyError, TypeError, sqlite3.Error):
        raise Problem(INVALID) from None


def manage(state, data, action, tag):
    require(not staff_directory.central(state), "Use a named branch workspace.")
    if action == "shareChecklist":
        return publish(state, data, tag)
    if action == "inspectChecklist":
        require(set(data) == {"rev","code"}, INVALID)
        return inspect(data, tag)
    require(set(data) == {"rev","id"}, INVALID)
    rows = active(state)
    row = pick(rows, data.get("id"))
    rows.remove(row)
    state["private"]["bulletins"] = rows
    log(state, "Checklist revoked", row["id"])
    return {}

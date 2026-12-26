"""Server-selected, single-department vaults and case-only review copies."""
import base64
import hashlib
import json
import re
import secrets
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from hushcrew.core.domain import Problem, field, log, pick, require, uid
from hushcrew.core.workspace import location
from hushcrew.access import case_access

SCHEMA = 2
DENIED = "Workspace scope is missing or does not match. Open the original workspace."
NO_REVIEW = "This review is unavailable. Request a new code from the owner."


def identity():
    branch, department = location()
    return dict(schema=SCHEMA, workspace=uid(), branch=branch, department=department,
                owner=uid(), classification="Private")


def workspace(state):
    info = state.get("boundary")
    require(isinstance(info, dict) and info.get("schema") == SCHEMA
            and (info.get("branch"), info.get("department")) == location()
            and info.get("classification") == "Private"
            and all(isinstance(info.get(k), str) and re.fullmatch("[a-f0-9]{20}", info[k])
                    for k in ("workspace", "owner")), DENIED)
    return info["workspace"]


def check(state, *records):
    scope = workspace(state)
    require(all(isinstance(row, dict) and row.get("spaceId") == scope for row in records), DENIED)


def validate(state):
    """Reject mixed partitions before making any portion available to a caller."""
    from hushcrew.access import members
    from hushcrew.access import model_policy
    from hushcrew.agents import academy
    model_policy.settings(state)
    case_access.validate(state)
    scope = workspace(state)
    academy.validate_skills(state)
    members.validate(state, scope)
    cases = {c["id"] for c in state["cases"]}
    agents = {a["id"] for a in state["agents"]}
    require(len(cases) == len(state["cases"]) and len(agents) == len(state["agents"]), DENIED)
    for group in ("agents", "cases", "rules", "runs"):
        check(state, *state.get(group, ()))
    for case in state["cases"]:
        require(case.get("sharing", "Delegatable") in ("Delegatable", "Owner"), DENIED)
        require(case["agent"] in agents and set(case.get("related", ())) <= cases, DENIED)
        for task in case.get("followups", ()):
            require(task.get("sourceCase") == case["id"], DENIED)
        job = case.get("watchJob")
        if job is not None:
            require(job.get("spaceId") == scope and job.get("sourceCase") == case["id"]
                    and bool(job.get("scope")), DENIED)
    for agent in state["agents"]:
        for kind in ("working", "digests", "excerptSources"):
            require(set(agent.get(kind, {})) <= cases, DENIED)
        for note in agent.get("lessons", ()):
            check(state, note)
            if note.get("source") == "Owner note":
                require(not note.get("sourceCase"), DENIED)
            else:
                require(note.get("sourceCase") in cases, DENIED)
    for run in state.get("runs", ()):
        # Assignment can be checkpointed before the new case has been committed.
        require(run["agent"] in agents and (run["case"] in cases or run["kind"] == "Assignment"), DENIED)
    for rule in state.get("rules", ()):
        require(rule["agent"] in agents and all(r["case"] in cases for r in rule["sources"]), DENIED)
    queue = state["private"].get("watch", {}).get("queue", ())
    check(state, *queue)
    require(all(row.get("scope") for row in queue), DENIED)
    check(state, *state["private"].get("reviews", ()))
    check(state, *state["private"].get("bulletins", ()))


def suspend(state):
    """Restored and upgraded work needs fresh authorization, even with the same model."""
    config = state["private"].get("watch", {})
    config.pop("generation", None)
    state["private"].pop("reviews", None)
    state["private"].pop("bulletins", None)
    state["private"].pop("members", None)
    for row in config.get("queue", []):
        row["pendingConsent"] = True
    state["feeds"] = {}
    studio = state.setdefault("studio", {})
    studio["auto"] = False
    studio.pop("continuous", None)
    for case in state["cases"]:
        case.pop("continuous", None)
        if case.pop("watchJob", None) and case.get("automation") == "Assigned":
            case["automation"] = "Paused"


def migrate(state):
    """Only unversioned local vaults can enter this one-way upgrade."""
    from hushcrew.agents import memory
    require(location() == ("private", "owner") and "boundary" not in state, DENIED)
    memory.prepare(state)
    state["boundary"] = identity()
    scope = workspace(state)
    suspend(state)
    state["private"].get("watch", {}).pop("pager", None)
    state["private"].pop("notifications", None)
    numbers = {}
    for case in state["cases"]:
        label = f"SEC-{case['number']:03}"
        require(label not in numbers, "Duplicate case numbers. Migration stopped.")
        numbers[label] = case["id"]
        for task in case["followups"]:
            task["sourceCase"] = case["id"]
    for group in ("agents", "cases", "rules", "runs"):
        for row in state[group]:
            require("spaceId" not in row, DENIED)
            row["spaceId"] = scope
    for entry in state["private"].get("watch", {}).get("queue", ()):
        entry["spaceId"] = scope
    for agent in state["agents"]:
        for note in list(agent["lessons"]):
            source = note.get("source")
            if source != "Owner note":
                if source not in numbers:
                    state["private"].setdefault("quarantined", []).append(dict(agent=agent["id"], note=note))
                    agent["lessons"].remove(note)
                    continue
                note["sourceCase"] = numbers[source]
            note["spaceId"] = scope
    case_access.initialize(state)
    validate(state)
    log(state, "Private workspace upgraded", "Review source permissions before resuming monitoring.")


def can_delegate(case):
    return case_access.standard(case) and case.get("sharing", "Delegatable") == "Delegatable"


def restrict_sharing(state, data):
    case = pick(state["cases"], data.get("id"))
    check(state, case)
    require(can_delegate(case), "Evidence sharing is already disabled.")
    case["sharing"] = "Owner"
    case_access.propagate(state)
    log(state, "Evidence sharing disabled", f"SEC-{case['number']:03}")


def active_reviews(state):
    versions = {c["id"]: c.get("evidenceVersion", 0) for c in state["cases"] if can_delegate(c)}
    return [row for row in state["private"].get("reviews", ())
            if row["expires"] > time.time() and versions.get(row["case"]) == row["version"]]


def summaries(state):
    return [{k: r[k] for k in ("id", "name", "case", "expires")} for r in active_reviews(state)]


def issue(state, data, tag):
    """Materialize only owner-selected evidence. The reader never receives a vault key."""
    case = pick(state["cases"], data.get("case"))
    check(state, case)
    require(can_delegate(case), "Evidence sharing is disabled for this case.")
    name = field(data, "name", 60)
    hours = data.get("hours")
    require(type(hours) is int and 1 <= hours <= 24, "Choose 1 to 24 hours.")
    reviews = active_reviews(state)
    require(len(reviews) < 100, "Revoke an existing review before issuing another.")
    key = secrets.token_bytes(32)
    code = base64.urlsafe_b64encode(key).decode().rstrip("=")
    recipient = dict(name=name, expires=int(time.time()) + hours * 3600)
    text = {k: case[k] for k in ("title", "notes", "source", "group", "priority")}
    payload = json.dumps(dict(**recipient, evidence=text)).encode()
    nonce = secrets.token_bytes(12)
    sealed = nonce + AESGCM(key).encrypt(nonce, payload, review_context(tag))
    reviews.append(dict(**recipient, id=uid(), spaceId=workspace(state), case=case["id"],
                        version=case.get("evidenceVersion", 0), digest=hashlib.sha256(key).hexdigest(),
                        payload=sealed.hex()))
    state["private"]["reviews"] = reviews
    log(state, "Read-only case access granted", reviews[-1]["id"])
    return {"code": code}


def revoke(state, data):
    records = state["private"].get("reviews", [])
    row = pick(records, data.get("id"))
    records.remove(row)
    log(state, "Read-only case access revoked", row["id"])


def review_context(tag):
    return ("hushcrew/review/v1/" + "/".join(location())).encode() + tag


def sync_reviews(db, state):
    # Same transaction as the vault save. Recovery copies omit both representations.
    db.execute("CREATE TABLE IF NOT EXISTS reviews (digest TEXT PRIMARY KEY, payload BLOB NOT NULL)")
    reviews = active_reviews(state)
    if not reviews:
        db.execute("DELETE FROM reviews")
    else:
        placeholders = ",".join("?" for _ in reviews)
        db.execute(f"DELETE FROM reviews WHERE digest NOT IN ({placeholders})",
                   [row["digest"] for row in reviews])
        for row in reviews:
            if "payload" in row:
                db.execute("INSERT INTO reviews VALUES (?,?)", (row["digest"], bytes.fromhex(row["payload"])))
    state["private"]["reviews"] = [{k: v for k, v in row.items() if k != "payload"} for row in reviews]


def inspect_review(db, code, tag_length):
    """No owner session, vault decryption, role selection, or case lookup."""
    require(isinstance(code, str) and re.fullmatch(r"[a-zA-Z0-9_-]{43}", code), NO_REVIEW)
    key = base64.urlsafe_b64decode(code + "=")
    require(base64.urlsafe_b64encode(key).decode() == code + "=", NO_REVIEW)
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='reviews'").fetchone():
        raise Problem(NO_REVIEW)
    row = db.execute("SELECT reviews.payload, substr(vault.payload, 1, ?) FROM reviews, vault "
                     "WHERE vault.id=1 AND digest=?", (tag_length, hashlib.sha256(key).hexdigest())).fetchone()
    require(row, NO_REVIEW)
    try:
        data = json.loads(AESGCM(key).decrypt(row[0][:12], row[0][12:], review_context(row[1])))
    except (InvalidTag, ValueError):
        raise Problem(NO_REVIEW) from None
    require(data["expires"] > time.time(), NO_REVIEW)
    return data

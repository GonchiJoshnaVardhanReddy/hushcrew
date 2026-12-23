"""Named local accounts. A grant covers one version of one object, never the owner API."""
import hashlib
from hushcrew.access import gateway
import json
import secrets
import time

from hushcrew.agents import academy
from hushcrew.access import boundaries, case_access
from hushcrew.integrations import notifications
from hushcrew.access import staff_directory as directory
from hushcrew.core.domain import field, log, now, pick, require, uid

ADMIN = {"inviteMember", "assignMember", "revokeMember", "requestLink"}
ACTIONS = {"reviewer": "memberReview", "learning": "memberRule", "delivery": "memberDisconnect"}
AUTH = {"memberLogin", "memberEnroll"}
INVALID = "Could not sign in. Check your details and ask the owner to open team access."
CHANGED = "This assignment is no longer available. Ask the owner to assign it again."
HANDLE = directory.LABEL
IDLE = 900
LIFETIME = 3600


def role_of(row):
    return row["managedRole"] if row["role"] == "managed" else row["role"]


def validate(state, scope):
    directory.validate(state)
    accounts = state["private"].get("members", [])
    for row in accounts:
        if row.get("role") == "managed":
            require(not directory.central(state) and row.get("managedRole") in ACTIONS
                    and directory.HEX.fullmatch(row.get("anchor", "")) and directory.HEX.fullmatch(row.get("link", "")), CHANGED)
        else:
            require(row.get("role") in ACTIONS and not {"managedRole", "link", "anchor"}.intersection(row), CHANGED)
        require(row.get("spaceId") == scope
                and HANDLE.fullmatch(row.get("handle", "")) and row.get("id") and row.get("grant")
                and row.get("binding") and ("invitation" in row) != ("verifier" in row), CHANGED)
    for key in ("id", "handle", "grant"):
        require(len({m[key] for m in accounts}) == len(accounts), CHANGED)
    require(all(r.get("spaceId") == scope for r in state["private"].get("memberHistory", [])), CHANGED)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def assignment(state, role, target):
    """Only the returned fields can reach a member. Bind to the exact item being decided."""
    if role == "reviewer":
        row = next((c for c in state["cases"] if c["id"] == target), None)
        if not row or not boundaries.can_delegate(row):
            return None, None
        view = {k: row[k] for k in ("number", "title", "group", "source", "priority", "notes")}
        version = row.get("evidenceVersion", 0)
    elif role == "learning":
        rule = next((r for r in state["rules"] if r["id"] == target and r["state"] == "Pending"), None)
        if (not rule or rule.get("needsReview") or not pick(state["agents"], rule["agent"])["active"]
                or not case_access.rules_allowed(state, rule)):
            return None, None
        blocked = {c["id"] for c in state["cases"] if not boundaries.can_delegate(c)}
        if any(r["case"] in blocked for r in rule["sources"]):
            return None, None
        previous = academy.active_rules(state, rule["agent"], rule["group"], rule["kind"])
        view = {k: rule[k] for k in ("name", "proposal", "origin", "version")}
        view["replaces"] = bool(previous)
        version = [rule["agent"], rule["sources"], [r["id"] for r in previous]]
    elif role == "delivery" and target == "slack":
        channel = notifications.settings(state)
        if not channel or not channel.get("connectionId"):
            return None, None
        view = {"destination": "Slack"}
        version = [channel["connectionId"], channel["url"]]
    else:
        return None, None
    return digest(json.dumps([role, target, view, version], sort_keys=True)), view


def visible(state, row):
    if row.get("completed"):
        return None
    binding, view = assignment(state, role_of(row), row["target"])
    return view if binding == row["binding"] else None


def owner_view(state):
    accounts = []
    for row in state["private"].get("members", []):
        info = {k: row[k] for k in ("id", "handle", "role", "target", "grant")}
        info.update(role=role_of(row), directory=directory.status(row))
        if "invitation" in row:
            info["status"] = ("Invite expired" if row["expires"] <= time.time() else
                              "Invited" if visible(state, row) else "Invite invalid")
        else:
            info["status"] = ("Completed" if row.get("completed") else
                              "Active" if visible(state, row) else "Needs reassignment")
        accounts.append(info)
    return dict(accounts=accounts, directory=directory.owner_view(state), history=state["private"].get("memberHistory", [])[:50],
                deliveryReady=bool(notifications.settings(state).get("connectionId")))


def administer(state, action, data):
    rows = state["private"].setdefault("members", [])
    result = {}
    if action == "inviteMember":
        handle = field(data, "handle", 40).lower()
        require(HANDLE.fullmatch(handle) and handle not in ("admin", "owner", "system"),
                "Choose a login of 3–40 letters, digits, dots, dashes or underscores. Start with a letter.")
        require(len(rows) < 100 and not any(m["handle"] == handle for m in rows),
                "Check for an existing login or remove an unused account.")
        code = secrets.token_urlsafe(32)
        row = dict(id=uid(), spaceId=state["boundary"]["workspace"], handle=handle,
                   invitation=digest(code), expires=int(time.time()) + 1800)
        rows.append(row)
        result = dict(invite=code)
    else:
        row = pick(rows, data.get("id"))
        require(row["grant"] == data.get("grant"), "Workspace changed. Refresh before retrying.")
        if action == "requestLink":
            return directory.request(state, row)
        if action == "revokeMember":
            rows.remove(row)
            log(state, "Employee access revoked", row["id"])
            return {}
        require(action == "assignMember" and "verifier" in row, "Revoke this invitation and create a new one.")
    role, target = field(data, "role"), field(data, "target")
    binding, _ = assignment(state, role, target)
    require(binding, "Select available evidence, a pending rule or a newly connected Slack channel.")
    if row.get("role") == "managed":
        require(directory.status(row) == "Linked", directory.DENIED)
        row["managedRole"] = role
    else:
        row["role"] = role
    row.update(target=target, binding=binding, grant=uid(), completed=False)
    log(state, "Employee invited" if result else "Employee reassigned",
        f"{row['id']} · {role} · {target}")
    return result


def verifier(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=3,
                          maxmem=64*1024**2, dklen=32).hex()


def authenticate(state, action, data):
    expected = {"handle", "password", "invite"} if action == "memberEnroll" else {"handle", "password"}
    require(set(data) == expected, INVALID)
    handle, password = data.get("handle"), data.get("password")
    require(isinstance(handle, str) and isinstance(password, str)
            and 15 <= len(password) <= 256, INVALID)
    row = next((m for m in state["private"].get("members", []) if m["handle"] == handle.strip().lower()), None)
    if action == "memberEnroll":
        code = data.get("invite")
        require(row and "invitation" in row and isinstance(code, str) and len(code) == 43
                and secrets.compare_digest(row["invitation"], digest(code))
                and row["expires"] > time.time() and visible(state, row), INVALID)
        salt = secrets.token_hex(16)
        row.update(salt=salt, verifier=verifier(password, salt))
        del row["invitation"], row["expires"]
        log(state, "Employee account activated", row["id"])
    else:
        # Equal password work for unknown, pending and registered logins.
        candidate = verifier(password, (row or {}).get("salt", "00"*16))
        require(row and "verifier" in row and secrets.compare_digest(candidate, row["verifier"]), INVALID)
    return row


def drop_sessions(session, account):
    clients = session.get("employees", {})
    stamp = time.monotonic()
    for ref, client in list(clients.items()):
        if client["id"] == account or min(client["idle"], client["end"]) <= stamp:
            del clients[ref]


def start_session(session, row):
    drop_sessions(session, row["id"])
    token = secrets.token_urlsafe(32)
    clients = session.setdefault("employees", {})
    stamp = time.monotonic()
    clients[digest(token)] = dict(principal=gateway.current(), id=row["id"], grant=row["grant"], scope=row["spaceId"],
                                  idle=stamp+IDLE, end=stamp+LIFETIME)
    return token


def lookup(session, token, state, *, refresh=False):
    clients = session.get("employees", {})
    ref = digest(token)
    ticket = clients.get(ref)
    stamp = time.monotonic()
    if not ticket or ticket.get("principal") != gateway.current():
        return None
    if stamp < min(ticket["idle"], ticket["end"], session["until"]):
        for row in state["private"].get("members", []):
            if (row["id"] == ticket["id"] and row["spaceId"] == ticket["scope"]
                    and row["grant"] == ticket["grant"] and "verifier" in row):
                if refresh:
                    ticket["idle"] = stamp+IDLE
                return row
    del clients[ref]
    return None


def member_view(state, row):
    return {"member": dict(handle=row["handle"], role=role_of(row), grant=row["grant"],
                           completed=row["completed"], task=visible(state, row),
                           location=[state["boundary"][k] for k in ("branch", "department")])}


async def decide(state, row, action, data):
    require(data.get("grant") == row["grant"] and ACTIONS[role_of(row)] == action, CHANGED)
    task = visible(state, row)
    require(task, CHANGED)
    entry = dict(spaceId=row["spaceId"], member=row["id"], handle=row["handle"], role=role_of(row),
                 grant=row["grant"], target=row["target"], at=now())
    if action == "memberReview":
        require(set(data) == {"grant", "decision", "note"} and data["decision"] in
                ("Reviewed", "Missing evidence", "Escalate"), "Choose a review decision.")
        entry.update(decision=data["decision"], note=field(data, "note", 600),
                     label=f"SEC-{task['number']:03}")
    elif action == "memberRule":
        require(set(data) == {"grant", "decision"} and data["decision"] in ("Approve", "Reject"),
                "Choose a rule decision.")
        operation = "approveRule" if data["decision"] == "Approve" else "rejectRule"
        await academy.change(state, None, operation, dict(id=row["target"], text=task["proposal"]),
                             None, reviewer=row["handle"])
        entry.update(decision=data["decision"], label=task["name"])
    else:
        require(set(data) == {"grant"}, CHANGED)
        notifications.configure(state, {"enabled": False})
        entry.update(decision="Disconnected", label="Slack")
    row["completed"] = True
    state["private"].setdefault("memberHistory", []).insert(0, entry)
    log(state, "Employee decision", f"{row['id']} · {entry['label']} · {entry['decision']}")

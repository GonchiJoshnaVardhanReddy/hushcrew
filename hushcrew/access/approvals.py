"""One-use owner confirmations. Keep only a digest of the request in the unlocked session."""
import hashlib
import json
import secrets
import time

from hushcrew.access import boundaries
from hushcrew.core.domain import require

TTL = 90
INVALID = "Approval expired or changed. Review the action again."
LABELS = {
    "shareChecklist":"Release only the workflow name and its fixed checklist for 15 minutes",
    "issueReview":"Issue a bearer code for the selected title, source and evidence",
    "inviteMember":"Invite an employee to the selected assignment",
    "assignMember":"Change an employee assignment",
    "approveLink":"Link the branch account to the selected directory identity",
    "modelAccess":"Apply the selected model and memory permissions",
    "provider":"Change the workspace model connection",
    "addServer":"Connect to this MCP server and list its resources",
    "notifications":"Send eligible case numbers and status labels to the selected Slack webhook",
    "reconcileDelivery":"Resolve the outstanding Slack batch",
    "pager":"Read incidents from the selected PagerDuty service",
    "alertSource":"Read new alerts and run reviews with the current model",
    "authorizeQueue":"Resume matching queued records with the selected connection",
    "approveRule":"Publish this check for future matching reviews",
    "install":"Install this marketplace item in the current workspace",
    "restoreRule":"Restore the saved check",
    "limits":"Apply workspace and role spending limits",
    "reconcileBudget":"Record checked monthly usage and release any cloud connection hold",
    "reconcileRecovery":"Confirm the restored permission review without restarting any jobs",
    "resolve":"Record the selected decision and close this case",
    "continuous":"Enable automatic review for future cases",
    "background":"Allow the review worker to operate while locked",
    "defaultProtection":"Change minimum protection for future cases and alerts",
    "protectCase":"Permanently tighten protection on this case and dependent cases",
    "restrictSharing":"Permanently disable sharing and export for this case",
}


def required(action, data):
    if action in ("pager","alertSource","notifications","continuous","background"):
        return data.get("enabled") is True
    if action == "provider" and data.get("provider") == "guided":
        return False
    return action in LABELS


def summary(state, action, data, *, pending=None):
    lines = [LABELS[action], "Workspace " + "/".join(boundaries.location()) + " · revision " + str(state["rev"])]
    case_id = data.get("case") or data.get("target") or data.get("id")
    case = next((c for c in state["cases"] if c["id"] == case_id), None)
    if case:
        lines.append(f"SEC-{case['number']:03} · evidence version {case.get('evidenceVersion',0)+1}")
    for field in ("destination","workflow","provider","model","feed","role","handle","hours",
                  "protection","outcome","decision","limit","region","service"):
        value = data.get(field)
        if isinstance(value, (str, int)) and value:
            lines.append(field.capitalize()+" · "+json.dumps(value,ensure_ascii=True)[:160])
    if action == "addServer":
        from hushcrew.integrations import connectors
        require(isinstance(data.get("url"), str), INVALID)
        url = connectors.endpoint(data["url"])
        lines.append("Server · "+str(url.copy_with(path="/")))
    if action == "reconcileBudget":
        for field in ("period", "reserved", "actual", "roles"):
            lines.append(field.capitalize()+" · "+json.dumps(data.get(field), sort_keys=True)[:320])
    if action == "reconcileRecovery":
        from hushcrew.core import recovery
        review = recovery.matrix(state)
        require(review and data.get("stamp") == review["stamp"], INVALID)
        lines.append(f"{review['cases']} cases · {review['queued']} queued · {review['stamp'][:16]}")
        lines.append("Old accounts, sharing codes and worker permissions stay disabled.")
    if action == "authorizeQueue":
        from hushcrew.operations import watch
        counts = watch.consent_summary(state, pending)
        lines.append(f"{counts['matchingQueued']} of {counts['awaitingConsent']} pending records match.")
        for source, count in sorted(counts["matchingSources"].items()):
            lines.append(f"{source} · {count}")
        lines.append("Other queued records stay paused.")
    if action == "limits":
        for field in ("allocation", "caps"):
            lines.append(field.capitalize()+" · "+json.dumps(data.get(field), sort_keys=True)[:320])
    if action == "notifications":
        value = str(data.get("url",""))
        lines.append("Webhook fingerprint · "+hashlib.sha256(value.encode()).hexdigest()[:12])
    if action == "install":
        from hushcrew.agents import academy
        from hushcrew.core.domain import pick
        item = pick(academy.catalog(state), data.get("id"))
        lines.append(f"{item['name']} · v{item['version']} · {item['category']}")
        if item["category"] == "Skill":
            lines.append("Workflows · " + ", ".join(item["groups"]))
            lines.append("The selected model can receive this guidance as text. No tools are granted.")
            if item.get("family"):
                previous = next((p for p in state["customSkills"] if p["family"] == item["family"]
                                 and p["id"] in state["installed"]), None)
                if previous:
                    lines.append("Replaces v" + str(previous["version"]))
                lines.append("SHA-256 · " + item["checksum"][:16])
    if action in ("alertSource","authorizeQueue","background","continuous","pager"):
        lines.append("Model connection · "+str(state["provider"]))
    lines.append("Confirm within 90 seconds.")
    return "\n".join(lines)


def check(session, state, action, data, token):
    """Called under the writer lock after checking the session and revision."""
    if not required(action, data) and token is None:
        return
    entries = session.setdefault("approvals", {})
    # A failed or changed confirmation is consumed as well.
    grant = entries.pop(token, None) if token is not None else None
    require(required(action, data), INVALID)
    request = [boundaries.workspace(state), state["rev"], action, data]
    pending = None
    if action == "authorizeQueue":
        from hushcrew.operations import watch
        require(set(data) == {"rev"}, INVALID)
        pending = watch.pending_entries(state)
        require(pending[1], "Reconnect the original source and model before approving queued work.")
        # Fingerprint the exact matching records. Only counts and fixed labels reach the preview.
        request.append(pending[1])
    try:
        body = json.dumps(request, sort_keys=True, allow_nan=False, separators=(",",":")).encode()
    except (ValueError, TypeError, RecursionError):
        require(False, INVALID)
    digest = hashlib.sha256(body).digest()
    now = time.monotonic()
    if token is not None:
        require(grant and now < grant[0] and secrets.compare_digest(digest, grant[1]), INVALID)
        return
    message = summary(state, action, data, pending=pending)
    while len(entries) >= 12:
        del entries[next(iter(entries))]
    token = secrets.token_urlsafe(32)
    entries[token] = (now+TTL,digest)
    return {"approval":token, "summary":message, "expiresIn":TTL}

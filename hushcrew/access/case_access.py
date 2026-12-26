"""Classification and source tracking are server decisions, independent of model text."""
import hashlib
import secrets
import time

from hushcrew.core.domain import log, pick, require

LEVELS = ("Standard", "Local", "Sealed")
MISSING = "Case protection or source history is missing. Check the workspace."
DENIED = "Case protection blocks this destination. Use an allowed local connection."
PREVIEW_TTL = 600


def initialize(state):
    """One-time conversion of pre-classification vaults using the saved run references."""
    if "protectionVersion" in state:
        return
    require(not any("protection" in c or "inputs" in c for c in state["cases"]), MISSING)
    state.update(protectionVersion=1, defaultProtection="Standard")
    cases = {c["id"]: c for c in state["cases"]}
    notes = {n["id"]: n for a in state["agents"] for n in a.get("lessons", [])}
    rules = {r["id"]: r for r in state.get("rules", [])}
    for case in cases.values():
        case.update(protection="Standard", inputs=[])
    for run in state.get("runs", []):
        case = cases.get(run["case"])
        if not case:
            continue
        sources = set()
        for item in run.get("notes", []):
            if item not in notes:
                case["protection"] = "Sealed"
            elif notes[item].get("sourceCase"):
                sources.add(notes[item]["sourceCase"])
        for item in run.get("procedures", []):
            if item not in rules:
                case["protection"] = "Sealed"
            else:
                sources.update(row["case"] for row in rules[item]["sources"])
        link(case, sources)
    propagate(state)
    state.pop("chatConnection", None)


def validate(state):
    require(state.get("protectionVersion") == 1 and state.get("defaultProtection") in LEVELS, MISSING)
    cases = {c["id"]: c for c in state["cases"]}
    for c in cases.values():
        require(c.get("protection") in LEVELS and type(c.get("inputs")) is list, MISSING)
        for origin in c["inputs"]:
            require(type(origin) is str and origin in cases and origin != c["id"]
                    and cases[origin].get("protection") in LEVELS
                    and LEVELS.index(cases[origin]["protection"]) <= LEVELS.index(c["protection"]), MISSING)
        if "attachment" in c:
            item = c["attachment"]
            require(set(item) == {"server","digest","resource","version"} and
                    all(isinstance(v,str) and v for v in item.values()), MISSING)
    for run in state.get("runs", []):
        if "origins" in run:
            require(type(run["origins"]) is list and run["case"] in cases and
                    set(run["origins"]) <= set(cases[run["case"]]["inputs"]), MISSING)
    for rule in state.get("rules", []):
        require(bool(rule.get("sources")), MISSING)


def create(state, case, data, feed):
    default = state["defaultProtection"]
    level = data.get("protection", default)
    if feed and level in LEVELS:
        level = max(default, level, key=LEVELS.index)
    require(level in LEVELS and LEVELS.index(level) >= LEVELS.index(default), DENIED)
    case.update(protection=level, inputs=[])
    if level != "Standard":
        case["sharing"] = "Owner"


def link(case, sources):
    case["inputs"] = sorted((set(case["inputs"]) | set(sources)) - {case["id"]})


def propagate(state):
    """A later restriction follows every saved dependency, even after a note is removed."""
    from hushcrew.agents import note_index
    note_index.discard(state)
    cases = {c["id"]: c for c in state["cases"]}
    dependants = {}
    for c in cases.values():
        for origin in c["inputs"]:
            dependants.setdefault(origin, []).append(c)
    queue = [c for c in cases.values() if not standard(c)]
    while queue:
        c = queue.pop()
        for child in dependants.get(c["id"], []):
            if LEVELS.index(child["protection"]) < LEVELS.index(c["protection"]):
                child["protection"] = c["protection"]
                queue.append(child)
    restricted = [c for c in cases.values() if not standard(c) or c.get("sharing") == "Owner"]
    while restricted:
        parent = restricted.pop()
        for child in dependants.get(parent["id"], []):
            if child.get("sharing") != "Owner":
                child["sharing"] = "Owner"
                restricted.append(child)
    for case in cases.values():
        if standard(case):
            case["related"] = [i for i in case.get("related", []) if i in cases and shareable_source(cases[i])]
            continue
        case.update(sharing="Owner", related=[])
        case.pop("continuous", None)
        job = case.get("watchJob")
        if job and case.get("automation") in ("Paused", "Assigned"):
            if job.get("scheduled"):
                case.pop("watchJob")
            else:
                job["held"] = True
            case["automation"] = "Paused"


def tighten(state, data):
    level = data.get("protection")
    require(level in LEVELS, MISSING)
    if data.get("id"):
        case = pick(state["cases"], data["id"])
        require(LEVELS.index(level) > LEVELS.index(case["protection"]), "Choose stronger protection.")
        case["protection"] = level
        propagate(state)
        state.pop("chatConnection", None)
        log(state, "Case protection tightened", case["id"]+" · "+level)
    else:
        state["defaultProtection"] = level
        # Retain the original minimum for records already in the queue.
        for row in state["private"].get("watch", {}).get("queue", []):
            row["protection"] = max(row.get("protection", "Standard"), level, key=LEVELS.index)
        log(state, "New case protection changed", level)


def standard(case):
    return case.get("protection") == "Standard"


def allows(case, provider):
    return (provider == "guided" or standard(case)
            or (case.get("protection") == "Local" and provider == "ollama"))


def shareable_source(case):
    """Only these titles may participate in comparisons across cases."""
    return standard(case) and case.get("sharing") != "Owner"


def eligible_agent(state, agent, case):
    from hushcrew.access import boundaries
    boundaries.check(state, agent, case)
    require(agent["active"], "This appointment is retired.")
    notes = []
    sources = None
    for note in agent.get("lessons", ()):
        require(note.get("spaceId") == agent["spaceId"], boundaries.DENIED)
        origin = note.get("sourceCase")
        if note["source"] == "Owner note" and not origin:
            notes.append(note)
        elif origin:
            if sources is None:
                sources = {c["id"]: c for c in state["cases"]}
            source = sources.get(origin)
            if (source and source.get("spaceId") == agent["spaceId"]
                    and note.get("sourceVersion", 0) == source.get("evidenceVersion", 0)
                    and (origin == case["id"] or shareable_source(source))):
                notes.append(note)
    return dict(agent, lessons=notes)


def rules_allowed(state, rule, target=None):
    from hushcrew.agents import lineage
    scope = state.get("boundary", {}).get("workspace")
    if not scope or rule.get("spaceId") != scope:
        return False
    cases = {c["id"]: c for c in state["cases"] if c.get("spaceId") == scope}
    if target is not None and target not in cases:
        return False
    view = None
    for src in rule.get("sources", ()):
        case = cases.get(src["case"])
        if (not case or src.get("version", 0) != case.get("evidenceVersion", 0)
                or (src["case"] != target and not shareable_source(case))):
            return False
        refs = src.get("noteRefs", {})
        if refs:
            view = view or lineage.View(state)
            if (not all(k.startswith("note/") for k in refs) or not view.valid(case, refs)
                    or (target is not None and (target not in cases or not view.valid(cases[target], refs)))):
                return False
    return bool(rule.get("sources"))


def export_case(state, data):
    case = pick(state["cases"], data.get("id"))
    require(standard(case) and case.get("sharing") != "Owner", DENIED)
    require(set(data) == {"rev","id","version"} and type(data["version"]) is int
            and data["version"] == case.get("evidenceVersion", 0), MISSING)
    # Never serialize the entire case. New private fields must not enter downloads by default.
    record = {k: case[k] for k in ("number","group","title","priority","owner","source","notes","state","protection")}
    record["evidenceVersion"] = case.get("evidenceVersion", 0)
    record["followups"] = [{k:t[k] for k in ("title","owner","due","done")} for t in case["followups"]
                           if not t.get("origin")]
    if case.get("attachment"):
        record["attachment"] = case["attachment"]
    log(state, "Case evidence exported", case["id"])
    return {"record": record}


def preview(session, state, connector, resource, catalog):
    """Cache provenance server-side. A form cannot invent a verified resource."""
    entries = session.setdefault("resourcePreviews", {})
    while len(entries) >= 12:
        del entries[next(iter(entries))]
    token = secrets.token_urlsafe(24)
    entries[token] = dict(expires=time.monotonic()+PREVIEW_TTL, scope=state["boundary"]["workspace"],
                          text=catalog["text"], identity=connector.get("identity"),
                          origin=dict(server=connector["id"],
                                      version=connector.get("identity", {}).get("version","builtin"),
                                      resource=hashlib.sha256(resource.encode()).hexdigest(),
                                      digest=hashlib.sha256(catalog["text"].encode()).hexdigest()))
    return token


def attach(session, state, case, data):
    token = data.get("preview")
    if not token:
        return
    require(type(token) is str, MISSING)
    item = session.get("resourcePreviews", {}).pop(token, None)
    require(item and item["scope"] == case["spaceId"] and item["expires"] > time.monotonic()
            and item["text"].strip() in case["notes"], "Preview expired or changed. Attach the resource again.")
    cid = item["origin"]["server"]
    if cid == "builtin":
        require("handbook" in state["installed"], DENIED)
    else:
        require(pick(state["connectors"], cid).get("identity") == item["identity"], DENIED)
    case["attachment"] = item["origin"]

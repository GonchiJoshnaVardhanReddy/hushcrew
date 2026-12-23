"""Track reusable case memory. Audit records are kept separately from prompt inputs."""
from hushcrew.access import case_access, model_policy
from hushcrew.agents import academy, verification
from hushcrew.core.domain import CLOSED, now, require

STALE = "Memory used by this review has changed. Grade the old draft and prepare a fresh brief."


class View:
    """One short-lived lookup per projection. No cached authorization crosses a request."""

    def __init__(self, state):
        self.state = state
        self.source_keys = {}
        self.runs = {r["id"]: r for r in state.get("runs", ())}
        self.cases = {c["id"]: c for c in state["cases"]}
        self.scope = state["boundary"]["workspace"]
        self.notes = {}
        if model_policy.settings(state)["notes"]:
            today = now()[:10]
            for agent in state["agents"]:
                if not agent["active"] or agent.get("spaceId") != self.scope:
                    continue
                for note in agent.get("lessons", ()):
                    if (note.get("spaceId") == self.scope and not note.get("needsReview")
                            and (not note.get("expires") or note["expires"] > today)):
                        self.notes[note["id"]] = (agent["id"], note)
        self.rules = {r["id"]: r for r in state.get("rules", ()) if r["state"] == "Active"}
        installed = set(state.get("installed", ()))
        self.skills = {p["id"]: p for p in academy.catalog(state)
                       if p["id"] in installed and p["category"] == "Skill"}

    def valid(self, case, refs):
        if not isinstance(refs, dict) or case.get("spaceId") != self.scope:
            return False
        for key, stamp in refs.items():
            kind, _, ident = key.partition("/")
            if kind == "note":
                pair = self.notes.get(ident)
                if not pair or stamp != verification.digest(pair):
                    return False
                note = pair[1]
                if note["scope"] not in ("All workflows", case["group"]):
                    return False
                origin = note.get("sourceCase")
                if origin:
                    source = self.cases.get(origin)
                    if (not source or source.get("spaceId") != self.scope or
                            source.get("evidenceVersion", 0) != note.get("sourceVersion", 0) or
                            (origin != case["id"] and not case_access.shareable_source(source))):
                        return False
                elif note.get("source") != "Owner note":
                    return False
            elif kind == "rule":
                rule = self.rules.get(ident)
                if (not rule or rule.get("spaceId") != self.scope or rule["group"] != case["group"]
                        or stamp != rule_stamp(rule) or not case_access.rules_allowed(self.state, rule, case["id"])):
                    return False
            elif kind == "skill":
                skill = self.skills.get(ident)
                if not skill or case["group"] not in skill["groups"] or stamp != verification.digest(skill):
                    return False
            else:
                return False
        return True

    def reusable(self, case, run_id, author=None):
        run = self.runs.get(run_id)
        if case["id"] not in self.source_keys:
            self.source_keys[case["id"]] = verification.source_key(case)
        return bool(run and run["status"] == "Complete" and not run.get("historyOnly")
                    and run["case"] == case["id"] and run.get("spaceId") == self.scope
                    and (author is None or run["agent"] == author)
                    and run.get("sourceKey") == self.source_keys[case["id"]]
                    and self.valid(case, run.get("memorySources")))

    def read(self, agent, case, *, prune=False):
        """Return only the original model fields. Never send identifiers or dependency stamps."""
        if case.get("spaceId") != self.scope or agent.get("spaceId") != self.scope:
            return [], {}, {}
        key = case["id"]
        refs = {}
        recent, excerpts = [], {}
        rows = agent.get("working", {}).get(key, ())
        origins = agent.get("excerptSources", {}).get(key, {})
        digest = agent.get("digests", {}).get(key, {})

        def live(row):
            if (row.get("historyOnly") or case["state"] in CLOSED or not agent["active"]
                    or agent.get("spaceId") != self.scope or row.get("version") != case.get("evidenceVersion", 0)):
                return False
            run_id = row.get("run")
            if not run_id:
                return row.get("kind") == "Assignment"
            if not self.reusable(case, run_id, agent["id"]):
                return False
            refs.update(self.runs[run_id]["memorySources"])
            return True

        for row in rows:
            if live(row):
                recent.append(row)
        for kind, text in digest.items():
            origin = origins.get(kind, {})
            if origin.get("hash") == verification.digest(text) and live(origin):
                excerpts[kind] = text
        if prune:
            # Keep restored human feedback visible as history until the owner clears it.
            saved = [row for row in rows if row.get("historyOnly") or row in recent]
            for name, values in (("working", saved), ("digests", excerpts),
                                 ("excerptSources", {k: origins[k] for k in excerpts})):
                if values:
                    agent[name][key] = values
                else:
                    agent.get(name, {}).pop(key, None)
        clean = [{k: row[k] for k in ("kind", "text", "at")} for row in recent]
        return clean, excerpts, refs

    def parents(self, case, kind, reads):
        refs = {}
        if kind == "Chief handoff":
            for item in verification.stages(case)[:2]:
                require(item and self.reusable(case, item["run"], item["author"]), STALE)
                refs.update(self.runs[item["run"]]["memorySources"])
        if "tasks" in reads:
            for task in prompt_tasks(self, case):
                if task.get("planRun") and task["planRun"] != "Guided":
                    refs.update(self.runs[task["planRun"]]["memorySources"])
        return refs


def prompt_tasks(view, case):
    """Keep old tasks in the operator UI. Exclude stale generated titles from model reads."""
    return [t for t in case.get("followups", ()) if not t["done"] and
            (not t.get("planRun") or t["planRun"] == "Guided" or view.reusable(case, t["planRun"]))]


def rule_stamp(rule):
    return verification.digest([rule["agent"], rule["version"], rule["text"], rule["activated"]])


def inputs(agent, notes, rules, skills):
    refs = {"note/"+n["id"]: verification.digest([agent["id"], n]) for n in notes}
    for rule in rules:
        refs["rule/"+rule["id"]] = rule_stamp(rule)
        for source in rule["sources"]:
            refs.update(source.get("noteRefs", {}))
    refs.update({"skill/"+p["id"]: verification.digest(p) for p in skills})
    return refs


def prune(state):
    """Remove unusable prompt copies without changing case records or their grades."""
    view = View(state)
    for agent in state["agents"]:
        keys = set(agent.get("working", {})) | set(agent.get("digests", {})) | set(agent.get("excerptSources", {}))
        for key in keys:
            if key in view.cases:
                view.read(agent, view.cases[key], prune=True)


def isolate(state):
    """An offline copy cannot establish what was withdrawn after it was made."""
    for agent in state["agents"]:
        for note in agent.get("lessons", ()):
            note["needsReview"] = True
        agent.pop("digests", None)
        agent.pop("excerptSources", None)
        for key, rows in list(agent.get("working", {}).items()):
            history = [dict(row, historyOnly=True) for row in rows if row["kind"] == "Human feedback"]
            if history:
                agent["working"][key] = history
            else:
                del agent["working"][key]
    for run in state.get("runs", ()):
        if run.get("provider") != "guided" or run.get("memorySources"):
            run["historyOnly"] = True
    for rule in state.get("rules", ()):
        if rule["state"] == "Pending":
            rule["needsReview"] = True
        elif rule["state"] in ("Active", "Paused"):
            rule["state"] = "Archived"
    local = {p["id"] for p in state.get("customSkills", ())}
    state["installed"] = [i for i in state.get("installed", ["handbook"]) if i not in local]
    state["memoryRestoredAt"] = now()

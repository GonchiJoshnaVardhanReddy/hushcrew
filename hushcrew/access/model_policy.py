"""Owner permissions and outbound content contracts for the four generation paths."""
import json
import re

from hushcrew.integrations import alerts
from hushcrew.access import boundaries
from hushcrew.access import gateway
from hushcrew.core.domain import active, check_model, log, require

PURPOSES = ("setup", "chat", "cases", "learning")
DEFAULT = {**dict.fromkeys(PURPOSES, "selected"), "notes": True, "embeddings": True}
INVALID = "Invalid model access policy. Review Settings → Model access."
DENIED = "Model access is blocked for this task. Check Model access or switch to Guided mode."
BAD_CONTEXT = "Unexpected model input. No request sent."
BAD_OUTPUT = "The model did not return a usable text response. Review the connection and try again."
PROFILE = {"name", "job", "company", "business", "focus", "question", "detail"}
PREFERENCES = {"displayName", "SOUL.md", "USER.md"}
CASE_FIELDS = {"profile", "case", "recent", "preferences", "approvedNotes", "reviewPlan", "toolResults"}
OPTIONAL = {"olderExcerpts", "reviewGuidance", "reviewerFeedback"}
# Each generation route has its own allowed payload. Never copy a whole vault into the adapter.
FIELDS = {
    "setup": PROFILE | {"preferences"},
    "chat": {"question", "summary", "preferences", "profile", "recent"},
    "learning": {"workflow", "task", "review", "draft"},
}
INVALID_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff\u202a-\u202e\u2066-\u2069]")


def validate(value):
    require(type(value) is dict and value.keys() == DEFAULT.keys()
            and all(value[k] in ("selected", "local", "off") for k in PURPOSES)
            and type(value["notes"]) is bool and type(value["embeddings"]) is bool, INVALID)
    return value


def settings(state):
    # Existing installations retain their chosen provider and environment opt-in.
    return validate(state.get("modelAccess", DEFAULT)).copy()


def case_policy(state):
    cfg = settings(state)
    return cfg["cases"], cfg["notes"], cfg["embeddings"]


def configure(state, data):
    require(set(data) <= {"rev", "policy"}, INVALID)
    policy = validate(data.get("policy"))
    old = case_policy(state)
    if any(settings(state)[k] != policy[k] for k in ("setup", "chat")):
        state.pop("chatConnection", None)
    state["modelAccess"] = policy.copy()
    changed = old != case_policy(state)
    if changed:
        from hushcrew.agents import note_index
        note_index.discard(state)
        alerts.pause(state)
        state["studio"]["auto"] = False
        for row in state["private"].get("watch", {}).get("queue", []):
            row["pendingConsent"] = True
        for case in state["cases"]:
            job = case.get("watchJob")
            if not job or case.get("automation") not in ("Assigned", "Paused"):
                continue
            if job.get("scheduled"):
                case.pop("watchJob")
                if not job["attempts"]:
                    case.pop("automation", None)
                    continue
            else:
                job["held"] = True
            case["automation"] = "Paused"
    log(state, "Model access updated", "Case automation paused" if changed else "Task permissions saved")
    return {"paused": changed}


def permits(state, purpose):
    require(purpose in PURPOSES and gateway.owner(gateway.current()), DENIED)
    mode = settings(state)[purpose]
    if state.get("recoveryHold"):
        return False
    if state.get("budgetReview") and state["provider"] in ("api", "plan"):
        return False
    return mode != "off" and (state["provider"] == "ollama"
                              or (state["provider"] in ("api", "plan") and mode == "selected"))


def profile_for(state):
    return state["profile"] if permits(state, "setup") else dict.fromkeys(PROFILE, "")


def check_fields(value, names):
    require(type(value) is dict and set(value) == names, BAD_CONTEXT)


def strings(value, names):
    check_fields(value, names)
    require(all(isinstance(v, str) for v in value.values()), BAD_CONTEXT)


def encode_context(ctx):
    """Apply the same UTF-8 limit at reservation and at the provider boundary."""
    require(type(ctx) is dict, BAD_CONTEXT)
    try:
        encoded = json.dumps(ctx, ensure_ascii=False, allow_nan=False)
        length = len(encoded.encode("utf-8"))
    except (TypeError, ValueError, RecursionError):
        require(False, BAD_CONTEXT)
    require(length <= 256 * 1024, BAD_CONTEXT)
    return encoded


def validate_context(state, role, purpose, ctx, step):
    """Allow only server-defined data shapes before making a paid reservation."""
    from hushcrew.agents import runtime
    require(permits(state, purpose), DENIED)
    agent = active(state, role)
    require(agent is not None and type(ctx) is dict, BAD_CONTEXT)
    boundaries.check(state, agent)
    if purpose == "cases":
        require(isinstance(step, runtime.Step) and step.role == role and step.kind != "Assignment", BAD_CONTEXT)
        case = next((c for c in state["cases"] if c["id"] == step.case), None)
        require(case and runtime.authorize(state, case, agent, step.kind) == step, BAD_CONTEXT)
        from hushcrew.agents import verification
        if step.kind == "Second opinion":
            require(set(step.reads) <= {"record", "dates"}, BAD_CONTEXT)
            expected = verification.source_context(case)
            expected["toolResults"] = {k: runtime.tool_result(state, case, k) for k in step.reads}
            require(ctx == expected, BAD_CONTEXT)
        else:
            if step.kind == "Chief handoff":
                pair = verification.comparison(state, case)
                require(all(ctx.get(k) == v for k, v in pair.items()), BAD_CONTEXT)
            require(isinstance(ctx.get("recent"), list), BAD_CONTEXT)
            check_fields(ctx, CASE_FIELDS | runtime.STEP_FIELDS[step.kind] | (OPTIONAL & ctx.keys()))
            require(all(isinstance(ctx[k], str) for k in runtime.STEP_FIELDS[step.kind]), BAD_CONTEXT)
            record = ctx["case"]
            keys = {"title", "source", "priority", "notes", "owner", "group"}
            check_fields(record, keys if step.kind == "Plan to-dos" else keys | {"evidence"})
            require(all(isinstance(record[k], str) and record[k] == case[k] for k in keys), BAD_CONTEXT)
            if "evidence" in record:
                from hushcrew.agents import intelligence
                require(record["evidence"] == intelligence.evidence(case), BAD_CONTEXT)
            strings(ctx["toolResults"], set(step.reads))
            require(settings(state)["notes"] or ctx["approvedNotes"] == [], BAD_CONTEXT)
            require(type(ctx["approvedNotes"]) is list and type(ctx.get("reviewGuidance", [])) is list
                    and all(isinstance(t, str) for t in ctx["approvedNotes"] + ctx.get("reviewGuidance", []))
                    and isinstance(ctx.get("reviewerFeedback", ""), str), BAD_CONTEXT)
            if ctx["approvedNotes"]:
                from hushcrew.access import case_access
                from hushcrew.agents import memory
                eligible = case_access.eligible_agent(state, agent, case)
                approved = {n["text"] for n in memory.scoped_notes(eligible, case)}
                require(len(ctx["approvedNotes"]) <= memory.RECALL and
                        all(text in approved for text in ctx["approvedNotes"]), BAD_CONTEXT)
            require(type(ctx.get("olderExcerpts", {})) is dict and all(
                isinstance(v, str) for v in ctx.get("olderExcerpts", {}).values()), BAD_CONTEXT)
            from hushcrew.agents import lineage
            view = lineage.View(state)
            history, _ = runtime.conversation(view, case, agent, step.kind)
            require({k: ctx[k] for k in ("recent", "olderExcerpts", "reviewerFeedback") if k in ctx}
                    == history, BAD_CONTEXT)
            rules, skills = runtime.guidance(state, case, agent, step.kind)
            require(ctx.get("reviewGuidance", []) == [r["text"] for r in rules + skills], BAD_CONTEXT)
            for name in step.reads:
                if name == "checklist":
                    # Compare against the bundled text, without a second MCP call.
                    from hushcrew.integrations.handbook import review_checklist
                    expected = review_checklist(case["group"])
                else:
                    expected = runtime.tool_result(state, case, name)
                require(ctx["toolResults"][name] == expected, BAD_CONTEXT)
            for row in ctx["recent"]:
                strings(row, {"at", "text", "kind"})
            from hushcrew.agents import planning
            require(ctx["reviewPlan"] == planning.plan(state, case, for_model=True), BAD_CONTEXT)
    else:
        require(step is None, BAD_CONTEXT)
        check_fields(ctx, FIELDS[purpose])
        if purpose == "learning":
            from hushcrew.access import case_access
            from hushcrew.agents import academy
            strings(ctx, FIELDS[purpose])
            require(any(r["agent"] == agent["id"] and r["state"] == "Pending"
                        and not r.get("needsReview") and r["group"] == ctx["workflow"]
                        and r["kind"] == ctx["task"] and r["proposal"] == ctx["draft"]
                        and case_access.rules_allowed(state, r)
                        and academy.source_item(state, r)["grade"]["reason"] == ctx["review"]
                        for r in state["rules"]), BAD_CONTEXT)
        else:
            require(role == "chief", BAD_CONTEXT)
            if purpose == "chat":
                from hushcrew.agents import bridge
                require(ctx["summary"] == bridge.recap(state) and isinstance(ctx["question"], str)
                        and type(ctx["recent"]) is list and len(ctx["recent"]) <= 6, BAD_CONTEXT)
                require(ctx["recent"] == bridge.chat_history(agent, state.get("chatConnection")), BAD_CONTEXT)
                for turn in ctx["recent"]:
                    strings(turn, {"question", "answer"})
            else:
                answers = {k: ctx[k] for k in PROFILE}
                strings(answers, PROFILE)
                require(answers == state.get("onboarding"), BAD_CONTEXT)
    if "preferences" in ctx:
        from hushcrew.agents import bridge
        strings(ctx["preferences"], PREFERENCES)
        require(ctx["preferences"] == bridge.preferences(agent), BAD_CONTEXT)
    if "profile" in ctx:
        strings(ctx["profile"], PROFILE)
        require(ctx["profile"] == profile_for(state), BAD_CONTEXT)
    encode_context(ctx)


def adapter(state, purpose, model):
    """Send the adapter only its selected credential. Plan refresh writes through to the vault."""
    require(permits(state, purpose), DENIED)
    provider = state["provider"]
    private = state["private"]
    return {"provider": provider, "model": check_model(model), "purpose": purpose,
            "modelAccess": settings(state),
            "private": {provider: private[provider]} if provider in ("api", "plan") and provider in private else {}}


def output(text, tokens, purpose):
    limit = {"setup": 300, "learning": 450}.get(purpose, 6000)
    require(isinstance(text, str) and len(text) <= limit and text.strip() and not INVALID_TEXT.search(text)
            and type(tokens) is int and 0 <= tokens < 2**53, BAD_OUTPUT)
    value = text.strip()
    # Structured objects, runnable snippets and instructions to tools are outside a prose reply.
    require(not value.startswith("{") and "```" not in value
            and not re.search(r"<(?:tool_call|function_call)\b", value, re.I), BAD_OUTPUT)
    if value.startswith("["):
        try:
            parsed = json.loads(value)
        except (ValueError, RecursionError):
            parsed = None  # A passage citation like [E1] is ordinary text.
        require(not isinstance(parsed, list) or all(isinstance(t,str) for t in parsed), BAD_OUTPUT)
    return value

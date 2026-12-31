"""Offline queue and restore rehearsal. Runs only against disposable workspaces."""
import asyncio
from hashlib import sha256
import json
import os
import platform
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from time import monotonic
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hushcrew.integrations import alerts
from hushcrew.core import domain
from hushcrew.agents import memory, verification
from hushcrew.core import recovery
from hushcrew.core import vault
from hushcrew.operations import watch


def queue_counts(event_ids, cases):
    """Match the exact app feed identities, including substitutions at constant count."""
    expected = {sha256(("app\0" + event).encode()).hexdigest() for event in event_ids}
    observed = [case["alertKey"] for case in cases]
    if len(observed) != len(expected) or set(observed) != expected:
        raise AssertionError("The queue replay did not preserve the input events.")
    return dict(unique=len(observed), duplicates=len(event_ids) - len(expected))


async def exercise(count=60):
    if not __debug__:
        raise ValueError("Run with Python assertions enabled.")
    password="disposable rehearsal"
    with TemporaryDirectory() as tmp,patch.dict(os.environ,HUSHCREW_DIR=tmp):
        key=vault.unlock(password,True)
        s=vault.load(key)
        s.update(provider="guided",profile=dict(name="Sam",job="Founder",company="Test",
            business="Sample",focus="Review",question="Owner?",detail="Sam"))
        memory.prepare(s)
        alerts.connect(s,dict(feed="app",enabled=True))
        generation=domain.uid()
        watch.config(s)["generation"]=generation
        vault.save(s,key)
        for i in range(count+10):
            event=i%count
            (alerts.folder("app")/f"{i:04}.json").write_text(json.dumps(dict(
                alerts.SAMPLES["app"],id=f"trial-{event}",priority=["Low","Normal","High","Urgent"][event%4])))
        event_ids = [alerts.read_record(path)["id"] for path in sorted(alerts.folder("app").glob("*.json"))]
        assert event_ids == [f"trial-{i % count}" for i in range(count+10)]
        start=monotonic()
        for n in range(count+1):
            assert await watch.cycle(key,generation,drain=True)
            health = watch.health()
            assert not health["invalid"]
            if not health["queued"]:
                break
        assert await watch.cycle(key,generation)
        assert not watch.health()["invalid"]
        elapsed=monotonic()-start
        s=vault.load(key)
        counts = queue_counts(event_ids, s["cases"])
        assert all([len(c[k]) for k in ("work", "opinions", "messages", "followups")] == [1, 1, 1, 2]
                   for c in s["cases"])
        assert all(c["opinions"][0]["sourceOnly"] and not c.get("signoffs") for c in s["cases"])
        assert all(verification.current(c, item) for c in s["cases"] for item in verification.stages(c))
        assert not watch.config(s)["queue"]
        copy=recovery.snapshot(key)
        start=monotonic()
        with TemporaryDirectory() as dest,patch.dict(os.environ,HUSHCREW_DIR=dest):
            recovery.incoming().write_bytes(copy.read_bytes())
            state=vault.load(recovery.restore(password))
            # Case content survives. Job authorizations must never return with a backup.
            expected = [{k: v for k, v in c.items() if k != "watchJob"} for c in s["cases"]]
            assert state["cases"] == expected
            assert queue_counts(event_ids, state["cases"]) == counts
            assert all(verification.current(c, item) for c in state["cases"] for item in verification.stages(c))
            assert all(len(r["blockers"]) == 4 for r in verification.owner_checks(state).values())
            assert not watch.running(state) and not watch.enabled(state)
            return dict(**counts,cycles=n+2,review_seconds=round(elapsed,2),
                restore_seconds=round(monotonic()-start,2),copy_bytes=copy.stat().st_size)


if __name__=="__main__":
    from test_recovery_acceptance import rehearse_pair
    print(json.dumps(asyncio.run(exercise())))
    root = Path(__file__).resolve().parents[1]
    report = rehearse_pair()
    report.update(candidate=os.getenv("GITHUB_SHA"), runner=platform.system(),
                  workflow=os.getenv("GITHUB_RUN_ID"),
                  package=sha256((root/"downloads/web/hushcrew-web.zip").read_bytes()).hexdigest(),
                  policy=sha256((root/"hushcrew/access/model_policy.py").read_bytes()).hexdigest(),
                  mode="fictional guided", providerCost=None, staffMinutes=None,
                  ownerApproval="pending", externalAssessment="not run")
    print(json.dumps(report, sort_keys=True))

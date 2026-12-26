"""Background review integration tests. Only disposable data and mock network responses."""
import asyncio
import json
import owner_client
import os
from pathlib import Path
import tempfile
import time
import subprocess
import sys
import unittest
from unittest.mock import patch

import httpx
from fastapi.testclient import TestClient

from hushcrew.integrations import alerts
from hushcrew.web import app
from hushcrew.core import domain
from hushcrew.agents import memory
from hushcrew.core import vault
from hushcrew.operations import watch
from hushcrew.integrations import notifications
from hushcrew.core import recovery
from hushcrew.operations import signin


class Watch(unittest.TestCase):
    def setUp(self):
        root=self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ,HUSHCREW_DIR=root))
        app.session.clear()
        app.attempts.clear()
        self.client=self.enterContext(TestClient(app.app,base_url=app.BASE,
            headers={"Origin":app.BASE,"X-Hushcrew":"1"}))
        self.password="fictional workspace password"
        self.key=vault.unlock(self.password,True)
        s=self.load()
        s.update(provider="guided",profile=dict(name="Sam",job="Founder",company="Studio",business="Payroll",
            focus="Reports",question="Who?",detail="Owner"))
        memory.prepare(s)
        alerts.connect(s,dict(feed="app",enabled=True))
        self.generation=domain.uid()
        watch.config(s)["generation"]=self.generation
        vault.save(s,self.key)
        self.post("unlock",password=self.password,create=False)

    def load(self):
        return vault.load(self.key)

    def post(self,action,expected=200,**data):
        r=owner_client.submit(self.client, action, {"rev":self.load()["rev"],**data})
        self.assertEqual(r.status_code,expected,r.text[:150])
        return r.json()

    def cycle(self):
        return asyncio.run(watch.cycle(self.key,self.generation))

    def event(self,event_id,priority="High"):
        path=alerts.folder("app")/(event_id+".json")
        path.write_text(json.dumps(dict(alerts.SAMPLES["app"],id=event_id,priority=priority)))
        return path

    def test_policy_holds_queue_and_cancels_schedule(self):
        case = self.post("create",group="Access review",title="Review access",priority="Normal",
                         owner="Sam",notes="Consent",source="Register",auto=False)["case"]
        self.post("scheduleReview", id=case, at=int(time.time())+1800)
        self.event("await-permission")
        s = self.load()
        watch.add_queue(s, alerts.scan(s)[0])
        vault.save(s, self.key)
        result = self.post("modelAccess", policy=dict(domain.public(s)["modelAccess"], notes=False))
        self.assertTrue(result["paused"])
        s = self.load()
        self.assertNotIn("watchJob", s["cases"][0])
        self.assertIsNone(watch.scope(s, "app"))
        alerts.connect(s, dict(feed="app", enabled=True))
        vault.save(s, self.key)
        self.assertFalse(asyncio.run(watch.dispatch(s, self.key, time.time()+3600)))
        self.post("authorizeQueue")
        self.assertTrue(asyncio.run(watch.dispatch(self.load(), self.key, time.time())))
        self.assertEqual(len(self.load()["cases"]), 2)

    def test_blocked_background_case_uses_no_retry_or_model_budget(self):
        s = self.load()
        s.update(provider="api", model="demo", modelAccess=dict(domain.public(s)["modelAccess"], cases="local"))
        alerts.connect(s, dict(feed="app", enabled=True))
        vault.save(s, self.key)
        self.event("held-for-policy")
        with patch("hushcrew.integrations.providers.complete") as call, patch("hushcrew.agents.memory.embedding_scores") as embeddings:
            self.cycle()
            self.cycle()
            call.assert_not_called()
            embeddings.assert_not_called()
        s = self.load()
        case = s["cases"][0]
        self.assertTrue(case["watchJob"]["held"])
        self.assertEqual(case["watchJob"]["attempts"], 0)
        self.assertEqual(domain.month(s)["runs"], 0)
        self.assertEqual(case["automation"], "Paused")

    def test_schedule_once_and_cancel(self):
        case=self.post("create",group="Access review",title="Review access",priority="Normal",
                       owner="Sam",notes="Missing owner reply",source="Record 2026",auto=False)["case"]
        at=int(time.time())+1800
        self.post("scheduleReview",id=case,at=at)
        s=self.load()
        self.assertFalse(asyncio.run(watch.dispatch(s,self.key,at-1)))
        self.post("scheduleReview",id=case,cancel=True)
        self.assertNotIn("watchJob",self.load()["cases"][0])
        self.post("scheduleReview",id=case,at=at)
        s=self.load()
        self.assertTrue(asyncio.run(watch.dispatch(s,self.key,at+1)))
        c=self.load()["cases"][0]
        self.assertEqual((len(c["work"]),len(c["opinions"]),len(c["messages"])),(1,1,1))
        self.assertEqual(len(c["followups"]),2)
        self.assertFalse(asyncio.run(watch.dispatch(self.load(),self.key,at+300)))

    def test_scheduled_review_invalidated(self):
        case=self.post("create",group="Access review",title="Review access",priority="Normal",
                       owner="Sam",notes="Missing owner reply",source="Record 2026",auto=False)["case"]
        at=int(time.time())+1800
        self.post("scheduleReview",id=case,at=at)
        s=self.load()
        watch.config(s)["generation"]="new"
        self.assertFalse(watch.retryable(s,s["cases"][0]))
        self.post("draft",id=case)
        self.assertNotIn("watchJob",self.load()["cases"][0])

    def test_persistent_queue_and_stop(self):
        low=self.event("low","Low")
        self.event("urgent","Urgent")
        self.cycle()
        s=self.load()
        self.assertEqual(s["cases"][0]["priority"],"Urgent")
        roles={x["id"]:x["role"] for x in s["agents"]}
        c=s["cases"][0]
        self.assertEqual(roles[c["agent"]],"lead")
        self.assertEqual(roles[c["opinions"][0]["author"]],"analyst")
        self.assertEqual(watch.describe(s)["queued"],1)
        self.assertNotIn("billing audit",str(watch.health()))
        low.unlink()
        self.cycle()
        self.cycle()
        self.assertEqual(len(self.load()["cases"]),2)
        self.post("background",enabled=False)
        self.event("stopped")
        self.assertFalse(self.cycle())
        self.assertEqual(len(self.load()["cases"]),2)

    def test_lock_versus_ack_and_escalation(self):
        self.event("x","Urgent")
        self.post("lock")
        self.cycle()
        s=self.load()
        c=s["cases"][0]
        c["received"]="2020-01-01T00:00:00+00:00"
        vault.save(s,self.key)
        self.cycle()
        self.cycle()
        self.assertEqual(watch.health()["overdue"],1)
        self.assertEqual(sum(x["action"]=="Acknowledgment overdue" for x in self.load()["log"]),1)
        self.post("acknowledge",expected=401,id=c["id"])
        self.post("unlock",password=self.password,create=False)
        s=self.post("acknowledge",id=c["id"])["state"]
        self.assertFalse(s["operations"]["attention"])
        self.assertEqual(s["cases"][0]["state"],"Review")
        self.post("acknowledge",expected=400,id=c["id"])

    def test_busy_writer_and_no_idle_refresh(self):
        until=app.session["until"]
        with watch.mutex("writer"):
            self.post("background",expected=400,enabled=False)
            until=app.session["until"]
            self.assertTrue(self.post("syncWatch")["synced"])
            self.assertEqual(until,app.session["until"])
            with self.assertRaises(watch.Busy):self.cycle()
            self.post("lock")

    def test_bounded_retries_and_resume(self):
        s=self.load()
        s.update(provider="api",model="demo")
        alerts.connect(s,dict(feed="app",enabled=True))
        vault.save(s,self.key)
        self.event("x")
        with patch("hushcrew.integrations.providers.complete",side_effect=[("Brief",1),TimeoutError(),TimeoutError(),TimeoutError()]) as model:
            self.cycle()
            self.cycle()
            self.assertEqual(model.call_count,2)
            roster=self.load()["agents"]
            for _ in range(2):
                s=self.load()
                s["cases"][0]["watchJob"]["next"]=0
                vault.save(s,self.key)
                self.cycle()
            self.cycle()
            self.assertEqual(model.call_count,4)
        s=self.load()
        c=s["cases"][0]
        self.assertEqual(watch.describe(s)["held"],[c["id"]])
        self.assertEqual(c["watchJob"]["attempts"],3)
        self.assertEqual(s["agents"],roster)
        self.assertEqual(len(c["work"]),1)
        with patch("hushcrew.integrations.providers.complete",side_effect=[("Peer",1),("Handoff",1)]) as model:
            result=self.post("teamReview",id=c["id"])
            self.assertEqual(model.call_count,2)
            self.assertFalse(result["state"]["operations"]["held"])

    def test_pager_pages_and_redaction(self):
        pager=dict(service="SA123",token="example-only",region="US")
        seen=[]
        def respond(req):
            self.assertEqual(req.method,"GET")
            self.assertEqual(req.url.host,"api.pagerduty.com")
            self.assertEqual(req.url.params["service_ids[]"],pager["service"])
            seen.append(req.url.params["offset"])
            return httpx.Response(200,json={"more":len(seen)==1,"incidents":[{
                "service":{"id":"SA123"},"status":"triggered","urgency":"high",
                "id":"P"+str(len(seen)),"created_at":domain.now(),"title":"Report delayed","body":"ignored text"}]})
        rows,limited=asyncio.run(watch.fetch_pager(pager,httpx.MockTransport(respond)))
        self.assertEqual(seen,["0","1"])
        self.assertFalse(limited)
        with patch("hushcrew.operations.watch.fetch_pager",return_value=(rows,False)):
            data=self.post("pager",enabled=True,**pager)
            self.assertNotIn("example-only",str(data))
            self.cycle()
            self.cycle()
            self.cycle()
        s=self.load()
        self.assertEqual(len(s["cases"]),2)
        self.assertNotIn("ignored text",str(s))
        self.assertNotIn("example-only",str(domain.public(s)))
        self.post("pager",enabled=False)
        self.assertNotIn("example-only",str(self.load()))

    def test_no_import_on_scope_change(self):
        self.event("x")
        self.event("y")
        self.cycle()
        self.post("alertSource",feed="app",enabled=False)
        self.cycle()
        self.assertEqual(watch.health()["suspended"],1)
        self.assertEqual(len(self.load()["cases"]),1)
        self.assertEqual(watch.health()["status"],"Attention")

    def test_health_and_monitor_export(self):
        watch.heartbeat("Running",sourcesReady=True,queued=2)
        path=Path(os.environ["HUSHCREW_DIR"])/"worker.prom"
        watch.export_metrics(path,watch.health())
        self.assertIn("hushcrew_healthy 1\n",path.read_text())
        with patch("hushcrew.operations.watch.time.time",return_value=time.time()+200):
            watch.export_metrics(path,watch.health())
        self.assertIn("hushcrew_healthy 0\n",path.read_text())
        self.assertNotIn(self.password,path.read_text())

    def test_verified_restore_offline_and_queue_replay(self):
        self.event("pending","Low")
        self.event("primary")
        self.cycle()
        s=self.load()
        s["connectors"]=[dict(id="test",name="demo",bearer="fake-secret",url="https://example.org")]
        s["private"]["api"]="fake-secret"
        s["private"]["plan"]=dict(access_token="fake-secret")
        s["studio"]["auto"]=True
        vault.save(s,self.key)
        path=Path(self.post("backup")["path"])
        data=path.read_bytes()
        self.assertNotIn(b"Payroll",data)
        self.assertNotIn("fake-secret",str(recovery.decode(data,self.key)))
        self.assertTrue(watch.running(self.load()))
        self.assertEqual(self.load()["private"]["api"],"fake-secret")
        self.post("lock")
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,HUSHCREW_DIR=root):
            recovery.incoming().write_bytes(data)
            self.assertTrue(self.client.get("/api/state").json()["restore"])
            resp=self.client.post("/api/unlock",json=dict(create=True,password=self.password,restore=True))
            self.assertEqual(resp.status_code,200,resp.text[:80])
            state=resp.json()["state"]
            self.assertFalse(state["studio"]["auto"])
            self.assertFalse(state["operations"]["enabled"])
            self.assertEqual(state["operations"]["queued"],1)
            self.assertFalse(state["connectors"])
            self.assertEqual(state["provider"],"guided")
            self.assertFalse(state["hasKey"] or state["plan"])
            self.assertEqual(state["cases"][0]["id"],s["cases"][0]["id"])
            self.key=vault.unlock(self.password,False)
            self.post("authorizeQueue", expected=400)
            self.post("reconcileRecovery", stamp=state["recoveryMatrix"]["stamp"], confirmed=True)
            restored=self.load()
            self.assertFalse(watch.enabled(restored))
            alerts.connect(restored,dict(feed="app",enabled=True))
            watch.config(restored)["generation"]=self.generation
            vault.save(restored,self.key)
            self.cycle()
            self.assertEqual(len(self.load()["cases"]), 1)
            self.assertEqual(watch.describe(self.load())["awaitingConsent"], 1)
            pending = watch.config(self.load())["queue"][0]
            with patch("hushcrew.integrations.alerts.scan", return_value=([pending["row"]], [])), patch("hushcrew.web.app.route_case") as route:
                self.assertTrue(asyncio.run(alerts.process(self.load(), self.key, route))["unchanged"])
                route.assert_not_called()
            self.post("authorizeQueue")
            self.cycle()
            self.assertEqual(len(self.load()["cases"]),2)

    def test_restore_wrong_password_damage_and_no_overwrite(self):
        data=recovery.snapshot(self.key).read_bytes()
        recovery.incoming().write_bytes(data)
        rev=self.load()["rev"]
        with self.assertRaises(domain.Problem):
            recovery.restore(self.password)
        self.assertEqual(self.load()["rev"],rev)
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,HUSHCREW_DIR=root):
            for blob,password in [(data,"another passphrase"),(data[:-1],self.password),(b"broken",self.password)]:
                recovery.incoming().write_bytes(blob)
                with self.assertRaises(domain.Problem):
                    recovery.restore(password)
                self.assertFalse(vault.exists())

    def test_rotation_preserves_manual_and_foreign_copies(self):
        manual=recovery.snapshot(self.key)
        foreign=manual.parent/"daily-2000-01-01.hcrew"
        foreign.write_bytes(b"foreign")
        for i in range(1,10):
            (manual.parent/f"daily-2001-01-{i:02}.hcrew").write_bytes(manual.read_bytes())
        daily=recovery.snapshot(self.key,daily=True)
        self.assertEqual(len(list(manual.parent.glob("daily-*"))),8)
        self.assertTrue(manual.exists() and foreign.exists())
        self.assertEqual(recovery.snapshot(self.key,daily=True),daily)
        daily.write_bytes(b"damaged")
        self.cycle()
        self.assertTrue(watch.health()["backupError"])
        self.assertFalse(watch.healthy(watch.health()))

    def test_disk_failure_is_visible_and_review_continues(self):
        self.event("delivery")
        with patch("hushcrew.core.recovery.snapshot",side_effect=OSError("disk full")):
            self.cycle()
            self.assertTrue(watch.health()["backupError"])
            self.assertEqual(len(self.load()["cases"]),1)
            self.post("backup",expected=400)
        self.cycle()
        self.assertFalse(watch.health()["backupError"])
        self.assertEqual(len(self.load()["cases"]),1)

    def test_overdue_queue_precedes_new_urgent_and_escalates_once(self):
        self.event("low-old","Low")
        self.event("normal-old","Normal")
        s=self.load()
        watch.add_queue(s,alerts.scan(s)[0])
        for item in watch.config(s)["queue"]:
            day="01" if item["row"][-1]=="Low" else "04"
            item["received"]=f"2020-01-{day}T00:00:00+00:00"
        vault.save(s,self.key)
        self.event("urgent-new","Urgent")
        self.cycle()
        s=self.load()
        self.assertEqual(s["cases"][0]["priority"],"Low")
        self.assertTrue(s["cases"][0]["escalatedAt"])
        status=watch.health()
        self.assertEqual(status["queueOverdue"],1)
        self.assertEqual(status["overdue"],1)
        self.assertGreater(status["oldestWait"],86400)
        self.assertFalse(watch.healthy(status))
        path=Path(os.environ["HUSHCREW_DIR"])/"health.prom"
        watch.export_metrics(path,status)
        self.assertIn("hushcrew_queueoverdue 1",path.read_text())
        self.cycle()
        self.cycle()
        self.assertEqual(watch.health()["queueOverdue"],0)
        self.assertEqual(watch.health()["oldestWait"],0)
        self.assertEqual(len([e for e in self.load()["log"] if e["action"]=="Acknowledgment overdue"]),2)

    def test_full_queue_refills_from_source_without_duplicate(self):
        with patch("hushcrew.operations.watch.MAX_QUEUE",2):
            for n in range(5):
                self.event(str(n))
            self.cycle()
            self.assertTrue(watch.health()["capacity"])
            for _ in range(5):
                self.cycle()
            self.assertFalse(watch.health()["capacity"])
            self.assertEqual(len({c["alertKey"] for c in self.load()["cases"]}),5)
            self.assertEqual(len(self.load()["cases"]),5)

    def test_continuous_resumes_only_missing_stage(self):
        self.post("continuous",enabled=True)
        from hushcrew.agents import runtime
        original=runtime.perform
        async def interrupted(s,key,c,agent,kind,*args,**kwargs):
            if kind=="Chief handoff":
                raise TimeoutError()
            return await original(s,key,c,agent,kind,*args,**kwargs)
        with patch("hushcrew.agents.runtime.perform",side_effect=interrupted):
            self.post("create",title="Access",group="Access review",priority="High",owner="Sam",notes="Confirm date",source="Record")
        s=self.load()
        c=s["cases"][0]
        self.assertEqual(c["automation"],"Paused")
        self.assertTrue(watch.retryable(s,c))
        c["watchJob"]["next"]=0
        vault.save(s,self.key)
        self.cycle()
        c=self.load()["cases"][0]
        self.assertEqual(c["watchJob"]["attempts"],2)
        self.assertEqual([len(c[k]) for k in ("work","opinions","messages","followups")],[1,1,1,2])
        self.assertEqual(c["automation"],"Ready for human review")
        self.cycle()
        self.assertEqual(self.load()["cases"][0]["watchJob"]["attempts"],2)

    def schedule_cases(self, priorities):
        s = self.load()
        for priority in priorities:
            case_id = self.post("create", group="Access review", title=f"Review {priority}", priority=priority,
                                owner="Sam", notes="Check date", source="Register", auto=False)["case"]
            s = self.load()
            case = next(c for c in s["cases"] if c["id"] == case_id)
            watch.schedule(s, case, {"at": int(time.time()) + 3600})
            case["watchJob"]["next"] = case["watchJob"]["scheduled"] = int(time.time()) - 1
            vault.save(s, self.key)
        return s

    def test_schedule_batch_without_new_intake(self):
        s = self.schedule_cases(["Urgent", "Normal", "Low", "High"])
        for c in s["cases"]:
            if c["priority"] == "Low":
                c["watchJob"]["held"] = True
            if c["priority"] == "Normal":
                c["watchJob"]["next"] = time.time() + 3600
        vault.save(s, self.key)
        with patch.object(watch, "run_job", wraps=watch.run_job) as run:
            self.assertTrue(asyncio.run(watch.cycle(self.key, self.generation, drain=True)))
            self.assertEqual([call.args[2]["priority"] for call in run.await_args_list], ["Urgent", "High"])
        result = self.load()
        self.assertEqual(sum(len(c["work"]) for c in result["cases"]), 2)
        self.assertEqual(sum("watchJob" in c for c in result["cases"]), 2)
        self.assertFalse(asyncio.run(watch.dispatch(result, self.key, time.time())))

    def test_schedule_batch_stops_between_jobs_when_generation_changes(self):
        self.schedule_cases(["High", "Urgent"])

        async def stop(_):
            fresh = self.load()
            watch.config(fresh).pop("generation")
            vault.save(fresh, self.key)

        with patch.object(watch.asyncio, "sleep", side_effect=stop):
            self.assertFalse(asyncio.run(watch.cycle(self.key, self.generation, drain=True)))
        self.assertEqual([c["priority"] for c in self.load()["cases"] if c["work"]], ["Urgent"])

    def test_schedule_batch_scopes_refresh_and_each_grant_is_checked(self):
        s = self.load()
        rows = [("app", str(i), str(i), "Title", "Summary", "High") for i in range(500)]
        with patch.object(alerts, "binding", wraps=alerts.binding) as binding:
            watch.add_queue(s, rows)
            self.assertEqual(binding.call_count, 1)
        q = watch.config(s)["queue"]
        q[1]["pendingConsent"] = True
        q[2]["spaceId"] = "another"
        q[3]["scope"] = [["different model"]]
        q[4]["principal"] = {"login": "revoked"}
        with patch.object(alerts, "binding", wraps=alerts.binding) as binding:
            report = watch.queue_metrics(s, time.time() - 60)
            self.assertEqual(binding.call_count, 1)
            self.assertEqual(report, dict(queued=500, suspended=4, oldestWait=0, queueOverdue=0))
        s["model"] = "changed"
        self.assertEqual(watch.queue_metrics(s, time.time())["suspended"], 500)
        s["model"] = s["feeds"]["app"][1]
        s["feeds"].clear()
        self.assertFalse(list(watch.approved_entries(s, q)))

    def test_schedule_batch_existing_case_wins_equal_deadline_then_waiting_record(self):
        s = self.schedule_cases(["High"])
        watch.add_queue(s, [("app", "new", "new", "Title", "Summary", "High")])
        watch.config(s)["queue"][0]["received"] = s["cases"][0]["created"]
        vault.save(s, self.key)
        self.assertTrue(asyncio.run(watch.dispatch(s, self.key, time.time())))
        self.assertEqual(len(s["cases"]), 1)
        self.assertEqual(len(s["cases"][0]["work"]), 1)
        self.assertTrue(asyncio.run(watch.dispatch(s, self.key, time.time())))
        self.assertEqual(s["cases"][0]["alertKey"], "new")
        self.assertFalse(watch.config(s)["queue"])

    def test_burst(self):
        for i in range(12):
            self.event(str(i))
        asyncio.run(watch.cycle(self.key,self.generation,drain=True))
        self.assertEqual(len(self.load()["cases"]),10)
        self.assertEqual(watch.health()["queued"],2)
        asyncio.run(watch.cycle(self.key,self.generation,drain=True))
        self.assertEqual(len(self.load()["cases"]),12)
        self.assertEqual(watch.health()["queued"],0)

    def test_service_restart_and_stop(self):
        self.post("background",enabled=False)
        self.event("service")
        root=Path(os.environ["HUSHCREW_DIR"])
        # Disposable service-manager test fixture.
        (root/"workspace").write_text(self.password)
        env=dict(os.environ,CREDENTIALS_DIRECTORY=str(root))
        command=[sys.executable,"-E","-s","-B",str(Path(__file__).resolve().parents[1]/"watch.py")]
        def invoke(*args):
            return subprocess.run([*command,*args],env=env,capture_output=True,timeout=18,check=True)
        invoke("--enable")
        for n in range(2):
            child=subprocess.Popen([*command,"--run"],env=env)
            try:
                cutoff=time.time()
                for _ in range(120):
                    metrics=watch.health()
                    if metrics["status"]=="Running" and metrics["checked"]>=cutoff:break
                    time.sleep(.1)
                self.assertGreaterEqual(metrics["checked"],cutoff)
                self.assertEqual(metrics["status"],"Running")
                self.assertEqual(len(self.load()["cases"]),1)
                self.assertIn(b"Running",invoke("--health").stdout)
                if n:
                    invoke("--stop")
                    self.assertEqual(child.wait(timeout=10),0)
            finally:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=5)
        invoke("--run")
        self.assertFalse(watch.running(self.load()))

    def test_cloud_failure_preserves_local_work(self):
        with patch("hushcrew.operations.watch.fetch_pager",return_value=([],False)):
            self.post("pager",enabled=True,region="US",service="SERVICE1",token="example")
        self.event("local")
        with patch("hushcrew.operations.watch.fetch_pager",side_effect=TimeoutError()):
            self.cycle()
        self.assertEqual(self.load()["cases"][0]["feed"],"app")
        self.assertTrue(watch.health()["pagerError"])
        self.assertFalse(watch.healthy(watch.health()))

    def test_encrypted_queue_survives_interruption(self):
        path=self.event("waiting")
        with patch("hushcrew.operations.watch.dispatch",side_effect=RuntimeError("interrupted")):
            with self.assertRaises(RuntimeError):self.cycle()
        path.unlink()
        self.assertEqual(watch.describe(self.load())["queued"],1)
        self.assertNotIn(b"Audit export delayed",(Path(os.environ["HUSHCREW_DIR"])/"workspace.sqlite").read_bytes())
        self.cycle()
        self.assertEqual(len(self.load()["cases"]),1)

    def test_alert_delivery_is_private_and_opt_in(self):
        self.event("old","Urgent")
        self.cycle()
        hook="https://hooks.slack.com/services/T000/B000/fictional_token"
        self.post("notifications",enabled=True,url="https://example.org/",expected=400)
        state=self.post("notifications",enabled=True,url=hook)["state"]
        self.assertNotIn("fictional_token",str(state))
        self.assertEqual(state["operations"]["slack"]["pending"],0)
        self.event("later","Urgent")
        out=[]
        def respond(req):
            out.append(json.loads(req.content))
            return httpx.Response(200,text="ok")
        client=httpx.AsyncClient
        def mock_client(**kwargs):
            kwargs["transport"]=httpx.MockTransport(respond)
            return client(**kwargs)
        with patch("hushcrew.integrations.notifications.httpx.AsyncClient",side_effect=mock_client):
            self.cycle()
            self.cycle()
            self.assertEqual(len(out),1)
            self.assertEqual(out[0],{"text":"Hushcrew · Open the local inbox\nSEC-002 · Urgent alert"})
            s=self.load()
            s["cases"][0]["received"]="2020-01-01T00:00:00+00:00"
            notifications.settings(s)["next"]=0  # Simulate the next eligible delivery cycle.
            vault.save(s,self.key)
            self.cycle()
            self.assertIn("Acknowledgment overdue",out[1]["text"])
        self.post("notifications",enabled=False)
        self.assertNotIn("fictional_token",str(self.load()))
        self.assertFalse(notifications.settings(self.load()))

    def test_uncertain_delivery_survives_restart_and_requires_current_decision(self):
        self.post("notifications",enabled=True,url="https://hooks.slack.com/services/A/B/example")
        self.event("delivery","Urgent")
        with patch("hushcrew.integrations.notifications.deliver",return_value=False):
            self.cycle()
        attempts=[]
        def interrupted(request):
            attempts.append(request)
            self.assertTrue(notifications.status(self.load())["uncertain"])
            raise httpx.ReadTimeout("Interrupted")
        mock=httpx.MockTransport(interrupted)
        self.assertTrue(asyncio.run(notifications.deliver(self.load(),self.key,mock)))
        persisted=self.load()
        delivery=notifications.status(persisted)["uncertain"]
        self.assertFalse(asyncio.run(notifications.deliver(persisted,self.key,mock)))
        self.assertEqual(len(attempts),1)
        self.post("reconcileDelivery",id="stale",decision="retry",expected=400)
        self.post("reconcileDelivery",id=delivery["id"],decision="delivered")
        self.post("reconcileDelivery",id=delivery["id"],decision="retry",expected=400)
        self.assertFalse(notifications.pending(self.load()))

    def test_held_retry_rechecks_case_protection(self):
        self.post("notifications",enabled=True,url="https://hooks.slack.com/services/A/B/example")
        self.event("delivery","Urgent")
        with patch("hushcrew.integrations.notifications.deliver",return_value=False):
            self.cycle()
        mock=httpx.MockTransport(lambda request:httpx.Response(503))
        self.assertTrue(asyncio.run(notifications.deliver(self.load(),self.key,mock)))
        s=self.load()
        self.post("reconcileDelivery",id=notifications.status(s)["uncertain"]["id"],decision="retry")
        self.post("protectCase",id=s["cases"][0]["id"],protection="Local")
        self.assertFalse(notifications.pending(self.load()))

    def test_rate_limit_and_hold(self):
        self.event("current","Urgent")
        self.cycle()
        s=self.load()
        s["private"]["notifications"]=dict(url="https://hooks.slack.com/services/T000/B000/example",
            after=0,sent=0,next=0,attempts=0)
        mock=httpx.MockTransport(lambda req:httpx.Response(429,headers={"Retry-After":"350"}))
        for attempt in range(4):
            cfg=notifications.settings(s)
            cfg["next"]=0
            self.assertTrue(asyncio.run(notifications.deliver(s,self.key,mock)))
            self.assertGreater(cfg["next"],time.time()+330)
            self.assertFalse(asyncio.run(notifications.deliver(s,self.key,mock)))
        cfg["next"]=0
        self.assertTrue(notifications.status(s)["blocked"])
        self.assertFalse(asyncio.run(notifications.deliver(s,self.key,mock)))
        vault.save(s,self.key)
        self.post("retryNotifications")
        self.assertFalse(notifications.status(self.load())["blocked"])

    def test_supervisor_backoff_and_stop(self):
        from unittest.mock import Mock
        with patch("hushcrew.operations.watch.launch",return_value=Mock(wait=lambda:1)) as launch,patch("hushcrew.operations.watch.time.sleep"):
            watch.supervise(self.key,self.generation)
            self.assertEqual(launch.call_count,4)
            self.assertEqual(watch.health()["status"],"Error")
            self.post("background",enabled=False)
            watch.supervise(self.key,self.generation)
            self.assertEqual(launch.call_count,4)

    def test_signin_requires_running_and_explicit_choice(self):
        with patch("hushcrew.operations.signin.supported",return_value=True),patch("hushcrew.operations.signin.install") as install,patch("hushcrew.operations.signin.remove") as remove:
            self.post("signIn",enabled="yes",expected=400)
            install.assert_not_called()
            self.post("signIn",enabled=True)
            install.assert_called_once_with(self.key,self.generation)
            self.post("background",enabled=False)
            remove.assert_called_once()
            self.post("signIn",enabled=True,expected=400)

    @unittest.skipUnless(sys.platform=="win32","Windows user protection and shortcut test")
    def test_windows_temporary_resume(self):
        # Use a temporary folder rather than the Windows Startup location.
        folder=Path(os.environ["HUSHCREW_DIR"])
        shortcut=folder/"Hushcrew test.lnk"
        bundle=folder/"test.bin"
        with patch("hushcrew.operations.signin.supported",return_value=True),patch("hushcrew.operations.signin.ROOT",folder),patch("hushcrew.operations.signin.BUNDLE",bundle),patch("hushcrew.operations.signin.startup_path",return_value=shortcut):
            signin.install(self.key,self.generation)
            self.assertTrue(signin.status())
            self.assertEqual(signin.load(),(self.key,self.generation))
            self.assertNotIn(self.key,bundle.read_bytes())
            signin.remove()
            self.assertFalse(bundle.exists())
            self.assertFalse(shortcut.exists())

    def test_real_child_after_lock(self):
        self.post("background",enabled=False)
        self.event("background")
        self.post("background",enabled=True)
        self.post("lock")
        try:
            for _ in range(120):
                if watch.health()["status"]=="Running":break
                time.sleep(.1)
            self.assertEqual(watch.health()["status"],"Running")
            self.assertEqual(self.load()["cases"][0]["automation"],"Ready for human review")
            self.assertFalse(app.session)
        finally:
            self.post("unlock",password=self.password,create=False)
            self.post("background",enabled=False)
            for _ in range(60):
                if watch.health()["status"]=="Stopped":break
                time.sleep(.1)
            self.assertEqual(watch.health()["status"],"Stopped")
            # The child reports Stopped before its process and supervisor finish exiting.
            deadline=time.monotonic()+12
            while True:
                try:
                    with watch.mutex("supervisor"),watch.mutex("worker"):
                        break
                except watch.Busy:
                    if time.monotonic()>=deadline:
                        self.fail("Monitoring processes did not release the workspace")
                    time.sleep(.1)


if __name__=="__main__":unittest.main()

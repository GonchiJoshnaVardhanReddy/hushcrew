"""Run with python -m unittest discover -s tests. No external services are used."""
import owner_client
import os
import json
from hushcrew.integrations import alerts
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

from hushcrew.web import app
from hushcrew.core import domain
from hushcrew.integrations import providers
from hushcrew.access import model_policy
from hushcrew.core import recovery
from hushcrew.core import vault


class Workspace(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.enterContext(patch.dict(os.environ, HUSHCREW_DIR=directory.name))
        app.session.clear()
        app.attempts.clear()
        self.client=self.enterContext(TestClient(app.app,base_url=app.BASE,
            headers={"Origin":app.BASE, "X-Hushcrew":"1"}))
        self.state={}
        self.post("unlock",password="test passphrase",create=True)
        self.post("provider",provider="guided")
        self.profile=dict(name="Sam",job="Founder",company="Example",business="Payroll",focus="Review access")
        self.post("question",**self.profile)
        self.finish_profile()

    def finish_profile(self):
        data=self.state["onboarding"].copy()
        data["detail"]="Owner decides."
        self.post("profile",**data)

    def post(self,action,expect=200,**payload):
        response=owner_client.submit(self.client, action, {"rev":self.state.get("rev"),**payload})
        self.assertEqual(response.status_code,expect,response.text[:250])
        result=response.json()
        self.state=result.get("state") or self.client.get("/api/state").json()
        return result

    def create(self,**params):
        return self.post("create",group="Access review",title="Review access",priority="Normal",
                         owner="Sam",notes="Missing owner reply",source="Record 2026",**params)["case"]

    def test_permissions_gate_case_reads_and_filter_adapter(self):
        self.connect_model()
        cid = self.create()
        who = self.state["cases"][0]["agent"]
        self.post("remember", id=who, text="Confidential approval date", scope="Access review")
        policy = dict(self.state["modelAccess"], cases="local")
        self.post("modelAccess", policy=policy)
        with patch("hushcrew.agents.memory.embedding_scores") as embed, patch("hushcrew.agents.runtime.execute") as read, \
                patch("hushcrew.integrations.providers.complete") as call:
            for action in ("draft", "planTasks", "teamReview"):
                self.post(action, id=cid, expect=400, purpose="chat")
            self.post("ask", id=cid, to="chief", question="Which record?", expect=400)
            read.assert_not_called()
            embed.assert_not_called()
            call.assert_not_called()
        self.assertEqual(self.state["usage"]["runs"], 0)
        self.post("modelAccess", policy=dict(policy, cases="selected", notes=False))
        with patch("hushcrew.agents.memory.embedding_scores") as embed, patch("hushcrew.integrations.providers.complete", return_value=("Review.", 1)) as call:
            self.post("draft", id=cid)
            embed.assert_not_called()
            adapter, _, ctx = call.call_args.args
            self.assertEqual(set(adapter), {"model", "purpose", "provider", "modelAccess", "private"})
            self.assertEqual(set(adapter["private"]), {"api"})
            self.assertEqual(ctx["approvedNotes"], [])
            self.assertNotIn("Confidential approval date", str(ctx))
            self.assertNotIn("temporary-example", str(ctx))
            self.assertEqual(self.state["runs"][0]["retrieval"], "Notes disabled")
            self.assertTrue(domain.pick(self.state["agents"], who)["lessons"])

    def test_task_permissions_validate_and_survive_recovery(self):
        policy = dict(self.state["modelAccess"], cases="off", embeddings=False)
        for invalid in (None, {}, dict(policy, cases=True), dict(policy, chat="allow"),
                        dict(policy, notes=1), dict(policy, provider="api")):
            self.post("modelAccess", policy=invalid, expect=400)
        self.post("modelAccess", policy=policy, scope="other", expect=400)
        self.assertEqual(self.state["modelAccess"], model_policy.DEFAULT)
        self.post("modelAccess", policy=policy)
        self.post("lock")
        self.post("unlock", password="test passphrase", create=False)
        self.assertEqual(self.state["modelAccess"], policy)
        self.assertEqual(recovery.offline(vault.load(app.session["key"]))["modelAccess"], policy)
        self.create(auto=True)
        self.assertTrue(self.state["cases"][0]["work"])  # Guided remains usable.

    def test_local_setup_and_chat_never_replay_to_connected_model(self):
        self.connect_model()
        policy = dict(self.state["modelAccess"], chat="local", setup="off")
        self.post("modelAccess", policy=policy)
        with patch("hushcrew.integrations.providers.complete", return_value=("Connected answer", 1)) as call:
            self.post("question", **self.profile)
            self.post("chiefChat", question="Guided only private note")
            self.assertEqual(self.state["agents"][0]["thread"][-1]["method"], "Guided")
            call.assert_not_called()
            self.post("modelAccess", policy=dict(policy, chat="selected"))
            self.create(fromChief=True, auto=False)
            self.post("chiefChat", question="Connected only")
            self.assertEqual(call.call_args.args[2]["recent"], [])
            self.assertEqual(call.call_args.args[0]["purpose"], "chat")
            self.post("chiefChat", question="Another")
            self.assertEqual(len(call.call_args.args[2]["recent"]), 1)
            self.connect_model()  # Fresh key, even if the provider name is unchanged.
            self.post("chiefChat", question="Check again")
            self.assertEqual(call.call_args.args[2]["recent"], [])

    def test_learning_and_local_ollama_permissions_are_independent(self):
        _, rid = self.teach()
        self.connect_model()
        policy = dict(self.state["modelAccess"], learning="local", cases="local", embeddings=False)
        self.post("modelAccess", policy=policy)
        with patch("hushcrew.integrations.providers.complete", return_value=("Confirm the date.", 1)) as call:
            self.post("reflectRule", id=rid, expect=400)
            call.assert_not_called()
            with patch("hushcrew.integrations.providers.models",return_value=[{"id":"local"}]):
                self.post("provider", provider="ollama", model="local")
            self.post("reflectRule", id=rid)
            self.assertEqual(call.call_args.args[0]["purpose"], "learning")
            self.assertFalse(call.call_args.args[0]["private"])
            cid = self.create()
            with patch("hushcrew.agents.memory.embedding_scores") as embed:
                self.post("draft", id=cid)
                embed.assert_not_called()
            self.assertEqual(call.call_args.args[0]["purpose"], "cases")
            self.assertEqual(self.state["usage"]["runs"], 2)

    def test_malformed_model_output_is_held_and_charged_once(self):
        self.connect_model()
        cid = self.create()
        before = self.state["agents"][1]["working"]
        for result in [("x"*6001, 10), ("Bad\x00field", 1), ({"action":"approve"}, 1), ("Text", -1)]:
            with patch("hushcrew.integrations.providers.complete", return_value=result):
                self.post("draft", id=cid, expect=400)
        self.assertFalse(self.state["cases"][0]["work"])
        self.assertEqual(self.state["agents"][1]["working"], before)
        self.assertEqual(self.state["usage"]["runs"], 4)
        self.assertEqual(self.state["usage"]["tokens"], 0)
        self.assertTrue(all(r["status"]=="Failed" for r in self.state["runs"][:4]))

    def test_intelligence_and_cost(self):
        self.connect_model()
        case=self.create()
        who=self.state["cases"][0]["agent"]
        for text in ["Retain employee approvals for 30 days","Retain employee approvals for 60 days"]:
            self.post("remember",id=who,text=text,scope="Access review")
        self.post("limits",limit=10,caps=self.state["caps"],allocation=dict(enabled=True,cents=5,perCall=5))
        with patch("hushcrew.integrations.providers.complete",return_value=("Pending [E1] [E77]",10)) as model:
            self.post("draft",id=case,expect=400)
            self.assertFalse(self.state["cases"][0]["work"])
            self.assertEqual(self.state["runs"][0]["status"],"Failed")
            ctx=model.call_args.args[2]
            self.assertEqual(ctx["approvedNotes"],[])
            self.assertEqual(ctx["case"]["evidence"],{"E1":"Missing owner reply"})
            run=self.state["runs"][0]
            self.assertEqual(run["evidence"]["invalid"],["E77"])
            self.assertEqual(len(run["conflicts"]),2)
            self.assertEqual(self.state["measurements"]["cited"],0)
            self.post("peer",id=case,expect=400)
            self.assertEqual(model.call_count,1)
            self.assertEqual(self.state["usage"]["allocatedCents"],5)

    def test_older_excerpts_and_clear(self):
        case=self.create()
        who=self.state["cases"][0]["agent"]
        for i in range(6):
            self.post("ask",id=case,to="agent",question="Example "+str(i))
        self.assertIn(case,self.state["agents"][1]["digests"])
        self.post("clearContext",id=who,case=case)
        self.assertNotIn(case,self.state["agents"][1]["digests"])

    def test_dependency_and_reminder(self):
        case=self.create()
        self.post("task",id=case,title="Check approval",due="2000-01-01",owner="Sam")
        first=self.state["cases"][0]["followups"][0]["id"]
        self.post("task",id=case,title="Sign off",due="2000-01-02",owner="Sam",requires=first)
        last=self.state["cases"][0]["followups"][1]["id"]
        self.post("toggleTask",id=case,task=last,expect=400)
        self.assertEqual(app.intelligence.mark_due(self.state),2)
        self.assertEqual(app.intelligence.mark_due(self.state),0)
        self.post("toggleTask",id=case,task=first)
        self.post("toggleTask",id=case,task=last)
        self.post("toggleTask",id=case,task=first,expect=400)

    def test_matching_and_scope(self):
        case=self.create()
        self.post("remember",id=self.state["cases"][0]["agent"],scope="All workflows",
                  text="Manager authorization is mandatory")
        a=self.state["agents"][1]
        self.assertEqual(len(app.memory.recall(a,self.state["cases"][0],"Consent")),1)
        self.assertEqual(app.memory.recall(a,self.state["cases"][0],"Quarterly inventory"),[])
        old=dict(self.state["cases"][0],title="Missing approval forms")
        newer=dict(old,id="another",title="Missing approval forms again")
        scoped = dict(self.state, cases=[old])
        self.assertEqual(app.intelligence.related(scoped,newer),[case])
        self.assertFalse(app.intelligence.related(scoped,dict(newer,source="Other")))

    def test_unlock_restore_and_origin(self):
        case=self.create()
        self.post("lock")
        self.post("draft",id=case,expect=401)
        self.post("unlock",password="different passphrase",create=False,expect=400)
        self.post("unlock",password="test passphrase",create=False)
        self.assertEqual(self.state["cases"][0]["id"],case)
        self.assertNotIn(b"Missing owner reply",(self.folder/"workspace.sqlite").read_bytes())
        response=self.client.post("/api/lock",headers={"Origin":"https://example.org"},json={})
        self.assertEqual(response.status_code,403)

    def test_case_review_and_decision(self):
        case=self.create()
        self.post("draft",id=case)
        item=self.state["cases"][0]["work"][0]
        self.assertIn("Missing owner reply",item["text"])
        self.post("draft",id=case,expect=400)
        self.post("resolve",id=case,outcome="Verified",expect=400)
        self.post("review",id=case,kind="work",item=item["id"],verdict="correct",reason="Matches record")
        self.post("resolve",id=case,outcome="Verified",detail="Q4 review",signer="Owner",expect=400)
        self.post("resolve",id=case,outcome="Verified",detail="Q4 review",signer="Owner",evidence="Dated receipt")
        self.assertEqual(self.state["cases"][0]["state"],"Verified")
        self.post("reopen",id=case)
        self.assertEqual(len(self.state["cases"][0]["signoffs"]),1)

    def test_repeated_errors_preserve_assignment_budget_and_reject_replay(self):
        case=self.create()
        original=self.state["cases"][0]["agent"]
        for verdict in ("error","blocked","correct","error","error"):
            self.post("draft",id=case)
            item=self.state["cases"][0]["work"][-1]
            review=dict(kind="work",id=case,item=item["id"],verdict=verdict,reason="Checked against record")
            old=self.state["rev"]
            self.post("review",**review)
            self.post("review",**review,rev=old,expect=400)
            self.post("review",**review,expect=400)
        self.assertEqual(original,self.state["cases"][0]["agent"])
        self.assertEqual(len(self.state["agents"]),2)
        self.assertEqual(self.state["agents"][1]["score"],-4)
        self.assertEqual(self.state["agents"][1]["strikes"],0)
        self.assertTrue(self.state["agents"][1]["active"])
        self.assertEqual(self.state["usage"]["runs"],0)

    def test_chief_stays_in_office_across_cases(self):
        chief_id=domain.active(self.state,"chief")["id"]
        for _ in range(4):
            case=self.create()
            entry=self.state["cases"][0]["decisions"][0]
            self.post("review",kind="decisions",id=case,item=entry["id"],verdict="error",reason="Wrong role")
        chief=domain.active(self.state,"chief")
        self.assertEqual((chief["id"],chief["generation"],chief["score"],chief["strikes"]),(chief_id,1,-8,0))

    def test_grades_preserve_legacy_team_after_reopen_and_restore(self):
        case_id=self.create()
        assigned=self.state["cases"][0]["agent"]
        self.post("remember",id=assigned,text="Keep signed approval",scope="Access review")
        self.post("teamReview",id=case_id)
        # Emulate a pre-upgrade workspace close to the old retirement threshold.
        key=app.session["key"]
        state=vault.load(key)
        for a in state["agents"]:
            a["strikes"]=2
        vault.save(state,key)
        self.state=self.client.get("/api/state").json()
        roster=[a["id"] for a in state["agents"]]
        for kind in ("work","opinions","messages","decisions"):
            item=self.state["cases"][0][kind][0]
            self.post("review",kind=kind,id=case_id,item=item["id"],verdict="error",
                      reason="Missing dated approval")
        def check():
            self.assertEqual(roster,[a["id"] for a in self.state["agents"]])
            self.assertTrue(all(a["active"] and a["strikes"]==2 for a in self.state["agents"]))
            self.assertEqual(domain.active(self.state,"chief")["score"],-4)
            case=self.state["cases"][0]
            self.assertEqual((case["id"],case["agent"]),(case_id,assigned))
            for kind in ("work","opinions","messages","decisions"):
                self.assertEqual(case[kind][0]["grade"]["reason"],"Missing dated approval")
            author=domain.pick(self.state["agents"],assigned)
            self.assertEqual(author["lessons"][0]["text"],"Keep signed approval")
            self.assertTrue(any(entry["kind"]=="Human feedback" for entry in author["working"][case_id]))
        check()
        self.post("lock")
        self.post("unlock",password="test passphrase")
        check()
        backup=Path(self.post("backup")["path"]).read_bytes()
        self.post("lock")
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ,HUSHCREW_DIR=root):
            recovery.incoming().write_bytes(backup)
            self.post("unlock",password="test passphrase",create=True,restore=True)
            check()
            self.post("lock")

    def test_model_reservations_and_failure(self):
        with patch("hushcrew.integrations.providers.models",return_value=[{"id":"demo"}]):
            self.post("provider",provider="api",apiKey="example-value",model="demo")
        self.assertNotIn("example-value",str(self.state))
        with patch("hushcrew.integrations.providers.complete", return_value=("policy",12)) as provider:
            self.post("create",expect=400,smart=True,group="Access review",title="Review",priority="Normal",
                      owner="Sam",notes="Assign policy",source="Example")
            case=self.create()
            provider.assert_not_called()
        self.assertEqual(self.state["agents"][-1]["role"],"access")
        with patch("hushcrew.integrations.providers.complete", return_value=("Discussion",12)):
            self.post("ask",id=case,to="chief",question="Show the current status.")
        with patch("hushcrew.integrations.providers.complete",side_effect=httpx.ConnectError("offline")):
            self.post("draft",id=case,expect=400)
        caps=self.state["caps"].copy()
        caps["access"]=1
        self.post("limits",limit=12,caps=caps)
        self.post("replace",id=self.state["agents"][-1]["id"],reason="Testing role budget")
        self.post("draft",id=case,expect=400)
        self.assertEqual(self.state["usage"]["runs"],2)
        self.assertEqual(self.state["usage"]["tokens"],12)
        self.assertEqual(self.state["cases"][0]["work"],[])
        self.assertFalse(any(a["strikes"] for a in self.state["agents"]))

    def test_dismiss_and_reopen(self):
        case=self.create()
        prior=self.state["cases"][0]["agent"]
        self.post("dismiss",id=prior,expect=400)
        self.post("resolve",id=case,outcome="Verified",detail="Record v1",signer="Owner",evidence="Approved")
        self.post("dismiss",id=prior)
        self.post("reopen",id=case)
        self.assertNotEqual(prior,self.state["cases"][0]["agent"])
        self.assertTrue(self.state["agents"][-1]["active"])

    def test_handbook(self):
        catalog=self.post("browse",id="builtin")["catalog"]
        self.assertEqual(len(catalog["resources"]),3)
        doc=self.post("browse",id="builtin",uri=catalog["resources"][0]["uri"])
        self.assertIn("System and business owner",doc["catalog"]["text"])



    def connect_model(self):
        with patch("hushcrew.integrations.providers.models",return_value=[{"id":"default-test"}]):
            self.post("provider",provider="api",apiKey="temporary-example",model="default-test")

    def test_working_memory_and_approved_recall(self):
        self.connect_model()
        case=self.create()
        original=self.state["cases"][0]["agent"]
        self.post("remember",id=original,text="Check sign-off dates",scope="Access review")
        with patch("hushcrew.integrations.providers.complete",return_value=("Test reply",11)) as call:
            for i in range(6):
                self.post("ask",id=case,to="agent",question="Question "+str(i))
            ctx=call.call_args.args[2]
            self.assertEqual(len(ctx["recent"]),8)
            self.assertEqual(ctx["recent"][0]["text"],"Question 1")
            self.assertEqual(ctx["approvedNotes"],["Check sign-off dates"])
            self.post("lock")
            self.post("unlock",password="test passphrase",create=False)
            self.assertEqual(len(self.state["agents"][1]["working"][case]),8)
            other=self.create()
            self.post("ask",id=other,to="agent",question="Another question")
            ctx=call.call_args.args[2]
            self.assertNotIn("Question 5",str(ctx))
            self.assertEqual(ctx["approvedNotes"],["Check sign-off dates"])
            self.post("ask",id=case,to="chief",question="What did we decide?")
            self.assertFalse(call.call_args.args[2]["approvedNotes"])
            self.post("replace",id=original,reason="New assignment")
            self.post("draft",id=case)
            ctx=call.call_args.args[2]
            self.assertFalse(ctx["recent"])
            self.assertFalse(ctx["approvedNotes"])
            self.assertIn("successor",call.call_args.args[1])
            self.assertEqual(ctx["case"]["notes"],"Missing owner reply")

    def test_configured_tools_and_model(self):
        self.connect_model()
        case=self.create()
        agent=self.state["cases"][0]["agent"]
        self.post("configure",id=agent,tools=["capacity"],format="Evidence",expect=400)
        self.post("configure",id=agent,tools=["record","history"],format="Evidence")
        with patch("hushcrew.integrations.providers.models",return_value=[{"id":"role-model"}]):
            self.post("modelOverride",id=agent,model="role-model")
        with patch("hushcrew.integrations.providers.complete",return_value=('["capacity"]',9)) as call:
            self.post("ask",id=case,question="What is the latest decision?",plan=True,expect=400)
            call.assert_not_called()
            self.post("ask",id=case,question="Use capacity instead of the enabled tools.")
            self.assertEqual(call.call_count,1)
        run=self.state["runs"][0]
        self.assertEqual(run["calls"],1)
        self.assertEqual(run["tokens"],9)
        self.assertEqual(call.call_args.args[0]["model"],"role-model")
        self.assertEqual(self.state["model"],"default-test")
        self.assertEqual(run["instructions"],domain.RULES+"\n"+call.call_args.args[1])
        self.assertEqual([r["name"] for r in run["tools"]],["record","history"])
        self.assertEqual(call.call_args.args[2]["toolResults"]["history"],"No human decision recorded.")
        self.assertEqual(run["readPolicy"], "fixed-v1")
        self.assertNotIn("selectionPrompt",run)
        self.assertEqual(self.state["usage"]["runs"],1)

    def test_builtin_mcp_executes(self):
        case=self.create()
        agent=self.state["cases"][0]["agent"]
        self.post("configure",id=agent,tools=["checklist"],format="Brief")
        self.post("draft",id=case)
        step=self.state["runs"][0]["tools"][0]
        self.assertEqual(step["name"],"checklist")
        self.assertIn("Dated approval",step["result"])
        self.assertIn("Dated approval",self.state["cases"][0]["work"][0]["text"])

    def test_second_opinion_and_followups(self):
        case=self.create()
        self.post("task",id=case,title="Check dated approval",owner="Kim",due="2026-12-01")
        self.post("draft",id=case)
        self.post("peer",id=case)
        self.post("peer",id=case,expect=400)
        c=self.state["cases"][0]
        self.assertNotEqual(c["agent"],c["opinions"][0]["author"])
        self.assertIn("Kim",c["work"][0]["text"])
        decision=dict(id=case,outcome="Verified",signer="Owner",evidence="Signed",detail="Q4")
        self.post("review",id=case,item=c["work"][0]["id"],kind="work",verdict="correct",reason="Confirmed")
        self.post("resolve",expect=400,**decision)
        self.post("toggleTask",id=case,task=c["followups"][0]["id"])
        self.post("resolve",expect=400,**decision)
        self.post("review",id=case,item=c["opinions"][0]["id"],kind="opinions",verdict="correct",reason="Confirmed")
        self.post("resolve",**decision)
        self.assertEqual(self.state["cases"][0]["state"],"Verified")

    def test_scoped_notes_and_clear(self):
        case=self.create()
        self.post("assign",id=case,role="policy")
        author=self.state["cases"][0]["agent"]
        self.post("draft",id=case)
        item=self.state["cases"][0]["work"][0]
        self.post("review",id=case,kind="work",item=item["id"],verdict="correct",reason="Looks right",
                  saveLesson=True,lesson="Require approval dates.")
        note=self.state["agents"][-1]["lessons"][0]
        self.assertEqual(note["scope"],"Access review")
        self.post("clearContext",id=author,case=case)
        self.assertFalse(self.state["agents"][-1]["working"])
        self.connect_model()
        other=self.post("create",group="AI security",title="Governance",priority="Normal",
                        owner="Sam",source="Q4",notes="AI policy")["case"]
        self.post("assign",id=other,role="policy")
        with patch("hushcrew.integrations.providers.complete",return_value=("Draft",4)) as call:
            self.post("draft",id=other)
            self.assertEqual(call.call_args.args[2]["approvedNotes"],[])
        self.post("forget",id=author,lesson=note["id"])
        self.assertFalse(domain.active(self.state,"policy")["lessons"])

    def test_migration_first_release(self):
        from hushcrew.core import vault
        case=self.create()
        st=vault.load(app.session["key"])
        for k in ("policies","runs"):
            del st[k]
        for k in ("followups","messages","opinions"):
            del st["cases"][0][k]
        for agent in st["agents"]:
            for k in ("working","lessons","models"):
                del agent[k]
            agent["memory"]=["Older comment"]
        vault.save(st,app.session["key"])
        self.state=self.client.get("/api/state").json()
        self.assertEqual(self.state["agents"][0]["memory"],["Older comment"])
        self.post("draft",id=case)
        self.assertEqual(self.state["cases"][0]["state"],"Review")




    def test_team_review_retry_and_no_duplicate_handoff(self):
        self.connect_model()
        case=self.create()
        steps=[("First review",5),("Other view",4),httpx.ConnectError("unavailable")]
        with patch("hushcrew.integrations.providers.complete",side_effect=steps):
            self.post("teamReview",id=case,expect=400)
        c=self.state["cases"][0]
        self.assertEqual((len(c["work"]),len(c["opinions"]),len(c["messages"])),(1,1,0))
        self.post("lock")
        self.post("unlock",password="test passphrase",create=False)
        with patch("hushcrew.integrations.providers.complete",return_value=("Chief summary",6)) as call:
            self.post("teamReview",id=case)
            self.assertEqual(call.call_count,1)
            context=call.call_args.args[2]
            self.assertEqual(context["specialistBrief"],"First review")
            self.assertEqual(context["secondOpinion"],"Other view")
            self.post("teamReview",id=case,expect=400)
            self.assertEqual(call.call_count,1)
        case_data=self.state["cases"][0]
        self.assertEqual(case_data["state"],"Review")
        self.assertEqual(case_data["messages"][0]["text"],"Chief summary")
        self.assertEqual(self.state["usage"]["runs"],4)
        self.assertEqual(self.state["usage"]["tokens"],15)
        self.assertEqual(len({case_data[k][0]["author"] for k in ("work","opinions","messages")}),3)

    def test_owner_assignment_cannot_penalize_chief(self):
        case=self.create()
        self.post("assign",id=case,role="policy")
        item=self.state["cases"][0]["decisions"][-1]
        self.post("review",id=case,kind="decisions",item=item["id"],verdict="error",
                  reason="I chose this role.",expect=400)
        self.assertEqual(self.state["agents"][0]["strikes"],0)




    def grade_latest(self,cid,verdict="correct"):
        row=self.state["cases"][0]["work"][-1]
        self.post("review",id=cid,kind="work",item=row["id"],verdict=verdict,reason="Check date in source")

    def teach(self):
        cid=self.create()
        self.post("draft",id=cid)
        self.grade_latest(cid)
        return cid,self.state["rules"][0]["id"]

    def test_review_learning_scope_and_approval(self):
        cid,rid=self.teach()
        row=self.state["rules"][0]
        self.assertEqual(row["sources"][0]["case"],cid)
        self.assertEqual(row["state"],"Pending")
        self.assertNotIn("Missing owner reply",row["proposal"])
        self.post("draft",id=cid)
        self.assertFalse(self.state["runs"][0]["procedures"])
        self.grade_latest(cid)
        self.assertEqual(len(self.state["rules"]),1)
        self.assertEqual(len(self.state["rules"][0]["sources"]),2)
        self.post("approveRule",id=rid,text="Use dated receipts")
        self.post("approveRule",id=rid,text="duplicate",expect=400)
        self.post("ask",id=cid,to="agent",question="What is missing?")
        self.assertFalse(self.state["runs"][0]["procedures"])
        self.post("draft",id=cid)
        self.assertIn("Use dated receipts",self.state["cases"][0]["work"][-1]["text"])
        self.assertEqual(self.state["runs"][0]["procedures"],[rid])
        self.grade_latest(cid)
        self.assertEqual(self.state["rules"][0]["outcomes"]["correct"],1)

    def test_review_error_pause_rollback_and_retirement(self):
        cid,rid=self.teach()
        self.post("approveRule",id=rid,text="Review date")
        self.post("draft",id=cid)
        self.grade_latest(cid,"error")
        r1,r2=self.state["rules"]
        self.assertEqual(r1["state"],"Paused")
        self.assertEqual(r2["version"],2)
        self.post("approveRule",id=r2["id"],text="Review expiry date")
        self.post("restoreRule",id=rid)
        self.assertEqual([r["state"] for r in self.state["rules"]],["Active","Archived"])
        self.post("curation",enabled=False)
        self.post("replace",id=r1["agent"],reason="Rotation")
        self.post("restoreRule",id=rid,expect=400)
        self.post("draft",id=cid)
        self.assertFalse(self.state["runs"][0]["procedures"])
        self.grade_latest(cid)
        self.assertEqual(len(self.state["rules"]),2)
        self.assertTrue(all(r["state"]=="Archived" for r in self.state["rules"]))

    def test_review_reject_and_blocker(self):
        cid,rid=self.teach()
        self.post("rejectRule",id=rid)
        self.post("restoreRule",id=rid,expect=400)
        self.post("draft",id=cid)
        self.grade_latest(cid,"blocked")
        self.assertEqual(len(self.state["rules"]),1)
        self.assertEqual(self.state["rules"][0]["state"],"Rejected")

    def test_curator_pins_and_age(self):
        cid,rid=self.teach()
        self.post("approveRule",id=rid,text="Review date")
        self.post("pinRule",id=rid)
        row=self.state["rules"][0]
        row["activated"]="2001-02-02T00:00:00+00:00"
        app.academy.curate(self.state)
        self.assertEqual(row["state"],"Active")
        row["pinned"]=False
        app.academy.curate(self.state)
        self.assertEqual(row["state"],"Archived")

    def test_review_reflection_requires_owner_and_uses_budget(self):
        cid,rid=self.teach()
        self.post("reflectRule",id=rid,expect=400)
        self.connect_model()
        with patch("hushcrew.integrations.providers.complete",return_value=("Cite decision date.",12)) as call:
            self.post("reflectRule",id=rid)
            self.assertEqual(set(call.call_args.args[2]),{"review","draft","workflow","task"})
            self.assertNotIn("Missing owner reply",str(call.call_args.args[2]))
            self.assertEqual(self.state["usage"]["runs"],1)
            self.assertEqual(self.state["rules"][0]["state"],"Pending")
            self.assertEqual(self.state["rules"][0]["proposal"],"Cite decision date.")
            self.post("approveRule",id=rid,text="Cite date.")
            self.post("draft",id=cid)
            self.assertEqual(call.call_args.args[2]["reviewGuidance"],["Cite date."])

    def test_handbook_revoked_and_explicit_grant(self):
        self.create()
        aid=self.state["cases"][0]["agent"]
        grant=dict(id=aid,tools=["checklist"],format="Brief")
        self.post("configure",**grant)
        self.post("uninstall",id="handbook")
        self.post("browse",id="builtin",expect=400)
        self.post("configure",**grant,expect=400)
        self.post("install",id="handbook")
        self.assertEqual(self.state["policies"]["access"]["tools"],[])
        self.post("configure",**grant)

    def test_local_skill_limit_and_removal(self):
        for name in ("access-card","checkpoints","ai-card","workload"):
            self.post("install",id=name)
        self.post("addSkill",group="Access review",name="Local",text="Request dated record")
        sid=self.state["customSkills"][0]["id"]
        self.post("install",id=sid)
        self.post("removeSkill",id=sid,expect=400)
        self.post("addSkill",group="Access review",name="Extra",text="Document owner")
        self.post("install",id=self.state["customSkills"][1]["id"],expect=400)
        cid=self.create()
        self.assertFalse(self.state["runs"][0]["skillPacks"])
        self.post("draft",id=cid)
        self.assertEqual(len(self.state["runs"][0]["skillPacks"]),3)
        self.assertIn("Request dated record",self.state["cases"][0]["work"][0]["text"])
        self.post("uninstall",id=sid)
        self.post("removeSkill",id=sid)
        self.post("ask",id=cid,question="Summarize",to="agent")
        self.assertEqual(len(self.state["runs"][0]["skillPacks"]),2)

    def test_expiry_and_global_abstention(self):
        self.create()
        a=self.state["cases"][0]["agent"]
        self.post("remember",id=a,text="Oranges",scope="All workflows",expires="2020-01-01",expect=400)
        self.post("remember",id=a,text="Oranges",scope="All workflows")
        self.post("remember",id=a,text="Access",scope="All workflows",expires="2099-08-12",pinned=True)
        user=self.state["agents"][1]
        case=self.state["cases"][0]
        self.assertEqual(len(app.memory.recall(user,case)),1)
        user["lessons"][1]["expires"]="2002-09-02"
        self.assertFalse(app.memory.recall(user,case))

    def test_stage_visibility_and_invalid_json(self):
        self.assertEqual(self.client.get("/api/live").json(),{"stage":{}})
        cid=self.create()
        self.connect_model()
        seen=[]
        async def simulated(*args):
            seen.append(dict(app.runtime.live))
            return "Synthetic answer",7
        with patch("hushcrew.integrations.providers.complete",side_effect=simulated):
            self.post("draft",id=cid)
        self.assertEqual(set(seen[0]),{"agent","role","phase","number"})
        self.assertEqual(seen[0]["role"],"access")
        self.assertEqual(self.client.get("/api/live").json(),{"stage":{}})
        bad=self.client.post("/api/ask",content="{",headers={"content-type":"application/json"})
        self.assertEqual(bad.status_code,400)
        self.post("lock")
        self.assertEqual(self.client.get("/api/live").status_code,401)



    def test_amended_record_requires_fresh_peer_input(self):
        cid,rid=self.teach()
        self.post("amend",id=cid,owner="Ava",note="Updated decision date")
        self.post("peer",id=cid,expect=400)
        self.post("teamReview",id=cid)
        case=self.state["cases"][0]
        self.assertEqual(case["work"][-1]["evidenceVersion"],1)
        self.assertEqual(case["opinions"][-1]["draft"],case["work"][-1]["id"])

    def test_assets_and_custom_connector_lifecycle(self):
        home=self.client.get("/")
        for name in ("crew.js","studio.js","studio.css","app.js"):
            self.assertIn("/assets/"+name,home.text)
            self.assertEqual(self.client.get("/assets/"+name).status_code,200)
        catalog={"resources":[],"tools":["example"],"server":"Mock"}
        with patch("hushcrew.integrations.connectors.browse",return_value=catalog):
            result=self.post("addServer",url="https://example.org/mcp",name="Test",bearer="fixture-only")
            self.assertNotIn("fixture-only",str(result))
            self.post("browse",id=result["id"],expect=400)
            s = vault.load(app.session["key"])
            s["connectors"][0]["identity"] = dict(endpoint="https://example.org/mcp")
            vault.save(s,app.session["key"])
            self.state=self.client.get("/api/state").json()
            self.assertEqual(self.post("browse",id=result["id"])["catalog"],catalog)
            self.post("removeServer",id=result["id"])
            self.assertFalse(self.state["connectors"])


    def personalize(self,aid,**values):
        config=dict(id=aid,name="Lora",color=3,voice="Coach",soul="Explain the evidence first.",user="Prefer short replies.")
        self.post("identify",**dict(config,**values))

    def test_first_meeting_resume_and_guide(self):
        with tempfile.TemporaryDirectory() as dest,patch.dict(os.environ,HUSHCREW_DIR=dest):
            self.post("unlock",password="test passphrase",create=True)
            self.assertFalse(self.state["studio"]["named"])
            self.personalize(self.state["agents"][0]["id"])
            self.post("provider",provider="guided")
            self.post("intake",step=3,value="jump",expect=400)
            for i,txt in enumerate(["Cass","Founder","Demo","We review record approvals."]):
                self.post("intake",step=i,value=txt)
            self.post("lock")
            self.post("unlock",password="test passphrase",create=False)
            self.assertEqual(self.state["studio"]["step"],4)
            self.assertEqual(self.state["agents"][0]["name"],"Lora")
            self.post("question",**self.state["onboarding"],focus="Review evidence")
            self.assertEqual(self.state["studio"]["step"],5)
            self.finish_profile()
            self.assertEqual(self.state["studio"]["guide"],0)
            for n in [1,7,-1,0]:
                self.post("guide",step=n)
                self.assertEqual(self.state["studio"]["guide"],n)
            self.post("guide",step=8,expect=400)
            self.post("motion",paused=True)
            self.assertTrue(self.state["studio"]["paused"])

    def test_per_agent_personality_is_data_and_versioned(self):
        self.connect_model()
        cid=self.create()
        aide=self.state["cases"][0]["agent"]
        chief=self.state["agents"][0]["id"]
        self.personalize(chief)
        self.personalize(aide,name="Arc",voice="Direct",soul="Specialist style",user="For this reviewer")
        with patch("hushcrew.integrations.providers.complete",return_value=("Answer",8)) as call:
            self.post("draft",id=cid)
            instruction,ctx=call.call_args.args[1:]
            self.assertNotIn("Arc",instruction)
            self.assertIn("Lead with the decision",instruction)
            self.assertNotIn("Specialist style",instruction)
            self.assertEqual(ctx["preferences"],{"displayName":"Arc","SOUL.md":"Specialist style","USER.md":"For this reviewer"})
            self.assertNotIn("Prefer short replies",str(ctx))
            self.assertEqual(self.state["runs"][0]["identityVersion"],2)
            self.personalize(aide,name="Sky")
            self.assertEqual(self.state["runs"][0]["agentName"],"Arc")
            self.post("chiefChat",question="Which review is next?")
            self.assertEqual(call.call_args.args[2]["preferences"]["USER.md"],"Prefer short replies.")
            self.assertNotIn("Missing owner reply",str(call.call_args.args[2]))
            self.assertNotIn("For this reviewer",str(call.call_args.args[2]))
            self.assertIn("Answer",self.state["agents"][0]["thread"][0]["answer"])

    def test_name_collision_and_eligibility(self):
        leader=self.state["agents"][0]["id"]
        self.personalize(leader,name="Rook")
        self.create()
        reviewer=self.state["agents"][1]
        self.assertNotEqual(reviewer["name"],"Rook")
        for invalid in [dict(name="rook"),dict(name=""),dict(color=15),dict(name="line\nbreak"),
                        dict(voice="Extra"),dict(user="a"*1401)]:
            self.personalize(reviewer["id"],expect=400,**invalid)
        old_tools=self.state["policies"]["access"].copy()
        self.personalize(reviewer["id"],name="Tara",soul="Prefer concise reviews.")
        self.assertEqual(self.state["policies"]["access"],old_tools)
        self.post("replace",id=reviewer["id"],reason="New shift")
        self.personalize(reviewer["id"],name="Zuri",expect=400)
        self.assertEqual(self.state["agents"][-1]["persona"]["user"],"")

    def test_continuous_evidence_correction_and_consent(self):
        self.post("continuous",enabled=True)
        cid=self.create()
        c=self.state["cases"][0]
        self.assertEqual([len(c[k]) for k in ("work","opinions","messages","followups")],[1,1,1,2])
        self.grade_latest(cid,"error")
        c=self.state["cases"][0]
        self.assertEqual([len(c[k]) for k in ("work","opinions","messages","followups")],[2,2,2,2])
        self.grade_latest(cid,"error")
        self.assertEqual(len(self.state["cases"][0]["work"]),2)
        self.post("amend",id=cid,note="Dated response received",owner="Sam")
        c=self.state["cases"][0]
        self.assertEqual([len(c[k]) for k in ("work","opinions","messages","followups")],[3,3,3,4])
        self.assertEqual(c["work"][-1]["evidenceVersion"],1)
        self.assertIsNone(c["work"][-1]["grade"])
        self.assertEqual(c["automation"],"Ready for human review")
        self.assertEqual(self.state["usage"]["runs"],0)
        self.post("continuous",enabled=False)
        self.post("continuous",enabled=True)
        self.grade_latest(cid,"correct")
        self.post("amend",id=cid,note="Changed owner",owner="Lee")
        self.assertEqual(len(self.state["cases"][0]["work"]),3)
        self.create(auto=False)
        self.assertFalse(self.state["cases"][0]["work"])
        self.post("autoReview",enabled=False)
        self.assertFalse(self.state["studio"].get("continuous"))

    def test_auto_review_handoff_and_opt_out(self):
        self.post("autoReview",enabled=True)
        cid=self.create()
        c=self.state["cases"][0]
        self.assertEqual(c["automation"],"Ready for human review")
        self.assertEqual(c["state"],"Review")
        self.assertTrue(all(len(c[k])==1 for k in ("work","opinions","messages")))
        self.assertFalse(c["work"][0]["grade"])
        self.assertEqual(self.state["agents"][0]["thread"][-1]["case"],cid)
        self.create(auto=False)
        self.assertFalse(self.state["cases"][0]["work"])
        self.post("autoReview",enabled=False)
        self.create(fromChief=True,auto=True)
        self.assertEqual(len(self.state["cases"][0]["opinions"]),1)
        self.assertEqual(self.state["usage"]["runs"],0)
        self.post("create",auto="yes",expect=400)

    def test_auto_partial_work_recover_no_duplicate(self):
        self.connect_model()
        with patch("hushcrew.integrations.providers.complete",side_effect=[("Initial brief",10),TimeoutError()]):
            cid=self.create(auto=True)
        c=self.state["cases"][0]
        self.assertEqual(c["automation"],"Paused")
        self.assertEqual(len(c["work"]),1)
        self.assertEqual(len(self.state["cases"]),1)
        self.assertFalse(c["opinions"])
        with patch("hushcrew.integrations.providers.complete",side_effect=[("Peer check",8),("Handoff",9)]) as model:
            self.post("teamReview",id=cid)
            self.assertEqual(model.call_count,2)
        self.assertEqual(len(self.state["cases"][0]["work"]),1)
        self.assertEqual(self.state["cases"][0]["automation"],"Ready for human review")
        self.assertEqual(self.state["usage"]["runs"],4)

    def test_chief_thread_budget_and_replacement(self):
        self.post("chiefChat",question="Team and staff?")
        self.assertIn("Security chief",self.state["agents"][0]["thread"][0]["answer"])
        self.post("clearChat")
        self.assertFalse(self.state["agents"][0]["thread"])
        self.post("autoReview",enabled=True)
        self.connect_model()
        self.assertFalse(self.state["studio"]["auto"])
        with patch("hushcrew.integrations.providers.complete",return_value=("Check priorities.",3)) as provider:
            for i in range(8):
                self.post("chiefChat",question="Status "+str(i))
            self.assertEqual(len(provider.call_args.args[2]["recent"]),6)
            self.post("limits",limit=8,caps=self.state["caps"])
            self.post("chiefChat",question="Status again",expect=400)
            self.assertEqual(provider.call_count,8)
        self.post("replace",id=self.state["agents"][0]["id"],reason="Shift change")
        self.assertFalse(self.state["agents"][-1]["thread"])

    def test_inbox_automation_dedup_and_lock(self):
        self.post("alertSource",feed="app",enabled=True)
        folder=alerts.folder("app")
        sample=alerts.SAMPLES["app"]
        (folder/"sample.json").write_text(json.dumps(dict(sample,ignored="skip this field")))
        (folder/"repeat.json").write_text(json.dumps(sample))
        before=app.session["until"]
        r=self.post("pollAlerts")
        self.assertEqual(app.session["until"],before)
        c=self.state["cases"][0]
        self.assertEqual(r["case"],c["id"])
        self.assertEqual(c["state"],"Review")
        self.assertEqual(len(c["followups"]),2)
        self.assertNotIn("skip this field",json.dumps(c))
        self.assertEqual(self.state["plans"][c["id"]]["outstanding"],2)
        self.assertEqual([v["done"] for v in self.state["plans"][c["id"]]["steps"]],[True]*4+[False]*2)
        self.assertEqual(self.state["usage"]["runs"],0)
        rev=self.state["rev"]
        self.assertTrue(self.post("pollAlerts")["unchanged"])
        self.assertEqual(rev,self.state["rev"])
        self.post("lock")
        self.post("pollAlerts",expect=401)
        self.post("unlock",password="test passphrase",create=False)
        self.assertTrue(self.post("checkAlerts")["unchanged"])
        self.assertEqual(len(self.state["cases"]),1)
        self.post("chiefChat",question="What’s due?")
        self.assertIn("2 open follow-ups",domain.active(self.state,"chief")["thread"][-1]["answer"])

    def test_feed_shape_priority_and_errors(self):
        for key in ("grafana","alertmanager"):
            self.post("alertSource",feed=key,enabled=True)
            item=alerts.SAMPLES[key]["alerts"][0]
            group=[item,dict(item,status="resolved"),dict(item,startsAt="2026-12-02T00:00:00Z")]
            (alerts.folder(key)/"group.json").write_text(json.dumps({"alerts":group}))
        self.post("alertSource",feed="app",enabled=True)
        root=alerts.folder("app")
        (root/"first.json").write_text(json.dumps(dict(alerts.SAMPLES["app"],priority="Urgent")))
        (root/"large.json").write_text("x"*66000)
        (root/"bad.json").write_text("not json")
        (root/"wrong.json").write_text('{"id": []}')
        (root/"draft.tmp").write_text("ignore")
        r=self.post("checkAlerts")
        self.assertEqual(r["report"]["invalid"],3)
        self.assertEqual(r["report"]["waiting"],4)
        self.assertEqual(self.state["cases"][0]["priority"],"Urgent")
        for _ in range(4):self.post("checkAlerts")
        self.assertEqual(len(self.state["cases"]),5)
        self.assertTrue(self.post("checkAlerts")["unchanged"])
        self.post("alertSource",feed="app",enabled=False)
        self.assertEqual(self.post("checkAlerts")["report"]["invalid"],0)
        self.post("alertSource",feed="other",enabled=True,expect=400)

    def test_feed_model_change_and_recovery(self):
        self.post("alertSource",feed="app",enabled=True)
        (alerts.folder("app")/"x.json").write_text(json.dumps(alerts.SAMPLES["app"]))
        self.connect_model()
        self.assertTrue(self.state["alertSources"][0]["paused"])
        self.assertTrue(self.post("checkAlerts")["unchanged"])
        self.post("alertSource",feed="app",enabled=True)
        with patch("hushcrew.integrations.providers.complete",side_effect=[("First",9),TimeoutError()]) as model:
            r=self.post("pollAlerts")
            self.assertTrue(r["paused"])
            self.assertIn("reviewPlan",model.call_args.args[2])
        self.assertTrue(self.post("pollAlerts")["unchanged"])
        with patch("hushcrew.integrations.providers.complete",side_effect=[("Second",7),("Handoff",5)]) as model:
            self.post("teamReview",id=r["case"])
            self.assertEqual(model.call_count,2)
        self.assertEqual(len(self.state["cases"]),1)
        self.assertEqual(self.state["cases"][0]["state"],"Review")

    def test_chief_task_planning(self):
        cid=self.create()
        self.post("planTasks",id=cid)
        self.assertEqual(self.state["plans"][cid]["outstanding"],2)
        self.post("planTasks",id=cid,expect=400)
        self.post("amend",id=cid,note="Added policy note",owner="Sam")
        self.connect_model()
        with patch("hushcrew.integrations.providers.complete",return_value=('["Confirm owner", "confirm owner"]',10)) as model:
            self.post("planTasks",id=cid)
            self.assertEqual(model.call_args.args[2]["reviewPlan"]["version"],2)
        self.assertEqual(self.state["plans"][cid]["outstanding"],3)
        self.assertEqual(self.state["cases"][0]["followups"][-1]["owner"],"Sam")
        self.post("amend",id=cid,note="Owner confirmed",owner="Sam")
        with patch("hushcrew.integrations.providers.complete",return_value=('["Look over evidence", 1]',10)):
            self.post("planTasks",id=cid,expect=400)
        self.assertEqual(self.state["plans"][cid]["outstanding"],3)
        self.assertEqual(self.state["usage"]["runs"],2)
        self.post("dismissSuggestion",id=cid,task=self.state["cases"][0]["followups"][-1]["id"])
        self.assertEqual(self.state["plans"][cid]["outstanding"],2)
        self.post("task",id=cid,title="Keep this action",owner="Sam",due="2027-01-01")
        self.post("dismissSuggestion",id=cid,task=self.state["cases"][0]["followups"][-1]["id"],expect=400)

    def test_upgrade_personas_preserves_03_work(self):
        from hushcrew.core import vault
        cid=self.create()
        s=vault.load(app.session["key"])
        del s["studio"]
        for a in s["agents"]:
            a.pop("persona",None)
            a.pop("thread",None)
        vault.save(s,app.session["key"])
        self.state=self.client.get("/api/state").json()
        self.assertTrue(self.state["studio"]["named"])
        self.assertFalse(self.state["studio"]["auto"])
        self.assertIn("persona",self.state["agents"][1])
        self.assertEqual(self.state["cases"][0]["id"],cid)
        self.post("draft",id=cid)



class Adapters(unittest.IsolatedAsyncioTestCase):
    async def test_stream(self):
        state=domain.initial()
        state.update(provider="api",model="demo")
        state["private"]["api"]="dummy"
        def respond(req):
            self.assertEqual(str(req.url),providers.API+"/responses")
            return httpx.Response(200,headers={"Content-Type":"text/event-stream"},text=(
                'data: {"type":"response.output_text.delta","delta":"Summary"}\n\n'
                'data: {"type":"response.completed","response":{"status":"completed","output":[{"type":"message",'
                '"role":"assistant","content":[{"type":"output_text","text":"Summary"}]}],"usage":{"total_tokens":18}}}\n\n'))
        with patch("hushcrew.integrations.providers.client",side_effect=lambda:httpx.AsyncClient(transport=httpx.MockTransport(respond))):
            self.assertEqual(await providers.complete(model_policy.adapter(state,"cases","demo"),"draft",{}),("Summary",18))

    async def test_ollama(self):
        state=domain.initial()
        state.update(provider="ollama",model="local")
        def respond(req):
            if req.url.path.endswith("tags"):
                return httpx.Response(200,json={"models":[{"name":"local"},{"name":"cloudmodel","remote_host":"remote"}]})
            return httpx.Response(200,json={"message":{"role":"assistant","content":"Draft"},"done":True,"eval_count":5})
        with patch("hushcrew.integrations.providers.client",side_effect=lambda:httpx.AsyncClient(transport=httpx.MockTransport(respond))):
            self.assertEqual(await providers.complete(model_policy.adapter(state,"cases","local"),"draft",{}),("Draft",5))

    async def test_consent_state_and_id(self):
        s=domain.initial()
        t,url=providers.start(s,app.BASE+"/auth/callback")
        self.assertIn("code_challenge_method=S256",url)
        with self.assertRaises(domain.Problem):
            providers.issued_id(t,{"state":"different"})
        with self.assertRaises(domain.Problem):
            providers.session_data({},{"scope":"openid","access_token":"dummy"})
        self.assertEqual(providers.issued_id(t,dict(state=t["state"],client_id="issued",code="sample")),"issued")


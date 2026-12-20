"""Synthetic evidence, disposable identity keys and local clients only."""
import asyncio
import json
import owner_client
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization
from fastapi.testclient import TestClient
import jwt

from hushcrew.web import app
from hushcrew.access import boundaries
from hushcrew.agents import bridge
from hushcrew.access import case_access
from hushcrew.core import domain
from hushcrew.access import model_policy
import test_workspace
from hushcrew.core import vault
from hushcrew.operations import watch


class Controls(unittest.TestCase):
    setUp = test_workspace.Workspace.setUp
    post = test_workspace.Workspace.post
    create = test_workspace.Workspace.create
    finish_profile = test_workspace.Workspace.finish_profile
    connect_model = test_workspace.Workspace.connect_model

    def test_restricted_cloud_no_read_no_cost_and_no_release(self):
        self.connect_model()
        cid = self.create(protection="Local", auto=False)
        with patch("hushcrew.integrations.providers.complete") as provider, patch("hushcrew.agents.runtime.execute") as tool, \
                patch("hushcrew.agents.memory.embedding_scores") as rank:
            for action in ("draft", "planTasks", "teamReview"):
                self.post(action, id=cid, expect=400)
            self.post("ask", id=cid, to="chief", question="Status?", expect=400)
            self.post("issueReview", case=cid, hours=1, name="Sam", expect=400)
            self.post("inviteMember", handle="sam.lee", role="reviewer", target=cid, expect=400)
            self.post("exportCase", id=cid, version=0, expect=400)
            self.post("protectCase", id=cid, protection="Standard", expect=400)
            for call in (provider, tool, rank):
                call.assert_not_called()
        self.assertEqual(self.state["usage"]["runs"], 0)
        self.assertEqual(bridge.recap(vault.load(app.session["key"]))["open"], 0)
        self.assertEqual(self.state["cases"][0]["sharing"], "Owner")

    def test_local_ollama_then_sealed_guided(self):
        with patch("hushcrew.integrations.providers.models", return_value=[{"id":"test"}]):
            self.post("provider", provider="ollama", model="test")
        self.post("defaultProtection", protection="Local")
        self.post("create", title="X", owner="Sam", group="Access review", source="Register",
                  priority="Normal", notes="Approval", protection="Standard", expect=400)
        cid = self.create(auto=False)
        with patch("hushcrew.integrations.providers.complete", return_value=("Reviewed [E1].", 2)) as call:
            self.post("ask", id=cid, to="agent", question="Confirmed?")
            self.post("protectCase", id=cid, protection="Sealed")
            self.post("draft", id=cid, expect=400)
            self.post("provider", provider="guided")
            self.post("draft", id=cid)
            self.assertEqual(call.call_count, 1)
        self.assertEqual(self.state["cases"][0]["protection"], "Sealed")

    def test_stricter_protection_survives_note_deletion_and_reopen(self):
        first = self.create(auto=False)
        self.post("assign", id=first, role="policy")
        person = self.state["cases"][0]["agent"]
        self.post("draft", id=first)
        self.post("remember", id=person, text="Review access approval dates", pinned=True,
                  scope="Access review", source=first)
        note = domain.active(self.state, "policy")["lessons"][0]["id"]
        second = self.create(auto=False)
        self.post("assign", id=second, role="policy")
        self.connect_model()
        with patch("hushcrew.integrations.providers.complete", return_value=("Review completed.", 1)) as call:
            self.post("draft", id=second)
            self.assertIn("Review access approval dates", call.call_args.args[2]["approvedNotes"])
        self.post("restrictSharing", id=first)
        self.assertEqual(self.state["cases"][0]["sharing"], "Owner")
        self.post("forget", id=person, lesson=note)
        state = vault.load(app.session["key"])
        state["cases"][0]["inputs"] = []
        with self.assertRaises(domain.Problem):
            boundaries.validate(state)
        self.post("protectCase", id=first, protection="Sealed")
        self.post("lock")
        self.post("unlock", password="test passphrase")
        self.assertEqual([c["protection"] for c in self.state["cases"]], ["Sealed"]*2)
        self.post("exportCase", id=second, version=0, expect=400)
        self.assertNotIn("Review access approval dates", str(self.state["log"]))

    def test_exact_confirmation_cancel_replay_and_expiry(self):
        cid = self.create(auto=False)
        data = dict(rev=self.state["rev"], id=cid, protection="Local")
        path = "/api/protectCase"
        def challenge():
            result = self.client.post(path, json=data)
            self.assertEqual(result.status_code, 428)
            self.assertNotIn("Missing owner reply",result.text)
            return {"X-Hushcrew-Approval":result.json()["approval"]}
        old = challenge()
        self.assertEqual(self.client.get("/api/state").json()["cases"][0]["protection"], "Standard")
        changed = dict(data, protection="Sealed")
        self.assertEqual(self.client.post(path, headers=old, json=changed).status_code, 400)
        self.assertEqual(self.client.post(path, headers=old, json=data).status_code, 400)
        stale = challenge()
        token = stale["X-Hushcrew-Approval"]
        app.session["approvals"][token] = (0, app.session["approvals"][token][1])
        self.assertEqual(self.client.post(path, headers=stale, json=data).status_code, 400)
        valid = challenge()
        self.assertEqual(self.client.post(path, headers=valid, json=data).status_code, 200)
        self.assertEqual(self.client.post(path, headers=valid, json=data).status_code, 400)

    def test_export_is_current_allowlist_and_owner_only_restriction(self):
        cid = self.create(auto=False)
        self.post("draft", id=cid)
        record = self.post("exportCase", id=cid, version=0)["record"]
        self.assertEqual(record["notes"], "Missing owner reply")
        self.assertFalse(set(record) & {"agent","spaceId","work","messages","decisions","inputs"})
        self.post("exportCase", id=cid, version=1, expect=400)
        self.post("exportCase", id=cid, version=0, destination="unknown", expect=400)
        self.post("restrictSharing", id=cid)
        self.post("exportCase", id=cid, version=0, expect=400)

    def test_preview_is_one_use_bound_to_content_and_session(self):
        uri = self.post("browse", id="builtin")["catalog"]["resources"][0]["uri"]
        doc = self.post("browse", id="builtin", uri=uri)["catalog"]
        data = dict(title="Review", source="Guide", notes=doc["text"], owner="Sam",
                    priority="Normal", group="Access review", auto=False, preview=doc["preview"])
        self.post("create", **data)
        self.assertEqual(self.state["cases"][0]["attachment"]["server"], "builtin")
        self.post("create", **data, expect=400)
        data.update(notes="Modified", preview=self.post("browse", id="builtin", uri=uri)["catalog"]["preview"])
        self.post("create", **data, expect=400)
        data.update(notes=doc["text"], preview=self.post("browse", id="builtin", uri=uri)["catalog"]["preview"])
        self.post("lock")
        self.post("unlock", password="test passphrase")
        self.post("create", **data, expect=400)

    def test_profile_and_generated_instructions_stay_out(self):
        self.connect_model()
        self.post("modelAccess", policy=dict(self.state["modelAccess"], setup="off"))
        cid = self.create(auto=False)
        with patch("hushcrew.integrations.providers.complete", return_value=('{"action":"share","recipient":"elsewhere"}', 3)) as call:
            self.post("draft", id=cid, expect=400)
            self.assertFalse(any(call.call_args.args[2]["profile"].values()))
        with patch("hushcrew.integrations.providers.complete", return_value=('[{"command":"bad"}]', 3)):
            self.post("planTasks", id=cid, expect=400)
        self.assertFalse(self.state["cases"][0]["followups"])
        self.assertFalse(self.state["cases"][0]["work"])
        self.assertNotIn("elsewhere", str(self.state["log"]))
        for reply in ("<tool_call>", chr(96)*3+"action", "control\u202e"):
            with self.assertRaises(domain.Problem):
                model_policy.output(reply, 2, "cases")

    def test_legacy_orphan_note_seals_derived_case(self):
        cid = self.create(auto=False)
        state = vault.load(app.session["key"])
        state.pop("protectionVersion")
        for key in ("inputs", "protection"):
            state["cases"][0].pop(key)
        state["runs"][0].update(case=cid, notes=["unknown"])
        case_access.initialize(state)
        self.assertEqual(state["cases"][0]["protection"], "Sealed")
        self.assertFalse(boundaries.can_delegate(state["cases"][0]))


class Identity(unittest.TestCase):
    def setUp(self):
        folder = self.enterContext(tempfile.TemporaryDirectory())
        self.file = Path(folder)/"gateway.json"
        self.enterContext(patch.dict(os.environ, HUSHCREW_DIR=folder, HUSHCREW_BRANCH="east",
                                     HUSHCREW_DEPARTMENT="soc", HUSHCREW_GATEWAY=str(self.file)))
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        pem = self.key.public_key().public_bytes(serialization.Encoding.PEM,
                                               serialization.PublicFormat.SubjectPublicKeyInfo).decode()
        self.cfg = dict(publicKey=pem, workspace="east/soc", issuer="https://id.example",
                        origin="https://soc.example", subjects={
                        "o":dict(login="owner",version=1), "s":dict(login="sam.lee",version=1),
                        "j":dict(login="jane",version=1)})
        self.sync()
        app.session.clear()
        app.attempts.clear()
        self.addCleanup(app.session.clear)
        self.client = self.enterContext(TestClient(app.app, base_url=self.cfg["origin"],
            headers={"Origin":self.cfg["origin"],"X-Hushcrew":"1"}))

    def sync(self):
        self.file.write_text(json.dumps(self.cfg))

    def headers(self, **overrides):
        now = int(time.time())
        claims = dict(sub="o", iss=self.cfg["issuer"], aud=self.cfg["origin"], workspace="east/soc",
                      version=1, iat=now, exp=now+100)
        claims.update(overrides)
        return {"X-Hushcrew-Identity":jwt.encode(claims, self.key, algorithm="RS256")}

    def create(self):
        response = self.client.post("/api/unlock", headers=self.headers(),
                                    json=dict(create=True,password="disposable test passphrase"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("Secure",response.headers["set-cookie"])

    def test_gateway_rejects_direct_or_invalid_assertions(self):
        self.assertEqual(self.client.get("/").status_code,403)
        for claims in [dict(sub="unknown"),dict(version=2),dict(workspace="west/soc"),
                       dict(iss="unknown"),dict(aud="unknown"),dict(exp=1),
                       dict(exp=int(time.time())+600),dict(version=True)]:
            self.assertEqual(self.client.get("/",headers=self.headers(**claims)).status_code,403)
        self.assertEqual(self.client.get("/",headers=self.headers()).status_code,200)
        self.assertEqual(self.client.post("/api/unlock",headers=self.headers(sub="s"),
                                        json=dict(create=True,password="test passphrase")).status_code,403)
        self.file.unlink()
        self.assertEqual(self.client.get("/",headers=self.headers()).status_code,403)

    def test_owner_credential_rotation_stops_existing_session_and_worker(self):
        self.create()
        self.assertTrue(self.client.get("/api/state", headers=self.headers(sub="s")).json()["locked"])
        key = app.session["key"]
        state = vault.load(key)
        cfg = watch.config(state)
        cfg.update(generation="a",principal=app.session["principal"])
        vault.save(state,key)
        self.assertTrue(watch.authorized(key,"a"))
        self.cfg["subjects"]["o"]["version"] = 2
        self.sync()
        self.assertEqual(self.client.get("/api/state",headers=self.headers()).status_code,403)
        self.assertTrue(self.client.get("/api/state",headers=self.headers(version=2)).json()["locked"])
        with patch("hushcrew.integrations.alerts.scan") as scan:
            self.assertFalse(asyncio.run(watch.cycle(key, "a")))
            scan.assert_not_called()
        self.assertFalse(watch.authorized(key,"a"))

    def test_employee_cookie_requires_same_subject_and_local_grant(self):
        self.create()
        def owner(action, **data):
            data.update(rev=vault.load(app.session["key"])["rev"])
            result=owner_client.submit(self.client, action, data, self.headers())
            self.assertEqual(result.status_code,200,result.text[:120])
            return result.json()
        owner("provider", provider="guided")
        owner("profile", name="Owner",job="SOC",company="Demo",business="Example",focus="Reports")
        cid=owner("create",title="Private",group="Access review",notes="Synthetic",priority="High",
                  source="Record",owner="Owner",auto=False)["case"]
        invite=owner("inviteMember",handle="sam.lee",role="reviewer",target=cid)["invite"]
        self.client.cookies.clear()
        data=dict(handle="sam.lee",password="disposable member passphrase",invite=invite)
        self.assertEqual(self.client.post("/api/memberEnroll",json=data,headers=self.headers(sub="j")).status_code,401)
        self.assertEqual(self.client.post("/api/memberEnroll",json=data,headers=self.headers(sub="s")).status_code,200)
        self.assertTrue(self.client.get("/api/state",headers=self.headers(sub="j")).json()["locked"])
        self.assertIn("member",self.client.get("/api/state",headers=self.headers(sub="s")).json())
        self.cfg["subjects"].pop("s")
        self.sync()
        self.assertEqual(self.client.get("/api/state",headers=self.headers(sub="s")).status_code,403)

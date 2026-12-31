"""Exercise the real web flow with a disposable local workspace, no external services."""
import asyncio
import os
import json
from contextlib import contextmanager
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch
from urllib.request import urlopen
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
ISOLATED_KEYS=("HUSHCREW_BRANCH", "HUSHCREW_DEPARTMENT", "HUSHCREW_GATEWAY", "HUSHCREW_LOCAL_EMBEDDINGS")
PASSWORD="sample words for test"


def exercise(url):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get("CHROME"),args=["--no-sandbox"])
        tab=browser.new_context(viewport={"width":1487,"height":1058},reduced_motion="reduce").new_page()
        errors=[]
        tab.on("pageerror",lambda e:errors.append(str(e)))
        tab.on("console",lambda m:errors.append(m.text) if m.type=="error" else None)
        tab.set_default_timeout(5000)
        get=tab.locator
        def shot(name):
            if os.getenv("SNAPS"):
                target=Path(os.environ["SNAPS"])
                tab.mouse.move(1,1)
                tab.screenshot(path=str(target/(name+".png")),full_page=True)
                if name in ("start","providers","welcome","welcome-dark","integrations-dark","alert-mobile","desk-dark"):
                    tab.screenshot(path=str(target/(name+".jpg")),quality=92,full_page=True)
        def inspect(name,illustrated=False):
            assert bool(get(".entry-art").count())==illustrated, name
            assert not get(".side img,.side svg,.side canvas").count()
            for width,height in [(1487,1058),(1024,700),(390,844)]:
                tab.set_viewport_size(dict(width=width,height=height))
                tab.wait_for_timeout(50)
                if width!=1024:shot(name+("-mobile" if width==390 else ""))
                assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth"),(name,width)
            tab.set_viewport_size(dict(width=1366,height=780))
        tab.on("dialog",lambda dialog:dialog.accept())
        def action(a,id=None):
            get('[data-act="'+a+'"]'+('' if id is None else '[data-id="'+id+'"]')).first.click()
        def submit(key):
            get('form[data-form="'+key+'"] [type=submit]').click()
            get('[aria-busy=true]').first.wait_for(state="detached")
        def fill(key,val):
            get('[name="'+key+'"]').fill(val)
        try:
            tab.goto(url)
            get('[name=again]').wait_for()
            inspect("start",True)
            pw=PASSWORD
            fill("password",pw)
            fill("again","mismatch")
            assert get("#pass-match").inner_text()=="Passphrases differ"
            get("#show-secret").check()
            assert get("[name=password]").get_attribute("type")=="text"
            get("#show-secret").uncheck()
            fill("again",pw)
            assert get("#pass-match").inner_text()=="Passphrases match"
            submit("unlock")
            get(".choices").wait_for()
            inspect("providers",True)
            for k,selector in [("api","[name=apiKey]"),("plan","[data-act=oauth]"),("ollama","[data-act=models]"),("guided","[data-form=provider]")]:
                action("choose",k)
                get(selector).wait_for()
            action("editAccess")
            get('form[data-form="modelAccess"] select[name=setup]').select_option("off")
            submit("modelAccess")
            submit("provider")
            get("[name=name]").wait_for()
            inspect("name")
            fill("name","Lora")
            submit("identify")
            for i,val in enumerate(["Hana","Founder","Kepler Studio","Payroll","Check access approvals","HR signs off"]):
                get(f'[data-index="{i}"]').wait_for()
                if i==0:inspect("brief")
                fill("value",val)
                submit("intake4")
            get(".compass").wait_for()
            action("walk","-1")
            get(".compass").wait_for(state="detached")
            inspect("empty")
            action("nav","chiefchat")
            get(".shift-panel").wait_for()
            assert not get(".honey,.welcome-chief,.prompt-chips").count()
            inspect("welcome")
            action("theme")
            inspect("welcome-dark")
            assert get("html").get_attribute("data-theme")=="dark"
            action("nav","integrations")
            inspect("integrations-dark")
            action("feedDetails","app")
            action("toggleFeed")
            get(".feed-watch .secondary").wait_for()
            action("theme")
            inspect("integrations")
            action("nav","desk")
            action("sample")
            get("[name=auto]").check()
            submit("create")
            get(".case-tabs").wait_for()
            inspect("case")
            get(".review-checks").get_by_text("Brief needs your grade.").wait_for()
            get(".second h3").filter(has_text="Independent review").first.wait_for()
            with tab.expect_download() as download:
                action("export")
            projection=json.loads(download.value.path().read_text())
            assert projection["protection"]=="Standard" and "work" not in projection and "agent" not in projection
            get('[data-act="grade"][data-id^="work."]').first.click()
            assert "strike" not in get('form[data-form="review"]').inner_text().lower()
            get('[name="verdict"]').select_option("error")
            fill("reason","Missing receipt date")
            submit("review")
            get(".verdict").filter(has_text="Missing receipt date").first.wait_for()
            tab.keyboard.press("Control+k")
            get("#jump-search").fill("no-such-page-00")
            get("#jump-results p").wait_for()
            get("#jump-search").fill("team")
            tab.keyboard.press("ArrowDown")
            tab.keyboard.press("Enter")
            get(".directory").wait_for()
            assert "strike" not in get(".directory").inner_text().lower()
            action("agent")
            tab.get_by_text("Replace agent",exact=True).first.wait_for()
            assert "strike" not in get("#panel").inner_text().lower()
            action("memory")
            action("note")
            get('#panel [name=text]').fill("Request the due date")
            get('#panel [name=pinned]').check()
            submit("remember")
            action("editNote")
            assert get('#panel [name=pinned]').is_checked()
            assert get('#panel [name=text]').input_value() == "Request the due date"
            get('#panel [name=text]').fill("Ask for the signature & date")
            submit("reviseNote")
            get("#panel .lesson").filter(has_text="Ask for the signature & date").wait_for()
            assert "Request the due date" not in get("#panel").inner_text()
            action("forget")
            get("#panel .lesson").wait_for(state="detached")
            tab.keyboard.press("Escape")
            action("jump")
            get("#jump-search").fill("SEC-")
            tab.keyboard.press("Enter")
            get(".case-tabs").wait_for()
            for key in ["desk","cases","chiefchat","team","market","servers","settings","learning","runs","activity"]:
                action("nav",key)
                get('.here[data-id="'+key+'"]').wait_for()
                inspect(key)
                if key=="market":
                    action("writeSkill")
                    get('#panel [name=name]').fill("Decision dates")
                    get('#panel [name=group]').select_option("Access review")
                    get('#panel [name=text]').fill("Record the approval date.")
                    submit("addSkill")
                    first=get(".pack").filter(has_text="Record the approval date.")
                    first.get_by_text("Approve and install").click()
                    first.get_by_text("Revise",exact=True).click()
                    get('#panel [name=text]').fill("Record the date and reviewer.")
                    submit("reviseSkill")
                    second=get(".pack").filter(has_text="Record the date and reviewer.")
                    second.get_by_text("Approve and install").click()
                    first.get_by_text("Restore version").click()
                    first.get_by_text("Revise",exact=True).wait_for()
                    second.get_by_text("Restore version").wait_for()
                    first.get_by_text("Uninstall",exact=True).click()
                    first.get_by_text("Restore version").wait_for()
                if key=="runs":
                    tab.get_by_text("Review quality",exact=True).wait_for()
                if key=="settings":
                    action("findSetting","Recovery")
                    assert get(".settings-grid > section:visible").count()==1
                    get("#settings-search").fill("no matching result")
                    assert "No results" in get("#settings-found").inner_text()
                    get("#settings-search").fill("")
                    action("newReview")
                    fill("name","Sam")
                    submit("issueReview")
                    code=get("#review-code").input_value()
                    assert len(code)==43
                    action("close")
                    guest=browser.new_page(viewport={"width":390,"height":844})
                    guest.set_default_timeout(5000)
                    guest.goto(url)
                    guest.locator('[data-act="enterReview"]').click()
                    guest.locator('[name="code"]').fill(code)
                    guest.locator('form[data-form="inspectReview"] [type=submit]').click()
                    guest.locator("#case-read").wait_for()
                    assert "Sam" in guest.locator("#case-read").inner_text()
                    assert not guest.locator(".side").count()
                    assert guest.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    guest.get_by_text("Close review",exact=True).click()
                    action("revokeReview")
                    get('[data-act="revokeReview"]').wait_for(state="detached")
                    guest.locator('[data-act="enterReview"]').click()
                    guest.locator('[name="code"]').fill(code)
                    guest.locator('form[data-form="inspectReview"] [type=submit]').click()
                    guest.get_by_text("This review is unavailable.",exact=False).wait_for()
                    guest.on("pageerror",lambda e:errors.append(str(e)))
                    guest.reload()
                    action("newMember")
                    get('#panel [name=handle]').fill("sam.lee")
                    submit("saveMember")
                    invite=get("#invite-code").input_value()
                    assert len(invite)==43
                    action("close")
                    guest.locator('[data-act="employeeLogin"]').click()
                    guest.locator('[data-act="activateMember"]').click()
                    secret="employee test only"
                    for name,value in [("handle","sam.lee"),("invite",invite),("password",secret),("confirm",secret)]:
                        guest.locator('#panel [name="'+name+'"]').fill(value)
                    guest.locator('form[data-form=memberEnroll] [type=submit]').click()
                    guest.locator(".employee-evidence").wait_for()
                    assert not guest.locator(".side,.directory").count()
                    guest.reload()
                    guest.locator(".employee-evidence").wait_for()
                    assert guest.evaluate("document.documentElement.scrollWidth<=innerWidth")
                    if os.getenv("SNAPS"):
                        guest.screenshot(path=str(Path(os.environ["SNAPS"])/"employee.png"),full_page=True)
                    guest.locator('[name=note]').fill("Check the date <b>again</b>")
                    guest.locator('form[data-form=memberReview] [type=submit]').click()
                    guest.get_by_text("Decision recorded").wait_for()
                    action("refreshTeam")
                    get(".employees summary").click()
                    assert "Check the date <b>again</b>" in get(".employees details").inner_text()
                    action("editMember")
                    submit("saveMember")
                    guest.reload()
                    guest.locator('[data-act="employeeLogin"]').click()
                    guest.locator('#panel [name=handle]').fill("sam.lee")
                    guest.locator('#panel [name=password]').fill(secret)
                    guest.locator('form[data-form=memberLogin] [type=submit]').click()
                    guest.locator(".employee-evidence").wait_for()
                    action("removeMember")
                    action("confirmRevoke")
                    get('[data-act="removeMember"]').wait_for(state="detached")
                    guest.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
                    guest.locator('form[data-form="unlock"]').wait_for()
                    assert not guest.locator(".employee-evidence").count()
                    guest.close()
                    action("limits")
                    get('[name=enableAllocation]').check()
                    fill("cents","120")
                    fill("perCall","4")
                    fill("estimate","3")
                    submit("limits")
                    tab.get_by_text("120 cent limit",exact=False).wait_for()
                    action("reconcileBudget")
                    fill("actual","0")
                    get('#panel [name=confirmed]').check()
                    submit("reconcileBudget")
                    tab.get_by_text("0 US cents as of",exact=False).wait_for()
                    action("continuousPrompt")
                    action("continuousStart")
                    tab.get_by_text("Stop continuous review",exact=True).wait_for()
                    action("continuousPrompt")
                    tab.get_by_text("Enable continuous review",exact=True).wait_for()
                    action("backup")
                    tab.get_by_text("Verified recovery copy",exact=True).wait_for()
                    action("close")
                if key=="desk":
                    action("inbox","Urgent")
                    action("inbox","Open")
                    get("#queue-search").fill("no-match-000")
                    action("clearQueue")
                    assert get("#queue-search").input_value()==""
                    get("#queue-order").select_option("Newest")
                    action("peek")
                    tab.keyboard.press("/")
                    assert get("#queue-search").evaluate("e=>e===document.activeElement")
                    tab.keyboard.press("ArrowDown")
                    tab.keyboard.press("Enter")
                    get(".case-tabs").wait_for()
                    action("nav","desk")
                    get(".reading").wait_for()
                if key=="chiefchat":
                    fill("message","Who’s on the team?")
                    submit("chief4")
                    get(".mine").first.wait_for()
                if key=="team":
                    action("agent")
                    action("identity")
                    fill("name","Leia")
                    submit("identify")
                    get(".directory").get_by_text("Leia").first.wait_for()
            tab.set_viewport_size(dict(width=390,height=844))
            get(".hamburger").click()
            action("nav","desk")
            get(".hamburger").click()
            action("lock")
            get("[name=password]").wait_for()
            inspect("unlock",True)
            fill("password",pw)
            submit("unlock")
            get(".reading").wait_for()
            assert "Leia" in get(".reading").inner_text()
            action("theme")
            tab.set_viewport_size(dict(width=1366,height=780))
            action("nav","integrations")
            action("feedDetails","app")
            path=Path(get(".feed-path code").inner_text())
            action("close")
            (path/"demo.json").write_text('{"id":"test-desk-1","title":"Report delayed","summary":"Awaiting updated report"}')
            tab.evaluate("lastInteraction=0;pollSources()")
            get(".feed").get_by_text("Watching · 1").first.wait_for()
            action("nav","desk")
            inspect("desk-dark")
            action("nav","integrations")
            action("tryAlert")
            action("testAlert")
            get(".case-plan").wait_for()
            inspect("alert-dark")
            action("caseTab","followups")
            get('[data-act="toggleTask"]').first.wait_for()
            action("toggleTask")
            get(".case-plan").get_by_text("1 open to-do").wait_for()
            action("theme")
            inspect("alert")
            action("nav","integrations")
            action("slack")
            get('[data-form="notifications"]').wait_for()
            action("close")
            action("pager")
            get('[data-form="pager"]').wait_for()
            action("close")
            (path/"watch.json").write_text('{"id":"watch-real","title":"Test worker","summary":"Report late"}')
            action("startWatch")
            assert "Custom app" in get("#panel").inner_text()
            assert "No model requests" in get("#panel").inner_text()
            action("confirmWatch")
            get('[data-act="stopWatch"]').wait_for()
            for _ in range(25):
                tab.wait_for_timeout(500)
                action("syncWatch")
                if get(".monitor h2").inner_text().endswith("Running"): break
            assert get(".monitor h2").inner_text().endswith("Running")
            get(".monitor .watch-row").nth(1).wait_for()
            action("acknowledge")
            get(".monitor .watch-row").nth(1).wait_for(state="detached")
            tab.mouse.move(1,1)
            if os.getenv("SNAPS"):
                tab.screenshot(path=str(Path(os.environ["SNAPS"])/"worker.jpg"),quality=92,full_page=True)
            action("stopWatch")
            get('[data-act="startWatch"]').wait_for()
            tab.wait_for_timeout(3500)
            action("nav","settings")
            action("editAccess")
            assert get('#panel [name=setup]').input_value()=="off"
            action("localAccess")
            assert get('#panel [name=setup]').input_value()=="off"
            assert get('#panel [name=cases]').input_value()=="local"
            get('#panel [name=notes]').uncheck()
            assert get('#panel [name=embeddings]').is_disabled()
            assert get('#permission-impact').is_visible()
            inspect("model-access")
            tab.set_viewport_size(dict(width=390,height=844))
            assert get(".model-routes").evaluate("el=>getComputedStyle(el).display==='block'")
            assert get("#panel").evaluate("el=>el.scrollWidth<=el.clientWidth")
            tab.set_viewport_size(dict(width=1366,height=780))
            submit("modelAccess")
            get('.model-routes').get_by_text("Local Ollama only").first.wait_for()
            action("newMember")
            get('#panel [name=handle]').fill("another.user")
            submit("saveMember")
            get("#invite-code").wait_for()
            action("close")
            second=tab.context.new_page()
            second.goto(url)
            second.locator(".shell").wait_for()
            action("switchDesk")
            action("teamDesk")
            get("form[data-form=memberLogin]").wait_for()
            second.locator("form[data-form=unlock]").wait_for(timeout=5000)
            assert not second.locator(".shell").count()
            assert "Team sign-in is open" in second.locator("body").inner_text()
            second.close()
            assert not errors,errors
            print("Guided setup, four provider paths, case review, chat, rename, inbox, lock, reopen and responsive views passed.")
        except Exception:
            shot("failed")
            print(errors,tab.locator("body").inner_text()[:900])
            raise
        finally:
            browser.close()

@contextmanager
def local_server(folder):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    url=f"http://127.0.0.1:{port}"
    env = dict(os.environ, HUSHCREW_DIR=folder, HUSHCREW_PORT=str(port))
    for key in ISOLATED_KEYS:
        env.pop(key, None)
    server=subprocess.Popen([sys.executable,"start.py","--web"],cwd=ROOT,env=env)
    try:
        for _ in range(120):
            try:
                with urlopen(url+"/api/state",timeout=1):
                    break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError("No local start page")
        yield url
    finally:
        server.terminate()
        server.wait(timeout=10)


def interrupt_worker(folder):
    """Save a real brief, interrupt its peer step three times and enqueue two unrelated records."""
    with patch.dict(os.environ, HUSHCREW_DIR=folder):
        for name in ISOLATED_KEYS:
            os.environ.pop(name, None)
        from hushcrew.core import vault
        from hushcrew.integrations import alerts
        from hushcrew.operations import watch
        from hushcrew.web import app

        key=vault.unlock(PASSWORD, False)
        state=vault.load(key)
        assert state["provider"]=="guided" and not watch.running(state)
        for feed in ("app", "grafana"):
            alerts.connect(state, {"feed":feed, "enabled":True})
        with patch.object(watch, "spawn"):
            watch.control(state, key, {"enabled":True})
        watch.add_queue(state, [("app","one","fictional","Review interrupted","Missing receipt","Normal")])
        original=app.case_action

        async def interrupt_peer(state, key, action, data):
            if action=="peer":
                raise TimeoutError("Simulated interruption")
            return await original(state, key, action, data)

        with patch.object(app, "case_action", side_effect=interrupt_peer):
            for attempt in range(3):
                assert asyncio.run(watch.dispatch(state, key, time.time()+attempt*300))
                state=vault.load(key)
        case=state["cases"][0]
        assert case["watchJob"]["held"] and case["watchJob"]["attempts"]==3
        assert len(case["work"])==1 and not case["opinions"]
        watch.add_queue(state, [(feed,feed+"-queued","fixture","Private queued title","Queue detail","Low")
                                for feed in ("app","grafana")])
        watch.control(state, key, {"enabled":False})
        vault.save(state, key)
        return f"SEC-{case['number']:03}"


def fits(tab, selector):
    for width in (1366,390,320):
        tab.set_viewport_size({"width":width,"height":800})
        assert tab.evaluate("document.documentElement.scrollWidth<=innerWidth"), (selector,width)
        assert tab.locator(selector).evaluate("el=>el.scrollWidth<=el.clientWidth"), (selector,width)


def exercise_hold(url, number):
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.environ.get("CHROME"),args=["--no-sandbox"])
        try:
            tab=browser.new_page(viewport={"width":1366,"height":800},reduced_motion="reduce")
            tab.set_default_timeout(8000)
            errors, attempts=[], []
            tab.on("pageerror",lambda e:errors.append(str(e)))
            tab.on("request",lambda r:attempts.append(r.method) if r.url==url+"/api/teamReview" else None)
            tab.goto(url)
            tab.locator("[name=password]").fill(PASSWORD)
            tab.locator('[data-form=unlock] [type=submit]').click()
            tab.get_by_role("button",name="Review held · "+number).click()
            status=tab.get_by_role("region",name="Review status")
            assert "3 of 3 attempts used" in status.inner_text()
            assert "Verification blocked" in tab.locator(".review-checks").inner_text()
            assert tab.locator(".draft").count()==1
            fits(tab, '[aria-label="Review status"]')
            resume=tab.get_by_role("button",name="Review and resume")
            resume.click()
            dialog=tab.get_by_role("dialog",name="Resume team review?")
            assert number in dialog.inner_text() and "No model requests" in dialog.inner_text()
            fits(tab, "#panel")
            dialog.get_by_role("button",name="Resume this review").click()
            assert dialog.get_by_role("checkbox").evaluate("el=>!el.validity.valid")
            tab.keyboard.press("Escape")
            dialog.wait_for(state="hidden")
            assert not attempts
            resume.click()
            dialog.get_by_role("checkbox").check()
            dialog.get_by_role("button",name="Resume this review").click()
            tab.get_by_text("Chief’s handoff",exact=True).wait_for()
            assert not status.count() and attempts==["POST"] and not errors, (attempts,errors)
            assert tab.locator(".draft").count()==1 and tab.locator(".second").count()==2
            assert "Brief needs your grade" in tab.locator(".review-checks").inner_text()
            tab.set_viewport_size({"width":1366,"height":800})
            tab.locator('.side [data-id="settings"]').click()
            tab.locator('[data-act=backup]').click()
            tab.get_by_role("heading",name="Verified recovery copy").wait_for()
            print("PASS worker hold, cancelled resume, single saved brief and human grading required")
            return Path(tab.locator(".recovery-path").inner_text())
        finally:
            browser.close()


def exercise_restore(url):
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME"), args=["--no-sandbox"])
        try:
            tab = browser.new_page(viewport={"width":390, "height":844}, reduced_motion="reduce")
            tab.set_default_timeout(8000)
            errors, confirmations=[], []
            tab.on("pageerror", lambda e: errors.append(str(e)))
            def decide(dialog):
                confirmations.append(dialog.message)
                if len(confirmations)>=2 and confirmations[-1]==confirmations[-2]:
                    dialog.accept()
                elif "restored permission review" in dialog.message or "pending records match" in dialog.message:
                    dialog.dismiss()
                else:
                    dialog.accept()
            tab.on("dialog", decide)
            tab.goto(url)
            tab.get_by_role("heading", name="Restore workspace").wait_for()
            for name in ("password", "again"):
                tab.locator(f'[name="{name}"]').fill(PASSWORD)
            tab.locator('[data-form="unlock"] [type=submit]').click()
            form = tab.locator('[data-form="reconcileRecovery"]')
            form.wait_for()
            assert "SEC-001" in form.inner_text() and "2 queued for separate approval" in form.inner_text()
            assert not tab.locator("[data-act=newReview],[data-act=newMember],[data-form=authorizeQueue]").count()
            assert "Private queued title" not in tab.locator("body").inner_text()
            stamp=form.get_attribute("data-stamp")
            tab.reload()
            form.wait_for()
            fits(tab, "#restored-access")
            form.get_by_role("button",name="SEC-001").press("Enter")
            tab.get_by_role("button",name="Restrict sharing").click()
            share=tab.locator('[data-form=restrictSharing]')
            assert share.locator("option").count()==1 and "SEC-001" in share.inner_text()
            share.get_by_role("checkbox").check()
            share.locator("[type=submit]").click()
            tab.get_by_text("Owner only · Sharing and export unavailable",exact=True).wait_for()
            assert not tab.locator('[data-act=export],[data-act=teamReview],[data-act=resolve]').count()
            tab.get_by_role("button",name="Tighten protection").click()
            protect=tab.locator('[data-form=protectCase]')
            protect.get_by_role("checkbox").check()
            protect.locator("[type=submit]").click()
            tab.get_by_text("Local protection",exact=True).wait_for()
            tab.get_by_role("button",name="Return to access review").click()
            assert tab.locator("#restored-access h2").evaluate("el=>el===document.activeElement")
            assert stamp!=form.get_attribute("data-stamp")
            row=form.locator("li").filter(has_text="SEC-001")
            assert "Local" in row.inner_text() and "Owner only" in row.inner_text()
            form.locator('[type=submit]').click()
            assert form.locator('[name=confirmed]').evaluate("el=>!el.validity.valid")
            form.locator('[name=confirmed]').check()
            form.locator('[type=submit]').click()
            tab.get_by_text("Cancelled. No change was made.",exact=True).wait_for()
            assert form.is_visible() and form.get_attribute("data-stamp")[:16] in confirmations[-1]
            form.locator('[type=submit]').click()
            form.wait_for(state="detached")
            tab.get_by_text("Owner checked access", exact=False).wait_for()
            tab.get_by_text("Cloud connections are paused", exact=False).wait_for()
            tab.locator('.content [data-act=change]').click()
            tab.locator('[data-act=choose][data-id=api]').click()
            assert not tab.locator("[name=apiKey]").count()
            tab.locator('#panel [data-act=openSetting]').click()
            assert tab.locator("#budget h2").evaluate("el=>el===document.activeElement")
            assert not tab.locator("[data-form=authorizeQueue]").count()
            tab.get_by_role("button",name="Check integrations").click()
            tab.locator('[data-act=feedDetails][data-id=app]').click()
            tab.locator('[data-act=toggleFeed]').click()
            tab.locator(".feed-watch .secondary").wait_for()
            assert "Stopped" in tab.locator(".monitor h2").inner_text()
            tab.locator(".monitor [data-act=openSetting]").click()
            queue=tab.locator("[data-form=authorizeQueue]")
            assert "1 of 2 match" in queue.inner_text() and "Custom app · 1" in queue.inner_text()
            assert "Private queued title" not in queue.inner_text()
            fits(tab, "[data-form=authorizeQueue]")
            queue.get_by_role("checkbox").check()
            queue.locator("[type=submit]").click()
            tab.get_by_text("Cancelled. No change was made.",exact=True).wait_for()
            assert "1 of 2 pending records match" in confirmations[-1] and "Custom app · 1" in confirmations[-1]
            assert queue.is_visible() and "Private queued title" not in confirmations[-1]
            queue.locator("[type=submit]").click()
            queue.wait_for(state="detached")
            assert "1 queued record needs approval" in tab.locator(".queue-consent").inner_text()
            tab.reload()
            tab.locator(".monitor").wait_for()
            monitor=tab.locator(".monitor").inner_text()
            assert "Stopped" in monitor and "2 queued" in monitor and "1 queued record needs approval" in monitor
            print("PASS responsive restore, access restrictions, separate cloud hold and scoped queue approval")
            # A new owner login replaces the existing session even outside the tab's BroadcastChannel.
            tab.locator(".reading [data-act=case]").click()
            tab.locator(".case-tabs").wait_for()
            other=browser.new_page()
            other.goto(url)
            other.locator("[name=password]").fill(PASSWORD)
            other.locator('[data-form=unlock] [type=submit]').click()
            other.locator(".shell").wait_for()
            tab.bring_to_front()
            tab.evaluate('document.dispatchEvent(new Event("visibilitychange"))')
            tab.locator("[data-form=unlock]").wait_for()
            assert not tab.locator(".case-tabs,.shell,#panel[open]").count()
            assert not errors, errors
            print("PASS replaced owner session hides the previous case on return")
        finally:
            browser.close()


if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder, tempfile.TemporaryDirectory() as restored:
        with local_server(folder) as url:
            exercise(url)
        number=interrupt_worker(folder)
        with local_server(folder) as url:
            backup=exercise_hold(url, number)
        assert backup.parent==Path(folder)/"recovery"
        (Path(restored)/"restore.hcrew").write_bytes(backup.read_bytes())
        with local_server(restored) as url:
            exercise_restore(url)

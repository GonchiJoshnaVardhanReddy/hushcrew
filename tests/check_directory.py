"""End-to-end checks against disposable private, East, West and independent servers."""
from contextlib import ExitStack
import owner_client
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx
from playwright.sync_api import sync_playwright


ROOT = Path(__file__).resolve().parents[1]
STAFF = {"handle": "sam.lee", "password": "disposable member passphrase"}


def stop(process):
    process.terminate()
    process.wait(timeout=15)


def start(stack, folder, branch):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    env = dict(os.environ, HUSHCREW_DIR=folder)
    for name in ("HUSHCREW_BRANCH", "HUSHCREW_DEPARTMENT"):
        env.pop(name, None)
    if branch:
        env.update(HUSHCREW_BRANCH=branch, HUSHCREW_DEPARTMENT="soc")
    server = subprocess.Popen([sys.executable, "start.py", "--web", "--port", str(port)],
                              cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    stack.callback(stop, server)
    headers = {"Origin": url, "X-Hushcrew": "1"}

    def client():
        return stack.enter_context(httpx.Client(base_url=url, headers=headers, trust_env=False, timeout=12))

    owner = client()
    for _ in range(180):
        try:
            if owner.get("/api/state").is_success:
                break
        except httpx.ConnectError:
            time.sleep(.1)
    else:
        raise RuntimeError("Web service did not start")

    def send(action, **data):
        rev = owner.get("/api/state").json().get("rev")
        response = owner_client.submit(owner, action, dict(rev=rev, **data))
        assert response.is_success, (action, response.status_code)
        return response.json()

    send("unlock", password="temporary owner only", create=True)
    send("provider", provider="guided")
    send("profile", name="Admin", job="SOC", company="Sample", business="Research", focus="Intake")
    send("guide", step=-1)
    if not branch:
        return owner
    case = send("create", title=branch+" confidential", group="Access review", priority="High",
                source="Local", owner="Owner", notes=branch+" private record", auto=False)["case"]
    invitation = send("inviteMember", handle=STAFF["handle"], role="reviewer", target=case)
    return owner, client(), invitation["invite"]


def settings(browser, client):
    tab = browser.new_page(viewport={"width": 390, "height": 844}, reduced_motion="reduce")
    tab.set_default_timeout(6500)
    tab.on("dialog",lambda dialog:dialog.accept())
    address = str(client.base_url)
    tab.context.add_cookies([dict(name=k, value=v, url=address) for k,v in client.cookies.items()])
    tab.goto(address)
    tab.locator(".shell").wait_for()
    tab.locator('[data-act="nav"][data-id="settings"]').first.evaluate("el=>el.click()")
    tab.locator(".employees").first.wait_for()
    return tab


def action(tab, key):
    tab.locator(f'[data-act="{key}"]').first.click()


def check_sharing(browser, east, west, independent):
    sender = settings(browser, east)
    sender.locator('[data-act="nav"][data-id="cases"]').first.evaluate("el=>el.click()")
    action(sender, "case")
    action(sender, "publishCheck")
    form = sender.locator('form[data-form="shareChecklist"]')
    assert "east confidential" not in form.inner_text()
    form.locator('[name="destination"]').fill("west/soc")
    form.locator('[type="checkbox"]').check()
    form.locator('[type="submit"]').click()
    ticket = sender.locator("#check-code").input_value()
    assert "confidential" not in ticket
    action(sender, "close")
    receiver = settings(browser, west)
    action(receiver, "openCheck")
    form = receiver.locator('form[data-form="inspectChecklist"]')
    form.locator('[name="code"]').fill(ticket)
    form.locator('[type="submit"]').click()
    receiver.get_by_text("Match the access request to a dated approval and expiry", exact=True).wait_for()
    assert "east confidential" not in receiver.content()
    assert receiver.evaluate("document.documentElement.scrollWidth<=innerWidth")
    def refused(owner):
        rev = owner.get("/api/state").json()["rev"]
        assert owner.post("/api/inspectChecklist", json=dict(code=ticket, rev=rev)).status_code == 400
    refused(independent)
    sender.locator('[data-act="nav"][data-id="settings"]').first.evaluate("el=>el.click()")
    action(sender, "revokeChecklist")
    sender.locator('[data-act="revokeChecklist"]').wait_for(state="detached")
    refused(west)
    sender.close()
    receiver.close()


def run():
    with ExitStack() as stack:
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        main = start(stack, folder, None)
        east = start(stack, folder, "east")
        west = start(stack, folder, "west")
        other = start(stack, folder, "independent")
        p = stack.enter_context(sync_playwright())
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME"), args=["--no-sandbox"])
        stack.callback(browser.close)
        check_sharing(browser, east[0], west[0], other[0])
        central = settings(browser, main)
        for ix, (owner, _, _) in enumerate([east, west]):
            tab = settings(browser, owner)
            action(tab, "linkAccount")
            action(tab, "requestLink")
            ticket = tab.locator("#branch-request").input_value()
            assert "confidential" not in ticket
            tab.close()
            action(central, "newLink")
            form = central.locator('form[data-form="approveLink"]')
            form.locator('[name="linkRequest"]').fill(ticket)
            assert STAFF["handle"] in form.locator("#link-preview").inner_text()
            if ix:
                form.locator('[name="id"]').select_option(index=1)
            else:
                form.locator('[name="name"]').fill("Sam L")
            form.locator('input[type="checkbox"]').check()
            form.locator('[type="submit"]').click()
            form.wait_for(state="detached")
        assert central.evaluate("document.documentElement.scrollWidth<=innerWidth")
        assert central.locator('[data-act="revokeLinks"]').count() == 1
        assert "confidential" not in main.get("/api/state").text
        assert "Sam L" not in east[0].get("/api/state").text
        for (_, employee, code), branch in [(east, "east"), (other, "independent")]:
            response = employee.post("/api/memberEnroll", json=dict(STAFF, invite=code))
            assert response.is_success and branch+" confidential" in response.text
        action(central, "revokeLinks")
        action(central, "revokePerson")
        central.locator('[data-act="revokeLinks"]').wait_for(state="detached")
        assert east[1].post("/api/memberSync", json={}).status_code == 401
        assert east[1].get("/api/state").json()["locked"]
        assert west[1].post("/api/memberEnroll", json=dict(STAFF, invite=west[2])).status_code == 400
        assert other[1].get("/api/state").json()["member"]["task"]["title"] == "independent confidential"
        local = settings(browser, other[0])
        action(local, "sharingDialog")
        policy = local.locator('form[data-form="restrictSharing"]')
        policy.locator('input[type="checkbox"]').check()
        policy.locator('[type="submit"]').click()
        policy.wait_for(state="detached")
        assert local.locator('[data-act="newReview"]').count() == 0
        assert other[1].get("/api/state").json()["member"]["task"] is None
        local.locator('[data-act="nav"][data-id="cases"]').first.evaluate("el=>el.click()")
        action(local, "case")
        action(local, "tighten")
        form = local.locator('form[data-form="protectCase"]')
        form.locator('[name="protection"]').select_option("Sealed")
        form.locator('[type="checkbox"]').check()
        form.locator('[type="submit"]').click()
        local.get_by_text("Sealed protection", exact=True).wait_for()
        assert local.locator('[data-act="export"]').count() == 0
        print("PASS named checklist sharing and revocation, sealed evidence")
        print("PASS four local servers, mobile directory, active and unclaimed links revoked, independent login retained")


if __name__ == "__main__":
    run()

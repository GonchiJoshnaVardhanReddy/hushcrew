"""Single-owner desktop engine. All dashboard traffic stays on the parent's pipes."""
import asyncio
import json
import secrets
import sys
import time
import webbrowser
from urllib.parse import urlsplit, parse_qsl
from hushcrew.core.workspace import workspace_lock


def send(**message):
    sys.stdout.buffer.write((json.dumps(message,ensure_ascii=True,separators=(",",":"))+"\n").encode("ascii"))
    sys.stdout.buffer.flush()


class Consent:
    """Open a temporary local callback only when the owner starts plan sign-in."""
    def __init__(self, api):
        self.api=api
        self.listener=None
        self.deadline=None

    async def close(self):
        if self.deadline:
            self.deadline.cancel()
            self.deadline=None
        if self.listener:
            self.listener.close()
            await self.listener.wait_closed()
            self.listener=None
        self.api.pending.clear()

    async def begin(self):
        await self.close()
        self.listener=await asyncio.start_server(self.receive,"127.0.0.1",self.api.PORT,limit=16384)
        self.deadline=asyncio.get_running_loop().call_later(420,lambda: asyncio.create_task(self.close()))

    async def receive(self,reader,writer):
        api=self.api
        status="400 Bad Request"
        text="This sign-in is no longer active."
        try:
            head=await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"),4)
            lines=head.decode("ascii").split("\r\n")
            verb,target,_=lines[0].split()
            host=next((l.partition(":")[2].strip() for l in lines[1:] if l.lower().startswith("host:")),"")
            parts=urlsplit(target)
            params=dict(parse_qsl(parts.query,max_num_fields=24))
            if verb=="GET" and parts.path=="/auth/callback" and host==api.HOST:
                async with api.gate:
                    if (api.pending and api.session.get("until",0)>time.monotonic()
                            and secrets.compare_digest(api.pending["state"],params.get("state",""))):
                        result=await api.finish_connection(api.session["key"],params)
                        ok=result.headers.get("location","").endswith("=ok")
                        text=("Connected." if ok else "Could not connect.")+" Return to hushcrew by rahasec."
                        status="200 OK"
                        await self.close()
                        send(consent=ok)
        except (ValueError,TimeoutError,asyncio.IncompleteReadError,asyncio.LimitOverrunError,TypeError):
            pass
        finally:
            writer.write(("HTTP/1.1 "+status+"\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\nReferrer-Policy: no-referrer\r\nConnection: close\r\n\r\n"+text).encode())
            writer.close()


async def main():
    import httpx
    from hushcrew.web import app as api
    consent=Consent(api)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=api.app), base_url=api.BASE,
                                headers={"Origin":api.BASE,"X-Hushcrew":"1"}, trust_env=False) as client:
        async def progress():
            previous={}
            while True:
                stage=dict(api.runtime.live)
                if stage!=previous:
                    send(stage=stage)
                    previous=stage
                await asyncio.sleep(.18)
        watch=asyncio.create_task(progress())
        try:
            while True:
                raw=await asyncio.to_thread(sys.stdin.buffer.readline)
                if not raw: break
                try:
                    req=json.loads(raw)
                    action=req["action"]
                    if action=="quit": break
                    if not action.isascii() or not action.isalpha(): raise ValueError()
                    if action=="connect": await consent.begin()
                    if action in ("lock","unlock","disconnect"): await consent.close()
                    if action=="state":
                        response=await client.get("/api/state")
                    else:
                        headers={"X-Hushcrew-Approval":req["approval"]} if req.get("approval") else {}
                        response=await client.post("/api/"+action,json=req.get("data",{}),headers=headers)
                    result=response.json()
                    if action=="connect":
                        url=result.pop("url",None)
                        if not url or not await asyncio.to_thread(webbrowser.open,url):
                            await consent.close()
                            result.setdefault("error","Couldn’t open the consent page. Check your default browser.")
                    if response.status_code==401: await consent.close()
                    if "error" in result:
                        result["state"]=(await client.get("/api/state")).json()
                    send(result=result)
                except OSError:
                    send(result={"error":"A required resource is in use. Close other copies and retry."})
                except Exception:
                    send(result={"error":"Couldn’t complete this step. Refresh the workspace and try again."})
        finally:
            watch.cancel()
            await consent.close()
            api.session.clear()


def cli():
    try:
        with workspace_lock():
            asyncio.run(main())
    except SystemExit as exc:
        send(fatal=str(exc))
    except Exception:
        send(fatal="The local engine could not start. Check your installation and workspace permissions.")

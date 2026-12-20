"""Cross-platform storage selection and no-listener checks."""
import json, os, socket, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

from hushcrew.core.workspace import workspace_dir
from hushcrew.core import vault

class DesktopTests(unittest.TestCase):
    def test_default_existing_and_explicit_locations(self):
        with tempfile.TemporaryDirectory() as root,patch.dict(os.environ):
            os.environ.pop("WARDLINE_DIR",None)
            os.environ.pop("HUSHCREW_DIR",None)
            home=Path(root)
            with patch.object(Path,"home",return_value=home):
                self.assertEqual(workspace_dir(),home/".hushcrew")
                old=home/".wardline"
                old.mkdir()
                (old/"workspace.sqlite").touch()
                self.assertEqual(workspace_dir(),old)
                new=home/".hushcrew"
                new.mkdir()
                (new/"workspace.sqlite").touch()
                self.assertEqual(workspace_dir(),new)
                os.environ["WARDLINE_DIR"]=str(old)
                self.assertEqual(workspace_dir(),old)
                os.environ["HUSHCREW_DIR"]=str(home/"custom")
                self.assertEqual(workspace_dir(),home/"custom")
        self.assertEqual(vault.CONTEXT,b"wardline-local-v1")

    def test_desktop_pipe_sealed_export_and_approval(self):
        with tempfile.TemporaryDirectory() as root:
            env = dict(os.environ, HUSHCREW_DIR=root)
            worker = Path(__file__).resolve().parents[1]/"engine.py"
            with subprocess.Popen([sys.executable,"-E","-s","-B",worker], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, text=True, env=env) as proc:
                def send(action, data, **extra):
                    proc.stdin.write(json.dumps(dict(action=action,data=data,**extra))+"\n")
                    proc.stdin.flush()
                    while True:
                        message=json.loads(proc.stdout.readline())
                        if "result" in message:
                            return message["result"]
                try:
                    s=send("unlock",dict(create=True,password="disposable local passphrase"))["state"]
                    s=send("provider",dict(provider="guided",rev=s["rev"]))["state"]
                    s=send("profile",dict(name="Sam",company="Example",job="SOC",business="Test",
                                          focus="Approvals",rev=s["rev"]))["state"]
                    response=send("create",dict(title="Evidence",group="Access review",notes="Example",
                                  priority="Normal",owner="Sam",source="Register",auto=False,rev=s["rev"]))
                    cid,rev=response["case"],response["state"]["rev"]
                    self.assertIn("record",send("exportCase",dict(id=cid,version=0,rev=rev)))
                    rev=send("state",{})["rev"]
                    payload=dict(id=cid,rev=rev,protection="Sealed")
                    preview=send("protectCase",payload)
                    s=send("protectCase",payload,approval=preview["approval"])["state"]
                    self.assertEqual(s["cases"][0]["protection"],"Sealed")
                    self.assertIn("error",send("exportCase",dict(id=cid,version=0,rev=s["rev"])))
                finally:
                    proc.stdin.close()
                    proc.wait(timeout=15)

    def test_worker_ignores_occupied_dashboard_port(self):
        with tempfile.TemporaryDirectory() as root,socket.socket() as reserved:
            reserved.bind(("127.0.0.1",0))
            reserved.listen(1)
            env=dict(os.environ,HUSHCREW_DIR=root,HUSHCREW_PORT=str(reserved.getsockname()[1]))
            req=[{"action":"state"},{"action":"unlock","data":{"create":True,"password":"only a test phrase"}},
                 {"action":"lock"},{"action":"state"},{"action":"quit"}]
            worker=Path(__file__).resolve().parents[1]/"engine.py"
            reply=subprocess.run([sys.executable,"-E","-s","-B",worker],capture_output=True,text=True,
                                 input="".join(json.dumps(v)+"\n" for v in req),env=env,timeout=25,check=True)
            rows=[json.loads(line)["result"] for line in reply.stdout.splitlines()]
            self.assertEqual(rows[0],dict(locked=True,exists=False))
            self.assertIn("agents",rows[1]["state"])
            self.assertNotIn("private",rows[1]["state"])
            self.assertNotIn("only a test phrase",reply.stdout)
            self.assertEqual(rows[-1],dict(locked=True,exists=True))

if __name__=="__main__":unittest.main()

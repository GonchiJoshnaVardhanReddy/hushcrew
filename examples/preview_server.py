"""Serve the sample alone. The real app and its data are never exposed here."""
from argparse import ArgumentParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess
import sys

root=Path(__file__).resolve().parents[1]

class Sample(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        if self.path=="/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if self.path.split("?")[0] not in ("/","/index.html"):
            return self.send_error(404)
        content=(root/"docs/hushcrew-Preview.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type","text/html; charset=utf-8")
        self.send_header("Content-Length",str(len(content)))
        self.send_header("Cache-Control","no-store")
        self.end_headers()
        if self.command=="GET":
            self.wfile.write(content)

if __name__=="__main__":
    args=ArgumentParser()
    args.add_argument("--host",default="127.0.0.1")
    args.add_argument("--port",type=int,default=4173)
    args.add_argument("--strictPort",action="store_true")
    opts=args.parse_args()
    subprocess.run([sys.executable,root/"examples/build_playground.py"],check=True)
    ThreadingHTTPServer((opts.host,opts.port),Sample).serve_forever()

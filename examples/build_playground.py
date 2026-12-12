"""Generate a self-contained interactive sample with a local-only adapter."""
from pathlib import Path
import base64,json,re
app=Path(__file__).resolve().parents[1]
static=app/"static"
source=lambda path:(static/path).read_text(encoding="utf-8")
files=re.findall(r'src="/assets/([a-z]+.js)"',source("index.html"))
css="\n".join(source(path) for path in re.findall(r'href="/assets/([a-z]+.css)"',source("index.html")))
css=re.sub(r'Inter_\w+\.ttf',lambda m:"data:font/ttf;base64,"+base64.b64encode((static/m.group(0)).read_bytes()).decode(),css)
css+="""
.trybar{padding:9px 3vw;display:flex;flex-wrap:wrap;align-items:center;gap:9px;background:#d6ff88;color:#101736;font-weight:700;font-size:12px}
.trybar span{flex:1;min-width:210px}.trybar button{padding:6px 11px;font-size:12px;background:#152044;color:white}
.trybar button:hover{background:#4139ac}.entry{min-height:calc(100dvh - 50px)}
"""
appjs=source('app.js').split('\nrun(async()=>{')[0]
appjs=appjs[:appjs.index('async function post(')]+appjs[appjs.index('function reset()'):]
appjs=appjs.replace('  const c=state.cases?currentCase():null;', '''  if(["change","choose","lock","models","addServer","oauth","switch-setup","attach","browse","limits"].includes(action))localOnly();
  const c=state.cases?currentCase():null;''')
appjs=appjs.replace("Local workspace","Example workspace")
modules=[source(f) for f in files if f not in ("app.js","drawing.js")]
modules=[s.split("function watchJob(action)")[0] for s in modules]
modules.append('function paint(){drawCrew(tick);}')
modules.append(appjs)
modules.append("const fixture="+(app/"tests/sample.json").read_text().replace("<","\\u003c")+";")
modules.append((app/"examples/playground.js").read_text())
script="\n".join(modules)
assert "</script" not in script and 'fetch(' not in script
html="""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; font-src data:; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>hushcrew by rahasec · Interactive playground</title><style>"""+css+"""</style></head><body>
<div class="trybar"><span>OFFLINE DEMO &nbsp; / &nbsp; Use fictional answers. Simulated work resets on reload.</span>
<button id="jump">Use sample workspace</button><button id="restart">Start over</button></div>
<main id="root"></main><dialog id="panel"></dialog><div id="toast" role="status" hidden></div>
<script>"""+script+"</script><!-- "+source("OFL.txt")+"\n"+source("Lucide-LICENSE.txt")+" --></body></html>"
target=app/"docs"/"hushcrew-05-Playground.html"
target.parent.mkdir(exist_ok=True)
target.write_text(html,encoding="utf-8")
print("Built",target.name)


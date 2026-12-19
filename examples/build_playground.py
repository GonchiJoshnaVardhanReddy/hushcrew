"""Generate a self-contained interactive sample with a local-only adapter."""
from pathlib import Path
import base64,re
app=Path(__file__).resolve().parents[1]
static=app/"static"
source=lambda path:(static/path).read_text(encoding="utf-8")
files=re.findall(r'src="/assets/([a-z]+.js)"',source("index.html"))
css="\n".join(source(path) for path in re.findall(r'href="/assets/([a-z]+.css)"',source("index.html")) if path != "members.css")
css=re.sub(r'Inter_\w+\.ttf',lambda m:"data:font/ttf;base64,"+base64.b64encode((static/m.group(0)).read_bytes()).decode(),css)
def data(path,mime):
    return "data:"+mime+";base64,"+base64.b64encode((static/path).read_bytes()).decode()

css=css.replace("url(folds.jpg)","url("+data("folds.jpg","image/jpeg")+")")
css+="""
.trybar{padding:9px 3vw;display:flex;flex-wrap:wrap;align-items:center;gap:9px;background:#eef2ff;color:#101633;font-weight:400;font-size:12px}
@media(min-width:951px){.trybar{position:sticky;top:0;z-index:4;height:50px}.shell .side{height:calc(100dvh - 50px);top:50px}.body header{top:50px}}
.trybar span{flex:1;min-width:155px}.trybar button{padding:6px 11px;font-size:12px;color:#2645cc}
.trybar button:hover{background:#dfe6ff}.entry{min-height:calc(100svh - 50px)}
"""
appjs=source('app.js').split('\nrun(async()=>{')[0]
appjs=appjs[:appjs.index('async function post(')]+appjs[appjs.index('function reset()'):]
appjs=appjs.replace('  const c=state.cases?currentCase():null;', '''  if(["continuousPrompt","backup","change","models","addServer","oauth","attach","browse","limits"].includes(action))localOnly();
  const c=state.cases?currentCase():null;''')
# Case-review codes require the real local server. Exclude that workflow entirely.
appjs=appjs[:appjs.index("function accessCard()")]+appjs[appjs.index("function settings()"):]
appjs=appjs.replace("${accessCard()}${modelAccessCard()}", "")
appjs=appjs[:appjs.index('    case "editAccess":')]+appjs[appjs.index('    case "jump":'):]
appjs=appjs[:appjs.index('    case "modelAccess":')]+appjs[appjs.index('    case "provider":'):]
# The offline preview never requests a password, key or subscription.
appjs=appjs[:appjs.index("function login()")]+appjs[appjs.index("function connections()"):]
appjs=appjs[:appjs.index("function providerFields()")]+appjs[appjs.index("function briefFields("):]
appjs=appjs.replace('case "lock": await post("lock"); reset(); render(); break;', 'case "sampleInbox":sampleStart(false);break;case "sampleSetup":sampleStart(true);break;case "lock":sampleLanding();break;')

for hook in ('  if(await employeeClick(action,id))return;', '  if(await employeeSubmit(form,action,data))return;',
             '  else if(state.member) root.innerHTML=employeeWorkspace(state.member);',
             '  if(el.name==="assignment")describeAssignment();'):
    appjs=appjs.replace(hook+"\n", "")
modules=[source(f) for f in files if f not in ("app.js","drawing.js","members.js")]
modules=[s.split("function watchJob(action)")[0] for s in modules]
modules.append('function paint(){drawCrew(tick);}')
modules.append('function modelEnabled(){return false;}')
modules.append(appjs)
modules.append("const fixture="+(app/"tests/sample.json").read_text().replace("<","\\u003c")+";")
modules.append((app/"examples/playground.js").read_text())
script="\n".join(modules)
for name in ("hushcrew.png","lora-welcome.png"):
    script=script.replace("/assets/"+name,data(name,"image/png"))
assert "</script" not in script and 'fetch(' not in script
html="""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; script-src 'unsafe-inline'; connect-src 'none'; form-action 'none'; base-uri 'none'">
<title>hushcrew by rahasec · Interactive playground</title><style>"""+css+"""</style></head><body>
<div class="trybar"><span>Offline preview · Sample data resets on reload.</span>
<button id="jump">Sample inbox</button><button id="restart">Start over</button></div>
<main id="root"></main><dialog id="panel"></dialog><div id="toast" role="status" hidden></div>
<script>"""+script+"</script><!-- "+source("OFL.txt")+"\n"+source("Lucide-LICENSE.txt")+" --></body></html>"
target=app/"docs"/"hushcrew-Preview.html"
target.parent.mkdir(exist_ok=True)
target.write_text("\n".join(line.rstrip() for line in html.split("\n")),encoding="utf-8")
print("Built",target.name)


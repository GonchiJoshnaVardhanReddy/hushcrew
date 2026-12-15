"""Native workspace views. All changes go through the existing revisioned commands."""
from datetime import date
import json
from widgets import (
    W, Qt, Form, Sprite, ICE, INK, LIME, MUTED, ROLES, ROOT, SUITS,
    avatar, box, button, edit, label, put, row, select, sep, show_text,
    small, tag, title,
)
from progression import progress,LEVELS

CLOSED={"Verified","Risk accepted"}
PROVIDERS={"guided":"Guided mode","plan":"ChatGPT plan","ollama":"Ollama","api":"OpenAI API"}
VOICES=["Calm","Direct","Coach","Analytical"]
def short(text,count=45):
    line=" ".join(str(text).split())
    return line if len(line)<=count else line[:count-1]+"…"
def find(rows,key):
    return next(r for r in rows if r["id"]==key)
def ref(c):
    return "SEC-%03d"%c["number"]
def badge(parent,status):
    green=("#156344","#e6f6ee")
    amber=("#875000","#fff2df")
    style={"Review":amber,"Ready":green,"Verified":green,"Urgent":("#982436","#ffeaed"),
           "High":amber,"Complete":green,"Assigned":("#2a478b","#ebf0ff")}
    return tag(parent,status,*style.get(status,("#3b4665","#f1f3fb")))

class Pages:
    def chief(self):
        return next(a for a in self.s["agents"] if a["active"] and a["role"]=="chief")
    def agent_name(self,key):
        return next((a["name"] for a in self.s["agents"] if a["id"]==key),"Previous agent")
    def role(self,key):
        return self.s["roles"][key][0]
    def ask_form(self,head,fields,action,tip="",accept="Save",extra=None,done=None,build=None):
        dialog=Form(self,head,fields,accept,tip)
        values=dialog.collect()
        dialog.deleteLater()
        if values is None:return
        if build: values=build(values)
        if extra:values.update(extra)
        if callable(action):action(values)
        else:self.send(action,values,done)
    def confirm(self,text,action,data,done=None):
        if W.QMessageBox.question(self,"hushcrew",text)==W.QMessageBox.Yes:
            self.send(action,data,done)
    def overview(self,b):
        s=self.s
        cases=[c for c in s["cases"] if c["state"] not in CLOSED]
        team=[a for a in s["agents"] if a["active"]]
        chief=self.chief()
        waiting=[c for c in cases if c["state"]=="Review" or any(not a["grade"] for a in c.get("opinions",[]))]
        urgent=[c for c in cases if c["priority"]=="Urgent"]
        top=row(b,gap=10)
        heading=box(top,gap=6,stretch=1)
        label(heading,"Inbox",29,INK,True)
        button(top,"Chat with "+short(chief["name"],13),lambda:self.go("chat"),"")
        button(top,"Delegate",lambda:self.new_case(True),"")
        self.monitor(b)
        if "attention" in s["installed"]:
            issues=[ref(c)+"  ·  "+short(c["title"]) for c in urgent]
            issues+=["Run paused  ·  "+r["kind"] for r in s["runs"] if r["status"] in ("Interrupted","Failed")]
            issues+=[ref(c)+"  ·  Risk acceptance expired" for c in s["cases"] if c["state"]=="Risk accepted"
                     and c.get("signoffs") and c["signoffs"][-1]["detail"]<=date.today().isoformat()]
            if issues:
                strip=box(b,"guide",13)
                title(strip,"Needs attention")
                small(strip,"\n".join(issues[:3]))
        tabs=row(b,gap=12)
        tools=row(b,gap=9)
        search=edit(tools,hint="Search cases, owners or agents")
        search.setAccessibleName("Search this queue")
        search.setClearButtonEnabled(True)
        tools.setStretch(0,1)
        order=W.QComboBox()
        order.setAccessibleName("Sort cases")
        order.addItems(["Priority","Newest","Oldest"])
        tools.addWidget(order)
        button(tools,"All cases  →",lambda:self.go("cases"),"link")
        queue=box(b,"card",12,gap=0)
        cols=row(queue,pad=(9,3,10,10),gap=12)
        for text,w in [("Priority",62),("ID",74),("Case",0),("Status",114),("Assigned to",138),("",26)]:
            col=label(cols,text,12,MUTED,False,False,0 if w else 1)
            if w:col.setFixedWidth(w)
        sep(queue)
        blank=box(queue,pad=16,gap=8)
        message=title(blank,"")
        hint=small(blank,"")
        if not s["cases"]:
            f=row(blank)
            button(f,"Create first case",self.new_case,"primary")
            f.addStretch()
        rows=[]
        for c in cases:
            pane=box(queue,gap=0)
            line=row(pane,style="issue",pad=(9,7,10,7),gap=12)
            color={"Urgent":"#ab2637","High":"#945500","Normal":ICE,"Low":MUTED}[c["priority"]]
            label(line,c["priority"],12,color,True).setFixedWidth(62)
            label(line,ref(c),12,MUTED).setFixedWidth(74)
            name=label(line,short(c["title"],69),14,INK,True,True,1)
            name.setToolTip(c["title"])
            status=row(line)
            status.parentWidget().setFixedWidth(114)
            badge(status,c["state"])
            status.addStretch()
            assign=row(line,gap=4)
            assign.parentWidget().setFixedWidth(138)
            label(assign,short(self.agent_name(c["agent"]),13),13,ICE,False,True,1)
            frame=line.parentWidget()
            frame.setCursor(Qt.PointingHandCursor)
            frame.mouseReleaseEvent=lambda event,k=c["id"]:self.go("case",k)
            for child in frame.findChildren(W.QWidget):child.setAttribute(Qt.WA_TransparentForMouseEvents)
            go=button(line,"›",lambda k=c["id"]:self.go("case",k),"flat")
            go.setFixedWidth(26)
            go.setAccessibleName("Open "+ref(c))
            sep(pane)
            rows.append((c,pane.parentWidget()))
        choices={"Open":cases,"Needs review":waiting,"Urgent":urgent}
        controls={}
        deadlines={r["id"]:r["deadline"] for r in s.get("operations",{}).get("attention",[])}
        ranks={"Urgent":0,"High":1,"Normal":2,"Low":3}
        by_id={c["id"]:widget for c,widget in rows}
        terms={c["id"]:" ".join([ref(c),c["title"],c["owner"],c["source"],c["group"],
                 c["priority"],c["state"],self.agent_name(c["agent"])]).casefold() for c in cases}
        current="Open"
        last_order=None
        def refresh():
            nonlocal last_order
            words=search.text().casefold().split()
            if order.currentIndex()!=last_order:
                last_order=order.currentIndex()
                if last_order:
                    ordered=sorted(cases,key=lambda c:c["number"],reverse=last_order==1)
                else:
                    ordered=sorted(cases,key=lambda c:(ranks[c["priority"]],deadlines.get(c["id"],float("inf")),c["number"]))
                for c in ordered:
                    widget=by_id[c["id"]]
                    queue.removeWidget(widget)
                    queue.addWidget(widget)
            items={c["id"] for c in choices[current] if all(w in terms[c["id"]] for w in words)}
            for key,widget in by_id.items():widget.setVisible(key in items)
            blank.parentWidget().setVisible(not items)
            if words:
                message.setText("No matching cases")
                hint.setText("Clear the search or try a different queue.")
            else:
                message.setText({"Open":"Your queue is clear","Needs review":"No reviews waiting","Urgent":"No urgent cases"}[current])
                hint.setText("Add a record with its source and owner. "+short(chief["name"],22)+" can assign a specialist." if not s["cases"] else "Open All cases to search the full history.")
        def show_group(group):
            nonlocal current
            current=group
            for k,control in controls.items():
                control.setChecked(k==group)
            if search.text():search.clear()
            else:refresh()
        for key,items in choices.items():
            control=button(tabs,key+"   "+str(len(items)),lambda k=key:show_group(k),"queueFilter")
            control.setCheckable(True)
            control.setMinimumHeight(56)
            tabs.setStretch(tabs.count()-1,1)
            controls[key]=control
        search.textChanged.connect(refresh)
        order.currentIndexChanged.connect(refresh)
        show_group("Open")
        h=row(b)
        label(h,"On duty",17,INK,True)
        label(h,len(team),13,MUTED)
        h.addStretch()
        button(h,"Manage team  →",lambda:self.go("team"),"link")
        crew=box(b,"card",12,gap=12)
        count=3 if self.width()>=1100 else 2
        for i,person in enumerate(team):
            if i%count==0:line=row(crew,gap=12)
            member=row(line,style="crewRow",pad=(5,2,4,2),gap=8,stretch=1)
            avatar(member,person,52,False,True)
            caption=box(member,gap=3,stretch=1)
            label(caption,short(person["name"],20),14,INK,True,True)
            small(caption,self.role(person["role"]))
            k=person["id"]
            frame=member.parentWidget()
            frame.setCursor(Qt.PointingHandCursor)
            frame.mouseReleaseEvent=lambda event,key=k:self.go("agent",key)
            for child in frame.findChildren(W.QWidget):child.setAttribute(Qt.WA_TransparentForMouseEvents)
            button(member,"›",lambda key=k:self.go("agent",key),"flat").setAccessibleName("View "+person["name"])
        for _ in range(-len(team)%count):line.addStretch()
        sep(b)
        meter=row(b,gap=13)
        label(meter,"Monthly model requests",13,MUTED)
        used=s["usage"]["runs"]
        limit=s["limit"]
        label(meter,f"{used} / {limit}",13,ICE,True)
        bar=put(meter,W.QProgressBar())
        bar.setRange(0,max(1,limit));bar.setValue(min(used,limit))
        bar.setTextVisible(False);bar.setFixedSize(128,5)
        meter.addStretch()
        button(meter,"Request limits",lambda:self.go("settings"),"flat","Gauge")
    def monitor(self,b,full=False):
        o=self.s.get("operations")
        if not o or not (full or o["enabled"] or o["attention"] or o["held"]):return
        h=o["health"]
        surface=box(b,"card",16)
        top=row(surface)
        label(top,"Background reviews · "+h["status"],17,INK,True,True,1)
        button(top,"Refresh",lambda:self.send("syncWatch"),"link")
        ready=self.s["studio"].get("continuous") or o["connected"] or any(x["enabled"] for x in self.s["alertSources"])
        if full:
            if o["enabled"]:
                button(top,"Stop monitoring",lambda:self.send("background",dict(enabled=False)))
            elif ready:
                consent=("Guided uses local templates." if self.s["provider"]=="guided" else
                    "The model provider receives alert, profile and reviewer context. Each attempt can use three requests under your limits.")
                button(top,"Start monitoring",lambda:self.confirm(
                    "Keep a separate process running with the workspace key in memory after lock or close? "
                    "Hushcrew keeps seven daily encrypted recovery copies, reads connected alerts and retries failures twice. "+consent,
                    "background",dict(enabled=True)),"primary")
            small(surface,"Keep this computer awake. Stop monitoring before upgrading.")
            if o.get("signIn") is not None and (o["enabled"] or o["signIn"]):
                actions=row(surface)
                if o["signIn"]:
                    small(actions,"Resumes after Windows sign-in.")
                    button(actions,"Disable sign-in restart",lambda:self.send("signIn",dict(enabled=False)))
                else:
                    small(actions,"Sign-in restart is off.")
                    button(actions,"Set up sign-in restart",lambda:self.confirm(
                        "Enable automatic restart after Windows sign-in? Windows will protect a copy of the workspace key for this account. "
                        "Anyone with access to this session could access workspace data. Use a private computer. "
                        "This adds a visible Startup shortcut. Stopping monitoring removes permission.",
                        "signIn",dict(enabled=True)))
            else:small(surface,"Restart monitoring after reboot unless using a supervised service.")
        else:button(top,"Manage",lambda:self.go("integrations"))
        text=[str(o["queued"])+" queued",str(len(o["attention"]))+" awaiting acknowledgment"]
        for key,description in (("invalid","File errors"),("pagerError","PagerDuty unavailable"),
            ("backupError","Recovery copy failed"),("capacity","Queue or page limit"),("suspended","Queued alerts paused")):
            if h.get(key):text.append(description)
        if h.get("queued"):
            text.append("Oldest wait "+str(h.get("oldestWait",0)//60)+" min")
        if h.get("queueOverdue"):
            text.append(str(h["queueOverdue"])+" overdue before assignment")
        if o.get("slack",{}).get("attempts"):
            text.append("Slack delivery held" if o["slack"]["blocked"] else "Slack retry scheduled")
        if o["enabled"] and not ready:text.append("Reconnect a source")
        small(surface,"   ·   ".join(text))
        from datetime import datetime
        for a in o["attention"][:5 if full else 1]:
            line=row(surface)
            button(line,"SEC-%03d"%a["number"]+" · "+a["priority"],lambda k=a["id"]:self.go("case",k),"link")
            label(line,("Overdue · " if a["overdue"] else "Acknowledge by ")+datetime.fromtimestamp(a["deadline"]).strftime("%d %b %H:%M"),13,MUTED,False,True,1)
            button(line,"Acknowledge",lambda k=a["id"]:self.send("acknowledge",dict(id=k)))
        for key in o["held"][:4]:
            button(surface,"Review held · "+ref(find(self.s["cases"],key)),lambda k=key:self.go("case",k),"link")

    def integrations(self,b):
        top=row(b)
        label(top,"Integrations",27,INK,True,False,1)
        consent=("Guided mode uses local checklists." if self.s["provider"]=="guided" else
            "The selected provider receives alert details, relevant profile and review context. Up to 3 requests per alert.")
        def finished(r):
            self.feed_report=r["report"]
            if r.get("case"):self.go("case",r["case"])
            else:self.render()
        button(top,"Send test alert",lambda:self.confirm("Create a test case, to-dos and team review? "+consent,"testAlert",{},finished),"primary")
        sources=self.s.get("alertSources",[])
        if not self.s.get("operations",{}).get("enabled") and any(x["enabled"] for x in sources):
            button(top,"Check now",lambda:self.send("checkAlerts",done=finished))
        self.monitor(b,True)
        o=self.s.get("operations")
        if o:
            card=box(b,"card",18)
            actions=row(card)
            label(actions,"PagerDuty",18,INK,True,False,1)
            badge(actions,"Connected" if o["connected"] else "Paused" if o["pager"] else "Disconnected")
            small(card,"Read open incidents for one service when background monitoring is on.")
            actions=row(card)
            def connect():
                self.ask_form("Connect PagerDuty",[("region","Account region",["US","EU"],o["region"]),
                    ("service","Service ID","text",o["service"]),("token","Read-only API key","secret")],
                    "pager","Store a key in this encrypted workspace. Import incident titles, IDs, urgency, status and times. "+consent,
                    "Verify and connect",dict(enabled=True))
            button(actions,"Verify and connect",connect)
            if o["pager"]:button(actions,"Disconnect",lambda:self.send("pager",dict(enabled=False)))
            actions.addStretch()
        if o and o.get("slack"):
            cfg=o["slack"]
            card=box(b,"card",18)
            top=row(card)
            label(top,"Slack notifications",18,INK,True,False,1)
            badge(top,"Held" if cfg["blocked"] else "Enabled" if cfg["enabled"] else "Off")
            small(card,"Send case numbers and status labels for new urgent, overdue or held reviews during background monitoring.")
            actions=row(card)
            if cfg["enabled"]:
                small(actions,f"{cfg['sent']} sent · {cfg['pending']} pending · {cfg['attempts']} failed attempts")
                if cfg["blocked"]:
                    button(actions,"Retry held updates",lambda:self.send("retryNotifications"))
                button(actions,"Disconnect",lambda:self.send("notifications",dict(enabled=False)))
            else:
                button(actions,"Connect Slack",lambda:self.ask_form("Enable Slack notifications",
                    [("url","Incoming webhook URL","secret")],"notifications",
                    "Use an approved channel. Hushcrew saves the URL in the encrypted workspace. Automatic messages exclude titles and evidence. Only future cases qualify.",
                    "Enable notifications",dict(enabled=True)))
            actions.addStretch()
        small(b,"Use sanitized JSON exports for the local sources below. Without background monitoring, checks run only while unlocked and idle.")
        if self.feed_report and not self.s.get("operations",{}).get("enabled"):
            r=self.feed_report
            small(b,f"Checked {r['checked'][11:19]} UTC   ·   {r['waiting']} waiting   ·   {r['invalid']} file errors   "+"   ".join(r["errors"]))
        for x in sources:
            surface=box(b,style="card",pad=20,gap=11)
            top=row(surface)
            label(top,x["name"],18,INK,True,False,1)
            badge(top,("Watching · "+str(x["count"])) if x["enabled"] else "Paused" if x["paused"] else "Disconnected")
            small(surface,x["path"])
            actions=row(surface)
            button(actions,"Copy folder",lambda path=x["path"]:W.QApplication.clipboard().setText(path))
            button(actions,"Example JSON",lambda data=x["sample"]:show_text(self,"Save as an individual .json file",json.dumps(data,indent=2)))
            actions.addStretch()
            def toggle(source=x):
                data=dict(feed=source["id"],enabled=not source["enabled"])
                if source["enabled"]:self.send("alertSource",data)
                else:self.confirm("Create this folder and review new alerts automatically? "+consent+
                    " Files stay on disk as plaintext. Only allow your trusted exporter to write sanitized records.","alertSource",data)
            button(actions,"Disconnect" if x["enabled"] else "Connect and watch",toggle,"" if x["enabled"] else "primary")
        bottom=row(b)
        button(bottom,"MCP resources",lambda:self.go("connections"))
        button(bottom,"Review skills",lambda:self.go("market"))
        bottom.addStretch()
    def chat(self,b):
        a=self.chief()
        s=self.s
        ops=s.get("operations",{})
        cases=[c for c in s["cases"] if c["state"] not in CLOSED]
        cases.sort(key=lambda c:(["Urgent","High","Normal","Low"].index(c["priority"]),c["number"]))
        top=row(b)
        info=box(top,gap=3,stretch=1)
        label(info,a["name"],28,INK,True,True)
        small(info,"Security chief   /   "+PROVIDERS[s["provider"]])
        button(top,"Delegate",lambda:self.new_case(True),"primary")
        if a["thread"]:button(top,"Clear chat",lambda:self.confirm("Clear this conversation? Cases will stay.","clearChat",{}))
        shift=box(b,"card",18,gap=12)
        line=row(shift)
        title(line,"Current shift")
        line.addStretch()
        button(line,"Monitoring · "+ops.get("health",{}).get("status","Off"),lambda:self.go("integrations"),"link")
        stats=row(shift,gap=16)
        for count,name in ((len(cases),"Open cases"),(sum(c["priority"]=="Urgent" for c in cases),"Urgent"),
                           (sum(c["state"]=="Review" or any(not o["grade"] for o in c["opinions"]) for c in cases),"For review"),
                           (sum(a["active"] for a in s["agents"]),"On the team")):
            metric=box(stats,gap=1,stretch=1)
            label(metric,str(count),24,INK,True)
            small(metric,name)
        sep(shift)
        task=row(shift)
        if cases:
            first=cases[0]
            detail=box(task,gap=4,stretch=1)
            small(detail,ref(first)+"   /   "+first["priority"]+"   /   "+self.agent_name(first["agent"]))
            title(detail,short(first["title"],74))
            step=s.get("plans",{}).get(first["id"],{}).get("next")
            if step:small(detail,step["owner"]+" · "+step["title"])
            button(task,"Open case",lambda:self.go("case",first["id"]))
        else:
            label(task,"No open cases",14,INK,True,True,1)
            button(task,"Connect alerts",lambda:self.go("integrations"),"link")
        ask=box(b,"card",16)
        if self.s["provider"]=="guided":small(ask,"Ask about priorities, staffing, budget or learning. Delegate a case for a full team review.")
        entry=row(ask)
        q=edit(entry,hint="Ask "+a["name"]+" a question…")
        q.setObjectName("chatQuestion")
        q.setMaxLength(1200)
        q.setFocus()
        submit=lambda:self.send("chiefChat",dict(question=q.text()))
        q.returnPressed.connect(submit)
        button(entry,"Send",submit,"primary")
        if not a["thread"]:
            crew=box(b,"card",16)
            heading=row(crew)
            title(heading,"Agent activity")
            heading.addStretch()
            button(heading,"View runs",lambda:self.go("runs"),"link")
            if not s["runs"]:small(crew,"Delegate a case to see the crew’s work here.")
            for run in s["runs"][:3]:
                line=row(crew)
                label(line,self.agent_name(run["agent"]),14,INK,True,True,1)
                label(line,run["kind"],13,MUTED,False,True,2)
                badge(line,run["status"])
        for turn in reversed(a["thread"]):
            card=box(b,"card",19)
            label(card,turn["question"],15,INK,True,True)
            small(card,turn["by"]+"  ·  "+turn["method"]+"  ·  "+turn["at"][:16].replace("T"," ")+" UTC")
            label(card,turn["answer"],14,INK,False,True)
            if turn["case"]:button(card,"Open case",lambda k=turn["case"]:self.go("case",k))
    def new_case(self,delegate=False):
        s=self.s
        fields=[("title","Case title","text"),("group","Workflow",list(s["groups"])),("priority","Priority",["Low","Normal","High","Urgent"],"Normal"),
              ("owner","Human owner","text",s["profile"]["name"]),("source","Source reference","text"),("notes","Sanitized record","area")]
        if not delegate:
            fields+=[("auto","Run brief, second opinion and handoff now","check",s["studio"]["auto"])]
            if s["provider"]!="guided":fields+=[("smart","Use one model request to select the specialist","check",False)]
        self.ask_form("Delegate a review" if delegate else "New case",fields,"create",
            "Exclude secrets and personal identifiers. A full team review can use three model requests. You decide the final outcome.",
            "Delegate" if delegate else "Create case",{"fromChief":True,"auto":True} if delegate else None,
            lambda r:self.go("case",r["case"]))
    def cases(self,b):
        top=row(b,gap=12)
        self.searchbox=q=edit(top,self.query,"Find by title, ID, owner or source…")
        q.setClearButtonEnabled(True)
        opts=select(top,["All","Open","Review","Closed","Urgent"],self.filter)
        opts.setMaximumWidth(142)
        cards=box(b,gap=10)
        blank=small(cards,"No matching cases. Choose New case to add a record.")
        rows=[]
        for c in self.s["cases"]:
            line=row(cards,style="card",pad=15)
            info=box(line,gap=4,stretch=1)
            title(info,c["title"])
            small(info,f'{ref(c)}   ·   {c["group"]}   ·   {c["owner"]}   ·   {self.agent_name(c["agent"])}')
            badge(line,c["priority"])
            badge(line,c["state"])
            button(line,"Open",lambda k=c["id"]:self.go("case",k))
            rows.append((c,line.parentWidget()))
        def refresh(*_):
            self.query=q.text()
            self.filter=opts.currentData()
            shown=0
            for c,widget in rows:
                valid={"All":True,"Open":c["state"] not in CLOSED,"Review":c["state"]=="Review",
                     "Closed":c["state"] in CLOSED,"Urgent":c["priority"]=="Urgent"}[self.filter]
                valid=valid and self.query.casefold() in " ".join([ref(c),c["title"],c["owner"],c["source"],c["group"]]).casefold()
                widget.setVisible(valid)
                shown+=int(valid)
            blank.setVisible(not shown)
        q.textChanged.connect(refresh)
        opts.currentIndexChanged.connect(refresh)
        refresh()
    def case(self,b):
        c=find(self.s["cases"],self.param)
        cid=dict(id=c["id"])
        closed=c["state"] in CLOSED
        opts={r:self.role(r) for r in self.s["groups"][c["group"]]}
        def form(head,fields,cmd,accept="Save",extra=None):
            self.ask_form(head,fields,cmd,accept=accept,extra={**cid,**(extra or {})})
        head=row(b)
        button(head,"←  All cases",lambda:self.go("cases"),"link")
        label(head,ref(c)+"   /   "+c["group"],13,MUTED,True)
        head.addStretch()
        badge(head,c["priority"])
        badge(head,c["state"])
        card=box(b,"card",19)
        title(card,c["title"])
        small(card,"Assigned to "+self.agent_name(c["agent"])+"   ·   Owner "+c["owner"]+"   ·   "+c["source"])
        label(card,c["notes"],14,INK,False,True)
        if c.get("automation")=="Paused":small(card,"Review paused. Check your connection and request limits, then resume the review.")
        if c.get("feed") not in (None,"sample") and not closed:
            if c.get("acknowledged"):small(card,"Acknowledged by "+c["acknowledged"]["by"])
            else:button(card,"Acknowledge alert",lambda:self.send("acknowledge",cid))
        actions=row(card,gap=7)
        if closed:button(actions,"Reopen",lambda:self.send("reopen",cid))
        else:
            last=c["work"][-1] if c["work"] else None
            pending=last and not last["grade"]
            if not pending:
                button(actions,"Assign",lambda:form("Reassign case",[("role","Role",opts)],"assign"))
                button(actions,"Add evidence",lambda:form("Add evidence",[("owner","Owner","text",c["owner"]),("note","Additional evidence","area")],"amend"))
                button(actions,"Draft brief",lambda:self.send("draft",cid))
            if pending and not any(o["draft"]==last["id"] for o in c["opinions"]):
                button(actions,"Second opinion",lambda:self.send("peer",cid))
            if not last or (pending and not any(m.get("handoff")==last["id"] for m in c["messages"])) or (last["grade"] and c["state"]=="Assigned"):
                button(actions,"Resume review" if c.get("automation")=="Paused" else "Team review",lambda:self.send("teamReview",cid),"primary")
            actions.addStretch()
            more=row(card)
            button(more,"Ask a question",lambda:form("Ask about this case",[("to","Recipient",{"agent":"Assigned specialist","chief":"Chief"}),("question","Question","area"),
                ("plan","Use a model request to plan enabled tools","check",False)],"ask","Ask"))
            button(more,"Add follow-up",lambda:form("Follow-up",[("title","Task","text"),("owner","Owner","text",c["owner"]),("due","Due date (YYYY-MM-DD)","text")],"task"))
            if not pending:button(more,"Sign off",lambda:form("Record a decision",[("outcome","Decision",["Needs work","Inconclusive","Verified","Risk accepted"]),
              ("signer","Signer","text",self.s["profile"]["name"]),("evidence","Evidence reference","text"),("detail","Decision note or future expiry date for accepted risk","text")],"resolve","Record"))
            more.addStretch()
        plan=self.s.get("plans",{}).get(c["id"])
        if plan:
            plan_box=box(b,"card",16)
            heading=row(plan_box)
            label(heading,"Review plan   ·   "+str(plan["outstanding"])+" open to-dos",16,INK,True,False,1)
            if not closed and not any(t.get("plannedVersion")==c.get("evidenceVersion",0) for t in c["followups"]):
                def plan_tasks():
                    if self.s["provider"]=="guided":self.send("planTasks",cid)
                    else:self.confirm("Use one model request to suggest tasks for the owner? Review suggestions before acting.","planTasks",cid)
                button(heading,"Plan to-dos",plan_tasks)
            for stage in plan["steps"]:
                small(plan_box,("✓   " if stage["done"] else "○   ")+stage["title"]+"   ·   "+stage["owner"])
        for t in c["followups"]:
            f=row(b,style="card",pad=14)
            if t.get("origin"):badge(f,t["origin"])
            label(f,t["title"]+"   ·   "+t["owner"]+"   ·   "+t["due"],14,INK,False,True,1)
            if not closed and not t["done"] and t.get("origin")=="Chief suggestion":
                button(f,"Dismiss",lambda k=t["id"]:self.send("dismissSuggestion",dict(cid,task=k)),"link")
            if not closed:button(f,"Reopen task" if t["done"] else "Mark done",lambda k=t["id"]:self.send("toggleTask",dict(cid,task=k)))
            else:badge(f,"Done" if t["done"] else "Open")
        for sign in reversed(c.get("signoffs",[])):
            rec=box(b,"guide",14)
            title(rec,sign["outcome"]+"   ·   "+sign["by"])
            small(rec,sign["evidence"]+"\n"+sign["detail"])
        for key,caption in (("work","Specialist brief"),("opinions","Second opinion"),("messages","Case conversation"),("decisions","Assignment")):
            for item in reversed(c[key]):
                itemcard=box(b,"card",19)
                h=row(itemcard)
                title(h,caption+"   ·   "+self.agent_name(item["author"]))
                h.addStretch()
                if item["grade"]:badge(h,item["grade"]["verdict"].capitalize())
                elif item["method"]!="Owner override":
                    button(h,"Grade",lambda k=key,i=item["id"]:form("Grade this record",[
                        ("verdict","Result",{"correct":"Correct   +2","escalate":"Good escalation   +1","blocked":"Blocked   0","error":"Material error   −2"}),
                        ("reason","Reason","area"),("saveLesson","Save a private lesson","check"),("lesson","Lesson (if selected)","area")],"review","Record grade",dict(kind=k,item=i)),"primary")
                small(itemcard,item["method"]+"   ·   "+item["at"][:16].replace("T"," ")+" UTC")
                if item.get("question"):label(itemcard,item["question"],14,INK,True,True)
                label(itemcard,item["text"],14,INK,False,True)
                if item["grade"]:small(itemcard,"Reviewer feedback   ·   "+item["grade"]["reason"])

    def team(self,b):
        s=self.s
        people={a["role"]:a for a in s["agents"] if a["active"]}
        head=row(b)
        title(head,f"{len(people)} on duty   /   {len(s['roles'])} roles")
        head.addStretch()
        if "workload" in s["installed"]:button(head,"Workload",self.workload)
        small(b,"Choose a crew member to edit their personality, model, tools or memory. Your chief can recruit specialists when a case needs them.")
        for i,role in enumerate(sorted(ROLES,key=lambda k:k not in people)):
            if i%2==0:line=row(b,gap=14)
            card=box(line,"card",17,12,stretch=1)
            a=people.get(role)
            top=row(card)
            if a:avatar(top,a,65)
            else:put(top,Sprite(role,ROLES.index(role),56))
            info=box(top,gap=4,stretch=1)
            title(info,a["name"] if a else self.role(role))
            small(info,self.role(role) if a else "Available to hire")
            small(card,s["roles"][role][1])
            card.addStretch()
            f=row(card)
            if a:
                badge(f,str(a["score"])+" pts")
                f.addStretch()
                button(f,"Profile",lambda k=a["id"]:self.go("agent",k))
            else:
                f.addStretch()
                button(f,"Hire",lambda r=role:self.send("hire",dict(role=r)),"primary")
        retired=[a for a in s["agents"] if not a["active"]]
        if retired:
            title(b,"Former crew")
            for a in retired:
                l=row(b,style="card",pad=14)
                label(l,a["name"]+"   ·   "+self.role(a["role"])+"   ·   "+a["reason"],14,INK,False,True,1)
                button(l,"History",lambda k=a["id"]:self.go("agent",k))
    def agent(self,b):
        a=find(self.s["agents"],self.param)
        p=a["persona"]
        role=a["role"]
        key=dict(id=a["id"])
        s=self.s
        top=row(b)
        button(top,"←  Team",lambda:self.go("team"),"link")
        top.addStretch()
        xp,level,awards=progress(s,a)
        label(top,f"{LEVELS[level][1]}   ·   {xp} XP",13,LIME,True)
        if a["active"]:button(top,"Locker",lambda:self.ship_outfit(a["id"]))
        tag(top,"Appointment "+str(a["generation"]))
        hero=row(b,style="deep",pad=17,gap=20)
        avatar(hero,a,96,False,True)
        copy=box(hero,gap=7,stretch=1)
        label(copy,a["name"],23,INK,True,True)
        label(copy,self.role(role)+"   ·   "+p["voice"],14,LIME,True,True)
        label(copy,f'{a["score"]} points',14,ICE)
        if a["active"]:
            f=row(copy)
            button(f,"Customize",lambda:self.ask_form("Customize "+a["name"],[
                ("name","Name","text",a["name"]),("voice","Voice",VOICES,p["voice"]),
                ("color","Suit",dict(enumerate(SUITS)),p["color"]),
                ("soul","SOUL.md  ·  Personality and writing style","area",p["soul"]),
                ("user","USER.md  ·  How to work with you","area",p["user"])],"identify",
                "Each note allows 1,400 characters. Connected models receive this text. Exports are unencrypted. Leave out secrets.","Save identity",key),"lime")
            f.addStretch()
        info=box(b,"card",18)
        title(info,"Personality")
        label(info,p["soul"] or "No personality notes yet.",14,INK,False,True)
        small(info,p["user"] or "Add collaboration preferences in USER.md.")
        tools=s["policies"][role]
        policy=box(b,"card",18)
        title(policy,"Role settings")
        small(policy,"Format   ·   "+tools["format"]+"\nTools   ·   "+(", ".join(s["toolNames"][t] for t in tools["tools"]) or "None")+
              "\nModel   ·   "+(a.get("models",{}).get(s["provider"]) or s["model"] or "Guided mode"))
        f=row(policy)
        if a["active"]:
            names=s["eligibleTools"][role]
            button(f,"Format & tools",lambda:self.ask_form("Role settings",[("format","Output format",s["formats"],tools["format"])]+
                [(t,s["toolNames"][t],"check",t in tools["tools"]) for t in names],"configure",
                "Settings apply to the role and its successors. Install Review handbook to use the checklist.","Save",key,
                build=lambda data:dict(format=data["format"],tools=[t for t in names if data[t]])))
            if s["provider"]!="guided":button(f,"Choose model",lambda:self.models(s["provider"],appointment=a["id"]))
        if a["id"] in s["prompts"]:button(f,"System prompt",lambda:show_text(self,"Role instructions",s["prompts"][a["id"]]))
        button(f,"Memory",lambda:self.go("notes",a["id"]))
        f.addStretch()
        if a["active"]:
            foot=box(b,"card",18)
            title(foot,"Appointment")
            small(foot,"Grades affect scores. If you choose to replace this agent, the successor takes over open cases and the role budget.")
            f=row(foot)
            button(f,"Replace",lambda:self.ask_form("Replace "+a["name"],[("reason","Reason","area")],"replace",
                "Personal notes, scores and identity stay with this appointment.","Replace",key,lambda r:self.go("team")),"danger")
            if role!="chief":
                button(f,"Dismiss",lambda:self.confirm("Dismiss this specialist?","dismiss",key,lambda r:self.go("team")),"danger")
            f.addStretch()
    def notes(self,b):
        a=find(self.s["agents"],self.param)
        h=row(b)
        button(h,"←  Profile",lambda:self.go("agent",a["id"]),"link")
        title(h,a["name"]+"’s memory")
        h.addStretch()
        scopes=["All workflows"]+[g for g,roles in self.s["groups"].items() if a["role"]=="chief" or a["role"] in roles]
        if a["active"]:button(h,"Add note",lambda:self.ask_form("Private note",[("scope","Applies to",scopes),("text","Note","area"),
            ("expires","Optional expiry (YYYY-MM-DD)","text"),("pinned","Prioritize this note","check")],"remember",
            "Keep sensitive data out of model context.","Save note",dict(id=a["id"])),"primary")
        title(b,"Long-term notes")
        if not a["lessons"]:small(b,"No saved notes. You can also save a lesson when grading a case.")
        for note in a["lessons"]:
            card=box(b,"card",15)
            small(card,note["scope"]+("   ·   Pinned" if note["pinned"] else "")+("   ·   Until "+note["expires"] if note.get("expires") else ""))
            label(card,note["text"],14,INK,False,True)
            if a["active"]:button(card,"Forget",lambda k=note["id"]:self.confirm("Remove this private note?","forget",dict(id=a["id"],lesson=k)),"danger")
        title(b,"Recent context")
        if not a["working"]:small(b,"Recent case conversations will appear here.")
        for cid,items in a["working"].items():
            c=find(self.s["cases"],cid)
            card=box(b,"card",15)
            title(card,ref(c)+"   ·   "+c["title"])
            for item in items:label(card,item["kind"]+"   ·   "+item["text"],14,INK,False,True)
            if a["active"]:button(card,"Clear recent context",lambda k=cid:self.confirm("Clear working memory for this case? The original case will stay.","clearContext",dict(id=a["id"],case=k)))
    def learning(self,b):
        s=self.s
        header=row(b)
        title(header,"Reusable checks")
        header.addStretch()
        enabled=s["curation"]["enabled"]
        button(header,"Pause suggestions" if enabled else "Resume suggestions",lambda:self.send("curation",dict(enabled=not enabled)))
        small(b,"Review what the team learned from graded work. Approving a check makes it available to that appointment on matching future cases.")
        if not s["rules"]:small(b,"There are no suggestions yet. Grade a brief to provide feedback.")
        for rule in sorted(s["rules"],key=lambda r:r["state"]!="Pending"):
            card=box(b,"card",18)
            h=row(card)
            title(h,rule["name"])
            h.addStretch()
            state=rule["state"]
            badge(h,state)
            small(card,self.agent_name(rule["agent"])+"   ·   v"+str(rule["version"])+"   ·   "+str(rule["uses"])+" uses")
            content=rule.get("text") or rule["proposal"]
            label(card,content,14,INK,False,True)
            f=row(card,gap=5)
            key={"id":rule["id"]}
            if state=="Pending":
                button(f,"Review",lambda k=key,t=content:self.ask_form("Approve a check",[("text","Final wording","area",t)],"approveRule",accept="Approve",extra=k),"primary")
                if s["provider"]!="guided":button(f,"Suggest revision",lambda k=key:self.send("reflectRule",k))
                button(f,"Reject",lambda k=key:self.confirm("Reject this suggestion?","rejectRule",k))
            if state=="Active":
                button(f,"Unpin" if rule["pinned"] else "Pin",lambda k=key:self.send("pinRule",k))
            if state in ("Active","Paused"):
                button(f,"Archive",lambda k=key:self.send("archiveRule",k))
            if state in ("Paused","Archived") and rule.get("approvedAt"):
                button(f,"Restore",lambda k=key:self.send("restoreRule",k))
            f.addStretch()
            if rule["sources"]:
                button(f,"Source case",lambda k=rule["sources"][-1]["case"]:self.go("case",k),"link")
    def market(self,b):
        h=row(b)
        title(h,"Skills, plugins & MCP")
        h.addStretch()
        button(h,"Add skill",lambda:self.ask_form("New skill",[("name","Name","text"),("group","Workflow",list(self.s["groups"])),
              ("text","Instruction","area")],"addSkill","Local skills are short instructions. They do not execute code.","Create"))
        button(h,"MCP servers",lambda:self.go("connections"),"primary")
        if "decisions" in self.s["installed"]:button(h,"Decision register",self.decisions)
        if "workload" in self.s["installed"]:button(h,"Workload",self.workload)
        for entry in self.s["catalog"]:
            card=box(b,"card",16)
            h=row(card)
            tag(h,entry["category"])
            title(h,entry["name"])
            h.addStretch()
            installed=entry["id"] in self.s["installed"]
            if not installed and entry["origin"]=="Local owner":
                button(h,"Delete",lambda k=entry["id"]:self.confirm("Delete this skill?","removeSkill",dict(id=k)),"danger")
            button(h,"Uninstall" if installed else "Install",lambda k=entry["id"],on=installed:self.send("uninstall" if on else "install",dict(id=k)),"" if installed else "primary")
            small(card,entry["text"])
    def connections(self,b):
        h=row(b)
        button(h,"←  Marketplace",lambda:self.go("market"),"link")
        title(h,"MCP servers")
        h.addStretch()
        button(h,"Connect",lambda:self.ask_form("Connect an MCP server",[("name","Server name","text"),("url","Streamable HTTP URL","text"),("bearer","Optional bearer token","secret")],
            "addServer","Only connect trusted services. Discovery contacts the server. Custom tools are listed for inspection only.","Connect"),"primary")
        servers=list(self.s["connectors"])
        if "handbook" in self.s["installed"]:servers.insert(0,dict(id="builtin",name="Review handbook",url="Built in   ·   Local resources"))
        if not servers:small(b,"Install the handbook or connect a server to browse resources.")
        for conn in servers:
            card=box(b,"card",17)
            title(card,conn["name"])
            small(card,conn["url"])
            f=row(card)
            button(f,"Browse",lambda k=conn["id"]:self.send("browse",dict(id=k),lambda r:self.catalog(k,r["catalog"])))
            if conn["id"]!="builtin":
                button(f,"Disconnect",lambda k=conn["id"]:self.confirm("Remove this local connection?","removeServer",dict(id=k)),"danger")
            f.addStretch()
    def catalog(self,key,data):
        tools="Listed tools   ·   "+(", ".join(data.get("tools",[])) or "None")
        resources={r["uri"]:short(r["name"],42) for r in data.get("resources",[])}
        if not resources:show_text(self,"MCP catalog",tools+"\nNo readable resources listed.")
        else:self.ask_form("MCP resources",[("uri","Text resource",resources)],"browse",short(tools,220),"Read",dict(id=key),
            lambda r:show_text(self,r["catalog"]["name"],r["catalog"]["text"]))
    def workload(self):
        rows=[]
        for a in self.s["agents"]:
            if a["active"]:
                count=sum(c["agent"]==a["id"] and c["state"] not in CLOSED for c in self.s["cases"])
                used=self.s["usage"]["roles"].get(a["role"],0)
                rows.append(f'{a["name"]}   ·   {self.role(a["role"])}\n{count} open   ·   {a["score"]} points   ·   {used} of {self.s["caps"][a["role"]]} role requests')
        show_text(self,"Team workload","\n\n".join(rows))
    def decisions(self):
        rows=[f'{ref(c)}   ·   {c["title"]}\n{d["outcome"]}   ·   {d["by"]}   ·   {d["at"][:10]}\n{d["evidence"]}\n{d["detail"]}'
              for c in self.s["cases"] for d in c.get("signoffs",[])]
        show_text(self,"Decision register","\n\n".join(rows) or "No human decisions yet.")
    def runs(self,b):
        small(b,"Inspect the instructions, selected tools and usage behind each recorded step.")
        if not self.s["runs"]:small(b,"No agent runs yet. Create a case to start.")
        for run in self.s["runs"]:
            line=row(b,style="card",pad=15)
            info=box(line,gap=5,stretch=1)
            title(info,ref(run)+"   ·   "+run["kind"])
            small(info,(run.get("agentName") or self.agent_name(run["agent"]))+"   ·   "+run["at"][:16].replace("T"," ")+" UTC   ·   "+str(run["calls"])+" model calls")
            badge(line,run["status"])
            button(line,"Details",lambda r=run:show_text(self,r["kind"],json.dumps(r,indent=2,ensure_ascii=False)))
            button(line,"Case",lambda k=run["case"]:self.go("case",k),"link")
    def history(self,b):
        title(b,"Local activity   ·   UTC")
        for event in self.s["log"]:
            r=row(b,style="card",pad=14)
            label(r,event["at"][:16].replace("T"," "),12,MUTED)
            content=box(r,gap=4,stretch=1)
            label(content,event["action"],14,INK,True,True)
            small(content,event["detail"])

    def provider_buttons(self,parent):
        button(parent,"Use Guided mode   ·   offline",lambda:self.send("provider",dict(provider="guided")),"primary")
        button(parent,"Choose an Ollama model",lambda:self.models("ollama"))
        button(parent,"Use OpenAI API",lambda:self.ask_form("OpenAI API",[("key","API key"+(" (leave blank to reuse saved key)" if self.s["hasKey"] else ""),"secret")],
            lambda data:self.models("api",data["key"]),"The key is stored in your encrypted workspace only after you select a model.","Get models"))
        if self.s["plan"]:
            button(parent,"Choose a ChatGPT model",lambda:self.models("plan"))
        else:
            button(parent,"Connect ChatGPT plan",lambda:self.confirm("Open the provider’s sign-in page in your browser? Availability depends on account and provider support.",
                "connect",{},lambda r:W.QMessageBox.information(self,"Connect your account","Finish sign-in in your browser, then return to hushcrew.")))
    def models(self,provider,key="",appointment=None):
        def pick_model(response):
            choices={m["id"]:short(m["name"],48) for m in response.get("models",[])}
            if not choices:return self.error("No models were returned. Check the connection or download an Ollama model.")
            if appointment:
                choices={"":"Workspace default",**choices}
                self.ask_form("Agent model",[("model","Model",choices)],"modelOverride",extra={"id":appointment})
            else:
                self.ask_form(PROVIDERS[provider],[("model","Choose a model",choices,self.s["model"])],"provider",
                    "Connected models may receive workspace context. Check your account’s pricing and usage.","Use model",dict(provider=provider,apiKey=key))
        self.send("models",dict(provider=provider,apiKey=key),pick_model)
    def settings(self,b):
        s=self.s
        profile=s["profile"]
        c=box(b,"card",18)
        h=row(c)
        title(h,"Workspace")
        h.addStretch()
        button(h,"Edit brief",lambda:self.ask_form("Your workspace",[(k,name,kind,profile.get(k,"")) for k,name,kind in [
            ("name","Name","text"),("company","Company","text"),("job","Job","text"),("business","Business","area"),
            ("focus","Security goals","area"),("question","Chief’s question","area"),("detail","Your answer","area")]],"profile"))
        small(c,profile["name"]+"   ·   "+profile["job"]+"   ·   "+profile["company"]+"\n"+profile["focus"])
        for caption,on,action,key in (("Automatic review for new cases",s["studio"]["auto"],"autoReview","enabled"),
                        ("Character animations",not s["studio"]["paused"],"motion","paused")):
            f=row(c)
            label(f,caption,14,INK,True,True,1)
            badge(f,"On" if on else "Off")
            button(f,"Turn off" if on else "Turn on",lambda a=action,k=key,n=on:self.send(a,{k:n if a=="motion" else not n}))
        small(c,"An automatic review can use three model requests. Model changes turn off automatic review.")
        mode=bool(s["studio"].get("continuous"))
        small(c,"Continuous review creates owner to-dos, reviews new evidence and makes one correction after a material error on enrolled cases. Monitoring retries interrupted reviews.")
        if mode:
            button(c,"Stop continuous review",lambda:self.send("continuous",dict(enabled=False)))
        else:
            button(c,"Enable continuous review",lambda:self.confirm(
                "Automatically review future owner-created cases, new evidence and one correction per version? "
                "Each attempt may send case data to your selected model and use three requests. Monitoring can retry twice. "
                "You grade and close cases. Connected alert feeds have separate controls.","continuous",dict(enabled=True)))
        limits=box(b,"card",18)
        f=row(limits)
        title(f,"Monthly request limits")
        f.addStretch()
        button(f,"Edit limits",lambda:self.ask_form("Monthly request limits",[("limit","Workspace","number",s["limit"])]+
            [(k,self.role(k),"number",s["caps"][k]) for k in ROLES],"limits",
            "Request limits reset each UTC month. Zero pauses connected model requests. These are counts, not currency.",
            build=lambda data:dict(limit=data["limit"],caps={k:data[k] for k in ROLES})))
        used=s["usage"]["runs"]
        small(limits,f'{used} of {s["limit"]} requests used   ·   {s["usage"]["tokens"]} reported tokens')
        meter=put(limits,W.QProgressBar())
        meter.setFixedHeight(6)
        meter.setTextVisible(False)
        meter.setRange(0,max(1,s["limit"]))
        meter.setValue(min(used,meter.maximum()))
        conn=box(b,"card",18)
        title(conn,"Model connection")
        small(conn,PROVIDERS[s["provider"]]+"   ·   "+(s["model"] or "Local templates"))
        self.provider_buttons(conn)
        for p,on in [("api",s["hasKey"]),("plan",s["plan"])]:
            if on:button(conn,"Disconnect "+PROVIDERS[p],lambda k=p:self.confirm("Remove this connection from the workspace? Check linked accounts with your provider separately.","disconnect",dict(provider=k)),"danger")
        about=box(b,"card",18)
        title(about,"hushcrew by rahasec   ·   0.11.1")
        from start import workspace_dir
        small(about,"Your workspace is stored at "+str(workspace_dir())+". Quit the app before backing up this folder.")
        small(about,"Monitoring saves up to seven daily encrypted copies in the recovery folder. Manual copies are kept until you remove them. Store a copy off this device.")
        button(about,"Create recovery copy",lambda:self.send("backup",{},lambda r:show_text(self,"Verified recovery copy",r["path"]+"\n\nUse your original passphrase to restore. See Desktop help for instructions.")))
        f=row(about)
        button(f,"Desktop help",lambda:show_text(self,"Desktop help",(ROOT/"HELP.md").read_text(encoding="utf-8")))
        button(f,"Quick guide",lambda:self.guide(0))
        button(f,"Lock workspace",self.lock)
        f.addStretch()

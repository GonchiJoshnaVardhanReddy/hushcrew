"""hushcrew by rahasec | Native Qt desktop. No WebView and no dashboard server."""
import json, sys, time
from pathlib import Path
from hushcrew.desktop.widgets import (
    C, G, W, INK, MUTED, PURPLE, ROLES, ROOT, SUITS, EntryArt, Sprite,
    appearance, area, art, box, brand, button, dark_mode, edit, getvalue,
    label, put, row, scroll, select, show_text, small, theme, title,
)
from hushcrew.desktop.pages import Pages, short, PROVIDERS
from hushcrew.core.workspace import workspace_dir
from hushcrew.desktop.ocean import Surf
from hushcrew.desktop.voyage import ShipPages

BRAND="hushcrew by rahasec"
NAV=[
 ("overview","Inbox","LayoutDashboard"),
 ("chat","Chief chat","MessageSquareText"),
 ("cases","All cases","FolderOpen"),
 ("team","Security team","UsersRound"),
 ("learning","Learning","BrainCircuit"),
 ("integrations","Integrations","Boxes"),
 ("market","Marketplace","Boxes"),
 ("runs","Agent runs","Activity"),
 ("history","Activity log","History"),
 ("settings","Settings","Settings2")]
GUIDE=[
 ("overview","Your inbox","Start a case, filter the open queue or choose a team member to see their work."),
 ("chat","Ask your chief","Ask about the team, monthly budget or queue. Delegate starts a team review."),
 ("team","Meet your crew","Inspect the ten roles. Set a name, suit, writing style, notes and tool access for each active appointment."),
 ("cases","Review the evidence","Open a case to check the brief, ask for a second opinion and grade results. You sign off on decisions."),
 ("learning","Coach the team","Review proposed checks before they become reusable. Grades affect scores. Only you can replace an agent."),
 ("market","Choose extensions","Install a local skill or plugin, or read selected resources from an MCP server."),
 ("runs","Follow the work","Inspect completed steps, tools and request usage here. Animations alone do not indicate activity."),
 ("settings","Keep control","Set request limits and connections here. Lock the workspace when you leave. Restart this guide from the sidebar.")]
class Desk(W.QMainWindow,Pages,ShipPages):
    def __init__(self,engine=None):
        super().__init__()
        self.setWindowTitle(BRAND)
        self.resize(1290,820)
        self.transitions=([],[])
        self.selected_id=None
        self.deck_positions={}
        self.sea=None
        self.surf=Surf(self)
        self.setMinimumSize(980,680)
        self.s={}
        self.page="overview"
        self.param=None
        self.query=""
        self.filter="All"
        self.buffer=bytearray()
        self.busy=self.closing=self.failed=False
        self.callback=None
        self.consent_pending=None
        self.last=time.monotonic()
        self.worker=C.QProcess(self)
        self.worker.setWorkingDirectory(str(ROOT))
        self.worker.readyReadStandardOutput.connect(self.receive)
        self.worker.readyReadStandardError.connect(lambda:self.worker.readAllStandardError())
        self.worker.finished.connect(self.stopped)
        self.worker.errorOccurred.connect(self.process_error)
        command=engine or sys.executable
        if Path(command).name.lower()=="pythonw.exe":
            command=str(Path(command).with_name("python.exe"))
        self.worker.start(command,["-E","-s","-B",str(ROOT/"engine.py")])
        self.layout_root=box(style="surface",gap=0)
        self.setCentralWidget(self.layout_root.parentWidget())
        self.body=put(self.layout_root,W.QWidget(),1)
        self.content=W.QVBoxLayout(self.body)
        self.content.setContentsMargins(0,0,0,0)
        self.content.setSpacing(0)
        self.note=label(self.layout_root,"Opening hushcrew…",13,INK,True,True)
        self.note.setStyleSheet("padding:10px 18px;background:#164037;color:#9bf2d9;")
        self.note.hide()
        self.splash()
        shortcut=getattr(G,"QShortcut",None) or W.QShortcut
        for key,fn in (("Ctrl+1",lambda:self.go("overview")),("Ctrl+2",lambda:self.go("chat")),("Ctrl+N",self.new_case),("Ctrl+L",self.lock),("Ctrl+K",self.search),
                       ("Ctrl+,",lambda:self.go("settings")),("Ctrl+R",lambda:self.send("state"))):
            sc=shortcut(G.QKeySequence(key),self)
            sc.activated.connect(lambda callback=fn:self.shortcut(callback))
        if sys.platform=="darwin":
            menu=self.menuBar().addMenu("Workspace")
            for key,text,_ in NAV:
                action=menu.addAction(text)
                action.triggered.connect(lambda _checked=False,k=key:self.shortcut(lambda:self.go(k)))
            help_menu=self.menuBar().addMenu("Help")
            help_menu.addAction("hushcrew Help").triggered.connect(
                lambda:show_text(self,"Desktop help",(ROOT/"documents"/"HELP.md").read_text(encoding="utf-8")))
        self.feed_report=None
        self.inbox_timer=C.QTimer(self)
        self.inbox_timer.timeout.connect(self.poll_alerts)
        self.inbox_timer.start(30000)
        self.expiry=C.QTimer(self)
        self.expiry.timeout.connect(self.expire)
        self.expiry.start(10000)
        self.send("state",done=self.initial)

    def shortcut(self,fn):
        if self.s.get("profile") and not self.busy: fn()
    def theme_button(self,parent):
        def toggle():
            mode="light" if dark_mode() else "dark"
            C.QSettings("rahasec","hushcrew").setValue("theme",mode)
            appearance(W.QApplication.instance(),mode)
            control.setText("Light mode" if dark_mode() else "Dark mode")
        control=button(parent,"Light mode" if dark_mode() else "Dark mode",toggle)
    def poll_alerts(self):
        if self.busy or self.closing or W.QApplication.activeModalWidget():return
        watching=self.s.get("operations",{}).get("enabled")
        if not watching and not any(f["enabled"] for f in self.s.get("alertSources",[])):return
        if time.monotonic()-self.last>=3550:return
        if any(e.isModified() or e.hasFocus() and e.text() for e in self.body.findChildren(W.QLineEdit)):return
        def finished(r):
            if r.get("synced"):
                if self.page in ("overview","integrations","cases","runs","history"): self.render()
                return
            self.feed_report=r["report"]
            if r.get("case") or self.page=="integrations":self.render()
        self.send("syncWatch" if watching else "pollAlerts",done=finished)
    def expire(self):
        if not self.s.get("locked",False) and not self.busy and time.monotonic()-self.last>=3600:
            if W.QApplication.activeModalWidget():
                W.QApplication.activeModalWidget().reject()
            self.lock()
    def lock(self):
        self.query=""
        self.param=None
        self.filter="All"
        self.surf.stop()
        self.feed_report=None
        self.send("lock")
    def splash(self):
        stage=box(self.content,pad=65)
        stage.addStretch()
        brand(stage)
        stage.addStretch()
    def stop_message(self,text):
        if self.failed or self.closing:return
        self.failed=True
        self.note.hide()
        self.s={}
        self.reset()
        b=box(self.content,pad=60)
        b.addStretch()
        brand(b)
        title(b,"Couldn’t start your workspace")
        small(b,text)
        button(b,"Close",self.close,"primary")
        b.addStretch()
    def process_error(self,*args):
        self.stop_message("The local engine failed to start. Check that the installation is complete.")
    def stopped(self,*args):
        self.receive()
        self.stop_message("The engine stopped. Reopen the app and check the latest case before retrying.")
    def closeEvent(self,event):
        if self.busy and self.s and not self.failed:
            if W.QMessageBox.question(self,"Close hushcrew?","An operation is in progress. Closing now may interrupt it. Close anyway?")!=W.QMessageBox.Yes:
                event.ignore()
                return
        self.closing=True
        self.surf.stop()
        self.worker.closeWriteChannel()
        if not self.worker.waitForFinished(1400):
            self.worker.terminate()
            if not self.worker.waitForFinished(600):
                self.worker.kill()
                self.worker.waitForFinished(900)
        self.s={}
        event.accept()
    def send(self,action,data=None,done=None):
        if self.busy or self.closing or self.failed: return
        payload=dict(data or {})
        if action not in ("state","unlock","lock"):
            payload["rev"]=self.s.get("rev")
        self.busy=True
        self.command=action
        self.callback=done
        self.body.setEnabled(False)
        self.note.setText({"unlock":"Opening your encrypted workspace…","state":"Loading your local workspace…",
           "connect":"Opening the provider’s consent page…","create":"Assigning your case…","teamReview":"Review in progress…"}.get(action,"Working…"))
        if action not in ("pollAlerts","syncWatch"):self.note.show()
        self.outgoing=dict(action=action,data=payload)
        self.worker.write((json.dumps(self.outgoing)+"\n").encode("utf-8"))
    def receive(self):
        self.buffer.extend(bytes(self.worker.readAllStandardOutput()))
        while b"\n" in self.buffer:
            raw,_,self.buffer=self.buffer.partition(b"\n")
            if self.closing: continue
            try: msg=json.loads(raw)
            except ValueError:
                self.stop_message("Unexpected engine response. Please relaunch hushcrew.")
                return
            if "fatal" in msg:
                self.stop_message(msg["fatal"])
            elif "consent" in msg:
                self.consent_pending=msg["consent"]
            elif msg.get("stage") and self.busy:
                stage=msg["stage"]
                self.note.show()
                self.note.setText(stage.get("agent","Crew")+"  ·  "+stage.get("phase","Working"))
                if self.sea is not None:self.sea.live=stage.get("role")
                for sprite in self.body.findChildren(Sprite):
                    sprite.action=ROLES[sprite.role]==stage.get("role")
            elif "result" in msg:
                result=msg["result"]
                if result.get("approval"):
                    choice=W.QMessageBox.question(self,"Confirm workspace change",result["summary"],
                        W.QMessageBox.StandardButton.Yes|W.QMessageBox.StandardButton.No,W.QMessageBox.StandardButton.No)
                    if choice==W.QMessageBox.StandardButton.Yes:
                        self.worker.write((json.dumps(dict(self.outgoing,approval=result["approval"]))+"\n").encode("utf-8"))
                        continue
                    result={"error":"Cancelled. No change was made."}
                self.outgoing=None
                self.busy=False
                self.body.setEnabled(True)
                self.note.hide()
                cb=self.callback
                self.callback=None
                if self.command not in ("pollAlerts","syncWatch"):self.last=time.monotonic()
                old={a["id"]:a for a in self.s.get("agents",[]) if a["active"]}
                if "state" in result: self.s=result["state"]
                elif "locked" in result or "rev" in result:self.s=result
                if self.sea is not None:self.sea.live=None
                if old and self.s.get("profile") and not result.get("error"):
                    new={a["id"]:a for a in self.s["agents"] if a["active"]}
                    arrivals=[k for k in new if k not in old]
                    departures=[a for k,a in old.items() if k not in new]
                    if arrivals or departures:
                        self.transitions=(arrivals,departures)
                        if arrivals:self.selected_id=arrivals[0]
                if result.get("error"):
                    if self.s.get("locked") and self.page!="login":self.render()
                    self.error(result["error"])
                elif self.command in ("hire","dismiss","replace"):self.go("ship" if self.page=="ship" else "team")
                elif cb: cb(result)
                else: self.render()
            if self.consent_pending is not None and not self.busy:
                ok=self.consent_pending
                self.consent_pending=None
                self.send("state",done=lambda r,success=ok:self.finished_plan(success))
    def finished_plan(self,ok):
        self.render()
        if ok and not self.s.get("locked"):self.models("plan")
        else:self.error("The sign-in was not completed. Select another connection or try again.")
    def initial(self,result):
        self.page="overview"
        self.filter="All"
        self.query=""
        if self.s.get("profile") and self.s["studio"]["guide"]>=0:
            self.page=GUIDE[self.s["studio"]["guide"]][0]
        self.render()
    def error(self,text):
        W.QMessageBox.warning(self,BRAND,text)
    def reset(self):
        self.sea=None
        while self.content.count():
            child=self.content.takeAt(0).widget()
            if child:
                child.hide()
                child.setParent(None)
                child.deleteLater()
    def go(self,page,param=None):
        self.page=page
        self.param=param
        self.render()
    def guide(self,n):
        self.send("guide",{"step":n},lambda r:self.go(GUIDE[n][0] if n>=0 else "overview"))
    def guide_box(self,body):
        step=self.s["studio"]["guide"]
        if step<0 or self.page!=GUIDE[step][0]:return
        key,head,copy=GUIDE[step]
        bar=box(body,"guide",15,6)
        top=row(bar)
        label(top,f"GUIDE   {step+1} / 8     ·     {head}",13,PURPLE,True)
        top.addStretch()
        button(top,"Skip",lambda:self.guide(-1),"link")
        if step>0:button(top,"Back",lambda:self.guide(step-1))
        button(top,"Next" if step<7 else "Finish",lambda:self.guide(step+1 if step<7 else -1),"primary")
        label(bar,copy,14,INK,False,True)
    def search(self):
        self.page="cases"
        self.filter="All"
        self.render()
        self.searchbox.setFocus()
        self.searchbox.selectAll()
    def render(self):
        self.reset()
        if self.s.get("locked",False):
            self.surf.stop()
            self.selected_id=None
            self.deck_positions.clear()
            self.transitions=([],[])
            self.page="login"
            self.login()
            return
        art["paused"]=self.s["studio"]["paused"]
        if not self.s.get("profile"):
            self.onboard()
            return
        if self.page in ("login","setup"):self.page="overview"
        if self.page=="ship":
            self.show_ship()
            return
        stage=row(self.content,gap=0)
        side=box(stage,"sidebar",(13,14,13,11),2)
        side.parentWidget().setFixedWidth(207)
        label(side,"  hushcrew",23,INK,True)
        label(side,"    by rahasec",12,MUTED)
        side.addSpacing(15)
        current={"case":"cases","agent":"team","notes":"team","connections":"market"}.get(self.page,self.page)
        for key,text,icon in NAV:
            if key in ("overview","learning"):
                if key=="learning": side.addSpacing(14)
                section=label(side,"   "+("Workspace" if key=="overview" else "Manage"),12,MUTED,True)
                section.setMinimumHeight(23)
            button(side,"   "+text,lambda k=key:self.go(k),"selected" if key==current else "nav")
        side.addStretch()
        button(side,"   Quick guide",lambda:self.guide(0),"nav")
        button(side,"   Lock workspace",self.lock,"nav")
        side.addSpacing(3)
        label(side,"    "+PROVIDERS[self.s["provider"]],12,MUTED)
        panel=box(stage,stretch=1,gap=0)
        head=row(panel,style="top",pad=(30,15,30,15),gap=13)
        label(head,short(self.s["profile"]["company"],30),14,INK,True)
        if current!="overview":
            label(head,"/   "+next((t for k,t,i in NAV if k==current),"hushcrew"),14,MUTED)
        head.addStretch()
        self.theme_button(head)
        button(head,"  Find cases   "+("⌘ K" if sys.platform=="darwin" else "Ctrl K"),self.search,"link")
        button(head,"New case",self.new_case,"primary")
        body=scroll(panel)
        self.guide_box(body)
        getattr(self,self.page)(body)
        body.addStretch()

    def welcome(self,header="Local workspace",illustrated=False):
        view=row(self.content,gap=0)
        view.addStretch(10 if illustrated else 1)
        group=box(view,gap=0,stretch=43 if illustrated else 0)
        if not illustrated:
            group.parentWidget().setFixedWidth(490)
        group.addStretch()
        if illustrated:
            brand(group)
            group.addSpacing(34)
        form=box(group,gap=13)
        form.parentWidget().setMaximumWidth(475)
        intro=row(form)
        label(intro,header,13,PURPLE,True,True,1)
        self.theme_button(intro)
        group.addStretch()
        if illustrated:
            view.addStretch(1)
            put(view,EntryArt(),46)
        else:
            view.addStretch(1)
        return form
    def login(self):
        exists=self.s["exists"]
        restore=self.s.get("restore",False)
        b=self.welcome("Private workspace" if exists else "Local workspace",True)
        label(b,"Restore workspace" if restore else "Welcome back" if exists else "Create your workspace",32,INK,True,True)
        small(b,"Found restore.hcrew. Enter its original passphrase. Connections and monitoring will be off." if restore else "Unlock the encrypted workspace on this computer." if exists else
              "Choose a passphrase of 10 or more characters. Keep it safe. There’s no recovery key.")
        b.addSpacing(8)
        label(b,"Passphrase",13,INK,True)
        pw=edit(b,hint="Enter passphrase",secret=True)
        pw.setObjectName("password")
        pw.setMaxLength(512)
        if not exists:
            label(b,"Confirm passphrase",13,INK,True)
            again=edit(b,hint="Repeat passphrase",secret=True)
            again.setObjectName("confirm")
            again.setMaxLength(512)
            pw.returnPressed.connect(again.setFocus)
        def unlock():
            if not exists and pw.text()!=again.text():
                self.error("The two passphrases don’t match.")
                return
            self.send("unlock",dict(create=not exists,password=pw.text(),restore=restore),self.initial)
        (pw if exists else again).returnPressed.connect(unlock)
        b.addSpacing(6)
        button(b,"Restore workspace" if restore else "Unlock workspace" if exists else "Create workspace",unlock,"primary")
        b.addStretch()
        small(b,"Opening your existing Wardline workspace." if workspace_dir().name==".wardline" else "Private to this account  ·  Stored on this device")
        pw.setFocus()

    def onboard(self,backstep=None):
        self.page="setup"
        s=self.s
        a=self.chief()
        if not s["provider"]:
            b=self.welcome("Model connection",True)
            label(b,"Connect your team",32,INK,True,True)
            small(b,"Guided mode uses local templates. A connected model receives the context needed for each request and may cost money.")
            self.provider_buttons(b)
            button(b,"Lock workspace",self.lock,"link")
        elif not s["studio"]["named"]:
            b=self.welcome("Your team")
            label(b,"Name your security chief",23,INK,True,True)
            small(b,"Your chief will assign reviews, bring in specialists and answer questions about your queue.")
            label(b,"Name",13,INK,True)
            name=edit(b,"Lora")
            name.setObjectName("chiefName")
            name.selectAll()
            name.setFocus()
            label(b,"Voice",13,INK,True)
            voice=select(b,["Calm","Coach","Direct","Analytical"])
            label(b,"Suit",13,INK,True)
            suit=select(b,dict(enumerate(SUITS)),0)
            sprite=put(b,Sprite("chief",0,56))
            suit.currentIndexChanged.connect(lambda n:(setattr(sprite,"suit",n),sprite.update()))
            b.addStretch()
            def identify():
                self.send("identify",dict(id=a["id"],name=name.text(),voice=voice.currentData(),
                    color=suit.currentData(),soul=a["persona"]["soul"],user=""))
            button(b,"Meet my chief",identify,"primary")
            name.returnPressed.connect(identify)
        else:
            step=s["studio"]["step"] if backstep is None else backstep
            draft=s["onboarding"]
            prompts=["What should I call you?","What’s your role?","What’s your company called?",
                     "What does your company do?","What should we focus on first?",draft.get("question","")]
            keys=["name","job","company","business","focus","detail"]
            b=self.welcome(short(a["name"],20)+"    /    "+str(step+1)+" of 6")
            bar=put(b,W.QProgressBar())
            bar.setRange(0,6)
            bar.setTextVisible(False)
            bar.setValue(step+1)
            bar.setFixedHeight(6)
            q=prompts[step]
            label(b,q,21 if len(q)<90 else 15,INK,True,True)
            small(b,"Use a short description. Leave out secrets and personal records.")
            value=draft.get(keys[step],"")
            answer=edit(b,value) if step<3 else area(b,value,95)
            answer.setObjectName("response")
            answer.setFocus()
            def submit():
                val=getvalue(answer)
                if step<4:self.send("intake",dict(step=step,value=val))
                elif step==4:self.send("question",dict(draft,focus=val))
                else:self.send("profile",dict(draft,detail=val),self.initial)
            b.addStretch()
            foot=row(b)
            if step>0:
                def back():
                    self.reset()
                    self.onboard(step-1)
                button(foot,"Back",back)
            foot.addStretch()
            button(foot,"Continue" if step<5 else "Open my desk",submit,"primary")
            if step<3: answer.returnPressed.connect(submit)

def main(engine=None):
    if sys.platform=="win32":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("rahasec.hushcrew.desktop")
    app=W.QApplication([sys.argv[0]])
    app.setApplicationName("hushcrew")
    app.setApplicationDisplayName(BRAND)
    app.setOrganizationName("rahasec")
    if hasattr(app,"setDesktopFileName"): app.setDesktopFileName("hushcrew")
    theme(app)
    desk=Desk(engine)
    desk.show()
    return app.exec() if hasattr(app,"exec") else app.exec_()


def cli():
    sys.exit(main(sys.argv[2] if len(sys.argv)==3 and sys.argv[1]=="--engine" else None))

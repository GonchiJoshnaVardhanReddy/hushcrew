"""hushcrew by rahasec | Native Qt desktop. No WebView and no dashboard server."""
import os, time
from widgets import *
from pages import Pages, CLOSED, short
from start import workspace_dir
from ocean import Surf
from voyage import ShipPages, Sea

BRAND="hushcrew by rahasec"
NAV=[
 ("overview","Overview","LayoutDashboard"),
 ("chat","Chief chat","MessageSquareText"),
 ("cases","Cases","FolderOpen"),
 ("team","Security team","UsersRound"),
 ("learning","Learning","BrainCircuit"),
 ("market","Marketplace","Boxes"),
 ("runs","Agent runs","Activity"),
 ("history","Activity log","History"),
 ("settings","Settings","Settings2")]
GUIDE=[
 ("overview","Your desk","Desk is for casework. Ship opens your interactive crew. Finish the tour to board, then click a sailor and a spot on deck."),
 ("chat","Ask your chief","Ask about the team, monthly budget or queue. Delegate starts a team review."),
 ("team","Meet your crew","Inspect the ten roles. Set a name, suit, writing style, notes and tool access for each active appointment."),
 ("cases","Review the evidence","Open a case to check the brief, ask for a second opinion and grade results. You sign off on decisions."),
 ("learning","Coach the team","Review proposed checks before they become reusable. Three confirmed material errors trigger a replacement."),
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
        self.deck_first=True
        self.setMinimumSize(980,680)
        self.s={}
        self.page="overview"
        self.param=None
        self.query=""
        self.filter="All"
        self.buffer=bytearray()
        self.busy=self.closing=self.failed=False
        self.callback=None
        self.discarded=None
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
        for key,fn in (("Ctrl+1",lambda:self.go("ship")),("Ctrl+2",lambda:self.go("overview")),("Ctrl+N",self.new_case),("Ctrl+L",self.lock),("Ctrl+K",self.search),
                       ("Ctrl+,",lambda:self.go("settings")),("Ctrl+R",lambda:self.send("state"))):
            sc=shortcut(G.QKeySequence(key),self)
            sc.activated.connect(lambda callback=fn:self.shortcut(callback))
        if sys.platform=="darwin":
            menu=self.menuBar().addMenu("Workspace")
            for key,text,_ in NAV:
                action=menu.addAction(text)
                action.triggered.connect(lambda checked=False,k=key:self.shortcut(lambda:self.go(k)))
            help_menu=self.menuBar().addMenu("Help")
            help_menu.addAction("hushcrew Help").triggered.connect(
                lambda:show_text(self,"Desktop help",(ROOT/"HELP.md").read_text(encoding="utf-8")))
        self.expiry=C.QTimer(self)
        self.expiry.timeout.connect(self.expire)
        self.expiry.start(10000)
        self.send("state",done=self.initial)

    def shortcut(self,fn):
        if self.s.get("profile") and not self.busy: fn()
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
        self.send("lock")
    def splash(self):
        sailors=[{"id":r,"name":r,"role":r,"persona":{"color":i}} for i,r in enumerate(ROLES[:4])]
        put(self.content,Sea(sailors,mode="loading"),1)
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
        self.note.show()
        self.worker.write((json.dumps(dict(action=action,data=payload))+"\n").encode("utf-8"))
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
                self.note.setText(stage.get("agent","Crew")+"  ·  "+stage.get("phase","Working"))
                if self.sea is not None:self.sea.live=stage.get("role")
                for sprite in self.body.findChildren(Sprite):
                    sprite.action=ROLES[sprite.role]==stage.get("role")
            elif "result" in msg:
                result=msg["result"]
                self.busy=False
                self.body.setEnabled(True)
                self.note.hide()
                cb=self.callback
                self.callback=None
                self.last=time.monotonic()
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
                elif self.command in ("hire","dismiss","replace"):self.go("ship")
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
        self.page="ship" if self.deck_first else "overview"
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
        if page in ("ship","overview"):self.deck_first=page=="ship"
        self.param=param
        self.render()
    def guide(self,n):
        self.send("guide",{"step":n},lambda r:self.go(GUIDE[n][0] if n>=0 else "ship"))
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
        if self.page in ("login","setup"):self.page="ship"
        if self.page=="ship":
            self.show_ship()
            return
        stage=row(self.content,gap=0)
        side=box(stage,"sidebar",(13,19,13,15),4)
        side.parentWidget().setFixedWidth(207)
        brand(side,True)
        side.addSpacing(24)
        current={"case":"cases","agent":"team","notes":"team","connections":"market"}.get(self.page,self.page)
        for key,text,icon in NAV:
            if key in ("overview","learning"):
                if key=="learning": side.addSpacing(14)
                section=label(side,"   "+("WORKSPACE" if key=="overview" else "MANAGE"),11,"#8494b8",True)
                section.setMinimumHeight(23)
            button(side,"   "+text,lambda k=key:self.go(k),"selected" if key==current else "nav",icon)
        side.addStretch()
        button(side,"   Quick guide",lambda:self.guide(0),"nav","CircleHelp")
        button(side,"   Lock workspace",self.lock,"nav","LockKeyhole")
        side.addSpacing(3)
        label(side,"    LOCAL  /  0.6.0",11,"#8292b4",True)
        panel=box(stage,stretch=1,gap=0)
        head=row(panel,style="top",pad=(30,15,30,15),gap=13)
        label(head,next((t for k,t,i in NAV if k==current),"hushcrew"),17,INK,True)
        head.addStretch()
        self.switcher(head,False)
        head.addStretch()
        button(head,"  Find cases   "+("⌘ K" if sys.platform=="darwin" else "Ctrl K"),self.search,"","Search")
        button(head,"＋  New case",self.new_case,"primary")
        body=scroll(panel)
        self.guide_box(body)
        getattr(self,self.page)(body)
        body.addStretch()

    def welcome(self,header="LOCAL WORKSPACE"):
        view=row(self.content,pad=24,gap=18)
        view.addStretch()
        left=box(view,"sidebar",(27,30,27,28),16)
        left.parentWidget().setStyleSheet("QFrame#sidebar{border-radius:20px;}")
        left.parentWidget().setFixedSize(442,538)
        brand(left,True)
        left.addStretch()
        person=self.chief() if self.s.get("agents") else {"role":"chief","persona":{"color":0}}
        crew=[dict(person,id="lead",name="Captain")]+[dict(id=r,name=r,role=r,persona={"color":i}) for i,r in enumerate(ROLES[1:5],1)]
        if header=="MEET YOUR CREW":
            avatar(left,person,216,True,True)
        else:
            preview=Sea(crew,mode="preview",paused=art["paused"])
            preview.setFixedSize(386,286)
            put(left,preview)
        label(left,"Welcome aboard.",27,"white",True)
        label(left,"Your crew reviews the evidence. You make the call.",14,ICE,False,True)
        left.addStretch()
        right=box(view,"card",32,13)
        right.parentWidget().setFixedSize(444,538)
        label(right,header,12,PURPLE,True)
        view.addStretch()
        return right
    def login(self):
        exists=self.s["exists"]
        b=self.welcome()
        label(b,"Welcome back" if exists else "Create your workspace",25,INK,True,True)
        small(b,"Unlock the encrypted workspace on this computer." if exists else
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
            self.send("unlock",dict(create=not exists,password=pw.text()),self.initial)
        (pw if exists else again).returnPressed.connect(unlock)
        b.addSpacing(6)
        button(b,"Unlock workspace" if exists else "Create workspace",unlock,"primary")
        b.addStretch()
        small(b,"Opening your existing Wardline workspace." if workspace_dir().name==".wardline" else "Private to this account  ·  Stored on this device")
        pw.setFocus()

    def onboard(self,backstep=None):
        self.page="setup"
        s=self.s
        a=self.chief()
        if not s["studio"]["named"]:
            b=self.welcome("MEET YOUR CREW")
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
            sprite=self.body.findChild(Sprite)
            suit.currentIndexChanged.connect(lambda n:(setattr(sprite,"suit",n),sprite.update()))
            b.addStretch()
            def identify():
                self.send("identify",dict(id=a["id"],name=name.text(),voice=voice.currentData(),
                    color=suit.currentData(),soul=a["persona"]["soul"],user=""))
            button(b,"Meet my chief",identify,"primary")
            name.returnPressed.connect(identify)
        elif not s["provider"]:
            b=self.welcome("CONNECTION")
            label(b,"How should we work?",24,INK,True,True)
            small(b,"Guided mode uses local templates. A connected model receives the context needed for each request and may cost money.")
            self.provider_buttons(b)
            b.addStretch()
        else:
            step=s["studio"]["step"] if backstep is None else backstep
            draft=s["onboarding"]
            prompts=["What should I call you?","What’s your role?","What’s your company called?",
                     "What does your company do?","What should we focus on first?",draft.get("question","")]
            keys=["name","job","company","business","focus","detail"]
            b=self.welcome(short(a["name"],20)+"    /    "+str(step+1)+" OF 6")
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

if __name__=="__main__":
    sys.exit(main(sys.argv[2] if len(sys.argv)==3 and sys.argv[1]=="--engine" else None))

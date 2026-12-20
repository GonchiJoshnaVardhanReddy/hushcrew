"""An interactive, painted 3D ship in a native Qt widget."""
import time,math
from math import sin,cos,hypot
from hushcrew.desktop.widgets import (
    C, G, W, Qt, ROLES, art, avatar, box, brand, button, label, put, row,
    scroll, sep, small,
)
from hushcrew.desktop.ocean import Hull,backdrop,water,atmosphere,daylight,pt,rect,line,disc,rgba,poly
from hushcrew.desktop.models import character
from hushcrew.agents.progression import LEVELS,GEAR,DYES,LIGHTS,WEATHER,progress,options

BERTHS=[(-1.68,-.46),(1.56,.59),(.53,-1.03),(-2.76,.59),(2.77,-.5),(-.02,.71),
        (-2.77,-.84),(1.64,-.88),(-1.28,.96),(2.89,.8)]
COVE="#0f191f"
CORAL="#ff805e"
FOAM="#73dfca"
FROST="#fff1d9"
def compact(t,n=17):
    return t if len(t)<=n else t[:n-1]+"…"
def text_on(p,x,y,txt,size,color,bold=True):
    font=p.font()
    font.setPixelSize(int(size))
    font.setBold(bold)
    p.setFont(font)
    p.setPen(G.QColor(color))
    p.drawText(pt(x,y),txt)
def balloon(p,x,y,txt,selected):
    f=p.font();f.setPixelSize(12);f.setBold(True);p.setFont(f)
    w=p.fontMetrics().horizontalAdvance(txt)+21
    x=max(w/2+4,min(p.device().width()-w/2-4,x))
    p.setPen(Qt.NoPen)
    col=G.QColor(FROST if selected else COVE)
    p.setBrush(col)
    p.drawRoundedRect(rect(x-w/2,y-24,w,24),8,8)
    poly(p,col,[(x-5,y-1),(x+5,y-1),(x,y+5)])
    text_on(p,x-w/2+10,y-8,txt,12,COVE if selected else FROST)

class Sea(W.QWidget):
    selected=C.Signal(str)
    activity=C.Signal(str)
    def __init__(self,people=None,prefs=None,mode="ship",paused=False,selected=None,positions=None):
        super().__init__()
        self.mode=mode
        self.paused=paused
        self.prefs=prefs or options({})
        self.t=0.
        self.choice=selected
        self.yaw=.32
        self.zoom=1.
        self.live=None
        self.bubble={}
        self.key=None
        self.hull=None
        self.people={p["id"]:p for p in (people or [])}
        self.actors={}
        self.hover=None
        self.drag=None
        self.hits=[]
        self.last=time.monotonic()
        self.stored=positions if positions is not None else {}
        if self.people and self.choice not in self.people:self.choice=next(iter(self.people))
        for i,key in enumerate(self.people):
            home=BERTHS[i]
            pos=self.stored.get(key,home)
            def nearest(p):
                return min((hypot(p[0]-q["pos"][0],p[1]-q["pos"][1]) for q in self.actors.values()),default=10)
            if nearest(pos)<.65:
                pos=max(BERTHS,key=nearest)
                home=pos
            self.stored[key]=pos
            self.actors[key]=dict(pos=pos,home=home,goal=None,face=0,pose="",until=0,
                                  index=i,wait=4+i*1.27,asleep=False,meeting=None,leaving=False)
        self.clock=C.QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.clock.start(45 if mode in ("ship","loading") else 66)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus if mode=="ship" else Qt.NoFocus)
        self.setAccessibleName("Ship deck. Select a crew member and click a destination, or use arrow keys.")
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Expanding)
    def tick(self):
        now=time.monotonic()
        dt=min(.14,now-self.last)
        self.last=now
        if self.paused or not self.isVisible() or self.window().isMinimized():return
        self.advance(dt)
        self.update()
    def advance(self,dt):
        self.t+=dt
        for key,actor in list(self.actors.items()):
            x,y=actor["pos"]
            goal=actor["goal"]
            if goal is not None:
                dx,dy=goal[0]-x,goal[1]-y
                length=hypot(dx,dy)
                stride=dt*1.87
                if length<=stride:
                    actor.update(pos=goal,goal=None,face=0,wait=self.t+9)
                    if actor["leaving"]:
                        self.stored.pop(key,None)
                        self.bubble.pop(key,None)
                        del self.actors[key]
                        self.people.pop(key,None)
                        continue
                    self.arrive(key)
                else:
                    actor["pos"]=x+stride*dx/length,y+stride*dy/length
                    actor["face"]=(-2 if dx>0 else 2) if abs(dx)>.135 else 0
                if not actor["leaving"]:self.stored[key]=actor["pos"]
            elif self.mode=="ship" and not actor["asleep"] and actor["wait"]<self.t and actor["until"]<self.t:
                i=actor["index"]
                # Short independent patrols keep the central walkway open.
                if key!=self.choice and int(self.t/4+i)%3==0:
                    hx,hy=actor["home"]
                    dest=(hx+.32*cos(self.t+i),hy+.12*sin(self.t+i))
                    if all(k==key or hypot(q["pos"][0]-dest[0],q["pos"][1]-dest[1])>.75 for k,q in self.actors.items()):
                        actor["goal"]=dest
                else:actor.update(pose="work",until=self.t+2.4)
                actor["wait"]=self.t+7+(i*1.7)%5
    def arrive(self,key):
        a=self.actors[key]
        peer=a["meeting"]
        a["meeting"]=None
        if peer in self.actors:
            other=self.actors[peer]
            d=1 if a["pos"][0]>other["pos"][0] else -1
            a.update(pose="deliver",until=self.t+3.7,face=d,wait=self.t+7)
            other.update(pose="talk",until=self.t+3.7,face=-d,asleep=False,wait=self.t+8)
            self.say(key,"All set for the watch?",2)
            if not self.paused:self.bubble[peer]=(self.t+2.08,self.t+4.3,"Aye, ready!")
            self.activity.emit("Crew greeting   ·   No case was sent")
        else:
            a.update(pose="greet",until=self.t+1.1)
            if key==self.choice:self.activity.emit("On deck")
    def say(self,key,text,duration=2.2):
        if not self.paused:self.bubble[key]=(self.t,self.t+duration,text)
        self.update()
    def select(self,key):
        if key not in self.actors or self.actors[key]["leaving"]:return
        self.choice=key
        a=self.actors[key]
        a.update(face=0,wait=self.t+8)
        if a["asleep"]:self.react("wake")
        self.selected.emit(key)
        self.update()
    def react(self,kind):
        if self.choice not in self.actors:return
        a=self.actors[self.choice]
        a.update(pose=kind,until=self.t+2.55,wait=self.t+7,goal=None,meeting=None,face=0,asleep=kind=="sleep")
        if kind=="sleep":msg="Taking five…"
        elif kind=="wake":msg="Back on deck!"
        elif kind=="cheer":msg="All hands!"
        else:msg="Ahoy!"
        self.say(self.choice,msg)
        self.activity.emit(msg)
    def move_to(self,x,y,peer=None):
        a=self.actors[self.choice]
        if abs(x)>3.44 or abs(y)>min(1.62,width_safe(x)):return False
        if not peer:
            for k,b in self.actors.items():
                if k!=self.choice and not b["leaving"] and hypot(b["pos"][0]-x,b["pos"][1]-y)<.65:
                    self.say(self.choice,"Pick a clear spot")
                    return False
        a.update(goal=(x,y),until=0,meeting=peer,asleep=False)
        self.bubble.pop(self.choice,None)
        self.activity.emit("Walking over" if peer else "Walking to your marker")
        if self.paused:
            a.update(pos=(x,y),goal=None)
            self.stored[self.choice]=a["pos"]
            self.arrive(self.choice)
        self.update()
        return True
    def meet(self,peer):
        if peer not in self.actors or peer==self.choice:return
        b=self.actors[peer]
        b.update(goal=None,meeting=None,wait=self.t+12)
        x,y=b["pos"]
        candidates=[(x+dx,y+dy) for dx,dy in [(1.06,0),(-1.06,0),(.87,.72),(-.87,-.72),(.88,-.78),(-.88,.72)]]
        candidates=[p for p in candidates if abs(p[0])<=3.4 and abs(p[1])<=min(1.62,width_safe(p[0]))]
        def clearance(pt):
            return min((hypot(q["pos"][0]-pt[0],q["pos"][1]-pt[1]) for k,q in self.actors.items() if k!=self.choice),default=5)
        if candidates:self.move_to(*max(candidates,key=clearance),peer=peer)
    def board(self,new,old):
        if self.paused:
            for former in old:self.stored.pop(former["id"],None)
            return
        if old:
            for person in old:
                key=person["id"]
                spot=self.stored.pop(key,(-.1,-.98))
                self.people[key]=person
                self.actors[key]=dict(pos=spot,home=spot,goal=(-4.29,-1.27),face=0,pose="deliver",until=0,
                    index=0,wait=0,asleep=False,meeting=None,leaving=True)
                self.say(key,"Fair winds!",1.45)
        for j,key in enumerate(new):
            if key in self.actors:
                a=self.actors[key]
                a.update(pos=(-3.76,-.95+j*.2),goal=a["pos"])
                self.say(key,"Coming aboard!",1.9)
    def rotate(self,delta):
        self.yaw=round(max(-.4,min(.56,self.yaw+delta)),2)
        self.update()
    def magnify(self,delta):
        self.zoom=max(.73,min(1.19,self.zoom+delta))
        self.update()
    def reset_camera(self):
        self.yaw=.32;self.zoom=1;self.update()
    def hit(self,pos):
        return next((k for k,r in reversed(self.hits) if r.contains(pos)),None)
    def mousePressEvent(self,event):
        if self.mode=="ship":self.drag=(event.pos(),self.yaw)
    def mouseMoveEvent(self,event):
        if self.mode!="ship":return
        if self.drag is not None:
            dx=event.pos().x()-self.drag[0].x()
            if abs(dx)>8:
                self.yaw=round(min(.56,max(-.4,self.drag[1]+round(dx/32)*.08)),2)
                self.update()
            return
        self.hover=self.hit(event.pos())
        self.setCursor(Qt.PointingHandCursor if self.hover else Qt.CrossCursor)
        if self.paused:self.update()
    def leaveEvent(self,event):
        self.hover=None
    def mouseReleaseEvent(self,event):
        if not self.drag or self.mode!="ship" or not self.hull:return
        old=self.drag;self.drag=None
        if (old[0]-event.pos()).manhattanLength()>8:return
        key=self.hit(event.pos())
        if key:
            was_sleeping=self.actors[key]["asleep"]
            if self.actors[key]["leaving"]:return
            self.select(key)
            if not was_sleeping:self.react("greet")
        elif self.choice:
            self.move_to(*self.hull.unproject(event.pos().x(),event.pos().y()))
    def keyPressEvent(self,event):
        if not self.choice:return
        if event.key()==Qt.Key_Space:
            self.react("wake" if self.actors[self.choice]["asleep"] else "greet")
            return
        arrows={Qt.Key_Up:(0,.38),Qt.Key_Down:(0,-.38),Qt.Key_Left:(-.38,0),Qt.Key_Right:(.38,0)}
        if event.key() in arrows:
            a=self.actors[self.choice]
            x,y=a["goal"] or a["pos"]
            dx,dy=arrows[event.key()]
            self.move_to(x+dx,y+dy)
    def wheelEvent(self,event):
        if self.mode=="ship":self.magnify(.06 if event.angleDelta().y()>0 else -.06)
        else:event.ignore()
    def paintEvent(self,event):
        p=G.QPainter(self)
        try:self.draw(p,self.width(),self.height())
        finally:p.end()
    def draw(self,p,w,h):
        if min(w,h)<10:return
        light=daylight(self.prefs["light"])
        weather=self.prefs["weather"]
        if self.key!=(w,h,light):
            self.bg=backdrop(w,h,light);self.key=(w,h,light)
        t=self.t
        p.drawImage(0,0,self.bg)
        water(p,w,h,t,weather)
        zoom=self.zoom if self.mode=="ship" else .67 if self.mode=="loading" else .91
        s=self.hull=Hull(w,h,t,self.prefs["sails"],self.yaw,zoom,self.mode=="loading")
        if self.mode=="loading":s.cy-=h*.065
        s.trace(p);s.layer(p,False)
        k=s.k
        self.hits=[]
        labels=[]
        def depth(key):
            return s.cam.project((*self.actors[key]["pos"],0))[2]
        for key in sorted(self.actors,key=depth):
            a=self.actors[key];person=self.people[key]
            role=person["role"];i=ROLES.index(role)
            x,y=s.screen(*a["pos"])
            f=t*6+a["index"]*1.18
            pose="rest"
            if a["goal"] is not None:pose="walk";f*=1.95
            elif a["asleep"]:pose="sleep"
            elif a["until"]>t:pose=a["pose"]
            elif self.live==role or self.mode!="ship":pose="work" if (int(t)+i)%8<3 else "rest"
            if self.live==role:pose="work"
            if key==self.choice and self.mode=="ship":
                p.setBrush(rgba("#50fcca",45));p.setPen(G.QPen(G.QColor("#94ffdb"),2))
                p.drawEllipse(pt(x,y),.474*k,.247*k)
                if a["goal"] is not None:
                    tx,ty=s.screen(*a["goal"])
                    p.setPen(G.QPen(G.QColor(FOAM),2,Qt.DashLine))
                    p.drawLine(pt(x,y),pt(tx,ty))
                    disc(p,tx,ty,k*.128,k*.079,FOAM)
            disc(p,x,y,k*.339,k*.146,rgba("#321632",97))
            size=k*(1.44 if len(self.actors)<=6 else 1.245)
            frame=int(f)%8 if pose!="rest" else (7 if int(f)%24==4 else int(f*.6)%6)
            face=a["face"] if pose in ("walk","talk","deliver") else 0
            target=rect(x-size*.46,y-size*.934,size*.92,size)
            p.drawImage(target,character(i,person["persona"]["color"],pose,frame,person.get("gear",0),face))
            self.hits.append((key,target.adjusted(size*.14,0,-size*.14,0)))
            if self.mode!="ship":continue
            talk=self.bubble.get(key)
            if talk and talk[0]<=t<talk[1]:labels.append((x,y-size*.99,talk[2],True))
            elif key==self.hover or key==self.choice:
                labels.append((x,y-size*.94,compact(person["name"],16),key==self.choice))
            elif pose=="sleep":labels.append((x,y-size*.93,"Zzz",False))
        s.layer(p,True)
        if light=="Night":p.fillRect(rect(0,0,w,h),rgba("#211a62",34))
        atmosphere(p,w,h,t,weather,light)
        for values in labels:balloon(p,*values)
        if self.mode=="loading":
            text="hushcrew"
            font=p.font();font.setPixelSize(30);font.setBold(True);p.setFont(font)
            text_on(p,(w-p.fontMetrics().horizontalAdvance(text))/2,h*.854,text,30,"#fff4e3")
            font.setPixelSize(13);font.setBold(False);p.setFont(font)
            text="Opening your workspace"+"."*(int(t*3)%4)
            text_on(p,(w-p.fontMetrics().horizontalAdvance(text))/2,h*.902,text,13,"#c1dddb",False)
            line(p,(w/2-87,h*.935),(w/2+87,h*.935),"#1f565b",3)
            line(p,(w/2-87,h*.935),(w/2-87+174*(1-math.exp(-t*1.9)),h*.935),CORAL,3)
def width_safe(x):
    return min(1.55,2-.085*x*x)

class ShipPages:
    def ship_settings(self):
        cfg=options(self.s)
        self.ask_form("Customize your ship",[("ship","Ship name","text",cfg["ship"]),
           ("sails","Sails",DYES,cfg["sails"]),("light","Sky",LIGHTS,cfg["light"]),
           ("weather","Weather",WEATHER,cfg["weather"])],"rigging",
           "Changing weather rotates every 40 seconds. Local time follows your computer clock.","Apply")
    def ship_outfit(self,key):
        a=next(a for a in self.s["agents"] if a["id"]==key)
        xp,rank,stamps=progress(self.s,a)
        self.ask_form("Locker   /   "+compact(a["name"]),[
            ("gear","Accessory",{i:GEAR[i] for i in range(rank+1)},a.get("gear",0))],"outfit",
            f"{LEVELS[rank][1]}   ·   {xp} XP\nBadges   ·   "+(", ".join(stamps) or "None yet")+
            "\n\nEach completed run earns 5 XP. A correct grade adds 15 and a good escalation adds 5. Cosmetics never change authority or performance scores.\n\n"+
            "\n".join(f"{pts} XP   ·   {name}   /   {GEAR[i]}" for i,(pts,name) in enumerate(LEVELS)),
            "Equip",dict(id=key))
    def ship_hire(self):
        filled={a["role"] for a in self.s["agents"] if a["active"]}
        roles={r:self.role(r) for r in ROLES if r not in filled}
        if roles:self.ask_form("Bring someone aboard",[("role","Available specialist",roles)],"hire",
                "This fills an active role in your workspace. You can edit their name, tools and voice from Profile.","Hire")
    def toggle_sound(self):
        try:
            if not self.surf.play():self.error("No audio output is available. Linux requires paplay or aplay.")
        except (OSError,RuntimeError):self.error("Could not start ocean audio.")
        self.audio_button.setText("Mute sea" if self.surf.active else "Sea sound")
    def show_ship(self):
        s=self.s
        cfg=options(s)
        active=[a for a in s["agents"] if a["active"]]
        self.page="ship"
        nav=row(self.content,style="top",pad=(20,10,18,10),gap=10)
        brand(nav,True)
        nav.addStretch()
        self.switcher(nav,True)
        nav.addStretch()
        self.audio_button=button(nav,"Mute sea" if self.surf.active else "Sea sound",self.toggle_sound,"flat","Radio")
        button(nav,"Customize",self.ship_settings,"flat","SlidersHorizontal")
        button(nav,"",self.lock,"flat","LockKeyhole").setToolTip("Lock workspace")
        body=row(self.content,gap=0)
        left=box(body,gap=0,stretch=1)
        sea=self.sea=Sea(active,cfg,paused=art["paused"],selected=self.selected_id,positions=self.deck_positions)
        self.selected_id=sea.choice
        put(left,sea,1)
        sea.board(*self.transitions)
        self.transitions=([],[])
        caption=box(style="",gap=4)
        overlay=caption.parentWidget()
        overlay.setParent(sea)
        overlay.setAttribute(Qt.WA_TransparentForMouseEvents)
        label(caption,"YOUR SHIP",10,"#ffd497",True)
        label(caption,compact(cfg["ship"],18),23,FROST,True)
        overlay.adjustSize();overlay.move(24,20)
        tools=row(left,style="top",pad=(12,7,12,7),gap=3)
        for txt,tip,action in [("↶","Rotate toward stern",lambda:sea.rotate(-.12)),("↷","Rotate toward bow",lambda:sea.rotate(.12)),
                    ("−","Zoom out",lambda:sea.magnify(-.08)),("+","Zoom in",lambda:sea.magnify(.08)),("Reset","Reset camera",sea.reset_camera)]:
            button(tools,txt,action,"flat").setToolTip(tip)
        tools.addStretch()
        label(tools,"Select a sailor, then click the deck to walk.",12,"#b5c2c8",False,True)
        tools.addStretch()
        button(tools,"Resume" if sea.paused else "Pause",lambda:self.send("motion",dict(paused=not sea.paused)),"flat","RefreshCw" if sea.paused else "Pause")
        side=box(body,"sidebar",(15,15,15,13),9)
        side.parentWidget().setFixedWidth(295 if self.width()<1100 else 312)
        head=row(side)
        label(head,"On deck",17,FROST,True)
        label(head,f"{len(active)}/10",12,"#92a5ac")
        head.addStretch()
        if len(active)<10:button(head,"Hire",self.ship_hire,"flat","UserPlus")
        members=scroll(side,(0,0,3,0),3)
        self.sailors={}
        for a in active:
            key=a["id"]
            entry=row(members,style="crewRow",pad=(8,4,7,4),gap=10)
            frame=entry.parentWidget()
            self.sailors[key]=frame
            frame.setCursor(Qt.PointingHandCursor)
            frame.setToolTip(self.role(a["role"]))
            avatar(entry,a,40)
            txt=box(entry,gap=1,stretch=1)
            label(txt,compact(a["name"],17),13,"#fcf6e9",True)
            label(txt,self.role(a["role"]),11,"#acbbc2")
            frame.mousePressEvent=lambda event,k=key:sea.select(k)
            frame.setFocusPolicy(Qt.TabFocus)
            frame.setAccessibleName(a["name"]+" · "+self.role(a["role"]))
            frame.keyPressEvent=lambda event,k=key:sea.select(k) if event.key() in (Qt.Key_Return,Qt.Key_Enter,Qt.Key_Space) else event.ignore()
            frame.mouseDoubleClickEvent=lambda event,k=key:self.go("agent",k)
            pts,lvl,stamps=progress(s,a)
            label(entry,"Lv "+str(lvl+1),11,FOAM,True)
            for child in frame.findChildren(W.QWidget):child.setAttribute(Qt.WA_TransparentForMouseEvents)
        if len(active)==1:
            small(members,"Hire a specialist here or create a case in Desk. Your chief can choose who joins.")
        members.addStretch()
        sep(side)
        control=box(side,gap=8)
        def update_actor(key):
            self.selected_id=key
            for k,f in self.sailors.items():
                f.setObjectName("onWatch" if k==key else "crewRow")
                f.style().unpolish(f);f.style().polish(f);f.update()
            while control.count():
                child=control.takeAt(0).widget()
                if child:child.hide();child.deleteLater()
            a=sea.people[key]
            xp,level,awards=progress(s,a)
            profile=row(control,gap=8)
            avatar(profile,a,61,False,True)
            details=box(profile,gap=4,stretch=1)
            label(details,compact(a["name"],15),17,FROST,True)
            label(details,LEVELS[level][1]+"   ·   "+str(xp)+" XP",12,FOAM,True)
            button(profile,"Locker",lambda:self.ship_outfit(key),"link")
            bar=put(control,W.QProgressBar())
            bar.setTextVisible(False);bar.setFixedHeight(4)
            bar.setRange(0,LEVELS[min(3,level+1)][0]);bar.setValue(min(xp,bar.maximum()))
            tasks=[c for c in s["cases"] if c["agent"]==key and c["state"] not in ("Verified","Risk accepted")]
            if a["role"]=="chief":tasks=[c for c in s["cases"] if c["state"] not in ("Verified","Risk accepted")]
            nextwork=f"{len(tasks)} open   ·   "+compact(tasks[0]["title"],24) if tasks else "Standing by for a case"
            self.emote=label(control,nextwork,12,"#ced7da",False,True)
            self.emote.setToolTip(tasks[0]["title"] if tasks else nextwork)
            self.watch_text=nextwork
            play=row(control,gap=4)
            button(play,"Wave",lambda:sea.react("greet"))
            def rest():
                sleeping=sea.actors[key]["asleep"]
                sea.react("wake" if sleeping else "sleep")
                nap.setText("Rest" if sleeping else "Wake")
            self.sleep_toggle=nap=button(play,"Wake" if sea.actors[key]["asleep"] else "Rest",rest)
            others={p["id"]:p["name"] for p in active if p["id"]!=key}
            def greet():
                self.ask_form("Meet a crewmate",[("peer","Walk over to",others)],lambda d:sea.meet(d["peer"]),
                    "A short animated exchange. Case assignments and model usage stay unchanged.","Meet")
            if others:button(play,"Meet",greet)
            else:button(play,"Cheer",lambda:sea.react("cheer"))
            actions=row(control,gap=6)
            button(actions,"Profile",lambda:self.go("agent",key))
            if a["role"]=="chief":
                button(actions,"Chat with "+compact(a["name"],10),lambda:self.go("chat"),"primary")
            elif tasks:button(actions,"Open case",lambda:self.go("case",tasks[0]["id"]),"primary")
            else:button(actions,"New case",self.new_case,"primary")
        sea.selected.connect(update_actor)
        restore=C.QTimer(sea)
        restore.setSingleShot(True)
        restore.timeout.connect(lambda:self.emote.setText(self.watch_text) if self.sea is sea else None)
        def status(msg):
            if self.sea is not sea:return
            self.emote.setText(msg)
            self.sleep_toggle.setText("Wake" if sea.actors[sea.choice]["asleep"] else "Rest")
            restore.start(4200)
        sea.activity.connect(status)
        update_actor(sea.choice)
    def switcher(self,parent,ship):
        modes=row(parent,style="tabs",pad=3,gap=1)
        button(modes,"Ship",lambda:self.go("ship"),"chosen" if ship else "tab")
        button(modes,"Desk",lambda:self.go("overview"),"tab" if ship else "chosen")


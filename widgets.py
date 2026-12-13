"""Shared Qt controls and animated 3D crew for hushcrew by rahasec."""
import sys, json, math
from pathlib import Path
try:
    from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
except ModuleNotFoundError as exc:
    if exc.name!="PySide6": raise
    from PySide2 import QtCore as C, QtGui as G, QtWidgets as W

Qt=C.Qt
ROOT=Path(__file__).resolve().parent
ASSET=ROOT/"static"
DARK="#f6f7fd"
MUTED="#59627a"
INK="#101633"
ICE="#414c67"
LIME="#2450cb"
PURPLE="#294ce5"
ROLES="chief triage analyst lead access evidence quality ai blue policy".split()
SUITS="Coral Ice Lilac Apricot Mint Gold Iris Pink Blue Ember".split()
CSS="""
QWidget{background:transparent;color:#101633;font-size:14px;}
QMainWindow,QDialog,QMessageBox,QWidget#surface{background:#ffffff;}
QFrame#card{background:#ffffff;border:1px solid #e1e5ee;border-radius:9px;}
QFrame#sub{background:#f5f6fc;border-radius:6px;}
QFrame#deep{background:#f4f6ff;border-radius:10px;border:1px solid #e3e8fb;}
QFrame#guide{background:#eef2ff;border:1px solid #dce4ff;border-radius:8px;}
QFrame#sidebar{background:#f4f5fc;border-right:1px solid #e2e5ef;}
QFrame#top{background:#ffffff;border-bottom:1px solid #e2e5ef;}
QFrame#tabs{background:#f3f5fc;border:1px solid #edf1fb;border-radius:8px;}
QFrame#divider{background:#e1e5ee;}
QFrame#onWatch{background:#e2e8ff;border-radius:8px;border:1px solid #ced9ff;}
QFrame#crewRow{border:1px solid transparent;border-radius:8px;}
QFrame#issue:hover,QFrame#crewRow:hover{background:#f6f8ff;}
QFrame#crewRow:focus,QFrame#onWatch:focus{border:1px solid #294ce5;}
QToolTip{background:#252b31;color:#f9f7ef;border:1px solid #41494f;padding:6px;}
QPushButton{border-radius:6px;background:#ffffff;color:#202948;padding:7px 12px;font-weight:bold;border:1px solid #d3d9e7;min-height:17px;font-size:13px;}
QPushButton:hover{background:#f4f6ff;border-color:#b7c4ed;}
QPushButton:focus{border:1px solid #294ce5;}
QPushButton#primary{background:#294ce5;border-color:#294ce5;color:#ffffff;}
QPushButton#primary:hover{background:#173ac5;}
QPushButton#lime{background:#294ce5;border-color:#294ce5;color:#ffffff;}
QPushButton#lime:hover{background:#173ac5;}
QPushButton#link{border:0;color:#2645cc;background:transparent;padding:5px 7px;}
QPushButton#link:hover{background:#eef2ff;}
QPushButton#danger{color:#a43442;background:#fff4f4;border-color:#f1cdd2;}
QPushButton#danger:hover{background:#ffe4e4;}
QPushButton#nav,QPushButton#selected{border:0;padding:8px 11px;text-align:left;color:#343e5b;font-weight:normal;font-size:13px;background:transparent;}
QPushButton#nav:hover,QPushButton#flat:hover,QPushButton#tab:hover{background:#e9edfd;color:#101633;}
QPushButton#selected{background:#dfe5ff;color:#19275e;font-weight:bold;}
QPushButton#tab,QPushButton#chosen{background:transparent;color:#545e78;padding:6px 21px;border:0;border-radius:5px;}
QPushButton#chosen{background:#ffffff;color:#2645cc;}
QPushButton#flat{background:transparent;font-size:13px;color:#415070;padding:6px 9px;border:0;}
QPushButton:disabled{color:#8c93a6;}
QLineEdit,QPlainTextEdit,QSpinBox,QComboBox,QTextEdit{background:#ffffff;border:1px solid #cbd1e0;border-radius:6px;padding:9px 11px;color:#101633;selection-background-color:#294ce5;selection-color:white;}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QSpinBox:focus{border:1px solid #294ce5;}
QComboBox{min-height:19px;}
QComboBox QAbstractItemView,QMenu,QMenuBar{background:#ffffff;color:#101633;selection-background-color:#294ce5;selection-color:#fff5ee;}
QCheckBox{spacing:8px;padding:5px 1px;}
QScrollArea{border:none;background:transparent;}
QScrollBar:vertical{background:transparent;width:9px;margin:0;}
QScrollBar::handle:vertical{background:#c7cee3;border-radius:4px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}
QProgressBar{background:#e2e5ef;border:none;border-radius:2px;height:5px;}
QProgressBar::chunk{background:#2450cb;border-radius:2px;}
"""
art={}
def dark_mode():
    return art.get("theme")=="dark"


def text_color(color):
    if not dark_mode():return color
    return {INK:"#f2f4ff",MUTED:"#b9c2d8",ICE:"#c0ccdf",PURPLE:"#afbcff",
            LIME:"#9bbcff"}.get(color,"#e0e7fa")


def appearance(app,mode):
    art["theme"]=mode
    dark=dark_mode()
    bg="#202636" if dark else "#f8faff"
    ink=text_color(INK)
    muted=text_color(MUTED)
    line="rgba(177,190,222,40)" if dark else "rgba(54,65,95,28)"
    pane="rgba(39,46,66,168)" if dark else "rgba(255,255,255,157)"
    veil="rgba(22,26,40,123)" if dark else "rgba(255,255,255,97)"
    action="#f0f3ff" if dark else "#1a1b24"
    selected="#374867" if dark else "#d9e3fa"
    on="#181b2a" if dark else "#ffffff"
    gradient=("#18192a","#162d3b","#282642") if dark else ("#edeaf9","#e1f1f8","#e5e3fc")
    glass=f"""
QMainWindow,QDialog,QMessageBox,QMenu,QComboBox QAbstractItemView,QMenuBar{{background:{bg};color:{ink};}}
QFrame#surface{{background:qlineargradient(x1:0,y1:0,x2:1,y2:0.9,stop:0 {gradient[0]},stop:0.44 {gradient[1]},stop:1 {gradient[2]});}}
QWidget,QCheckBox{{color:{ink};}}
QFrame#sidebar,QFrame#top{{background:{veil};border-color:{line};}}
QFrame#card,QFrame#sub,QFrame#deep,QFrame#tabs,QFrame#guide{{background:{pane};border:1px solid {line};border-radius:16px;}}
QFrame#divider{{background:{line};}}
QPushButton{{background:{pane};color:{ink};border-color:{line};border-radius:14px;}}
QPushButton#nav,QPushButton#flat,QPushButton#tab{{color:{ink};border-radius:15px;}}
QPushButton#primary,QPushButton#selected,QPushButton#lime{{background:{action};color:{on};border-color:{action};border-radius:15px;}}
QPushButton#link,QPushButton#chosen{{color:{text_color(PURPLE)};}}
QPushButton:hover,QPushButton#nav:hover,QPushButton#tab:hover,QPushButton#flat:hover,QPushButton#link:hover,QPushButton#chosen,QPushButton#primary:hover,QPushButton#lime:hover,QFrame#issue:hover,QFrame#crewRow:hover,QFrame#onWatch{{background:{selected};color:{ink};}}
QLineEdit,QPlainTextEdit,QSpinBox,QComboBox,QTextEdit{{background:{pane};color:{ink};border-color:{line};border-radius:10px;}}
"""
    pal=app.palette()
    for role,value in ((G.QPalette.Window,bg),(G.QPalette.Base,bg),(G.QPalette.Text,ink),
            (G.QPalette.ButtonText,ink),(G.QPalette.Button,bg),(G.QPalette.WindowText,ink),
            (G.QPalette.PlaceholderText,muted)):
        pal.setColor(role,G.QColor(value))
    app.setPalette(pal)
    app.setStyleSheet(CSS+glass)
    for widget in app.allWidgets():
        if isinstance(widget,W.QLabel) and widget.property("ink"):
            widget.setStyleSheet(widget.property("typeStyle").replace("INK",text_color(widget.property("ink"))))


class Honey(W.QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(88,82)
    def paintEvent(self,event):
        p=G.QPainter(self)
        p.setRenderHint(G.QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for q in range(-4,5):
            for r in range(-4,5):
                d=max(abs(q),abs(r),abs(q+r))
                if d>4 or (d==4 and q*r==0):continue
                p.setBrush(G.QColor(["#ffbf34","#ff872a","#fb4039","#ca4977","#aa84b1"][d]))
                x=44+(q+r*.5)*9
                y=41+r*7.8
                p.drawPolygon(G.QPolygonF([C.QPointF(x+4.5*math.sin(i*math.pi/3),y+4.5*math.cos(i*math.pi/3)) for i in range(6)]))
        p.end()


def theme(app):
    app.setStyle("Fusion")
    for weight in ("400Regular","700Bold"):
        key=G.QFontDatabase.addApplicationFont(str(ASSET/("Inter_"+weight+".ttf")))
        if key>=0:
            family=G.QFontDatabase.applicationFontFamilies(key)[0]
            app.setFont(G.QFont(family))
    pal=app.palette()
    for role,hexval in ((G.QPalette.Window,"#ffffff"),(G.QPalette.WindowText,"#101633"),
         (G.QPalette.Base,"#ffffff"),(G.QPalette.Text,"#101633"),(G.QPalette.Button,"#ffffff"),
         (G.QPalette.ButtonText,"#202948"),(G.QPalette.Highlight,"#294ce5"),(G.QPalette.HighlightedText,"#ffffff"),
         (G.QPalette.PlaceholderText,"#747d94")):
        pal.setColor(role,G.QColor(hexval))
    app.setPalette(pal)
    appearance(app,C.QSettings("rahasec","hushcrew").value("theme","light"))
    app.setWindowIcon(G.QIcon(str(ASSET/"hushcrew.png")))
    for n in ("marks","hushcrew","lora-welcome"):
        art[n]=G.QPixmap(str(ASSET/(n+".png")))
    art["folds"]=G.QPixmap(str(ASSET/"folds.jpg"))
    tint=G.QPainter(art["marks"])
    tint.setCompositionMode(G.QPainter.CompositionMode_SourceIn)
    tint.fillRect(0,0,art["marks"].width(),96,G.QColor("#294ce5"))
    tint.end()
    art["names"]=json.loads((ASSET/"marks.json").read_text())
    art["paused"]=False

def mark(name,active=False):
    return G.QIcon(art["marks"].copy(48*art["names"].index(name),48 if active else 0,48,48))

def put(layout,widget,stretch=0,align=None):
    if align is not None: layout.addWidget(widget,stretch,align)
    else: layout.addWidget(widget,stretch)
    return widget

def box(parent=None,style="",pad=0,gap=10,h=False,stretch=0):
    obj=W.QFrame()
    if style: obj.setObjectName(style)
    layout=(W.QHBoxLayout if h else W.QVBoxLayout)(obj)
    layout.setContentsMargins(*((pad,)*4 if isinstance(pad,int) else pad))
    layout.setSpacing(gap)
    if parent is not None: put(parent,obj,stretch)
    else: layout._frame=obj
    return layout

def row(parent,**kw):
    return box(parent,h=True,**kw)

def label(parent,text,size=14,color=INK,bold=False,wrap=False,stretch=0):
    l=W.QLabel()
    l.setTextFormat(Qt.PlainText)
    l.setText(str(text))
    l.setWordWrap(wrap)
    style=f"color:INK;font-size:{size}px;font-weight:{'bold' if bold else 'normal'};"
    l.setProperty("ink",color)
    l.setProperty("typeStyle",style)
    l.setStyleSheet(style.replace("INK",text_color(color)))
    if wrap:
        l.setTextInteractionFlags(Qt.TextSelectableByMouse|Qt.TextSelectableByKeyboard)
        l.setMinimumWidth(50)
        l.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Minimum)
    return put(parent,l,stretch)

def title(parent,text):
    return label(parent,text,17,INK,True,True)

def small(parent,text):
    return label(parent,text,13,MUTED,False,True)

def tag(parent,text,color=PURPLE,bg="#e8edff"):
    t=label(parent,text)
    t.setProperty("ink",None)
    t.setStyleSheet("background:"+bg+";color:"+color+";padding:5px 9px;font-size:12px;font-weight:bold;border-radius:7px;")
    t.setSizePolicy(W.QSizePolicy.Fixed,W.QSizePolicy.Fixed)
    return t

def sep(parent):
    f=W.QFrame()
    f.setObjectName("divider")
    f.setFixedHeight(1)
    put(parent,f)

def button(parent,text,callback,style="",icon=None):
    b=W.QPushButton(text.replace("&","&&"))
    b.setCursor(Qt.PointingHandCursor)
    b.setObjectName(style)
    b.setAutoDefault(False)
    b.clicked.connect(lambda checked=False:callback())
    if icon:
        b.setIcon(mark(icon,style=="selected"))
        b.setIconSize(C.QSize(19,19))
    return put(parent,b)

def edit(parent,value="",hint="",secret=False):
    e=W.QLineEdit()
    e.setText(str(value))
    e.setPlaceholderText(hint)
    if secret: e.setEchoMode(W.QLineEdit.Password)
    return put(parent,e)

def area(parent,value="",height=92,hint=""):
    e=W.QPlainTextEdit()
    e.setPlainText(value)
    e.setPlaceholderText(hint)
    e.setFixedHeight(height)
    return put(parent,e)

def select(parent,values,current=None):
    c=W.QComboBox()
    if not isinstance(values,dict): values={s:s for s in values}
    for key,text in values.items(): c.addItem(text,key)
    if current in values: c.setCurrentIndex(list(values).index(current))
    c.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
    return put(parent,c)

def check(parent,text,on):
    c=W.QCheckBox(text)
    c.setChecked(bool(on))
    return put(parent,c)

def scroll(parent,pad=(32,24,32,32),gap=16):
    viewport=W.QScrollArea()
    viewport.setWidgetResizable(True)
    viewport.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    content=box(pad=pad,gap=gap)
    content.setAlignment(Qt.AlignTop)
    content.parentWidget().setMinimumSize(1,1)
    viewport.setWidget(content.parentWidget())
    put(parent,viewport,1)
    return content

def brand(parent,dark=False):
    r=row(parent,gap=10)
    logo=put(r,W.QLabel())
    logo.setPixmap(art["hushcrew"].scaled(36,36,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    copy=box(r,gap=0)
    label(copy,"hushcrew",19,"#ffffff" if dark else INK,True)
    label(copy,"by rahasec",11,"#b5c2de" if dark else MUTED)
    r.addStretch()

class EntryArt(W.QWidget):
    """The rightmost part of the sign-in window. Both assets stay inside Qt."""
    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Expanding)

    def paintEvent(self,event):
        w,h=self.width(),self.height()
        edge=round(w*.55)
        p=G.QPainter(self)
        try:
            p.setRenderHint(G.QPainter.SmoothPixmapTransform)
            p.drawPixmap(C.QRect(edge,0,w-edge,h),art["folds"])
            sprite=art["lora-welcome"]
            if sprite.isNull():return
            width=min(round(w*.93),round(h*.73))
            height=round(width*sprite.height()/sprite.width())
            p.drawPixmap(C.QRect(edge-round(.55*width),(h-height)//2,width,height),sprite)
        finally:
            p.end()


class Sprite(W.QWidget):
    def __init__(self,role="chief",suit=0,size=62,scene=False,action=False,gear=0):
        super().__init__()
        self.role=ROLES.index(role)
        self.suit=suit
        self.gear=gear
        self.scene=scene
        self.action=action
        self.frame=0
        self.pose=None
        self.setFixedSize(round(size*1.52) if scene else size,size)
        self.timer=C.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(144)
        self.setAccessibleName(role+" character")
    def tick(self):
        if self.isVisible() and not art["paused"] and not self.window().isMinimized():
            self.frame+=1
            self.update()
    def paintEvent(self,event):
        from models import character
        from ocean import glow
        p=G.QPainter(self)
        try:
            p.setRenderHint(G.QPainter.Antialiasing)
            p.setRenderHint(G.QPainter.SmoothPixmapTransform)
            t=self.frame
            size=self.height()
            if self.scene:
                p.setPen(Qt.NoPen)
                p.setBrush(G.QColor("#12252d"))
                p.drawRoundedRect(C.QRectF(self.rect()),9,9)
                glow(p,self.width()*.5,size*.44,size*.64,"#4cbead",118)
                for i in range(12):
                    p.setBrush(G.QColor("#8eb6a1"))
                    p.drawEllipse(C.QPointF(13+(i*.431%1)*(self.width()-25),9+(i*.755%1)*(size-18)+3*math.sin(t*.24+i)),1.2,1.2)
            pose=self.pose or ("greet" if self.underMouse() else "work" if self.action and t%36<23 else "rest")
            frame=t%8 if pose!="rest" else (7 if t%38==17 else t%6)
            p.drawImage(C.QRectF((self.width()-size*.92)*.5,0,size*.92,size),character(self.role,self.suit,pose,frame,self.gear))
        finally:p.end()

def avatar(parent,person,size=54,scene=False,action=False):
    return put(parent,Sprite(person["role"],person["persona"]["color"],size,scene,action,person.get("gear",0)))

def show_text(owner,head,body):
    popup=W.QDialog(owner)
    popup.setWindowTitle(head+"  ·  hushcrew")
    popup.resize(670,485)
    layout=W.QVBoxLayout(popup)
    layout.setContentsMargins(22,22,22,22)
    layout.setSpacing(14)
    title(layout,head)
    search=edit(layout,hint="Find in this view…")
    text=area(layout,body)
    text.setMinimumHeight(100)
    text.setMaximumHeight(16777215)
    text.setReadOnly(True)
    layout.setStretchFactor(text,1)
    def find_next(restart=False):
        if restart: text.moveCursor(G.QTextCursor.Start)
        query=search.text()
        if query and not text.find(query):
            text.moveCursor(G.QTextCursor.Start)
            text.find(query)
    search.textChanged.connect(lambda _:find_next(True))
    search.returnPressed.connect(find_next)
    footer=row(layout)
    footer.addStretch()
    button(footer,"Close",popup.accept,"primary")
    popup.exec() if hasattr(popup,"exec") else popup.exec_()

def getvalue(widget):
    if isinstance(widget,W.QComboBox): return widget.currentData()
    if isinstance(widget,W.QCheckBox): return widget.isChecked()
    if isinstance(widget,W.QPlainTextEdit): return widget.toPlainText()
    if isinstance(widget,W.QSpinBox): return widget.value()
    return widget.text()

class Form(W.QDialog):
    def __init__(self,owner,head,fields,action,tip=""):
        super().__init__(owner)
        self.setWindowTitle(head+"  ·  hushcrew")
        self.setMinimumWidth(500)
        self.resize(570,min(700,210+sum(132 if f[2]=="area" else 75 for f in fields),owner.height()-40))
        self.items={}
        layout=W.QVBoxLayout(self)
        layout.setContentsMargins(23,21,18,18)
        layout.setSpacing(12)
        label(layout,head,21,INK,True,True)
        if tip: small(layout,tip)
        body=scroll(layout,(1,4,10,6),8)
        for key,caption,kind,*defaults in fields:
            default=defaults[0] if defaults else ""
            if kind!="check": label(body,caption,13,INK,True,True)
            if kind=="area": w=area(body,default)
            elif kind=="check": w=check(body,caption,default)
            elif kind=="number":
                w=put(body,W.QSpinBox())
                w.setRange(0,100000)
                w.setValue(int(default or 0))
            elif isinstance(kind,(dict,list,tuple)): w=select(body,kind,default)
            else: w=edit(body,default,secret=kind=="secret")
            w.setObjectName(key)
            self.items[key]=w
            if key in ("soul","user"):
                io=row(body)
                button(io,"Import text",lambda e=w:self.load_text(e),"link")
                button(io,"Save copy",lambda e=w,k=key:self.save_text(e,k),"link")
                io.addStretch()
        footer=row(layout)
        footer.addStretch()
        button(footer,"Cancel",self.reject)
        button(footer,action,self.accept,"primary").setDefault(True)
        if self.items: next(iter(self.items.values())).setFocus()
    def load_text(self,widget):
        path,_=W.QFileDialog.getOpenFileName(self,"Import preferences","","Markdown or text (*.md *.txt)")
        if path:
            try:
                if Path(path).stat().st_size>6000: raise ValueError()
                text=Path(path).read_text(encoding="utf-8-sig")
                if len(text)>1400: raise ValueError()
                widget.setPlainText(text)
            except (ValueError,OSError):
                W.QMessageBox.warning(self,"Import","Use a UTF-8 text file under 1,401 characters.")
    def save_text(self,widget,key):
        path,_=W.QFileDialog.getSaveFileName(self,"Export unencrypted text",key.upper()+".md","Markdown (*.md)")
        if path:
            try: Path(path).write_text(widget.toPlainText(),encoding="utf-8")
            except OSError: W.QMessageBox.warning(self,"Export","Could not save the file.")
    def collect(self):
        if (self.exec() if hasattr(self,"exec") else self.exec_()):
            return {key:getvalue(w) for key,w in self.items.items()}
        return None

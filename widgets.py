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
DARK="#111418"
MUTED="#a0a7b2"
INK="#f0efea"
ICE="#b1bac2"
LIME="#72e0c7"
PURPLE="#ff9478"
ROLES="chief triage analyst lead access evidence quality ai blue policy".split()
SUITS="Coral Ice Lilac Apricot Mint Gold Iris Pink Blue Ember".split()
CSS="""
QWidget{background:transparent;color:#f0efea;font-size:14px;}
QMainWindow,QDialog,QMessageBox,QWidget#surface{background:#171a1e;}
QFrame#card{background:#1c2025;border:1px solid #2b3037;border-radius:9px;}
QFrame#sub{background:#25292f;border-radius:6px;}
QFrame#deep{background:#182629;border-radius:10px;border:1px solid #2d3c3f;}
QFrame#guide{background:#302421;border:1px solid #664239;border-radius:8px;}
QFrame#sidebar{background:#121518;border-right:1px solid #292d32;}
QFrame#top{background:#15181c;border-bottom:1px solid #2d3037;}
QFrame#tabs{background:#0e1013;border:1px solid #323639;border-radius:8px;}
QFrame#divider{background:#2b3037;}
QFrame#onWatch{background:#273238;border-radius:8px;border:1px solid #3c5755;}
QFrame#crewRow{border:1px solid transparent;border-radius:8px;}
QFrame#issue:hover,QFrame#crewRow:hover{background:#22272d;}
QFrame#crewRow:focus,QFrame#onWatch:focus{border:1px solid #fc8969;}
QToolTip{background:#252b31;color:#f9f7ef;border:1px solid #41494f;padding:6px;}
QPushButton{border-radius:6px;background:#282d32;color:#e8ebef;padding:7px 12px;font-weight:bold;border:1px solid #393f47;min-height:17px;font-size:13px;}
QPushButton:hover{background:#353a42;border-color:#535b68;}
QPushButton:focus{border:1px solid #fc8969;}
QPushButton#primary{background:#ff805e;border-color:#ff805e;color:#271b1b;}
QPushButton#primary:hover{background:#ff9875;}
QPushButton#lime{background:#73e1c8;border-color:#73e1c8;color:#142324;}
QPushButton#lime:hover{background:#a5f2dd;}
QPushButton#link{border:0;color:#ff9b7f;background:transparent;padding:5px 7px;}
QPushButton#link:hover{background:#392a26;}
QPushButton#danger{color:#ff928b;background:#35252a;border-color:#563338;}
QPushButton#danger:hover{background:#54282b;}
QPushButton#nav,QPushButton#selected{border:0;padding:8px 11px;text-align:left;color:#b3b9c0;font-weight:normal;font-size:13px;background:transparent;}
QPushButton#nav:hover,QPushButton#flat:hover,QPushButton#tab:hover{background:#24292f;color:white;}
QPushButton#selected{background:#2c3036;color:#fff6ed;font-weight:bold;}
QPushButton#tab,QPushButton#chosen{background:transparent;color:#939da6;padding:6px 21px;border:0;border-radius:5px;}
QPushButton#chosen{background:#393d43;color:#fff7e9;}
QPushButton#flat{background:transparent;font-size:13px;color:#d3d9df;padding:6px 9px;border:0;}
QPushButton:disabled{color:#848a94;}
QLineEdit,QPlainTextEdit,QSpinBox,QComboBox,QTextEdit{background:#131619;border:1px solid #3a4148;border-radius:6px;padding:9px 11px;color:#f5f4ef;selection-background-color:#6d392e;selection-color:white;}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QSpinBox:focus{border:1px solid #ff8f68;}
QComboBox{min-height:19px;}
QComboBox QAbstractItemView,QMenu,QMenuBar{background:#21242a;color:#eaebea;selection-background-color:#453334;selection-color:#fff5ee;}
QCheckBox{spacing:8px;padding:5px 1px;}
QScrollArea{border:none;background:transparent;}
QScrollBar:vertical{background:transparent;width:9px;margin:0;}
QScrollBar::handle:vertical{background:#41464d;border-radius:4px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}
QProgressBar{background:#323a40;border:none;border-radius:2px;height:5px;}
QProgressBar::chunk{background:#72e0c7;border-radius:2px;}
"""
art={}
def theme(app):
    app.setStyle("Fusion")
    for weight in ("400Regular","700Bold"):
        key=G.QFontDatabase.addApplicationFont(str(ASSET/("Inter_"+weight+".ttf")))
        if key>=0:
            family=G.QFontDatabase.applicationFontFamilies(key)[0]
            app.setFont(G.QFont(family))
    pal=app.palette()
    for role,hexval in ((G.QPalette.Window,"#171a1e"),(G.QPalette.WindowText,"#f0efea"),
         (G.QPalette.Base,"#14171b"),(G.QPalette.Text,"#f4f1ed"),(G.QPalette.Button,"#262a2f"),
         (G.QPalette.ButtonText,"#dde2e6"),(G.QPalette.Highlight,"#703e32"),(G.QPalette.HighlightedText,"#ffffff"),
         (G.QPalette.PlaceholderText,"#9199a5")):
        pal.setColor(role,G.QColor(hexval))
    app.setPalette(pal)
    app.setStyleSheet(CSS)
    app.setWindowIcon(G.QIcon(str(ASSET/"hushcrew.png")))
    for n in ("marks","hushcrew"):
        art[n]=G.QPixmap(str(ASSET/(n+".png")))
    tint=G.QPainter(art["marks"])
    tint.setCompositionMode(G.QPainter.CompositionMode_SourceIn)
    tint.fillRect(0,48,art["marks"].width(),48,G.QColor("#ff9277"))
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
    l.setStyleSheet(f"color:{color};font-size:{size}px;font-weight:{'bold' if bold else 'normal'};")
    if wrap:
        l.setTextInteractionFlags(Qt.TextSelectableByMouse|Qt.TextSelectableByKeyboard)
        l.setMinimumWidth(50)
        l.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Minimum)
    return put(parent,l,stretch)

def title(parent,text):
    return label(parent,text,17,INK,True,True)

def small(parent,text):
    return label(parent,text,13,MUTED,False,True)

def tag(parent,text,color=PURPLE,bg="#3c2b27"):
    t=label(parent,text)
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

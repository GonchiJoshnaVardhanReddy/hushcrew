"""Shared Qt controls and original pixel animations for hushcrew by rahasec."""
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
DARK="#141a32"
MUTED="#646e82"
INK="#19223a"
ICE="#d0d8f4"
LIME="#c3fa86"
PURPLE="#5548cd"
ROLES="chief triage analyst lead access evidence quality ai blue policy".split()
SUITS="Lime Ice Lilac Apricot Mint Gold Iris Pink Blue Coral".split()
CSS="""
QWidget {background: transparent; color:#19223a; font-size:14px;}
QMainWindow,QDialog,QMessageBox,QWidget#surface {background:#f4f5f9;}
QFrame#card{background:#ffffff; border:1px solid #e1e5ef;border-radius:15px;}
QFrame#sub{background:#f1f3fa;border-radius:10px;}
QFrame#deep{background:#1f2948;border-radius:16px;}
QFrame#guide{background:#e9e6ff;border:1px solid #d7cffb;border-radius:12px;}
QFrame#sidebar {background:#131931;}
QFrame#top{background:white;border-bottom:1px solid #e4e6ed;}
QFrame#divider{background:#e5e7ef;}
QToolTip {background:#141a32;color:white;padding:6px;border:0;}
QPushButton {border-radius:8px;background:#fff;color:#313d58;padding:8px 13px;
             font-weight:bold;border:1px solid #d9dfeb;min-height:18px;font-size:13px;}
QPushButton:hover{background:#ebedfa;border-color:#c6cdea;}
QPushButton:focus{border:1px solid #8b80ed;}
QPushButton#primary{background:#5548cd;border-color:#5548cd;color:white;}
QPushButton#primary:hover{background:#493db8;}
QPushButton#lime {background:#c3fa86;border-color:#c3fa86;color:#142238;}
QPushButton#lime:hover{background:#adf65d;}
QPushButton#link {border:0;color:#5548cd;background:transparent;padding:5px 8px;}
QPushButton#link:hover{background:#eeebff;}
QPushButton#danger{color:#b13950;background:#fff6f6;border-color:#fadadc;}
QPushButton#danger:hover{background:#ffdede;}
QPushButton#nav,QPushButton#selected{border:0;padding:10px 13px;text-align:left;color:#b9c2dc;
    font-weight:normal;font-size:14px;background:transparent;}
QPushButton#nav:hover{background:#202a48;color:white;}
QPushButton#selected{background:#303a56;color:#c3fa86;font-weight:bold;}
QPushButton:disabled{color:#a1a8b8;}
QLineEdit,QPlainTextEdit,QSpinBox,QComboBox,QTextEdit{background:white;border:1px solid #d1d8e5;
    border-radius:8px;padding:8px 10px;color:#182139;selection-background-color:#685ad5;selection-color:white;}
QLineEdit:focus,QPlainTextEdit:focus,QComboBox:focus,QSpinBox:focus{border:1px solid #675adb;}
QComboBox {min-height:19px;}
QComboBox QAbstractItemView,QMenu,QMenuBar{background:white;color:#19223a;selection-background-color:#e9e6ff;selection-color:#4034a1;}
QCheckBox {spacing:8px;padding:5px 1px;}
QScrollArea {border:none;background:transparent;}
QScrollBar:vertical{background:transparent;width:10px;margin:0;}
QScrollBar::handle:vertical{background:#c7ccdc;border-radius:5px;min-height:30px;}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}
QScrollBar::add-page:vertical,QScrollBar::sub-page:vertical{background:transparent;}
QProgressBar {background:#dfe3f2;border:none;border-radius:3px;height:6px;}
QProgressBar::chunk{background:#7062de;border-radius:3px;}
"""
art={}
def theme(app):
    app.setStyle("Fusion")
    for weight in ("400Regular","700Bold"):
        key=G.QFontDatabase.addApplicationFont(str(ASSET/("Inter_"+weight+".ttf")))
        if key>=0:
            family=G.QFontDatabase.applicationFontFamilies(key)[0]
            app.setFont(G.QFont(family))
    app.setStyleSheet(CSS)
    app.setWindowIcon(G.QIcon(str(ASSET/"hushcrew.png")))
    for n in ("marks","sky","crew","hushcrew"):
        art[n]=G.QPixmap(str(ASSET/(n+".png")))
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

def tag(parent,text,color=PURPLE,bg="#eeebff"):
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
    logo.setPixmap(art["hushcrew"].scaled(42,42,Qt.KeepAspectRatio,Qt.SmoothTransformation))
    copy=box(r,gap=0)
    label(copy,"hushcrew",21,"#ffffff" if dark else INK,True)
    label(copy,"by rahasec",12,"#b5c2de" if dark else MUTED)
    r.addStretch()

class Sprite(W.QWidget):
    """Native paint events, one small texture atlas for every suit and role."""
    def __init__(self,role="chief",suit=0,size=62,scene=False,action=False):
        super().__init__()
        self.role=ROLES.index(role)
        self.suit=suit
        self.scene=scene
        self.action=action
        self.frame=0
        self.setFixedSize(round(size*240/136) if scene else size,size)
        self.timer=C.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(115)
        self.setAccessibleName(role+" character")
    def tick(self):
        if self.isVisible() and not art["paused"]:
            self.frame+=1
            self.update()
    def paintEvent(self,event):
        t=self.frame
        p=G.QPainter(self)
        if self.scene:
            clip=G.QPainterPath()
            clip.addRoundedRect(C.QRectF(self.rect()),12,12)
            p.setClipPath(clip)
            p.drawPixmap(self.rect(),art["sky"],C.QRect((t%6)*240,((t//6)%4)*136,240,136))
            size=round(self.height()*.51)
            target=C.QRect((self.width()-size)//2,int(self.height()*.336+math.sin(t*.33)*1.8),size,size)
        else: target=self.rect()
        idx=t%12 if self.action or self.underMouse() or (self.scene and t%64<13) else (13 if t%37==21 else 14 if t%12<3 else 12)
        p.drawPixmap(target,art["crew"],C.QRect(idx*34,(10*self.role+self.suit)*36,34,36))
        p.end()

def avatar(parent,person,size=54,scene=False,action=False):
    return put(parent,Sprite(person["role"],person["persona"]["color"],size,scene,action))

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

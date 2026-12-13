"""Original low-poly models for the Nightjar. Units are in ship space, +Z is up.
All objects are built from vertices. Qt draws orthographic views of the surfaces.
Changing the camera, pose or appearance redraws the model, without a GPU requirement.
"""
from math import sin, cos, pi, sqrt, hypot
from functools import lru_cache
try:
    from PySide6 import QtCore as C, QtGui as G
except ImportError:
    from PySide2 import QtCore as C, QtGui as G

TAU=pi*2
SKIN=["#bb6944","#674237","#ac6753","#673834","#eda662","#cc8054","#c99065","#a86653","#794631","#e6a470"]
COATS=["#ed5941","#49bfd3","#a57bf0","#f09c40","#3fb99a","#f9b725","#637ad7","#e57baa","#408fd0","#e77948"]
SAILS={"Ember":"#e64f35","Jade":"#1e9b91","Orchid":"#9759c4","Marigold":"#e49736"}
INK="#1b2133"
CREAM="#ffedc3"
GOLD="#ffb34d"
TEAL="#54e4cf"
DARK="#2d2433"

@lru_cache(4000)
def tint(col,k):
    c=G.QColor(col)
    return G.QColor(*(max(0,min(255,round(ch*k))) for ch in (c.red(),c.green(),c.blue()))).name()

def mix(a,b,t):
    return tuple(x*(1-t)+y*t for x,y in zip(a,b))

def add(a,b):
    return tuple(x+y for x,y in zip(a,b))

def cross(a,b):
    return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])

def normal(v):
    n=sqrt(sum(a*a for a in v)) or 1
    return tuple(a/n for a in v)

@lru_cache(30)
def ring(n):
    return [(cos((i+.5)*TAU/n),sin((i+.5)*TAU/n)) for i in range(n)]

class Camera:
    def __init__(self,yaw=.32,pitch=.55):
        self.ca=cos(yaw); self.sa=sin(yaw)
        self.sp=sin(pitch); self.cp=cos(pitch)
    def project(self,v):
        x,y,z=v
        q=x*self.sa-y*self.ca
        return (x*self.ca+y*self.sa, q*self.sp-z*self.cp, q*self.cp+z*self.sp)
    def deck(self,x,y):
        return (x*self.ca+y/self.sp*self.sa,x*self.sa-y/self.sp*self.ca)

class Mesh:
    """Surface groups are ordered from back to front. Closed solids cull their back faces."""
    def __init__(self):
        self.faces=[]
        self.layer=0
    def group(self,order):
        self.layer=order
    def face(self,verts,col,cull=False,shade=False):
        if shade:
            a,b,c=verts[:3]
            n=normal(cross(tuple(b[i]-a[i] for i in range(3)),tuple(c[i]-a[i] for i in range(3))))
            k=.76+.33*max(0,-n[0]*.48-n[1]*.44+n[2]*.76)+.09*n[2]
            col=tint(col,round(k,2))
        self.faces.append((self.layer,verts,col,cull))
    def loft(self,rings,col,caps=True,shade=True):
        n=len(rings[0])
        for k,(a,b) in enumerate(zip(rings,rings[1:])):
            for i in range(n):
                j=(i+1)%n
                self.face([a[i],a[j],b[j],b[i]],col[k] if isinstance(col,list) else col,True,shade)
        if caps:
            self.face(rings[0][::-1],col[0] if isinstance(col,list) else col,True,shade)
            self.face(rings[-1],col[-1] if isinstance(col,list) else col,True,shade)
    def lathe(self,x,y,spec,col,n=12):
        self.loft([[(x+u*r[1],y+v*(r[2] if len(r)>2 else r[1]),r[0]) for u,v in ring(n)] for r in spec],col)
    def ball(self,x,y,z,rx,ry,rz,col,n=10):
        self.lathe(x,y,[(z+rz*h,rx*f,ry*f) for h,f in [(-.96,.29),(-.6,.8),(0,1),(.6,.8),(.96,.29)]],col,n)
    def cube(self,x,y,z,w,d,h,col,bevel=.0):
        u,v=w*.5,d*.5
        b=min(u*.78,v*.78,bevel)
        r=[(-u,-v),(u,-v),(u,v),(-u,v)] if not b else [(-u+b,-v),(u-b,-v),(u,-v+b),(u,v-b),(u-b,v),(-u+b,v),(-u,v-b),(-u,-v+b)]
        self.loft([[(x+a,y+c,z+t) for a,c in r] for t in (-h*.5,h*.5)],col)
    def bar(self,a,b,r,col,n=6,r2=None):
        d=normal(tuple(y-x for x,y in zip(a,b)))
        u=normal(cross(d,(1,0,0) if abs(d[0])<.9 else (0,1,0)))
        v=cross(d,u)
        self.loft([[tuple(p[i]+rad*(u[i]*c+v[i]*s) for i in range(3)) for c,s in ring(n)] for p,rad in ((a,r),(b,r2 if r2 is not None else r))],col)
    def rope(self,a,b,r,col,bow=.12,n=5):
        prev=a
        for j in range(1,n+1):
            t=j/n
            q=add(mix(a,b,t),(0,0,-bow*sin(pi*t)))
            self.bar(prev,q,r,col,4)
            prev=q
    def paint(self,p,cam,x,y,scale,aa=True):
        points={}
        faces=[]
        for layer,verts,color,cull in self.faces:
            ps=[]
            for v in verts:
                if v not in points:points[v]=cam.project(v)
                ps.append(points[v])
            if cull:
                a,b,c=ps[:3]
                if (b[0]-a[0])*(c[1]-a[1])-(c[0]-a[0])*(b[1]-a[1])>=0:continue
            faces.append((layer,sum(q[2] for q in ps)/len(ps),ps,color))
        faces.sort(key=lambda e:(e[0],e[1]))
        p.setRenderHint(G.QPainter.Antialiasing,aa)
        pen=G.QPen()
        pen.setWidthF(.72 if aa else .35)
        pen.setJoinStyle(C.Qt.RoundJoin)
        colors={}
        for _,_,vs,col in faces:
            if col not in colors:colors[col]=G.QColor(col)
            pen.setColor(colors[col])
            p.setPen(pen)
            p.setBrush(colors[col])
            p.drawPolygon(G.QPolygonF([C.QPointF(x+u*scale,y+v*scale) for u,v,_ in vs]))

def pirate(index,suit,pose="rest",phase=0,gear=0):
    """Jointed chibi sailors. Camera faces the negative Y side of a standing figure."""
    m=Mesh(); coat=COATS[suit]
    mechanical=index in (1,4,6,8)
    animal=index in (2,5,9)
    skin=("#cedfe5" if mechanical else SKIN[index])
    hair=["#44293a","#584565","#ca744a","#372338","#3e3649","#eabba0","#233846","#552f55","#3a4661","#524477"][index]
    if animal:skin=hair
    wave=sin(phase*TAU/8)
    walking=pose=="walk"
    dozing=pose=="sleep"
    working=pose in ("work","cheer","greet","talk","deliver","wake")
    bob=(.038*abs(wave) if walking else wave*.014) - (.095 if dozing else 0)
    if pose in ("cheer","wake"):bob+=.075*max(wave,0)
    z=1.17+bob
    for side in (-1,1):
        step=wave*side if walking else 0
        y=step*.205
        lift=max(0,-cos(phase*TAU/8)*side)*.13 if walking else 0
        hip=(side*.135,0,.49+bob)
        ankle=(side*.155,y,.14+lift)
        m.bar(ankle,hip,.099,INK,7,.117)
        m.cube(ankle[0],y-.034,.108+lift,.235,.32,.173,"#38283a",.064)
        m.cube(ankle[0],y-.034,.043+lift,.24,.335,.066,"#211d30",.055)
        m.bar((ankle[0],y,.16+lift),(ankle[0],y,.198+lift),.123,"#b67142",8)
    m.group(1)
    m.lathe(0,0,[(.34+bob,.286,.225),(.61+bob,.239,.195),(.775+bob,.29,.225),(.862+bob,.175,.144)],coat)
    m.lathe(0,0,[(.418+bob,.29,.224),(.50+bob,.28,.219)],INK)
    m.cube(0,-.225,.46+bob,.095,.022,.082,GOLD)
    m.cube(0,-.24,.46+bob,.054,.015,.044,INK)
    m.bar((-.193,-.151,.749+bob),(.19,-.182,.484+bob),.041,"#6f4035",6)
    m.lathe(0,0,[(.737+bob,.266,.23),(.824+bob,.30,.251)],GOLD if mechanical else "#ffe2ac")
    m.group(2)
    hand=[]
    for side in (-1,1):
        shoulder=(side*.254,0,.73+bob)
        target=(side*.346,-.043,.439+bob)
        if walking:target=(side*.336,-.257*wave*side,.49+bob+.08*abs(wave))
        if working:
            target=(side*.296,-.279,.628+bob+wave*.042)
            if pose in ("cheer","greet","wake") and (side==1 or pose!="greet"):
                target=(side*(.55+.066*wave),-.08,1.11+.09*wave+bob)
            if pose=="work" and index==1:target=(side*.156,-.437,1.157+bob)
        elbow=add(mix(shoulder,target,.52),(side*.036,.025,-.044))
        m.bar(shoulder,elbow,.12,coat,7,.097)
        m.bar(elbow,target,.10,coat,7,.082)
        m.bar(mix(elbow,target,.56),target,.104,GOLD,8)
        m.ball(*target,.098,.097,.111,INK if mechanical else skin,7)
        hand.append(target)
    # The heads follow a separate joint with a lowered sleeping pose.
    m.group(3)
    if mechanical:
        m.lathe(0,0,[(z-.323,.317,.293),(z-.237,.441,.337),(z+.178,.452,.34),(z+.303,.337,.279)],["#8798ad","#dce6e5","#fcf5df"],12)
        for side in (-1,1):
            m.bar((side*.39,0,z),(side*.49,0,z),.141,coat,9)
            m.bar((side*.485,0,z),(side*.51,0,z),.081,GOLD,8)
        m.group(4)
        m.cube(0,-.301,z-.016,.681,.155,.375,"#16293b",.066)
        m.bar((.194,0,z+.21),(.26,0,z+.514),.024,INK)
        m.ball(.26,0,z+.52,.063,.06,.063,TEAL,7)
        m.lathe(0,0,[(z+.156,.476,.376),(z+.248,.44,.368),(z+.345,.296,.267)],coat)
        m.cube(0,-.132,z+.202,.834,.597,.059,"#26324c",.10)
    else:
        m.ball(0,0,z,.444,.372,.401,skin,14)
        for side in (-1,1):
            m.ball(side*.426,-.033,z-.049,.082,.088,.108,skin,7)
        if animal:
            for side in (-1,1):
                m.bar((side*.26,0,z+.19),(side*.376,.015,z+.55),.178,skin,6,.018)
                m.face([(side*.17,-.14,z+.231),(side*.355,-.06,z+.48),(side*.39,-.10,z+.218)],"#ffbaa2")
            m.group(4)
            for side in (-1,1):
                m.ball(side*.094,-.325,z-.121,.152,.085,.122,CREAM,8)
                for j in (-1,1):
                    m.bar((side*.185,-.31,z-.136),(side*.502,-.32,z-.123+j*.055),.009,CREAM,4)
            m.ball(0,-.418,z-.096,.052,.033,.037,INK,6)
        else:
            for side in (-1,1):
                m.ball(side*.365,0,z+.093,.109,.25,.239,hair,9)
            m.lathe(0,0,[(z+.108,.474,.402),(z+.267,.418,.347),(z+.36,.289,.277)],hair)
            if index==3:
                m.ball(0,-.205,z-.207,.377,.193,.176,hair)
            if index==7:
                for k in (-1,1):m.ball(k*.385,.10,z+.275,.173,.17,.177,hair,9)
        m.group(5)
        m.lathe(0,0,[(z+.129,.456,.409),(z+.224,.448,.385),(z+.309,.379,.33)],coat,14)
        m.bar((-.409,0,z+.18),(-.623,.084,z+.13),.081,coat,6,.022)
        m.bar((-.409,.021,z+.16),(-.57,.068,z+.021),.075,coat,6,.016)
    m.group(6)
    if index in (0,3,6,9):
        # Cocked hat with a swept tricorn brim, brass binding and star badge.
        m.lathe(0,.012,[(z+.219,.487,.425),(z+.425,.378,.333),(z+.516,.27,.23)],INK,12)
        rim=[(-.62,.426),(-.433,.349),(-.237,.421),(-.117,.575),(0,.623),(.117,.575),(.237,.421),(.433,.349),(.62,.426)]
        for i in range(len(rim)-1):
            def point(j,low=False):
                x,h=rim[j]
                return (x,-.44+.59*x*x,z+(.215+.075*abs(x) if low else h))
            m.face([point(i,True),point(i+1,True),point(i+1),point(i)],"#23283d")
            m.bar(point(i),point(i+1),.023,GOLD,5)
        m.group(7)
        m.face([(0,-.457,z+.51),(.062,-.457,z+.397),(0,-.457,z+.313),(-.062,-.457,z+.397)],CREAM)
        if index==0:
            m.bar((.287,.03,z+.382),(.499,.08,z+.763),.074,"#ff6b51",5,.013)
            m.bar((.287,.03,z+.403),(.616,.064,z+.604),.057,GOLD,6,.008)
    m.group(8)
    for side in (-1,1):
        x=side*.159
        eye=TEAL if mechanical else "#241e2c"
        if dozing or (phase==7 and not walking):
            m.bar((x-.046,-.404,z),(x+.046,-.404,z-.006),.016,eye,5)
        elif index==0 and side==-1:
            m.ball(x,-.354,z+.005,.114,.044,.101,INK,9)
            m.bar((-.39,-.25,z+.158),(.172,-.351,z-.127),.017,INK,5)
        elif mechanical:
            m.cube(x,-.39,z,.091,.025,.144,eye,.013)
        else:
            m.ball(x,-.341,z,.053,.028,.079,eye,8)
            m.ball(x-.014,-.367,z+.024,.017,.012,.017,"#fffbee",6)
            if not animal:m.bar((x-.049,-.344,z+.105),(x+.045,-.347,z+.115),.013,hair)
        if not mechanical and not animal:
            m.ball(x*1.48,-.301,z-.106,.052,.014,.019,"#e87562",6)
    if not animal:
        m.bar((-.036,-.392,z-.117),(.021,-.392,z-.123),.011,TEAL if mechanical else INK)
        m.bar((.021,-.392,z-.123),(.056,-.392,z-.102),.011,TEAL if mechanical else INK)
    if gear:
        m.group(9)
        if gear==1:
            m.bar((-.42,-.109,z-.131),(-.42,-.109,z-.258),.038,GOLD)
            m.ball(-.42,-.109,z-.25,.061,.044,.066,TEAL,7)
        elif gear==2:
            for side in (-1,1):
                m.bar((side*.31,0,z+.265),(side*.683,.056,z+.626),.106,TEAL,6,.006)
        else:
            for side in (-1,1):m.ball(side*.17,-.367,z,.119,.042,.103,"#164963",10)
            m.bar((-.26,-.398,z+.067),(.26,-.398,z+.067),.019,GOLD)
    if pose in ("work","deliver","talk"):
        m.group(10)
        if index==1 and pose=="work":
            m.bar((.154,-.34,z),(.26,-.869,z+.033),.078,"#94512d",10,.155)
            m.bar((.24,-.798,z+.03),(.26,-.89,z+.033),.162,GOLD,10)
            m.bar((.26,-.894,z+.033),(.262,-.907,z+.034),.121,TEAL,10)
        elif pose=="work":
            prop(m,index,phase,.66+bob+wave*.04)
        else:
            h=.66+bob+wave*.04
            m.cube(0,-.348,h,.556,.09,.33,CREAM,.03)
            m.cube(0,-.401,h,.469,.025,.26,GOLD)
            m.ball(0,-.429,h,.062,.028,.056,"#c8453f",8)
    return m

def prop(m,index,phase,h):
    """Small moving work props carried by the wrists, in role order."""
    t=phase*TAU/8
    if index in (0,5,9):
        # The captain traces a route, the reviewer checks a seal, policy reads a book.
        m.cube(0,-.346,h,.67,.108,.395,"#713439" if index==9 else CREAM,.027)
        if index==0:
            for side in (-1,1):m.bar((side*.31,-.42,h-.215),(side*.31,-.42,h+.22),.043,GOLD)
            points=[(-.24,-.08),(-.13,.048),(-.01,-.04),(.12,.113),(.228,.045)]
            for (a,b),(c,d) in zip(points,points[1:]):
                m.bar((a,-.407,h+b),(c,-.407,h+d),.017,"#387783")
            x,y=points[phase//2]
            m.ball(x,-.439,h+y,.049,.028,.049,"#e75336",7)
        elif index==5:
            for i in range(3):m.cube(-.064,-.41,h+.115-i*.091,.32-.044*i,.025,.024,"#975f40")
            m.ball(.184,-.418,h-.06,.102,.04,.101,"#de5351",9)
            m.bar((.184,-.45,h-.06),(.184,-.57-.114*(1+sin(t)),h-.06),.044,GOLD)
        else:
            for side in (-1,1):
                m.cube(side*.147,-.411,h,.268,.058,.331,CREAM)
                for i in range(3):m.cube(side*.15,-.446,h+.09-i*.088,.17,.012,.019,"#805664")
            m.cube(.078*sin(t),-.456,h+.02,.028,.019,.33,"#c14d41")
    elif index==3:
        for side in (-1,1):
            a=(side*.283,-.37,h-.11)
            b=(side*(.535+.107*cos(t)),-.4,h+.63+sin(t)*.14*side)
            m.bar(a,b,.024,CREAM)
            m.face([b,add(b,(side*.288,.054,-.096)),mix(b,a,.35)],TEAL if side>0 else "#ff724b")
    elif index==4:
        m.bar((-.19,-.375,h),(.32,-.375,h),.055,GOLD)
        for i in (.185,.29):m.cube(i,-.375,h-.066,.061,.087,.152,GOLD)
        m.bar((-.195,-.331,h),(-.195,-.442,h),.148,GOLD,10)
        m.ball(-.195,-.447,h,.082,.032,.082,TEAL if phase<5 else CREAM,8)
    elif index==8:
        for size,y,color in [(1,-.36,GOLD),(.84,-.385,"#2a648e")]:
            m.face([(x*size,y,h+z*size) for x,z in [(-.3,.18),(0,.29),(.3,.18),(.23,-.13),(0,-.295),(-.23,-.13)]],color)
        m.bar((-.117,-.41,h),(-.028,-.41,h-.09),.031,CREAM)
        m.bar((-.028,-.41,h-.09),(.124,-.41,h+.1),.031,CREAM)
    elif index==7:
        m.cube(0,-.37,h-.097,.64,.14,.097,"#522858",.04)
        orb=(0,-.42,h+.105+sin(t)*.052)
        m.ball(*orb,.136,.124,.136,TEAL)
        for i in range(3):
            a=t+i*TAU/3
            m.ball(*add(orb,(.27*cos(a),.09*sin(a),.14*sin(a))),.047,.047,.047,CREAM,6)
    else:
        m.cube(0,-.348,h,.58,.09,.376,INK,.03)
        m.cube(0,-.401,h,.5,.025,.29,TEAL)
        if index==2:
            for j in range(5):
                height=.13+.083*sin(t+1.22*j)
                m.cube((j-2)*.084,-.424,h-.119+height/2,.047,.014,height,"#244d67")
        else:
            for j in range(3):
                m.cube(.06,-.42,h+.083-j*.081,.219,.014,.028,"#266677")
                if j<=phase//2:m.cube(-.151,-.425,h+.083-j*.081,.045,.016,.045,CREAM)

@lru_cache(240)
def character(index,suit,pose,frame,gear=0,yaw=0):
    image=G.QImage(184,200,G.QImage.Format_ARGB32_Premultiplied)
    image.fill(C.Qt.transparent)
    p=G.QPainter(image)
    try:pirate(index,suit,pose,frame,gear).paint(p,Camera(yaw*.31,.16),92,188,89)
    finally:p.end()
    return image

def width(x):
    # Half-beam, tapers into the bowsprit.
    return max(.045,2.13-.048*x*x-.57*max(x-3.2,0)**1.46-.55*max(-x-3.7,0)**2)

def plank(x1,x2,y,h,z,thick,col):
    return [(x1,y,z),(x2,y,z),(x2,y+h,z+thick),(x1,y+h,z+thick)]

def lantern(m,x,y,z):
    m.lathe(x,y,[(z,.079),(z+.214,.085),(z+.249,.144),(z+.418,.145),(z+.482,.095),(z+.546,.02)],
            ["#4b3540","#ffc461","#fff3a9","#d98746","#453443"],7)
    for side in [-1,1]:m.bar((x+side*.111,y-.075,z+.239),(x+side*.117,y-.075,z+.43),.012,"#754134",4)

def crest(m,surf,sailcolor):
    # Hand-built insignia follows the curvature of the mainsail.
    def vertex(x,h):
        return add(surf(.5+.165*x,.49-.223*h),(0,-.022,0))
    def patch(points,c):
        m.face([vertex(*point) for point in points],c)
    def strip(a,b,thick,c):
        x,y=a;u,v=b
        for i in range(6):
            k=i/6;j=(i+1)/6
            patch([(x+(u-x)*t,y+(v-y)*t+s) for t,s in [(k,-thick),(j,-thick),(j,thick),(k,thick)]],c)
    def circle(x,y,rx,ry,col):
        pts=[(x+rx*a,y+ry*b) for a,b in ring(12)]
        for i,a in enumerate(pts):patch([(x,y),pts[i-1],a],col)
    col="#fff3cf"
    for side in [-1,1]:
        strip((-.95,.84*side),(.95,-.84*side),.077,col)
        for sign in (-1,1):
            for q in (-1,1):circle(.95*sign,-sign*side*.84+q*.075,.095,.088,col)
    m.group(23)
    circle(0,.109,.74,.709,col)
    patch([(-.452,-.21),(.452,-.21),(.452,-.74),(-.452,-.74)],col)
    m.group(24)
    for side in [-1,1]:
        circle(.299*side,.076,.17,.203,INK)
        patch([(.15*side,-.78),(.207*side,-.78),(.207*side,-.541),(.15*side,-.541)],sailcolor)
    patch([(0,-.112),(-.101,-.293),(.101,-.293)],INK)
    patch([(-.24,.473),(0,.721),(.24,.473),(0,.335)],sailcolor)

def canvas(m,x,y,top,span,drop,col,kind):
    m.group(17)
    m.bar((x-span*.535,y,top+.05),(x+span*.535,y,top+.05),.061,"#623943",9)
    for s in (-1,1):
        m.bar((x+span*.48*s,y,top+.05),(x+span*.544*s,y,top+.05),.067,GOLD,8)
        m.rope((x+span*.47*s,y,top),(x,y,top+.46),.018,"#342533",.06,4)
        m.rope((x+span*.485*s,y,top),(x+span*.549*s,y-.23,top-drop-.12),.019,"#513342",.11,5)
        m.rope((x+span*.522*s,y-.23,top-drop),(x+span*.415*s,y,.09),.017,"#533237",.08,6)
    def surface(u,v):
        # A full, wind-bowed luff with a scalloped lower edge.
        billow=sin(pi*v)
        return (x+(u-.5)*span*(.93+.10*v)+.225*billow-.11*v,
                y-.18-.28*billow-.24*sin(pi*u)+.38*(u-.5)-.12*v,
                top-v*(drop-.195*sin(pi*u))-.028*cos(pi*u*14)*v)
    m.group(19)
    for i in range(14):
        for j in range(6):
            c=col
            if kind in ("stripe","top") and i//2%2==0:c="#ffdfa3"
            if kind=="skull" and i in (0,13):c="#b43b33" if col=="#e64f35" else tint(col,.73)
            m.face([surface((i+a)/14,(j+b)/6) for a,b in [(0,0),(1,0),(1,1),(0,1)]],
                tint(c,round((.86+sin((j+1)*.67)*.099+sin(i*.42)*.07+(i%2)*.049),2)))
    m.group(21)
    for i in range(14):
        for edge in [0,.975]:
            m.face([surface((i+a)/14,edge+b*.025) for a,b in [(0,0),(1,0),(1,1),(0,1)]],"#fdad62" if kind=="skull" else "#733f3d")
    if kind=="skull":
        m.group(22)
        crest(m,surface,col)

def vessel(scheme="Ember",fore=False):
    m=Mesh()
    main=SAILS[scheme]
    xlist=[-5.04,-4.92,-4.62,-4.18,-3.65,-3,-2,-1,0,1,2,3,3.6,4,4.4,4.76,5,5.25]
    def point(x,side,z=0,offset=0):
        inset=max(-z-.48,0)
        return (x*(1-inset*.103),side*(width(x)*(1-.216*inset)+offset),z+.098*max(x-3.5,0)**2+.06*max(-x-3.75,0)**2)
    if not fore:
        for side in (-1,1):
            levels=[(-1.91,"#211f30"),(-1.68,"#b34632"),(-1.54,"#422b34"),(-1.39,"#cf8444"),(-1.315,"#3d2a32"),(-1.22,"#54323a"),(-.74,"#964832"),(-.62,"#e79a4a"),(-.538,"#522f35"),(-.37,"#703736"),(-.21,"#351f2f"),(-.155,"#d78a45"),(-.066,"#9d4c31"),(.017,None)]
            for i,(u,v) in enumerate(zip(xlist,xlist[1:])):
                m.group(3)
                for (z,col),(z2,_) in zip(levels,levels[1:]):
                    m.face([point(x,side,h) for x,h in ((u,z),(v,z),(v,z2),(u,z2))],tint(col,.86+sin(i*.4)*.09+.049*(i%2)))
                if i in (3,5,7,9,11,13,15):
                    m.group(4)
                    xx=u+.3*(v-u)
                    m.bar(point(xx,side,-1.44,.018),point(xx,side,-.18,.02),.062,"#783e36",5)
                    m.group(5)
                    p=point(xx,side,-.941,.096)
                    for j,(r,c) in enumerate([(.228,"#351f2b"),(.19,"#ffa94f"),(.136,"#352c3c"),(.107,"#74f5de")]):
                        m.bar(add(p,(0,side*j*.015,0)),add(p,(0,side*(j+1)*.015,0)),r,c,10)
        for x in (xlist[0],xlist[-1]):
            for k in range(5):
                m.group(3)
                m.face([point(x,s,z) for s,z in [(1,-k*.36),(-1,-k*.36),(-1,-(k+1)*.36),(1,-(k+1)*.36)]],
                    ("#623441","#52323b","#46313c","#613533","#352330")[k])
        m.group(6)
        # Individual deck planks with caulk lines and staggered joints.
        for i,(u,v) in enumerate(zip(xlist,xlist[1:])):
            for j in range(22):
                vs=[]
                for x,k in [(u,j),(v,j),(v,j+1),(u,j+1)]:
                    vs.append((x,width(x)*(k/11-1),point(x,1)[2]))
                basecolor=["#b36340","#bf7046","#cb7948","#bd6c48","#b26743","#c4744a"][j%6]
                m.face(vs,tint(basecolor,1+.047*sin(i*17+j)))
                m.group(7)
                if j>0:
                    m.face([vs[0],vs[1],add(vs[1],(0,.012,0)),add(vs[0],(0,.012,0))],"#874837")
                if (i+j*2)%5==0:m.face([vs[0],vs[3],add(vs[3],(.018,0,0)),add(vs[0],(.018,0,0))],"#995337")
                m.group(6)
        m.group(9)
        m.bar((4.21,0,.045),(6.49,0,1.05),.13,"#66343b",8,.065)
        m.bar((6.21,0,.926),(6.48,0,1.052),.081,GOLD,8)
        m.rope((5.06,0,-.35),(6.49,0,1.05),.022,"#502d37",.125)
        for x,y,height in [(-1.16,1.54,5.84),(2.18,1.19,4.32)]:
            m.group(13)
            m.bar((x,y,0),(x,y,height),.122,"#54333a",9,.057)
            for h in (.12,.42,1.32,height-.32):
                m.lathe(x,y,[(h,.151),(h+.079,.151)],GOLD,8)
            m.lathe(x,y,[(height-.44,.27),(height-.193,.392),(height-.157,.404)],["#623644","#ffb450"],9)
            m.ball(x,y,height,.098,.095,.103,GOLD,7)
        m.group(14)
        for a,b in [((-4.96,.36,.29),(-1.16,1.54,5.71)),((-1.16,1.54,5.78),(2.18,1.19,4.27)),((2.18,1.19,4.24),(6.43,0,1.012))]:
            m.rope(a,b,.022,"#28223a",.125,9)
        for j in range(8):
            x,y,z=mix((-4.95,.36,.29),(-1.16,1.54,5.71),.11+.101*j)
            m.face([(x,y,z-.085),(x+.172,y,z+.14),(x+.32,y,z-.254)],(main,TEAL,CREAM,GOLD)[j%4])
        canvas(m,-1.16,1.54,4.41,3.97,2.79,main,"skull")
        canvas(m,-1.16,1.54,5.404,2.74,.84,main,"top")
        canvas(m,2.18,1.19,3.78,2.33,2.18,main,"stripe")
        m.group(20)
        # Triangular staysail.
        for j in range(9):
            u=j/9;v=(j+1)/9
            def edge(q,upper):
                return (3.41+2.508*q,.84-.68*q-.168*sin(pi*q),1.235+(1-q)*(1.756 if upper else -.049)-.18*sin(pi*q))
            m.face([edge(u,True),edge(v,True),edge(v,False),edge(u,False)],tint(CREAM if j not in (2,3) else main,.87+.13*sin(pi*u)))
        m.group(25)
        # Quarterdeck and brass wheel.
        m.cube(-4.28,.025,.127,1.23,2.04,.263,"#6f3638",.21)
        m.cube(-4.28,.025,.284,1.25,2.08,.075,"#df8b53",.19)
        for i in range(3):m.cube(-3.297-.16*i,.12,.061+i*.083,.222,1.05,.119,"#9a5239")
        m.cube(-4.27,.06,.725,.242,.29,.92,"#643645",.03)
        m.group(26)
        hub=(-4.27,-.073,1.078)
        for j in range(10):
            def rim(k,r):
                return add(hub,(cos(TAU*k/10)*r,0,sin(TAU*k/10)*r))
            m.bar(hub,rim(j,.563),.034,"#633543")
            m.bar(rim(j,.42),rim(j+1,.42),.057,"#e69544")
            m.ball(*rim(j,.557),.062,.064,.061,GOLD,5)
        m.group(27)
        m.bar(hub,add(hub,(0,-.151,0)),.118,GOLD,8)
        for x,y in [(-3.57,.98),(3.7,.58),(-4.39,-.826),(4.073,-.32)]:
            m.group(28)
            z=.31 if x<-4 else .01
            m.lathe(x,y,[(z,.178),(z+.25,.232),(z+.512,.18)],"#935039",9)
            for v in (.09,.37):m.lathe(x,y,[(z+v,.225),(z+v+.061,.225)],"#393143",9)
            m.lathe(x,y,[(z+.501,.181),(z+.52,.181)],"#d58840",10)
    # Far rail lives behind the crew and near rail frames the foreground.
    side=-1 if fore else 1
    m.group(10)
    for x1,x2 in zip(xlist,xlist[1:]):
        m.bar(point(x1,side,.046),point(x2,side,.046),.075,"#ffae55",6)
        m.bar(point(x1,side,.271),point(x2,side,.271),.047,"#693037",6)
    for x in xlist:
        m.bar(point(x,side,0),point(x,side,.311),.056,"#662e37",5)
        if x in (-4.62,-2,2,4.4):
            m.group(12)
            lantern(m,*point(x,side,.234))
            m.group(10)
    return m

@lru_cache(10)
def ship_layer(scheme,fore,yaw,pitch):
    cam=Camera(yaw,pitch)
    img=G.QImage(1740,1200,G.QImage.Format_ARGB32_Premultiplied)
    img.fill(C.Qt.transparent)
    p=G.QPainter(img)
    try:vessel(scheme,fore).paint(p,cam,800,803,122)
    finally:p.end()
    return img

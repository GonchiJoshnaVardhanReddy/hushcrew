"""Nightjar skies, water, rigging and sound. No external asset or audio requests."""
import time, random, wave, array, sys, tempfile, os, shutil
from hushcrew.desktop.models import C,G,Camera,ship_layer,TAU,width
from math import sin,cos,pi
Qt=C.Qt
pt=C.QPointF
rect=C.QRectF
def rgba(hexcolor,alpha):
    c=G.QColor(hexcolor);c.setAlpha(max(0,min(255,int(alpha))))
    return c
def poly(p,color,points):
    p.setPen(Qt.NoPen);p.setBrush(G.QColor(color))
    p.drawPolygon(G.QPolygonF([pt(*a) for a in points]))
def disc(p,x,y,rx,ry,col):
    p.setPen(Qt.NoPen);p.setBrush(G.QColor(col))
    p.drawEllipse(pt(x,y),rx,ry)
def line(p,a,b,col,width=1):
    p.setPen(G.QPen(G.QColor(col),width,Qt.SolidLine,Qt.RoundCap))
    p.drawLine(pt(*a),pt(*b))
def glow(p,x,y,r,color,alpha=155):
    light=G.QRadialGradient(pt(x,y),r)
    light.setColorAt(0,rgba(color,alpha));light.setColorAt(1,rgba(color,0))
    p.setPen(Qt.NoPen);p.setBrush(G.QBrush(light));p.drawEllipse(pt(x,y),r,r)
def ramp(p,w,start,end,colors):
    g=G.QLinearGradient(0,start,0,end)
    for t,c in colors:g.setColorAt(t,G.QColor(c))
    p.fillRect(rect(0,start,w,end-start),G.QBrush(g))

PALETTE={
 "Twilight":("#151832","#403558","#a55b74","#ff985e","#ffe29c","#4f6584","#214665","#102c44","#0a1f31"),
 "Day":("#204f72","#397699","#75c0ce","#ffe5bb","#ffffce","#79bccc","#338da5","#135376","#092f4d"),
 "Night":("#0c1024","#181e40","#394272","#88668b","#e2fafd","#375782","#193b5c","#0d2542","#091629")
}
def daylight(value):
    if value!="Local time":return value
    h=time.localtime().tm_hour
    return "Day" if 7<=h<=16 else "Twilight" if h in (5,6,17,18,19) else "Night"

def backdrop(w,h,light):
    pic=G.QImage(w,h,G.QImage.Format_ARGB32_Premultiplied);pic.fill(Qt.transparent)
    p=G.QPainter(pic)
    try:
        rng=random.Random(421)
        p.setRenderHint(G.QPainter.Antialiasing)
        a,b,c,d,e,f,g,i,j=PALETTE[light]
        hz=h*.401
        ramp(p,w,0,hz+1,[(0,a),(.32,b),(.72,c),(.98,d),(1,e)])
        ramp(p,w,hz,h,[(0,f),(.10,g),(.42,i),(1,j)])
        sx=w*.797;sy=hz*.592;r=min(w,h)*.066
        for k in range(116):
            x=rng.random()*w;y=rng.random()*hz*.76
            size=rng.choice([.52,.56,.83,1.08])
            col=rgba("#ffedd0",rng.randint(85,192) if light!="Day" else 46)
            disc(p,x,y,size,size,col)
            if k%13==0:line(p,(x,y-3),(x,y+3),col,.8);line(p,(x-2.2,y),(x+2.2,y),col,.8)
        glow(p,sx,sy,r*3.7,e,110)
        disc(p,sx,sy,r,r,e)
        if light=="Night":disc(p,sx+r*.38,sy-r*.23,r*.85,r*.85,b)
        for k in range(23):
            x=rng.random()*w;y=hz*(.36+rng.random()*.55);l=rng.uniform(.034,.17)*w
            color=rgba("#ffc092" if light=="Twilight" else "#c4daff",rng.randint(25,86))
            poly(p,color,[(x-l*.6,y),(x-.31*l,y-3),(x-l*.06,y-4),(x+l*.02,y-8),(x+l*.4,y-5),(x+l*.52,y-2),(x+l*.85,y)])
        for k in range(510):
            t=rng.random()
            x=sx+(rng.random()-.5)*(.12+.22*t)*w
            y=hz+t*t*h*.48
            l=(.25+rng.random())*(5+22*t)
            line(p,(x,y),(x+l,y),rgba(e,104*(1-t)**2),rng.uniform(.6,2.4))
        for side in (-1,1):
            for layer in range(3):
                height=hz*(.36-.042*layer)
                col=("#555076","#383d62","#202f4b")[layer] if light!="Day" else ("#699aaf","#40748b","#23526b")[layer]
                span=w*(.48-.105*layer)
                coast=[]
                for k in range(45):
                    dx=k/44
                    x=span*dx if side<0 else w-span*dx
                    y=hz-height*(1-dx)**1.8*(.65+.36*sin(15*dx+side*layer*2)+rng.random()*.21)
                    coast.append((x,y))
                end=hz+layer*6
                poly(p,col,coast+[(coast[-1][0],end),(coast[0][0],end)])
                for _ in range(55):
                    x,y=rng.choice(coast[:37]);y+=rng.random()*(end-y)
                    line(p,(x,y),(x+2,y),rgba(e,rng.randint(26,144)),1)
                for _ in range(60):
                    t=rng.random();x=span*t if side<0 else w-span*t
                    y=end+rng.random()**2*height*(1-t)
                    line(p,(x,y),(x+rng.random()*18,y),rgba(col,95),1.6)
        # The lighthouse on the western spit.
        x=w*.106; y=hz*.938; s=min(w,h)/620
        colors=("#332941","#ffd59c","#a44349","#4b3955")
        for k in range(4):
            top=(k+1)*12*s;bot=k*12*s
            poly(p,colors[k],[(x+a*(10-v*.116/s)*s,y-v) for a,v in ((-1,bot),(1,bot),(1,top),(-1,top))])
        y-=49*s
        poly(p,"#30233e",[(x-8*s,y-8*s),(x,y-16*s),(x+8*s,y-8*s)])
        p.fillRect(rect(x-4*s,y-8*s,8*s,8*s),G.QColor("#ffecac"))
        poly(p,rgba("#fff5c9",43),[(x,y-5*s),(x+158*s,y-27*s),(x+150*s,y+8*s)])
        glow(p,x,y-4*s,19*s,"#ffcb68",170)
        for _ in range(220):
            x=rng.random()*w;y=hz+rng.random()*(h-hz)
            l=rng.uniform(.004,.076)*w
            col=rgba("#5edacb" if rng.random()<.68 else "#08192d",rng.randint(12,43))
            poly(p,col,[(x-l*.5,y),(x-l*.25,y-1.1),(x+l*.15,y-1.1),(x+l*.51,y),(x+l*.086,y+1.55),(x-l*.39,y+.97)])
    finally:p.end()
    return pic

def water(p,w,h,t,weather):
    p.setRenderHint(G.QPainter.Antialiasing)
    for i in range(160):
        f=(i*7.473)%1
        x=w*((i*.28384-t*(.004+f*.026))%1)
        y=h*(.41+.57*f)+2.5*sin(1.72*t+i)
        delta=.5+.5*sin(t*1.4+i*1.96)
        l=(6+f*19)*(.46+delta)
        line(p,(x,y),(x+l,y),rgba("#90f4e2",17+delta*56),.6+f)
    for i in range(5):
        x=w*((.268+t*.012+i*.018)%1);y=h*(.26+.017*sin(i*8)+.007*sin(t+i))
        if x>.5*w and x<.68*w:continue
        a=sin(t*4+i)*2.4
        for d in (-1,1):line(p,(x,y),(x+d*4.6,y+a-1.8),"#2a273e",1.45)

def atmosphere(p,w,h,t,weather,light):
    if weather=="Changing": weather=("Clear","Rain","Clear","Fireflies")[int(t/40)%4]
    if weather=="Rain":
        p.fillRect(rect(0,0,w,h),rgba("#122644",46))
        for i in range(171):
            x=((i*.7384-t*.195)%1)*w;y=((i*.45741+t*(.64+.295*(i%4)))%1)*h
            line(p,(x,y),(x-2,y+8),rgba("#badcef",33+i%60),1.05)
    if weather=="Fireflies":
        for i in range(31):
            x=(.5+.47*sin(i*17+t*.171))*w;y=(.54+.347*sin(i*3.234+t*.419))*h
            glow(p,x,y,12,"#a6ffd2",65)
            disc(p,x,y,1.9,1.9,rgba("#d2ffa6",156+90*sin(t*3+i)))

class Hull:
    def __init__(self,w,h,secs,scheme,yaw=.32,zoom=1,loading=False):
        self.t=secs
        self.yaw=yaw
        self.pitch=.565
        self.cam=Camera(yaw,self.pitch)
        self.k=k=min(w/12.84,h/10.10)*zoom
        self.cx=w*.5-k*.42+(sin(secs*1.18)*k*.054 if not loading else k*1.78*sin(secs*.95-.69))
        self.cy=h*.496+k*1.55+cos(secs*1.61)*k*.074
        self.scheme=scheme
        self.roll=sin(secs*1.185)*.011
    def screen(self,x,y,z=0):
        a,b,_=self.cam.project((x,y,z))
        return (self.cx+self.k*(a*cos(self.roll)-b*sin(self.roll)),self.cy+self.k*(a*sin(self.roll)+b*cos(self.roll)))
    def unproject(self,x,y):
        u=(x-self.cx)/self.k;v=(y-self.cy)/self.k
        return self.cam.deck(u*cos(self.roll)+v*sin(self.roll),v*cos(self.roll)-u*sin(self.roll))
    def trace(self,p):
        for i in range(4):
            waves=[self.screen(x,s*(width(x)*.83+.21+i*.072),-1.63) for s in (-1,1) for x in [k*s/10 for k in range(-44,45)]]
            poly(p,rgba(["#081628","#0a4d5c","#1c8282","#54c2ba"][i],(149,97,77,34)[i]),waves)
        for i in range(135):
            s=(-1,1)[i%2];x=4.8-((i*.0744+self.t*.163)%1)*13
            y=s*(width(max(x,-3.3))*.868+.20+sin(i*1.73)*.19+max(0,1-x)*(.015+i%5*.019))
            a=self.screen(x,y,-1.73);b=self.screen(x-.18-i%7*.052,y,-1.72)
            line(p,a,b,rgba("#90fff4",max(0,10+x)*9+31 if x>-6 else 21),self.k*.016*(1+i%3))
    def layer(self,p,near):
        p.save()
        p.translate(self.cx,self.cy);p.rotate(self.roll*180/pi)
        ratio=self.k/122
        p.setRenderHint(G.QPainter.SmoothPixmapTransform)
        p.drawImage(rect(-800*ratio,-803*ratio,1740*ratio,1200*ratio),ship_layer(self.scheme,near,self.yaw,self.pitch))
        p.restore()
        if near:
            for x in (-4.62,-2,2,4.4):
                xx,yy=self.screen(x,-width(x),.572+.098*max(x-3.5,0)**2+.06*max(-x-3.75,0)**2)
                glow(p,xx,yy,self.k*.43,"#ffae39",105+16*sin(self.t*4+x))
                disc(p,xx,yy,self.k*.046,self.k*.07,"#fff7c0")
            for i in range(54):
                t=(i*.18+self.t*.296)%1
                x=4.59-t*9.4
                xy=self.screen(x,-.782*width(x)-.18-.121*sin(i*52),-1.68+.049*sin(self.t*4+i))
                line(p,xy,(xy[0]-self.k*.102,xy[1]+1),rgba("#a2ffed",119+i%45),self.k*.026)
        else:
            # Wind ripples the swallowtail flags independently of the hull.
            for x,y,z,col in [(-1.16,1.54,5.84,"#202139"),(2.18,1.19,4.32,"#ff9651")]:
                k=1.12 if x<0 else .73
                def edge(q,v,x=x,y=y,z=z,k=k):
                    return self.screen(x-q*1.21*k,y,z+k*(.08*sin(6*q-self.t*4)*q-v*.365-.08*q))
                for j in range(10):
                    t=j*.1;u=t+.1
                    poly(p,col,[edge(t,0),edge(u,0),edge(u,1),edge(t,1)])
                for sign in (0,1):
                    poly(p,col,[edge(1,sign),edge(1.27,sign),edge(1,.5)])
                line(p,edge(.32,.5),edge(.62,.5),"#ffcf87",max(1,self.k*.032))
                line(p,edge(.47,.22),edge(.47,.78),"#ffcf87",max(1,self.k*.032))

class Surf:
    """Optional local wave loop. Output goes only to the selected OS player."""
    def __init__(self,parent):
        self.player=C.QProcess(parent)
        self.player.finished.connect(self.again)
        self.file=None
        self.active=False
    def again(self,code,*_):
        if code:self.active=False
        elif self.active:self.player.start(self.command,[self.file])
    def play(self):
        if self.active:self.stop();return True
        if sys.platform!="win32":
            self.command=shutil.which("afplay") if sys.platform=="darwin" else shutil.which("paplay") or shutil.which("aplay")
            if not self.command:return False
        if not self.file:
            f=tempfile.NamedTemporaryFile(suffix=".wav",delete=False)
            self.file=f.name
            f.close()
            data=array.array("h")
            rng=random.Random(60)
            low=high=0
            for i in range(11025*10):
                x=rng.uniform(-1,1)
                low=.974*low+.026*x;high=.77*high+.23*x
                t=i/11025
                swell=(1-cos(t*TAU*.2))*.5
                data.append(int((low*5900+high*1580*swell)*(.46+swell)*min(1,t*3,(10-t)*3)))
            if sys.byteorder!="little":data.byteswap()
            with wave.open(self.file,"wb") as wav:
                wav.setparams((1,2,11025,len(data),"NONE",""));wav.writeframes(data.tobytes())
        if sys.platform=="win32":
            import winsound
            winsound.PlaySound(self.file,winsound.SND_ASYNC|winsound.SND_FILENAME|winsound.SND_LOOP)
        else:
            self.player.start(self.command,[self.file])
            if not self.player.waitForStarted(550):return False
        self.active=True
        return True
    def stop(self):
        if self.active and sys.platform=="win32":
            import winsound
            winsound.PlaySound(None,0)
        self.active=False
        if self.player.state()!=C.QProcess.NotRunning:
            self.player.terminate()
            if not self.player.waitForFinished(300):self.player.kill()
        if self.file:
            try:os.unlink(self.file)
            except OSError:pass
            self.file=None

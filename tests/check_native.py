"""Run with a Qt Python. Pass the engine's Python path as argv[1] when different."""
import json,os,sys,tempfile,time,traceback,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from desktop import Desk,BRAND,NAV
from widgets import W,C,Form,theme,Sprite
qt=W.QApplication([])
theme(qt)
python=sys.argv[1] if len(sys.argv)>1 else sys.executable
def report(*args):
    traceback.print_exception(*args)
    os._exit(3)
sys.excepthook=report

def settle(d):
    end=time.monotonic()+40
    while time.monotonic()<end:
        qt.processEvents()
        if not d.busy: break
        if d.failed:raise AssertionError("Engine failed")
        time.sleep(.01)
    assert not d.busy and not d.failed
    for _ in range(3): qt.processEvents()

def click(d,text):
    options=[w for w in d.body.findChildren(W.QPushButton) if w.isVisible() and w.text().strip()==text]
    assert options,(text,d.page,[w.text() for w in d.body.findChildren(W.QPushButton)])
    options[0].click()
    settle(d)
def fill(d,key,value):
    e=d.findChild(W.QWidget,key)
    assert e is not None,key
    if isinstance(e,W.QPlainTextEdit): e.setPlainText(value)
    else:e.setText(value)
def submit(values):
    def action():
        f=W.QApplication.activeModalWidget()
        assert isinstance(f,Form)
        for k,v in values.items():
            w=f.items[k]
            if isinstance(w,W.QComboBox):w.setCurrentIndex(w.findData(v))
            elif isinstance(w,W.QCheckBox):w.setChecked(v)
            elif isinstance(w,W.QPlainTextEdit):w.setPlainText(v)
            else:w.setText(v)
        f.accept()
    C.QTimer.singleShot(50,action)
def open_window():
    d=Desk(python)
    d.error=lambda text: (_ for _ in ()).throw(AssertionError(text))
    d.show()
    settle(d)
    assert d.windowTitle()==BRAND
    return d
def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["HUSHCREW_DIR"]=tmp
        d=open_window()
        assert d.s["locked"] and not d.s["exists"]
        pw="only test words"
        fill(d,"password",pw)
        fill(d,"confirm",pw)
        click(d,"Create workspace")
        fill(d,"chiefName","Lora")
        click(d,"Meet my chief")
        click(d,"Use Guided mode   ·   offline")
        for text in ("Hana","Director","Junco","Payroll","Verify supplied access approvals","Review with HR"):
            fill(d,"response",text)
            click(d,"Open my desk" if text=="Review with HR" else "Continue")
        for i in range(8):
            assert d.s["studio"]["guide"]==i
            click(d,"Next" if i<7 else "Finish")
        assert d.page=="overview"
        click(d,"Chat with Lora")
        fill(d,"chatQuestion","Who’s on the team?")
        click(d,"Send")
        assert "Lora" in d.chief()["thread"][0]["answer"]
        submit(dict(title="Sample access review",source="Register 4",group="Access review",notes="Review pending a dated owner approval."))
        click(d,"Delegate")
        case=d.s["cases"][0]
        assert case["work"] and case["opinions"] and case["messages"]
        submit(dict(reason="Accurate summary",verdict="correct"))
        click(d,"Grade")
        assert d.s["cases"][0]["work"][0]["grade"]["verdict"]=="correct"
        click(d,"Security team")
        click(d,"Profile")
        submit(dict(name="Nori",voice="Coach",color=2,user="Keep it clear",soul="Be kind"))
        click(d,"Customize")
        assert d.chief()["name"]=="Nori" and d.chief()["persona"]["color"]==2
        click(d,"Memory")
        submit(dict(text="Check original owner",pinned=True))
        click(d,"Add note")
        assert d.chief()["lessons"][0]["pinned"]
        click(d,"Settings")
        click(d,"Turn off")
        assert d.s["studio"]["paused"]
        click(d,"Lock workspace")
        assert d.s["locked"]
        d.close()
        qt.processEvents()
        d=open_window()
        assert d.s["exists"]
        fill(d,"password",pw)
        click(d,"Unlock workspace")
        assert d.chief()["name"]=="Nori" and d.s["cases"][0]["id"]==case["id"]
        d.resize(980,680)
        for key in [k for k,_,_ in NAV]+["case","connections","agent","notes"]:
            d.go(key,case["id"] if key=="case" else d.chief()["id"])
            settle(d)
            assert not d.grab().isNull()
        d.close()
        qt.processEvents()
        print("Native Qt flow passed. Setup, 8 guide steps, chat, delegation, grading, identity, memory, lock, reopen and all views.")
if __name__=="__main__":main()

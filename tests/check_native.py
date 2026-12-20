"""Run with a Qt Python. Pass the engine's Python path as argv[1] when different."""
import json,os,sys,tempfile,time,traceback
from contextlib import contextmanager
from unittest.mock import patch
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from hushcrew.desktop.desktop import Desk,BRAND,NAV
from hushcrew.desktop.widgets import W,C,Form,theme,Qt,G
from hushcrew.desktop.models import character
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
def press_at(widget,point):
    for kind,btn in [(C.QEvent.MouseButtonPress,Qt.LeftButton),(C.QEvent.MouseButtonRelease,Qt.NoButton)]:
        ev=G.QMouseEvent(kind,C.QPointF(point),Qt.LeftButton,btn,Qt.NoModifier)
        W.QApplication.sendEvent(widget,ev)
    qt.processEvents()

def first_boarding(d):
    assert d.page=="ship"
    sea=d.sea
    key=d.chief()["id"]
    assert len(sea.hits)==1 and key==sea.choice
    click(d,"Rest")
    assert sea.actors[key]["asleep"]
    press_at(sea,sea.hits[0][1].center())
    assert not sea.actors[key]["asleep"] and sea.actors[key]["pose"]=="wake"
    click(d,"Wave")
    assert sea.actors[key]["pose"]=="greet"
    sea.clock.stop()
    dx,dy=sea.hull.screen(1.17,-.63)
    press_at(sea,C.QPointF(dx,dy))
    assert sea.actors[key]["goal"] is not None
    for _ in range(60):sea.advance(.05)
    x,y=sea.actors[key]["pos"]
    assert abs(x-1.17)<.04 and abs(y+.63)<.04
    for delta in (-.35,.45):
        sea.rotate(delta);sea.magnify(delta*.3)
        sea.grab()
        rx,ry=sea.hull.unproject(*sea.hull.screen(x,y))
        assert abs(rx-x)+abs(ry-y)<1e-6
    click(d,"Reset")
    assert sea.yaw==.32 and sea.zoom==1
    before=d.s["rev"]
    assert not sea.move_to(5,5)
    click(d,"Rest");click(d,"Wake")
    assert d.s["rev"]==before
    click(d,"Pause")
    assert d.sea.paused and d.sea.move_to(0,0)
    assert d.sea.actors[key]["pos"]==(0,0)
    click(d,"Resume")
    submit(dict(ship="Skylark",weather="Rain",light="Night",sails="Jade"))
    click(d,"Customize")
    assert d.sea.prefs["ship"]=="Skylark" and d.sea.prefs["sails"]=="Jade"
    submit(dict(gear=0))
    click(d,"Locker")
    assert d.chief()["gear"]==0
    submit(dict(role="triage"))
    click(d,"Hire")
    assert d.page=="ship" and len(d.sea.actors)==2
    sea=d.sea
    sea.clock.stop()
    for _ in range(100):sea.advance(.05)
    peer=next(k for k in sea.actors if k!=key)
    press_at(d.sailors[key],C.QPoint(4,5))
    assert sea.choice==key
    before=d.s["rev"]
    submit(dict(peer=peer))
    click(d,"Meet")
    for _ in range(110):sea.advance(.05)
    assert sea.actors[key]["goal"] is None and sea.actors[key]["meeting"] is None
    assert sea.bubble[peer][2]=="Aye, ready!"
    assert d.s["rev"]==before and not d.s["runs"]
    for i in range(10):
        assert not character(i,i,"work",3).isNull()
        assert character(i,i,"work",3)!=character(i,i,"rest",3)
    click(d,"Desk")
    click(d,"Urgent   0")
    click(d,"Open   0")
    assert d.page=="overview"

@contextmanager
def approve_sample(desk, expected):
    """Handle exactly one engine confirmation in the disposable Guided fixture."""
    def respond(parent, title, summary, buttons, default):
        assert parent is desk and title == "Confirm workspace change"
        assert expected in summary and "Model connection" in summary
        assert default == W.QMessageBox.StandardButton.No
        return W.QMessageBox.StandardButton.Yes
    with patch.object(W.QMessageBox, "question", side_effect=respond) as question:
        yield
        question.assert_called_once()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["HUSHCREW_DIR"]=tmp
        d=open_window()
        assert d.s["locked"] and not d.s["exists"]
        pw="only test words"
        fill(d,"password",pw)
        fill(d,"confirm",pw)
        click(d,"Create workspace")
        click(d,"Use Guided mode   ·   offline")
        fill(d,"chiefName","Lora")
        click(d,"Meet my chief")
        for text in ("Hana","Director","Junco","Payroll","Verify supplied access approvals","Review with HR"):
            fill(d,"response",text)
            click(d,"Open my desk" if text=="Review with HR" else "Continue")
        for i in range(8):
            assert d.s["studio"]["guide"]==i
            click(d,"Next" if i<7 else "Finish")
        assert d.page=="overview"
        assert not any(w.text()=="Ship" for w in d.body.findChildren(W.QPushButton))
        assert all(w.icon().isNull() for w in d.body.findChildren(W.QPushButton) if w.objectName() in ("nav","selected"))
        # Exercise the archived view directly without exposing it in navigation.
        d.go("ship")
        settle(d)
        first_boarding(d)
        click(d,"Chat with Lora")
        if os.getenv("SNAPS"):d.grab().save(str(Path(os.environ["SNAPS"])/"native-chief.png"))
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
        with patch.object(d,"confirm",side_effect=lambda txt,action,data:d.send(action,data)):
            with approve_sample(d, "Enable automatic review for future cases"):
                click(d,"Enable continuous review")
            assert d.s["studio"]["continuous"]
            click(d,"Stop continuous review")
            assert not d.s["studio"].get("continuous")
        with patch("hushcrew.desktop.pages.show_text") as notice:
            click(d,"Create recovery copy")
            notice.assert_called_once()
        backup=next((Path(tmp)/"recovery").glob("manual-*.hcrew"))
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
        assert d.page=="overview" and d.sea is None
        d.go("integrations")
        settle(d)
        toggle="Dark mode" if any(w.text()=="Dark mode" for w in d.body.findChildren(W.QPushButton)) else "Light mode"
        click(d,toggle)
        with approve_sample(d, "Read new alerts and run reviews with the current model"):
            d.send("alertSource",dict(feed="app",enabled=True))
            settle(d)
        source=d.s["alertSources"][0]
        (Path(source["path"])/"one.json").write_text(json.dumps(source["sample"]))
        last=d.last
        d.poll_alerts()
        settle(d)
        assert d.last==last and len(d.s["cases"][0]["followups"])==2
        click(d,"Dark mode" if toggle=="Light mode" else "Light mode")
        d.go("ship")
        settle(d)
        assert d.sea.prefs["ship"]=="Skylark" and d.sea.paused
        d.resize(980,680)
        for key in ["ship"]+[k for k,_,_ in NAV]+["case","connections","agent","notes"]:
            d.go(key,case["id"] if key=="case" else d.chief()["id"])
            if key=="overview":
                search=d.body.findChild(W.QLineEdit)
                search.setText("no-match-000")
                assert not any(w.isVisible() for w in d.body.findChildren(W.QFrame,"issue"))
                search.clear()
                d.body.findChild(W.QComboBox).setCurrentIndex(1)
            settle(d)
            assert not d.grab().isNull()
        d.close()
        qt.processEvents()
        restored=Path(tmp)/"restore-test"
        restored.mkdir()
        (restored/"restore.hcrew").write_bytes(backup.read_bytes())
        os.environ["HUSHCREW_DIR"]=str(restored)
        d=open_window()
        assert d.s["restore"]
        fill(d,"password",pw)
        fill(d,"confirm",pw)
        click(d,"Restore workspace")
        assert d.chief()["name"]=="Nori" and d.s["cases"][0]["id"]==case["id"]
        assert not d.s["operations"]["enabled"]
        d.close()
        qt.processEvents()
        print("Native Qt flow passed. Backup, restore, Setup, 8 guide steps, deck controls, hire, meeting, motion, ship and crew settings, chat, delegation, grading, identity, memory, lock, reopen and all views.")
if __name__=="__main__":main()

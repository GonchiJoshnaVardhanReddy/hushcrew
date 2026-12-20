"""Personalization, onboarding, the chief's conversation and bounded delegation."""
import re
from hushcrew.access import model_policy
from hushcrew.core.domain import ROLES, CLOSED, active, field, require, pick, now, uid, log, month

VOICES = {
    "Calm": "Sound steady and reassuring. Give one clear next step, then explain why.",
    "Direct": "Lead with the decision. Use short, precise sentences and avoid filler.",
    "Coach": "Explain the reasoning in plain language. End with one useful question.",
    "Analytical": "Distinguish what is known, what is uncertain and what would resolve it.",
}
LEADS = {"Calm":"Let’s take it one step at a time.", "Direct":"Here’s the short version.",
         "Coach":"Let’s work through this together.", "Analytical":"Here’s what the records show."}
STYLES = [
    ("Calm", "Be an approachable security lead. State the most important open decision first."),
    ("Direct", "Be concise. Separate supplied alerts from follow-up questions."),
    ("Analytical", "Keep a careful chronology. Label uncertain times explicitly."),
    ("Direct", "Write a calm handoff with a named next owner."),
    ("Analytical", "Separate requests, approvals and expiry dates."),
    ("Calm", "Be meticulous about sources. Keep unfamiliar terms easy to understand."),
    ("Analytical", "Pair each conclusion with evidence and a clear decision point."),
    ("Coach", "Explain data use, consent and oversight in plain language."),
    ("Direct", "Summarize control records by responsible owner."),
    ("Coach", "Translate policy obligations into short, checkable decisions."),
]
STEPS = (("name",60),("job",100),("company",80),("business",600))
ACTIONS = {"rigging","outfit","identify","intake","guide","autoReview","continuous","chiefChat","clearChat","motion"}
def ensure(a):
    i=list(ROLES).index(a["role"])
    voice,soul=STYLES[i]
    a.setdefault("persona",dict(voice=voice,soul=soul,user="",color=i,version=1))
    if a["role"]=="chief":
        a.setdefault("thread",[])

def prepare(s):
    for a in s["agents"]:
        ensure(a)
    ui=s.setdefault("studio",{})
    ui.setdefault("auto",False)
    ui.setdefault("paused",False)
    ui.setdefault("guide",0)
    ui.setdefault("named",bool(s.get("profile") or s.get("onboarding")))
    ui.setdefault("step",5 if s.get("onboarding",{}).get("question") else 0)

def identity(s,data):
    a=pick(s["agents"],data.get("id"))
    require(a["active"],"A retired identity cannot be edited.")
    name=field(data,"name",32)
    require(re.fullmatch(r"[^\W_][\w .’'-]{0,31}",name) is not None,
            "Start with a letter or number. Use letters, numbers, spaces, underscores, apostrophes, dots or dashes.")
    require(not any(other["id"]!=a["id"] and other["active"] and other["name"].casefold()==name.casefold()
                    for other in s["agents"]), "Choose a unique name for this team member.")
    voice=field(data,"voice",24)
    color=data.get("color")
    require(voice in VOICES and type(color) is int and 0<=color<10,"Select an available voice and suit.")
    persona=dict(soul=field(data,"soul",1400,True),user=field(data,"user",1400,True),
                 voice=voice,color=color,version=a["persona"]["version"]+1)
    a.update(name=name,persona=persona)
    if a["role"]=="chief":
        s["studio"]["named"]=True
    log(s,"Identity updated",f"{a['id']} · v{persona['version']}")

def preferences(a):
    # Markdown remains data in the unprivileged context. No file evaluation.
    p=a["persona"]
    return {"displayName":a["name"],"SOUL.md":p["soul"],"USER.md":p["user"]}

def chat_history(agent, connection):
    return [dict(question=t["question"][:600], answer=t["answer"][:800])
            for t in agent["thread"][-6:] if connection and t.get("chatConnection") == connection]


def recap(s):
    from hushcrew.access import case_access
    cases=[c for c in s["cases"] if c["state"] not in CLOSED and case_access.standard(c)]
    cases.sort(key=lambda c: ["Urgent","High","Normal","Low"].index(c["priority"]))
    team=[a for a in s["agents"] if a["active"]]
    tasks=sorted([(t["due"],c["number"]) for c in cases for t in c.get("followups",[]) if not t["done"]])
    return dict(openTasks=len(tasks),deadlines=[dict(due=d,number=n) for d,n in tasks[:6]],open=len(cases),reviews=sum(c["state"]=="Review" or any(not o["grade"] for o in c["opinions"]) for c in cases),
        top=[dict(number=c["number"],priority=c["priority"],workflow=c["group"],state=c["state"]) for c in cases[:6]],
        crew=[dict(name=a["name"],job=ROLES[a["role"]][0]) for a in team],
        suggestions=sum(r["state"]=="Pending" and case_access.rules_allowed(s, r) for r in s["rules"]),
        remaining=max(0,s["limit"]-month(s)["runs"]))

def local_answer(s,question,info,a):
    q=question.casefold()
    if any(term in q for term in ("budget","cost","limits","requests")):
        message=f"{info['remaining']} workspace model requests remain this month. Each role also has a cap. Guided mode uses no model requests."
    elif any(term in q for term in ("task","todo","to-do","deadline","due","plan my")):
        message=f"{info['openTasks']} open follow-ups. Earliest due first."
        if info["deadlines"]:
            message+="\n"+"\n".join(f"SEC-{t['number']:03} · due {t['due']}" for t in info["deadlines"])
    elif any(term in q for term in ("team","crew","staff","hire","roster")):
        message="On duty\n"+"\n".join(person["name"]+" · "+person["job"] for person in info["crew"])
        message+="\nA new case can bring in a qualified specialist automatically."
    elif any(term in q for term in ("learn","procedure","memory")):
        message=f"{info['suggestions']} checks await your decision in Learning. Read the linked reviews before approving a check. Use a team member’s Memory for private notes."
    elif any(term in q for term in ("priority","priorities","next","cases","open","review","status","first","today","queue","brief")):
        message=f"{info['open']} open cases. {info['reviews']} awaiting review."
        if info["top"]:
            message+="\n"+"\n".join(f"SEC-{c['number']:03} · {c['priority']} · {c['workflow']} · {c['state']}" for c in info["top"])
        else:
            message+=" Start by delegating a sanitized record. Give it a clear source and owner."
    else:
        message="I can show the review queue, team, learning checks or budget here in Guided mode. Choose Delegate for a team review, or connect a model for open-ended questions."
    return LEADS[a["persona"]["voice"]]+"\n\n"+message

def add_turn(a,question,answer,method,cid=None):
    a["thread"].append(dict(id=uid(),question=question,answer=answer,by=a["name"],at=now(),
                            method=method,case=cid,version=a["persona"]["version"]))
    del a["thread"][:-50]

async def command(s,key,action,data,infer,live):
    from hushcrew.agents import memory
    from hushcrew.access import model_policy
    ui=s["studio"]
    if action=="identify":
        identity(s,data)
    elif action=="intake":
        require(not s["profile"] and ui["named"] and s["provider"],"Complete the connection step first.")
        step=data.get("step")
        require(type(step) is int and 0<=step<len(STEPS) and step<=ui["step"],"Finish the previous question first.")
        name,length=STEPS[step]
        s["onboarding"][name]=field(data,"value",length)
        s["onboarding"].pop("question",None)
        ui["step"]=step+1
    elif action=="motion":
        require(type(data.get("paused")) is bool,"Choose a motion preference.")
        ui["paused"]=data["paused"]
    else:
        require(s["profile"],"Complete your workspace brief first.")
        a=active(s,"chief")
        if action=="rigging":
            from hushcrew.agents import progression as game
            name=field(data,"ship",28)
            require(name.isprintable(),"Use a printable ship name.")
            for k,opts in [("sails",game.DYES),("light",game.LIGHTS),("weather",game.WEATHER)]:
                require(data.get(k) in opts,"Choose an available setting.")
            ui["shipOptions"]=dict(ship=name,sails=data["sails"],light=data["light"],weather=data["weather"])
        elif action=="outfit":
            from hushcrew.agents import progression as game
            person=pick(s["agents"],data.get("id"))
            require(person["active"],"Choose an active crew member.")
            gear=data.get("gear")
            require(type(gear) is int and 0<=gear<=game.progress(s,person)[1],"Unlock this item first.")
            person["gear"]=gear
        elif action=="guide":
            step=data.get("step")
            require(type(step) is int and -1<=step<8,"Choose a guide step.")
            ui["guide"]=step
        elif action=="continuous":
            require(type(data.get("enabled")) is bool,"Choose a continuous review setting.")
            if data["enabled"]:
                ui["continuous"]=ui.get("continuous") or uid()
                ui["auto"]=True
            else:
                ui.pop("continuous",None)
                ui["auto"]=False
            log(s,"Continuous review","Enabled for future cases" if data["enabled"] else "Stopped for owner-created cases")
        elif action=="autoReview":
            require(type(data.get("enabled")) is bool,"Select a review mode.")
            ui["auto"]=data["enabled"]
            if not ui["auto"]:
                ui.pop("continuous",None)
            log(s,"Automatic team review","On" if ui["auto"] else "Off")
        elif action=="clearChat":
            a["thread"]=[]
            log(s,"Chief chat cleared",a["id"])
        elif action=="chiefChat":
            question=field(data,"question",1200)
            info=recap(s)
            connected = model_policy.permits(s, "chat")
            if not connected:
                answer=local_answer(s,question,info,a)
            else:
                connection = s.setdefault("chatConnection",uid())
                live.update(agent=a["name"],role="chief",phase="Preparing a reply")
                prompt=memory.instruction(s,a)+(
                    "\nAnswer a question about defensive review administration or the work queue in under 160 words. "
                    "Use the supplied counts and case metadata. Never claim to have taken actions. Explain missing evidence. "
                    "For a review request, refer the owner to the Delegate button. Do not invent case details.")
                answer=await infer(s,key,"chief",prompt,dict(question=question,summary=info,
                    preferences=preferences(a),profile=model_policy.profile_for(s),
                    recent=chat_history(a, connection)), purpose="chat")
            add_turn(a,question,answer,memory.selected_model(s,a) if connected else "Guided")
            if connected:
                a["thread"][-1]["chatConnection"] = connection
            log(s,"Chief replied",a["id"])
            return {"turn":a["thread"][-1]["id"]}
    return {}

async def arrange(s,key,case,data,team_review,save):
    """The case is durable before the first automatic step. Return partial work on interruption."""
    auto=data.get("auto",s["studio"]["auto"])
    result={"case":case["id"]}
    if not auto and not data.get("fromChief"):
        return result
    head=active(s,"chief")
    worker=pick(s["agents"],case["agent"])
    status="Assigned"
    if auto:
        case["automation"]="Assigned"
        save(s,key)
        try:
            await team_review(s,key,case)
            status="Ready for human review"
        except Exception:
            status="Paused"
            result["paused"]=True
            log(s,"Automatic review paused","Open the case to resume · "+case["id"])
        case["automation"]=status
    if data.get("fromChief") is True or auto:
        msg=f"SEC-{case['number']:03} · {worker['name']} · {case['group']}\n"
        if status=="Paused":
            msg+="The case was saved. Check limits and connections, then resume the team review from the case."
        elif auto:
            msg+="The brief, second opinion and handoff are ready. Check them against your source before grading."
        else:
            msg+="The specialist is assigned. Open the case to request a brief."
        add_turn(head,case["title"],msg,"Team review" if auto else "Delegated",case["id"])
    log(s,"Delegated review · "+status,case["id"])
    return result

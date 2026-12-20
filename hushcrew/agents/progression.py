"""Cosmetics only. A score changes through human review, never through movement."""
LEVELS=((0,"Deckhand"),(25,"Navigator"),(75,"First mate"),(160,"Commodore"))
GEAR=("Standard kit","Sea-glass earring","Aurora plumes","Pilot goggles")
DYES=("Ember","Jade","Orchid","Marigold")
LIGHTS=("Twilight","Day","Night","Local time")
WEATHER=("Clear","Rain","Fireflies","Changing")
DEFAULTS=dict(ship="Nightjar",sails="Ember",light="Twilight",weather="Clear")
def progress(s,a):
    key=a["id"]
    runs=sum(1 for r in s["runs"] if r["agent"]==key and r["status"]=="Complete")
    grades=[r["grade"]["verdict"] for c in s["cases"] for k in ("decisions","messages","work","opinions")
            for r in c.get(k,[]) if r["author"]==key and r.get("grade")]
    points=5*runs+15*grades.count("correct")+5*grades.count("escalate")
    level=max(i for i,setting in enumerate(LEVELS) if points>=setting[0])
    awards=[]
    if runs:awards.append("First watch")
    if grades.count("correct")>=3:awards.append("Steady hand")
    if grades.count("escalate"):awards.append("Signal raised")
    if any(r["agent"]==key and r.get("approvedBy") for r in s["rules"]):awards.append("Chart maker")
    return points,level,awards
def options(s):
    return {**DEFAULTS,**s.get("studio",{}).get("shipOptions",{})}

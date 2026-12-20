"""Game-like feedback depends on workspace records and cannot grant role powers."""
import unittest
from copy import deepcopy
from hushcrew.agents import bridge
from hushcrew.core import domain
from hushcrew.agents import memory
from hushcrew.agents import progression as g


class Voyage(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.s=domain.initial()
        self.s["profile"]={"name":"Sam"}
        memory.prepare(self.s)
        self.a=self.s["agents"][0]
        self.key=self.a["id"]

    async def send(self,action,**data):
        return await bridge.command(self.s,None,action,data,None,{})

    async def test_preferences(self):
        self.assertEqual(g.options(self.s),g.DEFAULTS)
        prefs=dict(ship="Waverider",weather="Fireflies",sails="Jade",light="Night")
        await self.send("rigging",**prefs)
        memory.prepare(self.s)
        self.assertEqual(g.options(self.s),prefs)
        for field,wrong in (("ship","  "),("ship","bad\nname"),("sails","blue"),("light","Purple"),("weather",None)):
            with self.assertRaises(domain.Problem):
                await self.send("rigging",**{**prefs,field:wrong})
        self.assertEqual(g.options(self.s),prefs)
        self.assertEqual(g.options({})["ship"],"Nightjar")

    async def test_before_setup(self):
        self.s["profile"]={}
        with self.assertRaises(domain.Problem):
            await self.send("rigging",**g.DEFAULTS)
        with self.assertRaises(domain.Problem):
            await self.send("outfit",id=self.key,gear=0)

    async def test_rewards(self):
        agent=self.a
        state=self.s
        self.assertEqual(g.progress(state,agent),(0,0,[]))
        prior=deepcopy(state["policies"])
        for invalid in (True,None,1,3,4,-1,"1"):
            with self.assertRaises(domain.Problem):
                await self.send("outfit",id=self.key,gear=invalid)
        state["runs"]=[dict(agent=self.key,status=x) for x in ("Failed","Interrupted","Complete")]
        state["cases"]=[dict(agent=self.key,state="Assigned",work=[
            dict(author=self.key,grade=dict(verdict=g)) for g in ("correct","error","blocked","escalate")])]
        self.assertEqual(g.progress(state,agent),(25,1,["First watch","Signal raised"]))
        await self.send("outfit",id=self.key,gear=1)
        self.assertEqual(agent["gear"],1)
        state["cases"][0]["opinions"]=[dict(author=self.key,grade=dict(verdict="correct")) for _ in range(4)]
        self.assertEqual(g.progress(state,agent)[:2],(85,2))
        state["cases"][0]["messages"]=[dict(author=self.key,grade=dict(verdict="correct")) for _ in range(5)]
        state["rules"].append(dict(agent=self.key,approvedBy="Sam"))
        xp,level,awards=g.progress(state,agent)
        self.assertEqual((xp,level),(160,3))
        self.assertIn("Steady hand",awards)
        self.assertIn("Chart maker",awards)
        await self.send("outfit",id=self.key,gear=3)
        self.assertEqual(state["policies"],prior)
        self.assertEqual((agent["score"],agent["strikes"]),(0,0))
        new=domain.replace(state,agent,"New appointment")
        self.assertEqual(g.progress(state,new),(0,0,[]))
        self.assertEqual(new.get("gear",0),0)
        with self.assertRaises(domain.Problem):
            await self.send("outfit",id=self.key,gear=0)

"""SCRATCH: housex2 + the cards of EDHREC's combos that are one card short."""
from edhmc import engine as EN, opponents as OPP
from edhmc.housex2 import *
from edhmc import housex2 as X2
from edhmc.house import TREASURE, FOOD
RAT=tok("Rat token",1,1)
CARDS=dict(X2.CARDS); CARDS.update({c.name:c for c in [
 C("Aggravated Assault","Enchantment",{"gen":2,"R":1},priority=6,threat=4.0),
 C("Dragon Tempest","Enchantment",{"gen":1,"R":1},priority=7),
 C("Port Razer","Creature",{"gen":3,"R":2},4,4,priority=7,threat=4.0),
 C("Gleaming Splendor","Enchantment",{"gen":1,"W":1},priority=7),
 C("Plague of Vermin","Sorcery",{"gen":6,"B":1},priority=6),
 C("Nuka-Cola Vending Machine","Artifact",{"gen":3},priority=7)]})
K3=("y_extra_combats","y_tempest","y_splendor_win","y_vermin","y_nuka","y_capped")
class HX3(X2.HX):
    def __init__(self,*a):
        super().__init__(*a)
        for k in K3: self.m.setdefault(k,0)
    def etb(self,perm):
        out=super().etb(perm); n=self.count("Dragon Tempest"); c=perm.card
        if n and c.is_creature and self.result is None:
            if c.flying: perm.sick=False
            if c.name in DRAGONS or "Dragon" in c.name:
                x=sum(1 for p in self.creatures() if p.card.name in DRAGONS or "Dragon" in p.card.name)
                for _ in range(n): self.m["y_tempest"]+=self.burn_one(x)
        return out
    def token_sacrificed(self,n): super().token_sacrificed(n)
    def turn_combat(self):
        self.hits_now=[]; super().turn_combat(); razer=0
        for i in range(25):
            if self.result is not None: return
            hit=[p.card.name for p in (self.hits_now or [])]
            if "Port Razer" in hit and (razer<len(OPP.living(self))-1 or self.has("Delina, Wild Mage")): razer+=1
            elif self.has("Aggravated Assault") and "Ancient Copper Dragon" in hit and self.pay({"gen":3,"R":2}): pass
            else: return
            self.again3()
        self.m["y_capped"]+=1
    def again3(self):
        self.m["y_extra_combats"]+=1
        for p in self.creatures(): p.tapped=False
        self.hits_now=[]; self.combat()
    def sinks(self):
        if self.result is None and not self.precombat: self.splendor()
        super().sinks()
        if self.result is None and not self.precombat and self.has("Aggravated Assault") and self.creatures():
            if sum(self.power_of(p) for p in self.creatures() if not p.sick)>=8 and self.pay({"gen":3,"R":2}):
                self.again3(); 
    def splendor(self):
        if not self.has("Gleaming Splendor"): return
        if self.has("Smothering Tithe") and (self.doublings() or self.has("Xorn") or self.has("Goldspan Dragon")) and self.pay({"gen":2,"W":1}):
            # two opponents draw, 2+ Treasures each time through a doubler: they deck
            self.m["y_splendor_win"]+=1; self.result="win"
    def has_target(self,card):
        if card.name=="Plague of Vermin":
            return self.your_life>=20 and (self.has("Mirkwood Bats") or self.has("Impact Tremors") or self.doublings()>0)
        return super().has_target(card)
    def resolve(self,card):
        if card.name=="Plague of Vermin":
            x=int(self.your_life-8); EN.pay_life(self,x); self.m["y_vermin"]+=len(self.tokens(RAT,x))
        return super().resolve(card)
    def magda_pick(self,pool): return super().magda_pick(pool)
def simulate(deck,commander,cfg,seed):
    return run_game(lambda: HX3(deck,commander,cfg,seed),take_turn,cfg)

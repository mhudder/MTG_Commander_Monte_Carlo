"""SCRATCH: candidate cards for Mr. House, a subclass of the engine."""
import json
from edhmc import engine as EN, opponents as OPP
from edhmc.engine import run_game
from edhmc.decks.saga_v1 import C
from edhmc.house import (HouseGame, take_turn, CLOWN_ROBOT, TREASURE, CLUE, FOOD, HOUSE, tok)
THOPTER = tok("Thopter token", 1, 1, types="Artifact/Creature", flying=True)
SOLDIER = tok("Soldier token", 1, 1)
SERVO = tok("Servo token", 1, 1, types="Artifact/Creature")
ANY = frozenset("WUBRG")
def F(c):
    import dataclasses
    return dataclasses.replace(c, flying=True)
CARDS = {c.name: c for c in [
 C("Clock of Omens","Artifact",{"gen":4},priority=8),
 C("Unwinding Clock","Artifact",{"gen":4},priority=8),
 C("Thousand-Year Elixir","Artifact",{"gen":3},priority=7),
 C("Voltaic Key","Artifact",{"gen":1},priority=7),
 C("Manifold Key","Artifact",{"gen":1},priority=7),
 C("Samut, Hazoret's Champion","Creature",{"gen":1,"R":1},2,2,priority=8,haste=True),
 C("Rising of the Day","Enchantment",{"gen":2,"R":1},priority=7),
 C("Ingenious Artillerist","Creature",{"gen":2,"R":1},3,1,priority=7),
 C("Weftstalker Ardent","Creature",{"gen":2,"R":1},2,3,priority=7),
 C("Impact Tremors","Enchantment",{"gen":1,"R":1},priority=7),
 C("Nadier's Nightblade","Creature",{"gen":2,"B":1},1,3,priority=7),
 C("Marionette Apprentice","Creature",{"gen":1,"B":1},1,2,priority=7),
 C("Circuits Act","Sorcery",{"gen":2,"R":1},priority=6),
 C("Clowning Around","Sorcery",{"gen":1,"W":1},priority=5),
 C("Chira, All In","Creature",{"gen":3,"R":1},3,3,priority=8,threat=4.0),
 F(C("Exalted Sunborn","Creature",{"gen":3,"W":2},4,5,priority=8,threat=5.0,lifelink=True)),
 C("Elspeth, Storm Slayer","Planeswalker",{"gen":3,"W":2},priority=8,threat=5.0),
 C("Stridehangar Automaton","Artifact/Creature",{"gen":3},1,4,priority=8),
 C("Magda, Brazen Outlaw","Creature",{"gen":1,"R":1},2,1,priority=8,threat=4.0),
 C("Crime Novelist","Creature",{"gen":2,"R":1},1,3,priority=7),
 C("Tempered Steel","Enchantment",{"gen":1,"W":2},priority=7),
 C("Steel Overseer","Artifact/Creature",{"gen":2},1,1,priority=7),
 C("Primary Unimatrix Adjunct","Artifact/Creature",{"gen":3,"W":1},2,3,priority=7),
 C("Inspiring Leader","Enchantment",{"gen":2,"W":1},priority=7),
 C("Intangible Virtue","Enchantment",{"gen":1,"W":1},priority=7),
 C("Caretaker's Talent","Enchantment",{"gen":2,"W":1},priority=8),
 C("Akroma's Will","Instant",{"gen":3,"W":1},priority=6),
 C("Alibou, Ancient Witness","Artifact/Creature",{"gen":3,"R":1,"W":1},4,5,priority=7,threat=4.0),
 F(C("Smaug the Magnificent","Creature",{"gen":2,"R":2},4,3,priority=7,threat=4.0,haste=True)),
 F(C("Ancient Brass Dragon","Creature",{"gen":5,"B":2},7,6,priority=5,threat=6.0)),
 C("Tezzeret, Cruel Captain","Planeswalker",{"gen":3},priority=8,threat=4.0),
 C("Strength-Testing Hammer","Artifact",{"gen":1},priority=6),
 C("Enlightened Tutor","Instant",{"W":1},priority=7),
 C("Gamble","Sorcery",{"R":1},priority=7),
 C("Revel in Riches","Enchantment",{"gen":4,"B":1},priority=6,threat=4.0),
]}
DWARVES = {"Magda, Brazen Outlaw","Brazen Dwarf"}
DRAGONS = {"Ancient Copper Dragon","Ancient Gold Dragon","Ancient Brass Dragon","Goldspan Dragon","Chaos Dragon","Smaug the Magnificent"}
KEYS=("x_untaps","x_artillerist","x_ardent","x_tremors","x_nightblade","x_apprentice","x_chira","x_magda_tutor","x_magda_treasure","x_talent_draws","x_will","x_alibou","x_smaug","x_brass","x_elixir","x_key","x_revel_win","x_hammer","x_omens_house","x_uclock_house")

class HX(HouseGame):
    def __init__(self,*a):
        super().__init__(*a)
        for k in KEYS: self.m.setdefault(k,0)
        self.tal=None; self.tlev={}; self.ham={}; self.elsp_fly=False
    # tokens / replacements
    def doublings(self):
        return super().doublings()+self.count("Exalted Sunborn")+self.count("Elspeth, Storm Slayer")
    def tokens(self,card,n=1,tapped=False,hasty=False):
        made=super().tokens(card,n,tapped=tapped,hasty=hasty)
        k=self.count("Stridehangar Automaton")
        if made and k and "Artifact" in card.types and card is not THOPTER:
            # one more per event; the doublers see it too
            super().tokens(THOPTER,k)
        return made
    def etb(self,perm):
        out=super().etb(perm); n=perm.card.name; art="Artifact" in perm.card.types; cr=perm.card.is_creature
        if art:
            for _ in range(self.count("Ingenious Artillerist")): self.m["x_artillerist"]+=self.burn_each(1)
        if art or cr:
            for p in [p for p in self.board if p.card.name=="Weftstalker Ardent" and p is not perm]: self.m["x_ardent"]+=self.burn_each(1)
        if cr:
            for _ in range(self.count("Impact Tremors")): self.m["x_tremors"]+=self.burn_each(1)
        if perm.is_token and self.has("Caretaker's Talent"):
            key=(self.turn,getattr(self,"pod_seat",None) if getattr(self,"in_pod_phase",False) else "me")
            if self.tal!=key and self.draws_ok(1):
                self.tal=key; self.draw(1); self.m["x_talent_draws"]+=1
        if n=="Marionette Apprentice": super().tokens(SERVO,1)
        elif n=="Caretaker's Talent": self.tlev[id(perm)]=1
        elif n=="Elspeth, Storm Slayer": self.loyalty[id(perm)]=5
        elif n=="Tezzeret, Cruel Captain": self.loyalty[id(perm)]=4
        return out
    def token_sacrificed(self,n):
        super().token_sacrificed(n)
        for _ in range(n):
            self.token_left(True)
            for p in [p for p in self.board if p.card.name=="Crime Novelist"]:
                self.add_counters(p,1); self.floating.append(frozenset("R"))
    def token_left(self,art):
        for _ in range(self.count("Nadier's Nightblade")):
            self.m["x_nightblade"]+=self.burn_each(1); self.gain_life(1)
        for _ in range(self.count("Marionette Apprentice")): self.m["x_apprentice"]+=self.burn_each(1)
    def on_creature_death(self,n=1,perm=None):
        super().on_creature_death(n,perm)
        if perm is not None and perm.is_token: self.token_left(True)
        elif perm is not None and perm.card.name!="Marionette Apprentice":
            for _ in range(self.count("Marionette Apprentice")): self.m["x_apprentice"]+=self.burn_each(1)
    def on_dice_rolled(self,results,source):
        super().on_dice_rolled(results,source)
        for p in [p for p in self.board if p.card.name=="Chira, All In"]:
            self.add_counters(p,1); self.m["x_chira"]+=len(self.tokens(TREASURE,1,tapped=True))
    # stats
    def bonus(self,perm):
        p,t=super().bonus(perm)
        if perm.card.is_creature:
            if "Artifact" in perm.card.types:
                k=2*self.count("Tempered Steel"); p+=k;t+=k
            if perm.is_token:
                k=self.count("Intangible Virtue")
                if self.has("Inspiring Leader") and self.house() is not None: k+=2
                if any(v>=3 and any(id(q)==i for q in self.board) for i,v in self.tlev.items()): k+=2
                p+=k;t+=k
        if perm.card.name=="Brazen Dwarf": p+=self.count("Magda, Brazen Outlaw")
        if perm.card is self.commander: p+=self.count("Rising of the Day")
        return p,t
    def grants_vigilance(self,perm):
        return super().grants_vigilance(perm) or (perm.is_token and self.has("Intangible Virtue"))
    def keyword_granted(self,perm,kw):
        if kw=="double strike" and "Artifact" in perm.card.types and self.has("Primary Unimatrix Adjunct"): return True
        return super().keyword_granted(perm,kw)
    def haste_all(self):
        return super().haste_all() or self.has("Samut, Hazoret's Champion") or self.has("Rising of the Day")
    def attackers(self):
        out=super().attackers()
        if self.has("Alibou, Ancient Witness") and not self.haste_all():
            out+=[p for p in self.creatures() if p.sick and not p.tapped and p not in out and "Artifact" in p.card.types
                  and p.card.name!="Alibou, Ancient Witness" and self.power_of(p)>0]
        return out
    # untap engines
    def untap(self,p): p.tapped=False; self.m["x_untaps"]+=1
    def use_roller(self,p):
        """roll with an untapped artifact roller, free ones only"""
        if p.card.name=="Vexing Puzzlebox":
            p.tapped=True
            if self.charge.get(id(p),0)>=100:
                self.charge[id(p)]-=100; self.tutor_artifact()
            else:
                self.floating.append(ANY); self.puzzlebox_roll()
        else:
            p.tapped=True; r=self.roll(20,1,"pouch",gates=(10,))[0]
            self.pouch[id(p)]=self.pouch.get(id(p),0)+(2 if r>=10 else 1)
    def roller(self):
        for n in ("Vexing Puzzlebox","Component Pouch"):
            p=next((p for p in self.board if p.card.name==n),None)
            if p is not None: return p
    def omens(self):
        """End of the last opponent's turn: everything untaps next anyway."""
        if not self.has("Clock of Omens"): return
        for _ in range(self.cfg.get("omens_cap",150)):
            if self.result is not None: return
            r=self.roller()
            if r is None: break
            if not r.tapped: self.use_roller(r); continue
            fuel=[p for p in self.board if not p.tapped and "Artifact" in p.card.types and p is not r and not p.card.is_land]
            if len(fuel)<2: break
            fuel.sort(key=lambda p:(p.card.is_creature,))
            for q in fuel[:2]: q.tapped=True
            self.untap(r)
        h=self.house()
        if self.result is None and h is not None and not h.sick:
            for _ in range(4):
                fuel=[p for p in self.board if not p.tapped and "Artifact" in p.card.types and p is not h and "treasure" not in p.card.tags and not p.card.mana_ability]
                if h.tapped:
                    if len(fuel)<2 or not self.can_afford({"gen":4}): break
                    for q in fuel[:2]: q.tapped=True
                    self.untap(h)
                b=self.m["house_activations"]; self.house_activation()
                if self.m["house_activations"]==b: break
                self.m["x_omens_house"]+=1
        self.empty_pool()
    def before_untap(self):
        super().before_untap()
        if self.turn>1 and self.result is None: self.omens()
    def pod_upkeep(self,i):
        f=getattr(super(),"pod_upkeep",None)
        if f: f(i)
        if self.has("Unwinding Clock"):
            for p in self.board:
                if p.tapped and "Artifact" in p.card.types: p.tapped=False; self.m["x_untaps"]+=1
            b=self.m["house_activations"]; self.house_activation(); self.m["x_uclock_house"]+=self.m["house_activations"]-b
            for n in ("Vexing Puzzlebox","Component Pouch"):
                for p in [p for p in self.board if p.card.name==n and not p.tapped]:
                    if self.result is None: self.use_roller(p)
            self.empty_pool()
    def house_activation(self):
        h=self.house()
        if h is not None and h.sick and not self.haste_all() and (self.has("Thousand-Year Elixir") or self.has("Alibou, Ancient Witness")):
            h.sick=False; 
            try: self._hact()
            finally: h.sick=True
        else: self._hact()
    def _hact(self):
        keep=None
        if self.has("Revel in Riches") and sum(1 for p in self.board if "treasure" in p.card.tags)>=self.cfg.get("revel_hold",6):
            keep=self.cfg.get("house_treasure_dice",True); self.cfg=dict(self.cfg,house_treasure_dice=False)
        HouseGame.house_activation(self)
        if keep is not None: self.cfg=dict(self.cfg,house_treasure_dice=keep)
    def dice_sinks(self):
        # Magda before the Treasures are dice
        while self.has("Magda, Brazen Outlaw") and self.result is None:
            t=[p for p in self.board if "treasure" in p.card.tags]
            pool=[c for c in self.library if not c.is_land and ("Artifact" in c.types or c.name in DRAGONS)]
            if len(t)<5 or not pool: break
            for p in sorted(t,key=lambda p:not p.tapped)[:5]: self.board.remove(p)
            self.token_sacrificed(5)
            c=self.magda_pick(pool); self.take(self.library,c); self.enter_permanent(c)
            EN.crn_shuffle(self,"magda",self.library); self.m["x_magda_tutor"]+=1
        # keys: free with a Puzzlebox (its mana pays), else another roll of House / the Pouch
        h0=self.m["house_activations"]
        super().dice_sinks()
        for p in [p for p in self.board if p.card.name in ("Voltaic Key","Manifold Key") and not p.tapped]:
            r=self.roller()
            if r is not None:
                if not r.tapped: self.use_roller(r)
                p.tapped=True
                if self.pay({"gen":1}): self.untap(r); self.use_roller(r); self.m["x_key"]+=1
                else: p.tapped=False
            else: self.again(p,"x_key")
        for p in [p for p in self.board if p.card.name=="Thousand-Year Elixir" and not p.tapped]: self.again(p,"x_elixir")
        for p in [p for p in self.board if p.card.name=="Tezzeret, Cruel Captain"]:
            r=self.roller(); h=self.house()
            if r is not None and r.card.name=="Vexing Puzzlebox":
                if not r.tapped: self.use_roller(r)
                self.untap(r); self.use_roller(r)
            elif h is not None and h.tapped and self.can_afford({"gen":4}):
                self.untap(h); self.add_counters(h,1); self.house_activation()
            elif r is not None:
                if not r.tapped: self.use_roller(r)
                self.untap(r); self.use_roller(r)
        for p in [p for p in self.board if p.card.name=="Caretaker's Talent"]:
            lv=self.tlev.get(id(p),1)
            if lv==1:
                best=max([q for q in self.board if q.is_token and q.card.is_creature],key=self.power_of,default=None)
                if best is not None and self.pay({"W":1}): lv=2; self.tokens(best.card,1)
            if lv==2 and self.pay({"gen":3,"W":1}): lv=3
            self.tlev[id(p)]=lv
        for p in [p for p in self.board if p.card.name=="Strength-Testing Hammer"]:
            on=self.ham.get(id(p))
            if on is None or not any(q is on for q in self.board):
                b=max([q for q in self.creatures() if q.card is not self.commander],key=self.power_of,default=None)
                if b is not None and self.pay({"gen":3}): self.ham[id(p)]=b
    def again(self,p,key):
        h=self.house()
        if h is None or not h.tapped or (h.sick and not self.haste_all() and key!="x_elixir"): return
        p.tapped=True
        if self.can_afford({"gen":5}) and self.pay({"gen":1}):
            self.untap(h); self.house_activation(); self.m[key]+=1
        else: p.tapped=False
    def magda_pick(self,pool):
        have={p.card.name for p in self.board}|{c.name for c in self.hand}
        rank=[]
        if self.roller() or have&{"Vexing Puzzlebox","Component Pouch"}: rank+=["Clock of Omens","Unwinding Clock"]
        if have&{"Clock of Omens","Unwinding Clock"} and not have&{"Vexing Puzzlebox"}: rank+=["Vexing Puzzlebox"]
        if any(c.name=="Clock of Omens" for c in self.library) or "Clock of Omens" in have: rank+=["Vexing Puzzlebox"]
        if any(c.name in DRAGONS for c in pool) and self.has("Magda, Brazen Outlaw"): rank+=["Ancient Gold Dragon","Ancient Copper Dragon"]
        rank+=["Vexing Puzzlebox","Component Pouch"]
        for n in rank:
            if n in have: continue
            for c in pool:
                if c.name==n: return c
        return EN.want_best(self,pool)
    # combat
    def has_target(self,card):
        if card.name=="Akroma's Will":
            a=self.attackers() if getattr(self,"precombat",False) else []
            return HouseGame.has_target(self,card) and sum(self.power_of(p) for p in a)>=self.cfg.get("will_power",9)
        return super().has_target(card)
    def resolve(self,card):
        n=card.name
        if n=="Akroma's Will":
            both=self.house() is not None; self.m["x_will"]+=1
            for p in self.creatures():
                self.flying_eot.add(id(p)); self.vigilance_eot.add(id(p)); self.keywords_eot.setdefault(id(p),set()).add("double strike")
                if both: self.lifelink_eot.add(id(p)); self.indestructible_eot.add(id(p))
        elif n in ("Enlightened Tutor","Gamble"):
            pool=[x for x in self.library if not x.is_land and (n=="Gamble" or x.types&{"Artifact","Enchantment"})]
            if pool:
                x=self.magda_pick(pool); self.take(self.library,x); EN.crn_shuffle(self,n,self.library)
                if n=="Gamble":
                    self.hand.append(x); k=EN.crn_randrange(self,"gamble",len(self.hand)); self.graveyard.append(self.hand.pop(k))
                else: self.library.append(x)
        elif n=="Circuits Act":
            rs=self.roll(6,3,"circuits"); self.tokens(CLOWN_ROBOT,len(set(rs)))
        elif n=="Clowning Around":
            self.tokens(CLOWN_ROBOT,2); r=self.roll(6,1,"clowning")[0]
            if r<=sum(1 for p in self.board if "robot" in p.card.tags or p.card.name in ("Securitron Squadron",)): self.tokens(CLOWN_ROBOT,1)
        return super().resolve(card)
    def begin_combat(self):
        super().begin_combat()
        for p in [p for p in self.board if p.card.name=="Steel Overseer" and not p.tapped and (not p.sick or self.haste_all())]:
            p.tapped=True
            for q in self.creatures():
                if "Artifact" in q.card.types: self.add_counters(q,1)
        for p in [p for p in self.board if p.card.name=="Elspeth, Storm Slayer"]:
            cs=self.creatures()
            if len(cs)>=3:
                for q in cs: self.add_counters(q,1); self.flying_eot.add(id(q))
            else: self.loyalty[id(p)]+=1; self.tokens(SOLDIER,1)
    def attack_triggers(self,attackers):
        extra=super().attack_triggers(attackers)
        for p in list(attackers):
            if p.card.name in DWARVES and p.tapped:
                for _ in range(self.count("Magda, Brazen Outlaw")): self.m["x_magda_treasure"]+=len(self.tokens(TREASURE,1))
            if p.card.name=="Smaug the Magnificent":
                self.m["x_smaug"]+=self.burn_one(sum(1 for q in self.board if "treasure" in q.card.tags))
            for h,on in self.ham.items():
                if on is p and any(id(q)==h for q in self.board):
                    r=self.roll(6,1,"hammer")[0]; self.pump(p,r,0); self.m["x_hammer"]+=1
                    if self.power_of(p)>=max(self.power_of(q) for q in self.creatures()) and self.draws_ok(1): self.draw(1)
        if self.has("Alibou, Ancient Witness") and any("Artifact" in p.card.types for p in attackers):
            self.m["x_alibou"]+=self.burn_one(sum(1 for q in self.board if q.tapped and "Artifact" in q.card.types))
        return extra
    def damage_triggers(self,hits):
        super().damage_triggers(hits)
        for p in hits:
            if p.card.name=="Ancient Brass Dragon" and self.result is None:
                r=self.roll(20,1,"brass")[0]
                for c in sorted([c for c in self.graveyard if c.is_creature],key=lambda c:-c.mv):
                    if c.mv<=r: r-=c.mv; self.take(self.graveyard,c); self.enter_permanent(c); self.m["x_brass"]+=1
    def on_pod_creature_deaths(self,o,n):
        f=getattr(super(),"on_pod_creature_deaths",None)
        if f: f(o,n)
        if self.has("Revel in Riches"): self.tokens(TREASURE,int(n))
    def upkeep(self):
        if self.has("Revel in Riches") and sum(1 for p in self.board if "treasure" in p.card.tags)>=10:
            self.m["x_revel_win"]+=1; self.result="win"; return
        super().upkeep()
        for _ in range(self.count("Smaug the Magnificent")): self.tokens(TREASURE,1)

def simulate(deck,commander,cfg,seed):
    return run_game(lambda: HX(deck,commander,cfg,seed),take_turn,cfg)

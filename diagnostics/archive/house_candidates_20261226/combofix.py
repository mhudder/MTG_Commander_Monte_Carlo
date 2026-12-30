"""python combofix.py DECK N SEED0 : the engine vs the engine with its missing loop, paired on seeds"""
import sys,importlib,numpy as np
from multiprocessing import Pool
from edhmc.pending import build_pending
from edhmc.experiment import DEFAULT_CFG
from edhmc import azusa as AZ, shilgengar as SH, opponents as OPP
ON=[False]
# ---- Azusa: Ashaya + Quirion Ranger
AG=AZ.AzusaGame; m1=AG.turn_main1; rs=AG.resolve
PAY=("Lotus Cobra","Tireless Provisioner","Scute Swarm","Rampaging Baloths","Avenger of Zendikar","Springheart Nantuko","Greensleeves, Maro-Sorcerer","Mole Man, Moloid Master","Mossborn Hydra","Tireless Tracker","Seer's Sundial","Courser of Kruphix","Titania, Protector of Argoth")
def ranger_loop(g):
    n=0
    while n<g.cfg.get("ranger_cap",40) and g.result is None and g.ashaya_lands() and not g.cauldron_live():
        r=next((p for p in g.board if p.card.name=="Quirion Ranger" and not p.is_token),None)
        x=[p for p in g.board if p.card.is_creature and not p.is_token and not p.sick and p.card.name!="Quirion Ranger"]
        if r is None or not x or not any(g.has(q) for q in PAY): break
        x=min(x,key=lambda p:g.power_of(p))
        g.board.remove(r); x.tapped=True                       # untapped by the Ranger, tapped for {G}, {G} casts it
        g.creature_spell_cast(r.card); g.resolve(r.card); n+=1
    if n: g.m["ranger_loops"]=g.m.get("ranger_loops",0)+n if hasattr(g.m,"get") else n
    return n
def main1(self):
    out=m1(self)
    if ON[0] and self.result is None and ranger_loop(self): self.main_phase()
    return out
AG.turn_main1=main1
# ---- Shilgengar: Giada + Twilight Shepherd + a free outlet
SG=SH.ShilgengarGame; sp=SG.shepherd_persists; act=SG.turn_main1
def persists(self,perm):
    out=sp(self,perm)
    if ON[0] and out:
        back=self.board[-1] if self.board[-1].card.name=="Twilight Shepherd" else next(p for p in reversed(self.board) if p.card.name=="Twilight Shepherd")
        if back.counters>=0: self.persisted.pop(id(back),None)   # 704.5q: the counters annihilate
    return out
SG.shepherd_persists=persists
def shepherd_loop(g):
    n=0
    while n<150 and g.result is None:
        s=next((p for p in g.board if p.card.name=="Twilight Shepherd" and not p.is_token and id(p) not in g.persisted and id(p.card) not in g.finality),None)
        if s is None or not g.has("Giada, Font of Hope"): break
        com=g.commander_cast
        if not (com or g.has("Viscera Seer") or g.has("Cartel Aristocrat")): break
        k=g.count("Midnight Reaper")+g.count("Grim Haruspex")+g.count("Dark Prophecy")
        if k and (len(g.library)<k+12 or g.your_life<12): break
        g.sacrifice(s,to_shilgengar=com); n+=1
    if n: g.m["shepherd_loops"]=n
    return n
def smain1(self):
    out=act(self)
    if ON[0] and self.result is None and shepherd_loop(self) and self.result is None: self.main_phase()
    return out
SG.turn_main1=smain1
def job(a):
    deck,s0,n=a; m=importlib.import_module("edhmc."+deck); d,c=build_pending(deck); cfg=dict(DEFAULT_CFG,turns=20); o=[]
    for s in range(s0,s0+n):
        ON[0]=False; x=m.simulate(d,c,cfg,s); ON[0]=True; y=m.simulate(d,c,cfg,s)
        o.append((x["won"],y["won"],x["damage"],y["damage"],y.get("ranger_loops",0) or y.get("shepherd_loops",0)))
    return o
if __name__=="__main__":
    deck,N,S=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
    with Pool(4) as p: r=np.array(sum(p.map(job,[(deck,S+i*20,20) for i in range(N//20)],chunksize=1),[]),float)
    ci=lambda x:1.96*x.std(ddof=1)/len(x)**.5; w=r[:,1]-r[:,0]; q=r[:,3]-r[:,2]
    print(f"{deck} N={N}: {r[:,0].mean():.4f} -> {r[:,1].mean():.4f}  win {w.mean():+.4f} ±{ci(w):.4f}  dmg {q.mean():+.2f} ±{ci(q):.2f}  loop fired in {(r[:,4]>0).mean():.2%} of games, {r[r[:,4]>0,4].mean() if (r[:,4]>0).any() else 0:.0f} times each; won there {r[r[:,4]>0,0].mean() if (r[:,4]>0).any() else 0:.0%} -> {r[r[:,4]>0,1].mean() if (r[:,4]>0).any() else 0:.0%}")

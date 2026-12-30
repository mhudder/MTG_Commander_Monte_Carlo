import json,re
from edhmc.pending import build_pending
from edhmc.experiment import DEFAULT_CFG
from edhmc import karlov as K, registry
d,c=build_pending("karlov"); by={x.name:x for x in d}
A=["Exquisite Blood","Bloodthirsty Conqueror"]
P=[x for x in ("Sanguine Bond","Vito, Thorn of the Dusk Rose","Enduring Tenacity","Marauding Blight-Priest","Starscape Cleric","Cliffhaven Vampire","South Wind Avatar","Vizkopa Guildmage") if x in by]
cfg=dict(DEFAULT_CFG,turns=20)
from edhmc.engine import Permanent
def game(names,life=40,mana=0,s=1):
    g=K.KarlovGame(d,c,cfg,s); g.turn=8
    for n in names+["Swamp"]*0: 
        g.board.append(Permanent(card=by[n],sick=False)) if not hasattr(g,"make_permanent") else g.make_permanent(by[n],sick=False)
    lands=[x for x in d if x.is_land and set(x.produces)&set("WB")][:mana]
    for l in lands: g.board.append(Permanent(card=l,sick=False))
    g.your_life=life; return g
for a in A:
    for p in P:
        g=game([a,p],mana=6 if p.startswith("Vizkopa") else 0)
        if p.startswith("Vizkopa"):
            fn=next((getattr(K,n) for n in ("check_combo","try_combo","combo_check","assemble_combo") if hasattr(K,n)),None)
            print(a,"+",p,"-> needs mana route; combo fn",fn and fn.__name__); 
            if fn: fn(g); print("    result",g.result)
        else:
            K.gain_life(g,1); print(a,"+",p,"->",g.result,"route",g.m["win_route"])
    g=game([a,"Aetherflux Reservoir"],life=51); K.gain_life(g,1); print(a,"+ Reservoir at 52 life ->",g.result,"living",len(K.OPP.living(g)),"life",g.your_life)
g=game(["Sensei's Divining Top","Aetherflux Reservoir","Bolas's Citadel"],life=30); K.citadel_main(g); print("Top+Reservoir+Citadel at 30 life ->",g.result,"life",g.your_life,{k:v for k,v in g.m.items() if "citadel" in k and v})
print("----")
for mana in (3,6,10):
    g=game(["Exquisite Blood","Vizkopa Guildmage"],mana=mana)
    print(mana,[p.card.name for p in g.board],"afford",g.can_afford({"gen":1,"W":1,"B":1}),"partner",K.has_combo_a(g)); K.check_combo(g); print("  ->",g.result,"living",len(K.OPP.living(g)),[p.card.name for p in g.board][:3])

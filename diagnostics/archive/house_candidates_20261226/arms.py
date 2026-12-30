"""python arms.py N SEED0 "Cut1+Cut2=Add1+Add2" ... : each arm vs the list, paired; also arm i minus arm 0."""
import sys,numpy as np
from multiprocessing import Pool
from edhmc.pending import build_pending
from edhmc.experiment import DEFAULT_CFG,_swap_many
from edhmc import housex3 as H
N,S0=int(sys.argv[1]),int(sys.argv[2]); arms=[a.split("=") for a in sys.argv[3:]]
d,c=build_pending("house"); cfg=dict(DEFAULT_CFG,turns=20)
D=[d]+[_swap_many(d,a.split("+"),[H.CARDS[x] for x in b.split("+")]) for a,b in arms]
def one(s): return [H.simulate(x,c,cfg,s)["won"] for x in D]
if __name__=="__main__":
    with Pool(4) as p: a=np.array(p.map(one,range(S0,S0+N),chunksize=10),float)
    ci=lambda x:1.96*x.std(ddof=1)/N**.5
    print("baseline",a[:,0].mean().round(4),"N",N)
    for i,(x,y) in enumerate(arms,1):
        w=a[:,i]-a[:,0]; v=a[:,i]-a[:,1]; print(f"-{x}\n   +{y}\n   {a[:,i].mean():.4f}  {w.mean():+.4f} ±{ci(w):.4f}   vs arm 1 {v.mean():+.4f} ±{ci(v):.4f}")

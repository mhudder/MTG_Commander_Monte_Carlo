#!/usr/bin/env python3
"""Queue item 54 (§0z281): which of karlov's pod payoffs hears what, under
the flat stand-ins and under the pod's own events (`karlov_pod_events`).

    python -m diagnostics.diag_karlov_pod_events [N] [--out=PATH]

Plays karlov's staged list (`build_pending`, T20, seeds 5000..5000+N-1,
four workers) with `karlov_pod_events` OFF and then ON, and counts per game:
every opponent creature entering (`creature_entered(mine=False)`) and
every opponent spell (`_opponent_spell`), and for each payoff card the
events it was on the battlefield to hear -- the five of OPP_ETB_PAYOFFS
and the two of OPP_SPELL_PAYOFFS -- with the drain damage dealt while
Kambal was out. COUNTING ONLY: the wrappers call the real functions, so the
games are the games `run_knob_ab` plays on the same seeds.

Written because the win-rate A/B (`results/knob_ab_karlov_pod_events_*`)
says how much the switch moves and not through which card.
"""
import sys, collections
from multiprocessing import Pool

ETB = ("Soul Warden", "Soul's Attendant", "Auriok Champion", "Suture Priest",
       "Authority of the Consuls")
SPELL = ("Kambal, Consul of Allocation", "Sunscorch Regent")


def work(args):
    on, seeds = args
    import edhmc.karlov as K
    from edhmc.pending import build_pending
    from edhmc.experiment import DEFAULT_CFG
    tot = collections.Counter()
    real_ce, real_sp = K.creature_entered, K._opponent_spell

    def ce(g, mine=True, entering=None, opp=None):
        if not mine:
            tot["creature_events"] += 1
            for n in ETB:
                if g.has(n):
                    tot["heard " + n] += 1
        return real_ce(g, mine, entering, opp)

    def sp(g, opp=None, noncreature=None):
        tot["spell_events"] += 1
        if g.has(SPELL[0]):
            before = g.m["drain_damage"]
        r = real_sp(g, opp, noncreature)
        for n in SPELL:
            if g.has(n):
                tot["heard " + n] += 1
        if g.has(SPELL[0]):
            tot["Kambal drain dealt"] += g.m["drain_damage"] - before
        return r
    K.creature_entered, K._opponent_spell = ce, sp
    deck, cmd = build_pending("karlov")
    won = 0
    for s in seeds:
        out = K.simulate(list(deck), cmd,
                         dict(DEFAULT_CFG, turns=20, karlov_pod_events=on), s)
        won += out["won"]
    tot["won"] = won
    return tot


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--out=")]
    outs = [a[6:] for a in sys.argv[1:] if a.startswith("--out=")]
    n = int(args[0]) if args else 3000
    lines = []
    chunks = [range(5000 + i, 5000 + n, 4) for i in range(4)]
    with Pool(4) as p:
        for on in (False, True):
            t = sum(p.map(work, [(on, c) for c in chunks]), collections.Counter())
            lines.append(f"karlov_pod_events={on}  (N={n}, staged list, "
                         f"seeds 5000..{5000 + n - 1}, T20, per game)")
            lines += [f"   {k:36s} {t[k] / n:8.3f}" for k in sorted(t)]
    text = "\n".join(lines) + "\n"
    print(text, end="")
    if outs:
        open(outs[0], "w").write(text)

#!/usr/bin/env python3
"""How many lands for the Dathon list's ramp kit? A mana-only goldfish (§0z288).

    python -m diagnostics.run_land_count            # 34..38 lands, 200,000 games each
    python -m diagnostics.run_land_count --kit=draft5

The table in `results/dathon_list_draft4.md` is this script's output (seed 1);
`--kit=draft5` is draft 5's (§0z289), whose three land Auras replace
Llanowar Elves, Rampant Growth and Kodama's Reach: Wild Growth and Utopia
Sprawl (1) and Fertile Ground (2), each +1 mana from the next turn, on any
land (Utopia Sprawl needs a Forest: a slight overstatement), and none of
them puts a land onto the battlefield.
It models ONLY mana: on the draw, a London mulligan (keep 2-5 lands in 7, else
redraw 7 and bottom one, at most twice), a land a turn when one is in hand,
and the draft's ten ramp pieces cast cheapest-first with the mana available:

    Sol Ring (1: +2 from next turn), Arcane Signet (2: +1), Birds of
    Paradise and Llanowar Elves (1: +1 from next turn), Farseek, Nature's
    Lore, Three Visits, Rampant Growth (2: a land from the library; Nature's
    Lore and Three Visits untapped), Cultivate and Kodama's Reach (3: one
    land tapped, one to hand).

Every other card is a BLANK: the Sagas' own mana (Treasures, Jugan's Monk,
Sanctum Weaver, the land-fetching chapters) and the deck's card draw are not
counted, so each number is a FLOOR. It is not the simulator: no pod, no
engine, plain `random` with a fixed seed -- a deckbuilding check, kept so the
cited table can be reproduced.
"""
import random, sys
RAMP = [("sol",1),("signet",2),("dork",1),("dork",1),
        ("lore_untapped",2),("lore_untapped",2),("search_tapped",2),("search_tapped",2),
        ("cultivate",3),("cultivate",3)]
KITS = {"draft4": RAMP,
        "draft5": [("sol",1),("signet",2),("dork",1),("aura",1),("aura",1),("aura",2),
                   ("lore_untapped",2),("lore_untapped",2),("search_tapped",2),
                   ("cultivate",3)],
        # Mr. House draft 1 (§0z324): Sol Ring, Arcane Signet, three
        # Talismans; its Treasures (Smothering Tithe, the commander) uncounted
        "house1": [("sol",1)] + [("signet",2)]*4}
def game(L, rng, turns=6, ramp=RAMP):
    deck = ["L"]*L + [r for r in ramp] + ["X"]*(99-L-len(ramp))
    rng.shuffle(deck)
    for mull in range(3):
        hand, lib = deck[:7], deck[7:]
        nl = sum(1 for c in hand if c == "L")
        if 2 <= nl <= 5 or mull == 2:
            for _ in range(mull):           # bottom extra cards: blanks first
                k = next((i for i,c in enumerate(hand) if c=="X"), None)
                lib.append(hand.pop(k if k is not None else 0))
            break
        rng.shuffle(deck)
    lands = 0; rocks = 0; pending = 0; out = []
    lands_lib = sum(1 for c in lib if c == "L")
    for t in range(1, turns+1):
        hand.append(lib.pop(0))              # on the draw
        rocks += pending; pending = 0
        if "L" in hand: hand.remove("L"); lands += 1
        mana = lands + rocks
        out.append(mana)                     # mana this turn, after the land drop
        for r in sorted([c for c in hand if c not in ("L","X")], key=lambda r: r[1]):
            if r[1] > mana: continue
            mana -= r[1]; hand.remove(r)
            kind = r[0]
            if kind == "sol": pending += 2
            elif kind == "aura": pending += 1
            elif kind in ("signet",): rocks += 1; mana += 1
            elif kind == "dork": pending += 1
            elif kind in ("lore_untapped","search_tapped","cultivate"):
                if "L" in lib:
                    lib.remove("L"); lands += 1
                    if kind == "lore_untapped": mana += 1
                if kind == "cultivate" and "L" in lib:
                    lib.remove("L"); hand.append("L")
    nonl_dead = sum(1 for c in hand if c == "L")
    return out, lands, nonl_dead
def run(L, n=200000, seed=1, ramp=RAMP):
    rng = random.Random(seed)
    by = [[0]*6 for _ in range(4)]  # thresholds
    T = {3:3, 4:4, 5:5, 6:6}       # turn -> mana wanted that turn
    hit = {t:0 for t in T}; screw3 = 0; flood = 0; lands6 = 0
    for _ in range(n):
        out, lands, extra = game(L, rng, ramp=ramp)
        for t, need in T.items():
            hit[t] += out[t-1] >= need
        screw3 += out[3] < 3
        flood += extra >= 3
        lands6 += lands
    return {f"T{t}>={need}": round(hit[t]/n*100,1) for t, need in T.items()} | {
        "short of 3 mana on T4": round(screw3/n*100,1), "3+ spare lands in hand T6": round(flood/n*100,1),
        "lands on bf T6": round(lands6/n,2)}
if __name__ == "__main__":
    kit = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--kit=")), "draft4")
    for L in (34, 35, 36, 37, 38):
        print(L, run(L, ramp=KITS[kit]))

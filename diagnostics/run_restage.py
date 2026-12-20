#!/usr/bin/env python3
"""Re-measure every staged swap, and the open head-to-heads, on today's engine.

    python -m diagnostics.run_restage 15000 OUTDIR [ARM ...]
    python -m diagnostics.run_restage --report OUTDIR
    python -m diagnostics.run_restage --pod=pre_v4 15000 OUTDIR [ARM ...]

RESUMABLE (2026-12-20): each of an arm's eight seed chunks is saved as it
finishes (OUTDIR/chunks/<arm>_T<h>_n<N>_c<k>of8.npy, written to a temporary
name and renamed), a chunk already on disk is not played again, and an
arm's column is assembled as soon as its eight chunks are in. A run stopped
at any point loses only the chunks in flight: re-run the same command.

`--pod=pre_v4` plays every arm on `experiment.POD_PRE_V4`, the pod before
§0z140, so a swap's move across the adoption is measured at one commit.

Each arm is `build_pending(deck)` with some slots rewritten, run for N games
at T10 and T20 on seeds 5000..; per-seed columns go to OUTDIR/<arm>_T<h>.npy
so any two arms of one deck pair on the seed. A staged swap is measured IN
CONTEXT: its "before" arm is the staged list with only that swap undone, so
the deck's other staged changes are present on both sides.

  K               karlov as staged (-Soulmender +Conqueror, -Swamp +Citadel)
  K_noConq        ... with the Conqueror swap undone (Soulmender back)
  K_noCit         ... with the Citadel swap undone (Swamp back)
  K_noAvatar      ... with South Wind Avatar undone (Daxos back; staged 2026-10-12)
  K_bootsConq     the Conqueror in Swiftfoot Boots' slot instead (Soulmender kept)
  A / A_noHex     azusa as staged / with Hexhaven Invigorator undone (Perilous
                  Forays back; staged 2026-11-23)
  (T_noProc and A_noKaZar undid tivit's Anointed Procession and azusa's
   Ka-Zar, both WITHDRAWN by the owner (§0z181; 2026-11-23); their arms
   could no longer be built and are gone. Git history has them.)
  A_noPassage     ... with Fabled Passage undone (a Forest back); A_noWilds the
  A_noWilds       same for Evolving Wilds; A_noFetches both (staged 2026-10-06)
  A_noFetches
  L               lorehold as staged
  L_gold_slot     Goldspan Dragon in Caldera Pyremaw's slot
  L_gold_act      -Blasphemous Act +Goldspan Dragon
  L_gold_grv      -Lightning Greaves +Goldspan Dragon
  L_noCaldera     lorehold with Caldera Pyremaw undone (Penance back)
  L_noSunbird     ... with Sunbird's Invocation undone (Scroll Rack back)
  L_noGyre        ... with Immolating Gyre undone (Boros Charm back)
  L_noDilemma     ... with Prisoner's Dilemma undone (Ruby Medallion back)
  (L_noGold was the Goldspan swap undone; that swap was WITHDRAWN 2026-10-05,
   §0z105, so `L` has the Act and L_gold_act - L is the withdrawn swap.)
  S / S_noLyra    shilgengar as staged / with Lyra undone (Vampiric Rites back)

`--report` prints every STAGED swap as "staged minus undone", which is the
number each Change's `reverified` records. The last four arms were added on
2026-09-29 so that all eight staged swaps are covered (§0z80); L_noGyre and
L_noDilemma on 2026-10-15 for lorehold's two later stagings, and K_noAvatar
for karlov's (item 26).
"""
import os
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.getcwd())
MET = ("won", "damage")

# (deck, [(name in the staged list, replacement: ("module", name) | ("lh", CONST))])
ARMS = {
    "K": ("karlov", []),
    "K_noConq": ("karlov", [("Bloodthirsty Conqueror", ("module", "Soulmender"))]),
    "K_noCit": ("karlov", [("Bolas's Citadel", ("module", "Swamp"))]),
    "K_noAvatar": ("karlov", [("South Wind Avatar",
                               ("module", "Daxos, Blessed by the Sun"))]),
    "K_bootsConq": ("karlov", [("Bloodthirsty Conqueror", ("module", "Soulmender")),
                               ("Swiftfoot Boots", ("pending", "Bloodthirsty Conqueror"))]),
    "A": ("azusa", []),
    "A_noHex": ("azusa", [("Hexhaven Invigorator", ("module", "Perilous Forays"))]),
    "A_noPassage": ("azusa", [("Fabled Passage", ("module", "Forest"))]),
    "A_noWilds": ("azusa", [("Evolving Wilds", ("module", "Forest"))]),
    "A_noFetches": ("azusa", [("Fabled Passage", ("module", "Forest")),
                              ("Evolving Wilds", ("module", "Forest"))]),
    "L": ("lorehold", []),
    "L_gold_slot": ("lorehold", [("Caldera Pyremaw", ("lh", "GOLDSPAN_DRAGON"))]),
    "L_gold_act": ("lorehold", [("Blasphemous Act", ("lh", "GOLDSPAN_DRAGON"))]),
    "L_gold_grv": ("lorehold", [("Lightning Greaves", ("lh", "GOLDSPAN_DRAGON"))]),
    "L_noCaldera": ("lorehold", [("Caldera Pyremaw", ("module", "Penance"))]),
    "L_noSunbird": ("lorehold", [("Sunbird's Invocation", ("module", "Scroll Rack"))]),
    "L_noGyre": ("lorehold", [("Immolating Gyre", ("module", "Boros Charm"))]),
    "L_noDilemma": ("lorehold", [("Prisoner's Dilemma", ("module", "Ruby Medallion"))]),
    "S": ("shilgengar", []),
    "S_noLyra": ("shilgengar", [("Lyra, Archangel of Dawn",
                                 ("module", "Vampiric Rites"))]),
}

# Every STAGED swap, as (label, staged arm, arm with that swap undone).
STAGED = (
    ("karlov  -Soulmender +Bloodthirsty Conqueror", "K", "K_noConq"),
    ("karlov  -Swamp +Bolas's Citadel", "K", "K_noCit"),
    ("karlov  -Daxos, Blessed by the Sun +South Wind Avatar", "K", "K_noAvatar"),
    ("azusa   -Perilous Forays +Hexhaven Invigorator", "A", "A_noHex"),
    ("azusa   -Forest +Fabled Passage", "A", "A_noPassage"),
    ("azusa   -Forest +Evolving Wilds", "A", "A_noWilds"),
    ("azusa   both fetches, as one change", "A", "A_noFetches"),
    ("lorehold -Penance +Caldera Pyremaw", "L", "L_noCaldera"),
    ("lorehold -Scroll Rack +Sunbird's Invocation", "L", "L_noSunbird"),
    ("lorehold -Boros Charm +Immolating Gyre", "L", "L_noGyre"),
    ("lorehold -Ruby Medallion +Prisoner's Dilemma", "L", "L_noDilemma"),
    # -Blasphemous Act +Goldspan Dragon was WITHDRAWN 2026-10-05 (§0z105).
    ("shilgengar -Vampiric Rites +Lyra, Archangel of Dawn", "S", "S_noLyra"),
)

# WITHDRAWN swaps, as (label, arm WITH the swap, staged arm without it).
WITHDRAWN = (
    ("lorehold -Blasphemous Act +Goldspan Dragon (WITHDRAWN)", "L_gold_act", "L"),
)


def report(outdir):
    def diff(a, b, t, m):
        x = np.load(os.path.join(outdir, f"{a}_T{t}.npy"))[:, MET.index(m)]
        y = np.load(os.path.join(outdir, f"{b}_T{t}.npy"))[:, MET.index(m)]
        d = x - y
        return d.mean(), 1.96 * d.std(ddof=1) / np.sqrt(len(d))
    have = lambda arm: os.path.exists(os.path.join(outdir, f"{arm}_T10.npy"))
    for label, a, b in STAGED + WITHDRAWN:
        if not (have(a) and have(b)):
            continue
        cells = []
        for t in (10, 20):
            mu, ci = diff(a, b, t, "won")
            cells.append(f"T{t} {mu:+.4f} +-{ci:.4f}{'*' if abs(mu) > ci else ' '}")
        dm, dci = diff(a, b, 20, "damage")
        print(f"{label:<54}" + "  ".join(cells) + f"  dmgT20 {dm:+.2f} +-{dci:.2f}")


def build(arm):
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS as R
    from edhmc.decks import lorehold_v17 as LM
    deck_name, edits = ARMS[arm]
    staged, cmd = build_pending(deck_name)
    module, _ = R[deck_name].build()
    deck = list(staged)
    for out, (src, name) in edits:
        if src == "module":
            # A card object not already in the list: two edits that put a
            # basic back must put two DIFFERENT Forests back (§0z112).
            used = {id(c) for c in deck}
            card = next(c for c in module if c.name == name
                        and id(c) not in used)
        elif src == "pending":
            card = next(c for c in staged if c.name == name)
        else:
            card = getattr(LM, name)
        i = next(i for i, c in enumerate(deck) if c.name == out)   # first copy
        deck[i] = card
    names = [c.name for c in deck if not c.is_land]
    assert len(names) == len(set(names)), f"{arm}: singleton violation"
    assert len({id(c) for c in deck}) == len(deck), f"{arm}: aliased card"
    return deck_name, deck, cmd


def job(a):
    arm, turns, lo, hi, pod = a
    from edhmc.registry import DECKS as R
    from edhmc import experiment as X
    deck_name, deck, cmd = build(arm)
    cfg = dict(X.DEFAULT_CFG, turns=turns, watch=frozenset())
    if pod == "pre_v4":
        cfg.update(X.POD_PRE_V4)
    return [[float(R[deck_name].sim(deck, cmd, cfg, 5000 + s).get(m, 0)) for m in MET]
            for s in range(lo, hi)]


if __name__ == "__main__":
    if sys.argv[1] == "--report":
        report(sys.argv[2])
        sys.exit(0)
    args = sys.argv[1:]
    pod = None
    if args[0].startswith("--pod="):
        pod = args.pop(0).split("=", 1)[1]
        assert pod == "pre_v4", f"unknown pod {pod!r}"
    n, outdir = int(args[0]), args[1]
    arms = args[2:] or list(ARMS)
    for a in arms:
        build(a)                       # fail fast on a bad arm
    CH = 8
    chunks = os.path.join(outdir, "chunks")
    os.makedirs(chunks, exist_ok=True)
    tag = "" if pod is None else f"_{pod}"

    def chunk_path(a, t, k):
        return os.path.join(chunks, f"{a}_T{t}_n{n}{tag}_c{k}of{CH}.npy")

    def assemble(a, t):
        """The arm's column, once all CH chunks are on disk; else nothing."""
        final = os.path.join(outdir, f"{a}_T{t}.npy")
        paths = [chunk_path(a, t, k) for k in range(CH)]
        if os.path.exists(final) or not all(map(os.path.exists, paths)):
            return False
        col = np.concatenate([np.load(q) for q in paths])
        assert col.shape == (n, len(MET)), (a, t, col.shape)
        np.save(final + ".tmp.npy", col)
        os.replace(final + ".tmp.npy", final)
        print(f"  assembled {a}_T{t}", flush=True)
        return True

    todo = [(a, t, k) for a in arms for t in (10, 20) for k in range(CH)
            if not os.path.exists(chunk_path(a, t, k))]
    tasks = [(a, t, k * n // CH, (k + 1) * n // CH, pod) for a, t, k in todo]
    print(f"{len(tasks)} chunks to play, "
          f"{len(arms) * 2 * CH - len(tasks)} already on disk", flush=True)
    with Pool(4, maxtasksperchild=1) as p:
        for (a, t, k), rows in zip(todo, p.imap(job, tasks, chunksize=1)):
            q = chunk_path(a, t, k)
            np.save(q + ".tmp.npy", np.array(rows, float))
            os.replace(q + ".tmp.npy", q)
            assemble(a, t)
    for a in arms:
        for t in (10, 20):
            assemble(a, t)
    print("done:", ", ".join(arms), "->", outdir, flush=True)

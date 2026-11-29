#!/usr/bin/env python3
"""Re-measure the ledger's open head-to-heads (SIMULATED, plus azusa's
shortlisted Nissa) on today's engine and pod (the owner, 2026-11-29: "lets
go ahead with a remeasure of all the #3 items, see if anything has changed
with all the updates"; §0z282).

    python -m diagnostics.run_remeasure_simulated N OUTDIR [DECK ...]
    python -m diagnostics.run_remeasure_simulated --report OUTDIR [--out=PATH]

Each deck's BASE is `build_pending(deck)` -- today's staged list -- and each
ARM is that list with the cut replaced by the candidate (the ledger
CATALOG's card), so every swap is measured IN CONTEXT. Seeds 5000..5000+N-1,
T20, with T10 read off the same game (`snapshot_rounds`). Per-seed columns
go to OUTDIR/<deck>__<arm>.npy, so:

  - arm minus base is the real swap, the number the ledger records; and
  - two arms of ONE slot pair seed for seed, so arm A minus arm B is the
    head-to-head between two candidates for the same cut -- §0e's rule (one
    card in the A leg, the other in the same slot of the B leg), at no
    extra cost, since both legs share the base's seeds.

Every job has a timeout (§0z37): a hung worker fails the run, it does not
look slow.
"""
import importlib
import os
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.getcwd())

# deck -> (cut, [candidates]): the ledger's SIMULATED rows that were
# significant at T20 when measured (2026-09-21..29), and azusa's PROPOSED
# Nissa swap.
SWAPS = {
    "shilgengar": ("Skullclamp", ["Pearl Collector", "Selenia, the Cursed Heart",
                                  "Seluma, Light of Aysen"]),
    "tivit": ("Tamiyo's Journal", ["Dyfed, the Guiding Hand",
                                   "Memnarch, the Warden",
                                   "Venser, Visionary Traveler"]),
    "karlov": ("Swiftfoot Boots", ["Pearl Collector", "Ginger, Queen of Sweets",
                                   "Alhammarret's Archive",
                                   "Selenia, the Cursed Heart"]),
    "rendmaw": ("Ashnod's Altar", ["Thomil, the Destroyer"]),
    "azusa": ("Sylvan Awakening", ["Nissa, Resurgent Animist"]),
}
COLS = ("won T10", "won T20", "damage", "final_life")
CHUNKS = 8
JOB_TIMEOUT = 3 * 3600


def build(deck_name, arm):
    from edhmc.pending import build_pending
    deck, cmd = build_pending(deck_name)
    deck = list(deck)
    if arm != "base":
        cut, _ = SWAPS[deck_name]
        card = importlib.import_module(f"edhmc.ledger.{deck_name}").CATALOG[1][arm]
        i = next(i for i, c in enumerate(deck) if c.name == cut)
        deck[i] = card
    names = [c.name for c in deck if not c.is_land]
    assert len(names) == len(set(names)), f"{deck_name}/{arm}: singleton"
    assert len({id(c) for c in deck}) == len(deck), f"{deck_name}/{arm}: aliased"
    return deck, cmd


def job(a):
    deck_name, arm, lo, hi = a
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.registry import DECKS
    deck, cmd = build(deck_name, arm)
    sim = DECKS[deck_name].sim
    cfg = dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,), watch=frozenset())
    rows = []
    for s in range(lo, hi):
        r = sim(deck, cmd, cfg, 5000 + s)
        rows.append([float(r["at_rounds"][10]["won"]), float(r["won"]),
                     float(r.get("damage", 0)), float(r.get("final_life", 0))])
    return rows


def load(outdir, deck, arm):
    return np.load(os.path.join(outdir, f"{deck}__{arm}.npy"))


def diff(x, y, col):
    d = x[:, COLS.index(col)] - y[:, COLS.index(col)]
    return d.mean(), 1.96 * d.std(ddof=1) / np.sqrt(len(d))


def cell(mu, ci):
    return f"{mu:+.4f} +-{ci:.4f}{'*' if abs(mu) > ci else ' '}"


def report(outdir):
    lines = []
    for deck, (cut, arms) in SWAPS.items():
        if not os.path.exists(os.path.join(outdir, f"{deck}__base.npy")):
            continue
        base = load(outdir, deck, "base")
        have = [a for a in arms
                if os.path.exists(os.path.join(outdir, f"{deck}__{a}.npy"))]
        lines.append(f"{deck}  (base = build_pending, N={len(base)}, "
                     f"T20 {base[:, 1].mean():.4f})")
        for a in have:
            x = load(outdir, deck, a)
            lines.append(f"  -{cut} +{a:<30} T10 {cell(*diff(x, base, 'won T10'))}"
                         f"  T20 {cell(*diff(x, base, 'won T20'))}"
                         f"  dmg {diff(x, base, 'damage')[0]:+.2f}")
        for i, a in enumerate(have):
            for b in have[i + 1:]:
                x, y = load(outdir, deck, a), load(outdir, deck, b)
                lines.append(f"    head-to-head {a} minus {b}: "
                             f"T10 {cell(*diff(x, y, 'won T10'))}"
                             f"  T20 {cell(*diff(x, y, 'won T20'))}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    if sys.argv[1] == "--report":
        text = report(sys.argv[2])
        print(text, end="")
        outs = [a[6:] for a in sys.argv[3:] if a.startswith("--out=")]
        if outs:
            open(outs[0], "w").write(text)
        sys.exit(0)
    n, outdir = int(sys.argv[1]), sys.argv[2]
    decks = sys.argv[3:] or list(SWAPS)
    os.makedirs(outdir, exist_ok=True)
    for d in decks:
        arms = ["base"] + SWAPS[d][1]
        for a in arms:
            build(d, a)                     # fail fast on a bad arm
        tasks = [(d, a, k * n // CHUNKS, (k + 1) * n // CHUNKS)
                 for a in arms for k in range(CHUNKS)]
        with Pool(4, maxtasksperchild=1) as p:
            pending = [p.apply_async(job, (t,)) for t in tasks]
            res = [r.get(timeout=JOB_TIMEOUT) for r in pending]
        cols = {}
        for (dd, a, _, _), r in zip(tasks, res):
            cols.setdefault(a, []).extend(r)
        for a, rows in cols.items():
            np.save(os.path.join(outdir, f"{d}__{a}.npy"), np.array(rows, float))
        print(f"{d}: saved {len(cols)} arms to {outdir}", flush=True)

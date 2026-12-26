#!/usr/bin/env python3
"""§0z386: Mr. House's five drains, and the two creature loops, paired.

    python -m diagnostics.run_combo_fixes house 5000 210000
    python -m diagnostics.run_combo_fixes azusa 5000 210000       # ranger_loop_cap 0 vs 40
    python -m diagnostics.run_combo_fixes shilgengar 5000 210000  # shepherd_loop_cap 0 vs 200

House's A leg is the committed list with the five cuts back in their slots.
Shilgengar's two legs both play the corrected persist: that rule has no switch.
"""
import importlib
import sys
from multiprocessing import Pool

import numpy as np

from edhmc.decks.house_v1 import CUT_20261226
from edhmc.experiment import DEFAULT_CFG, _swap_many
from edhmc.pending import build_pending

ADDED = ("Nadier's Nightblade", "Weftstalker Ardent", "Marionette Apprentice",
         "Impact Tremors", "Ingenious Artillerist")
CAP = {"azusa": "ranger_loop_cap", "shilgengar": "shepherd_loop_cap"}
SEEN = {"azusa": ("ranger_loops",), "shilgengar": ("shepherd_loops",),
        "house": ("nightblade_drain", "ardent_damage", "apprentice_drain",
                  "tremors_damage", "artillerist_damage")}


def job(args):
    deck, start, n = args
    sim = importlib.import_module("edhmc." + deck).simulate
    cards, cmd = build_pending(deck)
    a, b = cards, cards
    cfg = dict(DEFAULT_CFG, turns=20)
    cfg_a = dict(cfg)
    if deck == "house":
        a = _swap_many(cards, list(ADDED), list(CUT_20261226))
    else:
        cfg_a[CAP[deck]] = 0
    rows = []
    for s in range(start, start + n):
        x, y = sim(a, cmd, cfg_a, s), sim(b, cmd, cfg, s)
        rows.append([x["won"], y["won"], x["damage"], y["damage"]]
                    + [y.get(k, 0) for k in SEEN[deck]])
    return rows


def ci(v):
    return 1.96 * v.std(ddof=1) / len(v) ** .5


def main():
    deck, n, seed0 = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    jobs = [(deck, seed0 + i, 20) for i in range(0, n, 20)]
    with Pool(4) as pool:
        r = np.array(sum(pool.map(job, jobs, chunksize=1), []), float)
    assert len(r) == n
    win, dmg = r[:, 1] - r[:, 0], r[:, 3] - r[:, 2]
    print(f"{deck} N={n} seeds {seed0}..{seed0 + n - 1} T20: win "
          f"{r[:, 0].mean():.4f} -> {r[:, 1].mean():.4f}  {win.mean():+.4f} "
          f"+-{ci(win):.4f}  dmg {dmg.mean():+.2f} +-{ci(dmg):.2f}")
    for i, key in enumerate(SEEN[deck], 4):
        hit = r[:, i] > 0
        print(f"  {key}: {r[:, i].mean():.2f} a game, in {hit.mean():.2%}"
              + (f"; won there {r[hit, 0].mean():.0%} -> "
                 f"{r[hit, 1].mean():.0%}" if hit.any() else ""))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Nesting Grounds' rule, smarter (§0z305): two timings by two sources.

    python -m diagnostics.run_dathonlist_nesting [--n=15000] [--seed0=5000]
                                                 [--out=PATH]

The owner, 2026-12-06: "go ahead with the smarter rule for nesting grounds".
§0z304 measured the owner's rule -- a lore counter from the cheapest Saga
onto the dearest, as main phase 1 begins -- at -0.0061 at T20 against the
same card as a {C} land: two mana in the turn's best window, and the cheap
Saga pushed back. The two levers:

  nesting_when   "main1" (§0z304) or "spare": the land tapped for mana
                 LAST, the move made with the sinks in main phase 2 only
                 from mana the turn did not need
  nesting_source "cheap" (the owner's) or "repeat": give from the dearest
                 Saga whose current chapter is worth firing again (714.2b),
                 never one whose next chapter is its last

Every arm is Nesting Grounds in Sylvan Library's slot of the list as
committed, paired against "off" (the card as a {C} land) on the same
seeds; the moves a game and mana spent are read off the same games. T20,
with T10 read off the same games.
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16
ARMS = {
    "off": {"nesting_when": "off"},
    "main1 + cheap": {"nesting_when": "main1", "nesting_source": "cheap"},
    "main1 + repeat": {"nesting_when": "main1", "nesting_source": "repeat"},
    "spare + cheap": {"nesting_when": "spare", "nesting_source": "cheap"},
    "spare + repeat": {"nesting_when": "spare", "nesting_source": "repeat"},
}


def _job(args):
    label, lo, hi = args
    from edhmc.decks import dathonlist_v1 as DL
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    deck = DL.before_pair(list(deck))   # the list up to §0z311 (§0z312)
    i = next(i for i, c in enumerate(deck) if c.name == "Sylvan Library")
    deck[i] = DL.NESTING_GROUNDS
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 4))
    for k, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **ARMS[label]), s)
        out[k] = (float(r["at_rounds"][10]["won"]), float(r["won"]),
                  r["nesting_moves"], r["mana_spent"])
    return label, lo, out


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, int(lo), int(hi)) for label in ARMS
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    off = cols["off"]
    lines = [f"Nesting Grounds' rule (§0z305), in Sylvan Library's slot, each "
             f"arm minus the card as a {{C}} land, paired, N={n}, seeds "
             f"{seed0}..{seed0 + n - 1} (* = outside its 95% bar)",
             f"   off: won T10 {off[:, 0].mean():.4f}, T20 "
             f"{off[:, 1].mean():.4f}; mana spent {off[:, 3].mean():.1f}", ""]
    for label in list(ARMS)[1:]:
        bits = []
        for j, h in ((0, "T10"), (1, "T20")):
            d = cols[label][:, j] - off[:, j]
            hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
            star = "*" if hw > 0 and abs(d.mean()) > hw else " "
            bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
        lines.append(f"   {label:16s} " + "   ".join(bits)
                     + f"   moves {cols[label][:, 2].mean():.2f}, mana "
                     f"{cols[label][:, 3].mean() - off[:, 3].mean():+.2f}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

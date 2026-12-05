#!/usr/bin/env python3
"""The owner's Dathon list: the rules to settle before its rebuild (§0z303),
each on top of the late land drop, paired.

    python -m diagnostics.run_dathonlist_rules [--n=15000] [--seed0=5000]
                                               [--ref=ARM] [--out=PATH]

The owner, 2026-12-05: "are there any other rules that should be explored
first before rebuilding?" -- then "go ahead with the plan". The late land
drop (§0z301, `saga_late_land`) is in EVERY arm, the reference included:
it changes the mana-against-cards balance the other picks were tuned to,
so each is re-measured on top of it (§0z5: a policy written while a bug
was open does not fix itself when the bug does). The arms:

  decking_reserve=10     §0z293's pick: optional draws and draw-forcing
                         casts stop at ten cards, not five
  library_life_floor=99  §0z293's pick: Sylvan Library never pays 4 life
  pacing                 §0z295's pick: `pace_until` 22, `pace_casts`
                         False (optional draws paced, casts never held)
  cast_guard_chapter     §0z303: the cast guard counts a Saga's chapter I
  ALL FOUR               together
  ALL BUT PACING         the three that measured outside their bars on
                         the first block (pacing +0.0015 +-0.0033 there)
  no late land           today's default engine, for the late drop's size
                         on the list as committed (§0z302)

Each arm minus "late land" (the reference row is `--ref`'s, by default
"late land" too, so `--ref=ALL FOUR` reads the others against the set).
T20, with T10 read off the same games.
"""
import sys
from multiprocessing import Pool

import numpy as np

LATE = {"saga_late_land": True}
PICKS = {
    "decking_reserve=10": {"decking_reserve": 10},
    "library_life_floor=99": {"library_life_floor": 99},
    "pacing": {"pace_until": 22, "pace_casts": False},
    "cast_guard_chapter": {"cast_guard_chapter": True},
}
ARMS = {"default": dict(LATE)}
ARMS.update({k: dict(LATE, **v) for k, v in PICKS.items()})
ARMS["ALL FOUR"] = dict(LATE, **{k: v for d in PICKS.values()
                                 for k, v in d.items()})
ARMS["ALL BUT PACING"] = dict(LATE, **{k: v for n, d in PICKS.items()
                                       if n != "pacing"
                                       for k, v in d.items()})
ARMS["no late land"] = {}
CHUNKS = 16


def _job(args):
    label, cfg_extra, lo, hi, base = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for i, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **base, **cfg_extra), s)
        out[i] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    pilot = {}
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, extra, int(lo), int(hi), pilot) for label, extra in ARMS.items()
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["default"]
    lines = [f"The owner's Dathon list, the rules before the rebuild "
             f"(§0z303), each arm minus the late land drop alone ('default'), "
             f"paired, N={n}, seeds {seed0}..{seed0 + n - 1}, T10 off the "
             f"same games",
             f"   default: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", ""]
    for label in ARMS:
        if label == "default":
            continue
        bits = []
        for j, h in ((0, "T10"), (1, "T20")):
            d = cols[label][:, j] - base[:, j]
            hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
            star = "*" if hw > 0 and abs(d.mean()) > hw else " "
            bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
        lines.append(f"   {label:24s} " + "   ".join(bits))
    ref = opts.get("--ref")
    if ref:
        lines += ["", f"   each arm minus {ref!r}, paired:"]
        for label in ARMS:
            if label == ref:
                continue
            bits = []
            for j, h in ((0, "T10"), (1, "T20")):
                d = cols[label][:, j] - cols[ref][:, j]
                hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
                star = "*" if hw > 0 and abs(d.mean()) > hw else " "
                bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
            lines.append(f"   {label:24s} " + "   ".join(bits))
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

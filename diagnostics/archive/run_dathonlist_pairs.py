#!/usr/bin/env python3
"""Two swaps at once in the owner's Dathon list (§0z311).

    python -m diagnostics.run_dathonlist_pairs [--n=15000] [--seed0=5000]
                                               [--out=PATH]

§0z304 and §0z310 measured Cloud Key and Thought Vessel one slot at a time,
each against the list with the other two cuts still in it. A second rock
after a first is §0z27's redundancy, so two singles do not add without a
joint run. Every arm here is on the same seeds: the list, the four singles
(Sylvan Library or Year of Hell out, Cloud Key or Thought Vessel in) and
the two pairs (Key in one slot, Vessel in the other, both ways), so a
pair's difference from either of its singles, and from their sum, is
paired. The list as committed under §0z303's rules; T20, with T10 read off
the same games.
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16
SYL, YOH = "Sylvan Library", "Year of Hell"
KEY, VES = "Cloud Key", "Thought Vessel"

ARMS = [
    ("(the list)", ()),
    ("-Sylvan +Key", ((SYL, KEY),)),
    ("-Sylvan +Vessel", ((SYL, VES),)),
    ("-YoH +Key", ((YOH, KEY),)),
    ("-YoH +Vessel", ((YOH, VES),)),
    ("-Sylvan +Key, -YoH +Vessel", ((SYL, KEY), (YOH, VES))),
    ("-Sylvan +Vessel, -YoH +Key", ((SYL, VES), (YOH, KEY))),
]
# each pair with the two singles it is made of
PAIRS = [("-Sylvan +Key, -YoH +Vessel", "-Sylvan +Key", "-YoH +Vessel"),
         ("-Sylvan +Vessel, -YoH +Key", "-Sylvan +Vessel", "-YoH +Key")]


def _job(args):
    label, swaps, lo, hi = args
    from edhmc.decks import dathonlist_v1 as DL
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    deck = DL.before_pair(list(deck))   # the list up to §0z311 (§0z312)
    for cut, add in swaps:
        i = next(i for i, c in enumerate(deck) if c.name == cut)
        deck[i] = next(c for c in DL.FOUR_CANDIDATES if c.name == add)
    assert len({id(c) for c in deck}) == len(deck)          # §0z112
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for k, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset()), s)
        out[k] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def _fmt(d, n):
    bits = []
    for j, h in ((0, "T10"), (1, "T20")):
        hw = 1.96 * d[:, j].std(ddof=1) / np.sqrt(n)
        star = "*" if hw > 0 and abs(d[:, j].mean()) > hw else " "
        bits.append(f"{h} {d[:, j].mean():+.4f} +-{hw:.4f}{star}")
    return "   ".join(bits)


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, swaps, int(lo), int(hi)) for label, swaps in ARMS
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["(the list)"]
    lines = [f"Two swaps at once in the owner's Dathon list (§0z311), paired, "
             f"N={n}, seeds {seed0}..{seed0 + n - 1}, T10 off the same games "
             f"(* = outside its 95% bar)",
             f"   the list: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", "", "each arm minus the list:"]
    for label, _sw in ARMS[1:]:
        lines.append(f"   {label:30s} {_fmt(cols[label] - base, n)}")
    lines += ["", "each pair against its parts:"]
    for pair, a, b in PAIRS:
        p = cols[pair]
        lines.append(f"   {pair}")
        lines.append(f"      minus {a:24s} {_fmt(p - cols[a], n)}")
        lines.append(f"      minus {b:24s} {_fmt(p - cols[b], n)}")
        # interaction: pair - list - (a - list) - (b - list); 0 = they add
        inter = p - cols[a] - cols[b] + base
        lines.append(f"      minus the sum of both  {_fmt(inter, n)}")
    lines += ["", "the two pairs against each other:",
              f"   {PAIRS[0][0]} minus {PAIRS[1][0]}: "
              f"{_fmt(cols[PAIRS[0][0]] - cols[PAIRS[1][0]], n)}"]
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

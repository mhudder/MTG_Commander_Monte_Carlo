#!/usr/bin/env python3
"""Dathon's sink in the owner's Dathon list: the pilot's rules together
(§0z314).

    python -m diagnostics.run_dathon_sink [--n=15000] [--seed0=5000]
                                          [--out=PATH]

The sweeps (`run_knob_sweep`, one knob each) found the sink OFF beating the
sink as written (+0.0081 at T20): a rule that only takes options away, so a
misplay elsewhere (§0z172). Two were found: the sink spent the mana a held
counterspell needed (`dathon_keep`), and it pushed creature Sagas and
non-flipping Sagas into their last chapter, which sacrifices them
(`dathon_skip`). Every arm here is on the same seeds, so each is paired
against today's pilot AND against the sink off: the question is whether the
fixed sink beats not using Dathon's ability at all. T20, T10 off the same
games.
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16
ARMS = [
    ("today", {}),
    ("sink off", {"dathon_sink": False}),
    ("skip ending", {"dathon_skip": "ending"}),
    ("keep", {"dathon_keep": True}),
    ("skip ending + keep", {"dathon_skip": "ending", "dathon_keep": True}),
    ("skip ending + keep + dear", {"dathon_skip": "ending",
                                   "dathon_keep": True,
                                   "dathon_pick": "dear"}),
]


def _job(args):
    label, cfg, lo, hi = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 3))
    for k, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **cfg), s)
        out[k] = (float(r["at_rounds"][10]["won"]), float(r["won"]),
                  float(r["dathon_lore"]))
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
    jobs = [(label, cfg, int(lo), int(hi)) for label, cfg in ARMS
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base, off = cols["today"], cols["sink off"]
    lines = [f"Dathon's sink in the owner's Dathon list (§0z314), paired, "
             f"N={n}, seeds {seed0}..{seed0 + n - 1}, T10 off the same games "
             f"(* = outside its 95% bar)",
             f"   today: won T10 {base[:, 0].mean():.4f}, T20 "
             f"{base[:, 1].mean():.4f}, {base[:, 2].mean():.2f} lore a game",
             "", "each arm minus today's pilot:"]
    for label, _cfg in ARMS[1:]:
        lines.append(f"   {label:28s} {_fmt(cols[label] - base, n)}   "
                     f"lore {cols[label][:, 2].mean():.2f}")
    lines += ["", "each arm minus the sink off:"]
    for label, _cfg in ARMS[2:]:
        lines.append(f"   {label:28s} {_fmt(cols[label] - off, n)}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""The owner's Dathon list's pilot: the sweeps' picks, alone and together,
on a FRESH seed block (§0z293).

    python -m diagnostics.run_dathonlist_policy [--n=15000] [--seed0=20000]
                                                [--out=PATH]

`run_knob_sweep` picked one value per knob on seeds 5000..19999 (the
`results/dathonlist_sweep_*.txt` files). The winner of a sweep is graded by
the seeds that picked it (§0z170), and the knobs touch one another (O'aka
takes Mystic Remora's age counters; a larger decking reserve holds back the
same casts the draw engines feed), so each pick is re-measured here ALONE
and ALL TOGETHER, each arm paired against the default pilot on seeds
SEED0..SEED0+N-1, T20 with T10 read off the same games.
"""
import sys
from multiprocessing import Pool

import numpy as np

PICKS = {
    "remora_keep=0": {"remora_keep": 0},
    "weaver_copies=False": {"weaver_copies": False},
    "decking_reserve=10": {"decking_reserve": 10},
    "library_life_floor=99": {"library_life_floor": 99},
    "counter_remove='off'": {"counter_remove": "off"},
}
ARMS = {"default": {}}
ARMS.update(PICKS)
ARMS["ALL FIVE"] = {k: v for d in PICKS.values() for k, v in d.items()}
CHUNKS = 16


def _job(args):
    label, cfg_extra, lo, hi = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for i, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **cfg_extra), s)
        out[i] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 20000))
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, extra, int(lo), int(hi)) for label, extra in ARMS.items()
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["default"]
    lines = [f"The owner's Dathon list's pilot, each arm minus the default "
             f"pilot, paired, N={n}, seeds {seed0}..{seed0 + n - 1} (a block "
             f"the sweeps did not see), T10 off the same games",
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
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

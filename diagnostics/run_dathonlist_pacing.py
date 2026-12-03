#!/usr/bin/env python3
"""The pacing pilot on the owner's Dathon list (§0z295): does pacing the
library stop the decking problem, and what does it cost?

    python -m diagnostics.run_dathonlist_pacing [--n=15000] [--seed0=5000]
                                                [--arms="A;B"] [--out=PATH]

The owner, 2026-12-03, after §0z294: "A real pilot past three engines
would pace their casts, or simply win ... could be trialed to see if the
decking problem stops." Each arm is paired against the current pilot on
seeds SEED0..SEED0+N-1, T20 with T10 off the same games, and reports what
the pilot gave up to get there: games decked, games where the hard guard
held a cast (`casts_declined_decking` > 0), and the turns played.

  pace_until=T             cast AND draw to a budget: the library as the
                           turn began over the turns to T (`saga.paced`)
  pace_until=T, draws only `pace_casts` False: every enchantment is cast;
                           only the optional draws and activations pace
"""
import sys
from multiprocessing import Pool

import numpy as np

ARMS = {"current pilot": {}}
for t in (12, 15):
    ARMS[f"pace_until={t}"] = {"pace_until": t}
for t in (10, 12, 15, 18, 22, 30):
    ARMS[f"pace_until={t}, draws only"] = {"pace_until": t,
                                            "pace_casts": False}
CHUNKS = 16


def _job(args):
    label, extra, lo, hi = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, cmd = build_pending("dathonlist")
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 5))
    for i, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **extra), s)
        out[i] = (float(r["at_rounds"][10]["won"]), float(r["won"]),
                  float(r["loss_route"] == 3),
                  float(r["casts_declined_decking"] > 0),
                  float(r["turns_played"]))
    return label, lo, out


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    only = opts.get("--arms")             # comma-separated labels' prefixes
    if only:
        keep = [a.strip() for a in only.split(";")]
        for label in list(ARMS):
            if label != "current pilot" and label not in keep:
                del ARMS[label]
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    jobs = [(label, extra, int(lo), int(hi)) for label, extra in ARMS.items()
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base = cols["current pilot"]
    lines = [f"The pacing pilot on the owner's Dathon list, each arm minus the "
             f"current pilot, paired, N={n}, seeds {seed0}..{seed0 + n - 1}",
             f"   current pilot: won T10 {base[:, 0].mean():.4f}, T20 "
             f"{base[:, 1].mean():.4f}; decked {base[:, 2].mean():.1%}, the "
             f"guard held a cast in {base[:, 3].mean():.1%}, "
             f"{base[:, 4].mean():.2f} turns", ""]
    for label in ARMS:
        if label == "current pilot":
            continue
        c = cols[label]
        bits = []
        for j, h in ((0, "T10"), (1, "T20")):
            d = c[:, j] - base[:, j]
            hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
            star = "*" if hw > 0 and abs(d.mean()) > hw else " "
            bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
        lines.append(f"   {label:28s} " + "   ".join(bits)
                     + f"   decked {c[:, 2].mean():.1%}, guard {c[:, 3].mean():.1%},"
                     f" {c[:, 4].mean():.2f} turns")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

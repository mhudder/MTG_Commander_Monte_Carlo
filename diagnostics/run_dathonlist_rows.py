#!/usr/bin/env python3
"""Single cards of the owner's Dathon list, ablated on the list as it is now.

    python -m diagnostics.run_dathonlist_rows --cards="A;B;..." [--n=15000]
                                              [--out=PATH]

The list's table (`results/ablation_dathonlist.txt`, §0z297) is held
SUSPECT: since it was built the list took Heaven Sent and Exploration
(§0z302), the Saga engine the late land drop, a reserve of ten and the
chapter-I guard (§0z303), and Eternal Witness its ranked return (§0z298).
The rebuild waits for the owner's changes; meanwhile a row the owner asks
for is measured here, ONE card at a time, by the ablation's own pieces --
the blank (`ablation.blanked`: `blank_like` at the deck's median
priority), the game loop (`ablation.play`), the pairing (`ablation.paired`)
and the signal (`ablation.signal`) -- on the table's seeds (5000..) and
horizons, so a row here is the row a rebuild would print for the list as
committed. (`run_dathonlist_package` is the same machinery; its first row
reproduced the table to the digit, §0z293.) Each row: the list WITH the
card minus the list with the card blanked.
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16


def _run(n):
    import tools.ablation as AB
    return AB.parse_args(["dathonlist", str(n), "10,20"])


def _job(args):
    label, n, lo, hi = args
    import tools.ablation as AB
    run = _run(n)
    deck, cmd = AB.build_pending("dathonlist")
    if label is not None:
        deck = AB.blanked(run, deck, label)
    return label, lo, AB.play(run, deck, cmd, range(lo, hi))


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    cards = [c for c in opts.get("--cards", "").split(";") if c]
    if not cards:
        print("--cards=A;B;... names the cards to ablate")
        return 2
    run = _run(n)
    bounds = np.linspace(0, n, CHUNKS + 1).astype(int)
    jobs = [(label, n, int(lo), int(hi)) for label in [None] + cards
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, cols in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, cols))
    cols = {}
    for label, got in parts.items():
        got.sort(key=lambda x: x[0])
        cols[label] = {t: {m: np.concatenate([c[t][m] for _lo, c in got])
                           for m in run.metrics} for t in run.horizons}
    import tools.ablation as AB
    base = cols[None]
    lines = [f"The owner's Dathon list as committed, single rows, N={n} "
             f"paired, seeds 5000..{5000 + n - 1}",
             f"BASELINE: won T10 {base[10]['won'].mean():.4f}, "
             f"T20 {base[20]['won'].mean():.4f}", "",
             f"{'card':36s}{'damage T10':>16s}{'damage T20':>16s}"
             f"{'win rate T20':>20s}    signal"]
    for card in cards:
        res = {t: AB.paired(run, base[t], cols[card][t])
               for t in run.horizons}
        d10, c10 = res[10]["damage"]
        d20, c20 = res[20]["damage"]
        w20, cw20 = res[20]["won"]
        w10, cw10 = res[10]["won"]
        lines.append(f"{card:36s}{d10:+9.2f}+-{c10:.2f}  {d20:+9.2f}+-"
                     f"{c20:.2f}  {w20:+12.4f}+-{cw20:.4f}    "
                     f"{AB.signal(res, run.horizons):>6s}"
                     f"   (win T10 {w10:+.4f}+-{cw10:.4f})")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Card packages in the Mr. House list, against blanks, and their SYNERGY (§0z327).

    python -m diagnostics.run_house_packages [--n=15000] [--seed0=5000]
                                             [--out=PATH]

Leave-one-out is blind to two cards that multiply each other (CLAUDE.md,
§0z27): each card's row is its worth with the other already in the deck.
This plays each single card, each pair and the three together against
matched blanks (`ablation.blank_like` at the deck's median priority), all
on the SAME seeds, so every row is paired with every other: the SYNERGY of
a package is, game by game, its row minus the sum of its members' rows,
with a 95% CI from that per-game difference. Positive: the cards are worth
more together than apart.

The cards are Jan Jansen, Academy Manufactor and Xorn (the owner,
2026-12-15: "Jan Jensen and Academy Manufactor scale extremely well with
each other. Same with Xorn."). T20, the staged list.
"""
import itertools
import os
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.getcwd())

CARDS = ("Jan Jansen, Chaos Crafter", "Academy Manufactor", "Xorn")
SHORT = {"Jan Jansen, Chaos Crafter": "Jan", "Academy Manufactor":
         "Manufactor", "Xorn": "Xorn"}


def _job(args):
    pkg, n, seed0 = args
    import tools.ablation as A
    from edhmc.experiment import run_ab, repl_priority
    from edhmc.house import simulate
    from edhmc.pending import build_pending
    d, c = build_pending("house")
    pri = repl_priority(d)
    blanks = [A.blank_like(next(x for x in d if x.name == name), pri)
              for name in pkg]
    ra, rb, _ = run_ab(d, c, list(pkg), blanks, n=n, base_seed=seed0,
                       cfg={"turns": 20}, sim=simulate)
    # the card's worth: the deck WITH it minus the deck with the blank
    won = np.array([a["won"] - b["won"] for a, b in zip(ra, rb)], float)
    dmg = np.array([a["damage"] - b["damage"] for a, b in zip(ra, rb)], float)
    return pkg, won, dmg


def ci(x):
    return x.mean(), 1.96 * x.std(ddof=1) / np.sqrt(len(x))


def main():
    opts = dict(a.split("=", 1) for a in sys.argv[1:] if "=" in a)
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    pkgs = [p for k in (1, 2, 3) for p in itertools.combinations(CARDS, k)]
    with Pool(int(os.environ.get("ABLATE_PROCS", os.cpu_count()))) as pool:
        res = {p: (w, d) for p, w, d in pool.map(
            _job, [(p, n, seed0) for p in pkgs])}
    L = [f"Packages against matched blanks, the house staged list, N={n:,}, "
         f"seeds {seed0}..{seed0 + n - 1}, T20 (§0z327). 95% CIs; "
         "* = excludes 0.", "",
         "| package | win rate | damage | synergy (win) | synergy (damage) |",
         "|---|---|---|---|---|"]
    for p in pkgs:
        w, d = res[p]
        mw, cw = ci(w)
        md, cd = ci(d)
        row = (f"| {' + '.join(SHORT[x] for x in p)} | "
               f"{mw:+.4f} ±{cw:.4f}{'*' if abs(mw) > cw else ''} | "
               f"{md:+.2f} ±{cd:.2f} |")
        if len(p) > 1:
            sw = w - sum(res[(x,)][0] for x in p)
            sd = d - sum(res[(x,)][1] for x in p)
            (a, b), (e, f) = ci(sw), ci(sd)
            row += (f" {a:+.4f} ±{b:.4f}{'*' if abs(a) > b else ''} | "
                    f"{e:+.2f} ±{f:.2f} |")
        else:
            row += " -- | -- |"
        L.append(row)
    text = "\n".join(L) + "\n"
    out = opts.get("--out", "results/house_packages.txt")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

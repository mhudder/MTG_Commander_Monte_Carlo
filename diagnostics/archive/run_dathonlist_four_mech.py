#!/usr/bin/env python3
"""Two of §0z304's mechanisms, read off the games.

    python -m diagnostics.run_dathonlist_four_mech [--out=PATH]

NESTING GROUNDS' TIMING: the card in Sylvan Library's slot with its move as
main phase 1 begins (`nesting_when` "main1", the default), with the sinks
("main2") and never ("off", a {C} land), paired, N=15,000, seeds
5000..19999, T20, and its moves a game: in main phase 2 the land has been
tapped for mana. ELIXIR OF IMMORTALITY'S TRIGGERS: 2,000 games, seeds
5000..6999, which threshold each use met (`elixir_library`,
`elixir_life`) and the life, library and turn at the use.
"""
import sys
import numpy as np
from multiprocessing import Pool
from collections import Counter
ARMS = {"off": ("Nesting Grounds", {"nesting_when": "off"}), "main2": ("Nesting Grounds", {"nesting_when": "main2"}),
        "main1": ("Nesting Grounds", {"nesting_when": "main1"})}
def job(a):
    label, lo, hi = a
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.decks import dathonlist_v1 as DL
    import edhmc.saga as SA
    add, cfg = ARMS[label]
    d, c = build_pending("dathonlist")
    d = DL.before_pair(list(d))   # the list up to §0z311 (§0z312)
    i = next(i for i, x in enumerate(d) if x.name == "Sylvan Library")
    d[i] = next(x for x in DL.FOUR_CANDIDATES if x.name == add)
    out, moves = [], 0
    for s in range(lo, hi):
        r = SA.simulate(d, c, dict(DEFAULT_CFG, turns=20, watch=frozenset(), **cfg), s)
        out.append(r["won"]); moves += r["nesting_moves"]
    return label, lo, out, moves
def elixir(r):
    lo, hi = r
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.decks import dathonlist_v1 as DL
    import edhmc.saga as SA
    d, c = build_pending("dathonlist")
    d = DL.before_pair(list(d))   # the list up to §0z311 (§0z312)
    i = next(i for i, x in enumerate(d) if x.name == "Sylvan Library")
    d[i] = DL.ELIXIR_OF_IMMORTALITY
    t = Counter(); real = SA.SagaGame.elixir_step
    def step(g):
        lib, life = len(g.library), g.your_life
        before = g.m["elixir_uses"]
        real(g)
        if g.m["elixir_uses"] > before:
            t["uses"] += 1
            t["by_library"] += lib <= g.cfg.get("elixir_library", 20)
            t["by_life"] += life <= g.cfg.get("elixir_life", 10)
            t["life_at_use"] += life; t["lib_at_use"] += lib; t["turn"] += g.turn
    SA.SagaGame.elixir_step = step
    for s in range(lo, hi):
        SA.simulate(d, c, dict(DEFAULT_CFG, turns=20, watch=frozenset()), s)
    return t
def main():
    n = 15000
    lines = []
    b = np.linspace(5000, 5000 + n, 17).astype(int)
    with Pool(4) as p:
        res = {}
        for label, lo, out, mv in p.imap_unordered(job, [(l, int(x), int(y)) for l in ARMS for x, y in zip(b[:-1], b[1:])]):
            res.setdefault(label, []).append((lo, out, mv))
        cols = {k: np.array(sum((o for _, o, _ in sorted(v)), [])) for k, v in res.items()}
        mv = {k: sum(m for _, _, m in v) / n for k, v in res.items()}
        for k in ("main1", "main2"):
            d = cols[k] - cols["off"]
            lines.append(f"nesting {k} minus off: T20 {d.mean():+.4f} +-{1.96*d.std(ddof=1)/np.sqrt(n):.4f}  moves/game {mv[k]:.3f}")
        t = sum(p.map(elixir, [(5000 + i * 500, 5500 + i * 500) for i in range(4)]), Counter())
        u = t["uses"]
        lines.append(f"elixir, 2000 games: uses {u/2000:.3f}/game; by library {t['by_library']/u:.0%}, by life {t['by_life']/u:.0%}; "
              f"at use: life {t['life_at_use']/u:.1f}, library {t['lib_at_use']/u:.1f}, turn {t['turn']/u:.1f}")

    text = "\n".join(lines)
    print(text)
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

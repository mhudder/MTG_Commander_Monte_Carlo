#!/usr/bin/env python3
"""What should each search look for? (§0z391)

    python -m diagnostics.run_fetch_fork DECK [--games=6000 --n=250 --n2=1500
                                         --top=6 -j 4 --seed0=3000000]

`--games` games are played as the pilot plays them, and every search is logged.
Then, for each kind of search and each card it could have found, the games that
made that search are played again with every such search taking that card
(`fetch_force`): the same seed, so the same game up to the first one. The
change in win rate is per GAME THAT SEARCHES, not per game. `--n` games a card,
then the `--top` cards again on `--n2` others, by the turn of the first search
(to 4, 5 to 7, 8 on), because what is best early is often not best late.

The first pass picks and the second grades (§0z170). A list that comes out of
it is a policy: measure it whole, on other seeds, before adopting it.
"""
import sys
from collections import defaultdict
from multiprocessing import Pool

import numpy as np

from tools.tune import play

STAGES = ((1, 4), (5, 7), (8, 99))


def job(task):
    from edhmc.pending import build_pending
    deck, seed, force = task
    cards, cmd = build_pending(deck)
    log = []
    won = play(deck, cards, cmd, seed, {"fetch_force": force} if force
               else {"fetch_log": log})
    first = {}
    for turn, source, names in log:
        first.setdefault(source, (turn, names))
    return won, first


def cell(d):
    if len(d) < 30:
        return f"{'':>21}"
    half = 1.96 * np.std(d, ddof=1) / len(d) ** .5
    m = np.mean(d)
    return f"{m:+.3f} +-{half:.3f}{'*' if abs(m) > half else ' '} {len(d):>5}"


def main():
    deck = sys.argv[1]
    opt = {"games": 6000, "n": 250, "n2": 1500, "top": 6, "seed0": 3_000_000,
           "j": 4}
    for a in sys.argv[2:]:
        k, v = a.lstrip("-").split("=")
        opt[k] = int(v)
    seeds = range(opt["seed0"], opt["seed0"] + opt["games"])
    with Pool(opt["j"]) as p:
        base = dict(zip(seeds, p.map(job, [(deck, s, None) for s in seeds],
                                     chunksize=25)))
        made = defaultdict(list)             # source -> [(seed, turn, names)]
        for s, (_won, first) in base.items():
            for source, (turn, names) in first.items():
                made[source].append((s, turn, names))

        def fork(source, cards, lo, hi):
            tasks, turn_of = [], {}
            for name in cards:
                there = [(s, t) for s, t, names in made[source]
                         if name in names][lo:hi]
                tasks += [(deck, s, (source, name)) for s, _t in there]
                turn_of.update(there)
            out = defaultdict(list)
            for (_d, s, (_s, name)), (won, _f) in zip(
                    tasks, p.map(job, tasks, chunksize=10)):
                out[name].append((turn_of[s], won[0] - base[s][0][0],
                                  won[1] - base[s][0][1]))
            return out
        print(f"{deck}: {opt['games']:,} games from seed {opt['seed0']}")
        for source, events in sorted(made.items()):
            print(f"\n{source}: searched in {len(events)} games, first on turn "
                  f"{np.mean([t for _s, t, _n in events]):.1f} on average")
            seen = defaultdict(int)
            for _s, _t, names in events:
                for name in names:
                    seen[name] += 1
            cards = [c for c, k in seen.items() if k >= 60]
            got = fork(source, cards, 0, opt["n"])
            rank = sorted(got, key=lambda c: -np.mean([d[1] for d in got[c]]))
            print("  first pass, T20: " + "; ".join(
                f"{c} {np.mean([d[1] for d in got[c]]):+.3f}" for c in rank))
            again = fork(source, rank[:opt["top"]], opt["n"],
                         opt["n"] + opt["n2"])
            print(f"  {'again, T20':<34}{'every game':>21}" + "".join(
                f"{f'turns {a}-{b}':>21}" for a, b in STAGES) + f"{'T10':>21}")
            for c in rank[:opt["top"]]:
                d = again.get(c, [])
                print(f"  {c[:33]:<34}{cell([x[1] for x in d])}" + "".join(
                    cell([x[1] for x in d if a <= x[0] <= b])
                    for a, b in STAGES) + cell([x[2] for x in d]), flush=True)


if __name__ == "__main__":
    main()

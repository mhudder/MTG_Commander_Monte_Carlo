#!/usr/bin/env python3
"""Tune a deck's casting order, every card at once (§0z391).

    python -m tools.tune DECK [--pairs=12000 --step=2 --n2=3000 --n3=10000 -j 4]
    python -m tools.tune DECK --round=2         # from the tuned list, new seeds
    python -m tools.tune DECK --report

`Card.priority` is the pilot's order: what is cast first when not everything
can be, and what several picks (a tutor's, a recursion's) call best. §0z44
moved one card at a time, 5,000 games a move. This moves EVERY nonland card
and the commander in every game and reads each one's share, about a twelfth of the games for the
same bar:

  slopes   a seed is played twice, every nonland card's priority up or down
           by `--step` at random, then the exact opposite. The difference,
           signed by a card's direction and averaged, is what +step over -step
           is worth for that card in the company of the others'.
  climb    moves in the slopes' direction, as sets: the cards past 1.5, 2, 2.5
           and 3 standard errors, by one point and by two, each against the
           list as it is, on seeds the slopes never saw.
  confirm  the best set alone, on a third block (§0z170: the winner of many
           is graded by games that did not pick it). Quote this one.

A slope says which way is better, never how far: the climb decides that, and a
deck already at its best has slopes and no set that wins. A game that crashes
is printed with its seed and left out. T20, with T10 read
off the same game. Saved by stage in results/tune/<deck>.json, and resumed.
"""
import dataclasses
import json
import os
import signal
import sys
from multiprocessing import Pool

import numpy as np

SEEDS = {"slopes": 2_000_000, "climb": 2_400_000, "confirm": 2_600_000}
OUT = "results/tune"
LIMIT = 60                       # seconds a game may take: a crash past it


def listed(deck):
    """The list as staged with its commander last: when to cast it is an
    order too."""
    from edhmc.pending import build_pending
    cards, cmd = build_pending(deck)
    return [*cards, cmd]


def nonlands(cards):
    return sorted({c.name for c in cards if not c.is_land})


def moved(cards, moves):
    """The list with each named card's priority moved, never under 0.1."""
    return [dataclasses.replace(c, priority=max(0.1, c.priority + moves[c.name]))
            if moves.get(c.name) else c for c in cards]


def signs(seed, k):
    return np.random.default_rng(seed).integers(0, 2, k) * 2 - 1


def tried(deck, listed_, seed, what):
    """`play`, but a game that crashes or hangs is said and left out: an odd
    casting order reaches boards nobody pilots to, and each is a finding."""
    signal.signal(signal.SIGALRM, _bell)
    signal.alarm(LIMIT)
    try:
        return play(deck, listed_, seed)
    except Exception as err:                              # noqa: BLE001
        print(f"CRASH {deck} {what} seed {seed}: {err!r}"[:200], flush=True)
        return (float("nan"),) * 3
    finally:
        signal.alarm(0)


def _bell(*_a):
    raise TimeoutError(f"over {LIMIT}s")


def play(deck, listed_, seed, cfg=None):
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.registry import DECKS
    r = DECKS[deck].sim(list(listed_[:-1]), listed_[-1], dict(
        DEFAULT_CFG, turns=20, snapshot_rounds=(10,), watch=frozenset(),
        **(cfg or {})), seed)
    return (float(r["won"] or 0), float(r["at_rounds"][10]["won"] or 0),
            float(r["damage"]))


def _slopes(task):
    deck, step, lo, hi = task
    cards = listed(deck)
    names, out = nonlands(cards), []
    for s in range(lo, hi):
        z = signs(s, len(names))
        ends = [tried(deck, moved(cards, dict(zip(names, step * k * z))), s, k)
                for k in (1.0, -1.0)]
        out.append(np.subtract(*ends))
    return np.array(out)


def _arms(task):
    deck, sets, lo, hi = task
    cards = listed(deck)
    lists = [cards] + [moved(cards, m) for m in sets]
    out = []
    for s in range(lo, hi):
        got = [tried(deck, c, s, i) for i, c in enumerate(lists)]
        out.append([np.subtract(g, got[0]) for g in got[1:]])
    return np.array(out)


def run(fn, head, seed0, n, jobs, chunk=50):
    tasks = [(*head, lo, min(lo + chunk, seed0 + n))
             for lo in range(seed0, seed0 + n, chunk)]
    if jobs == 1:
        return np.concatenate([fn(t) for t in tasks])
    with Pool(jobs) as p:
        return np.concatenate(p.map(fn, tasks, chunksize=1))


def slopes_of(d, names, seed0):
    """[(name, T20, se, T10, se)] from the signed differences."""
    z = np.array([signs(seed0 + i, len(names)) for i in range(len(d))])
    d, z = d[~np.isnan(d[:, 0])], z[~np.isnan(d[:, 0])]
    n = len(d)
    rows = []
    for j, name in enumerate(names):
        a, b = d[:, 0] * z[:, j], d[:, 1] * z[:, j]
        rows.append((name, a.mean(), a.std(ddof=1) / n ** .5,
                     b.mean(), b.std(ddof=1) / n ** .5))
    return rows


def sets_of(rows):
    """{label: moves}, the climb's arms."""
    out = {}
    for bar in (3.0, 2.5, 2.0, 1.5):
        for by in (1.0, 2.0):
            m = {r[0]: float(np.sign(r[1]) * by) for r in rows
                 if abs(r[1]) >= bar * r[2]}
            if m and m not in out.values():
                out[f"z>={bar} by {by:.0f}"] = m
    return out


def stat(d):
    d = d[~np.isnan(d)]
    return float(d.mean()), float(1.96 * d.std(ddof=1) / len(d) ** .5)


def report(deck, saved):
    s = saved["slopes"]
    print(f"{deck}: {s['n']:,} pairs, every nonland card +-{s['step']:g}; "
          f"+ over -, T20 and T10 (one standard error)")
    for name, a, sa, b, sb in sorted(s["rows"], key=lambda r: -abs(r[1] / r[2])):
        if abs(a) >= 1.5 * sa:
            print(f"  {name:<40} {a:+.4f} {sa:.4f}   {b:+.4f} {sb:.4f}")
    for stage in ("climb", "confirm"):
        if stage in saved:
            print(f" {stage}, {saved[stage]['n']:,} games, over the list as it is")
            for label, (m, t20, t10) in saved[stage]["arms"].items():
                print(f"  {label:<14} {len(m):>2} cards  T20 {t20[0]:+.4f} "
                      f"+-{t20[1]:.4f}  T10 {t10[0]:+.4f} +-{t10[1]:.4f}")
    if "confirm" in saved:
        for m, _a, _b in saved["confirm"]["arms"].values():
            print("  " + ", ".join(f"{k} {v:+g}" for k, v in sorted(m.items())))


def main():
    deck, opt = sys.argv[1], dict(a[2:].split("=", 1) for a in sys.argv[2:]
                                  if a.startswith("--") and "=" in a)
    # A second round starts from the list the first one left, on its own seeds
    # (a round's three blocks fill 700,000 from 2,000,000).
    again = int(opt.get("round", 1))
    path = f"{OUT}/{deck}{f'_{again}' if again > 1 else ''}.json"
    seeds = {k: v + (again - 1) * 10_000_000 for k, v in SEEDS.items()}
    saved = json.load(open(path)) if os.path.exists(path) else {}
    if "--report" in sys.argv:
        return report(deck, saved)
    jobs = int(sys.argv[sys.argv.index("-j") + 1]) if "-j" in sys.argv else 4
    n, n2, n3 = (int(opt.get(k, v)) for k, v in
                 (("pairs", 12000), ("n2", 3000), ("n3", 10000)))
    step = float(opt.get("step", 2))
    names = nonlands(listed(deck))
    os.makedirs(OUT, exist_ok=True)

    def save():
        json.dump(saved, open(path, "w"), indent=0)
    if saved.get("slopes", {}).get("n") != n:
        d = run(_slopes, (deck, step), seeds["slopes"], n, jobs)
        saved = {"slopes": {"n": n, "step": step, "rows":
                            slopes_of(d, names, seeds["slopes"])}}
        save()
    for stage, m in (("climb", n2), ("confirm", n3)):
        if stage in saved:
            continue
        if stage == "climb":
            arms = sets_of(saved["slopes"]["rows"])
        else:
            best = max(saved["climb"]["arms"], default=None,
                       key=lambda k: saved["climb"]["arms"][k][1][0])
            arms = {best: saved["climb"]["arms"][best][0]} if best else {}
        d = run(_arms, (deck, list(arms.values())), seeds[stage], m, jobs) \
            if arms else None
        saved[stage] = {"n": m, "arms": {
            k: (mv, stat(d[:, i, 0]), stat(d[:, i, 1]))
            for i, (k, mv) in enumerate(arms.items())}}
        save()
    report(deck, json.load(open(path)))


if __name__ == "__main__":
    main()

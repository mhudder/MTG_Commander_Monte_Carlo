#!/usr/bin/env python3
"""What life karlov's Aetherflux Reservoir should leave him (§0z410).

    python -m diagnostics.diag_reservoir_shot                 # 1, 10 ... 200
    python -m diagnostics.diag_reservoir_shot --floors=20 --seed0=7700000

"Pay 50 life: This artifact deals 50 damage to any target." `reservoir_floor` 1
is the pilot who fires at 51 whoever is left; 200 fires only to win, or when
Exquisite Blood pays it back. Every floor is paired with 1, game by game, on the
staged list. A game where the floor of 1 never fired is the same game under any
other, so only the rest are played again.
"""
import argparse
from multiprocessing import Pool

import numpy as np

from edhmc import pending
from edhmc.experiment import DEFAULT_CFG
from tools import swap_search as S

DECK, _LIST = "karlov", {}


def _init():
    _LIST["deck"], _LIST["commander"] = pending.build_pending(DECK)


def _play(seed, floor):
    cfg = dict(DEFAULT_CFG, turns=20, watch=frozenset(), snapshot_rounds=(10,),
               reservoir_floor=floor)
    try:
        return S.DECKS[DECK].sim(_LIST["deck"], _LIST["commander"], cfg, seed)
    except Exception as err:
        raise RuntimeError(f"seed {seed}, floor {floor}: {err!r}") from err


def _seed(args):
    seed, floors = args
    old = _play(seed, 1)
    if not old["reservoir_shots"]:
        return [S.won(old)] * (1 + len(floors)), False
    return [S.won(old)] + [S.won(_play(seed, f)) for f in floors], True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--floors", default="10,15,20,30,40,200")
    ap.add_argument("--n", type=int, default=15_000)
    ap.add_argument("--seed0", type=int, default=7_600_000)
    o = ap.parse_args()
    floors = [int(f) for f in o.floors.split(",")]
    with Pool(initializer=_init) as pool:
        out = pool.map(_seed, [(s, floors)
                               for s in range(o.seed0, o.seed0 + o.n)], 25)
    if len(out) != o.n:
        raise RuntimeError(f"{len(out)} of {o.n} seeds came back (§0z370)")
    got = np.array([rows for rows, _ in out])
    print(f"karlov, N={o.n:,}, seeds {o.seed0}..{o.seed0 + o.n - 1}. At a floor "
          f"of 1 the Reservoir fires in {np.mean([f for _, f in out]):.1%} of "
          f"games, and the list wins {got[:, 0, 0].mean():.4f} at T10, "
          f"{got[:, 0, 1].mean():.4f} at T20.")
    for i, f in enumerate(floors, 1):
        d = got[:, i] - got[:, 0]
        more = got[:, i, 1] - got[:, 1, 1]
        print(f"  leave {f:>3}   T10 {S.cell(d[:, 0])}  T20 {S.cell(d[:, 1])}"
              + (f"  over {floors[0]}: {S.cell(more)}" if i > 1 else ""))


if __name__ == "__main__":
    main()

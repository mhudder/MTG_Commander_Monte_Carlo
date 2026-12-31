#!/usr/bin/env python3
"""When karlov should cast Necropotence, and how far he should pay for it (§0z410).

    python -m diagnostics.diag_necro_cast                    # seeds 7900000 on
    python -m diagnostics.diag_necro_cast --seed0=7300000    # the search's own

Every arm is the staged list with Necropotence PLAYED another way, paired with
the list as it is (priority 4, 20 life kept). "never cast" is the control: a
card he cannot cast is one option fewer, so where it wins more, casting is the
mistake (§0z172). A game where it was never in hand or in play is the same game
under every arm, so only the rest are played again.
"""
import argparse
import dataclasses
from multiprocessing import Pool

import numpy as np

from edhmc import karlov as K, pending
from edhmc.experiment import DEFAULT_CFG
from tools import swap_search as S

DECK, NAME = "karlov", "Necropotence"
OLD = {"necro_life_floor": 10}
# {arm: (what changes on the card, the knobs, may he cast it now?)}
ARMS = {
    "never cast": ({"cost": {"B": 30}}, {}, None),
    "cast it, never pay life": ({}, {"necro_life_floor": 10**6,
                                     "necro_tower_target": 0}, None),
    "as it was: priority 8, 10 life": ({"priority": 8.0}, OLD, None),
    "priority 8": ({"priority": 8.0}, {}, None),
    "priority 2": ({"priority": 2.0}, {}, None),
    "10 life": ({}, OLD, None),
    "30 life": ({}, {"necro_life_floor": 30}, None),
    "at most 4 other cards in hand": (
        {}, {}, lambda g: len(g.hand) <= 5),
}
_W, _MAIN, _STEP = {"seen": False, "may": None}, K.main_phase, K.necropotence_step


def _held(g) -> list:
    return [c for c in g.hand if c.name == NAME]


def _main(g, *args, **kw):
    kept = _held(g) if _W["may"] and not _W["may"](g) else []
    _W["seen"] |= bool(_held(g))
    for c in kept:
        g.hand.remove(c)
    out = _MAIN(g, *args, **kw)
    g.hand.extend(kept)
    return out


def _step(g):
    _W["seen"] |= g.has(NAME) or bool(_held(g))
    _STEP(g)


def _init():
    K.main_phase, K.necropotence_step = _main, _step
    _W["deck"], _W["commander"] = pending.build_pending(DECK)


def _play(seed, arm=None):
    card, knobs, _W["may"] = ARMS[arm] if arm else ({}, {}, None)
    deck = list(_W["deck"])
    if card:
        i = next(i for i, c in enumerate(deck) if c.name == NAME)
        deck[i] = dataclasses.replace(deck[i], **card)
    cfg = dict(DEFAULT_CFG, turns=20, watch=frozenset(), snapshot_rounds=(10,),
               **knobs)
    try:
        return S.DECKS[DECK].sim(deck, _W["commander"], cfg, seed)
    except Exception as err:
        raise RuntimeError(f"seed {seed}, {arm}: {err!r}") from err


def _seed(seed):
    _W["seen"] = False
    out = _play(seed)
    base, seen = S.won(out), _W["seen"]
    return ([base] + [S.won(_play(seed, a)) if seen else base for a in ARMS],
            seen, out["necro_cards"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=15_000)
    ap.add_argument("--seed0", type=int, default=7_900_000)
    o = ap.parse_args()
    with Pool(initializer=_init) as pool:
        out = pool.map(_seed, range(o.seed0, o.seed0 + o.n), 25)
    if len(out) != o.n:
        raise RuntimeError(f"{len(out)} of {o.n} seeds came back (§0z370)")
    got = np.array([rows for rows, _, _ in out])
    base = got[:, 0]
    print(S.stamp(DECK))
    print(f"N={o.n:,}, seeds {o.seed0}..{o.seed0 + o.n - 1}. The list wins "
          f"{base[:, 0].mean():.4f} at T10, {base[:, 1].mean():.4f} at T20. "
          f"{NAME} is in hand or in play in {np.mean([s for _, s, _ in out]):.1%}"
          f" of games and buys cards in {np.mean([c > 0 for *_, c in out]):.1%}.")

    print("\nPlayed another way, against the list as it is:")
    for i, arm in enumerate(ARMS, 1):
        d = got[:, i] - base
        print(f"  {arm:<32} T10 {S.cell(d[:, 0])}  T20 {S.cell(d[:, 1])}")


if __name__ == "__main__":
    main()

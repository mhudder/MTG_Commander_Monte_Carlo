#!/usr/bin/env python3
"""When karlov should cast Necropotence, and what a swap for it is then worth (§0z410).

    python -m diagnostics.diag_necro_cast                    # the search's confirm seeds
    python -m diagnostics.diag_necro_cast --seed0=7840000 --n=9000 --no-swaps

Every arm is the staged list with Necropotence PLAYED another way, paired with
the list as it is. "never cast" is the control: a card he cannot cast is one
option fewer, so where it wins more, casting is the mistake (§0z172). A game
where it was never in hand or in play is the same game under every arm, so only
the rest are played again. The swaps are the search's finalists, read back from
its confirm stage, or played if that is not on disk; and Dr. Beverly Crusher, the
swap that stood on the engine before this one.
"""
import argparse
import dataclasses
from multiprocessing import Pool

import numpy as np

from edhmc import karlov as K, pending
from edhmc.experiment import DEFAULT_CFG
from tools import swap_search as S

DECK, NAME = "karlov", "Necropotence"
# In the search's order, which is part of its stage's key.
ADDS = ("Guide of Souls", "Enlightened Confidant", "Soulmender",
        "Daxos, Blessed by the Sun")
EARLIER = ("Dr. Beverly Crusher",)
FLOOR = {"necro_life_floor": 20}
# {arm: (what changes on the card, the knobs, may he cast it now?)}
ARMS = {
    "never cast": ({"cost": {"B": 30}}, {}, None),
    "cast it, never pay life": ({}, {"necro_life_floor": 10**6,
                                     "necro_tower_target": 0}, None),
    "life floor 20, not 10": ({}, FLOOR, None),
    "priority 4, not 8": ({"priority": 4.0}, {}, None),
    "priority 4, floor 20": ({"priority": 4.0}, FLOOR, None),
    "4 other cards at most, 40 life": (
        {}, {}, lambda g: len(g.hand) <= 5 and g.your_life >= 40),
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
    ap.add_argument("--seed0", type=int, default=S.block("confirm"))
    ap.add_argument("--no-swaps", action="store_true")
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

    def line(name, d):
        print(f"  {name:<44} T10 {S.cell(d[:, 0])}  T20 {S.cell(d[:, 1])}")

    print("\nPlayed another way, against the list as it is:")
    for i, arm in enumerate(ARMS, 1):
        line(arm, got[:, i] - base)
    if o.no_swaps:
        return
    best = got[:, 1 + list(ARMS).index("priority 4, floor 20")]
    print("\nThe search's swaps, against the list as it is, and against "
          "priority 4, floor 20:")
    for adds in (ADDS, EARLIER):
        swaps = [S.Swap(NAME, a) for a in adds]
        rows = S.play(DECK, swaps, S.common(swaps, o.n, o.seed0), label="swaps")
        if not np.array_equal(rows.base, base):
            raise RuntimeError("the swaps' untouched list is not this one "
                               "(§0z35)")
        for swap, r in zip(swaps, rows.rows):
            line(str(swap), r - base)
            line("    and against the better pilot", r - best)


if __name__ == "__main__":
    main()

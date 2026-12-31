#!/usr/bin/env python3
"""Is a card a bad card, or a badly played one? (§0z410)

    python -m diagnostics.diag_card_play --card="Swiftfoot Boots"
    python -m diagnostics.diag_card_play --card=Necropotence --seed0=7900000

What to run on the cut a swap search's winners share. Every arm is karlov's
staged list with the card PLAYED another way, paired with the list as it is.
"never cast" is the control: a card he cannot cast is one option fewer, so where
it wins more, casting it is the mistake (§0z172). Level with it, the card itself
is worth no more than a dead one. A game that ends with the card still in the
library is the same game under every arm, so only the rest are played again.
"""
import argparse
import dataclasses
from multiprocessing import Pool

import numpy as np

from edhmc import attach as AT, karlov as K, pending
from edhmc.experiment import DEFAULT_CFG
from tools import swap_search as S

DECK = "karlov"


class Arm:
    """What changes on the card, the knobs, whether he may cast it now, and
    names to replace: {(module, name): value}."""

    def __init__(self, card=None, knobs=None, may=None, patch=None):
        self.card, self.knobs = card or {}, knobs or {}
        self.may, self.patch = may, patch or {}


def _boots(wearer=None, **gear):
    """The Boots printed another way, or worn by whom `wearer(g)` says."""
    out = {(AT, "GEAR"): dict(AT.GEAR, **{"Swiftfoot Boots": dataclasses.replace(
        AT.GEAR["Swiftfoot Boots"], **gear)})}
    if wearer:
        def wear(g, before_combat=False):
            on = wearer(g)
            if on is not None:
                AT.equip(g, "Swiftfoot Boots", on)
        out[(AT, "wear_step")] = wear
    return out


def _not_him(g):
    """The creature the table fears most after Karlov, or he if he is alone."""
    return max((p for p in g.board if AT.OPP.is_creature_now(g, p)),
               key=lambda p: (p.card is not g.commander, p.card.threat),
               default=None)


def arms_for(name, priority) -> dict:
    arms = {"never cast": Arm({"cost": {"B": 30}})}
    for d in (-4, -2, 2):
        at = max(0.1, priority + d)
        arms[f"priority {at:g}, not {priority:g}"] = Arm({"priority": at})
    return arms | {
        "Necropotence": {
            "never pay life": Arm(knobs={"necro_life_floor": 10**6,
                                         "necro_tower_target": 0}),
            "as it was: priority 8, 10 life": Arm(
                {"priority": 8.0}, {"necro_life_floor": 10}),
            "10 life": Arm(knobs={"necro_life_floor": 10}),
            "30 life": Arm(knobs={"necro_life_floor": 30}),
        },
        "Swiftfoot Boots": {
            "never equipped": Arm(patch=_boots(lambda g: None)),
            "equip costs nothing": Arm(patch=_boots(cost={})),
            "not on Karlov, on the next best": Arm(patch=_boots(_not_him)),
        },
    }.get(name, {})


_W, _MAIN = {"may": None}, K.main_phase


def _main(g, *args, **kw):
    _W["game"] = g
    kept = [c for c in g.hand if c.name == _W["name"]
            ] if _W["may"] and not _W["may"](g) else []
    for c in kept:
        g.hand.remove(c)
    out = _MAIN(g, *args, **kw)
    g.hand.extend(kept)
    return out


def _init(name):
    K.main_phase = _main
    _W["name"] = name
    _W["deck"], _W["commander"] = pending.build_pending(DECK)
    _W["at"] = [c.name for c in _W["deck"]].index(name)
    _W["arms"] = arms_for(name, _W["deck"][_W["at"]].priority)


def _play(seed, arm=None):
    a = _W["arms"][arm] if arm else Arm()
    deck, _W["may"] = list(_W["deck"]), a.may
    if a.card:
        deck[_W["at"]] = dataclasses.replace(deck[_W["at"]], **a.card)
    cfg = dict(DEFAULT_CFG, turns=20, watch=frozenset(), snapshot_rounds=(10,),
               **a.knobs)
    was = {at: getattr(*at) for at in a.patch}
    try:
        for (module, name), new in a.patch.items():
            setattr(module, name, new)
        return S.DECKS[DECK].sim(deck, _W["commander"], cfg, seed)
    except Exception as err:
        raise RuntimeError(f"seed {seed}, {arm}: {err!r}") from err
    finally:
        for (module, name), old in was.items():
            setattr(module, name, old)


def _seed(seed):
    out = _play(seed)
    base = S.won(out)
    seen = all(c.name != _W["name"] for c in _W["game"].library)
    return ([base] + [S.won(_play(seed, a)) if seen else base
                      for a in _W["arms"]], seen)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--card", required=True)
    ap.add_argument("--n", type=int, default=15_000)
    ap.add_argument("--seed0", type=int, default=8_700_000)
    o = ap.parse_args()
    deck, _ = pending.build_pending(DECK)
    card = next(c for c in deck if c.name == o.card)
    with Pool(None, _init, (o.card,)) as pool:
        out = pool.map(_seed, range(o.seed0, o.seed0 + o.n), 25)
    if len(out) != o.n:
        raise RuntimeError(f"{len(out)} of {o.n} seeds came back (§0z370)")
    got = np.array([rows for rows, _ in out])
    base = got[:, 0]
    print(S.stamp(DECK))
    print(f"{o.card}, N={o.n:,}, seeds {o.seed0}..{o.seed0 + o.n - 1}. The "
          f"list wins {base[:, 0].mean():.4f} at T10, {base[:, 1].mean():.4f} "
          f"at T20, and sees the card in {np.mean([s for _, s in out]):.1%} of "
          f"games.")
    print("\nPlayed another way, against the list as it is:")
    for i, arm in enumerate(arms_for(o.card, card.priority), 1):
        d = got[:, i] - base
        print(f"  {arm:<32} T10 {S.cell(d[:, 0])}  T20 {S.cell(d[:, 1])}"
              + ("" if np.any(d) else "  it changed no winner"))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""What a search looks for first, and the tuner's arithmetic (§0z391).

    python -m tests.test_fetch
    python -m tests.test_fetch --mutate

CASES
  F1 no list: the search's own rule
  F2 a deck's list: its first name that is there, not the rule's pick
  F3 a list by stage: early to its last turn, then late, then the rule
  F4 karlov, Exquisite Blood in hand: the missing half of the loop comes
     before the list (`want_tier`), and `fetch_force` before that
  F5 `ok`: the list's first name is passed over when the search may not
     find it, with a list and without
  F6 Green Sun's Zenith (azusa): the list's affordable creature, not the
     priority's; one the mana does not reach is passed over
  F7 Ranger of Eos (karlov): the list's one-drop first, the rule's second
  F8 each search that is called by name exists in an engine, and every
     `FETCH` names only those and cards of its deck
  T1 `tune.moved` moves the named card alone, never under 0.1, and leaves
     the list it was given alone
  T2 `tune.slopes_of` finds a planted slope and no other
  T3 `tune.sets_of`: the sets by bar and by step, in the slopes' direction

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  fetch_order says nothing                       -> F2, F3, F4, F5, F6, F7
  fetch_order ignores the turn                   -> F3
  want_tier does not come first                  -> F4
  tune.signs all +1                              -> T2
"""
import ast
import sys

import numpy as np

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.karlov as K
from edhmc.experiment import DEFAULT_CFG
from edhmc.registry import DECKS
from tests import _pod as P
from tools import tune as T

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
A_LIST, K_LIST = DECKS["azusa"].build(), DECKS["karlov"].build()


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


class G:
    """What `fetch_pick` reads of a game."""
    FETCH: dict = {}

    def __init__(self, turn=5, tier=(), **cfg):
        self.turn, self.cfg, self.tier = turn, cfg, tier

    def want_tier(self, card):
        return 2 * (card.name in self.tier)


def run_cases():
    PASS.clear()
    FAIL.clear()
    k, a = P.known("karlov"), P.known("azusa")
    ring, bond, blood = sorted((k[n] for n in (
        "Exquisite Blood", "Suture Priest", "Path to Exile")),
        key=lambda c: c.priority)
    pool = [bond, blood, ring]         # the worst is last, the best second

    def best(p):
        return max(p, key=lambda c: c.priority)

    def name(g, ok=None):
        c = EN.fetch_pick(g, "s", pool, best, ok)
        return c and c.name
    rule = best(pool).name
    ring_first = {"s": ((99, ("Not here", ring.name)),)}
    check("F1 no list: the rule's pick", name(G()), rule)
    check("F2 a list: its first name that is there",
          name(G(fetch_lists=ring_first)), ring.name)
    stages = {"s": ((4, (ring.name,)), (7, (bond.name,)))}
    check("F3 by stage: early, late, then the rule",
          [name(G(turn=t, fetch_lists=stages)) for t in (4, 5, 8)],
          [ring.name, bond.name, rule])
    check("F4 the missing half of a loop before the list, a force before it",
          (name(G(tier=(bond.name,), fetch_lists=ring_first)),
           name(G(tier=(bond.name,), fetch_lists=ring_first,
                  fetch_force=("s", ring.name)))),
          (rule, ring.name))

    def not_ring(c):
        return c is not ring
    two = {"s": ((99, (ring.name, bond.name)),)}
    check("F5 what the search may find",
          (name(G(fetch_lists=two), not_ring), name(G(), not_ring),
           name(G(fetch_lists=two), lambda c: False)),
          (bond.name, rule, None))

    def azusa(lands, **cfg):
        g = AZ.AzusaGame(*A_LIST, dict(DEFAULT_CFG, turns=20, **cfg), 7)
        g.turn = 6
        g.library = [a[n] for n in ("Oracle of Mul Daya", "Ramunap Excavator",
                                    "Craterhoof Behemoth")]
        g.board = EN.Board()
        for _ in range(lands):
            g.make_permanent(a["Forest"], sick=False)
        got = EN.x_plan(g, a["Green Sun's Zenith"], g.available_mana())
        return got and got[0].name
    own = azusa(5)
    other = ({"Oracle of Mul Daya", "Ramunap Excavator"} - {own}).pop()
    want = {"zenith": ((99, ("Craterhoof Behemoth", other)),)}
    check("F6 Zenith: the list's, if the mana reaches it",
          azusa(5, fetch_lists=want), other)

    g = K.KarlovGame(*K_LIST, dict(DEFAULT_CFG, turns=20), 7)
    g.turn = 6
    ones = [c for c in k.values() if c.is_creature and c.mv <= 1][:4]
    g.library = list(ones)
    rule2 = [c.name for c in K.ranger_of_eos_pick(g)]
    last = min(ones, key=lambda c: (c.priority, c.name)).name
    g.cfg["fetch_lists"] = {"ranger_of_eos": ((99, (last,)),)}
    check("F7 Ranger of Eos: the list's first, the rule's second",
          [c.name for c in K.ranger_of_eos_pick(g)],
          [last, rule2[0]] if last != rule2[0] else rule2)

    bad = []
    called = set(EN.X_SEARCH.values()) | {"bellower"}     # a default's name
    for m in ("engine", "karlov", "lorehold", "tivit", "azusa", "house"):
        with open(f"edhmc/{m}.py", encoding="utf-8") as f:
            for n in ast.walk(ast.parse(f.read())):
                if isinstance(n, ast.Call) and getattr(
                        n.func, "attr", getattr(n.func, "id", "")) in (
                        "fetch_pick", "_tutor", "tutor_take"):
                    called |= {x.value for x in n.args
                               if isinstance(x, ast.Constant)}
    for deck, spec in DECKS.items():
        cls = next(v for v in vars(spec.engine_module).values()
                   if isinstance(v, type) and issubclass(v, EN.BaseGame)
                   and v.__module__ == spec.engine_module.__name__)
        here = set(P.known(deck))
        for source, stages_ in cls.FETCH.items():
            if source not in called:
                bad.append((deck, source))
            bad += [(deck, source, n) for _t, names in stages_
                    for n in names if n not in here]
    check("F8 every list names a search and cards of its deck",
          (bad, {"enlightened_tutor", "ranger_of_eos", "demonic_tutor",
                 "zenith", "bellower", "puzzlebox"} <= called), ([], True))

    before = ring.priority
    out = T.moved([ring, bond], {ring.name: -500.0})
    check("T1 moved: the named card alone, floored, the list untouched",
          (out[0].priority, out[1] is bond, ring.priority == before),
          (0.1, True, True))
    names, n = ["a", "b", "c"], 4000
    z = np.array([T.signs(7 + i, 3) for i in range(n)])
    noise = np.random.default_rng(1).normal(0, .1, (n, 2))
    d = noise + .05 * np.where(T.signs is REAL_SIGNS, z[:, [1]],
                               np.array([REAL_SIGNS(7 + i, 3)
                                         for i in range(n)])[:, [1]])
    rows = T.slopes_of(d, names, 7)
    check("T2 slopes_of finds the planted slope, on b alone",
          [abs(r[1] - want_) < .01 for r, want_ in zip(rows, (0, .05, 0))],
          [True] * 3)
    sets = T.sets_of([("a", .04, .01, 0, 0), ("b", -.022, .01, 0, 0),
                      ("c", .01, .01, 0, 0)])
    check("T3 sets_of: by bar and step, in the slopes' direction",
          list(sets.values()),
          [{"a": 1.}, {"a": 2.}, {"a": 1., "b": -1.}, {"a": 2., "b": -2.}])
    return set(FAIL)


REAL_SIGNS = T.signs


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    real = EN.fetch_order

    def no_turn(g, source):
        t, g.turn = g.turn, 0
        try:
            return real(g, source)
        finally:
            g.turn = t
    muts = [
        ("fetch_order says nothing", {"F2", "F3", "F4", "F5", "F6", "F7"},
         lambda: setattr(EN, "fetch_order", lambda g, s: ())),
        ("fetch_order ignores the turn", {"F3"},
         lambda: setattr(EN, "fetch_order", no_turn)),
        ("want_tier does not come first", {"F4"},
         lambda: setattr(G, "want_tier", lambda self, card: 0)),
        ("tune.signs all +1", {"T2"},
         lambda: setattr(T, "signs", lambda s, k: np.ones(k, int))),
    ]
    bad, tier = 0, G.want_tier
    for label, want, patch in muts:
        patch()
        try:
            got = run_cases()
        finally:
            EN.fetch_order, G.want_tier, T.signs = real, tier, REAL_SIGNS
        ok = got == want
        bad += not ok
        print(f"{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

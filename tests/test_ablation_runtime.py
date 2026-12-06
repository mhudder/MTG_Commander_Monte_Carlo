#!/usr/bin/env python3
"""The ablation's runtime, cut without changing a game (§0z307).

    python -m tests.test_ablation_runtime
    python -m tests.test_ablation_runtime --mutate   # 4 mutations, exact sets

Four changes, each a speed change ONLY if its answer is the one it replaced.
The full-output comparison in §0z307 (800 seeds, ten decks, every output key
against a worktree at the parent commit) is the evidence that no game moved;
this pins the pieces that could drift afterwards.

CASES
  A  `opponents.same_attack_facts`: inside the scope `attack_facts` returns
     the facts it returns outside it, with the caller's `k`; a second ask of
     the same (attacker, defender) is not read again; a scope opened INSIDE
     another reads afresh (the attacker's power changed between them shows);
     on exit the memo is gone and a read outside is not memoised
  B  `azusa.UTILITY_LANDS` holds every land `utility_land_step` acts on:
     every key of `SAC_DESTROY_LANDS` and every name the step compares
     `name ==` to, read from the method's own source -- a land added to the
     step and not to the set would be skipped silently (§0q)
  C  the two narrowed library scans keep their pools: `Card.is_enchantment`
     is `"Enchantment" in types` for every card of every deck, and every
     card named as a basic (`engine.BASIC_NAMES`) is a land, which is what
     lets `land_tax` test `is_land` first
  D  `ablation.longest_first`: a permutation of `todo`, ordered by
     `games_to_play` from most to fewest, ties in deck order; `todo` as it
     is without read masks; and `games_to_play` counts the games
     `skip_plan` plays (the rule `skipping_columns` plays them by)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a nested `same_attack_facts` reuses the outer scope's memo      -> A
  `UTILITY_LANDS` loses "Buried Ruin"                             -> B
  `Card.is_enchantment` is always False                           -> C
  `longest_first` puts the fewest games first                     -> D

UNMUTATED (§0z15): `utility_land_step`'s early return when no utility land is
on the battlefield, which leaves nothing to break that B does not pin.
"""
import ast
import inspect
import sys
import textwrap

import numpy as np

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.karlov as KV
import edhmc.opponents as OPP
import tools.ablation as AB
from edhmc.decks import karlov_v2 as KM
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game():
    deck, cmd = KM.build()
    g = KV.KarlovGame(list(deck), cmd, dict(DEFAULT_CFG), 1)
    g.board = EN.Board()
    g.turn = 5
    p = EN.Permanent(card=EN.Card(name="Bear", types=frozenset({"Creature"}),
                                  power=2, toughness=2), sick=False)
    g.board.append(p)
    return g, p


def case_a():
    g, p = game()
    opp = g.opponents[0]
    calls = [0]
    real = g.power_of

    def counted(perm):
        calls[0] += 1
        return real(perm)

    g.power_of = counted
    outside = OPP.attack_facts(g, p, 3, opp)
    with OPP.same_attack_facts():
        inside = OPP.attack_facts(g, p, 7, opp)
        n0 = calls[0]
        again = OPP.attack_facts(g, p, 2, opp)
        reread = calls[0] - n0
        p.counters += 1                    # the board moves between scopes
        with OPP.same_attack_facts():
            nested = OPP.attack_facts(g, p, 0, opp).power
        p.counters -= 1
    left = len(OPP._ATK_MEMO)
    check("A same facts inside the scope, the caller's k, read once, a "
          "nested scope afresh, nothing left after",
          (inside == outside._replace(k=7), again.k, again[1:] == inside[1:],
           reread, nested, left),
          (True, 2, True, 0, outside.power + 1, 0))


def case_b():
    src = textwrap.dedent(inspect.getsource(AZ.AzusaGame.utility_land_step))
    named = set()
    for node in ast.walk(ast.parse(src)):
        if (isinstance(node, ast.Compare) and isinstance(node.left, ast.Name)
                and node.left.id == "name"):
            for op, rhs in zip(node.ops, node.comparators):
                if isinstance(op, ast.Eq) and isinstance(rhs, ast.Constant):
                    named.add(rhs.value)
    acts = named | set(AZ.SAC_DESTROY_LANDS)
    check("B UTILITY_LANDS holds every land the step acts on",
          (sorted(acts - AZ.UTILITY_LANDS), len(named) >= 3), ([], True))


def case_c():
    wrong_ench, nonland_basic = [], []
    for d in DECKS:
        deck, _ = build_pending(d)
        for c in deck:
            if c.is_enchantment != ("Enchantment" in c.types):
                wrong_ench.append((d, c.name))
            if c.name in EN.BASIC_NAMES and not c.is_land:
                nonland_basic.append((d, c.name))
    probe = EN.Card(name="Probe", types=frozenset({"Enchantment"}))
    check("C is_enchantment is the type line's; every basic is a land",
          (wrong_ench[:3], nonland_basic[:3], probe.is_enchantment),
          ([], [], True))


def case_d():
    run = AB.Run("karlov", 40, (10, 20), audit=4)
    deck, _ = build_pending("karlov")
    rng = np.random.default_rng(307)
    reads = rng.integers(0, 1 << 40, size=(40, len(deck)), dtype=np.int64)
    reads[:, ::3] = 0                      # some cards read in no game
    todo = [c.name for c in deck if not c.is_land]
    order = AB.longest_first(run, todo, reads)
    cost = [AB.games_to_play(run, deck, reads, n) for n in order]
    pos = {n: i for i, n in enumerate(todo)}
    ties_in_deck_order = all(
        pos[a] < pos[b] for a, b, ca, cb in zip(order, order[1:], cost, cost[1:])
        if ca == cb)
    name = todo[0]
    play, audit = AB.skip_plan(run, deck, AB.blanked(run, deck, name), name,
                               reads)
    check("D longest first: a permutation, most games first, ties in deck "
          "order; as is without reads; the count is skip_plan's",
          (sorted(order) == sorted(todo), cost == sorted(cost, reverse=True),
           ties_in_deck_order, len(set(cost)) > 1,
           AB.longest_first(run, todo, None) == todo,
           AB.games_to_play(run, deck, reads, name) == len(play) + len(audit)),
          (True, True, True, True, True, True))


def run_cases():
    PASS.clear()
    FAIL.clear()
    case_a()
    case_b()
    case_c()
    case_d()
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The ablation's runtime, cut without changing a game "
              "(§0z307)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_scope = OPP.same_attack_facts

    from contextlib import contextmanager

    @contextmanager
    def reuses_outer():
        if OPP._ATK_MEMO:
            yield
            return
        with real_scope():
            yield

    real_first = AB.longest_first

    def fewest_first(run, todo, reads):
        return list(reversed(real_first(run, todo, reads)))

    muts = {
        "a nested `same_attack_facts` reuses the outer memo":
            ({"A"}, OPP, "same_attack_facts", reuses_outer),
        "`UTILITY_LANDS` loses Buried Ruin":
            ({"B"}, AZ, "UTILITY_LANDS",
             AZ.UTILITY_LANDS - {"Buried Ruin"}),
        "`Card.is_enchantment` is always False":
            ({"C"}, EN.Card, "is_enchantment", property(lambda self: False)),
        "`longest_first` puts the fewest games first":
            ({"D"}, AB, "longest_first", fewest_first),
    }
    bad = 0
    for label, (want, owner, name, value) in muts.items():
        print(f"-- {label}")
        orig = owner.__dict__[name] if isinstance(owner, type) \
            else getattr(owner, name)
        setattr(owner, name, value)
        try:
            broke = run_cases()
        finally:
            setattr(owner, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

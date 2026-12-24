#!/usr/bin/env python3
"""The combat and board shortcuts give the full rule's answer (§0z376).

    python -m tests.test_combat_shortcuts
    python -m tests.test_combat_shortcuts --mutate   # 4 mutations, exact sets

A defender asks "does this blocker kill that attacker, and does it die?" of
every pair, and every reader of an opponent's board asks what moves its
creatures. Each has a short answer for the common case beside the rule that
covers every case. Two copies of one rule drift (§0u), so each is held here.

CASES
  A  `opponents._one_kills(a, b)` is `_kills(a, [b])` over 60,000 random
     pairs: power, toughness (0 and less too), first and double strike,
     deathtouch, indestructible, protection
  B  `opponents._blocker_dies(a, b)` is `_blockers_killed(a, [b])`, the same
     pairs
  C  `pod_permanents.body_shift` is the sum of its parts (the game's shift,
     anthems, lords, `pod_statics.rules`) at every call of 6 real games, and
     both answers came up: a board that moves nothing, and one that does
  D  `pod_colours.fits` counts the sources of each colour, over 20,000 random
     pools

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a blocker's first strike is ignored in `_one_kills`   -> A
  double strike is ignored in `_blocker_dies`           -> B
  `body_shift` always takes the short way               -> C
  one source is enough for `fits`                       -> D

UNMUTATED (§0z15): none.
"""
import random
import sys

import edhmc.opponents as OPP
import edhmc.pod_colours as CO
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
import edhmc.pod_statics as SX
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


def pairs(n=60_000):
    r = random.Random(376)

    def some():
        return frozenset(r.sample("ab", r.randint(0, 1)))
    for _ in range(n):
        ds = r.random() < .3
        a = OPP._Atk(k=0, perm=None, power=r.randint(0, 5),
                     tough=r.randint(-1, 5), fly=False, menace=False,
                     trample=False, dt=r.random() < .3,
                     fs=ds or r.random() < .3, ds=ds, hardy=r.random() < .2,
                     value=1, must=False, quality=some())
        yield a, OPP._Blk(object(), r.randint(0, 5), r.randint(-1, 5), False,
                          False, 1, fs=r.random() < .4, hardy=r.random() < .2,
                          dt=r.random() < .3, guard=some())


def whole_shift(g, o, extra=None):
    """`body_shift` with no short way."""
    dp, dt = OPP.pod_pt_shift(g)[:2]
    for p in o.perms:
        if p.role == "anthem":
            dp, dt = dp + p.a, dt + p.b
    if o.deck is not None and PD.text_on(g, "creature"):
        for b in o.bodies:
            for e in b.card.effects.get("static", ()) if b.card else ():
                if e[0] == "anthem":
                    dp, dt = dp + e[1], dt + e[2]
    return SX.Shift(dp, dt, SX.rules(o, g, extra))


def shifts() -> list:
    """[calls that disagreed, saw one that moves nothing, saw one that
    does]"""
    real, seen = PP.body_shift, [0, False, False]

    def both(g, o, extra=None):
        got = real(g, o, extra)
        seen[0] += got != whole_shift(g, o, extra)
        seen[2 if got != OPP.NO_SHIFT else 1] = True
        return got
    PP.body_shift = both
    try:
        deck, cmd = build_pending("tivit")
        for seed in range(6):
            DECKS["tivit"].sim(deck, cmd, dict(DEFAULT_CFG, turns=12), seed)
    finally:
        PP.body_shift = real
    return seen


def run_cases() -> set:
    PASS.clear()
    FAIL.clear()
    both = list(pairs())
    check("A one blocker against one attacker: does it kill it", sum(
        OPP._one_kills(a, b) != OPP._kills(a, [b]) for a, b in both), 0)
    check("B and does it die", sum(
        OPP._blocker_dies(a, b) != bool(OPP._blockers_killed(a, [b]))
        for a, b in both), 0)
    check("C what moves an opponent's creatures", shifts(), [0, True, True])
    r, bad = random.Random(376), 0
    for _ in range(20_000):
        pool = [r.randint(1, 31) for _ in range(r.randint(0, 6))]
        needs = [(1 << r.randint(0, 4), r.randint(1, 3))
                 for _ in range(r.randint(0, 2))]
        bad += CO.fits(pool, needs) != all(
            sum(bool(m & s) for m in pool) >= n for s, n in needs)
    check("D sources of each colour", bad, 0)
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Combat and board shortcuts\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    kills, dies = OPP._one_kills, OPP._blocker_dies
    muts = [
        ("a blocker's first strike is ignored in _one_kills", {"A"}, OPP,
         "_one_kills", lambda a, b: kills(a, b._replace(fs=False))),
        ("double strike is ignored in _blocker_dies", {"B"}, OPP,
         "_blocker_dies", lambda a, b: dies(a._replace(ds=False), b)),
        ("body_shift always takes the short way", {"C"}, PP, "body_shift",
         lambda g, o, extra=None: SX.Shift(*OPP.pod_pt_shift(g)[:2], ())),
        ("one source is enough for fits", {"D"}, CO, "fits",
         lambda pool, needs: all(any(m & s for m in pool)
                                 for s, _n in needs))]
    bad = 0
    for label, want, mod, name, fn in muts:
        print(f"-- {label}")
        real = getattr(mod, name)
        setattr(mod, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(mod, name, real)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""The pod's creatures are real cards at real prices (§0z342).

    python -m tests.test_real_bodies
    python -m tests.test_real_bodies --mutate    # 8 mutations, exact sets

Each body, each creature route piece and each commander is a played card
whole (`decks/_pod_bodies.py`), drawn as often as decks play it, and an
opponent casts the dearest creature in hand that its mana pays for
(`opponents.curve_body`), each at its own mana value.

CASES
  A  every body is a row of the census, the same for a seed; with
     `pod_real_bodies` off the pool is the rolled one (toughness 1..6,
     mana value 1..4)
  B  as often as decks play it: over 14,400 bodies the mean mana value,
     power and toughness are within 0.06 of the census's by decks, and the
     shares that fly or reach, tap for mana and stay home within 0.012
  C  on curve: with 3 mana and [5, 2, 3, 1] in the pool it casts the 3; the
     5 and the 2 are still to come; with [5, 4, 6, 1] nothing, the 1 being
     past its hand of three
  D  5 mana, two due, [4, 6, 1]: the 4 and the 1 are cast and paid for
  E  1 mana and [6, 6, 6]: nothing enters, the body is owed, the mana kept;
     NEIGHBOUR: with the switch off a 4-mana body is charged the 1 (§0z264)
  F  a creature route piece is a census card's toughness and mana value;
     every other piece is what it was with the switch off
  G  commanders come as often as they lead decks: the 40 rows that lead
     most, 43% of the decks and 13% of the rows, are within 0.04 of 43%
  H  the pilot's forecast of a later round: 1 source buys 1/3.6 of a body,
     and with 40 the growth rate is the limit
  I  the census's reader: a mana creature taps for mana and stays home; a
     3/3 with a reminder-text {T} does neither; a defender stays home; a *
     is not read
  J  no body is lost or doubled when they change places

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every row equally likely                      -> B, G
  the next body in order, never the best fit    -> C, D
  a hand of the whole pool                      -> C, E
  a body costs nothing                          -> D, E
  the pieces stay rolled                        -> F
  the forecast ignores mana                     -> H
  a swap copies instead of exchanging           -> C, J
  the reader does not strip reminder text       -> I
The two E's were missed when this was written: C first claimed the hand of
three with a pool that could not show it, and E pins a price and a body the
whole pool would find. A: the plain run; test_pod_bodies pins its old pool.
"""
import random
import re
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.rendmaw as RM_
from edhmc.decks import _pod_bodies as PB
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tools import pod_body_census as CENSUS

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def pod(seed, **cfg):
    deck, cmd = RM.build()
    return RM_.Game(list(deck), cmd, dict(DEFAULT_CFG, **cfg),
                    random.Random(1), seed_for_pod=seed)


def body(mv, p=2, t=2):
    return OPP.PodBody(t, mv, False, p, False, False, False)


def game(mvs, mana, due, **cfg):
    """One opponent, `mvs` next in its pool, `mana` left, `due` new bodies,
    three cards to choose from (the default was 3 until §0z344)."""
    g = pod(1, **dict(dict(pod_body_hand=3), **cfg))
    g.board, g.turn = EN.Board(), 6
    o = g.opponents[0]
    o.commander = None
    pool = o.body_pool
    for i, mv in enumerate(mvs):
        pool[i]
        pool._drawn[i] = body(mv)
    o.bodies, o.body_tapped, o.next_body, o.body_debt = [], [], 0, 0
    o.creatures, o.mana_left = float(due), float(mana)
    return g, o


def key(b):
    return (b.mv, b.power, b.toughness, b.reach, b.black, b.mana, b.utility)


def near(got, want, tol):
    return abs(got - want) <= tol


def by_decks(rows, fact):
    return sum(n * fact(r) for n, r in rows) / sum(n for n, _r in rows)


def run_cases():
    PASS.clear()
    FAIL.clear()
    OPP._REAL_ROWS.clear()
    OPP._REAL_LEADERS.clear()

    known = {(r[0], r[1], r[2], r[3] or r[4], r[5], r[7], r[8])
             for _n, r in PB.BODIES}
    pods = [pod(s) for s in range(50)]
    bodies = [b for g in pods for o in g.opponents for b in o.body_pool]
    again = [b for o in pod(7).opponents for b in o.body_pool]
    old = [b for s in range(20)
           for o in pod(s, pod_real_bodies=False).opponents
           for b in o.body_pool]
    check("A every body a census row, the same per seed; off, rolled",
          (all(key(b) in known for b in bodies),
           again == [b for o in pods[7].opponents for b in o.body_pool],
           {b.toughness for b in old}, {b.mv for b in old}),
          (True, True, set(range(1, 7)), set(range(1, 5))))

    n = len(bodies)
    facts = [(lambda r: r[0], lambda b: b.mv, 0.06),
             (lambda r: r[1], lambda b: b.power, 0.06),
             (lambda r: r[2], lambda b: b.toughness, 0.06),
             (lambda r: r[3] or r[4], lambda b: b.reach, 0.012),
             (lambda r: r[7], lambda b: b.mana, 0.012),
             (lambda r: r[8], lambda b: b.utility, 0.012)]
    check("B as often as decks play them",
          (n, [near(sum(f(b) for b in bodies) / n, by_decks(PB.BODIES, w), t)
               for w, f, t in facts]), (14400, [True] * 6))

    g, o = game([5, 2, 3, 1], 3, 1)
    got = OPP.curve_body(g, o, 0, 3.0)
    g2, o2 = game([5, 4, 6, 1], 3, 1)
    check("C the 3 on three mana, the 5 and the 2 still to come",
          (got and got.mv, sorted(b.mv for b in o.body_pool[1:4]),
           OPP.curve_body(g2, o2, 0, 3.0)), (3, [1, 2, 5], None))

    def charge(mvs, mana, due, **cfg):
        g, o = game(mvs, mana, due, **cfg)
        OPP.charge_growth(g, o, 0.0)
        return (o.creatures, o.body_debt, o.mana_left,
                [b.mv for b in o.body_pool[:int(o.creatures)]])
    check("D the 4 and the 1, five mana spent", charge([4, 6, 1], 5, 2),
          (2.0, 0, 0.0, [4, 1]))

    def capped():
        g, o = game([4, 4, 4], 1, 1, pod_real_bodies=False)
        o.creatures = 1.0
        real = OPP.pod_mana_row
        OPP.pod_mana_row = lambda g_, o_: real(g_, o_)._replace(sources=1.0)
        try:
            OPP.charge_growth(g, o, 0.0)
        finally:
            OPP.pod_mana_row = real
        return o.creatures, o.mana_left
    check("E a 6-drop waits for its mana; the old pod's was discounted",
          (charge([6, 6, 6], 1, 1), capped()),
          ((0.0, 1, 1.0, []), (1.0, 0.0)))

    sizes = {(r[2], r[0]) for _n, r in PB.BODIES}
    same = real = True
    for s in range(60):
        for a, b in zip(pod(s).opponents,
                        pod(s, pod_real_bodies=False).opponents):
            for ps, qs in zip((a.pieces, *a.rearm_routes),
                              (b.pieces, *b.rearm_routes)):
                for p, q in zip(ps, qs):
                    if p.type == "Creature":
                        real &= ((p.toughness, p.mv) in sizes
                                 and (p.type, p.lead) == (q.type, q.lead))
                    else:
                        same &= p == q
    fives = sum(p.mv >= 5 for s in range(60) for o in pod(s).opponents
                for p in o.pieces if p.type == "Creature")
    check("F creature pieces are cards, the others unmoved",
          (real, same, fives > 0), (True, True, True))

    top = sorted(PB.COMMANDERS_PLAYED, reverse=True)[:40]
    top_keys = {(r[0], r[1], r[2], r[3] or r[4], r[5], r[7], r[8])
                for _n, r in top}
    leaders = [o.commander for s in range(800) for o in pod(s).opponents]
    check("G commanders as often as they lead decks",
          (all(c.cmdr for c in leaders),
           near(sum(key(c) in top_keys for c in leaders) / len(leaders),
                by_decks(PB.COMMANDERS_PLAYED,
                         lambda r: (r[0], r[1], r[2], r[3] or r[4], r[5],
                                    r[7], r[8]) in top_keys), 0.04)),
          (True, True))

    def forecast(sources):
        g, o = game([2], 0, 0)
        real = OPP.pod_mana_row
        OPP.pod_mana_row = lambda g_, o_: real(g_, o_)._replace(
            sources=sources)
        try:
            return round(OPP.forecast_growth(g, o), 6)
        finally:
            OPP.pod_mana_row = real
    g, o = game([2], 0, 0)
    check("H the forecast is what its mana buys", (forecast(1.0),
                                                   forecast(40.0)),
          (round(1 / 3.6, 6), round(OPP.growth_rate(g) * o.p["board"], 6)))

    def card(p, t, text, *kw):
        return CENSUS.read(dict(
            name="X", type_line="Creature", cmc=2.0, power=p, toughness=t,
            oracle_text=text, keywords=list(kw), colors=["G"]))
    check("I the reader: mana, reminder text, defender, a star",
          (card("1", "1", "{T}: Add {G}.")[7:],
           card("3", "3", "Flying (It has \"{T}: Add {G}.\")", "Flying")[7:],
           card("3", "3", "Defender", "Defender")[7:],
           card("*", "3", "")),
          ((True, True), (False, False), (False, True), None))

    g, o = game([5, 2, 3, 1], 3, 1)
    before = sorted(map(key, o.body_pool))
    o.body_pool.swap(0, 2)
    o.body_pool.swap(1, 40)
    check("J a swap loses no body", sorted(map(key, o.body_pool)) == before,
          True)
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The pod's creatures are real cards (§0z342)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")

    def copy(self, i, j):
        self[max(i, j)]
        self._drawn[i] = self._drawn[j]

    def in_order(g, o, at, mana):
        b = o.body_pool[at % len(o.body_pool)]
        return b if b.mv <= mana else None

    real_curve, real_spend = OPP.curve_body, OPP.pod_spend

    def whole_pool(g, o, at, mana):
        g.cfg = dict(g.cfg, pod_body_hand=40)
        return real_curve(g, o, at, mana)

    def free(g, o, n, what, **kw):
        return real_spend(g, o, 0.0 if what == "body" else n, what, **kw)

    muts = {
        "every row equally likely":
            ({"B", "G"}, OPP, "_running",
             lambda rows: [(i + 1, r) for i, (_n, r) in enumerate(rows)]),
        "the next body in order": ({"C", "D"}, OPP, "curve_body", in_order),
        "a hand of the whole pool": ({"C", "E"}, OPP, "curve_body",
                                     whole_pool),
        "a body costs nothing": ({"D", "E"}, OPP, "pod_spend", free),
        "the pieces stay rolled":
            ({"F"}, OPP, "real_row", None),
        "the forecast ignores mana":
            ({"H"}, OPP, "forecast_growth",
             lambda g, o: OPP.growth_rate(g) * o.p["board"]),
        "a swap copies": ({"C", "J"}, OPP.BodyPool, "swap", copy),
        "the reader keeps reminder text":
            ({"I"}, CENSUS, "REMINDER", re.compile(r"(?!x)x")),
    }
    bad = 0
    for label, (want, where, name, fn) in muts.items():
        print(f"-- {label}")
        if fn is None:          # the pieces' own switch, off for them alone
            where, name = OPP, "roll_threat_routes"
            routes = OPP.roll_threat_routes

            def fn(cfg, seed, opps):
                routes(dict(cfg, pod_real_bodies=False), seed, opps)
        orig = getattr(where, name)
        setattr(where, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    OPP._REAL_ROWS.clear()
    OPP._REAL_LEADERS.clear()
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

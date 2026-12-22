#!/usr/bin/env python3
"""Haste, flash, indestructible and ward on the pod's creatures (§0z343).

    python -m tests.test_pod_more_keywords
    python -m tests.test_pod_more_keywords --mutate    # 8 mutations, exact

The facts are each played card's own (`decks/_pod_bodies.py`). Haste is cast
before combat and attacks that turn (702.10b), flash is held for another
player's turn (702.8a), destruction and damage leave an indestructible
creature (702.12b), and your targeted answer pays a ward or aims elsewhere
(702.21a).

CASES
  A  over 14,400 bodies each keyword comes as often as decks play it (within
     0.012); with `pod_more_keywords` off none does, on the bodies, the
     commanders or the route pieces, and nothing else about them moves; one
     named is that one alone
  B  the census's reader: ward's mana, life, both, another cost, waterbend;
     a grant and a reminder text are not a ward
  C  an owed body is paid for like any other: with one body out, one owed and
     one due, [6, 2] in the pool and 2 mana, the 2 enters and the 6 is still to come
     (the cap was read on the grown count, so the 6 entered free, §0z342)
  D  haste is cast before combat only when it is the turn's choice: on 3 mana
     [haste 2, 4] casts it, on 4 mana the 4 is worth more, and with the
     commander castable for 3 of the 4 its mana is kept; what was cast early
     is not grown again in main phase 2
  E  in a whole turn the haste body is there at combat, a plain one is not
  F  flash waits: main phase 2 casts the plain 2 and keeps 3 mana up; before
     its next turn the flash 3 enters and is paid for; if the mana went to
     something else it stays owed
  G  attacked, it is an ambush blocker; one that stays home is not
  H  a wrath that destroys leaves the indestructible, one that exiles or
     gives -X/-X does not; your Damnation and Toxic Deluge likewise; a
     sacrifice takes the smallest, indestructible or not; a "destroy one"
     picks one that can die
  I  in combat an indestructible blocker and an indestructible attacker live
  J  your wipe gate expects the indestructible one to be left
  K  a destroy answer cannot aim at an indestructible route piece, an exile
     can; Damnation leaves it, -2/-2 takes it
  L  ward {2} on a route piece: Beast Within with three lands is held, with
     five it is cast, two more mana paid; an unwarded piece is preferred; a
     life ward is paid in life, and not below the floor; another cost is
     never paid; a vote does not target
  M  thirty whole games: every creature that enters from a pool was paid for
     at its own mana value

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the switch does nothing                        -> A
  the reader sees only mana wards                -> B
  a body enters whenever the cap is asked        -> C, D, E, F, M
  haste is not cast early                        -> D, E
  flash never comes                              -> F, G
  nothing is indestructible                      -> H, I, J
  a route piece's indestructible is not read     -> K
  every ward is payable                          -> L
"""
import random
import re
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.rendmaw as RM_
from edhmc.decks import _pod_bodies as PB
from edhmc.decks import karlov_v2 as KV
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tools import pod_body_census as CENSUS

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
FOUR = ("haste", "flash", "indestructible")
DECK, CMD = RM.build()
WIPE = {c.name: c for c in KV.build()[0]
        if c.name in ("Damnation", "Toxic Deluge")}
BEAST = next(c for c in DECK if c.name == "Beast Within")
LAND = EN.Card(name="Forest", types=frozenset({"Land"}), is_land=True,
               produces=frozenset("G"))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def pod(seed, **cfg):
    return RM_.Game(list(DECK), CMD, dict(DEFAULT_CFG, **cfg),
                    random.Random(1), seed_for_pod=seed)


def body(mv, *kw, p=2, t=2, home=False, cmdr=False):
    return OPP.PodBody(t, mv, False, p, home, False, False, frozenset(kw),
                       False, cmdr)


def game(pool, mana, out=(), **cfg):
    """One living opponent with `out` on the battlefield and `pool` next."""
    g = pod(1, **cfg)
    g.board, g.turn, g.hand = EN.Board(), 6, []
    for x in g.opponents[1:]:
        x.alive, x.life, x.creatures = False, 0.0, 0.0
    o = g.opponents[0]
    # A commander it cannot pay for: without one, `board_cap` never reads the
    # bodies, and what goes wrong when it does was not seen (§0z343).
    o.commander, o.goaded_birds = body(99, cmdr=True), 0.0
    for i, b in enumerate(pool):
        o.body_pool[i]
        o.body_pool._drawn[i] = b
    o.bodies, o.body_tapped = list(out), [False] * len(out)
    o.next_body = o.body_debt = 0
    o.creatures, o.mana_left = float(len(out)), float(mana)
    return g, o


def grow(n):
    """The board grows by exactly `n` this turn."""
    return dict(pod_growth_rate=float(n))


def mvs(o):
    return [b.mv for b in o.bodies]


def strip(b):
    return b._replace(kw=b.kw - OPP.MORE_KEYWORDS, ward=None)


def strip_piece(p):
    return p._replace(hardy=False, ward=None,
                      body=strip(p.body) if p.body else None)


def run_cases():
    PASS.clear()
    FAIL.clear()
    OPP._REAL_ROWS.clear()
    OPP._REAL_LEADERS.clear()

    # -- A
    on = [pod(s) for s in range(50)]
    off = [pod(s, pod_more_keywords=False) for s in range(50)]

    def every(pods):
        return [b for g in pods for o in g.opponents
                for b in (*o.body_pool, o.commander)]

    def pieces(pods):
        return [p for g in pods for o in g.opponents
                for r in (o.pieces, *o.rearm_routes) for p in r]
    bodies = [b for g in on for o in g.opponents for b in o.body_pool]
    total = sum(n for n, _r in PB.BODIES)
    near = [abs(sum(k in b.kw for b in bodies) / len(bodies)
                - sum(n for n, r in PB.BODIES if k in r[6]) / total) < 0.012
            for k in FOUR]
    near.append(abs(sum(b.ward is not None for b in bodies) / len(bodies)
                    - sum(n for n, r in PB.BODIES if r[9]) / total) < 0.012)
    alone = [b for b in every([pod(s, pod_more_keywords=("ward",))
                               for s in range(20)])]
    check("A as often as decks play them; off, gone, and nothing else moves",
          (near, any(p.hardy for p in pieces(on)),
           any(p.ward for p in pieces(on)),
           [strip(b) for b in every(on)] == every(off),
           [strip_piece(p) for p in pieces(on)]
           == [p._replace(hardy=False) for p in pieces(off)],
           any(b.ward for b in alone),
           any(b.kw & OPP.MORE_KEYWORDS for b in alone)),
          ([True] * 4, True, True, True, True, True, False))

    # -- B
    def ward(text):
        return CENSUS.ward_cost(dict(oracle_text=text, keywords=["Ward"]))
    check("B the reader",
          [ward(t) for t in (
              "Ward {2} (Whenever this is targeted, counter it.)",
              "Flying, ward {1}", "Ward\u2014Pay 3 life.",
              "Ward\u2014{2}, Pay 2 life.", "Ward\u2014Discard a card.",
              "Ward\u2014Waterbend {4}.", "Creatures you control have ward {2}.",
              "Flying (This has ward {2}.)")],
          [(2, 0, False), (1, 0, False), (0, 3, False), (2, 2, False),
           (0, 0, True), (4, 0, False), None, None])

    # -- C
    g, o = game([body(6), body(2), body(9), body(9)], 2, [body(1)])
    o.body_debt, o.creatures = 1, 2.0
    OPP.charge_growth(g, o, 1.0)
    OPP.pod_bodies(g, o)
    check("C the body that enters is the one it paid for",
          (mvs(o), o.mana_left, o.body_debt,
           6 in [b.mv for b in o.body_pool[o.next_body:o.next_body + 3]]),
          ([1, 2], 0.0, 1, True))

    # -- D
    def haste(pool, mana, commander=None):
        g, o = game(pool, mana, **grow(1))
        o.p["board"] = 1.0
        o.commander = commander or o.commander
        OPP.haste_develop(g, o)
        early = mvs(o)
        OPP.pod_develop(g, o)
        OPP.pod_bodies(g, o)
        return early, sorted(mvs(o)), o.mana_left
    pool = [body(2, "haste"), body(4), body(9), body(9)]
    check("D cast before combat when it is the turn's choice, once",
          (haste(pool, 3), haste(pool, 4),
           haste(pool, 4, body(3, cmdr=True))),
          (([2], [2], 1.0), ([], [4], 0.0), ([], [3], 1.0)))

    # -- E
    def at_combat(pool):
        g, o = game(pool, 0, **grow(1))
        o.p["board"] = 1.0
        o.kill_turn, o.piece_lands = 99, [99] * len(o.pieces)
        seen = []
        real = OPP.chip_damage_seat, OPP.opponent_removal, OPP.pod_untap
        OPP.chip_damage_seat = lambda g_, i: seen.append(mvs(o))
        OPP.opponent_removal = lambda *a: None
        OPP.pod_untap = lambda g_, i: setattr(o, "mana_left", 3.0)
        try:
            OPP._pod_seat_round(g)
        finally:
            (OPP.chip_damage_seat, OPP.opponent_removal,
             OPP.pod_untap) = real
        return seen, mvs(OPP_bodies(g, o))
    check("E at combat the haste body is there, a plain one comes after",
          (at_combat([body(3, "haste"), body(9), body(9)]),
           at_combat([body(3), body(9), body(9)])),
          (([[3]], [3]), ([[]], [3])))

    # -- F
    def flash(spent=0.0):
        g, o = game([body(3, "flash"), body(2), body(9), body(9)], 5,
                    **grow(2))
        o.p["board"] = 1.0
        OPP.pod_develop(g, o)
        first = mvs(OPP_bodies(g, o)), o.mana_left, o.body_debt
        o.mana_left -= spent
        OPP.flash_in(g, o)
        return first, mvs(OPP_bodies(g, o)), o.mana_left, o.body_debt
    check("F held with its mana, cast before its next turn, or owed",
          (flash(), flash(1.0)),
          ((([2], 3.0, 1), [2, 3], 0.0, 0), (([2], 3.0, 1), [2], 2.0, 1)))

    # -- G
    def ambush(home):
        g, o = game([body(3, "flash", p=5, t=5, home=home)], 3)
        o.flash_held = o.body_debt = 1
        mine = EN.Permanent(card=EN.Card(
            name="Bear", types=frozenset({"Creature"}), power=2,
            toughness=2), sick=False, base_p=2, base_t=2)
        g.board.append(mine)
        life = o.life
        OPP.combat_damage(g, [mine])
        return mvs(o), life - o.life, mine in g.board
    check("G it blocks and kills your attacker; one that stays home does not",
          (ambush(False), ambush(True)),
          (([3], 0.0, False), ([], 2.0, True)))

    # -- H
    hard = body(5, "indestructible", t=1)

    def after(fn):
        g, o = game([], 0, [hard, body(1, t=3), body(2, t=4)])
        fn(g, o)
        return mvs(o), o.creatures
    check("H who survives what",
          (after(lambda g, o: OPP.pod_wipe_board(g, o, "destroy")),
           after(lambda g, o: OPP.pod_wipe_board(g, o, "exile")),
           after(lambda g, o: OPP.pod_wipe_board(g, o, "dies")),
           after(lambda g, o: OPP.own_wipe_pod_kill(g, WIPE["Damnation"], o)),
           after(lambda g, o: OPP.own_wipe_pod_kill(
               g, WIPE["Toxic Deluge"], o)),
           after(lambda g, o: OPP.kill_pod_count(g, o, 1, biggest=False)),
           after(lambda g, o: OPP.kill_pod_count(g, o, 3, destroy=True))),
          (([5], 1.0), ([], 0.0), ([], 0.0), ([5], 1.0), ([], 0.0),
           ([1, 2], 2.0), ([5], 1.0)))

    # -- I
    g, o = game([], 0, [body(5, "indestructible", t=1), body(1, t=1)])
    blks = OPP.available_blockers(g, o)[0]
    big = OPP._pod_atk(0, "big", body(9, p=9, t=9))
    hardy = OPP._pod_atk(0, "h", body(5, "indestructible", t=1))
    check("I in combat", (OPP._attacker_kills(big, blks),
                          OPP._kills(hardy, [big_blocker()])), ([1], False))

    # -- J
    g, o = game([], 0, [hard, body(1), body(2)])
    check("J the gate expects one left, or none",
          (OPP.pod_left_for_gate(g, WIPE["Damnation"], o),
           OPP.pod_left_for_gate(g, WIPE["Toxic Deluge"], o)), (1.0, 0.0))

    # -- K, L
    def routes(pieces, lands=0, life=40):
        g, o = game([], 0)
        o.creatures = 0.0
        o.pieces = tuple(pieces)
        o.piece_lands = [0] * len(pieces)
        g.your_life = life
        for _ in range(lands):
            g.board.append(EN.Permanent(card=LAND, sick=False))
        return g, o
    creature = OPP.ThreatPiece("Creature", 2, 3, 1)
    stone = creature._replace(hardy=True)
    g, o = routes([stone])
    check("K an indestructible piece",
          (OPP.answer_target(g, OPP.ANSWERS["Beast Within"]),
           OPP.answer_target(g, OPP.ANSWERS["Path to Exile"]) == (o, 0),
           OPP.wipe_takes(g, WIPE["Damnation"]),
           len(OPP.wipe_takes(g, WIPE["Damnation"], scope="minus_2"))),
          (None, True, [], 1))

    two = creature._replace(ward=(2, 0, False))

    def cast(pieces, lands, life=40, reach=OPP.ANSWERS["Beast Within"]):
        g, o = routes(pieces, lands, life)
        held = OPP.hold_answer(g, BEAST)
        done = held or OPP.answer_pieces(g, "Beast Within", reach)
        return (held, done, sum(p.tapped for p in g.board), life - g.your_life,
                [k for k, t in enumerate(o.piece_lands) if t > 0])
    life3 = creature._replace(ward=(0, 3, False))
    other = creature._replace(ward=(0, 0, True))
    g, o = routes([other])
    check("L a ward is paid, or the answer is held or aimed elsewhere",
          (cast([two], 3), cast([two], 5), cast([two, creature], 9),
           cast([life3], 3), cast([life3], 3, life=3), cast([other], 9),
           OPP.answer_target(g, OPP.VOTE_ANSWERS["Council's Judgment"])
           == (o, 0)),
          ((True, True, 0, 0, []), (False, 1, 2, 0, [0]),
           (False, 1, 0, 0, [1]), (False, 1, 0, 3, [0]),
           (True, True, 0, 0, []), (True, True, 0, 0, []), True))

    # -- M
    owed, free = {}, []
    spend, read, cast_c = OPP.pod_spend, OPP.pod_bodies, OPP.cast_pod_commander
    leader = [False]

    def pay(g, o, n, what, **kw):
        if what == "body" and not leader[0]:
            owed.setdefault(id(o), []).append(n)
        return spend(g, o, n, what, **kw)

    def lead(g, o):
        leader[0] = True
        try:
            return cast_c(g, o)
        finally:
            leader[0] = False

    def entering(g, o):
        n = o.next_body
        out = read(g, o)
        for j in range(n, o.next_body):
            mv = o.body_pool[j % len(o.body_pool)].mv
            if mv in owed.get(id(o), ()):
                owed[id(o)].remove(mv)
            elif mv:
                free.append(mv)
        entered[0] += o.next_body - n
        return out
    entered = [0]
    OPP.pod_spend, OPP.pod_bodies, OPP.cast_pod_commander = pay, entering, lead
    try:
        for seed in range(30):
            owed.clear()
            RM_.simulate(DECK, CMD, dict(DEFAULT_CFG, turns=20,
                                         watch=frozenset()), 9000 + seed)
    finally:
        (OPP.pod_spend, OPP.pod_bodies, OPP.cast_pod_commander) = (
            spend, read, cast_c)
    check("M every creature that enters was paid for",
          (free, entered[0] > 200), ([], True))
    return set(FAIL)


def OPP_bodies(g, o):
    """`o` once its bodies are reconciled to its count."""
    OPP.pod_bodies(g, o)
    return o


def big_blocker():
    return OPP._Blk(0, 9, 9, False, False, 1.0)


def main() -> int:
    if not MUTATE:
        print("Haste, flash, indestructible, ward (§0z343)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    cap, real_hits = OPP.board_cap, OPP.hits

    def entering(g, o):
        count = o.creatures
        o.creatures = count + 1
        OPP.pod_bodies(g, o)
        o.creatures = count
        return cap(g, o)

    muts = {
        "the switch does nothing":
            ({"A"}, OPP, "more_keywords", lambda cfg: OPP.MORE_KEYWORDS),
        "only mana wards are read":
            ({"B"}, CENSUS, "WARD",
             re.compile(r"(?mi)^(?:[^\n\"]*, )?ward (?=\{)([^\n]*)$")),
        "a body enters whenever the cap is asked":
            ({"C", "D", "E", "F", "M"}, OPP, "board_cap", entering),
        "haste is not cast early":
            ({"D", "E"}, OPP, "haste_develop", lambda g, o: None),
        "flash never comes":
            ({"F", "G"}, OPP, "flash_in", lambda g, o, ambush=False: None),
        "nothing is indestructible":
            ({"H", "I", "J"}, OPP, "hardy_body", lambda b: False),
        "a piece's indestructible is not read":
            ({"K"}, OPP, "hits",
             lambda r, p: real_hits(r._replace(destroys=False), p)),
        "every ward is payable":
            ({"L"}, OPP, "ward_cost_ok", lambda g, w, cost=None: True),
    }
    bad = 0
    for label, (want, where, name, fn) in muts.items():
        print(f"-- {label}")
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

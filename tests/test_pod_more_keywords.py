#!/usr/bin/env python3
"""Haste, flash, indestructible and ward on the pod's creatures (§0z343).

    python -m tests.test_pod_more_keywords
    python -m tests.test_pod_more_keywords --mutate    # 5 mutations, exact

Haste is cast before combat and attacks that turn (702.10b), flash is held for
another player's turn (702.8a), destruction and damage leave an indestructible
creature (702.12b), and your targeted answer pays a ward or aims elsewhere
(702.21a).

One opponent alive. Its hand is the played cards a case names, its mana what
the case gives it.

CASES
  B  the census's reader: ward's mana, life, both, another cost, waterbend;
     a grant and a reminder text are not a ward
  D  a haste creature is cast before combat and a plain one is not: on 3 mana
     [haste 2, plain 4] casts the 2; with the commander castable for 3 of the
     4 its mana is kept, and the commander is cast after combat
  E  in a whole turn the haste body is there at combat, a plain one is not
  F  flash waits: main phase 2 casts the plain 2 and keeps 3 mana up; before
     its next turn the flash 3 enters and is paid for; if the mana went to
     something else it stays in hand
  G  attacked, it is an ambush blocker; one that stays home is not
  H  a wrath that destroys leaves the indestructible, one that exiles or
     gives -X/-X does not; your Damnation and Toxic Deluge likewise; a
     sacrifice takes the smallest, indestructible or not; a "destroy one"
     picks one that can die
  I  in combat an indestructible blocker and an indestructible attacker live
  J  your wipe gate expects the indestructible one to be left
  K  a destroy answer cannot aim at an indestructible creature, an exile
     can, and takes it
  L  ward {2} on a creature: Beast Within with one land is held, with five it
     is cast, two more mana paid; a life ward is paid in life, and not below
     the floor; another cost is never paid; a vote does not target. What
     Beast Within takes leaves its 3/3 Beast behind

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the reader sees only mana wards                -> B
  haste is not cast early                        -> D, E
  flash never comes                              -> F, G
  nothing is indestructible                      -> H, I, J, K
  every ward is payable                          -> L
"""
import copy
import random
import re
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.rendmaw as RM_
from edhmc.decks import karlov_v2 as KV
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P
from tools import pod_body_census as CENSUS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = RM.build()
WIPE = {c.name: c for c in KV.build()[0]
        if c.name in ("Damnation", "Toxic Deluge")}
BEAST = next(c for c in DECK if c.name == "Beast Within")
LAND = EN.Card(name="Forest", types=frozenset({"Land"}), is_land=True,
               produces=frozenset("G"))
HASTE2, HASTE3 = "Strangleroot Geist", "Geier Reach Bandit"
PLAIN2, PLAIN3 = "Goblin Wardriver", "Treasure Nabber"
PLAIN4 = "Emet-Selch of the Third Seat"
FLASH3 = "Endurance"


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def body(mv, *kw, p=2, t=2):
    return P.body(p, t, mv, kw=frozenset(kw))


def game(*out, hand=(), mana=0, commander=None, **cfg):
    """One living opponent with `out` on the battlefield."""
    g = P.quiet(RM_.Game(list(DECK), CMD, dict(DEFAULT_CFG, **cfg),
                         random.Random(1), seed_for_pod=1))
    g.board, g.turn, g.hand = EN.Board(), 6, []
    P.out(g, 1, 2)
    o = g.opponents[0]
    o.commander, o.goaded_birds = commander, 0.0
    P.holds(o, *hand, lands=mana)
    P.field(o, *out)
    return g, o


def mvs(o):
    return sorted(b.mv for b in o.bodies)


def run_cases():
    PASS.clear()
    FAIL.clear()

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

    # -- D
    def haste(mana, *hand, commander=None):
        g, o = game(hand=hand, mana=mana, commander=commander)
        PD.haste(g, o)
        early = mvs(o)
        PD.main2(g, o)
        return early, mvs(o), o.mana_left
    check("D haste before combat, a plain one after, the commander's mana kept",
          (haste(3, HASTE2, PLAIN4), haste(4, PLAIN4),
           haste(4, HASTE2, commander=P.CARD[PLAIN3].leader)),
          (([2], [2], 1.0), ([], [4], 0.0), ([], [3], 1.0)))

    # -- E
    def at_combat(card):
        g, o = game(hand=[card])
        seen = []
        real = OPP.chip_damage_seat, PD.removal, OPP.pod_untap
        OPP.chip_damage_seat = lambda g_, i: seen.append(mvs(o))
        PD.removal = lambda *a: None
        OPP.pod_untap = lambda g_, i: setattr(o, "mana_left", 3.0)
        try:
            OPP._pod_seat_round(g)
        finally:
            OPP.chip_damage_seat, PD.removal, OPP.pod_untap = real
        return seen, mvs(o)
    check("E at combat the haste body is there, a plain one comes after",
          (at_combat(HASTE3), at_combat(PLAIN3)),
          (([[3]], [3]), ([[]], [3])))

    # -- F
    def flash(spent=0.0):
        g, o = game(hand=[FLASH3, PLAIN2], mana=5)
        PD.main2(g, o)
        first = mvs(o), o.mana_left, len(o.deck.held)
        o.mana_left -= spent
        OPP.flash_in(g, o)
        return first, mvs(o), o.mana_left, len(o.deck.hand)
    check("F held with its mana, cast before its next turn, or kept",
          (flash(), flash(1.0)),
          ((([2], 3.0, 1), [2, 3], 0.0, 0), (([2], 3.0, 1), [2], 2.0, 1)))

    # -- G
    def ambush(home):
        g, o = game(mana=3)
        card = copy.copy(P.CARD[FLASH3])
        card.body = card.body._replace(utility=home)
        o.deck.hand, o.deck.held = [card], [card]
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
        g, o = game(hard, body(1, t=3), body(2, t=4))
        fn(g, o)
        return mvs(o), o.creatures

    def theirs(name, x=None):               # `x`: what its caster chose
        a = P.CARD[name].data
        a = a if x is None else a[:4] + (x,) + a[5:]
        return lambda g, o: PD.sweep(g, o, a,
                                     [0.99] * OPP.N_SLOTS, name)
    check("H who survives what",
          (after(theirs("Wrath of God")),
           after(theirs("Farewell")),
           after(theirs("Toxic Deluge", 5)),
           after(lambda g, o: OPP.own_wipe_pod_kill(g, WIPE["Damnation"], o)),
           after(lambda g, o: OPP.own_wipe_pod_kill(
               g, WIPE["Toxic Deluge"], o)),
           after(lambda g, o: OPP.kill_pod_count(g, o, 1, biggest=False)),
           after(lambda g, o: OPP.kill_pod_count(g, o, 3, destroy=True))),
          (([5], 1.0), ([], 0.0), ([], 0.0), ([5], 1.0), ([], 0.0),
           ([1, 2], 2.0), ([5], 1.0)))

    # -- I
    g, o = game(body(5, "indestructible", t=1), body(1, t=1))
    blks = OPP.available_blockers(g, o)[0]
    big = OPP._pod_atk(0, "big", body(9, p=9, t=9))
    hardy = OPP._pod_atk(0, "h", body(5, "indestructible", t=1))
    check("I in combat", (OPP._attacker_kills(big, blks),
                          OPP._kills(hardy, [big_blocker()])), ([1], False))

    # -- J
    g, o = game(hard, body(1), body(2))
    check("J the gate expects one left, or none",
          (OPP.pod_left_for_gate(g, WIPE["Damnation"], o),
           OPP.pod_left_for_gate(g, WIPE["Toxic Deluge"], o)), (1.0, 0.0))

    # -- K, L
    def target(creature, lands=0, life=40):
        g, o = game(creature, answer_permanents="all")
        g.your_life = life
        for _ in range(lands):
            g.board.append(EN.Permanent(card=LAND, sick=False))
        return g, o
    stone = body(3, "indestructible")
    g, o = target(stone)
    check("K an indestructible creature",
          (OPP.answer_target(g, OPP.ANSWERS["Beast Within"]),
           OPP.answer_target(g, OPP.ANSWERS["Path to Exile"]) == (o, stone),
           OPP.answer_pieces(g, "Path to Exile",
                             OPP.ANSWERS["Path to Exile"]), mvs(o)),
          (None, True, 1, []))

    def cast(ward, lands, life=40, reach=OPP.ANSWERS["Beast Within"]):
        g, o = target(body(3)._replace(ward=ward), lands, life)
        held = OPP.hold_answer(g, BEAST)
        done = held or OPP.answer_pieces(g, "Beast Within", reach)
        return (held, done, sum(p.tapped for p in g.board), life - g.your_life,
                mvs(o))
    two, life3, other = (2, 0, False), (0, 3, False), (0, 0, True)
    warded = body(3)._replace(ward=other)
    g, o = target(warded)
    check("L a ward is paid, or the answer is held",
          (cast(two, 1), cast(two, 5), cast(life3, 3), cast(life3, 3, life=3),
           cast(other, 9),
           OPP.answer_target(g, OPP.VOTE_ANSWERS["Council's Judgment"])
           == (o, warded)),
          ((True, True, 0, 0, [3]), (False, 1, 2, 0, [0]),
           (False, 1, 0, 3, [0]), (True, True, 0, 0, [3]),
           (True, True, 0, 0, [3]), True))

    return set(FAIL)


def big_blocker():
    return OPP._Blk(0, 9, 9, False, False, 1.0)


def main() -> int:
    if not MUTATE:
        print("Haste, flash, indestructible, ward (§0z343)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "only mana wards are read":
            ({"B"}, CENSUS, "WARD",
             re.compile(r"(?mi)^(?:[^\n\"]*, )?ward (?=\{)([^\n]*)$")),
        "haste is not cast early":
            ({"D", "E"}, PD, "haste", lambda g, o: None),
        "flash never comes":
            ({"F", "G"}, OPP, "flash_in", lambda g, o, ambush=False: None),
        "nothing is indestructible":
            ({"H", "I", "J", "K"}, OPP, "hardy_body", lambda b: False),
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
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

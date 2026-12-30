#!/usr/bin/env python3
"""A card is itself: which object moves, what it is there, and when a creature
of no toughness dies (§0z389). What `tools.check_games` found.

    python -m tests.test_objects
    python -m tests.test_objects --mutate   # 8 mutations, exact sets

CASES
  A  two equal Swamps in hand: the one an opponent makes you discard leaves
     the hand, and is in one zone
  B  two equal Forests on the battlefield: the one removed is the one asked
  C  Nissa, Sage Animist dies: the graveyard holds Nissa, Vastwood Seer, the
     card that transformed (712.8a)
  D  a Pathway and a spell played as its land face come back to hand whole
  E  your Greensleeves with no land dies when the phase ends (704.5f), with
     one she does not
  F  an opponent's lord dies of its toughness and what it held up dies with it
     (704.3, asked again)
  G  boots go on only if the equip cost is still there
  H  a phased-out commander is not in the command zone (702.26e)
  I  a stolen creature whose size is a count is the size it was
  J  Mossborn Hydra returned by an opponent's Living Death has its counter
  K  the creature Momentous Fall takes is in the graveyard; a token is not

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  cards and permanents are equal by value      -> A, B
  a side forgets its card                      -> C, D
  a zone takes what it is given                -> C, D
  nobody looks at toughness                    -> E, F
  one look at the table                        -> F
  boots cost nothing to look at                -> G
  a phased commander is gone                   -> H
  nothing enters with counters                 -> J

UNMUTATED (§0z15): I, one expression in `pod_theft.to_you`, and K, one line
in `sac_for_value`.
"""
import dataclasses
import sys

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_copies as CP
import edhmc.pod_decks as PD
import edhmc.pod_statics as SX
import edhmc.pod_theft as TH
import edhmc.pod_tricks as TR
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import test_pod_decks as T
from tests.test_pod_statics import CARD, LORD, beast, body, game, static

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = build_pending("azusa")
MINE = {c.name: c for c in DECK}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def azusa():
    g = AZ.AzusaGame(list(DECK), CMD, dict(DEFAULT_CFG, turns=20), 1)
    g.board, g.hand, g.graveyard = EN.Board(), [], []
    return g


def swamp():
    return EN.Card(name="Swamp", types=frozenset({"Land"}), is_land=True,
                   produces=frozenset("B"))


def zones(g, card):
    return [z for z in ("hand", "graveyard", "library")
            for c in getattr(g, z) if c is card]


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- A
    g, o = game()
    g.hand = [swamp(), swamp()]
    pair = list(g.hand)
    PD.you_discard(g, 1)
    check("A the card discarded", sorted(zones(g, c) for c in pair),
          [["graveyard"], ["hand"]])

    # -- B
    g = azusa()
    first, second = (g.make_permanent(MINE["Forest"]) for _ in range(2))
    g.board.remove(second)
    check("B the permanent removed", [p is first for p in g.board], [True])

    # -- C
    g = azusa()
    seer = MINE["Nissa, Vastwood Seer // Nissa, Sage Animist"]
    g.make_permanent(seer, sick=False)
    g.transform_nissa()
    sage = g.board[0]
    was = sage.card.name
    OPP.destroy(g, sage)
    check("C the back face dies", (was, [c is seer for c in g.graveyard]),
          ("Nissa, Sage Animist", [True]))

    # -- D
    g, o = game()
    g.board = EN.Board()
    path = EN.Card(name="Brightclimb Pathway // Grimclimb Pathway",
                   types=frozenset({"Land"}), is_land=True,
                   produces=frozenset("BG"))
    modal = EN.Card(name="Spell // Land", types=frozenset({"Sorcery"}),
                    cost={"gen": 3}, land_face=(("B",), False))
    got = []
    for card in (path, modal):
        g.hand, g.land_drops_used, g.land_drops = [card], 0, 1
        EN.play_land(g)
        p = g.board.pop()
        g.hand.append(p.card)
        got.append((p.card is card, g.hand[0] is card))
    check("D a played side comes back whole", got, [(False, True)] * 2)

    # -- E
    got = []
    for lands in (0, 1):
        g = azusa()
        g.make_permanent(MINE["Greensleeves, Maro-Sorcerer"], sick=False)
        for _ in range(lands):
            g.make_permanent(MINE["Forest"])
        OPP.state_based(g)
        got.append(g.count("Greensleeves, Maro-Sorcerer"))
    check("E no toughness, yours", got, [0, 1])

    # -- F
    shrink = static("lord", -1, -1, (), "kin:cat", False)
    lord = beast("Lord", 2, 1, kin=("elf", "cat"), effects=(LORD,))
    elf = beast("Elf", 0, 0, kin=("elf",))
    g, o = game(bodies=(lord, elf))
    before = len(OPP.pod_bodies(g, o))
    o.perms.append(PD.PP.PodPerm(("E", 2, "other", 0, 0, False)))
    o.perms[-1].card = PD.Card(("Curse", "E", 2, "perm",
                                ("E", 2, "other", 0, 0, False), shrink, (),
                                0, 0, (), False))
    OPP.state_based(g)
    check("F no toughness, theirs", (before, len(o.bodies), o.creatures),
          (2, 0, 0.0))

    # -- G
    got = []
    for mana in (0.0, 1.0):
        cat = beast("Cat", kin=("cat",))
        g, o = game(CARD["Swiftfoot Boots"], bodies=(cat,))
        o.mana_left = mana
        PD.in_boots(g, o, o.perms[0], cat)
        got.append((o.mana_left, o.perms[0].on is not None))
    check("G the equip cost", got, [(0.0, False), (0.0, True)])

    # -- H
    g, o = game()
    boss = beast("Boss", mv=2)
    T.give(o, boss.body._replace(cmdr=True))
    o.commander, o.mana_left = boss.body._replace(cmdr=True), 9.0
    TR.phase_out(g, o)
    check("H a commander phased out", (OPP.commander_out(g, o),
                                       OPP.commander_cost(g, o)),
          (True, None))

    # -- I
    star = beast("Star", 0, 0, effects=static("lord", 2, 2, (), "creature",
                                              False))
    g, o = game(bodies=(star,))
    g.board = EN.Board()
    TH.to_you(g, o)
    check("I a stolen count", [(p.card.power, p.card.toughness)
                               for p in g.board], [(2, 2)])

    # -- J
    g = azusa()
    CP.returned_to_you(g, [MINE["Mossborn Hydra"]])
    check("J enters with its counter", [p.counters for p in g.board], [1])

    # -- K
    got = []
    for token in (False, True):
        g = azusa()
        cobra = MINE["Lotus Cobra"]
        g.make_permanent(cobra, sick=False, is_token=token)
        g.sac_for_value(momentous=True)
        got.append((len(g.board), [c is cobra for c in g.graveyard]))
    check("K a sacrificed creature", got, [(0, [True]), (0, [])])
    return set(FAIL)


def by_value(cls):
    names = [f.name for f in dataclasses.fields(cls) if f.name != "front"]

    def eq(a, b):
        return a is b or type(b) is cls and all(
            getattr(a, n) == getattr(b, n) for n in names)
    return eq


def main():
    if not MUTATE:
        print("a card is itself (§0z389)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")

    muts = {
        "cards and permanents are equal by value": ({"A", "B"}, [
            (EN.Card, "__eq__", by_value(EN.Card)),
            (EN.Permanent, "__eq__", by_value(EN.Permanent))]),
        "a side forgets its card": ({"C", "D"}, [
            (EN, "turned", lambda side, card: side)]),
        "a zone takes what it is given": ({"C", "D"}, [
            (EN.Zone, "append", list.append)]),
        "nobody looks at toughness": ({"E", "F"}, [
            (OPP, "state_based", lambda g: None)]),
        "one look at the table": ({"F"}, [
            (SX, "shrunk", lambda g, o, real=SX.shrunk: real(g, o) and False)]),
        "boots cost nothing to look at": ({"G"}, [
            (SX, "wear", lambda p, real=SX.wear: (*real(p)[:1], 0,
                                                  *real(p)[2:]))]),
        "a phased commander is gone": ({"H"}, [
            (TR, "phase_out", lambda g, o: setattr(o, "bodies", []))]),
        "nothing enters with counters": ({"J"}, [
            (AZ.AzusaGame, "enters_with", lambda self, card: 0)]),
    }
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        old = [(o, n, getattr(o, n)) for o, n, _ in patches]
        for o, n, f in patches:
            setattr(o, n, f)
        try:
            broke = run_cases()
        finally:
            for o, n, f in old:
                setattr(o, n, f)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

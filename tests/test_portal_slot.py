#!/usr/bin/env python3
"""Pin the three candidates for Coercive Portal's slot in tivit (§0z381).

    python -m tests.test_portal_slot
    python -m tests.test_portal_slot --mutate   # 8 mutations, exact sets

Oracle text from api.scryfall.com, 2026-12-25, verbatim on each Proposal.

CASES
  A  Tataru enters: you draw, the opponent nearest dying draws, and that draw
     makes ONE Treasure, tapped
  B  two opponents draw on your turn: one Treasure ("once each turn")
  C  an opponent draws on its OWN turn: nothing
  D  the same opponent draws on two other opponents' turns: two Treasures
  E  the offer declined: you draw, no Treasure
  F  the target's library is empty: it declines, and does not deck itself
  G  Stridehangar: two Treasures at once bring ONE Thopter, a 2/2 flier, in
     the SAME event -- Kambal triggers once
  H  with Anointed Procession, two Thopters
  I  a tapped batch brings a tapped Thopter (its ruling)
  J  creature tokens: an artifact batch brings one, a Soldier batch none
  K  Powerstones and Mechanized Production's copy bring one each
  L  a Thopter is 2/2 beside the Automaton, 1/1 without it
  M  Time Sieve: four Clues and a Thopter pay; five Clues leave the Thopter
  N  a Thopter dying is an artifact going to the graveyard (Marionette)
  O  Mister Fantastic: one draw a batch, so Tivit's vote is one for the
     Treasures and one for each evidence vote's investigate (§0z400)
  P  his "may" is not taken into the last `decking_reserve` cards
  Q  Sai's Thopters fly (they did not until §0z381)

MUTATIONS, WRITTEN BEFORE THE FIRST RUN, exact sets:
  the pod's draws are not reported          -> A, B, D
  "once each turn" ignored                  -> B
  the opponent's own turn not excepted      -> C
  `tataru_offer_taken` off                  -> A
  the Automaton adds nothing                -> G, H, I, J, K
  Thopters get no +1/+1                     -> G, L
  Thopters are no Sieve fuel                -> M
  the optional draw is unguarded            -> P

UNMUTATED (§0z15): E and F are controls; N, O and Q are inline with no seam.
"""
import itertools
import sys

import edhmc.engine as EN
import edhmc.tivit as TV
from edhmc import opponents as OPP
from edhmc import pod_decks as PD
from edhmc.decks import tivit_v1 as TM
from edhmc.engine import Card, Permanent
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA = {}
DECK, CMD = TM.build()
CARDS = {c.name: c for c in DECK}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(*cards, **cfg):
    g = TV.TivitGame(list(DECK), CMD, dict(DEFAULT_CFG, turns=20,
                                           **{**EXTRA, **cfg}), 1)
    g.board = EN.Board()
    for c in cards:
        put(g, c)
    g.pod_seat = None
    return g


def put(g, c, **kw):
    p = Permanent(card=c, sick=False, **kw)
    g.board.append(p)
    return p


def thopter():
    return Card(name=TV.THOPTER, types=frozenset({"Artifact", "Creature"}),
                power=1, toughness=1, flying=True)


def thopters(g):
    return [p for p in g.board if p.card.name == TV.THOPTER]


def run_cases():
    PASS.clear()
    FAIL.clear()
    TATARU, AUTO, REED = (TM.TATARU_TARU, TM.STRIDEHANGAR_AUTOMATON,
                          TM.MISTER_FANTASTIC)

    def enter(g):
        them = g.opponents[1]
        them.life = 3.0
        hands = len(g.hand), len(them.deck.hand)
        TV.run_etb(g, put(g, TATARU))
        return (len(g.hand) - hands[0], len(them.deck.hand) - hands[1],
                g.tokens["Treasure"], TV.untapped_treasures(g))

    check("A Tataru enters: a card each and a tapped Treasure",
          enter(game()), (1, 1, 1, 0))
    g = game(TATARU)
    PD.draw(g, g.opponents[0])
    PD.draw(g, g.opponents[1])
    check("B two draws on your turn: one Treasure", g.tokens["Treasure"], 1)
    g = game(TATARU)
    g.pod_seat = 0
    PD.draw(g, g.opponents[0])
    check("C a draw on its own turn: none", g.tokens["Treasure"], 0)
    g = game(TATARU)
    for seat in (0, 1):
        g.pod_seat = seat
        PD.draw(g, g.opponents[2])
    check("D two other players' turns: two", g.tokens["Treasure"], 2)
    check("E declined: only your card",
          enter(game(tataru_offer_taken=False)), (1, 0, 0, 0))
    g = game()
    g.opponents[1].deck.library = []
    enter(g)
    check("F an empty library declines", (g.opponents[1].alive,
                                          g.tokens["Treasure"]), (True, 0))

    g = game(AUTO, CARDS[TV.KAMBAL])
    TV.make_token(g, "Treasure", 2)
    t = thopters(g)
    check("G two Treasures, one 2/2 flying Thopter, one event",
          (g.tokens["Treasure"], len(t),
           [(g.power_of(p), g.toughness_of(p), p.card.flying) for p in t],
           g.m["kambal_triggers"]), (2, 1, [(2, 2, True)], 1))
    g = game(AUTO, TM.ANOINTED_PROCESSION)
    TV.make_token(g, "Treasure", 1)
    check("H with Procession: two", len(thopters(g)), 2)
    g = game(AUTO)
    TV.make_token(g, "Treasure", 1, tapped=True)
    check("I a tapped batch, a tapped Thopter",
          [p.tapped for p in thopters(g)], [True])
    g = game(AUTO)
    g.make_tokens(2, 1, 1, "Soldier")
    none = len(thopters(g))
    g.make_tokens(2, 1, 1, "Myr", artifact=True)
    check("J a Soldier batch none, a Myr batch one",
          (none, len(thopters(g))), (0, 1))
    g = game(AUTO)
    TV.make_powerstones(g, 2)
    stones = len(thopters(g))
    g = game(AUTO, CARDS[TV.MECH])
    g.tokens["Powerstone"], g.mech_target = 1, "Powerstone"
    TV.mech_upkeep(g)
    check("K Powerstones one, Mechanized's copy one",
          (stones, len(thopters(g))), (1, 1))

    g = game(AUTO)
    p = put(g, thopter(), is_token=True)
    beside = g.power_of(p), g.toughness_of(p)
    g.board.remove(next(q for q in g.board if q.card is AUTO))
    check("L 2/2 beside the Automaton, 1/1 without",
          (beside, (g.power_of(p), g.toughness_of(p))), ((2, 2), (1, 1)))
    left = []
    for clues in (4, 5):
        g = game()
        put(g, thopter(), is_token=True)
        g.tokens["Clue"] = clues
        left.append((TV._sacrifice_five(g), g.tokens["Clue"],
                     len(thopters(g))))
    check("M four Clues and a Thopter pay; five Clues leave it",
          left, [(True, 0, 0), (True, 0, 1)])
    g = game(CARDS["Marionette Master"])
    OPP.destroy(g, put(g, thopter(), is_token=True), destroys=True)
    check("N Marionette hears a Thopter die", g.m["artifact_drain"], 4.0)

    g = game(REED)
    hand = len(g.hand)
    TV.make_token(g, "Treasure", 3)
    batch = len(g.hand) - hand
    put(g, CMD)
    TV.tivit_dilemma(g)
    check("O a batch is one draw, each evidence vote's investigate one",
          (batch, len(g.hand) - hand - batch), (1, 4))
    g = game(REED)
    g.library = g.library[-5:]
    TV.make_token(g, "Treasure", 1)
    check("P no draw into the reserve", len(g.library), 5)
    g = game()
    g.make_tokens(1, 1, 1, "Thopter", artifact=True, flying=True)
    src = open(TV.__file__, encoding="utf-8").read()
    check("Q Sai's Thopters fly",
          (thopters(g)[0].card.flying,
           'g.make_tokens(1, 1, 1, "Thopter", artifact=True, flying=True)'
           in src), (True, True))
    return set(FAIL)


def main():
    global EXTRA
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    ticks = itertools.count()
    hears = TV.tataru_hears

    def any_turn(g, o):
        # Only the excepted case is moved off its turn, so the once-a-turn
        # key of every other draw is the real one.
        seat = g.pod_seat
        if seat is not None and g.opponents[seat] is o:
            g.pod_seat = None
        try:
            hears(g, o)
        finally:
            g.pod_seat = seat

    def plain(field):
        return lambda self, p: getattr(p.card, field) + p.counters

    G = TV.TivitGame
    muts = {
        "the pod's draws are not reported": (
            {"A", "B", "D"}, {}, [(G, "on_pod_draw", lambda self, o: None)]),
        "once each turn ignored": (
            {"B"}, {}, [(TV, "kambal_turn_key", lambda g: next(ticks))]),
        "the opponent's own turn not excepted": (
            {"C"}, {}, [(TV, "tataru_hears", any_turn)]),
        "tataru_offer_taken off": ({"A"}, {"tataru_offer_taken": False}, []),
        "the Automaton adds nothing": (
            {"G", "H", "I", "J", "K"}, {},
            [(TV, "extra_thopter", lambda g, tapped=False: 0)]),
        "Thopters get no +1/+1": (
            {"G", "L"}, {}, [(G, "power_of", plain("power")),
                             (G, "toughness_of", plain("toughness"))]),
        "Thopters are no Sieve fuel": (
            {"M"}, {}, [(TV, "sacrifice_thopters", lambda g, perms: 0)]),
        "the optional draw is unguarded": (
            {"P"}, {}, [(TV, "draw_is_safe", lambda g, n: True)]),
    }
    bad = 0
    for label, (want, extra, patches) in muts.items():
        print(f"-- {label}")
        EXTRA = extra
        old = [(o, k, getattr(o, k)) for o, k, _v in patches]
        for o, k, v in patches:
            setattr(o, k, v)
        try:
            broke = run_cases()
        finally:
            EXTRA = {}
            for o, k, v in old:
                setattr(o, k, v)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

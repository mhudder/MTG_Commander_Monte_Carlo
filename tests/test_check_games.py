#!/usr/bin/env python3
"""The game checker sees each impossible state it names (`tools.check_games`,
§0z389).

    python -m tests.test_check_games
    python -m tests.test_check_games --mutate   # one a rule, exact sets

Each case plants the state in a real game (azusa's list, an opponent dealt
by hand) and asks what the rules report; the first asks that a sound one
reports nothing.

CASES
  A  a sound game: nothing
  B  one card in hand and graveyard; a token copy sharing it on the
     battlefield; a Saga's back face whose front is in the graveyard
  C  a token in the hand
  D  a creature of no toughness, yours and theirs
  E  two legendary permanents of one name; a copy that is not legendary
  F  a negative count, a pool that is not a number
  G  0 life and the game goes on
  H  an opponent's card twice
  I  an opponent alive at 0 life
  J  more lands than drops, by the turn's best; eight cards after cleanup
  K  whole games: a card that is moved and stays (a broken `remove_card`) is
     found with its seed, and with the engine as it is nothing is

MUTATIONS, WRITTEN BEFORE THE RUN: each rule finding nothing breaks its own
case, and the last a clean run too:
  two_zones -> B, K     stranger -> C      toughness, its_board -> D, I
  legend -> E           numbers -> F       still_in -> G
  its_cards -> H        drops, hand_size -> J
"""
import dataclasses
import sys

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.opponents as OPP
import tools.check_games as K
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import test_pod_decks as T
from tests.test_pod_statics import beast

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = build_pending("azusa")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game():
    """A game before its first draw, and what each player was dealt."""
    g = AZ.AzusaGame(list(DECK), CMD, dict(DEFAULT_CFG, turns=20), 1)
    g, o = T.game(g=g, living=1, lands=0)
    g.board, g.graveyard, g.hand = EN.Board(), [], []
    g.library = list(DECK)
    K.W.begin(1)
    K.W.dealt(g)
    return g, o


def said(g):
    return sorted({rule for r in K.RULES for rule, _ in r(g, K.W.mine)})


def take(g, name):
    c = next(c for c in g.library if c.name == name)
    g.library.remove(c)
    return c


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, o = game()
    g.make_permanent(take(g, "Lotus Cobra"))
    g.hand.append(take(g, "Forest"))
    check("A a sound game", said(g), [])

    got = []
    g, o = game()
    c = take(g, "Forest")
    g.hand.append(c)
    g.graveyard.append(c)
    got.append(said(g))
    g, o = game()
    c = take(g, "Lotus Cobra")
    g.make_permanent(c)
    g.make_permanent(c, is_token=True)
    got.append(said(g))
    g, o = game()
    c = take(g, "Lotus Cobra")
    g.graveyard.append(c)
    g.make_permanent(EN.turned(AZ.NISSA_SAGE_ANIMIST, c))
    got.append(said(g))
    check("B two zones", got, [["two zones"]] * 3)

    g, o = game()
    g.hand.append(dataclasses.replace(DECK[0]))
    check("C a stranger", said(g), ["stranger"])

    got = []
    g, o = game()
    g.make_permanent(take(g, "Greensleeves, Maro-Sorcerer"))
    got.append(said(g))
    g, o = game()
    dead = beast("Star", 0, 0)
    o.deck.hand = [dead]
    K.W.dealt(g)
    o.deck.hand = []
    T.give(o, dead.body)
    got.append(said(g))
    check("D no toughness", got, [["toughness"], ["its body"]])

    got = []
    for tags in (frozenset({"legendary"}), frozenset()):
        g, o = game()
        g.make_permanent(CMD)
        g.make_permanent(dataclasses.replace(CMD, tags=tags), is_token=True)
        got.append(said(g))
    check("E the legend rule", got, [["legend"], []])

    got = []
    for name, v in (("treasures", -1), ("float_mana", float("nan"))):
        g, o = game()
        setattr(g, name, v)
        got.append(said(g))
    check("F a bad number", got, [["bad number"]] * 2)

    g, o = game()
    g.life_hold = True
    g.your_life = 0
    g.life_hold = False
    g.result = None
    check("G dead and playing", said(g), ["still in"])

    g, o = game()
    twice = beast("Twice")
    o.deck.hand = [twice]
    K.W.dealt(g)
    T.give(o, twice.body)
    check("H their card twice", said(g), ["its cards"])

    g, o = game()
    o.life = 0
    check("I their life", said(g), ["its life"])

    g, o = game()
    g.land_drops_used = 3
    g.hand += [take(g, "Forest") for _ in range(8)]
    check("J drops and hand", [len(list(K.drops(g, most))) for most in (1, 3)]
          + [len(list(K.hand_size(g)))], [1, 0, 1])

    real = OPP._pod_seat_round

    def twin(g, *a, **k):
        if g.graveyard and g.result is None:
            g.hand.append(g.graveyard[-1])
        return real(g, *a, **k)
    got = []
    for f in (real, twin):
        OPP._pod_seat_round = f
        try:
            found, _, _ = K.run(2, ["azusa"], K.SEED0, 1, 60.0)
        finally:
            OPP._pod_seat_round = real
        got.append(sorted({rule for rule, _ in found["azusa"]}))
    check("K whole games", (got[0], "two zones" in got[1]), ([], True))
    return set(FAIL)


def main():
    if not MUTATE:
        print("the game checker (§0z389)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")

    def nothing(*a):
        return ()
    muts = [("two_zones", {"B", "K"}), ("stranger", {"C"}),
            ("toughness", {"D"}), ("its_board", {"D", "I"}),
            ("legend", {"E"}), ("numbers", {"F"}), ("still_in", {"G"}),
            ("its_cards", {"H"}), ("drops", {"J"}), ("hand_size", {"J"})]
    bad = 0
    for name, want in muts:
        print(f"-- {name} finds nothing")
        real, rules = getattr(K, name), list(K.RULES)
        setattr(K, name, nothing)
        K.RULES[:] = [nothing if r is real else r for r in rules]
        try:
            broke = run_cases()
        finally:
            setattr(K, name, real)
            K.RULES[:] = rules
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

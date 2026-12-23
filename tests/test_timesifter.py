#!/usr/bin/env python3
"""Timesifter, and turns out of order (§0z364).

    python -m tests.test_timesifter
    python -m tests.test_timesifter --mutate    # 9 mutations, exact

CASES
  A  each player exiles a card; the greatest mana value takes the turn; a land
     is 0; a player who has left shows nothing
  B  the tied players go again, and only they
  C  an empty library takes no turn; nobody with a card, nobody's turn
  D  turns owed as your turn ends: before the round, the latest made first
  E  your turn, made on the first opponent's upkeep: after that turn, before
     the second's; the pod's clock does not move
  F  a spell's extra turn, made on an opponent's turn, follows that turn
  G  an opponent's: one more turn for its clock; a dead player takes none
  H  your bid: the Top's dearest of three for {1}; Penance from five mana value,
     not from four; Scroll Rack swaps; no mana, no spin
  I  it triggers in your upkeep and in each opponent's, and not when it is gone
  J  turns that never stop are stopped

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  nobody exiles anything                   -> A, B, C, I (I was missed: it also
    reads whose turns are owed)
  the first turn made is the first taken   -> D
  nothing is owed after a turn             -> D, E, F, G, J
  your turn is skipped                     -> D, E, F, J
  an opponent's turn is skipped            -> D, G
  you never bid                            -> H
  no upkeep triggers it                    -> I
  the engine keeps its turns for the end   -> D, E, F, G, J
  five turns are too many                  -> J
"""
import sys

import edhmc.engine as EN
import edhmc.lorehold as LO
import edhmc.opponents as OPP
import edhmc.timesifter as SIFT
from edhmc.decks.lorehold_v17 import TIMESIFTER
from tests import test_pod_decks as T

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
YOU = SIFT.YOU
LAND = EN.Card(name="Plains", types=frozenset({"Land"}))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def spell(mv):
    return EN.Card(name=f"Spell {mv}", types=frozenset({"Sorcery"}),
                   cost={"gen": mv})


def game(yours=(), theirs=((), (), ()), living=3, board=()):
    """Library tops, the first card on top; nothing else in any library."""
    g, _o = T.game(living=living, g=T.lorehold())
    g.library = [LAND if n is None else spell(n) for n in reversed(yours)]
    for o, tops in zip(g.opponents, theirs):
        o.deck.library = [T.FOREST if n is None else pod_card(n)
                          for n in tops]
    for name in board:
        card = TIMESIFTER if name == "Timesifter" else EN.Card(
            name=name, types=frozenset({"Artifact"}), cost={"gen": 1})
        g.board.append(EN.Permanent(card=card))
    return g


def pod_card(mv):
    return next(c for c in T.CARD.values() if c.kind != "land" and c.mv == mv)


def round_of(g, made=None):
    """The turns of a pod's round, in order. `made`: {the turn's place: what
    its upkeep makes}, "spell" or a seat."""
    seen, made = [], made or {}

    def one(who):
        what = made.get(len(seen), made.get("always"))
        seen.append(who)
        if what == "spell":
            g.m["extra_turns"] += 1
        elif what is not None:
            g.turns_owed = g.turns_owed + (what,)

    def mine(extra=False):
        g.turn += 1
        one(YOU)
    g.pod_upkeep, g.play_your_turn = one, mine
    for o in g.opponents:
        o.deck.library = [T.FOREST] * 90
    OPP.pod_phase(g)
    return seen


def run_cases():
    PASS.clear()
    FAIL.clear()

    g = game((3,), ((5,), (None,), (2,)))
    got = [SIFT.contest(g), len(g.library)]
    got.append(SIFT.contest(game((3,), ((1,), (None,), (2,)))))
    got.append(SIFT.contest(game((3,), ((5,), (1,), (2,)), living=0)))
    g = game((None, 1), ((None, 2), (None, 3), (None, 4)))
    check("A the greatest mana value", got + [SIFT.contest(g)],
          [0, 0, YOU, YOU, 2])

    g = game((4, 1, 9), ((4, 2, 9), (3, 9, 9), (4, 2, 9)))
    g.opponents[2].deck.library[2] = T.FOREST
    got = [SIFT.contest(g), len(g.library)]
    check("B a tie goes on", got + [len(o.deck.library) for o in g.opponents],
          [0, 1, 0, 2, 0])

    check("C an empty library", [
        SIFT.contest(game((), ((None,), (), ()))),
        SIFT.contest(game()),
        SIFT.contest(game((2,), ((2,), (1,), ())))], [0, None, None])

    g = game()
    g.turns_owed = (YOU, 2)
    check("D owed as your turn ends", (round_of(g), g.turns_owed),
          ([2, YOU, 0, 1, 2], ()))

    g = game()
    before = OPP.pod_turn(g)
    got = round_of(g, {0: YOU})
    check("E yours, in the middle",
          (got, OPP.pod_turn(g) - before, g.m["extra_turns_taken"]),
          ([0, YOU, 1, 2], 0, 1))

    check("F a spell's", round_of(game(), {1: "spell"}), [0, 1, YOU, 2])

    g = game()
    due = [o.kill_turn for o in g.opponents]
    got = round_of(g, {0: 1})
    clocks = [(a - o.kill_turn, o.ahead) for a, o in zip(due, g.opponents)]
    g = game(living=2)
    check("G an opponent's", (got, clocks, round_of(g, {0: 2})),
          ([0, 1, 1, 2], [(0, 0), (1, 1), (0, 0)], [0, 1]))

    got = []
    for board, hand, mana in ((("Sensei's Divining Top",), (), 1),
                              (("Sensei's Divining Top",), (), 0),
                              (("Penance",), (5, 2), 0),
                              (("Penance",), (4,), 0),
                              (("Scroll Rack",), (7,), 1)):
        g = game((1, 6, 2, 3), board=board)
        g.hand, g.float_mana, g.pod_seat = [spell(n) for n in hand], mana, 0
        SIFT.bid(g)
        got.append(([c.mv for c in reversed(g.library)][:3],
                    [c.mv for c in g.hand], g.float_mana))
    check("H your bid", got, [
        ([6, 2, 1], [], 0), ([1, 6, 2], [], 0), ([5, 1, 6], [2], 0),
        ([1, 6, 2], [4], 0), ([7, 6, 2], [1], 0)])

    g = game((3,) * 9, ((1,) * 9,) * 3, board=("Timesifter",))
    g.turn_begin()
    g.turn_upkeep()
    got = [g.m["timesifter_triggers"]]
    g.pod_seat = 0
    g.pod_upkeep(0)
    got.append(g.m["timesifter_triggers"])
    g.board.clear()
    g.pod_upkeep(1)
    check("I each upkeep", got + [g.m["timesifter_triggers"], g.turns_owed],
          [1, 2, 2, (YOU, YOU)])

    g = game()
    got = round_of(g, {"always": YOU})
    check("J no end", (got.count(YOU) >= 60, g.m["timesifter_capped"] > 0,
                       g.turns_owed), (True, True, ()))
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    def none(*a, **k):
        return None

    def oldest(g):
        if g.m["extra_turns"] > 0:
            g.m["extra_turns"] -= 1
            return YOU
        while g.turns_owed:
            seat, g.turns_owed = g.turns_owed[0], g.turns_owed[1:]
            if seat == YOU or g.opponents[seat].alive:
                return seat
        return None
    muts = {
        "nobody exiles anything": ({"A", "B", "C", "I"}, SIFT, "exile_top", none),
        "the first turn made is the first taken": ({"D"}, SIFT, "owed",
                                                   oldest),
        "nothing is owed after a turn": ({"D", "E", "F", "G", "J"}, SIFT,
                                         "after_turn", none),
        "your turn is skipped": ({"D", "E", "F", "J"}, SIFT, "your_turn",
                                 none),
        "an opponent's turn is skipped": ({"D", "G"}, SIFT, "their_turn",
                                          none),
        "you never bid": ({"H"}, SIFT, "bid", none),
        "no upkeep triggers it": ({"I"}, SIFT, "upkeep", none),
        "the engine keeps its turns for the end": (
            {"D", "E", "F", "G", "J"}, LO.LoreholdGame, "OWN_TURNS_MID_ROUND",
            False),
        "five turns are too many": ({"J"}, SIFT, "MOST_TURNS", 5),
    }
    bad = 0
    for label, (want, where, name, new) in muts.items():
        print(f"-- {label}")
        old = getattr(where, name)
        setattr(where, name, new)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, old)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

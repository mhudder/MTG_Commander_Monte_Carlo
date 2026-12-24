#!/usr/bin/env python3
"""§0z221, A6: held answers -- the pod's instant removal at you, held into
your turn and cast at your biggest new threat.

    python -m tests.test_held_answers
    python -m tests.test_held_answers --mutate   # 4 mutations, exact sets

Each case: a shilgengar game, an empty battlefield but for the creatures a
case puts there, the other opponents with nothing, opponent 0 holding Swords
to Plowshares and five lands, and its main phase's answer to you
(`pod_decks.answer`).

CASES
  A  a removal with no good target is HELD: nothing dies, one answer held
  B  the answer held against an Old 4-threat; a New 9-threat enters this
     turn: the combat window kills New, Old lives
  C  NEIGHBOUR: held, and nothing new this turn: the combat window keeps
     it -- Old lives, the answer still in its hand
  D  Old alive until the end window, which casts what is still held at
     the top threat: Old dies there
  E  held against Old; a Big 9-threat and a Piece enter: the combo window
     kills the piece it is given, not the top threat
  G  HOLD ONLY TO GAIN: a 9-threat on the battlefield (the bar is 6) is
     answered now, not held (Old is 4: every other case holds against it)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no window casts                            -> B, D, E
  the combat window spends like the end step -> C
  the end window casts nothing               -> D
  held_answer_bar=99 (hold whatever)         -> B, G
    (B: the combat window reads the same bar)

UNMUTATED (§0z15): A's holding is the pilot's, which no mutation stops.
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.shilgengar as SH
from edhmc.decks import shilgengar_v1 as SM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
BASE = {}
EXTRA_CFG = dict(BASE)


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def body(name, threat):
    return EN.Permanent(card=EN.Card(name=name, types=frozenset({"Creature"}),
                                     power=2, toughness=2, threat=threat),
                        sick=False)


def game(**cfg):
    deck, cmd = SM.build()
    g = SH.ShilgengarGame(list(deck), cmd,
                          dict(DEFAULT_CFG, **{**EXTRA_CFG, **cfg}), 1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    old = body("Old", 4.0)
    g.board.append(old)
    P.quiet(g)
    opp = P.holds(g.opponents[0], "Swords to Plowshares", lands=5)
    return g, opp, old


def cast(g, opp):
    """Opponent 0's main phase comes to its removal."""
    PD.answer(g, 0, opp.deck.hand[0])


def fire(g, opp):
    cast(g, opp)
    g.held_seen = {id(p) for p in g.board}     # the next turn begins here


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, opp, old = game()
    cast(g, opp)
    check("A held: nothing dies, one answer held",
          (old in g.board, g.m["answers_held"]), (True, 1))

    g, opp, old = game()
    fire(g, opp)
    new = body("New", 9.0)
    g.board.append(new)
    OPP.held_answer_window(g, "combat")
    check("B the combat window kills the New 9-threat; Old lives",
          (new in g.board, old in g.board), (False, True))

    g, opp, old = game()
    fire(g, opp)
    OPP.held_answer_window(g, "combat")
    check("C NEIGHBOUR: nothing new: kept, Old lives",
          (old in g.board, len(opp.deck.hand)), (True, 1))

    g, opp, old = game()
    fire(g, opp)
    alive = old in g.board
    OPP.held_answer_window(g, "end")
    check("D Old alive until the end window, which kills it",
          (alive, old in g.board), (True, False))

    g, opp, old = game()
    fire(g, opp)
    big = body("Big", 9.0)
    g.board.append(big)
    piece = body("Piece", 1.0)
    g.board.append(piece)
    OPP.held_answer_window(g, "combo", pieces=[piece])
    check("E the combo window kills its piece, not the top threat",
          (piece in g.board, big in g.board), (False, True))

    g, opp, old = game()
    good = body("Good", 9.0)
    g.board.append(good)
    cast(g, opp)
    check("G a target at or above the bar is answered now, not held",
          (good in g.board, g.m["answers_held"]), (False, 0))
    return set(FAIL)


def main() -> int:
    global EXTRA_CFG
    if not MUTATE:
        print("§0z221 A6: held answers\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real = OPP.held_answer_window

    def combat_as_end(g, when, pieces=()):
        return real(g, "end" if when == "combat" else when, pieces)

    def end_does_nothing(g, when, pieces=()):
        if when == "end":
            return None
        return real(g, when, pieces)

    muts = {
        "no window casts": ({"B", "D", "E"}, {}, [
            (OPP, "held_answer_window", lambda g, when, pieces=(): None)]),
        "the combat window spends like the end step": ({"C"}, {}, [
            (OPP, "held_answer_window", combat_as_end)]),
        "the end window casts nothing": ({"D"}, {}, [
            (OPP, "held_answer_window", end_does_nothing)]),
        "held_answer_bar=99": ({"B", "G"}, {"held_answer_bar": 99}, []),
    }
    bad = 0
    for label, (want, cfg, patches) in muts.items():
        print(f"-- {label}")
        EXTRA_CFG = {**BASE, **cfg}
        saved = [(obj, name, getattr(obj, name)) for obj, name, _ in patches]
        for obj, name, val in patches:
            setattr(obj, name, val)
        try:
            broke = run_cases()
        finally:
            EXTRA_CFG = dict(BASE)
            for obj, name, val in saved:
                setattr(obj, name, val)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

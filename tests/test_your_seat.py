#!/usr/bin/env python3
"""Who goes first, and what the table reads off the pod's real cards (§0z359,
§0z362).

    python -m tests.test_your_seat
    python -m tests.test_your_seat --mutate    # 8 mutations, exact

CASES
  A  the seat is rolled: over 200 games each of the four, near a quarter each,
     and the same for both lists of a pair; a number sets it
  B  from seat s the last s opponents have had a turn before your first: a
     land, a card drawn, a row of mana; the rest have not
  C  their kills and their pieces come a round sooner, the others' do not;
     nobody attacks before their second turn
  D  a pod with no real decks starts after you, as it was written to
  E  its lands: what a reader of them asks for on your turn and on its own is
     what it has, whichever seat you took
  F  a rival's threat: its creatures' power and what its cards score, its
     kill's pieces with them; a mana rock is none; off, the clock's
  G  Arasta hears the instant a deck casts and not its creature

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  you always go first                          -> A, B, C
  nobody plays before you                      -> B
  their clocks do not move                     -> C
  the pod before plays too                     -> D
  an opponent's row is the round's             -> E
  every rival is as scary as the clock says    -> F
  a kill's piece frightens nobody              -> F
  a cast is a kind, not a card                 -> G
The first two were written with E too: a reader and its rows then agree on a
turn nobody had, which is all E asks. G cast its instant as "spot", a kind the
old share knows; it is "spell" now.
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.rendmaw as RM
from edhmc.experiment import POD_PRE_0Z348
from tests import test_pod_colours as C
from tests import test_pod_decks as T

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def started(seed=1, **cfg):
    """A game whose opponents before you have had their first turn, and what
    each opponent's clock was before."""
    g = T.pod(seed=seed, **{"pod_card_kills": False, **cfg})     # §0z374
    clock = [(o.kill_turn, list(o.piece_lands)) for o in g.opponents]
    EN.seal_rng(g)
    OPP.before_your_first_turn(g)
    return g, clock


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- A
    n = [0] * 4
    for s in range(200):
        n[int(started(s)[0].m["your_seat"])] += 1
    g = T.lorehold()
    EN.seal_rng(g)
    OPP.before_your_first_turn(g)
    check("A the seat", (min(n) > 30, max(n) < 75,
                         started(1)[0].m["your_seat"] == g.m["your_seat"],
                         [int(started(s, your_seat=2)[0].m["your_seat"])
                          for s in range(3)]), (True, True, True, [2] * 3))

    # -- B, C
    turns, clocks, attacks = [], [], 0
    for seat in range(4):
        for s in range(20):
            g, was = started(s, your_seat=seat)
            turns.append([len(o.mana_rows) - 1 for o in g.opponents]
                         == [int(k >= 3 - seat) for k in range(3)])
            # A clock no longer than 1 cannot come sooner than round 0.
            clocks.append([(a - o.kill_turn, [x - y for x, y in zip(
                b, o.piece_lands)]) for (a, b), o in zip(was, g.opponents)
                if not o.clock_fired]
                == [(int(k >= 3 - seat), [int(k >= 3 - seat)] * len(o.pieces))
                    for k, o in enumerate(g.opponents) if not o.clock_fired])
            attacks += g.m["pod_attack_damage"] + g.m["pod_attacks"]
    check("B who has had a turn", all(turns), True)
    check("C whose clock is sooner", (all(clocks), attacks), (True, 0))

    # -- D
    g, was = started(3, your_seat=3, **{k: v for k, v in POD_PRE_0Z348.items()
                                        if k != "your_seat"})
    check("D the pod before", ([o.kill_turn for o in g.opponents],
                               g.m["your_seat"]), ([k for k, _p in was], 0))

    # -- E
    got = []
    for seat in (0, 3):
        g, _was = started(2, your_seat=seat)
        g.board, g.turn = EN.Board(), 1
        for turn in (1, 2, 3):
            g.turn = turn
            got.append([OPP.pod_lands(g, o, turn - 1) == o.deck.lands
                        for o in g.opponents])
            for i, o in enumerate(g.opponents):
                g.pod_seat = i
                PD.untap(g, o)
                PD.main1(g, i)
                # A ramp spell after the row is the next row's.
                got.append(OPP.pod_lands(g, o, turn)
                           == o.mana_rows[-1].lands)
            g.pod_seat = None
            for o in g.opponents:
                o.mana_rows[-1] = o.mana_rows[-1]._replace(
                    lands=float(o.deck.lands))
        got.append(sum(o.deck.lands for o in g.opponents) >= 3)
    check("E its lands", all(all(x) if isinstance(x, list) else x
                             for x in got), True)

    # -- F
    g, o = T.game(perms=["Sol Ring", "Phyrexian Arena"],
                  bodies=["Llanowar Elves"], pod_card_kills=False)
    plain = C.beast("Plain", p=4, t=4, mv=2)
    C.onto(o, plain)
    engine = PD.BUSY_THREAT + 3 * PD.BUSY_THREAT_PER_MV
    got = [round(OPP.rival_threat(g, o) - (1 + 4 + 4 * 0.8 + engine), 6)]
    piece = o.pieces[0]._replace(mv=2, body=None)
    o.pieces, o.piece_lands = (piece,), [1]
    before = OPP.rival_threat(g, o)
    o.piece_lands = [99]
    got.append(round(before - OPP.rival_threat(g, o)
                     - PD.BUSY_THREAT - 2 * PD.BUSY_THREAT_PER_MV, 6))
    g, o = T.game(pod_threat_from_board=False)
    got.append(OPP.rival_threat(g, o) == OPP.opponent_threat(o, 6))
    check("F a rival's threat", got, [0, 0, True])

    # -- G
    got = []
    for name in ("Swords to Plowshares", "Llanowar Elves"):
        g, o = T.game(hand=[name], lands=5)
        g.board.append(T.yours(name="Arasta of the Endless Web"))
        g.pod_seat = 0
        OPP.pod_cast(g, o, "spell" if name[0] == "S" else "body", None,
                     T.CARD[name])
        got.append(int(g.m["arasta_pod_spiders"]))
    check("G a real card is heard", got, [1, 0])
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    real_first, real_round = OPP.before_your_first_turn, OPP._pod_seat_round
    real_cast, real_row = OPP.pod_cast, OPP.pod_mana_row

    def first(g):
        g.cfg = dict(g.cfg, your_seat=0)
        real_first(g)

    def clocks(g):
        was = [(o.kill_turn, list(o.piece_lands)) for o in g.opponents]
        real_first(g)
        for o, (k, p) in zip(g.opponents, was):
            o.kill_turn, o.piece_lands = k, p

    def anyone(g):
        for o in g.opponents:
            o.kill_turn -= 1
        real_first(g)
        if g.opponents[0].deck is not None:
            for o in g.opponents:
                o.kill_turn += 1

    def round_row(g, o, t=None):
        ahead, o.ahead = o.ahead, 0
        try:
            return real_row(g, o, t) if t is not None else real_row(g, o)
        finally:
            o.ahead = ahead
    muts = {
        "you always go first": ({"A", "B", "C"}, [
            (OPP, "before_your_first_turn", first)]),
        "nobody plays before you": ({"B"}, [
            (OPP, "_pod_seat_round", lambda g, before_act=None, seats=None:
             None if seats is not None else real_round(g, before_act))]),
        "their clocks do not move": ({"C"}, [
            (OPP, "before_your_first_turn", clocks)]),
        "the pod before plays too": ({"D"}, [
            (OPP, "before_your_first_turn", anyone)]),
        "an opponent's row is the round's": ({"E"}, [
            (OPP, "pod_mana_row", round_row)]),
        "every rival is as scary as the clock says": ({"F"}, [
            (OPP, "rival_threat",
             lambda g, o: OPP.opponent_threat(o, OPP.pod_turn(g)))]),
        "a kill's piece frightens nobody": ({"F"}, [
            (PD, "piece_threat", lambda p: 0.0)]),
        "a cast is a kind, not a card": ({"G"}, [
            (OPP, "pod_cast", lambda g, o, what, piece=None, card=None:
             real_cast(g, o, what, piece))]),
    }
    roll = RM.EN.crn_random
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        old = [(w, n, getattr(w, n)) for w, n, _f in patches]
        for w, n, f in patches:
            setattr(w, n, f)
        try:
            broke = run_cases()
        finally:
            for w, n, f in old:
                setattr(w, n, f)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    assert RM.EN.crn_random is roll
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""§0z179: the pod's round as three turns, in seat order.

    python -m tests.test_pod_seat_turns
    python -m tests.test_pod_seat_turns --mutate   # 4 mutations, exact sets

Each opponent takes its turn whole, in seat order (`opponents.pod_phase`,
500.1): main 1 (its removal), combat (its attack at you, its goaded Birds),
main 2 (its creatures are cast), end step; the round closes with your held
answers. Each case drives the real `pod_phase` on a karlov game at pod turn
5, each opponent with two creatures, a land and a Llanowar Elves in hand,
with the per-seat functions wrapped to record what ran, in order.

CASES
  A  three living opponents: removal, chip, goad, main 2, end for seat 0,
     then seat 1, then seat 2, then the held answers
  B  `before_act` (karlov's `opponent_activity`) runs ONCE, in seat 0's
     main phase, before its removal
  D  an eliminated opponent takes no turn: no step of seat 1 runs
  E  a game that ends in seat 0's combat ends the round: nothing runs after
  F  each seat's attack reads the board it STARTED its turn with -- its own
     main phase 2 comes after
  H  `g.pod_seat` names the seat whose step is running, and is None after
  I  before pod turn 3 too, each seat casts and has its end step (513.1,
     §0z185)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the seats go round in reverse order           -> A, B
  each seat casts before its combat too         -> A, F, I
  an eliminated player keeps its seat           -> D
  a finished game does not end the round        -> E

UNMUTATED (§0z15): H (`g.pod_seat` is set inside the round itself).
"""
import sys

import edhmc.karlov as KV
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []

DECK, CMD = build_pending("karlov")
# (module, function, the word the log says)
STEPS = ((PD, "removal", "removal"), (OPP, "chip_damage_seat", "chip"),
         (OPP, "goaded_combat", "goad"), (PD, "main2", "grow"),
         (OPP, "pod_end_step_hook", "end"),
         (OPP, "end_step_answers", "answers"))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(turn=5):
    g = P.quiet(KV.KarlovGame(list(DECK), CMD,
                              dict(DEFAULT_CFG, watch=frozenset()), 1))
    for o in g.opponents:
        P.field(o, P.body(1, 1), P.body(1, 1))
        P.holds(o, "Llanowar Elves", lands=1)
    g.opening_hand()
    g.turn = turn
    return g


def run_round(g, activity=False, on_chip=None):
    """`pod_phase` with every per-seat step recorded. Returns (log, seats,
    boards): `log` the steps as "name seat", `seats` whether `g.pod_seat`
    named the step's seat, `boards` each seat's creatures as its turn began
    (its untap step) and as it attacked."""
    log, seats, boards = [], [], {"start": {}, "chip": {}}
    real = {(m, n): getattr(m, n) for m, n, _ in STEPS}
    real[OPP, "pod_untap"] = OPP.pod_untap

    def untap(gg, seat):
        real[OPP, "pod_untap"](gg, seat)
        boards["start"][seat] = gg.opponents[seat].creatures

    def wrap(module, name, word):
        def rec(*a, **kw):
            gg = a[0]
            if name == "main2":
                seat = gg.opponents.index(a[1])
            elif name == "goaded_combat":
                seat = kw.get("seat")
            elif name == "end_step_answers":
                seat = None
            else:
                seat = a[1]
            if name == "chip_damage_seat":
                boards["chip"][seat] = gg.opponents[seat].creatures
            log.append(f"{word} {seat}")
            if seat is not None:
                seats.append(getattr(gg, "pod_seat", None) == seat)
            out = real[module, name](*a, **kw)
            if name == "chip_damage_seat" and on_chip is not None:
                on_chip(gg, seat)
            return out
        return rec

    before_act = (lambda gg: log.append("activity")) if activity else None
    for m, n, word in STEPS:
        setattr(m, n, wrap(m, n, word))
    OPP.pod_untap = untap
    try:
        OPP.pod_phase(g, before_act=before_act)
    finally:
        for (m, n), f in real.items():
            setattr(m, n, f)
    return log, seats, boards


def seat_steps(i):
    return [f"{x} {i}" for x in ("removal", "chip", "goad", "grow", "end")]


def run_cases():
    PASS.clear()
    FAIL.clear()

    g = game()
    log, seats, boards = run_round(g)
    check("A seat 0, 1, 2 each whole, then the held answers",
          log, seat_steps(0) + seat_steps(1) + seat_steps(2) + ["answers None"])

    g = game()
    log, _, _ = run_round(g, activity=True)
    check("B before_act once, in seat 0's main phase, before its removal",
          (log.count("activity"), log[:2]), (1, ["activity", "removal 0"]))

    g = game()
    g.opponents[1].alive = False
    g.opponents[1].life = 0.0
    log, _, _ = run_round(g)
    check("D an eliminated opponent takes no turn",
          [x for x in log if x.endswith(" 1")], [])

    g = game()

    def lose(gg, seat):
        if seat == 0:
            gg.result = "loss"
    log, _, _ = run_round(g, on_chip=lose)
    check("E a game that ends in seat 0's combat ends the round",
          (log[-1] if log else None, "answers None" in log),
          ("chip 0", False))

    g = game()
    log, _, boards = run_round(g)
    check("F each seat attacks with the board it started its turn with",
          (len(boards["chip"]) == 3
           and all(boards["chip"][i] == boards["start"][i] for i in range(3))),
          True)

    g = game()
    log, seats, _ = run_round(g)
    check("H g.pod_seat names the running seat, None after",
          (bool(seats) and all(seats), getattr(g, "pod_seat", None)),
          (True, None))

    g = game(turn=2)
    log, _, _ = run_round(g)
    check("I before pod turn 3: three second main phases, three end steps",
          (sum(x.startswith("grow") for x in log),
           sum(x.startswith("end") for x in log)), (3, 3))
    return set(FAIL)


def reverse_seats(g):
    for i in reversed(range(len(g.opponents))):
        yield i, g.opponents[i], False


def kept_seats(g):
    for i, o in enumerate(g.opponents):
        o.alive = True
        yield i, o, False


def cast_first(g, opp):
    PD.main2(g, opp)                 # looked up here, so the case records it


def main() -> int:
    if not MUTATE:
        print("§0z179: the pod's round as three turns, in seat order\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "the seats go round in reverse order":
            ({"A", "B"}, OPP, "seat_turns", reverse_seats),
        "each seat casts before its combat too":
            ({"A", "F", "I"}, PD, "haste", cast_first),
        "an eliminated player keeps its seat":
            ({"D"}, OPP, "seat_turns", kept_seats),
        "a finished game does not end the round":
            ({"E"}, OPP, "game_over", lambda g: False),
    }
    bad = 0
    for label, (want, module, name, fn) in muts.items():
        print(f"-- {label}")
        real = getattr(module, name)
        setattr(module, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(module, name, real)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

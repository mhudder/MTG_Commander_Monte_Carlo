#!/usr/bin/env python3
"""Two loops of your creatures (§0z386, item 69): Shilgengar's Giada +
Twilight Shepherd, and Azusa's Ashaya + Quirion Ranger.

    python -m tests.test_creature_loops
    python -m tests.test_creature_loops --mutate   # 6 mutations, exact sets

CASES
  A  Persist (702.79a, 704.5q): alone, a Shepherd returns once and then dies;
     with Giada out it returns every time, for her counters cancel the -1/-1
  B  Mid-wipe Giada counts for nothing: she may be dying too
  C  Giada, Shepherd, Viscera Seer and Zulaport Cutthroat: the loop wins
  D  NEIGHBOUR: no Giada, no loop; no outlet, no loop
  E  with only Shilgengar to feed it stops at two ultimates' Blood
  F  Ashaya, the Ranger and a creature that is not summoning sick: 40 passes,
     40 landfalls, 40 Beasts from Rampaging Baloths, the Ranger still out
  G  NEIGHBOUR: no loop without Ashaya, with the helper summoning sick
     (302.6), or with no landfall payoff
  H  a Ranger countered goes to the graveyard, and the loop ends

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  persist once for good (the old rule)          -> A, C, E
  Giada counts in a wipe                        -> B
  the Shepherd's loop never runs                -> C, E
  the Ranger's loop never runs                  -> F, H
  a sick creature taps for {G}                  -> G
  the pod counters nothing                      -> H

UNMUTATED (§0z15): D is the loop's own conditions, read one by one.
"""
import sys

from edhmc import azusa as AZ
from edhmc import opponents as OPP
from edhmc import shilgengar as SH
from edhmc.engine import begin_game
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests._pod import known

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
LISTS = {d: build_pending(d) for d in ("azusa", "shilgengar")}
GAMES = {"azusa": AZ.AzusaGame, "shilgengar": SH.ShilgengarGame}
SHEP, GIADA = "Twilight Shepherd", "Giada, Font of Hope"
ASHAYA, RANGER = "Ashaya, Soul of the Wild", "Quirion Ranger"


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(deck, *names, sick=(), **cfg):
    """An empty board, these cards on it, and a pod that holds no answer."""
    begin_game()
    cards, cmd = LISTS[deck]
    g = GAMES[deck](cards, cmd, dict(DEFAULT_CFG, turns=20, **cfg), 7)
    g.board.clear()
    g.hand.clear()
    g.turn = 6
    by = known(deck)
    for n in names:
        g.library[:] = [c for c in g.library if c is not by[n]]
        g.make_permanent(by[n], sick=n in sick)
    return g


def out(g, name):
    return next((p for p in g.board if p.card.name == name), None)


def deaths_survived(g, k=3):
    n = 0
    for _ in range(k):
        OPP.destroy(g, out(g, SHEP), destroys=True)
        if out(g, SHEP) is None:
            break
        n += 1
    return n


def quiet(fn, counter=False):
    """`fn` with the pod's windows shut, or a counterspell on every cast."""
    window, held = OPP.held_answer_window, OPP.countered
    OPP.held_answer_window = lambda *a, **k: None
    OPP.countered = COUNTER if counter else (lambda *a, **k: False)
    try:
        return fn()
    finally:
        OPP.held_answer_window, OPP.countered = window, held


def COUNTER(*a, **k):
    return True


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("A persist: once alone, every time with Giada",
          (deaths_survived(game("shilgengar", SHEP)),
           deaths_survived(game("shilgengar", GIADA, SHEP))), (1, 3))

    g = game("shilgengar", GIADA, SHEP)
    with OPP.simultaneous(g):
        OPP.destroy(g, out(g, SHEP), destroys=True)
    check("B mid-wipe: back with the -1/-1 counter alone",
          out(g, SHEP).counters, -1)

    g = game("shilgengar", GIADA, SHEP, "Viscera Seer", "Zulaport Cutthroat")
    quiet(g.shepherd_loop)
    check("C a free outlet and a drain win", g.result, "win")

    got = []
    for names in ((SHEP, "Viscera Seer", "Zulaport Cutthroat"),
                  (GIADA, SHEP, "Zulaport Cutthroat")):
        g = game("shilgengar", *names)
        got.append(quiet(g.shepherd_loop))
    check("D without Giada, or an outlet: no loop", got, [0, 0])

    g = game("shilgengar", GIADA, SHEP)
    g.commander_cast = True
    n = quiet(g.shepherd_loop)
    check("E Blood alone: it stops at 12 or a little over",
          (n > 0, 12 <= g.blood_total() < 20), (True, True))

    board = (ASHAYA, RANGER, "Eternal Witness", "Rampaging Baloths")
    g = game("azusa", *board)
    # Baloths entered as a land under Ashaya in the setup, and saw itself.
    before = g.m["landfall_triggers"]
    beasts = sum(1 for p in g.board if p.card.name == "Beast token")
    n = quiet(g.ranger_loop)
    check("F 40 passes, 40 landfalls, 40 Beasts, the Ranger out",
          (n, g.m["landfall_triggers"] - before,
           sum(1 for p in g.board if p.card.name == "Beast token")
           - beasts,
           out(g, RANGER) is not None), (40, 40, 40, True))

    got = []
    for names, sick in (
            (board[1:], ()),
            (board, (ASHAYA, "Eternal Witness", "Rampaging Baloths")),
            (board[:3], ())):
        g = game("azusa", *names, sick=sick)
        got.append(quiet(g.ranger_loop))
    check("G no Ashaya, a sick helper, no payoff: no loop", got, [0, 0, 0])

    g = game("azusa", *board)
    n = quiet(g.ranger_loop, counter=True)
    check("H countered: one pass, the Ranger in the graveyard",
          (n, out(g, RANGER), any(c.name == RANGER for c in g.graveyard)),
          (1, None, True))
    return set(FAIL)


class Patch:
    def __init__(self, obj, attr, value):
        self.obj, self.attr, self.value = obj, attr, value

    def __enter__(self):
        self.old = getattr(self.obj, self.attr)
        setattr(self.obj, self.attr, self.value)

    def __exit__(self, *a):
        setattr(self.obj, self.attr, self.old)


REAL_PERSIST = SH.ShilgengarGame.shepherd_persists
REAL_GIADA = SH.ShilgengarGame.giada_counters
REAL_LOOP = AZ.AzusaGame.ranger_loop


def _once(self, perm):
    done = self.__dict__.setdefault("once", [])
    if any(p is perm for p in done):
        return False
    back = REAL_PERSIST(self, perm)
    if back:
        done.append(out(self, SHEP))
    return back


def _giada_always(self, card):
    dying, self.dying = getattr(self, "dying", None), None
    try:
        return REAL_GIADA(self, card)
    finally:
        self.dying = dying


def _sick_taps(self):
    for p in self.board:
        p.sick = False
    return REAL_LOOP(self)


MUTATIONS = {
    "persist once for good": (SH.ShilgengarGame, "shepherd_persists", _once,
                              {"A", "C", "E"}),
    "Giada counts in a wipe": (SH.ShilgengarGame, "giada_counters",
                               _giada_always, {"B"}),
    "the Shepherd's loop never runs": (SH.ShilgengarGame, "shepherd_loop",
                                       lambda self: 0, {"C", "E"}),
    "the Ranger's loop never runs": (AZ.AzusaGame, "ranger_loop",
                                     lambda self: 0, {"F", "H"}),
    "a sick creature taps for {G}": (AZ.AzusaGame, "ranger_loop", _sick_taps,
                                     {"G"}),
    "the pod counters nothing": (sys.modules[__name__], "COUNTER",
                                 lambda *a, **k: False, {"H"}),
}


def main() -> int:
    if not MUTATE:
        print("Giada and the Shepherd, Ashaya and the Ranger\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    good = 0
    for label, (obj, attr, value, want) in MUTATIONS.items():
        with Patch(obj, attr, value):
            broke = run_cases()
        ok = broke == want
        good += ok
        print(f"   {label}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    n = len(MUTATIONS)
    print(f"{good} passed, {n - good} failed ({n} mutations, exact sets)")
    return 0 if good == n else 1


if __name__ == "__main__":
    sys.exit(main())

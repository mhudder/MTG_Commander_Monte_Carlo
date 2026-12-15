#!/usr/bin/env python3
"""The dice rules (`edhmc/dice.py`, CR 706) and Mr. House's engine (§0z325).

    python -m tests.test_house
    python -m tests.test_house --mutate   # 6 mutations, exact sets

CASES
  A  Barbarian Class: one more die thrown, the lowest ignored (706.6)
  B  an ignored die never happened: a roll of n dice returns n results
  C  Mr. House: a 3 makes nothing, a 4 a Robot, a 6 a Robot and a Treasure
  D  CRN: the base dice are the same with Barbarian Class out or not; its
     extra die comes from its own stream, and the kept dice are the top n
  E  Night Shift: a 3 becomes a 4 for 1 life with Mr. House out, once a turn
  F  the token path: Xorn, then Academy Manufactor, then Anointed
     Procession -- one Treasure is four of each; one Clue is 4/2/2
  G  Mr. House's activation: one die plus one per Treasure spent
  H  the token cap holds for Treasures as for creatures (Delina + Mondrak)
  I  Jan Jansen sacrifices the smallest artifact creature token for two
     Treasures; Xorn and Academy Manufactor make that three of each (§0z327)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the replacement adds no die (`extra_dice` 0)            -> A, D
  the ignored die is kept and triggers (all thrown kept)  -> A, B, D
  Mr. House triggers on 5 or higher, not 4                -> C, E
    (written as C alone before the first run. E broke too, and should:
    Night Shift's gate is read off the same constant, `die_gates`, so a
    3 is no longer worth raising. The expectation was wrong, not the code.)
  Night Shift is not once a turn                          -> E
  the activation spends no Treasure (`house_treasure_dice` off) -> G
  Jan Jansen never activates (`jan_mode` "off")            -> I

UNMUTATED (§0z15): F and H pin `HouseGame.tokens`, which no mutation here
touches; F's order is its own assertion (4/4/4 and 4/2/2 differ from every
other order of the three replacements).
"""
import sys

from edhmc import dice as D
from edhmc import house as H
from edhmc.decks.house_v1 import build
from edhmc.engine import begin_game
from edhmc.experiment import DEFAULT_CFG
from edhmc.saga import TREASURE, CLUE, FOOD

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = build()
CARD = {c.name: c for c in DECK}
CARD[CMD.name] = CMD


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(*names, seed=7, **cfg):
    """A game on turn 3 with an empty board, these permanents on it."""
    begin_game()
    g = H.HouseGame(DECK, CMD, dict(DEFAULT_CFG, turns=20, **cfg), seed)
    g.board.clear()
    g.hand.clear()
    g.turn = 3
    for n in names:
        g.make_permanent(CARD[n], sick=False)
    return g


def count(g, card):
    return sum(1 for p in g.board if p.card is card)


def robots(g):
    return count(g, H.ROBOT)


def run_cases():
    PASS.clear()
    FAIL.clear()
    g = game("Barbarian Class")
    rs = g.roll(6, 2, "a")
    check("A Barbarian Class: three thrown, one ignored, two kept",
          (g.m["dice_thrown"], g.m["dice_ignored"], len(rs)), (3, 1, 2))

    g = game(CMD.name, "Barbarian Class", "Wyll, Blade of Frontiers")
    rs = g.roll(6, 1, "b")
    check("B one die asked for, one result and at most one Robot",
          (len(rs), robots(g) <= 1), (1, True))

    g = game(CMD.name)
    g.on_dice_rolled([3, 4, 6], "c")
    check("C 3 nothing, 4 a Robot, 6 a Robot and a Treasure",
          (robots(g), count(g, TREASURE)), (2, 1))

    # D: find a seed whose extra die beats a base die, so keeping the top
    # two differs from keeping the base two.
    for seed in range(1, 200):
        plain = game(seed=seed)
        base = D.throw(plain, 6, 2, "d")
        probe = game(seed=seed)
        extra = 1 + probe.crn.randrange("die:d:extra", 6)
        if extra > min(base):
            break
    withc = game("Barbarian Class", seed=seed)
    kept = D.throw(withc, 6, 2, "d")
    top = sorted(base + [extra], reverse=True)[:2]
    check("D same base dice; the extra its own stream; the top two kept",
          sorted(kept), sorted(top))

    g = game(CMD.name, D.NIGHT_SHIFT)
    life = g.your_life
    first = D.nudge(g, [3])
    second = D.nudge(g, [3])
    check("E a 3 becomes a 4 for 1 life, once a turn",
          (first, second, life - g.your_life), ([4], [3], 1))

    g = game("Xorn", "Academy Manufactor", "Anointed Procession")
    g.tokens(TREASURE, 1)
    t1 = (count(g, TREASURE), count(g, CLUE), count(g, FOOD))
    g = game("Xorn", "Academy Manufactor", "Anointed Procession")
    g.tokens(CLUE, 1)
    t2 = (count(g, TREASURE), count(g, CLUE), count(g, FOOD))
    check("F Xorn, Manufactor, Procession: 4/4/4 from a Treasure, "
          "4/2/2 from a Clue", (t1, t2), ((4, 4, 4), (4, 2, 2)))

    g = game(CMD.name, "Plains", "Plains", "Swamp", "Mountain")
    g.tokens(TREASURE, 2)
    g.house_activation()
    check("G the activation: two Treasures spent, three dice",
          (g.m["house_activations"], g.m["house_treasure_dice"],
           g.m["dice_rolled"]), (1, 2, 3))

    g = game(token_cap=10)
    g.tokens(TREASURE, 50)
    g.tokens(H.ROBOT, 50)
    check("H 10 Treasures and 10 Robots under a cap of 10",
          (count(g, TREASURE), robots(g)), (10, 10))

    g = game("Jan Jansen, Chaos Crafter", "Xorn", "Academy Manufactor")
    g.tokens(H.ROBOT, 1)
    g.tokens(H.CONSTRUCT, 1)
    g.jan_jansen()
    check("I Jan: the Construct, not the Robot, for 3 Treasures, Clues, Food",
          (count(g, H.CONSTRUCT), robots(g), count(g, TREASURE),
           count(g, CLUE), count(g, FOOD)), (0, 1, 3, 3, 3))
    return set(FAIL)


def _keep_all(g, sides, n, source, keep=None):
    stream = f"die:{source}"
    natural = [1 + g.crn.randrange(stream, sides) for _ in range(n)]
    natural += [1 + g.crn.randrange(stream + ":extra", sides)
                for _ in range(D.extra_dice(g))]
    g.m["dice_thrown"] += len(natural)
    return natural


class Patch:
    def __init__(self, obj, attr, value):
        self.obj, self.attr, self.value = obj, attr, value

    def __enter__(self):
        self.old = getattr(self.obj, self.attr)
        setattr(self.obj, self.attr, self.value)

    def __exit__(self, *a):
        setattr(self.obj, self.attr, self.old)


MUTATIONS = {
    "the replacement adds no die": (D, "extra_dice", lambda g: 0, {"A", "D"}),
    "the ignored die is kept and triggers": (D, "throw", _keep_all,
                                             {"A", "B", "D"}),
    "Mr. House triggers on 5 or higher": (H, "ROBOT_AT", 5, {"C", "E"}),
    "Night Shift is not once a turn": (D, "nudge_key", lambda g: object(),
                                       {"E"}),
    "the activation spends no Treasure": (DEFAULT_CFG, "house_treasure_dice",
                                          False, {"G"}),
    "Jan Jansen never activates": (DEFAULT_CFG, "jan_mode", "off", {"I"}),
}


def main() -> int:
    if not MUTATE:
        print("CR 706 and Mr. House\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    good = 0
    for label, (obj, attr, value, want) in MUTATIONS.items():
        if obj is DEFAULT_CFG:
            DEFAULT_CFG[attr] = value
            try:
                broke = run_cases()
            finally:
                del DEFAULT_CFG[attr]
        else:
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

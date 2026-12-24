#!/usr/bin/env python3
"""§0z237 (queue item 50): what the pod's answers cost it.

    python -m tests.test_pod_spending
    python -m tests.test_pod_spending --mutate   # 3 mutations, exact sets

Each case: a rendmaw game on emptied opponents, your battlefield set by
hand, opponent 0 holding the one card the case names with 10 lands untapped,
and its removal run (`pod_decks.removal`). A case reads what was charged.

CASES
  C  a wrath is charged its mana value: Wrath of God, 10 -> 6
  D  spot removal aimed at a RIVAL's creature is charged too: Vindicate,
     10 -> 7
  E  spot removal at you, at Roaming Throne (ward {2}): the spell and the
     ward, 3 + 2 -- 10 -> 5
  F  a HELD answer (an instant that waits) is not charged: 10 stays 10
  H  a deficit stops at 0 and is counted: 2 mana, 5 spent -> 0, overspent 3

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  an answer costs nothing               -> C, D, E
  a paid ward is not charged            -> E
  a deficit is not clamped              -> H

UNMUTATED (§0z15): F, a rule no mutation here touches (`test_pod_decks` G
pins that it waits).
"""
import random
import sys

import edhmc.engine as EN
import edhmc.opponents as O
import edhmc.pod_decks as PD
import edhmc.rendmaw as RM_
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(*hand, mine=(), **cfg):
    deck, cmd = RM.build()
    g = P.quiet(RM_.Game(list(deck), cmd, {**DEFAULT_CFG, **cfg},
                         random.Random(1), seed_for_pod=1))
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.commander_cast = True
    g.turn, g.pod_seat = 6, 0
    for name in mine:
        card = (next(c for c in g.library if c.name == name)
                if name != "Beast" else
                EN.Card(name="Beast", types=frozenset({"Creature"}),
                        cost={"gen": 6}, power=6, toughness=6))
        g.board.append(EN.Permanent(card=card, sick=False))
    return g, P.holds(g.opponents[0], *hand, lands=10)


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, o = game("Wrath of God", mine=("Beast", "Beast"))
    PD.removal(g, 0)
    check("C a wrath: its 4",
          (g.m["pod_spent_wipe"], o.mana_left, len(g.board)), (4.0, 6.0, 0))

    g, o = game("Vindicate")
    P.field(g.opponents[1], "Grave Titan")
    PD.removal(g, 0)
    check("D spot removal at a rival: 3",
          (g.m["pod_spent_spot"], o.mana_left,
           len(g.opponents[1].bodies)), (3.0, 7.0, 0))

    g, o = game("Vindicate", mine=("Roaming Throne",), pod_answer_bar=0.1)
    PD.removal(g, 0)
    check("E at you, through Roaming Throne's ward {2}: 3 + 2, 10 -> 5",
          (g.m["ward_paid"], o.mana_left, len(g.board)), (1, 5.0, 0))

    g, o = game("Swords to Plowshares", mine=("Blood Artist",),
                pod_answer_bar=0.1, held_answer_bar=99.0)
    PD.removal(g, 0)
    check("F a held answer is not charged",
          (g.m["answers_held"], o.mana_left, len(g.board)), (1, 10.0, 1))

    g, o = game()
    o.mana_left = 2.0
    O.pod_spend(g, o, 5.0, "body")
    check("H a deficit stops at 0 and is counted",
          (o.mana_left, g.m["pod_overspent"], g.m["pod_overspend_events"]),
          (0.0, 3.0, 1))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z237: what the pod's answers cost it\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real = PD.spend_answer
    muts = {
        "an answer costs nothing": (
            {"C", "D", "E"}, PD, "spend_answer",
            lambda g, o, card, cost, what: real(g, o, card, 0, what)),
        "a paid ward is not charged": (
            {"E"}, O, "charge_ward", lambda g, o, n: None),
        "a deficit is not clamped": (
            {"H"}, O, "POD_SPEND_CLAMP", False),
    }
    bad = 0
    for label, (want, module, name, val) in muts.items():
        print(f"-- {label}")
        saved = getattr(module, name)
        setattr(module, name, val)
        try:
            broke = run_cases()
        finally:
            setattr(module, name, saved)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

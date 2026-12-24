#!/usr/bin/env python3
"""§0z238 (queue item 50, step 3): Ghostly Prison and Propaganda paid from
the pod's mana, by the owner's rule.

    python -m tests.test_pod_tax
    python -m tests.test_pod_tax --mutate   # 4 mutations, exact sets

`taxed_attack` (which declared attackers the pod pays for) is called
directly on values a case names, with a tax of {2} and your life as the case
says. An attack that would kill you pays by `pod_kills.paid_for`
(tests/test_combat_kills.py, F).

CASES
  A  `got_through`: a 6-power trampler blocked by a 2-toughness body gets 4
     through (702.19b); unblocked, its power; blocked without trample, 0
  B  not lethal, mana 10: values 1, 3, 2 -- pays for the 3 and the 2 (each
     worth {2} at 1.0 damage a mana), not the 1
  C  the same with mana 2: one attacker, the strongest
  D  lethal, life 4, values 3, 1.5, 1, mana 4: pays for the 3 and the 1.5
     (4.5 covers 4) -- the 1.5 is below the bar, and lethal pays anyway
  E  lethal but mana 2: the two cannot be afforded, so the bar's rule: the 3
  F  `tax_damage_per_mana` 2.0: a 3 is not worth {2} (the bar is 4): nothing
  H4 your 15 life, 10 mana and ONE blocker of yours: alone, each of five
     10/10s is blocked (value 0); planned as a group, the blocker takes one,
     so THREE are lethal -- it pays for three

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no lethal exception (lethal_subset finds none)  -> D, H4
  the bar ignored (tax_damage_per_mana 0)          -> B, F
  the mana ignored (TAX_NEEDS_MANA False)          -> C, E
  lethal judged alone (LETHAL_JOINT False)         -> H4

The lethal test plans your blocks of the GROUP (§0z238): summing each
attacker's damage alone pays for too few, or for none where every attacker
is blocked alone. H4 and the LETHAL_JOINT mutation pin that.

UNMUTATED (§0z15): A is 702.19b's arithmetic.
"""
import random
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM
import edhmc.opponents as O
from edhmc.decks import tivit_v1 as TV
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA_CFG = {}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


class G:
    """Just what `taxed_attack` and `lethal_subset` read."""

    def __init__(self, life, **cfg):
        self.your_life = life
        self.cfg = {**DEFAULT_CFG, **cfg, **EXTRA_CFG}


def run_cases():
    PASS.clear()
    FAIL.clear()

    big = O._Atk(0, ("x", 0), 6, 6, False, False, True, False, False, False,
                 False, 4.0, False)
    plain = big._replace(trample=False)
    g0 = RM.Game(list(TV.build()[0]), TV.build()[1], dict(DEFAULT_CFG),
                 random.Random(1), seed_for_pod=1)
    wall = next(c for c in g0.library if c.is_creature and c.toughness == 2)
    small = EN.Permanent(card=wall, sick=False)

    two = O._Blk(small, 2, 2, False, False, 0.0)
    check("A 702.19b: trample 6 over a 2-toughness body is 4",
          (O.got_through(big, [two]), O.got_through(big, []),
           O.got_through(plain, [two])), (4.0, 6.0, 0.0))

    check("B not lethal, mana 10: the 3 and the 2",
          O.taxed_attack(G(40.0), {0: 1.0, 1: 3.0, 2: 2.0}, 10.0, 2.0),
          [1, 2])
    check("C mana 2: the strongest only",
          O.taxed_attack(G(40.0), {0: 1.0, 1: 3.0, 2: 2.0}, 2.0, 2.0), [1])
    check("D lethal on 4 life: the 3 and the 1.5",
          O.taxed_attack(G(4.0), {0: 3.0, 1: 1.5, 2: 1.0}, 4.0, 2.0), [0, 1])
    check("E lethal but mana 2: the bar's rule, the 3",
          O.taxed_attack(G(4.0), {0: 3.0, 1: 1.5, 2: 1.0}, 2.0, 2.0), [0])
    check("F bar 2.0: a 3 is not worth {2}",
          O.taxed_attack(G(40.0, tax_damage_per_mana=2.0), {1: 3.0}, 10.0,
                         2.0), [])

    g0.board = EN.Board([small])
    g0.your_life = 15.0
    atks = O._body_facts([O.PodBody(10, 4, False, 10)] * 5, range(5))
    values = O.attack_values(g0, atks)
    check("H4 one blocker: three 10/10s are lethal as a group",
          (set(values.values()), O.taxed_attack(g0, values, 10.0, 2.0, atks)),
          ({0.0}, [0, 1, 2]))
    return set(FAIL)


def main() -> int:
    global EXTRA_CFG
    if not MUTATE:
        print("§0z238: the attack taxes paid from the pod's mana\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "no lethal exception": (
            {"D", "H4"}, {},
            [("lethal_subset", lambda g, values, atks=None: None)]),
        "the bar ignored": ({"B", "F"}, {"tax_damage_per_mana": 0.0}, []),
        "the mana ignored": ({"C", "E"}, {},
                             [("TAX_NEEDS_MANA", False)]),
        "lethal judged alone": ({"H4"}, {}, [("LETHAL_JOINT", False)]),
    }
    bad = 0
    for label, (want, cfg, patches) in muts.items():
        print(f"-- {label}")
        EXTRA_CFG = dict(cfg)
        saved = [(name, getattr(O, name)) for name, _ in patches]
        for name, val in patches:
            setattr(O, name, val)
        try:
            broke = run_cases()
        finally:
            EXTRA_CFG = {}
            for name, val in saved:
                setattr(O, name, val)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

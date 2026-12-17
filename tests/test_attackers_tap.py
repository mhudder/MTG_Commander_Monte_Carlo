#!/usr/bin/env python3
"""Every engine taps its attackers AS THEY ARE DECLARED (CR 508.1f).

    python -m tests.test_attackers_tap
    python -m tests.test_attackers_tap --mutate   # 1 mutation, exact set

§0z329: azusa tapped its attackers after combat damage, so while damage
resolved an attacking land or mana creature was still untapped -- and a
landfall payoff triggered in combat paid its cost with them: mana a tapped
attacker cannot make. That was a rules violation, fixed with NO switch back
(the owner: "I do not want this to be changed back in the future
accidentally"). This test is what keeps it fixed, in every engine: the
moment `opponents.combat_damage` is called, every attacker that taps to
attack (`opponents.taps_to_attack`: not vigilant) must already be tapped.

CASES (one per registered deck, its staged list, 60 games, T20, default cfg)
  <deck>  every attacker without vigilance is tapped when combat damage is
          dealt, in every combat of every game -- and at least one combat
          happened (a test that never sees an attack proves nothing)

MUTATION, WRITTEN BEFORE THE RUN, exact set:
  azusa's old late tap: `AzusaGame.declare_attackers` taps nothing and
  `end_of_combat` taps after the damage                  -> azusa
  (only azusa: the other engines are not touched; dathon, dathonlist and
  house run the Saga engine, not azusa's)

What this cannot see: an attacker added AFTER `combat_damage` is called,
and a deck whose 60 games never attack. Vigilance itself is
`taps_to_attack`'s to get right (§0z186).
"""
import sys

import edhmc.opponents as OPP
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS

MUTATE = "--mutate" in sys.argv
GAMES = 60
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def run_cases():
    PASS.clear()
    FAIL.clear()
    real = OPP.combat_damage
    seen = {}

    def watching(g, attackers, *a, **k):
        s = seen.setdefault(g.__class__.__module__, [0, 0])
        s[0] += 1
        s[1] += sum(1 for p in attackers
                    if OPP.taps_to_attack(g, p) and not p.tapped)
        return real(g, attackers, *a, **k)

    OPP.combat_damage = watching
    try:
        for deck, spec in DECKS.items():
            seen.clear()
            lst, cmd = build_pending(deck)
            for s in range(GAMES):
                spec.sim(lst, cmd, dict(DEFAULT_CFG, turns=20,
                                        watch=frozenset()), 5000 + s)
            combats = sum(v[0] for v in seen.values())
            untapped = sum(v[1] for v in seen.values())
            check(f"{deck} attackers tapped as declared "
                  f"({combats} combats)",
                  (combats > 0, untapped), (True, 0))
    finally:
        OPP.combat_damage = real
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Attackers tap as they are declared (508.1f, §0z329)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact set\n")
    import edhmc.azusa as AZ
    saved = (AZ.AzusaGame.__dict__.get("declare_attackers"),
             AZ.AzusaGame.end_of_combat)

    def late_declare(self, attackers):
        return attackers

    def late_end(self, attackers, dmg):
        OPP.combat_lifelink(self, attackers)
        for p in attackers:
            if OPP.taps_to_attack(self, p):
                p.tapped = True
        self.record_combat(dmg)
        self.stamp_combat_lethal()

    AZ.AzusaGame.declare_attackers = late_declare
    AZ.AzusaGame.end_of_combat = late_end
    try:
        broke = run_cases()
    finally:
        if saved[0] is None:
            del AZ.AzusaGame.declare_attackers
        else:
            AZ.AzusaGame.declare_attackers = saved[0]
        AZ.AzusaGame.end_of_combat = saved[1]
    want = {"azusa"}
    ok = broke == want
    print(f"   broke {sorted(broke) or 'nothing'}  expected {sorted(want)}  "
          f"{'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{int(ok)} passed, {int(not ok)} failed (1 mutation, exact set)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

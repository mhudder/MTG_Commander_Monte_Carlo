#!/usr/bin/env python3
"""Pin Karlov's own "{W}{B}, Remove six +1/+1 counters: Exile target
creature." -- queue item 5's last karlov line, the owner's policy (§0z155).

    python -m tests.test_karlov_exile
    python -m tests.test_karlov_exile --mutate   # 2 mutations, exact sets

On the default pod (POD_V4). Every case calls `karlov.karlov_exile_step` as
`take_turn` does, after the pod's round has opened (`pod_round_of`).

CASES
  A  twelve counters, {W}{B} untapped, an opponent's creature out: one
     exile -- six counters and six power gone, the creature off the
     battlefield
  B  eighteen counters, {W}{B} twice, three creatures: two exiles, the
     mana is what runs out
  C  only an artifact is out: no activation
  D  {W}{W} untapped, no {B}: no activation
  E  `karlov_exile_keep=6` with eleven counters: no activation
  G  Karlov is not on the battlefield: no activation

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  karlov_exile=False                    -> A, B
  karlov_exile_keep=0 (over E's 6)      -> E

UNMUTATED (§0z15): C, D and G are negative controls -- the reach's type,
the colour of the mana, the commander's presence. No switch reaches them;
they would catch an activation that ignored all three.
"""
import sys

import edhmc.karlov as KA
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
from tests import test_oracle_remainder as B

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
card, lands, fresh, perm = B.card, B.lands, B.fresh, B.perm
KARLOV = B.LISTS["karlov"][1]
CREATURE, ARTIFACT, ENCHANTMENT = "Creature", "Artifact", "Enchantment"
# Cards of the pod's decks with no role of their own.
PLAIN = {ARTIFACT: "Mindcrank", ENCHANTMENT: "Authority of the Consuls"}
# The pod's real decks, any creature or permanent of theirs a target.
TABLE = dict(pod_real_decks=True, pod_mana=True, pod_permanents=True,
             answer_permanents="all")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def put(o, kind):
    """A creature, or a real noncreature permanent, of opponent `o`."""
    if kind == CREATURE:
        o.bodies.append(OPP.PodBody(3, 3))
        o.body_tapped.append(False)
        o.creatures += 1.0
        return
    card = next(c for c in PD.cards() if c.name == PLAIN[kind])
    perm = PP.PodPerm(card.data)
    perm.card = card
    o.perms.append(perm)


def game(mana, counters, pieces=(CREATURE,), karlov=True, **kw):
    g = fresh("karlov", board=lands("karlov", *mana)
              + ([KARLOV] if karlov else []), **{**TABLE, **kw})
    g.commander_cast = karlov
    g.karlov_counters = counters
    g.pod_round_of = g.turn            # the end of the pod's round
    o = g.opponents[0]
    for x in g.opponents:
        x.perms = []
    for kind in pieces:
        put(o, kind)
    return g, o


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, o = game(("Plains", "Swamp"), 12)
    power = g.power_of(perm(g, KARLOV.name))
    n = KA.karlov_exile_step(g)
    check("A one exile: six counters, six power, the creature gone",
          (n, g.karlov_counters, power - g.power_of(perm(g, KARLOV.name)),
           OPP.answer_target(g, KA.KARLOV_EXILE)),
          (1, 6, 6, None))

    g, o = game(("Plains", "Swamp", "Plains", "Swamp"), 18,
                pieces=(CREATURE,) * 3)
    check("B two exiles: the mana runs out first",
          (KA.karlov_exile_step(g), g.karlov_counters, g.m["karlov_exiles"]),
          (2, 6, 2))

    g, o = game(("Plains", "Swamp"), 12, pieces=(ARTIFACT,))
    check("C an artifact is no target", KA.karlov_exile_step(g), 0)

    g, o = game(("Plains", "Plains"), 12)
    check("D no {B}, no activation",
          (KA.karlov_exile_step(g), g.karlov_counters), (0, 12))

    g, o = game(("Plains", "Swamp"), 11, karlov_exile_keep=6)
    check("E a reserve of six keeps eleven counters",
          (KA.karlov_exile_step(g), g.karlov_counters), (0, 11))

    g, o = game(("Plains", "Swamp"), 12, karlov=False)
    check("G Karlov off the battlefield", KA.karlov_exile_step(g), 0)
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Karlov's six-counter exile (§0z155)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    mutations = [
        ({"karlov_exile": False}, {"A", "B"}),
        ({"karlov_exile_keep": 0}, {"E"}),
    ]
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for over, want in mutations:
        B.CFG.update(over)
        try:
            broke = run_cases()
        finally:
            B.CFG.clear()
        ok = broke == want
        bad += not ok
        print(f"   {over}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(mutations) - bad} passed, {bad} failed "
          f"({len(mutations)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

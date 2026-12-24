#!/usr/bin/env python3
"""§0z224, §0z380: ward (702.21a) against the pod's removal, at you and at
each other.

    python -m tests.test_ward
    python -m tests.test_ward --mutate   # 5 mutations, exact sets

Each case has opponent 0 aim one answer at a battlefield set by hand: Tivit,
Seller of Secrets (ward {3}) or Hexing Squelcher (ward -- pay 2 life) as the
most threatening permanent, and a lesser one beside it where a case says. The
ward is paid on top of what the card in its hand costs.

CASES
  A  Vindicate (3) with 6 untapped: the ward is paid, Tivit dies, 0 left
  B  ...with 5, and a lesser creature: re-aimed, the lesser dies
  C  ...with 5, Tivit alone: not cast -- still in its hand, 5 untapped
  D  Hexing Squelcher, the opponent at 40: it pays 2 life (38) and the
     Squelcher dies
  E  Hexing Squelcher and a lesser ARTIFACT, the opponent at 2: paying would
     kill it, so it re-aims -- the artifact dies (a creature would be warded
     by the Squelcher's grant, G)
  G  Squelcher's GRANT: another creature of yours, the top threat, has
     "Ward--Pay 2 life": the opponent pays 2 (38) and it dies
  H  a ONE-mana answer (Swords to Plowshares) with 4 untapped: paid, Tivit
     leaves (an average spell's 3 said no)
  I  a FIVE-mana answer with 7: not cast, 8 are needed (3 said yes)
  J  an ABILITY costs nothing more: 3 untapped pay the ward alone
  M  Vindicate with 5, Tivit and a creature with ward {2}: re-aimed at the
     ward it can pay
  K  at a RIVAL: its creature has ward {2}; Vindicate with 4 is not cast, with
     5 it is, the creature dies and 0 is left
  L  a rival's "ward--pay 3 life" is paid in life: 37, the creature dies

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no ward read (`ward_of` None)        -> A, B, C, D, E, G, H, I, J, M
  an unpaid ward counters instead of re-aiming -> B, E, M
  every spell costs the average 3 (the old rule) -> H, I, J
  a rival's ward forgets the spell's cost        -> K
  a rival's ward is never paid                   -> K, L
"""
import sys

import edhmc.engine as EN
import edhmc.lorehold as LH
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.tivit as TV
from edhmc.decks import lorehold_v17 as LM
from edhmc.decks import tivit_v1 as TM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
FIVE = next(c.name for c in PD.cards() if c.kind == "answer" and c.mv == 5
            and c.data[0] == "one" and "C" in c.data[2] and c.data[4] >= 99)
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def lesser(g):
    p = EN.Permanent(card=EN.Card(name="Lesser", types=frozenset({"Creature"}),
                                  power=1, toughness=1, threat=1.0), sick=False)
    g.board.append(p)
    return p


def prep(g):
    P.quiet(g)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    opp = P.holds(g.opponents[0], "Vindicate", lands=8)
    rolls = [-1.0] * OPP.N_SLOTS
    rolls[5] = rolls[7] = 0.999
    return opp, rolls


def tivit(card, mana):
    deck, cmd = TM.build()
    g = TV.TivitGame(list(deck), cmd, dict(DEFAULT_CFG), 1)
    opp, rolls = prep(g)
    P.holds(opp, card, lands=mana)
    t = EN.Permanent(card=cmd, sick=False)
    g.board.append(t)
    return g, opp, rolls, t


def squelcher(life):
    deck, cmd = LM.build()
    g = LH.LoreholdGame(list(deck), cmd,
                        dict(DEFAULT_CFG), 1)
    opp, rolls = prep(g)
    card = next(c for c in deck if c.name == "Hexing Squelcher")
    q = EN.Permanent(card=card, sick=False)
    g.board.append(q)
    opp.life = float(life)
    return g, opp, rolls, q


def fire(g, opp, rolls):
    OPP._spot_at_you(g, rolls, opp=opp, answer=(opp.deck.hand[0], "spot"))


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, opp, rolls, t = tivit("Vindicate", 6)
    fire(g, opp, rolls)
    check("A 6 untapped, 3 + 3: paid, Tivit dies",
          (t in g.board, opp.mana_left), (False, 0.0))

    g, opp, rolls, t = tivit("Vindicate", 5)
    low = lesser(g)
    fire(g, opp, rolls)
    check("B 5 untapped: re-aimed -- the lesser dies, Tivit lives",
          (t in g.board, low in g.board), (True, False))

    g, opp, rolls, t = tivit("Vindicate", 5)
    fire(g, opp, rolls)
    check("C 5 untapped, Tivit alone: not cast",
          (t in g.board, len(opp.deck.hand), opp.mana_left), (True, 1, 5.0))

    g, opp, rolls, q = squelcher(40)
    fire(g, opp, rolls)
    check("D Squelcher: 2 life paid, it dies", (opp.life, q in g.board),
          (38.0, False))

    g, opp, rolls, q = squelcher(2)
    # an ARTIFACT, not a creature: the Squelcher's grant would ward a
    # creature too, and then nothing is affordable (G's rule)
    low = EN.Permanent(card=EN.Card(name="Rock", types=frozenset({"Artifact"}),
                                    threat=1.0), sick=False)
    g.board.append(low)
    fire(g, opp, rolls)
    check("E the opponent at 2: re-aimed -- the lesser dies",
          (q in g.board, low in g.board, opp.life), (True, False, 2.0))

    g, opp, rolls, q = squelcher(40)
    big = EN.Permanent(card=EN.Card(name="Big", types=frozenset({"Creature"}),
                                    power=5, toughness=5, threat=20.0),
                       sick=False)
    g.board.append(big)
    fire(g, opp, rolls)
    check("G Squelcher's grant: 2 life paid for Big, which dies",
          (opp.life, big in g.board, q in g.board), (38.0, False, True))

    g, opp, rolls, t = tivit("Swords to Plowshares", 4)
    fire(g, opp, rolls)
    check("H a one-mana answer, 4 untapped: paid",
          (t in g.board, opp.mana_left), (False, 0.0))

    g, opp, rolls, t = tivit(FIVE, 7)
    fire(g, opp, rolls)
    check("I a five-mana answer, 7 untapped: not cast",
          (t in g.board, len(opp.deck.hand)), (True, 1))

    g, opp, rolls, t = tivit("Vindicate", 3)
    OPP._spot_at_you(g, rolls, opp=opp, source=opp.deck.hand[0],
                     answer=(opp.deck.hand[0].data, "ability"))
    check("J an ability, 3 untapped: the ward alone is paid",
          (t in g.board, opp.mana_left), (False, 0.0))

    g, opp, rolls, t = tivit("Vindicate", 5)
    throne = EN.Permanent(card=EN.Card(
        name="Roaming Throne", types=frozenset({"Creature"}), power=4,
        toughness=4, threat=1.0), sick=False)
    g.board.append(throne)
    fire(g, opp, rolls)
    check("M 5 untapped, a ward {2} beside Tivit's {3}: re-aimed at it",
          (t in g.board, throne in g.board, opp.mana_left),
          (True, False, 0.0))

    got = []
    for mana, ward in ((4, (2, 0, False)), (5, (2, 0, False)),
                       (3, (0, 3, False))):
        g, opp, rolls, _t = tivit("Vindicate", mana)
        g.board = EN.Board()
        opp.life = 40.0
        P.field(g.opponents[1], P.body(6, 6, mv=6, ward=ward))
        PD.answer(g, 0, opp.deck.hand[0])
        got.append((len(g.opponents[1].bodies), len(opp.deck.hand),
                    opp.mana_left, opp.life))
    check("K a rival's ward {2} on a 3-mana spell: not with 4, with 5",
          got[:2], [(1, 1, 4.0, 40.0), (0, 0, 0.0, 40.0)])
    check("L a rival's ward in life: paid", got[2], (0, 0, 0.0, 37.0))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z224, §0z380: ward against the pod's removal\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real = OPP.ward_choice

    def counter_not_reaim(g, opp, victim, targets, cost):
        got = real(g, opp, victim, targets, cost)
        return None if got is not victim else got

    pays, opens = OPP.ward_payable, PD.ward_open
    muts = {
        "no ward read": (set("ABCDEGHIJM"), [
            (OPP, "ward_of", lambda g, perm: None)]),
        "an unpaid ward counters instead of re-aiming": ({"B", "E", "M"}, [
            (OPP, "ward_choice", counter_not_reaim)]),
        "every spell costs the average 3": ({"H", "I", "J"}, [
            (OPP, "ward_payable",
             lambda g, opp, perm, cost: pays(g, opp, perm, 3.0))]),
        "a rival's ward forgets the spell's cost": ({"K"}, [
            (PD, "ward_open", lambda o, b, cost: opens(o, b, 0))]),
        "a rival's ward is never paid": ({"K", "L"}, [
            (PD, "settle_ward", lambda g, o, thing: None)]),
    }
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        saved = [(obj, name, getattr(obj, name)) for obj, name, _ in patches]
        for obj, name, val in patches:
            setattr(obj, name, val)
        try:
            broke = run_cases()
        finally:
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

"""Poison (§0z367; 104.3d, 120.3b, 702.90, 702.164): `edhmc.pod_poison`, and
`tools.pod_deck_poison` that reads the cards.

  A  Blightsteel Colossus unblocked: eleven counters, no life, `loss_route` 6
  B  an infect 2/1: two counters, no life, and you play on
  C  toxic 1 on a 3/3: three life and one counter
  D  your one Bear, with a 3/3 and Blightsteel coming, blocks Blightsteel
  E  a rival at eight counters dies to an infect 2/1 at 40 life
  F  Triumph of the Hordes: three 2/2s are lethal at 40 life, and sent
  G  the swing your pilot expects counts infect by the counters left
  H  Prologue to Phyresis: each opponent one; then proliferate, one more
  I  a Mite token is toxic, a Phyrexian Insect infects
  J  the reader
  O  `pod_poison` off: Blightsteel is eleven damage

6 mutations, exact (`main`).
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_copies as CP
import edhmc.pod_decks as PD
import edhmc.pod_kills as KL
import edhmc.pod_poison as PO
from edhmc.engine import Card, Permanent
from tests import test_pod_decks as T
from tests.test_pod_statics import beast, game
from tools import pod_deck_poison as READ

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def sick(name, p, t, *kws):
    return beast(name, p, t, kws=kws)


def table(*bodies, blockers=0, living=1, hand=(), mana=0, **cfg):
    g, o = game(bodies=bodies, living=living, **cfg)
    g.your_life, g.turn, g.pod_seat = 40.0, 8, 0
    for _ in range(blockers):
        g.board.append(Permanent(Card(name="Bear", power=2, toughness=2,
                                      types=frozenset({"Creature"}))))
    o.deck.hand = [CARD[c] for c in hand]
    o.deck.lands, o.mana_left = mana, float(mana)
    OPP.untap_bodies(o, len(o.bodies))
    return g, o


def attack(*bodies, blockers=0, sent=None, poison=0, **cfg):
    g, o = table(*bodies, blockers=blockers, **cfg)
    g.poison = poison
    b, dead = OPP.pod_bodies(g, o), set()
    OPP._attack_you(g, o, b, list(range(len(b))), dead)
    return g


def run_cases():
    PASS.clear(), FAIL.clear()
    big = sick("Blightsteel", 11, 11, "infect", "trample")
    two = sick("Agent", 2, 1, "infect")
    g = attack(big)
    check("A Blightsteel", (PO.has(g), g.your_life, g.result,
                            g.m["loss_route"]), (11, 40.0, "loss", 6))
    g = attack(two)
    check("B infect 2", (PO.has(g), g.your_life, g.result), (2, 40.0, None))
    g = attack(sick("Convert", 3, 3, "toxic 1"))
    check("C toxic 1", (PO.has(g), g.your_life), (1, 37.0))
    g = attack(sick("Ox", 3, 3), sick("Blightsteel", 11, 11, "infect"),
               blockers=1)
    check("D the block", (PO.has(g), g.your_life, g.result), (0, 37.0, None))
    g, o = table(two, living=2)
    r = g.opponents[1]
    r.life, r.poison, r.bodies, r.creatures = 40.0, 8, [], 0.0
    OPP._attack_rival(g, o, OPP.pod_bodies(g, o), r, [0], set())
    OPP._check_eliminations(g)
    check("E a rival at eight", (r.alive, r.life, r.poison),
          (False, 40.0, 10))
    out = []
    for hand in ((), ("Triumph of the Hordes",)):
        g, o = table(*[sick(f"Elf {i}", 3, 3) for i in range(3)],
                     hand=hand, mana=4)
        out.append((KL.overrun(g, 0), g.your_life, g.result,
                    g.m["loss_route"]))
    check("F Triumph of the Hordes", out,
          [(False, 40.0, None, 0), (True, 40.0, "loss", 6)])
    out = []
    for body, had in ((sick("Ox", 2, 1), 0), (two, 0), (two, 8)):
        g, o = table(body)
        g.poison = had
        atk = OPP._body_facts(OPP.pod_bodies(g, o), [0], 0.0, PO.left(g, g))
        out.append(OPP.attack_values(g, atk)[0])
    check("G the swing expected", out, [2.0, 8.0, 40.0])
    g, o = table(living=2)
    PD.trigger(g, o, CARD["Prologue to Phyresis"], "cast")
    first = (PO.has(g), g.opponents[1].poison, o.poison)
    CP.proliferate(g, o, 1)
    check("H Prologue, then proliferate",
          [first, (PO.has(g), g.opponents[1].poison, o.poison)],
          [(1, 1, 0), (2, 2, 0)])
    mite = OPP.PodBody(1, 0, False, 1, False, False,
                       kin=("phyrexian", "mite"))
    check("I tokens", [PO.venom(mite), PO.venom(mite._replace(
        kin=("phyrexian", "insect"))), PO.venom(mite._replace(kin=("elf",)))],
        [(False, 1), (True, 0), (False, 0)])
    check("J the reader", [
        READ.keywords(["trample, infect, indestructible", "toxic 2",
                       "creatures you control have infect."]),
        READ.effects("each opponent gets a poison counter."),
        READ.effects("each player gets two poison counters."),
        READ.effects('you get an emblem with "target opponent gets a poison '
                     'counter."'),
        "infect" in CARD["Blightsteel Colossus"].body.kw],
        [("infect", "toxic 2"), [("poison", 1, "opponents")],
         [("poison", 2, "players")], [], True])
    g = attack(big, pod_poison=False)
    check("O off", (PO.has(g), g.your_life), (0, 29.0))
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    muts = {
        "no body is venomous": (set("ABCDEFGI"), [
            (PO, "venom", lambda b: (False, 0))]),
        "a counter is worth nothing to a planner": (set("DG"), [
            (PO, "hurt", lambda a, blks, life: 0.0 if a.infect
             else OPP.got_through(a, blks))]),
        "no attack is seen to kill": ({"F"}, [
            (PO, "kills", lambda atk, asg, life: False)]),
        "nobody is given a counter": (set("ABCEFH"), [
            (PO, "give", lambda g, who, n: None)]),
        "proliferate forgets the players": ({"H"}, [
            (PO, "proliferate", lambda g, o: 0)]),
        "the knob is not read": ({"O"}, [(PO, "on", lambda g: True)]),
    }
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
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

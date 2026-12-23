"""An opponent's additional combat phases (§0z365; CR 500.8, 508.1a):
`edhmc.pod_combats`, driven through its whole turn (`_pod_seat_round`).

  A  Aurelia: everything attacks twice, once a turn whatever untaps her
  B  Combat Celebrant: the others untap; it is exerted and stays tapped
  C  Aggravated Assault: as often as 5 mana pays for; not for a weak board, nor
     when nothing got through
  D  Port Razer: one more for each player it can still attack
  E  Scourge of the Throne: only at the player with the most life
  F  Karlach once; Moraug once for each land
  G  Full Throttle, cast from the hand: two, and the card is spent
  H  a stunned creature loses its stun, and does not attack
  I  Anzrag: only when it was blocked, and then every time, to the cap
  J  no untap, no second attack: Bloodthirster untaps itself alone
  K  the second attack kills you
  L  the reader raises on a combat phase it cannot read, and names what it
     leaves out
  O  `pod_extra_combats` off: one combat

7 mutations, exact (`main`):
  no card gives a combat            -> all but C, which is bought
  it never pays for one             -> C G
  it pays whatever it gets          -> C
  nothing untaps                    -> A-K
  every combat has an untap step    -> B J
  no limit is read                  -> A D E F H J
  the knob is not read              -> O
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_combats as CB
import edhmc.pod_tricks as TR
from tests import test_pod_decks as T
from tests.test_pod_statics import beast, game
from tools import pod_deck_combats as READ

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def turn(*perms, bodies=(), hand=(), lands=0, life=200.0, rivals=0, tapped=(),
         blockers=0, before=None, **cfg):
    """Its whole turn against you, `rivals` others alive: (extra combats, the
    damage you took, which of its creatures end the turn tapped, its hand)."""
    g, o = game(*perms, bodies=bodies, turns=30, **cfg)
    for k, x in enumerate(g.opponents[1:]):
        x.alive = k < rivals
        x.bodies, x.body_tapped, x.creatures = [], [], 0.0
        x.life = 40.0 if x.alive else 0.0
        if x.deck is not None:
            x.deck.hand = []
    g.your_life, g.turn = life, 8
    o.kill_turn = 99
    o.deck.hand = [CARD[c] for c in hand]
    o.deck.library = [CARD["Forest"]] * 0 + [beast("Card", 0, 1, mv=30)
                                             for _ in range(9)]
    o.deck.lands = lands
    o.sick.clear()
    o.body_tapped = [OPP.STUNNED if k in tapped else False
                     for k in range(len(o.bodies))]
    if before is not None:
        before(g, o)
    old = OPP.pod_attack_rate, OPP.pod_hold_back_on
    OPP.pod_attack_rate = lambda *a, **k: 1.0
    OPP.pod_hold_back_on = lambda g: False
    try:
        OPP._pod_seat_round(g, seats=(0,), closing=False)
    finally:
        OPP.pod_attack_rate, OPP.pod_hold_back_on = old
    return (g.m["pod_extra_combats"], life - g.your_life,
            [bool(t) for t in o.body_tapped], len(o.deck.hand), g, o)


def wall(g, o):
    """One creature of yours, big enough to stop anything and kill nothing."""
    from edhmc.engine import Card, Permanent
    g.board.append(Permanent(Card(
        name="Wall", types=frozenset({"Creature"}), power=0, toughness=50),
        sick=False))


def seen(*a, **k):
    return turn(*a, **k)[:2]


def run_cases():
    PASS.clear(), FAIL.clear()
    cat, ox = beast("Cat", 2, 2), beast("Ox", 5, 5)
    aurelia = CARD["Aurelia, the Warleader"]
    check("A Aurelia and an Ox", turn(bodies=(aurelia, ox))[:3],
          (1, 16.0, [False, True]))
    r = turn(bodies=(CARD["Combat Celebrant"], ox))
    check("B Combat Celebrant", (r[:2], r[5].body_tapped),
          ((1, 14.0), [OPP.STUNNED, True]))
    rage = CARD["Aggravated Assault"]
    check("C with 4, 5, 10 and 15 mana",
          [seen(rage, bodies=(ox,), lands=m) for m in (4, 5, 10, 15)],
          [(0, 5.0), (1, 10.0), (2, 15.0), (3, 20.0)])
    check("C a weak board, and one that got nothing through",
          [seen(rage, bodies=(cat,), lands=5)[0],
           seen(rage, bodies=(ox,), lands=5, before=wall)[0]], [0, 0])
    check("D Port Razer, with 0, 1 and 2 rivals",
          [seen(bodies=(CARD["Port Razer"],), rivals=n)[0]
           for n in (0, 1, 2)], [0, 1, 2])
    scourge = CARD["Scourge of the Throne"]
    check("E you at 200, then below its controller",
          [seen(bodies=(scourge,), life=x) for x in (200.0, 30.0)],
          [(1, 10.0), (0, 5.0)])
    check("F Karlach, and Moraug's land",
          [seen(bodies=(CARD["Karlach, Fury of Avernus"], ox)),
           seen(bodies=(CARD["Moraug, Fury of Akoum"],), hand=("Mountain",)),
           seen(bodies=(CARD["Moraug, Fury of Akoum"],))],
          [(1, 20.0), (1, 12.0), (0, 6.0)])
    r = turn(bodies=(ox,), hand=("Full Throttle",), lands=6)
    check("G Full Throttle", (r[:2], [c.name for c in r[5].deck.graveyard]),
          ((2, 15.0), ["Full Throttle"]))
    check("H frozen until she untaps it",
          seen(bodies=(aurelia, ox), tapped=(1,)), (1, 11.0))
    check("I Anzrag, free and blocked",
          [seen(bodies=(CARD["Anzrag, the Quake-Mole"],), before=f)[0]
           for f in (None, wall)], [0, CB.MOST - 1])
    check("J Bloodthirster untaps itself alone",
          seen(bodies=(CARD["Bloodthirster"], ox), rivals=1, life=500.0)[0], 1)
    r = turn(bodies=(CARD["Bloodthirster"], ox), rivals=1)
    check("J and the Ox stays tapped", (r[2], len(r[5].deck.swung)),
          ([True, True], 1))
    r = turn(bodies=(aurelia, ox), life=14.0)
    check("K the second attack kills", (r[0], r[4].result), (1, "loss"))
    text = "At the end of the moon, there is an additional combat phase."
    try:
        READ.read({"oracle_text": text}, "A Card", False)
        got = None
    except ValueError:
        got = "raised"
    check("L unread text", (got, READ.read(
        {"oracle_text": text}, "Take the Bait", False)), ("raised", []))
    check("O off", seen(bodies=(aurelia, ox), pod_extra_combats=False),
          (0, 8.0))
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    def nothing(*a, **k):
        return None
    all_of = set("ABCDEFGHIJK")
    muts = {
        "no card gives a combat": (all_of - {"C"}, [
            (CB, "gain", nothing)]),
        "it never pays for one": ({"C", "G"}, [(CB, "buy", nothing)]),
        "it pays whatever it gets": ({"C"}, [
            (CB, "worth", lambda g, o, price, *a, **k:
             price <= o.mana_left)]),
        "nothing untaps": (all_of, [
            (CB, "untapped", lambda *a: set())]),
        "every combat has an untap step": ({"B", "J"}, [
            (CB, "first", lambda o: True)]),
        "no limit is read": (set("ADEFHJ"), [
            (CB, "allowed", lambda *a: True)]),
        "the knob is not read": ({"O"}, [
            (CB, "on", lambda o: o.deck is not None),
            (TR, "has", lambda o, knob: o.deck is not None)]),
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

"""Lands destroyed and permanents sacrificed by the pod's cards (§0z366):
`edhmc.pod_razing`, and `tools.pod_deck_razing` that reads them.

  A  Strip Mine: at a karoo; not at one Forest of eight; at one of three
  B  Vindicate (a sorcery: an instant waits): not at a Forest, at a karoo, at an engine before a karoo
  C  Ice Storm, which hits nothing else, at whatever land there is
  D  an artifact sweeper takes an artifact land, not an indestructible one
  E  Armageddon: everybody's lands, its caster's too, when its creatures are
     ahead; held when they are not
  F  annihilator: your least, and it is the attacked player who gives
  G  a rival's land gone: the mana, the colour, the card in the graveyard
  H  Smallpox: a land each
  I  Ghost Quarter: you find a basic
  J  the reader, on what it got wrong first: another colour's permanent, a
     card in a graveyard, a flicker, damage past the 120th letter
  O  `pod_destroys_lands` off

7 mutations, exact (`main`).
"""
import sys

import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_razing as RZ
import edhmc.pod_tricks as TR
from edhmc.engine import Card, Permanent
from tests import test_pod_decks as T
from tests.test_pod_statics import beast, game
from tools import pod_deck_census as CENSUS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CARD = T.CARD
KAROO, FOREST = "Golgari Rot Farm", "Forest"


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def yours(g, *names, types=("Land",), **kw):
    for n in names:
        g.board.append(Permanent(Card(
            name=n, types=frozenset(types), is_land="Land" in types, **kw)))


def names(g):
    return sorted(p.card.name for p in g.board)


def table(*perms, hand=(), fields=(), mana=0, bodies=(), living=1, **cfg):
    g, o = game(*perms, bodies=bodies, living=living, **cfg)
    g.your_life, g.turn = 40.0, 8
    g.pod_seat = 0
    o.deck.hand = [CARD[c] for c in hand]
    o.deck.fields = [CARD[c] for c in fields]
    o.deck.sources = [c.makes for c in o.deck.fields]
    o.deck.lands = max(mana, len(fields))
    o.mana_left = float(mana)
    g.library = [Card(name=FOREST, types=frozenset({"Land"}), is_land=True,
                      produces=frozenset("G")) for _ in range(5)]
    return g, o


def stripped(lands, card="Strip Mine", **cfg):
    g, o = table(fields=(card,), mana=1, **cfg)
    yours(g, *lands)
    n = len(g.board)
    RZ.strip(g, 0)
    return n - len(g.board), len(o.deck.fields)


def cast(card, lands, engine=False, **cfg):
    g, o = table(hand=(card,), mana=6, **cfg)
    yours(g, *lands)
    if engine:
        yours(g, "Engine", types=("Enchantment",), threat=9.0)
    before = names(g)
    PD.removal(g, 0)
    after = names(g)
    return [n for n in dict.fromkeys(before)
            if before.count(n) > after.count(n)]


def armageddon(power, **cfg):
    g, o = table(hand=("Armageddon",), mana=4, living=2,
                 bodies=(beast("Big", power, power),), **cfg)
    yours(g, *[FOREST] * 5)
    yours(g, "Bear", types=("Creature",), power=2, toughness=2)
    r = g.opponents[1]
    r.deck.lands, r.deck.fields = 6, []
    PD.removal(g, 0)
    return names(g), o.deck.lands, r.deck.lands


def run_cases():
    PASS.clear(), FAIL.clear()
    many = [FOREST] * 8
    check("A Strip Mine", [stripped(many + [KAROO]), stripped(many),
                           stripped([FOREST] * 3 + ["Command Tower"][:0]),
                           stripped(["Command Tower"] * 3)],
          [(1, 0), (0, 1), (0, 1), (1, 0)])
    check("B Vindicate", [cast("Vindicate", many),
                             cast("Vindicate", many + [KAROO]),
                             cast("Vindicate", many + [KAROO], True)],
          [[], [KAROO], ["Engine"]])
    check("C Ice Storm", cast("Ice Storm", many + ["Command Tower"]),
          ["Command Tower"])
    g, o = table()
    yours(g, "Seat of the Synod", types=("Artifact", "Land"))
    yours(g, "Darksteel Citadel", types=("Artifact", "Land"),
          indestructible=True)
    yours(g, FOREST)
    a = ("theirs", "destroy", "A", 99, 99, 0, 0)
    PD.sweep(g, o, a, PD.rolls(g, 0), "Vandalblast")
    check("D artifact lands", names(g), ["Darksteel Citadel", FOREST])
    check("E Armageddon, ahead and behind", [armageddon(6), armageddon(1)],
          [(["Bear"], 0, 0), (["Bear"] + [FOREST] * 5, 4, 6)])
    out = []
    for at in (0, 1):
        g, o = table(bodies=(CARD["Artisan of Kozilek"],), living=2)
        yours(g, *[FOREST] * 9)
        yours(g, "Engine", types=("Enchantment",), threat=9.0)
        r = g.opponents[1]
        r.deck.lands, r.deck.fields, r.bodies = 9, [], []
        r.creatures, r.treasures, r.perms = 0.0, 0.0, []
        b = OPP.pod_bodies(g, o)
        PD.fought(o, b, [0], [0], who=r if at else g)
        PD.after_combat(g, o)
        out.append((len(g.board), "Engine" in names(g), r.deck.lands))
    check("F annihilator 2, at you and at a rival", out,
          [(8, True, 9), (10, True, 7)])
    g, o = table(fields=("Forest", "Forest", "Island"), mana=3)
    RZ.lose(g, o)
    PD.untap(g, o)
    check("G a Forest of two", (o.deck.lands, o.mana_left,
                                sorted(c.name for c in o.deck.fields),
                                [c.name for c in o.deck.graveyard]),
          (2, 2.0, ["Forest", "Island"], ["Forest"]))
    g, o = table(hand=("Smallpox",), mana=2, living=2)
    yours(g, *[FOREST] * 5)
    g.opponents[1].deck.lands, g.opponents[1].deck.fields = 6, []
    PD.trigger(g, o, CARD["Smallpox"], "cast")
    check("H Smallpox", (len(g.board), o.deck.lands,
                         g.opponents[1].deck.lands), (4, 1, 5))
    g, o = table(fields=("Ghost Quarter",), mana=1)
    yours(g, *many, KAROO)
    RZ.strip(g, 0)
    check("I Ghost Quarter", names(g), [FOREST] * 9)
    long = ("Whenever a permanent other than this enchantment is put into a "
            "graveyard from the battlefield, this enchantment deals 1 damage "
            "to each creature and each player.")
    check("J the reader", [CENSUS.answer_of(t) for t in (
        "Destroy target permanent.", "Destroy target blue permanent.",
        "Exile target land card from a graveyard.",
        "Exile another target permanent. Return that card to the battlefield "
        "under its owner's control at the beginning of the next end step.",
        long, "Destroy all lands.")],
          [("one", "destroy", "CAEPL", 1, 99, 0, 0),
           ("one", "destroy", "CAEP", 1, 99, 0, 0), None, None,
           ("all", "destroy", "CP", 99, 1, 0, 0),
           ("all", "destroy", "L", 99, 99, 0, 0)])
    off = {"pod_destroys_lands": False}
    check("O off", (stripped(many + [KAROO], **off),
                    cast("Vindicate", many + [KAROO], **off),
                    armageddon(6, **off)[1:]), ((0, 1), [], (4, 6)))
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    def nothing(*a, **k):
        return None
    muts = {
        "no land is worth a card": (set("ABCI"), [
            (RZ, "land_worth", lambda g, p: 0.0)]),
        "every land is worth one": (set("ABCI"), [
            (RZ, "land_worth", lambda g, p: 5.0)]),
        "an artifact land is no artifact": ({"D"}, [
            (RZ, "letters", lambda p: "L")]),
        "nobody is ahead": ({"E"}, [(RZ, "ahead", lambda g, o: False)]),
        "nobody sacrifices": (set("FH"), [(RZ, "resolve", nothing)]),
        "a rival's land stays": (set("EFGH"), [(RZ, "lose",
                                                lambda *a, **k: 0)]),
        "the knob is not read": ({"O"}, [(RZ, "on", lambda g: True)]),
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

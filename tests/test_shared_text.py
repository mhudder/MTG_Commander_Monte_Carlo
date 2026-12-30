#!/usr/bin/env python3
"""§0z400: the lines of card text the shared code did not play, one state each.

    python -m tests.test_shared_text
    python -m tests.test_shared_text --mutate   # 12 mutations, exact sets

CASES
  A  a karoo ("Add {W}{B}") makes one of each, never two of one colour
  B  Temple of Silence scries, Elegant Parlor surveils, a plain land neither
  C  Bojuka Bog exiles the graveyard with the most creature mana in it
  D  Emeria's Call's land side: 3 life when that casts a card in hand, tapped
     when it does not, and tapped at 10 life
  E  a land side is a landfall like any (`land_entry_log` hears it)
  F  Talisman of Hierarchy: coloured mana costs 1 life, {C} none
  G  a card an opponent makes you discard is exiled by Necropotence
  H  Vault of the Archangel's "until end of turn" is over on the pod's turns
  I  a countered Toxic Deluge has cost its life
  J  Otawara returns to hand; Swords, which has a census clause, exiles
  K  your Primal Vigor doubles an opponent's tokens and +1/+1 counters
  L  Nameless Inversion kills; an Everywhere token is a Swamp
  M  a card's DAMAGE to you is milled by Angel of Suffering, life LOST is not
  N  Serra's Emissary: a creature's damage and its answer do not reach you
  O  the hooks: an opponent's creature exiled by a sweep is heard, your token
     sacrificed to an edict is heard, a flying token is announced as flying
  P  Torment of Hailfire: a Treasure is a permanent an opponent can give up

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no land has an enter trigger               -> B, C
  the graveyard with the most cards          -> C
  3 life is never paid                       -> D
  3 life is always paid                      -> D
  a land side is put down by hand            -> E
  the Talisman is painless                   -> F
  Necropotence is not asked                  -> G
  the additional cost is not paid            -> I
  Otawara has no fate of its own             -> J, L
  Primal Vigor is yours alone                -> K
  the Angel is not asked                     -> M
  the Emissary is not asked                  -> N
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
from edhmc import pod_decks as PD
from edhmc import pod_permanents as PP
from edhmc import pod_statics as SX
from tests import _pod as P
from tests import test_shared_rules as R

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
OWN = {**P.known("karlov"), **P.known("shilgengar")}
CALL = next(c for n, c in P.known("lorehold").items() if n.startswith("Emeria's Call"))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(*names, lands=0):
    return R.game("shilgengar", *names, lands=lands)


def land(name, *colours, **more):
    return EN.Card(name=name, types=frozenset({"Land"}), is_land=True,
                   produces=frozenset(colours), **more)


def karoo():
    g = game()
    R.put(g, land("Orzhov Basilica", "W", "B", tags=frozenset({"bounce"})))
    return sorted("".join(sorted(u)) for u in EN.available_mana(g))


def enters(name):
    g = game(lands=2)
    dear = R.card("Colossus", "Creature", 9, 9, cost={"gen": 9})
    g.library = [R.card(f"c{i}", "Creature", cost={"gen": 1})
                 for i in range(4)] + [dear]
    EN.after_land_enters(g, EN.enter_land(g, land(name, "W")))
    return g.library[0] is dear, g.graveyard == [dear], len(g.library)


def bog():
    g = game()
    big = next(c for c in PD.cards() if c.kind == "creature" and c.mv >= 6)
    small = next(c for c in PD.cards() if c.kind == "creature" and c.mv == 1)
    g.opponents[0].deck.graveyard = [small, small, small]
    g.opponents[1].deck.graveyard = [big]
    EN.after_land_enters(g, EN.enter_land(g, land("Bojuka Bog", "B")))
    return [len(o.deck.graveyard) for o in g.opponents[:2]]


def land_side(life, mv):
    g = game(lands=2)
    g.your_life = life
    g.land_entry_log = []
    g.land_drops, g.land_drops_used = 1, 0
    g.hand = [CALL,
              R.card("Spell", "Artifact", cost={"gen": mv})]
    EN.play_land(g)
    p = g.board[-1]
    return (p.card.is_land, p.tapped, life - g.your_life,
            len(g.land_entry_log))


def talisman(colour):
    g = game("Talisman of Hierarchy")
    g.board[0].card = OWN["Talisman of Hierarchy"]
    was = g.your_life
    g.pay({colour: 1})
    return was - g.your_life


def discarded(*names):
    g = game(*names)
    g.hand = [R.card("Spare", "Artifact")]
    PD.you_discard(g, 1)
    return len(g.hand), len(g.graveyard)


def vault():
    g = game()
    g.vault_turn, out = g.turn, []
    for g.in_pod_phase in (False, True):
        out.append(EN.vault_active(g))
    return out


def deluge():
    g = game()
    R.bear(g)
    P.field(g.opponents[0], P.body(3, 3), P.body(3, 3))
    was, real = g.your_life, OPP._countered
    OPP._countered = lambda *a, **k: True
    paid = OPP.deluge_paid(g)
    try:
        OPP.countered(g, OWN["Toxic Deluge"], 0)
    finally:
        OPP._countered = real
    return paid > 0, was - g.your_life == paid


def fates():
    reach = type("Reach", (), {"destroys": False})
    return [PP.answer_fate(n, reach) for n in
            ("Otawara, Soaring City", "Swords to Plowshares")]


def vigor():
    out = []
    for names in ((), ("Primal Vigor",)):
        g = game(*names)
        o = g.opponents[0]
        out.append((SX.tokens(g, o, 1), SX.counters(g, o, 2)))
    return out


def fates_of_rendmaws():
    reach = type("Reach", (), {"destroys": False})
    return (PP.answer_fate("Nameless Inversion", reach),
            "Swamp" in EN.land_types(land("Everywhere token")))


def creature():
    return next(c for c in PD.cards() if c.kind == "creature")


def burned(*names):
    out = []
    for card in (creature(), next(c for c in PD.cards()
                                  if c.kind == "perm"), None):
        g = game()
        for n in names:
            R.put(g, OWN[n])
        o, life, lib = g.opponents[0], g.your_life, len(g.library)
        PD.ping_player(g, o, None, 3, card)
        out.append((life - g.your_life, lib - len(g.library)))
    return out


def aimed(*names):
    g = game(lands=0)
    bear = R.bear(g)
    for n in names:
        R.put(g, OWN[n])
    text = ("one", "destroy", "C", 1, 99, 0, 0)
    OPP._spot_at_you(g, PD.rolls(g, 0), g.opponents[0], (creature(), "ability"), text=text,
                     source=creature())
    return any(p is bear for p in g.board)


def heard():
    g, told = game(), []
    g.on_creature_exiled = lambda n: told.append(("exiled", n))
    g.you_sacrificed = lambda p: told.append(("sacrificed", p.is_token))
    g.pod_tokens_enter = lambda kind, n, p, t, fly: told.append((kind, fly))
    o = g.opponents[0]
    OPP.pod_token(g, o, "Bird", 1, 1, fly=True)
    OPP.kill_pod_bodies(g, o, exiled=True)
    rat = EN.Permanent(card=EN.Card(name="Rat token", power=1, toughness=1,
                                    types=frozenset({"Creature"})),
                       sick=False, is_token=True)
    g.board.append(rat)
    OPP.sacrifice_yours(g, rat)
    return told


def tormented(treasures):
    g = game()
    o = g.opponents[0]
    o.deck.hand.clear()
    o.perms, o.life, o.treasures = [], 40.0, treasures
    before = [r.life for r in g.opponents]
    PP.torment(g, 2)
    return before[0] - o.life, o.treasures


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("A a karoo makes one of each", karoo(), ["B", "W"])
    check("B scry, surveil, neither", [enters(n) for n in (
        "Temple of Silence", "Elegant Parlor", "Plains")],
        [(True, False, 5), (False, True, 4), (False, False, 5)])
    check("C Bojuka Bog", bog(), [3, 0])
    sides = [land_side(40, 3), land_side(40, 9), land_side(10, 3)]
    check("D 3 life for an untapped land side", [s[:3] for s in sides],
          [(True, False, 3), (True, True, 0), (True, True, 0)])
    check("E a land side is a landfall", [s[3] for s in sides], [1, 1, 1])
    check("F the Talisman's pain", (talisman("W"), talisman("C")), (1, 0))
    check("G a forced discard under Necropotence",
          (discarded(), discarded("Necropotence")), ((0, 1), (0, 0)))
    check("H the Vault's turn is over", vault(), [True, False])
    check("I a countered Deluge is paid for", deluge(), (True, True))
    check("J fates", fates(), ["hand", "exile"])
    check("K Primal Vigor is symmetric", vigor(), [(1, 2), (2, 4)])
    check("L Inversion's and Everywhere's text", fates_of_rendmaws(),
          ("destroy", True))
    check("M the Angel mills damage, not loss",
          (burned(), burned("Angel of Suffering")),
          ([(3, 0)] * 3, [(0, 6), (0, 6), (3, 0)]))
    check("N the Emissary", (burned("Serra's Emissary"), aimed(),
                             aimed("Serra's Emissary")),
          ([(0, 0), (3, 0), (3, 0)], False, True))
    check("O the hooks", heard(),
          [("Bird", True), ("exiled", 1), ("sacrificed", True)])
    check("P Torment takes a Treasure", (tormented(0), tormented(1)),
          ((6.0, 0), (3.0, 0)))
    return set(FAIL)


def most_cards(g):
    o = max(g.opponents, key=lambda o: len(o.deck.graveyard))
    o.deck.graveyard.clear()


def by_hand(g, card, tapped=None):
    p = EN.Permanent(card=card, tapped=bool(tapped), sick=True)
    g.board.append(p)
    return p


MUTS = (
    ("no land has an enter trigger", {"B", "C"}, EN, "LAND_ENTERS", {}),
    ("the graveyard with the most cards", {"C"}, OPP, "exile_a_graveyard",
     most_cards),
    ("3 life is never paid", {"D"}, EN, "bolt_land", lambda *a, **k: False),
    ("3 life is always paid", {"D"}, EN, "BOLT_LANDS", None),
    ("a land side is put down by hand", {"E"}, EN, "enter_land", by_hand),
    ("the Talisman is painless", {"F"}, EN, "PAIN_ON_COLOURED_TAP", {}),
    ("Necropotence is not asked", {"G"}, EN, "put_discarded",
     lambda g, c: g.graveyard.append(c)),
    ("the additional cost is not paid", {"I"}, OPP, "pay_deluge",
     lambda g: 0),
    ("Otawara has no fate of its own", {"J", "L"}, PP, "ABILITY_FATE", {}),
    ("the Angel is not asked", {"M"}, EN, "damage_you", lambda g, n: n),
    ("the Emissary is not asked", {"N"}, OPP, "protected_from_creatures",
     lambda g: False),
    ("Primal Vigor is yours alone", {"K"}, SX, "vigor", lambda g: 1),
)


def always(g, card, preview=False):
    if not preview:
        EN.pay_life(g, 3)
    return True


def main() -> int:
    if not MUTATE:
        print("§0z400: the shared code's missing text\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, where, name, new in MUTS:
        if label == "3 life is always paid":
            name, new = "bolt_land", always
        print(f"-- {label}")
        old = getattr(where, name)
        setattr(where, name, new)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, old)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

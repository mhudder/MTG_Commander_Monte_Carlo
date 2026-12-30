#!/usr/bin/env python3
"""What the card-by-card audit of 2026-12-26 corrected (§0z389), each card on a
game state built by hand; its text is quoted where the engine reads it.

    python -m tests.test_card_audit
    python -m tests.test_card_audit --mutate   # 11 mutations, exact sets

MR. HOUSE
  A  an opponent told to sacrifice "a creature of their choice" gives up its
     smallest; "with the greatest power", its biggest (Myrkul's Edict 20)
  B  Danse Macabre at 15+: the two dearest creatures that died, an
     opponent's too, enter under your control
  C  Lightfoot Rogue on a 20: +3/+0, first strike and deathtouch
  D  Celebr-8000 on two 2s: menace and double strike, its power unchanged
  E  Professional Face-Breaker: a Treasure for each PLAYER your creatures
     dealt combat damage; and its Treasures past four are cards
  F  Lightning Greaves: your biggest new creature attacks, Mr. House taps the
     turn he arrives, and he cannot be targeted
  G  Delina copies your best creature though it is not attacking

THE DATHON LIST
  H  a removal chapter takes a plain creature (it costs no card)
  I  Avatar Kuruk's Spirits are not blocked; another 1/1 is
  J  Kiora III: the creature is yours, untapped, and its owner's no more
  K  Maximum Carnage I: every creature of the pod attacks, none of them you;
     in your next turn it is over
  L  Destiny Spinner: a land is X/X with trample this turn, a plain land
     after it, and stays dead if it died
  M  Cyclonic Rift overloaded at a board worth it, and not at a small one
  N  Arcane Denial: its target's controller draws two, you one

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the edict takes the toughest again                      -> A
  the raised creature of theirs does not come             -> B
  no keyword is granted                                   -> C, D, L
  House has no Greaves clause (`has` says no)             -> F
  Delina's payoff list is empty and only attackers count  -> G
  a chapter answers engines only                          -> H
  nothing of yours is unblockable                         -> I
  nobody is turned away                                   -> K
  the Spinner's land is an earthbent one                  -> L
  `rift_overload_min` 0                                   -> M
  the gift of Arcane Denial is not given                  -> N
"""
import sys

import edhmc.engine as EN
import edhmc.house as H
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.saga as SA
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
LIST = {d: build_pending(d)[:2] for d in ("house", "dathonlist")}
MINE = {d: {c.name: c for c in [*cards, cmd]}
        for d, (cards, cmd) in LIST.items()}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(deck, *names, lands=0, rolls=None, **cfg):
    """Turn 3, quiet opponents, these permanents of yours; every die shows
    `rolls`' next."""
    cards, cmd = LIST[deck]
    kind = H.HouseGame if deck == "house" else SA.SagaGame
    g = P.quiet(kind(list(cards), cmd, dict(DEFAULT_CFG, turns=20,
                                            **{**cfg, **CFG}), 7))
    g.board, g.hand, g.graveyard, g.turn = EN.Board(), [], [], 3
    for n in names:
        put(g, deck, n)
    basic = "Mountain" if deck == "house" else "Forest"
    for _ in range(lands):
        put(g, deck, basic)
    if rolls is not None:
        left = list(rolls)
        g.roll = lambda sides, n=1, source="", keep=None, modifier=0, \
            gates=(): [left.pop(0) for _ in range(keep or n)]
    return g


def put(g, deck, name, sick=False):
    return g.make_permanent(MINE[deck][name], sick=sick)


def sizes(o):
    return sorted((b.power, b.toughness) for b in OPP.pod_bodies(g_of[0], o))


g_of = [None]


def house_cases():
    g = g_of[0] = game("house")
    a, b, _c = g.opponents
    for o in (a, b):
        P.field(o, P.body(1, 1), P.body(9, 2), P.body(2, 8))
    g.edict(a)
    g.edict(b, biggest=True)
    check("A its choice is its smallest; the greatest power is its biggest",
          (sizes(a), sizes(b)), ([(2, 8), (9, 2)], [(1, 1), (2, 8)]))

    g = g_of[0] = game("house", "Brazen Dwarf", rolls=[15])
    big = max((c for c in P.CARD.values() if c.body is not None
               and not c.effects and not c.statics and not c.tricky
               and c.body.toughness > 0), key=lambda c: c.mv)
    P.field(a := g.opponents[0], big.name)
    g.danse(MINE["house"]["Danse Macabre"])
    check("B Danse Macabre 15+: theirs and yours, on your side",
          (sorted(p.card.name for p in g.board), len(a.deck.graveyard),
           len(g.graveyard)),
          (sorted(["Brazen Dwarf", f"Stolen {big.name}"]), 0, 0))

    g = game("house", "Lightfoot Rogue", rolls=[20])
    rogue = g.board[0]
    was = g.power_of(rogue)
    g.attack_triggers([rogue])
    check("C Lightfoot Rogue 20: +3/+0, first strike, deathtouch",
          (g.power_of(rogue) - was, OPP.first_strike_of(g, rogue),
           OPP.deathtouch_of(g, rogue)), (3, True, True))

    g = game("house", "Celebr-8000", rolls=[2, 2])
    celebr = g.board[0]
    was = g.power_of(celebr)
    g.begin_combat()
    check("D Celebr-8000 on two 2s: menace, double strike, no more power",
          (g.power_of(celebr) - was, OPP.menace_of(g, celebr),
           OPP.double_strike_of(g, celebr)), (0, True, True))

    g = game("house", "Professional Face-Breaker", "Hoarding Ogre")
    g.combat_losses = [(o, 2, [g.board[k]])
                       for k, o in enumerate(g.opponents[:2])]
    g.damage_triggers(list(g.board))
    made = sum(p.card is SA.TREASURE for p in g.board)
    g.tokens(SA.TREASURE, 6 - made)
    for _ in range(6):
        put(g, "house", "Mountain")
    g.treasure_cards()
    check("E Face-Breaker: two players hit, two Treasures; six are two cards",
          (made, len(g.playable), sum(p.card is SA.TREASURE
                                      for p in g.board)), (2, 2, 4))

    g = game("house", "Lightning Greaves", lands=4, rolls=[1, 1, 1])
    chief = g.make_permanent(g.commander, sick=True)
    ogre = put(g, "house", "Hoarding Ogre", sick=True)
    put(g, "house", "Brazen Dwarf", sick=True)
    g.wear_step(True)
    sent = [p.card.name for p in g.attackers()]
    g.house_activation()
    check("F Greaves: the Ogre attacks, Mr. House taps, and is no target",
          (sent, chief.tapped, OPP.commander_shrouded(g), ogre.tapped),
          (["Hoarding Ogre"], True, True, False))

    g = game("house", "Delina, Wild Mage", rolls=[3])
    put(g, "house", "Ancient Copper Dragon", sick=True)
    made = g.delina([g.board[0]])
    check("G Delina: a copy of the Dragon at home",
          [p.card.name for p in made], ["Ancient Copper Dragon"])


def dathon_cases():
    D = "dathonlist"
    reach = OPP.Reach(frozenset({"Creature"}), 1, 4, 0, destroys=True)
    g = game(D)
    P.field(g.opponents[0], P.body(3, 3))
    s = put(g, D, "The Wrath of Khan")
    g.answer_chapter(s, reach=reach)
    check("H a chapter takes a plain 3/3",
          len(OPP.pod_bodies(g, g.opponents[0])), 0)

    def connects(card):
        g = game(D)
        P.out(g, 1, 2)
        P.field(g.opponents[0], P.body(5, 5))
        g.opponents[0].life = 1.0           # it blocks what it can
        p = g.make_permanent(card, sick=False)
        return OPP.damage_through(g, [p], defender=g.opponents[0])
    check("I Kuruk's Spirit connects, a Goblin does not",
          (connects(SA.KURUK_SPIRIT), connects(SA.SOLDIER)), (1, 0))

    g = game(D)
    a = P.field(g.opponents[0], P.body(6, 5, mv=6), P.body(1, 1, mv=1))
    SA._kiora_3(g, put(g, D, "Kiora Bests the Sea God"))
    mine = g.board[-1]
    check("J Kiora III: the 6/5 is yours",
          (g.power_of(mine), g.toughness_of(mine), mine.tapped,
           [b.power for b in OPP.pod_bodies(g, a)]), (6, 5, False, [1]))

    g = game(D, "Summon: Bahamut", "Summon: Titan", "Summon: Kujata",
             "Setessan Champion")           # a board worth attacking, tapped
    for p in g.board:
        p.tapped = True
    for o in g.opponents:
        P.field(o, *[P.body(4, 4)] * 3)
    SA._carnage_1(g, None)
    life = g.your_life
    OPP.seat_attack(g, 0)
    sent = g.m["rival_attacks"]
    g.before_untap()
    check("K Carnage I: three attack, you take nothing, then it ends",
          (sent, life - g.your_life, OPP.turned_away(g)), (3, 0, False))

    def spun(g):
        return next((p for p in g.creatures() if p.card.is_land), None)
    g = game(D, "Destiny Spinner", "Exploration", "Cloud Key", lands=5)
    g.spinner_step()
    land = spun(g)
    now = (g.power_of(land), g.toughness_of(land), OPP.trample_of(g, land),
           land in g.attackers())
    g.end_turn()
    after = spun(g)
    g = game(D, "Destiny Spinner", lands=5)
    g.spinner_step()
    dead = spun(g)
    g.board.remove(dead)
    g.graveyard.append(dead.card)
    g.earthbend_returns()
    check("L Spinner: a 2/2 trampling land that attacks, for the turn; dead "
          "is dead", (now, after, len(g.graveyard)),
          ((2, 2, True, True), None, 1))

    def rift(mv):
        g = game(D, lands=6)
        put(g, D, "Island")
        g.hand = [MINE[D]["Cyclonic Rift"]]
        for o in g.opponents:
            P.field(o, P.body(2, 2, mv=mv), P.body(2, 2, mv=mv))
        g.rift_step()
        return sum(len(OPP.pod_bodies(g, o)) for o in g.opponents), \
            len(g.graveyard)
    check("M Cyclonic Rift: 30 mana of permanents bounced, 6 left alone",
          (rift(5), rift(1)), ((0, 1), (6, 0)))

    g = game(D)
    o = g.opponents[1]
    mine, theirs = len(g.hand), len(o.deck.hand)
    OPP.pod_gift(g, o, "Arcane Denial")
    check("N Arcane Denial: two for them, one for you",
          (len(o.deck.hand) - theirs, len(g.hand) - mine), (2, 1))


def run_cases():
    PASS.clear()
    FAIL.clear()
    house_cases()
    dathon_cases()
    return set(FAIL)


def _attackers_only(self, attackers):
    copy = max(attackers, key=self.power_of).card
    return self.tokens(copy, 1, tapped=True)


def _earthbent(self):
    REAL_SPIN(self)
    self.spun = set()


REAL_SPIN = SA.SagaGame.spinner_step
REAL_CHAPTER = SA.SagaGame.answer_chapter
REAL_HAS = H.HouseGame.has
REAL_PIECES = OPP.answer_pieces

MUTATIONS = {
    "the edict takes the toughest again": (
        H.HouseGame, "edict",
        lambda self, o, biggest=False: OPP.kill_pod_count(self, o, 1), {"A"}),
    "the raised creature of theirs does not come": (
        H.HouseGame, "take_dead", lambda self, o, body: None, {"B"}),
    "no keyword is granted": (SA.SagaGame, "grant",
                              lambda self, perm, *kws: None, {"C", "D", "L"}),
    "House has no Greaves clause": (
        H.HouseGame, "has",
        lambda self, n: n != "Lightning Greaves" and REAL_HAS(self, n),
        {"F"}),
    "Delina copies attackers only": (H.HouseGame, "delina", _attackers_only,
                                     {"G"}),
    "a chapter answers engines only": (
        OPP, "answer_pieces",
        lambda g, name, reach, anything=False: REAL_PIECES(g, name, reach),
        {"H"}),
    "nothing of yours is unblockable": (OPP, "unblockable_ids",
                                        lambda g: set(), {"I"}),
    "nobody is turned away": (OPP, "turned_away", lambda g: False, {"K"}),
    "the Spinner's land is an earthbent one": (SA.SagaGame, "spinner_step",
                                               _earthbent, {"L"}),
    "rift_overload_min 0": (None, "rift_overload_min", 0, {"M"}),
    "Arcane Denial's gift is not given": (PD, "they_draw",
                                          lambda g, n, who=None: None, {"N"}),
}


def main() -> int:
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    good = 0
    for label, (obj, attr, value, want) in MUTATIONS.items():
        real = getattr(obj, attr) if obj else None
        if obj:
            setattr(obj, attr, value)
        else:
            CFG[attr] = value
        try:
            broke = run_cases()
        finally:
            CFG.clear()
            if obj:
                setattr(obj, attr, real)
        ok = broke == want
        good += ok
        print(f"   {label}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    n = len(MUTATIONS)
    print(f"{good} passed, {n - good} failed ({n} mutations, exact sets)")
    return 0 if good == n else 1


if __name__ == "__main__":
    sys.exit(main())

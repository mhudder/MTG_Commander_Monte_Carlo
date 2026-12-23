#!/usr/bin/env python3
"""Queue item 56 (§0z284): three cards that read a per-round constant where
the pod now has an event or a property, each behind its own switch, OFF.

    python -m tests.test_pod_flat_rates
    python -m tests.test_pod_flat_rates --mutate   # 12 mutations

    Texts, Scryfall, verified 2026-11-30:
    Arasta of the Endless Web  Reach / Whenever an opponent casts an INSTANT
                         OR SORCERY spell, create a 1/2 green Spider
                         creature token with reach.
    March of the World Ooze    ... / Whenever an opponent casts a spell, IF
                         IT'S NOT THEIR TURN, you create a 3/3 green
                         Elephant creature token.
    Land Tax             At the beginning of your upkeep, if an opponent
                         controls more lands than you, you may search your
                         library for up to three basic land cards, ...
    Polluted Bonds       Whenever a land an opponent controls enters, that
                         player loses 2 life and you gain 2 life.
    Olórin's Searing Light  Each opponent exiles a creature with the
                         greatest power among creatures that player
                         controls. / Spell mastery -- ... deals damage to
                         each opponent equal to the power of the creature
                         they exiled.

THE SWITCHES: `rendmaw_pod_casts` (Arasta and March hear
`opponents.pod_cast`), `pod_land_counts` (Land Tax and Polluted Bonds read
the pod's land drops, `opponents.pod_lands`), `searing_light_bodies`
(Searing Light reads the pod's bodies).

CASES
  A  OFF: the pod's casts reach neither Arasta nor March
  B  ON: a counterspell on YOUR turn: one Elephant, one Spider (every
     counterspell is an instant)
  C  ON: a body and a route piece, each on its caster's OWN turn, March and
     Arasta out: nothing (its own turn; a creature spell; a permanent)
  D  ON: seat 1's removal on seat 0's turn, March out: one Elephant
  E  ON: 400 spot-removal casts, Arasta out: about POD_SPELL_SHARE["spot"]
     (0.6863) of them make a Spider -- between 235 and 315
  F  ON: `countered` with March and Arasta out: ONE Elephant and ONE
     Spider -- the counterspell is heard through `pod_cast`, not again
     through `opponent_cast_on_your_turn`
  G  upkeep with Arasta out: OFF rolls its stream once; ON does not, and
     counts the replaced roll
  H  ON with the pod's mana model off: the flat stand-ins -- `countered`
     makes an Elephant through the old hook, and upkeep rolls
  I  OFF, Land Tax on turn 6 with 5 lands: the flat plateau (6) is more:
     three basics
  J  ON, the same: the best opponent's row at turn 5 is 4 lands: nothing;
     with 2 lands your removal gave seat 1, 6: three basics
  L  ON, Polluted Bonds on seat 1's turn 7, its row 6 -> 8 (a drop and a
     ramp land): seat 1 loses 4, you gain 4
  M  ON, Bonds on turn 8 (row 8 -> 8, a miss): nothing; on turn 10, past
     the plateau (row 9 -> 10): one drain
  N  ON, your Path to Exile gives seat 2 a land: Bonds drains seat 2
  O  OFF: the gift is not heard; the seat round is the flat one drain
  P  ON, Searing Light with spell mastery: seat 0 (powers 2, 5, 1) exiles
     the 5 and takes 5; nothing DIED (`pod_bodies_killed`)
  Q  ON: a 0-power body exiled deals nothing; a seat with 0.7 creatures
     (no whole one) exiles nothing and takes nothing
  R  ON without spell mastery: the 5 still leaves, nobody takes damage
  S  OFF: the count path -- one creature each, the newest leaving, and
     2.5 to every living player
  T  ON with none of the cards out: no change and no reach

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  pod_cast_heard does nothing                     -> B, D, E, F
  March ignores whose turn it is                  -> C
  Arasta hears every kind (a share of 1 each)     -> C, E
  the counterspell hook is not silenced under ON  -> F
  rendmaw_pod_casts ignores the mana model        -> H
  pod_lands ignores the lands your removal gave   -> J
  pod_lands reads the turn after                  -> J, L, M
  the gift hook is gone                           -> N
  Searing Light exiles the newest body            -> P, R
  Searing Light's exile is a death                -> P
  searing_light_bodies never on                   -> P, Q, R
  every switch always on                          -> A, G, H, I, O, S

UNMUTATED, and written down (§0z15): T is a negative case, each of its
halves broken by the mutation that would make a card fire without being
out (none is written: `g.has` is the engines' own gate). There is no K:
a dead opponent's lands are not read (`living`), which no mutation here
breaks without breaking every pod read. The OFF legs as a whole are pinned
by identity, not by a case: the staged lists played at the commit before
and after, every output key (§0z126, §0z284).
"""
import random
import sys

import edhmc.decks._pod_mana as PM
import edhmc.engine as EN
import edhmc.rendmaw as RM_
import edhmc.karlov as K
import edhmc.lorehold as L
import edhmc.opponents as OPP
from edhmc.decks import karlov_v2 as KM
from edhmc.decks import lorehold_v17 as LM
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


RDECK, RCMD = RM.build()
KDECK, KCMD = KM.build()
LDECK, LCMD = LM.build()


def card(deck, name):
    return next(c for c in deck if c.name == name)


MARCH = card(RDECK, "March of the World Ooze")
ARASTA = card(RDECK, "Arasta of the Endless Web")
LAND_TAX = card(KDECK, "Land Tax")
SEARING = card(LDECK, "Olórin's Searing Light")
BONDS = KM.POLLUTED_BONDS
SPELL = EN.Card(name="Big Spell", types=frozenset({"Sorcery"}),
                cost={"gen": 6}, threat=9.0)


# ---------------------------------------------------------------------------
# rendmaw: Arasta and March
# ---------------------------------------------------------------------------
def rgame(*cards, on=True, **cfg):
    g = RM_.Game(list(RDECK), RCMD,
                dict(DEFAULT_CFG, turns=20, rendmaw_pod_casts=on, **cfg),
                random.Random(1), seed_for_pod=1)
    g.board = EN.Board()
    for c in cards:
        g.board.append(EN.Permanent(card=c, sick=False))
    g.turn = 8
    g.counter_rolls = [[[0.0] * len(g.opponents)
                        for _ in range(OPP.N_COUNTER_SLOTS)]
                       for _ in range(40)]
    for o in g.opponents:
        o.counters_left = 1
        o._pcache = dict(o.p, counter=1.0)
        o.mana_left = 10.0
    return g


def tokens(g, name):
    return sum(1 for p in g.board if p.card.name == f"{name} token")


def made(g):
    return (tokens(g, "Elephant"), tokens(g, "Spider"))


# ---------------------------------------------------------------------------
# karlov: Land Tax and Polluted Bonds
# ---------------------------------------------------------------------------
# lands at the end of turn t = 0..12: a miss on turn 5, two lands (a drop
# and a ramp land) on turns 6 and 7, a miss on turn 8, one on 9 and on 10
LANDS = [0, 1, 2, 3, 4, 4, 6, 8, 8, 9, 10, 10, 10]
ROWS = tuple(OPP.PodMana(float(n), 0, float(n), float(n)) for n in LANDS)


def kgame(*cards, on=True, turn=6, **cfg):
    g = K.KarlovGame(list(KDECK), KCMD,
                     dict(DEFAULT_CFG, turns=20, pod_land_counts=on, **cfg),
                     4242)
    g.board = EN.Board()
    g.hand = []
    g.library = [c for c in KDECK if c.name in ("Plains", "Swamp")][:6]
    g.your_life = 40.0
    g.turn = turn
    for o in g.opponents:
        o.life = 40.0
        o.mana_rows = ROWS
        o.gift_lands = 0.0
    for c in cards:
        g.board.append(EN.Permanent(card=c, sick=False))
    return g


def with_lands(g, n):
    plains = card(KDECK, "Plains")
    for _ in range(n):
        g.board.append(EN.Permanent(card=plains, sick=False))
    return g


def olives(g):
    return [o.life for o in g.opponents]


# ---------------------------------------------------------------------------
# lorehold: Olórin's Searing Light
# ---------------------------------------------------------------------------
def body(power):
    return OPP.PodBody(3, 2, False, power, power == 0, False, False)


def lgame(on=True, mastery=True):
    g = L.LoreholdGame(list(LDECK), LCMD,
                       dict(DEFAULT_CFG, turns=20, searing_light_bodies=on), 1)
    g.board = EN.Board()
    g.graveyard = ([c for c in LDECK if "Sorcery" in c.types][:2]
                   if mastery else [])
    pools = [(body(2), body(5), body(1)), (body(0),), (body(4),)]
    counts = [3.0, 1.0, 0.7]
    for o, pool, n in zip(g.opponents, pools, counts):
        o.life = 40.0
        o.body_pool = pool
        o.bodies, o.body_tapped, o.next_body = [], [], 0
        o.creatures = n
    return g


def powers(g, o):
    return [b.power for b in OPP.pod_bodies(g, o)]


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []

    # -- rendmaw ------------------------------------------------------------
    g = rgame(MARCH, ARASTA, on=False)
    OPP.pod_cast(g, g.opponents[0], "spot")
    OPP.pod_cast(g, g.opponents[0], "counter")
    check("A OFF: the pod's casts reach neither", made(g), (0, 0))

    g = rgame(MARCH, ARASTA)
    OPP.pod_cast(g, g.opponents[0], "counter")
    check("B ON: a counterspell on your turn: Elephant and Spider",
          (made(g), g.m["pod_casts_heard"]), ((1, 1), 1))

    g = rgame(MARCH, ARASTA)
    g.pod_seat = 0
    OPP.pod_cast(g, g.opponents[0], "body")
    OPP.pod_cast(g, g.opponents[0], "piece",
                 OPP.ThreatPiece("Enchantment", 0, 3, 1))
    check("C ON: a body and a piece on the caster's own turn: nothing",
          made(g), (0, 0))

    g = rgame(MARCH)
    g.pod_seat = 0
    OPP.pod_cast(g, g.opponents[1], "body")
    check("D ON: seat 1's spell on seat 0's turn: one Elephant",
          made(g), (1, 0))

    g = rgame(ARASTA)
    for _ in range(400):
        OPP.pod_cast(g, g.opponents[0], "spot")
    n = g.m["arasta_pod_spiders"]
    check(f"E ON: 400 spot casts make {n} Spiders, about 0.6863 of them",
          235 <= n <= 315, True)

    g = rgame(MARCH, ARASTA)
    for o in g.opponents:                    # one counterspell at the table
        o.deck.hand = []
    from edhmc.pod_decks import cards
    g.opponents[0].deck.hand = [next(c for c in cards()
                                     if c.name == "Counterspell")]
    g.opponents[0].deck.coloured = False
    got = OPP.countered(g, SPELL, 0)
    check("F ON: countered -- one Elephant, one Spider, heard once",
          (got, made(g)), (True, (1, 1)))

    used = []
    for on in (False, True):
        g = rgame(ARASTA, on=on)
        g.hand, g.library = [], list(RDECK)
        RM_.upkeep(g)
        used.append((g.crn.used.get("arasta", 0),
                     g.m["arasta_rolls_replaced"]))
    check("G upkeep: OFF rolls once; ON replaces the roll", used,
          [(1, 0), (0, 1)])

    g = rgame(MARCH, ARASTA, pod_mana=False)
    OPP.countered(g, SPELL, 0)
    g.hand, g.library = [], list(RDECK)
    RM_.upkeep(g)
    check("H ON, mana model off: the flat stand-ins run",
          (tokens(g, "Elephant"), g.crn.used.get("arasta", 0)), (1, 1))

    # -- karlov: Land Tax ---------------------------------------------------
    g = with_lands(kgame(LAND_TAX, on=False), 5)
    check("I OFF: turn 6, 5 lands: the plateau's 6 is more: three",
          EN.land_tax(g), 3)

    g = with_lands(kgame(LAND_TAX), 5)
    first = EN.land_tax(g)
    g = with_lands(kgame(LAND_TAX), 5)
    g.opponents[1].gift_lands = 2.0
    second = EN.land_tax(g)
    check("J ON: row 5 is 4 lands: none; with 2 given to seat 1: three",
          (first, second), (0, 3))

    # -- karlov: Polluted Bonds ---------------------------------------------
    g = kgame(BONDS, turn=7)
    K.polluted_bonds(g, only=g.opponents[1])
    check("L ON: seat 1's turn 7, two lands enter: it loses 4, you +4",
          (olives(g), g.your_life), ([40.0, 36.0, 40.0], 44.0))

    g = kgame(BONDS, turn=8)
    K.polluted_bonds(g, only=g.opponents[0])
    miss = (olives(g), g.your_life)
    g = kgame(BONDS, turn=10)
    K.polluted_bonds(g, only=g.opponents[0])
    check("M ON: a miss on turn 8: nothing; turn 10, past the plateau: one",
          (miss, (olives(g), g.your_life)),
          (([40.0] * 3, 40.0), ([38.0, 40.0, 40.0], 42.0)))

    g = kgame(BONDS)
    OPP.pod_gift(g, g.opponents[2], "Path to Exile")
    check("N ON: Path to Exile gives seat 2 a land: Bonds drains it",
          (olives(g), g.your_life), ([40.0, 40.0, 38.0], 42.0))

    g = kgame(BONDS, on=False, turn=7)
    OPP.pod_gift(g, g.opponents[2], "Path to Exile")
    K.polluted_bonds(g, only=g.opponents[1])
    check("O OFF: the gift is not heard; the flat seat round drains once",
          (olives(g), g.your_life), ([40.0, 38.0, 40.0], 42.0))

    # -- lorehold: Olórin's Searing Light -----------------------------------
    g = lgame()
    L.apply_spell_effects(g, SEARING)
    o0 = g.opponents[0]
    check("P ON: seat 0 exiles its 5 and takes 5; nothing died",
          (powers(g, o0), o0.creatures, o0.life, g.m["pod_bodies_killed"]),
          ([2, 1], 2.0, 35.0, 0))

    g = lgame()
    L.apply_spell_effects(g, SEARING)
    o1, o2 = g.opponents[1], g.opponents[2]
    check("Q ON: a 0-power body deals 0; 0.7 creatures exiles nothing",
          (o1.creatures, o1.life, o2.creatures, o2.life),
          (0.0, 40.0, 0.7, 40.0))

    g = lgame(mastery=False)
    L.apply_spell_effects(g, SEARING)
    check("R ON, no spell mastery: the 5 leaves, no damage",
          (powers(g, g.opponents[0]), olives(g)), ([2, 1], [40.0] * 3))

    g = lgame(on=False)
    L.apply_spell_effects(g, SEARING)
    check("S OFF: one creature each, the newest leaving; 2.5 to each",
          (powers(g, g.opponents[0]), [o.creatures for o in g.opponents],
           olives(g)),
          ([2, 5], [2.0, 0.0, 0.0], [37.5] * 3))

    # -- none of the cards out ------------------------------------------------
    g = rgame()
    for kind in ("spot", "counter", "wipe", "body"):
        OPP.pod_cast(g, g.opponents[1], kind)
    rq = (made(g), g.m["pod_casts_heard"])
    g = with_lands(kgame(), 2)
    kq = (EN.land_tax(g), g.m["land_tax_pod_reads"])
    K.polluted_bonds(g, only=g.opponents[1])
    check("T ON, no card out: no change, no reach",
          (rq, kq, olives(g), g.m["bonds_pod_reads"]),
          (((0, 0), 0), (0, 0), [40.0] * 3, 0))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Queue item 56: three flat rates on the pod's own events\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_lands = OPP.pod_lands
    real_kill = OPP.kill_pod_bodies

    def old_hook(self, opp_index):
        RM_.march_elephant(self)
        RM_.arasta_spider(self)

    def no_gift(g, o, t):
        o_gift, o.gift_lands = o.gift_lands, 0.0
        try:
            return real_lands(g, o, t)
        finally:
            o.gift_lands = o_gift

    def newest(g, o):
        bodies = OPP.pod_bodies(g, o)
        if not bodies:
            return None
        b = bodies[-1]
        o.creatures = max(0.0, o.creatures - 1)
        OPP.pod_bodies(g, o)
        return b

    def as_death(g, o):
        bodies = OPP.pod_bodies(g, o)
        if not bodies:
            return None
        k = max(range(len(bodies)), key=lambda i: bodies[i].power)
        b = bodies[k]
        real_kill(g, o, lambda x, it=iter(range(len(bodies))): next(it) == k)
        return b

    every = {k: 1.0 for k in OPP.POD_SPELL_KINDS}
    on = lambda g: True                                        # noqa: E731
    muts = {
        "pod_cast_heard does nothing":
            ({"B", "D", "E", "F"}, [(RM_, "pod_cast_heard",
                                     lambda g, o, what: None)]),
        "March ignores whose turn it is":
            ({"C"}, [(OPP, "on_own_turn", lambda g, o: False)]),
        "Arasta hears every kind":
            ({"C", "E"}, [(PM, "POD_SPELL_SHARE", every)]),
        "the counterspell hook is not silenced under ON":
            ({"F"}, [(RM_.Game, "opponent_cast_on_your_turn", old_hook)]),
        "rendmaw_pod_casts ignores the mana model":
            ({"H"}, [(RM_, "rendmaw_pod_casts_on",
                      lambda g: bool(g.cfg.get("rendmaw_pod_casts")))]),
        "pod_lands ignores the lands your removal gave":
            ({"J"}, [(OPP, "pod_lands", no_gift)]),
        "pod_lands reads the turn after":
            ({"J", "L", "M"}, [(OPP, "pod_lands",
                                lambda g, o, t: real_lands(g, o, t + 1))]),
        "the gift hook is gone":
            ({"N"}, [(K.KarlovGame, "on_pod_lands_entered",
                      lambda self, o, n: None)]),
        "Searing Light exiles the newest body":
            ({"P", "R"}, [(OPP, "exile_greatest_power", newest)]),
        "Searing Light's exile is a death":
            ({"P"}, [(OPP, "exile_greatest_power", as_death)]),
        "searing_light_bodies never on":
            ({"P", "Q", "R"}, [(L, "searing_light_bodies_on",
                                lambda g: False)]),
        "every switch always on":
            ({"A", "G", "H", "I", "O", "S"},
             [(RM_, "rendmaw_pod_casts_on", on),
              (OPP, "pod_land_counts_on", on),
              (L, "searing_light_bodies_on", on)]),
    }
    bad = 0
    for label, (want, patches) in muts.items():
        print(f"-- {label}")
        saved = [(mod, name, getattr(mod, name)) for mod, name, _ in patches]
        for mod, name, fn in patches:
            setattr(mod, name, fn)
        try:
            broke = run_cases()
        finally:
            for mod, name, real in saved:
                setattr(mod, name, real)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

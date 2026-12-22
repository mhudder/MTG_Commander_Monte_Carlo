#!/usr/bin/env python3
"""Queue item 54 (`karlov_pod_events`, OFF): karlov's pod payoffs hear the
POD'S OWN events -- its bodies entering (`opponents.bodies_entered`) and its
spells (`opponents.pod_cast`) -- in place of the flat rates
`opp_creatures_per_turn` and `opp_spells_per_turn`.

    python -m tests.test_karlov_pod_events
    python -m tests.test_karlov_pod_events --mutate   # 9 mutations

    Texts, Scryfall, verified 2026-11-29:
    Soul Warden          Whenever another creature enters, you gain 1 life.
    Suture Priest        Whenever another creature you control enters, you
                         may gain 1 life. / Whenever a creature an opponent
                         controls enters, you may have THAT PLAYER lose 1 life.
    Kambal, Consul of Allocation
                         Whenever an opponent casts a NONCREATURE spell, THAT
                         PLAYER loses 2 life and you gain 2 life.
    Sunscorch Regent     Flying / Whenever an opponent casts a spell, put a
                         +1/+1 counter on this creature and you gain 1 life.

CASES
  A  OFF: the flat round -- three seats, 2 creatures (Soul Warden +2)
  B  ON: the flat round makes no creature; its two creature slots with a
     payoff out are counted as reach
  C  ON: a count growing 2.0 -> 4.3 is two bodies entering: Soul Warden +2
  D  ON: 2.6 -> 2.9 crosses no integer: nothing
  E  ON: Suture Priest's lose-1 goes to THAT player (seat 0), not to the
     opponent closest to dying (seat 2, at 5)
  F  OFF: ... and to the closest to dying, as it always did
  G  ON: Kambal on a removal spell by seat 1: seat 1 loses 2, you gain 2
  H  ON: Kambal on a body (a creature spell): nothing
  I  ON: Kambal on an Enchantment route piece by seat 1: seat 1 loses 2
  J  ON: a Creature route piece: no Kambal drain, and it ENTERS (Soul Warden)
  K  ON: Sunscorch Regent on a body: +1 counter, +1 life
  L  OFF: the cast hook is inert -- Sunscorch hears nothing
  M  ON with the pod's mana model off: the spells keep the flat rate (four,
     Sunscorch), the creatures are still the pod's (Warden hears none)
  N  ON: `pod_spend` -> `pod_cast` -> the hook: Kambal hears a real spend
  O  ON: `charge_pieces` passes the piece: a Creature piece enters
  P  OPP_SPELL_PAYOFFS is exactly the set of cards, in karlov's list and its
     catalog, for which `_opponent_spell` changes a life total or a counter
     (§0q: a hand-maintained set, derived and checked)
  Q  ON: with no payoff out, the pod's events change nothing and count no
     reach; with Kambal out, one spell is one reach

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  bodies_entered never calls the hook            -> C, E
  pod_cast hears nothing (the hook gone)         -> N, O
  every pod spell read as noncreature            -> H, J, O
  drain ignores "that player"                    -> G, I, N
  damage_single ignores its target               -> E, G, I, N
  the flat creatures still run under the switch  -> B, M
  the spells never fall back with the mana off   -> M
  OPP_SPELL_PAYOFFS is empty                     -> P, Q
  the switch is always on                        -> A, F, L

UNMUTATED, and written down (§0z15): D and H are negative cases, each
broken by the mutation that would make it fire (D by none -- the rounding is
`_arrival_mvs`' and a mutation of it would move every pod; H by the
noncreature one). K is Sunscorch's existing text, pinned by the OFF tables.
The OFF leg as a whole is pinned by identity, not by a case: the staged
lists played at the commit before and after, every output key (§0z126).
"""
import sys

import edhmc.engine as EN
import edhmc.karlov as K
import edhmc.opponents as OPP
from edhmc.decks import karlov_v2 as KM
from edhmc.experiment import DEFAULT_CFG
from edhmc.ledger.karlov import CATALOG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


KDECK, KCMD = KM.build()
FILLER = [EN.Card(name=f"Filler {i}", types=frozenset({"Sorcery"}),
                  cost={"gen": 1}) for i in range(30)]


def kcard(name):
    return next(c for c in KDECK if c.name == name)


def kgame(*cards, on=True, turn=6, low2=False, **cfg):
    g = K.KarlovGame(list(KDECK), KCMD,
                     dict(DEFAULT_CFG, turns=20, karlov_pod_events=on, **cfg),
                     4242)
    g.board = EN.Board()
    g.hand = []
    g.library = list(FILLER)
    g.your_life = 40.0
    g.turn = turn
    for i, o in enumerate(g.opponents):
        o.creatures = float(2 + i)              # 2, 3, 4
        o.life = 40.0
        o.mana_left = 10.0
    if low2:
        g.opponents[2].life = 5.0               # the closest to dying
    for c in cards:
        g.board.append(EN.Permanent(card=c, sick=False))
    return g


def olives(g):
    return [o.life for o in g.opponents]


def seat_round(g):
    for i in range(len(g.opponents)):
        K.seat_activity(g, i)


def regent(g):
    return next(p for p in g.board if p.card.name == "Sunscorch Regent")


def run_cases():
    global PASS, FAIL
    PASS, FAIL = [], []
    warden = kcard("Soul Warden")
    priest = kcard("Suture Priest")
    kambal = kcard("Kambal, Consul of Allocation")
    sunscorch = kcard("Sunscorch Regent")

    # -- the flat round, OFF and ON ---------------------------------------------
    g = kgame(warden, on=False)
    seat_round(g)
    check("A OFF: the flat round, Soul Warden +2", g.your_life, 42.0)
    g = kgame(warden)
    seat_round(g)
    check("B ON: no flat creature; two slots counted as reach",
          (g.your_life, g.m["pod_payoff_events"]), (40.0, 2))

    # -- bodies entering ----------------------------------------------------------
    g = kgame(warden)
    o = g.opponents[0]
    o.creatures = 4.3
    OPP.bodies_entered(g, o, 2.0)
    check("C ON: 2.0 -> 4.3 is two bodies, Soul Warden +2",
          (g.your_life, g.m["pod_bodies_heard"]), (42.0, 2))
    g = kgame(warden)
    o = g.opponents[0]
    o.creatures = 2.9
    OPP.bodies_entered(g, o, 2.6)
    check("D ON: 2.6 -> 2.9 crosses nothing", g.your_life, 40.0)

    # -- Suture Priest's "that player" --------------------------------------------
    g = kgame(priest, low2=True)
    o = g.opponents[0]
    o.creatures = 3.0
    OPP.bodies_entered(g, o, 2.0)
    check("E ON: Suture Priest drains THAT player", olives(g),
          [39.0, 40.0, 5.0])
    g = kgame(priest, on=False, low2=True)
    K.creature_entered(g, mine=False, opp=g.opponents[0])
    check("F OFF: ... the closest to dying, as before", olives(g),
          [40.0, 40.0, 4.0])

    # -- Kambal: noncreature spells, that player ----------------------------------
    g = kgame(kambal, low2=True)
    K.pod_spell_cast(g, g.opponents[1], "spot", None)
    check("G ON: Kambal on removal by seat 1",
          (olives(g), g.your_life), ([40.0, 38.0, 5.0], 42.0))
    g = kgame(kambal, low2=True)
    K.pod_spell_cast(g, g.opponents[1], "body", None)
    check("H ON: Kambal on a creature spell: nothing",
          (olives(g), g.your_life), ([40.0, 40.0, 5.0], 40.0))
    g = kgame(kambal, low2=True)
    K.pod_spell_cast(g, g.opponents[1], "piece",
                     OPP.ThreatPiece("Enchantment", 1, 2, 1))
    check("I ON: Kambal on an Enchantment piece",
          (olives(g), g.your_life), ([40.0, 38.0, 5.0], 42.0))
    g = kgame(kambal, warden, low2=True)
    K.pod_spell_cast(g, g.opponents[1], "piece",
                     OPP.ThreatPiece("Creature", 1, 2, 1))
    check("J ON: a Creature piece: no drain, and it enters",
          (olives(g), g.your_life, g.m["pod_pieces_entered"]),
          ([40.0, 40.0, 5.0], 41.0, 1))

    # -- Sunscorch Regent ---------------------------------------------------------
    g = kgame(sunscorch)
    K.pod_spell_cast(g, g.opponents[0], "body", None)
    check("K ON: Sunscorch on a body: +1 counter, +1 life",
          (regent(g).counters, g.your_life), (1, 41.0))
    g = kgame(sunscorch, on=False)
    g.on_pod_cast(g.opponents[0], "spot", None)
    check("L OFF: the cast hook is inert",
          (regent(g).counters, g.your_life), (0, 40.0))
    g = kgame(sunscorch, warden, pod_mana=False)
    seat_round(g)
    check("M ON, pod mana off: four flat spells, no flat creature",
          (regent(g).counters, g.your_life), (4, 44.0))

    # -- the wiring in opponents.py -----------------------------------------------
    g = kgame(kambal, low2=True)
    OPP.pod_spend(g, g.opponents[1], 2, "spot")
    check("N ON: pod_spend -> pod_cast -> Kambal",
          (olives(g), g.your_life), ([40.0, 38.0, 5.0], 42.0))
    g = kgame(warden)
    o = g.opponents[1]
    o.pieces = (OPP.ThreatPiece("Creature", 1, 2, 1),)
    o.piece_lands = [OPP.pod_turn(g)]
    OPP.charge_pieces(g, o)
    check("O ON: charge_pieces passes the piece; a Creature enters",
          (g.your_life, g.m["pod_pieces_entered"]), (41.0, 1))

    # -- OPP_SPELL_PAYOFFS, derived -----------------------------------------------
    pool = {c.name: c for c in KDECK}
    pool.update(CATALOG[1])
    pays = set()
    for name, card in sorted(pool.items()):
        if card.is_land:
            continue
        g = kgame(card)
        before = (g.your_life, olives(g), [p.counters for p in g.board])
        K._opponent_spell(g, opp=g.opponents[0], noncreature=True)
        if (g.your_life, olives(g), [p.counters for p in g.board]) != before:
            pays.add(name)
    check("P OPP_SPELL_PAYOFFS is what _opponent_spell pays for",
          sorted(set(K.OPP_SPELL_PAYOFFS)), sorted(pays))

    # -- reach --------------------------------------------------------------------
    g = kgame()
    o = g.opponents[0]
    o.creatures = 4.0
    OPP.bodies_entered(g, o, 2.0)
    K.pod_spell_cast(g, o, "spot", None)
    quiet = (g.your_life, olives(g), g.m["pod_payoff_events"])
    g = kgame(kambal)
    K.pod_spell_cast(g, g.opponents[0], "body", None)
    check("Q ON: no payoff, no change, no reach; Kambal out, one reach",
          (quiet, g.m["pod_payoff_events"]),
          ((40.0, [40.0, 40.0, 40.0], 0), 1))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Queue item 54: karlov's pod payoffs on the pod's own events\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_drain, real_single = K.drain, OPP.damage_single
    real_cast = K._opponent_spell

    def all_noncreature(g, o, what, piece):
        if not K.pod_events_on(g):
            return
        real_cast(g, opp=o, noncreature=True)

    def flat_always(g, creatures, spells):
        for _ in range(creatures):
            K.creature_entered(g, mine=False)
        for _ in range(spells):
            K._opponent_spell(g)

    muts = {
        "bodies_entered never calls the hook":
            ({"C", "E"}, OPP, "bodies_entered", lambda g, o, before: None),
        "pod_cast hears nothing":
            ({"N", "O"}, OPP, "pod_cast",
             lambda g, o, what, piece=None, card=None: None),
        "every pod spell read as noncreature":
            ({"H", "J", "O"}, K, "pod_spell_cast", all_noncreature),
        "drain ignores 'that player'":
            ({"G", "I", "N"}, K, "drain",
             lambda g, amount, target=None: real_drain(g, amount)),
        "damage_single ignores its target":
            ({"E", "G", "I", "N"}, OPP, "damage_single",
             lambda g, n, target=None: real_single(g, n)),
        "the flat creatures still run under the switch":
            ({"B", "M"}, K, "flat_activity", flat_always),
        "the spells never fall back with the mana off":
            ({"M"}, OPP, "pod_mana_on", lambda g: True),
        "OPP_SPELL_PAYOFFS is empty":
            ({"P", "Q"}, K, "OPP_SPELL_PAYOFFS", ()),
        "the switch is always on":
            ({"A", "F", "L"}, K, "pod_events_on", lambda g: True),
    }
    bad = 0
    for label, (want, mod, name, fn) in muts.items():
        print(f"-- {label}")
        real = getattr(mod, name)
        setattr(mod, name, fn)
        try:
            broke = run_cases()
        finally:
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

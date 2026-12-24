#!/usr/bin/env python3
"""A combat kill is that opponent's attack, with its own creatures (§0z346).

    python -m tests.test_combat_kills
    python -m tests.test_combat_kills --mutate    # 11 mutations, exact

Opponent 0's route is COMBAT and its kill is due on turn 6; its creatures are
set by hand (3/3s that cost 3). X is the creatures it controls, so four 3/3s
attack as 7/7 tramplers, 28 power.

CASES
  A  four 3/3s kill you at 28 life and not at 29: held, the clock a round on,
     and the finisher not spent
  B  the kill is in the COMBAT step: the main phase resolves nothing, and with
     no creatures there is no kill at all
  C  one attack a turn: a kill replaces the ordinary attack, the attackers are
     tapped after it, and the finisher is spent (`clock_rearm` rounds on)
  D  blocks count, trample too: a 5/5 blocker saves you at 28, a 0/1 at 28 also
     saves you by one, and neither at 23
  E  you are not lethal, a rival is: the rival dies of its life total, by the
     attack, and "whenever an opponent loses life" sees it
  F  a tax: with mana for three of the four you live at 28 and die at 21, and
     the mana is spent
  G  Serra's Emissary, and a round phased out: it does not attack you
  H  Teferi's Protection in hand is cast at a kill above `kill_size` too; you
     live, and the finisher is spent
  I  an opponent going in casts no wrath first; one whose attack kills nobody
     does
  J  its last piece landing this turn is answered when it kills somebody, not
     when it kills nobody
  K  NEIGHBOUR: a DRAIN kill still resolves in the main phase; and a tapped,
     stunned creature does not attack

  L  the route's own creature pieces attack from the turn after they land, count
     for X, and die as creatures do
  M  `kill_pump` is what each attacker gets past X
  N  a creature that arrives during the attack is behind the dead and lives
     (§0z370: the list of the dead ran out at it)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the overrun gives nothing            -> all but B and G
  no trample                           -> D
  it attacks whether or not it kills   -> A, C, E, F, G, I, J, K, L, M
  the finisher is never spent          -> A, C, H, M
  taxes are free                       -> F
  the main phase resolves it           -> all but G
  it wraths before going in            -> I
  no kill is idle                      -> J
  Teferi reads kill_size only          -> H
  a stunned creature attacks           -> K
  the route's creatures stay home      -> L
  the dead are a list that runs out    -> N
"""
import copy
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_kills as KL
import edhmc.shilgengar as SH_
from edhmc.decks import shilgengar_v1 as SH
from edhmc.decks import tivit_v1 as TV
import edhmc.tivit as TV_
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECK, CMD = SH.build()
CARD = {c.name: c for c in [*DECK, *TV.build()[0]]}
PLAINS = EN.Card(name="Plains", types=frozenset({"Land"}), is_land=True,
                 produces=frozenset("WUB"))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def body(p=3, t=3):
    return OPP.PodBody(t, 3, False, p, False, False, False, frozenset(),
                       False, False)


def creature(p, t, name="Soldier"):
    return EN.Permanent(card=EN.Card(
        name=name, types=frozenset({"Creature"}), power=p, toughness=t),
        sick=False, is_token=True)


def game(life, n=4, route="combat", board=(), rivals=(), hand=(), mana=0.0,
         aim=-1.0, tivit=False, **cfg):
    """`aim` -1 picks you, 2 a rival. `rivals` are the lives of the rest."""
    deck, cmd = TV.build() if tivit else (DECK, CMD)
    cls = TV_.TivitGame if tivit else SH_.ShilgengarGame
    g = cls(list(deck), cmd,
            dict(DEFAULT_CFG, **{"kill_pump": 0,
                                 "pod_card_kills": False, **cfg}), 1)
    g.board, g.graveyard = EN.Board(), []
    for x in board:
        g.board.append(x if isinstance(x, EN.Permanent) else
                       EN.Permanent(card=CARD[x], sick=False))
    g.hand = [copy.copy(CARD[x]) for x in hand]
    g.turn, g.your_life = 6, float(life)
    g.in_pod_phase, g.pod_round_of = True, 6
    for o in g.opponents:
        o.bodies, o.body_tapped, o.creatures = [], [], 0.0
        o.perms, o.commander, o.counters_left = [], None, 0
        o.alive, o.life, o.kill_turn, o.mana_left = False, 0.0, 99, 0.0
        o.piece_lands = [1] * len(o.pieces)
        o.pieces = [p._replace(body=None) for p in o.pieces]
    for o, l in zip(g.opponents[1:], rivals):
        o.alive, o.life = True, float(l)
    o = g.opponents[0]
    o.alive, o.life, o.kill_turn, o.clock_fired = True, 40.0, 6, False
    o.bodies, o.body_tapped = [body() for _ in range(n)], [False] * n
    o.creatures, o.mana_left, o.route = float(n), mana, route
    g.opp_rolls = [[[aim] * OPP.N_SLOTS for _ in g.opponents]
                   for _ in range(30)]
    return g, o


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- A
    def swing(life, n=4, **kw):
        g, o = game(life, n, **kw)
        did = KL.attack(g, 0)
        return did, g.result, g.m["loss_route"], g.your_life, o.kill_turn
    check("A the attack kills or is held",
          (swing(28), swing(29)),
          ((True, "loss", 2, 0.0, 10), (False, None, 0, 29.0, 7)))

    # -- B
    g, o = game(28)
    OPP.resolve_clock_seat(g, 0)
    check("B it waits for combat, and needs creatures",
          (g.result, o.clock_fired, swing(1, 0)),
          (None, False, (False, None, 0, 1.0, 7)))

    # -- C
    g, o = game(100, rivals=(28,), aim=2.0, pod_attack_rate=1.0)
    OPP.chip_damage_seat(g, 0)
    check("C one attack, tapped, spent",
          (g.opponents[1].alive, g.your_life, o.body_tapped, o.kill_turn,
           g.m["pod_attacks"]),
          (False, 100.0, [True] * 4, 10, 0))

    # -- D: 28 power; a 5/5 absorbs 5 of it, a 0/1 absorbs 1
    check("D blocks and trample",
          [swing(k, board=[creature(*pt)])[1]
           for k in (28, 23) for pt in ((5, 5), (0, 1))],
          [None, None, "loss", "loss"])

    # -- E
    heard = []
    g, o = game(100, rivals=(28, 60))
    real, OPP.lost_life = OPP.lost_life, lambda g, ls: heard.extend(
        x for _o, x in ls)
    try:
        did = KL.attack(g, 0)
    finally:
        OPP.lost_life = real
    check("E a rival it can kill",
          (did, [x.alive for x in g.opponents], heard, g.your_life),
          (True, [True, False, True], [28.0], 100.0))

    # -- F: {2} each
    def taxed(life):
        g, o = game(life, board=[prison()], mana=6.0)
        KL.attack(g, 0)
        return g.result, o.mana_left
    check("F a tax", (taxed(28), taxed(21)), ((None, 6.0), ("loss", 0.0)))

    # -- G
    g, o = game(5, board=[creature(6, 6, "Serra's Emissary")])
    g2, o2 = game(5)
    g2.teferi_turn = g2.turn
    check("G it cannot hurt you",
          [(KL.attack(x, 0), x.result) for x in (g, g2)],
          [(False, None)] * 2)

    # -- H: nine 3/3s are 12/12s, 108 power
    g, o = game(50, 9, hand=["Teferi's Protection"], board=lands(5))
    KL.attack(g, 0)
    check("H Teferi's Protection",
          (g.result, g.your_life, g.m["teferi_kill_cast"], o.kill_turn),
          (None, 50.0, 1, 10))

    # -- I
    def wrath(life):
        cast = []
        g, o = game(life)
        saved = OPP.board_wipe, OPP.spot_removal, OPP.ae_removal
        OPP.board_wipe = lambda g, o, r: cast.append(1)
        OPP.spot_removal = OPP.ae_removal = lambda *a: None
        try:
            OPP.opponent_removal(g, 0, g.opp_rolls[6], False)
        finally:
            OPP.board_wipe, OPP.spot_removal, OPP.ae_removal = saved
        return len(cast)
    check("I no wrath before going in", (wrath(28), wrath(29)), (0, 1))

    # -- J
    def piece(life):
        g, o = game(life, hand=["Counterspell"], board=lands(4), tivit=True)
        o.piece_lands[0] = OPP.pod_turn(g)
        return OPP.respond_to_pieces(g, seat=0)
    check("J what is worth answering", (piece(28), piece(29)), (1, 0))

    # -- K
    g, o = game(40, route="drain")
    OPP.resolve_clock_seat(g, 0)
    g2, o2 = game(28)
    o2.body_tapped[0] = OPP.STUNNED
    did = KL.attack(g2, 0)
    g3, o3 = game(21)
    o3.body_tapped[0] = OPP.STUNNED
    check("K a drain kill; a stunned creature",
          (g.result, did, KL.attack(g3, 0), g3.result),
          ("loss", False, True, "loss"))

    # -- L: three 3/3s and the route's own make four
    def route(lands, dies=()):
        g, o = game(28, 3)
        o.pieces[0] = o.pieces[0]._replace(body=body())
        o.piece_lands[0] = lands
        died = []
        g.on_pod_creature_deaths = lambda o, n: died.append(n)
        real = OPP._attack_you
        if dies:
            OPP._attack_you = lambda g, o, b, ks, dead: dead.update(dies)
        try:
            KL.attack(g, 0)
        finally:
            OPP._attack_you = real
        return g.result, len(o.bodies), o.body_tapped, sum(died)
    check("L the route's own creatures attack",
          (route(5), route(6), route(5, {0, 3})),
          (("loss", 3, [True] * 3, 0), (None, 3, [False] * 3, 0),
           (None, 2, [False] * 2, 2)))
    check("M `kill_pump` more", (swing(40), swing(40, kill_pump=3)),
          ((False, None, 0, 40.0, 7), (True, "loss", 2, 0.0, 10)))

    # -- N: it enters while they fight, the second of the four dies
    g, o = game(28)
    real = OPP._attack_you

    def enters(g, o, b, ks, dead):
        dead.add(1)
        o.bodies.append(body()._replace(power=9.0))
        o.creatures += 1
    OPP._attack_you = enters
    try:
        KL.attack(g, 0)
        got = [b.power for b in o.bodies]
    except StopIteration:
        got = "ran out"
    finally:
        OPP._attack_you = real
    check("N an arrival lives", got, [3.0, 3.0, 3.0, 9.0])
    return set(FAIL)


def prison():
    from edhmc.decks._evasion import ATTACK_TAX
    name = next(n for n, v in ATTACK_TAX.items() if v == 2)
    return EN.Permanent(card=EN.Card(
        name=name, types=frozenset({"Enchantment"})), sick=False)


def lands(n):
    return [EN.Permanent(card=PLAINS, sick=False) for _ in range(n)]


def main() -> int:
    if not MUTATE:
        print("A combat kill as a combat (§0z346)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    save = OPP.teferi_saves

    def flat(bodies, x):
        return [b._replace(power=b.power + x, toughness=b.toughness + x)
                for b in bodies]

    def anyone(g, o):
        others = [x for x in g.opponents if x is not o and x.alive]
        return "you" if o.bodies else (others or [None])[0]

    def runs_out(places):
        flags = iter([k in places for k in range(4)])
        return lambda b: next(flags)

    muts = {
        "the overrun gives nothing":
            ({"A", "C", "D", "E", "F", "H", "I", "J", "K", "L", "M", "N"},
             KL, "pump",
             lambda g, o, bodies: 0),
        "no trample": ({"D"}, KL, "pumped", flat),
        "it attacks whether or not it kills":
            ({"A", "C", "E", "F", "G", "I", "J", "K", "L", "M"}, KL, "target",
             anyone),
        "the finisher is never spent":
            ({"A", "C", "H", "M"}, KL, "spent", lambda g, o: None),
        "taxes are free": ({"F"}, KL, "tax_at", lambda g, who: 0.0),
        "the main phase resolves it":
            ({"A", "B", "C", "D", "E", "F", "H", "I", "J", "K", "L", "M", "N"},
             KL, "by_combat", lambda g, o: False),
        "it wraths before going in":
            ({"I"}, KL, "going_in", lambda g, o: False),
        "no kill is idle": ({"J"}, KL, "idle", lambda g, o: False),
        "Teferi reads kill_size only":
            ({"H"}, OPP, "teferi_saves",
             lambda g, o, lethal=False: save(g, o)),
        "the route's creatures stay home":
            ({"L"}, KL, "army",
             lambda g, o: (OPP.pod_bodies(g, o), len(o.bodies))),
        "the dead are a list that runs out":
            ({"N"}, OPP, "at_places", runs_out),
        "a stunned creature attacks":
            ({"K"}, KL, "attackers",
             lambda o, bodies: OPP.combat_bodies(bodies)),
    }
    bad = 0
    for label, (want, where, name, fn) in muts.items():
        print(f"-- {label}")
        orig = getattr(where, name)
        setattr(where, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

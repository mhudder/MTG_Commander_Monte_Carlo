#!/usr/bin/env python3
"""An attack that kills somebody is made with everything (§0z363, §0z346).

    python -m tests.test_combat_kills
    python -m tests.test_combat_kills --mutate    # 11 mutations, exact

`pod_kills.overrun` with `pod_alpha_strikes` in the opponent's tricks and an
empty hand: the board as it stands. Opponent 0's creatures are set by hand,
on turn 6; four 3/3s are 12 power.

CASES
  A  four 3/3s kill you at 12 life and not at 13; no creatures, no attack
  C  one attack a turn: the kill replaces the ordinary attack, and the
     attackers are tapped after it
  D  blocks count, trample too: against four 7/7 tramplers a 5/5 blocker and
     a 0/1 blocker each save you at 28, and neither at 23
  E  you are not lethal, a rival is: the rival dies of its life total, by the
     attack, and "whenever an opponent loses life" sees it; a rival one life
     above the board's damage is left alone
  F  a tax: with mana for three of the four you live at 10 and die at 9, and
     the mana is spent
  G  Serra's Emissary, and a round phased out: it does not attack you
  H  Teferi's Protection in hand is cast at the attack that would kill you;
     you live, and the attackers are tapped
  K  a stunned creature stays home, and so does a tapped one in a later
     combat of the turn; before the first, the untap step has untapped it
  N  a creature that arrives during the attack is behind the dead and lives
     (§0z370: the list of the dead ran out at it)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no attack is ever lethal             -> A, C, D, E, F, H, K, N
  no trample                           -> D
  your blockers are not read           -> D
  it attacks whether or not it kills   -> A, E, F, G, K
  taxes are free                       -> F
  Teferi's Protection is never cast    -> H
  Serra's Emissary is not seen         -> G
  a phased-out round is not seen       -> G
  a tapped or stunned creature counts  -> K
  the strike sends everything          -> K
  the dead are a list that runs out    -> N
"""
import copy
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_combats as CB
import edhmc.pod_kills as KL
import edhmc.shilgengar as SH_
from edhmc.decks import shilgengar_v1 as SH
from edhmc.decks import tivit_v1 as TV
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


def body(p=3, t=3, *kw):
    return OPP.PodBody(t, 3, False, p, False, False, False, frozenset(kw),
                       False, False)


def creature(p, t, name="Soldier"):
    return EN.Permanent(card=EN.Card(
        name=name, types=frozenset({"Creature"}), power=p, toughness=t),
        sick=False, is_token=True)


def game(life, n=4, board=(), rivals=(), hand=(), mana=0.0, aim=-1.0,
         each=None):
    """`aim` -1 picks you, 2 a rival. `rivals` are the lives of the rest.
    Opponent 0 has `n` copies of `each` (a 3/3)."""
    g = SH_.ShilgengarGame(list(DECK), CMD, dict(DEFAULT_CFG), 1)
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
        o.alive, o.life, o.mana_left = False, 0.0, 0.0
        o.sick.clear()
        o.deck.hand, o.deck.graveyard = [], []
    for o, l in zip(g.opponents[1:], rivals):
        o.alive, o.life = True, float(l)
    o = g.opponents[0]
    o.alive, o.life = True, 40.0
    o.bodies = [each or body() for _ in range(n)]
    o.body_tapped = [False] * n
    o.creatures, o.mana_left = float(n), mana
    g.opp_rolls = [[[aim] * OPP.N_SLOTS for _ in g.opponents]
                   for _ in range(30)]
    return g, o


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- A
    def swing(life, n=4, **kw):
        g, o = game(life, n, **kw)
        did = KL.overrun(g, 0)
        return did, g.result, g.m["loss_route"], g.your_life
    check("A lethal at the board's damage, and no further",
          (swing(12), swing(13), swing(1, 0)),
          ((True, "loss", 1, 0.0), (False, None, 0, 13.0),
           (False, None, 0, 1.0)))

    # -- C
    g, o = game(100, rivals=(12,), aim=2.0)
    OPP.chip_damage_seat(g, 0)
    check("C one attack, tapped",
          (g.opponents[1].alive, g.your_life, o.body_tapped,
           g.m["pod_alpha_kills"], g.m["pod_attacks"]),
          (False, 100.0, [True] * 4, 1, 0))

    # -- D: 28 power; a 5/5 absorbs 5 of it, a 0/1 absorbs 1
    big = body(7, 7, "trample")
    check("D blocks and trample",
          [swing(k, board=[creature(*pt)], each=big)[1]
           for k in (28, 23) for pt in ((5, 5), (0, 1))],
          [None, None, "loss", "loss"])

    # -- E
    def rival(life):
        heard = []
        g, o = game(100, rivals=(life, 60))
        real, OPP.lost_life = OPP.lost_life, lambda g, ls: heard.extend(
            x for _o, x in ls)
        try:
            did = KL.overrun(g, 0)
        finally:
            OPP.lost_life = real
        return did, [x.alive for x in g.opponents], heard, g.your_life
    check("E a rival it can kill",
          (rival(12), rival(13)),
          ((True, [True, False, True], [12.0], 100.0),
           (False, [True, True, True], [], 100.0)))

    # -- F: {2} each
    def taxed(life):
        g, o = game(life, board=[prison()], mana=6.0)
        KL.overrun(g, 0)
        return g.result, o.mana_left
    check("F a tax", (taxed(10), taxed(9)), ((None, 6.0), ("loss", 0.0)))

    # -- G
    g, o = game(5, board=[creature(6, 6, "Serra's Emissary")])
    g2, o2 = game(5)
    g2.teferi_turn = g2.turn
    check("G it cannot hurt you",
          [(KL.overrun(x, 0), x.result) for x in (g, g2)],
          [(False, None)] * 2)

    # -- H
    g, o = game(12, hand=["Teferi's Protection"], board=lands(5))
    did = KL.overrun(g, 0)
    check("H Teferi's Protection",
          (did, g.result, g.your_life, g.m["teferi_kill_cast"],
           o.body_tapped),
          (True, None, 12.0, 1, [True] * 4))

    # -- K: three of the four are 9 power
    def held(life, mark, fights=0):
        g, o = game(life)
        o.body_tapped[0] = mark
        o.deck.fight_no = fights
        return (KL.overrun(g, 0), g.result,
                g.m["pod_combat_kill_attackers"])
    check("K a stunned or tapped creature stays home",
          (held(12, OPP.STUNNED), held(9, OPP.STUNNED), held(12, True, 1),
           held(9, True, 1), held(12, True)),
          ((False, None, 0), (True, "loss", 3), (False, None, 0),
           (True, "loss", 3), (True, "loss", 4)))

    # -- N: it enters while they fight, the second of the four dies
    g, o = game(12)
    real = OPP._attack_you

    def enters(g, o, b, ks, dead):
        dead.add(1)
        o.bodies.append(body()._replace(power=9.0))
        o.creatures += 1
    OPP._attack_you = enters
    try:
        KL.overrun(g, 0)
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
        print("An attack that kills somebody (§0z363)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    facts = OPP._body_facts

    def flat(*a, **kw):
        return [x._replace(trample=False) for x in facts(*a, **kw)]

    def runs_out(places):
        flags = iter([k in places for k in range(4)])
        return lambda b: next(flags)

    muts = {
        "no attack is ever lethal":
            ({"A", "C", "D", "E", "F", "H", "K", "N"}, KL, "lethal",
             lambda g, o, order, card=None, todo=(): None),
        "no trample": ({"D"}, OPP, "_body_facts", flat),
        "your blockers are not read":
            ({"D"}, OPP, "your_blockers", lambda g: []),
        "it attacks whether or not it kills":
            ({"A", "E", "F", "G", "K"}, KL, ("kills_you", "kills_rival"),
             lambda *a: True),
        "taxes are free": ({"F"}, KL, "tax_at", lambda g, who: 0.0),
        "Teferi's Protection is never cast":
            ({"H"}, OPP, "teferi_saves", lambda g, o: False),
        "Serra's Emissary is not seen":
            ({"G"}, OPP, "protected_from_creatures", lambda g: False),
        "a phased-out round is not seen":
            ({"G"}, OPP, "phased_out", lambda g: False),
        "a tapped or stunned creature counts":
            ({"K"}, CB, "spent", lambda o, k: False),
        "the strike sends everything":
            ({"K"}, KL, "attackers",
             lambda o, bodies: OPP.combat_bodies(bodies)),
        "the dead are a list that runs out":
            ({"N"}, OPP, "at_places", runs_out),
    }
    bad = 0
    for label, (want, where, names, fn) in muts.items():
        print(f"-- {label}")
        names = (names,) if isinstance(names, str) else names
        orig = [getattr(where, n) for n in names]
        for n in names:
            setattr(where, n, fn)
        try:
            broke = run_cases()
        finally:
            for n, f in zip(names, orig):
                setattr(where, n, f)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

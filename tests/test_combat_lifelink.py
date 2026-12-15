#!/usr/bin/env python3
"""Lifelink in combat, one rule for every engine; a blocker's own deathtouch
read the attacker's way (§0z309).

    python -m tests.test_combat_lifelink
    python -m tests.test_combat_lifelink --mutate   # 4 mutations, exact sets

Lifelink gains the damage its source DEALT (702.15b), and combat damage is
dealt all at once (510.2). Five engines each wrote their own combat
lifelink; saga's and trostani's skipped an attacker that died in the same
combat, and every engine but the shared one read power after the combat's
deaths. `opponents.record_dealt` now records what each attacker deals as
`combat_damage` deals it, and `opponents.combat_lifelink` gains from that
record, called by every engine's combat.

CASES (the shared engine's Game, the pod's bodies blocking, A1 on)
  A  a 3/3 lifelinker that TRADES with a 3/3 body gains 3 and is dead; an
     unblocked one gains 3; a vanilla 3/3 gains nothing
  B  the amount is the power AT DAMAGE: a +1/+1 counter put on after
     `combat_damage` is not gained; a 0-power lifelinker gains nothing
  C  a double striker deals, and gains, twice its power (702.4)
  D  every engine module that calls `OPP.combat_damage` calls
     `combat_lifelink` too, read from its source -- an engine written
     later must not lose lifelink silently (§0z301's lesson)
  F  whether it HAS lifelink is read at damage too: a 3/3 under Whip of
     Erebos gains 3 though the Whip leaves before the gain is counted
     (Lyra Dawnbringer's grant, dying in the same combat, is the case)
  E  `own_deathtouch` is what blocks: trostani's deathtouch Wurm token is a
     deathtouch BLOCKER; Ohran Frostfang ("attacking creatures you control
     have deathtouch") gives an attacker's facts deathtouch and a blocker
     none

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  `combat_lifelink` skips attackers not on the battlefield     -> A
  `record_dealt` reads power at lifelink time, not at damage   -> B, F
  `record_dealt` ignores double strike                         -> C
  `your_blockers` reads `deathtouch_of` (the attacker's rule)  -> E

UNMUTATED (§0z15): D's scan is mutated in spirit by deleting a call, which
is the defect it exists for; it is a source read and its mutation would
mutate the test. BLIND TO: the first-strike zeroing in `combat_damage`
(an attacker killed by first-striking blockers deals nothing) -- the pod's
bodies have no first strike, so no game reaches it; it is written down, not
pinned.
"""
import glob
import os
import random
import sys

import edhmc.engine as EN
import edhmc.rendmaw as RM_
import edhmc.opponents as OPP
from edhmc.decks import _evasion as EV
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
B = OPP.PodBody
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def rgame():
    deck, cmd = RM.build()
    cfg = dict(DEFAULT_CFG, pod_bodies=True, attacker_deaths=True,
               block_share=1.0)
    g = RM_.Game(list(deck), cmd, cfg, random.Random(1), seed_for_pod=1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [EN.Card(name=f"L{i}", types=frozenset({"Creature"}))
                 for i in range(30)]
    g.turn = 6
    g.your_life = 40.0
    return g


def solo(g, pool, life=40.0):
    for o in g.opponents[1:]:
        o.alive, o.life, o.creatures = False, 0.0, 0.0
    o = g.opponents[0]
    o.life, o.creatures = life, float(len(pool))
    o.body_pool, o.bodies, o.next_body = tuple(pool), [], 0
    return o


def creature(g, power, name=None, lifelink=False, threat=5.0):
    c = EN.Card(name=name or f"A{power}", types=frozenset({"Creature"}),
                power=power, toughness=power, threat=threat,
                lifelink=lifelink)
    p = EN.Permanent(card=c, sick=False, base_p=c.power, base_t=c.toughness)
    g.board.append(p)
    return p


def swing(pool, power, lifelink=True, name=None, after=None, whip=False):
    """One attacker into `pool`: (life gained, attacker alive)."""
    g = rgame()
    solo(g, pool)
    a = creature(g, power, name=name, lifelink=lifelink)
    if whip:                                # "Creatures you control have
        w = EN.Card(name="Whip of Erebos",  # lifelink."
                    types=frozenset({"Artifact"}))
        g.board.append(EN.Permanent(card=w))
        a.whip_game = g
    life = g.your_life
    OPP.combat_damage(g, [a])
    if after is not None:
        after(a)
    OPP.combat_lifelink(g, [a])
    return g.your_life - life, a in g.board


def run_cases():
    FAIL.clear()
    PASS.clear()

    trade = swing([B(3, 2, False, 3, False, False)], 3)
    open_ = swing([], 3)
    vanilla = swing([], 3, lifelink=False)
    check("A a lifelinker that trades still gains; unblocked gains; "
          "vanilla none", (trade, open_, vanilla),
          ((3.0, False), (3.0, True), (0.0, True)))

    def counter(a):
        a.counters += 1
    pumped = swing([], 3, after=counter)
    zero = swing([], 0)
    check("B power at damage: a later counter is not gained; 0 gains 0",
          (pumped, zero), ((3.0, True), (0.0, True)))

    def drop_whip(a):
        g = a.whip_game
        g.board.remove(next(q for q in g.board if q.card.name == "Whip of Erebos"))
    whip = swing([], 3, lifelink=False, whip=True, after=drop_whip)
    check("F a lifelink GRANT read at damage: the Whip gone after it still "
          "counts", whip, (3.0, True))

    real_ds = EV.DOUBLE_STRIKE            # generated; empty in every list
    EV.DOUBLE_STRIKE = frozenset({"Twin"})
    try:
        twice = swing([], 3, name="Twin")
    finally:
        EV.DOUBLE_STRIKE = real_ds
    check("C a double striker gains twice its power", twice, (6.0, True))

    missing = []
    for path in sorted(glob.glob(os.path.join(ROOT, "edhmc", "*.py"))):
        src = open(path, encoding="utf-8").read()
        if "OPP.combat_damage(" in src and "combat_lifelink(" not in src:
            missing.append(os.path.basename(path))
    check("D every engine that resolves combat calls combat_lifelink",
          missing, [])

    g = rgame()
    wurm = creature(g, 3, name="Phyrexian Wurm token (deathtouch)")
    plain = creature(g, 3, name="Bear")
    creature(g, 1, name="Ohran Frostfang")
    blk = {b.ref.card.name: b.dt for b in OPP.your_blockers(g)}
    atk = OPP.attack_facts(g, plain, 0, g.opponents[0]).dt
    check("E own deathtouch blocks; Frostfang's reaches attackers only",
          (blk.get(wurm.card.name), blk.get(plain.card.name), atk),
          (True, False, True))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Lifelink in combat, one rule (§0z309)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_ll = OPP.combat_lifelink
    real_rec = OPP.record_dealt

    def board_only(g, attackers, has=None, gain=None):
        return real_ll(g, [p for p in attackers if p in g.board], has, gain)

    def live_power(g, attackers, has=None, gain=None):
        OPP.record_dealt(g, attackers)          # re-read now, after damage
        return real_ll(g, attackers, has, gain)

    def no_double(g, attackers):
        g.combat_dealt = {id(p): (p, max(0, g.power_of(p)),
                              OPP.lifelink_of(g, p)) for p in attackers}

    def attackers_rule(g):
        out = real_blockers(g)
        return [b._replace(dt=OPP.deathtouch_of(g, b.ref)) for b in out]

    real_blockers = OPP.your_blockers
    muts = {
        "combat_lifelink skips attackers not on the battlefield":
            ({"A"}, "combat_lifelink", board_only),
        "record_dealt reads power at lifelink time":
            ({"B", "F"}, "combat_lifelink", live_power),
        "record_dealt ignores double strike":
            ({"C"}, "record_dealt", no_double),
        "your_blockers reads deathtouch_of":
            ({"E"}, "your_blockers", attackers_rule),
    }
    bad = 0
    for label, (want, name, value) in muts.items():
        print(f"-- {label}")
        orig = getattr(OPP, name)
        setattr(OPP, name, value)
        try:
            broke = run_cases()
        finally:
            setattr(OPP, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    assert OPP.record_dealt is real_rec
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

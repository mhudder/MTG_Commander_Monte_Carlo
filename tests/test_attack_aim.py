#!/usr/bin/env python3
"""Who the pod attacks (§0z383): who is open and who is ahead, read the same
way for you and for a rival (`opponents.attack_shares`).

    python -m tests.test_attack_aim
    python -m tests.test_attack_aim --mutate

  A  an opponent's tapped and stunned creatures do not block, as yours do not
  B  weight 0: 1 / (1 + untapped blockers), for everybody
  C  weight 1: each player's share of the threat; the default is 0.6 of it
     and 0.4 of B
  D  nobody has a board: openness alone
  E  a win the table has seen (`known_win`) is most of the threat, and the
     shares still add to 1
  F  the rival is picked by the same shares: far ahead behind three blockers
     it is taken before an empty board, and not at weight 0
  G  the crown floors your share, whatever the lead
  H  played, 600 combats: each player is attacked as often as its share

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  an opponent's tapped creatures block      -> A, B, C, H   (C mixes B in)
  nobody looks at who is ahead              -> C, E, F, H
  the lead alone                            -> B, C, F, H
  rivals by openness alone                  -> F, H
  the crown floors nothing                  -> G

THE FIRST RUN DIFFERED ONCE, THE SET'S FAULT: "the lead alone" listed D, but
with no threat on the table `attack_shares` is openness at every weight, which
is what D pins. No mutation breaks D: it guards the division by nothing.
"""
import random
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.rendmaw as RM_
from edhmc.decks import rendmaw_v12 as RM
from edhmc.experiment import DEFAULT_CFG
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(mine=(), a=(), b=(), attacker=(), seed=1, **cfg):
    """You with creatures of these powers, the first opponent to attack, and
    two rivals with bodies of these powers."""
    deck, cmd = RM.build()
    g = P.quiet(RM_.Game(list(deck), cmd,
                         dict(DEFAULT_CFG, pod_attack_rate=1.0, **cfg),
                         random.Random(1), seed_for_pod=seed))
    g.board, g.hand, g.graveyard = EN.Board(), [], []
    g.turn, g.your_life, g.monarch = 6, 40.0, False
    for p in mine:
        g.board.append(EN.Permanent(card=EN.Card(
            name="Bear", types=frozenset({"Creature"}), power=p, toughness=2),
            sick=False))
    for o, pool in zip(g.opponents, (attacker, a, b)):
        o.archetype, o.life = None, 40.0
        P.field(o, *[P.body(2, p) for p in pool])
        OPP.pod_bodies(g, o)
    return g, g.opponents[1:]


def shares(g, others):
    return [round(x, 4) for x in OPP.attack_shares(g, others)]


def run_cases():
    PASS.clear(), FAIL.clear()
    g, (a, b) = game(mine=(2,), a=(2, 2, 2, 2), b=(2,))
    a.body_tapped = [True, OPP.STUNNED, False, False]
    check("A a tapped creature is no blocker",
          (OPP.open_blockers(a), OPP.open_blockers(b)), (2.0, 1.0))
    g.cfg["attack_threat_weight"] = 0.0
    total = 1 / 2 + 1 / 3 + 1 / 2
    opened = [1 / 2 / total, 1 / 3 / total, 1 / 2 / total]
    check("B openness", shares(g, [a, b]), [round(x, 4) for x in opened])

    g.cfg["attack_threat_weight"] = 1.0
    ahead = [OPP.board_threat(g)] + [OPP.rival_threat(g, o) for o in (a, b)]
    ahead = [x / sum(ahead) for x in ahead]
    got = [shares(g, [a, b])]
    g.cfg.pop("attack_threat_weight")
    got.append(shares(g, [a, b]))
    check("C the lead, and the default mix", got, [
        [round(x, 4) for x in ahead],
        [round(0.6 * x + 0.4 * y, 4) for x, y in zip(ahead, opened)]])

    g, others = game()
    check("D nobody has a board", shares(g, others), [0.3333] * 3)

    g, others = game(mine=(1,), a=(5,), b=(5,), attack_threat_weight=1.0)
    g.known_win = "Approach of the Second Sun"
    check("E a win the table has seen", shares(g, others), [0.8, 0.1, 0.1])

    out = []
    for w in (0.6, 0.0):
        g, (a, b) = game(a=(9, 9, 9), b=(), attack_threat_weight=w)
        out.append(OPP.rival_target(g, [a, b], 0.5) is a)
    check("F the rival ahead is attacked, not at weight 0", out, [True, False])

    g, others = game(mine=(1,), a=(9, 9), b=(9, 9))
    g.monarch = True
    check("G the crown", OPP.chip_share(g, g.opponents[0], others), 0.75)

    want, hit = None, [0, 0, 0]
    for s in range(600):
        g, (a, b) = game(a=(9,), b=(1,), attacker=(3,), seed=s,
                         pod_hold_back=False)
        a.body_tapped = [True]
        want = OPP.attack_shares(g, [a, b])
        OPP.chip_damage_seat(g, 0)
        hit[0] += g.your_life < 40.0
        hit[1] += a.life < 40.0
        hit[2] += b.life < 40.0 or g.m["pod_attackers_killed"] > 0
    # The numbers, by hand: openness 1, 1, 1/2 (a's 9/9 is tapped); the lead
    # 0, 9 and 1 power and their cards' scores.
    lead = OPP.rival_threat(g, a), OPP.rival_threat(g, b)
    by_hand = [0.4 * 0.4, 0.4 * 0.4 + 0.6 * lead[0] / sum(lead),
               0.4 * 0.2 + 0.6 * lead[1] / sum(lead)]
    check("H played", [abs(h / 600 - x) < 0.06 for h, x in
                       zip(hit, by_hand)], [True] * 3)
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    real = OPP.attack_shares

    def at(w):
        def read(g, others):
            keep = dict(g.cfg)
            g.cfg["attack_threat_weight"] = w
            try:
                return real(g, others)
            finally:
                g.cfg.clear(), g.cfg.update(keep)
        return read
    pick = OPP.rival_target
    muts = {
        "an opponent's tapped creatures block": (
            set("ABCH"), "open_blockers", lambda o: o.creatures),
        "nobody looks at who is ahead": (
            set("CEFH"), "attack_shares", at(0.0)),
        "the lead alone": (set("BCFH"), "attack_shares", at(1.0)),
        "rivals by openness alone": (
            set("FH"), "rival_target",
            lambda g, others, u, shares=None: pick(
                g, others, u, at(0.0)(g, others)[1:])),
        "the crown floors nothing": (
            {"G"}, "monarch_attack_share", lambda g, share: share),
    }
    bad = 0
    for label, (want, name, fn) in muts.items():
        print(f"-- {label}")
        was = getattr(OPP, name)
        setattr(OPP, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(OPP, name, was)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

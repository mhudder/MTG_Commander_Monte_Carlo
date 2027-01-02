#!/usr/bin/env python3
"""Tivit's card lines, one constructed board each (§0z400).

    python -m tests.test_text_tivit
    python -m tests.test_text_tivit --mutate
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.tivit as TV
import edhmc.voting as V
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
LIST = build_pending("tivit")
KNOWN = P.known("tivit")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    if not MUTATE:
        print(f"  {'PASS' if ok else 'FAIL'}  {label}"
              + ("" if ok else f"   got {got!r}, want {want!r}"))


def card(g, name):
    c = next((c for c in g.library if c.name == name), None)
    if c is not None:
        EN.remove_card(g.library, c)
        return c
    return EN._replace(KNOWN[name])


def put(g, name, tapped=False):
    p = EN.Permanent(card=card(g, name), sick=False, tapped=tapped)
    g.board.append(p)
    return p


def game(*names, lands=0, hand=(), yard=(), tivit=False, **cfg):
    lst, cmd = LIST
    g = P.quiet(TV.TivitGame(list(lst), cmd, dict(
        DEFAULT_CFG, turns=20, watch=frozenset(), **cfg), 1234))
    g.opening_hand()
    g.library.extend(g.hand)
    g.hand, g.board, g.turn = [], EN.Board(), 6
    for _ in range(lands):
        put(g, "Seat of the Synod" if _ % 2 else "Island")
    for n in names:
        put(g, n)
    if tivit:
        g.commander_cast = True
        g.board.append(EN.Permanent(card=cmd, sick=False))
    g.hand = [card(g, n) for n in hand]
    g.graveyard = [card(g, n) for n in yard]
    return g


def named(g, name):
    return next((p for p in g.board if p.card.name == name), None)


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- the blinks ---------------------------------------------------------
    g = game("Ethereal Investigator", "Soulherder")
    TV.blink_other(g, "Soulherder")
    check("B1 Soulherder blinks the Investigator: a Clue per opponent, a counter",
          (g.tokens["Clue"], named(g, "Soulherder").counters), (3, 1))
    g = game("Time Sieve", "Teleportation Circle")
    named(g, "Time Sieve").tapped = True
    g.tokens["Treasure"] = 5
    TV.end_step(g)
    check("B2 the Circle returns a tapped Sieve untapped: an extra turn",
          (g.extra_turns, g.tokens["Treasure"]), (1, 0))
    g = game("Soulherder", tivit=True, hand=())
    g.ephemerate_rebound, g.rebound_card = 6, card(g, "Ephemerate")
    put(g, "Displacer Kitten")
    TV.upkeep(g)
    check("B3 the rebound is a noncreature spell: Kitten and Ephemerate",
          (g.m["blinks"], [c.name for c in g.graveyard]), (2, ["Ephemerate"]))
    g = game("Ethereal Investigator", "Plains", hand=["Ephemerate"])
    g.commander_cast = True
    TV.main_phase(g)
    check("E1 no Tivit: Ephemerate on the Investigator, held in exile",
          (g.tokens["Clue"], g.ephemerate_rebound, len(g.graveyard)),
          (3, 7, 0))
    g = game("Plains", hand=["Ephemerate"], tivit=True)
    saved = g.self_protects(g.board[-1])
    check("E2 Ephemerate saves Tivit from removal: a dilemma, rebound armed",
          (saved, g.m["ephemerate_saves"], g.m["tivit_triggers"],
           g.ephemerate_rebound), (True, 1, 1, 7))
    g = game("Deadeye Navigator", "Ethereal Investigator", lands=3)
    d = g.self_protects(named(g, "Ethereal Investigator"))
    check("D1 Deadeye pairs the Investigator and blinks it out of removal",
          (d, g.m["deadeye_saves"], g.tokens["Clue"]), (True, 1, 3))
    g = game("Deadeye Navigator", "Ethereal Investigator", lands=4)
    TV.deadeye_loop(g)
    check("D2 idle mana blinks the partner: two activations on four lands",
          (g.m["deadeye_other"], g.tokens["Clue"]), (2, 6))

    # -- the enter votes, on every entry ------------------------------------
    g = game(yard=["Sol Ring"])
    p = put(g, "Custodi Squire")
    TV.run_etb(g, p)
    check("V1 Custodi returned without a cast still votes",
          (g.m["councils"], [c.name for c in g.hand]), (1, ["Sol Ring"]))
    g = game()
    TV.run_etb(g, put(g, "Custodi Squire"))
    check("V2 nothing to vote for: no vote", g.m["councils"], 0)
    g = game()
    TV.run_etb(g, put(g, "Lieutenants of the Guard"))
    TV.run_etb(g, put(g, "Messenger Jays"))
    check("V3 Lieutenants and Jays vote as they enter", g.m["dilemmas"], 2)
    g = game("Sai, Master Thopterist")
    m = put(g, "Magister of Worth")
    TV.run_etb(g, m)
    check("V4 Magister's condemnation spares only itself",
          [q.card.name for q in g.board], ["Magister of Worth"])
    g = game(tivit=True)
    g.draw = lambda n=1: None
    n = []
    g.make_tokens = g.make_tokens
    real = TV.make_token
    TV.make_token = lambda g, k, c=1, **kw: (n.append((k, c)),
                                             real(g, k, c, **kw))[1]
    try:
        g.cfg["opp_vote_policy"] = "adversarial"
        TV.tivit_dilemma(g)
    finally:
        TV.make_token = real
    check("T1 each evidence vote investigates by itself",
          [c for k, c in n if k == "Clue"], [1, 1, 1])

    # -- upkeep, taxes, votes -------------------------------------------------
    g = game("Revel in Riches", "Tempting Contract")
    g.tokens["Treasure"] = 9
    g.cfg["tempting_offer_rate"] = 1.0
    TV.upkeep(g)
    check("R1 nine Treasures as the upkeep begins: no win, though it makes ten",
          (g.result, g.tokens["Treasure"] >= 10), (None, True))
    g = game("Rhystic Study", "Monologue Tax")
    hand = len(g.hand)
    OPP.owe(g, "rhystic", 1)
    OPP.owe(g, "monologue", 2)
    check("X1 Study draws and the Tax makes its Treasures as they are owed",
          (len(g.hand) - hand, g.tokens["Treasure"]), (1, 2))
    g = game("Sol Ring", "Mechanized Production", tivit=False)
    TV.mech_enchant(g)
    TV.mech_upkeep(g)
    check("M1 the copy of a real artifact is a permanent",
          (sum(p.card.name == "Sol Ring" for p in g.board),
           g.artifact_count()), (2, 2))
    g = game(hand=["Mechanized Production"])
    for _ in range(4):
        put(g, "Island")
    TV.main_phase(g)
    check("M2 no artifact: Mechanized Production is not cast",
          [c.name for c in g.hand], ["Mechanized Production"])
    g = game("Marionette Master")
    t = put(g, "Academy Manufactor")
    g.dying = [named(g, "Marionette Master")]
    g.board.remove(g.dying[0])
    g.artifact_died(t.card)
    check("N1 a Master dying in the same wipe still hears the artifact",
          g.m["artifact_drain"], 4.0)
    g = game()
    g.graveyard = [card(g, "Ethereal Investigator")]
    real = V._grace, OPP.pod_bodies
    OPP.pod_bodies = lambda g, o: []
    V_dead = __import__("edhmc.pod_copies", fromlist=["dead"])
    keep = V_dead.dead
    V_dead.dead = lambda o: [g.graveyard[0]] if o is not g.opponents[2] else []
    try:
        votes = V.against_you(g, "magister")
    finally:
        V_dead.dead, OPP.pod_bodies = keep, real[1]
    check("G1 two opponents with more to get back both vote grace",
          len(votes), 2)
    g = game()
    got = []
    real = TV.take_from, V.against_you
    TV.take_from = lambda g, o: got.append(o)
    V.against_you = lambda g, label="": [g.opponents[2]]
    try:
        TV.resolve(g, card(g, "Expropriate"))
    finally:
        TV.take_from, V.against_you = real
    check("X2 Expropriate takes from the opponent who voted money",
          [o is g.opponents[2] for o in got], [True])
    g = game("Seat of the Synod")
    P.perms(g.opponents[0], *["Sol Ring"] * 8)
    OPP.resolve_own_wipe(g, card=card(g, "Farewell"))
    check("F1 Farewell's artifacts take your artifact lands",
          [p.card.name for p in g.board], [])
    g = game()
    for o in g.opponents:
        o.creatures = 0.0
    g.opponents[0].creatures, g.opponents[1].creatures = 4.0, 2.0
    TV.shell_game(g)
    check("S1 the Shell Game: the biggest board's owner picks a rival's",
          g.m["shell_game_kills"], 4)


def main() -> int:
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, patches in MUTS:
        saved = [(o, n, getattr(o, n)) for o, n, _v in patches]
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            run_cases()
            broke = set(FAIL)
        except Exception as e:                      # a crash is not a set
            broke = {type(e).__name__}
        finally:
            for o, n, v in saved:
                setattr(o, n, v)
        bad += broke != want
        print(f"{label}: broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


def _no_investigator():
    enters = dict(TV.ENTERS)
    enters["Ethereal Investigator"] = (enters["Ethereal Investigator"][0],
                                       lambda g: 0)
    return enters


# Expected sets written before the first run.
MUTS = [
    ("a blink sees nothing in the Investigator", {"B1", "E1", "D2"},
     [(TV, "ENTERS", _no_investigator())]),
    ("taxes wait for the upkeep", {"X1"},
     [(TV.TivitGame, "collect_tax", lambda self, kind: None)]),
    ("no blink untaps the Sieve", {"B2"},
     [(TV, "blink_sieve", lambda g, s: False)]),
    ("nothing is saved by a blink", {"E2", "D1"},
     [(TV, "save_by_blink", lambda g, p: False)]),
    ("Displacer Kitten is silent", {"B3"}, [(TV, "kitten", lambda g: None)]),
    ("nobody votes grace", {"G1"}, [(V, "BALLOTS", {**V.BALLOTS, "magister": lambda g, o: False})]),
    ("no look-back", {"N1"},
     [(OPP, "watching", lambda g, name, *a, **k: g.count(name))]),
]


if __name__ == "__main__":
    sys.exit(main())

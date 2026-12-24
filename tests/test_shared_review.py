#!/usr/bin/env python3
"""The shared pod/rules fixes from the Karlov review (§0z323), each on a
game state built by hand. Every fix is in `edhmc/opponents.py` and reaches
every engine that takes its path; the cases run on a KarlovGame because the
review found them there, and pin the SHARED rule through the engine's
protocol hooks, set on the instance, wherever the engine's own card code is
not the point. SR5, SR7 and SR10 read Karlov's own cards (Blood Artist,
Kalitas, Enduring Tenacity) and so move with `edhmc/karlov.py`.

    python -m tests.test_shared_review
    python -m tests.test_shared_review --mutate   # 7 mutations, exact sets

CASES:
  SR1  Anguished Unmaking cast on the pod's turn (`_cast_response`) loses
       its 3 life and is reported to the engine's `response_cast` hook
  SR1b Malakir Rebirth, a protection spell whose life `protection_life`
       already pays, loses 2 there, not 4
  SR2  `deluge_life_cap`: Toxic Deluge at 5 life under the old X (every
       creature, `deluge_x_pod` False), your 6-toughness creature and the
       pod's 3-toughness bodies: X would be 6, past the cap of 4, so it falls
       to the pod's 3 -- you go to 2, the pod's bodies and your 1/1 die, the
       6-toughness creature lives (CORRECTED AFTER A RUN, §0z11: written for
       X = 4, before the `deluge_x_pod` rule existed)
  SR2b `deluge_x_pod`: the same board at 40 life pays the pod's 3, not 6
  SR3  the wipe gate refuses a Deluge the cap leaves short of the pod's
       toughest (3 life, 4-toughness bodies), and casts the same board at 40
  SR4  `farewell_exiles`: Farewell removes your creatures and the pod's
       bodies with no death event (no `on_creature_death`, no
       `on_pod_creature_deaths`), nothing to the graveyard, the commander
       to the command zone (tax +2)
  SR5  the same with Karlov's cards: Blood Artist, Elas il-Kor and Enduring
       Tenacity out -- nobody's life moves and Tenacity does not return
  SR6  `wipe_zombies_survive`: a death hook that makes a token for each of
       the pod's bodies (Kalitas's shape) -- the tokens survive the wrath
       that made them (they were destroyed in it)
  SR7  the same with Kalitas, Traitor of Ghet and Damnation: one Zombie per
       pod body is on the battlefield after
  SR8  `return_to_dust_two`: Return to Dust on your turn takes an artifact
       AND an enchantment; on the pod's turn one
  SR9  `returned_not_graveyard`: a creature whose death hook returns it to
       the battlefield is not ALSO put in the graveyard
  SR9b a death hook that makes a same-name TOKEN is not a return: the card
       still goes to the graveyard
  SR10 the same with Enduring Tenacity: on the battlefield as an
       enchantment, not in the graveyard

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a pod-turn cast loses no life        -> SR1
  deluge_life_cap False (cfg)          -> SR2, SR3
  deluge_x_pod False (cfg)             -> SR2b   (added with SR2b, before its run)
  farewell_exiles False (cfg)          -> SR4, SR5
  wipe_zombies_survive False (cfg)     -> SR6, SR7
  return_to_dust_two False (cfg)       -> SR8
  returned_not_graveyard False (cfg)   -> SR9, SR10
UNMUTATED (§0z15): SR1b pins that the response path does not charge a
protection spell's life twice; the guard has no switch, and the SR1 mutation
drops only a spell's own life loss. SR9b is a guard against a false return,
which the knob off cannot break either (the graveyard copy is the old rule).
"""
import dataclasses
import sys

import edhmc.engine as EN
import edhmc.karlov as KA
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_permanents as PP
from edhmc.decks import karlov_v2 as KV
from edhmc.decks import shilgengar_v1 as SV
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = KV.build()
SDECK, _ = SV.build()
CARD = {c.name: c for c in list(DECK) + list(SDECK)}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def card(name):
    if name == CMD.name:
        return CMD
    return dataclasses.replace(CARD[name])


def creature(name, p, t):
    return EN.Card(name=name, types=frozenset({"Creature"}), power=p,
                   toughness=t, cost={"gen": 2})


def game(board=(), life=40.0):
    cfg = dict(DEFAULT_CFG, turns=20, counter_threshold=99, **CFG)
    g = KA.KarlovGame(list(DECK), CMD, cfg, 4242)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [EN.Card(name=f"Filler {i}", types=frozenset({"Sorcery"}),
                         cost={"gen": 1}) for i in range(30)]
    g.your_life = life
    g.turn = 7
    g.commander_cast = False
    g.commander_tax = 0
    for o in g.opponents:
        o.life, o.creatures = 40.0, 0.0
        o.bodies, o.body_tapped, o.next_body = [], [], 0
        o.body_pool = ()
        o.perms = []
    for x in board:
        c = card(x) if isinstance(x, str) else x
        g.board.append(EN.Permanent(card=c, sick=False, base_p=c.power,
                                    base_t=c.toughness))
        if c is CMD:
            g.commander_cast = True
    return g


def bodies(g, toughness, n, seats=(0, 1, 2)):
    for i in seats:
        o = g.opponents[i]
        o.body_pool = tuple(OPP.PodBody(toughness, 2) for _ in range(n))
        o.bodies, o.body_tapped, o.next_body = [], [], 0
        o.creatures = float(n)
        OPP.pod_bodies(g, o)


def names(g, pred=lambda p: True):
    return sorted(p.card.name for p in g.board if pred(p))


def run_cases():
    PASS.clear()
    FAIL.clear()

    # ---- S1 a cast on the pod's turn ----------------------------------
    g = game()
    au = card("Anguished Unmaking")
    g.hand = [au]
    g.response_pay = lambda cost, **k: True
    seen = []
    g.response_cast = seen.append
    ok = OPP._cast_response(g, au, "end_step")
    check("SR1 Anguished Unmaking on the pod's turn: 3 life, reported",
          (ok, g.your_life, [c.name for c in seen]),
          (True, 37.0, ["Anguished Unmaking"]))

    g = game()
    mr = card("Malakir Rebirth // Malakir Mire")
    g.hand = [mr]
    g.response_pay = lambda cost, **k: True
    g.response_cast = lambda c: None
    OPP._cast_response(g, mr, "protect")
    check("SR1b Malakir Rebirth on the pod's turn loses 2, not 4",
          g.your_life, 38.0)

    # ---- S2 `deluge_life_cap` ------------------------------------------
    g = game([creature("Big", 6, 6), creature("Small", 1, 1)], life=5.0)
    g.cfg["deluge_x_pod"] = False      # X = every creature: 6, past the cap
    bodies(g, 3, 2, seats=(0,))
    OPP.resolve_own_wipe(g, card=card("Toxic Deluge"))
    check("SR2 Deluge at 5 life, X capped to the pod's 3: Big lives",
          (g.your_life, names(g), g.opponents[0].creatures),
          (2.0, ["Big"], 0.0))

    g = game([creature("Big", 6, 6), creature("Small", 1, 1)], life=40.0)
    bodies(g, 3, 2, seats=(0,))
    OPP.resolve_own_wipe(g, card=card("Toxic Deluge"))
    check("SR2b Deluge's X is the pod's toughest: pays 3, Big lives",
          (g.your_life, names(g), g.opponents[0].creatures),
          (37.0, ["Big"], 0.0))

    gates = []
    for life in (3.0, 40.0):
        g = game(life=life)
        bodies(g, 4, 3)
        gates.append(OPP.should_cast_own_wipe(g, card("Toxic Deluge")))
    check("SR3 the gate refuses a Deluge the cap leaves short, not at 40",
          gates, [False, True])

    # ---- S3 `farewell_exiles` ------------------------------------------
    g = game([CMD, creature("Bear", 2, 2)])
    bodies(g, 2, 2)
    died, pod_died = [], []
    g.on_creature_death = lambda n=1, perm=None: died.append(perm.card.name)
    g.on_pod_creature_deaths = lambda o, n: pod_died.append(n)
    OPP.resolve_own_wipe(g, card=card("Farewell"))
    check("SR4 Farewell exiles: no deaths, no graveyard, commander home",
          (names(g), died, pod_died, [c.name for c in g.graveyard],
           g.commander_cast, g.commander_tax,
           [o.creatures for o in g.opponents]),
          ([], [], [], [], False, 2, [0.0, 0.0, 0.0]))

    g = game(["Blood Artist", "Elas il-Kor, Sadistic Pilgrim",
              "Enduring Tenacity"])
    bodies(g, 2, 2)
    OPP.resolve_own_wipe(g, card=card("Farewell"))
    check("SR5 Farewell with Blood Artist, Elas, Tenacity: no life moves",
          (names(g), [c.name for c in g.graveyard], g.your_life,
           [o.life for o in g.opponents]),
          ([], [], 40.0, [40.0, 40.0, 40.0]))

    # ---- S4 `wipe_zombies_survive` -------------------------------------
    g = game([creature("Bear", 2, 2)])
    bodies(g, 2, 2, seats=(0,))
    g.on_pod_creature_deaths = lambda o, n: g.make_tokens(int(n), 2, 2,
                                                          "Zombie")
    OPP.resolve_own_wipe(g, card=card("Damnation"))
    check("SR6 tokens the pod's deaths make survive the wrath",
          names(g, lambda p: p.is_token), ["Zombie token"] * 2)

    g = game(["Kalitas, Traitor of Ghet"])
    bodies(g, 2, 2)
    OPP.resolve_own_wipe(g, card=card("Damnation"))
    check("SR7 Kalitas + Damnation: a Zombie per pod body survives",
          (len([p for p in g.board if p.is_token]), g.m["kalitas_zombies"]),
          (6, 6))

    # ---- S5 `return_to_dust_two` ---------------------------------------
    removed = []
    for pod_turn in (False, True):
        g = game()
        g.cfg["answer_permanents"] = "all"   # any permanent is a target
        for name in ("Mindcrank", "Authority of the Consuls"):
            thing = next(c for c in PD.cards() if c.name == name)
            perm = PP.PodPerm(thing.data)
            perm.card = thing
            g.opponents[0].perms.append(perm)
        g.in_pod_phase = pod_turn
        removed.append(OPP.answer_pod_threat(g, card("Return to Dust")))
    check("SR8 Return to Dust: two targets on your turn, one on the pod's",
          removed, [2, 1])

    # ---- S6 `returned_not_graveyard` -----------------------------------
    def returner(token):
        def hook(n=1, perm=None):
            back = EN.Card(name=perm.card.name,
                           types=frozenset({"Enchantment"}))
            g.board.append(EN.Permanent(card=back, sick=False,
                                        is_token=token))
        return hook

    g = game([creature("Echo", 2, 2)])
    g.on_creature_death = returner(token=False)
    OPP.destroy(g, g.board[0], destroys=True)
    check("SR9 a card its death hook returned is not also in the graveyard",
          (names(g), [c.name for c in g.graveyard]), (["Echo"], []))

    g = game([creature("Echo", 2, 2)])
    g.on_creature_death = returner(token=True)
    OPP.destroy(g, g.board[0], destroys=True)
    check("SR9b a same-name TOKEN is not a return: the card is in the yard",
          [c.name for c in g.graveyard], ["Echo"])

    g = game(["Enduring Tenacity"])
    OPP.destroy(g, g.board[0], destroys=True)
    check("SR10 Enduring Tenacity returns, and is not in the graveyard",
          (names(g), [c.name for c in g.graveyard]),
          (["Enduring Tenacity"], []))

    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return set(FAIL)


def main():
    if not MUTATE:
        return 1 if run_cases() else 0
    muts = [
        ("a pod-turn cast loses no life", {"SR1"}, {}),
        ("deluge_life_cap False", {"SR2", "SR3"}, {"deluge_life_cap": False}),
        ("deluge_x_pod False", {"SR2b"}, {"deluge_x_pod": False}),
        ("farewell_exiles False", {"SR4", "SR5"}, {"farewell_exiles": False}),
        ("wipe_zombies_survive False", {"SR6", "SR7"},
         {"wipe_zombies_survive": False}),
        ("return_to_dust_two False", {"SR8"}, {"return_to_dust_two": False}),
        ("returned_not_graveyard False", {"SR9", "SR10"},
         {"returned_not_graveyard": False}),
    ]
    bad = 0
    for label, want, cfg in muts:
        CFG.clear()
        CFG.update(cfg)
        real = OPP.spell_life_loss
        if not cfg:                       # the rule with no switch: patched
            OPP.spell_life_loss = lambda g, card: None
        try:
            got = run_cases()
        finally:
            OPP.spell_life_loss = real
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

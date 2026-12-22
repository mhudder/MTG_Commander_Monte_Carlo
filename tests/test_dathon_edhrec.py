#!/usr/bin/env python3
"""The EDHREC candidates for the owner's Dathon list, batch 1 (§0z319): each
new rule's clauses, on game states built by hand.

    python -m tests.test_dathon_edhrec
    python -m tests.test_dathon_edhrec --mutate   # 15 mutations, exact sets

CASES, one per clause (oracle text quoted at each card's constant in
`edhmc/decks/dathonlist_v1.py` and at its rule in `edhmc/saga.py`):
  GT  Geist of Saint Thalia: a noncreature spell costs {1} less, a creature
      spell does not
  LS1 Longshot, Rebel Bowman: the same {1} off a noncreature spell
  LS2 ... and a noncreature spell cast deals 2 to each opponent; a creature
      spell, nothing
  DY1 Dryad of the Ilysian Grove: two land drops a turn
  DY2 ... and an Island taps for any colour while it is out
  DY3 ... and Utopia Sprawl ("Enchant Forest") can enchant that Island
  ET1 Entity Tracker: an enchantment entering draws a card, a creature none
  ET2 ... and the cast guard counts that draw (`cast_draws`, `entry_draws`)
  CS1 Composer of Spring: an enchantment entering puts a land from hand onto
      the battlefield tapped
  CS2 ... not the only land in hand while the land drop is unused
  CS3 ... at six enchantments, a creature of mana value 3+ instead, tapped
  TG1 Training Grounds: {2} -> {1}, {8} -> {6}, {1}{G} -> {G}; {1} and
      {G} unchanged; nothing off without it
  TG2 ... Dathon's sink buys three lore counters with three lands, not one
  SM  smoke: 40 games of the list with Longshot in Rydia's slot and
      Composer in Setessan Champion's: Longshot triggers and Composer puts
      lands

BATCH 2, THE NEW SAGAS' CHAPTERS:
  SV  Summon: Shiva III: a card per tapped body of every opponent
  SC  Scroll of Isildur III: a card per tapped body of the one opponent
      with the most
  EW1 The Elder Dragon War I: your creatures of toughness 2 or less die,
      the rest live; the pod's bodies of toughness 2 or less die; 2 to each
      opponent
  EW2 ... read ahead starts at II while it would kill more of yours than
      theirs, at I otherwise
  EW3 ... II discards the surplus lands and draws as many
  FX  The Flux II: the top card is playable this turn only; VI floats six
      {R}
  IF  Summon: G.F. Ifrit I: a surplus land for a card; III floats {R}
  EV  Summon: Esper Valigarmanda I exiles your best instant or sorcery; II
      floats {R}{R} and makes that card playable
  BR  Summon: Brynhildr I: the top card is playable through the turn after
      next
  SM2 smoke: 40 games with the seven new Sagas in seven engines' slots:
      each one's counter fires

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  cost_of returns the printed cost                  -> GT, LS1
  deal_pod_damage does nothing                      -> LS2, EW1
  turn_land_drops is 1                              -> DY1
  the old Dryad reading (§0z321; was the switch
  `dryad_basic_types`, Stage 3.4)                   -> DY2, DY3
  Entity Tracker out of CONSTELLATION_DRAWERS       -> ET1, ET2
  composer does nothing                             -> CS1, CS3, SM
  creature_ability_cost returns the cost            -> TG1, TG2
  composer_creature_mv 9 (cfg)                      -> CS3
  _tapped_bodies returns 0                          -> SV, SC, SM2
  _war_victims returns nothing                      -> EW1, EW2
  _surplus_lands returns nothing                    -> EW3, IF, SM2
(Those two sets were corrected after their first run, §0z11: each was
written before a later case read the same rule -- EW1 the War's damage,
SM2 its and Ifrit's rummage counters -- and the mutation caught more than
predicted. Recorded in §0z319.)
  The Flux II is blind                              -> FX
  Brynhildr I's card playable this turn only        -> BR
  Esper Valigarmanda II only floats its mana        -> EV
  elder_war_start 1 (cfg)                           -> EW2
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.saga as SA
import edhmc.sagas as S
from edhmc.decks import dathonlist_v1 as DL
from edhmc.experiment import DEFAULT_CFG
from edhmc.ledger import dathonlist as LD

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = DL.build()
CARD = {c.name: c for c in DECK}
CARD.update(LD.CATALOG[1])
QUIET = {"counter_threshold": 99.0}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(dathon=False, lands=0, land="Forest", **cfg):
    g = SA.SagaGame(list(DECK), CMD,
                    dict(DEFAULT_CFG, turns=20, **QUIET, **{**cfg, **CFG}), 1)
    g.board = EN.Board()
    g.hand, g.graveyard, g.lore = [], [], {}
    g.turn = 3
    if dathon:
        g.commander_cast = True
        g.make_permanent(CMD, sick=False)
    for _ in range(lands):
        g.board.append(EN.Permanent(card=CARD[land], sick=False))
    return g


def put(g, name, sick=False):
    """A permanent onto the battlefield with no entering effects."""
    return g.make_permanent(CARD[name], sick=sick)


def opp_life(g):
    return sum(o.life for o in OPP.living(g))


def run_cases():
    PASS.clear()
    FAIL.clear()
    song, witness = CARD["Song of Freyalise"], CARD["Eternal Witness"]

    g = game()
    put(g, "Geist of Saint Thalia")
    check("GT Geist: a noncreature spell {1} less, a creature not",
          (g.cost_of(song), g.cost_of(witness)),
          ({"gen": 0, "G": 1}, {"gen": 1, "G": 2}))

    g = game()
    put(g, "Longshot, Rebel Bowman")
    check("LS1 Longshot: a noncreature spell {1} less, a creature not",
          (g.cost_of(song), g.cost_of(witness)),
          ({"gen": 0, "G": 1}, {"gen": 1, "G": 2}))
    before = opp_life(g)
    g.on_cast(song)
    after_song = before - opp_life(g)
    before = opp_life(g)
    g.on_cast(witness)
    check("LS2 Longshot: 2 to each opponent on a noncreature cast, none on "
          "a creature", (after_song, before - opp_life(g)),
          (2 * OPP.pod_size(g), 0))

    g = game()
    plain = g.turn_land_drops()
    put(g, "Dryad of the Ilysian Grove")
    check("DY1 Dryad: two land drops a turn", (plain, g.turn_land_drops()),
          (1, 2))

    sprawl = CARD["Utopia Sprawl"]
    g = game(lands=1, land="Island")
    without = (sorted(set().union(*g.available_mana())),
               g.aura_target(sprawl))
    put(g, "Dryad of the Ilysian Grove")
    lands = [frozenset(u) for u, o in zip(g.available_mana(),
                                          g.available_mana().owners)
             if o is not None and o.card.is_land]
    check("DY2 Dryad: an Island taps for any colour",
          (without[0], lands), (["U"], [SA.ANY]))
    check("DY3 Dryad: Utopia Sprawl can enchant the Island",
          (without[1], g.aura_target(sprawl) is not None), (None, True))

    pres, birds = CARD["Enchantress's Presence"], CARD["Birds of Paradise"]
    g = game()
    put(g, "Entity Tracker")
    n0 = len(g.hand)
    g.enter_permanent(pres)
    n1 = len(g.hand)
    g.enter_permanent(birds)
    check("ET1 Entity Tracker: an enchantment entering draws, a creature not",
          (n1 - n0, len(g.hand) - n1), (1, 0))
    g = game()                  # Presence out is an enchantress of its own
    put(g, "Entity Tracker")
    check("ET2 Entity Tracker: the cast guard counts the draw",
          (g.cast_draws(pres), g.entry_draws(pres), g.cast_draws(birds)),
          (1, 1, 0))

    forest = [c for c in DECK if c.name == "Forest"]
    g = game()
    put(g, "Composer of Spring")
    g.hand = [forest[0], forest[1]]
    lands0 = sum(1 for p in g.board if p.card.is_land)
    g.enter_permanent(pres)
    put_down = [p for p in g.board if p.card.is_land]
    check("CS1 Composer: an enchantment entering puts a land down, tapped",
          (len(put_down) - lands0, [p.tapped for p in put_down],
           len(g.hand)), (1, [True], 1))
    g = game()
    put(g, "Composer of Spring")
    g.hand = [forest[0]]
    g.land_drops, g.land_drops_used = 1, 0
    g.enter_permanent(pres)
    check("CS2 Composer: not the only land while the drop is unused",
          (len(g.hand), sum(1 for p in g.board if p.card.is_land)), (1, 0))
    g = game()
    put(g, "Composer of Spring")
    for name in ("Wild Growth", "Fertile Ground", "Exploration",
                 "Rhystic Study", "Song of Freyalise"):
        put(g, name)
    maw = CARD["Wildsear, Scouring Maw"]
    g.hand = [maw, forest[0], forest[1]]
    g.enter_permanent(pres)
    perm = next((p for p in g.board if p.card is maw), None)
    check("CS3 Composer: at six enchantments a creature of mana value 3+, "
          "tapped", (perm is not None and perm.tapped, maw in g.hand,
                     len(g.hand)), (True, False, 2))

    g = game()
    plain = g.creature_ability_cost({"gen": 2})
    put(g, "Training Grounds")
    check("TG1 Training Grounds: {2}->{1}, {8}->{6}, {1}{G}->{G}; {1}, {G} "
          "unchanged; nothing off without it",
          (plain, g.creature_ability_cost({"gen": 2}),
           g.creature_ability_cost({"gen": 8}),
           g.creature_ability_cost({"gen": 1, "G": 1}),
           g.creature_ability_cost({"gen": 1}),
           g.creature_ability_cost({"G": 1}), g.dathon_cost()),
          ({"gen": 2}, {"gen": 1}, {"gen": 6}, {"gen": 0, "G": 1},
           {"gen": 1}, {"G": 1}, {"gen": 1}))
    bought = {}
    for tg in (False, True):
        g = game(dathon=True, lands=3)
        if tg:
            put(g, "Training Grounds")
        city = put(g, "City of Death")
        g.lore[id(city)] = 1
        g.dathon_step()
        bought[tg] = S.lore_of(g, city) - 1
    check("TG2 Training Grounds: Dathon's sink, three counters for three "
          "lands, not one", (bought[False], bought[True]), (1, 3))

    deck = [CARD["Longshot, Rebel Bowman"] if c.name == "Rydia, Summoner of Mist"
            else CARD["Composer of Spring"]
            if c.name == "Setessan Champion" else c for c in DECK]
    tot = {"longshot_triggers": 0, "composer_lands": 0}
    for seed in range(5000, 5040):
        r = SA.simulate(deck, CMD, dict(DEFAULT_CFG, turns=20, **CFG), seed)
        for k in tot:
            tot[k] += r[k]
    check("SM smoke: Longshot triggers and Composer puts lands in 40 games",
          sorted(k for k, v in tot.items() if v <= 0), [])
    run_sagas()
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return set(FAIL)


def pod(g, counts):
    """The opponents' creature counts, as bodies."""
    for q, n in zip(g.opponents, counts):
        q.creatures = float(n)
        OPP.pod_bodies(g, q)


def chapter(g, name, n, perm=None):
    perm = perm or put(g, name)
    g.lore[id(perm)] = n
    SA.CHAPTERS[name][n](g, perm)
    return perm


def run_sagas():
    g = game()
    pod(g, (2, 1, 0))
    g.opponents[0].body_tapped = [True, True]
    g.opponents[1].body_tapped = [True]
    n0 = len(g.hand)
    chapter(g, "Summon: Shiva", 3)
    shiva = len(g.hand) - n0
    n0 = len(g.hand)
    chapter(g, "Scroll of Isildur", 3)
    check("SV Shiva III: a card per tapped body of every opponent",
          shiva, 3)
    check("SC Scroll of Isildur III: a card per tapped body of the one "
          "opponent with the most", len(g.hand) - n0, 2)

    g = game(dathon=True)
    for name in ("Birds of Paradise", "Llanowar Elves",
                 "Wildsear, Scouring Maw"):
        put(g, name)
    pod(g, (3, 2, 1))
    small = sum(1 for q in OPP.living(g) for b in OPP.pod_bodies(g, q)
                if b.toughness <= 2)
    total = sum(len(OPP.pod_bodies(g, q)) for q in OPP.living(g))
    life = opp_life(g)
    chapter(g, "The Elder Dragon War", 1)
    left = sorted(p.card.name for p in g.creatures())
    check("EW1 Elder Dragon War I: your toughness 2 or less die, the pod's "
          "too, 2 to each opponent",
          (left, total - sum(len(OPP.pod_bodies(g, q))
                             for q in OPP.living(g)), life - opp_life(g)),
          (["Dathon, His Heart Open", "Wildsear, Scouring Maw"], small,
           2 * OPP.pod_size(g)))
    g2 = game(dathon=True)
    for name in ("Birds of Paradise", "Llanowar Elves"):
        put(g2, name)
    pod(g2, (0, 0, 0))
    g3 = game(dathon=True)
    pod(g3, (2, 0, 0))
    check("EW2 Elder Dragon War: read ahead at II while it kills more of "
          "yours, at I otherwise",
          (g2.read_ahead_pick(CARD["The Elder Dragon War"]),
           g3.read_ahead_pick(CARD["The Elder Dragon War"])), (2, 1))

    forest = [c for c in DECK if c.name == "Forest"]
    g = game(lands=5)
    g.hand = [forest[0], forest[1], CARD["Counterspell"]]
    chapter(g, "The Elder Dragon War", 2)
    check("EW3 Elder Dragon War II: the surplus lands for as many cards",
          (len(g.hand), CARD["Counterspell"] in g.hand,
           sorted(c.name for c in g.graveyard)),
          (3, True, ["Forest", "Forest"]))

    g = game()
    top = g.library[-1]
    flux = chapter(g, "The Flux", 2)
    playable = (any(c is top for c in g.playable),
                g.playable_until.get(id(top)) == g.turn)
    g.floating = []
    chapter(g, "The Flux", 6, flux)
    check("FX The Flux: II's card playable this turn; VI floats six {R}",
          (playable, len(g.floating),
           all(u == frozenset("R") for u in g.floating)),
          ((True, True), 6, True))

    g = game(lands=5)
    g.hand = [forest[0]]
    n_lib = len(g.library)
    ifrit = chapter(g, "Summon: G.F. Ifrit", 1)
    g.floating = []
    chapter(g, "Summon: G.F. Ifrit", 3, ifrit)
    check("IF G.F. Ifrit: I a surplus land for a card; III floats {R}",
          (forest[0] in g.graveyard, n_lib - len(g.library),
           len(g.floating)), (True, 1, 1))

    g = game()
    cs, cult = CARD["Counterspell"], CARD["Cultivate"]
    g.graveyard = [cs, cult]
    esper = chapter(g, "Summon: Esper Valigarmanda", 1)
    g.floating = []
    chapter(g, "Summon: Esper Valigarmanda", 2, esper)
    check("EV Esper Valigarmanda: I exiles the best instant or sorcery; II "
          "floats {R}{R} and makes it playable",
          (cult in g.graveyard, cs in g.graveyard, len(g.floating),
           any(c is cult for c in g.playable)), (False, True, 2, True))

    g = game()
    top = g.library[-1]
    chapter(g, "Summon: Brynhildr", 1)
    check("BR Brynhildr I: the top card playable through the turn after "
          "next", (any(c is top for c in g.playable),
                   g.playable_until.get(id(top))), (True, g.turn + 2))

    swap = {"Rydia, Summoner of Mist": CARD["Summon: Shiva"],
            "Enchantress's Presence": CARD["The Flux"],
            "Weaver of Harmony": CARD["Summon: Esper Valigarmanda"],
            "Setessan Champion": CARD["The Elder Dragon War"],
            "Pia, Aether Ascetic": CARD["Summon: G.F. Ifrit"],
            "Destiny Spinner": CARD["Scroll of Isildur"],
            "Eidolon of Blossoms": CARD["Summon: Brynhildr"]}
    deck = [swap.get(c.name, c) for c in DECK]
    tot = {k: 0 for k in ("tapped_draws", "impulse_exiled", "esper_mana",
                          "war_pod_deaths", "war_rummaged",
                          "ifrit_rummages")}
    for seed in range(5000, 5040):
        r = SA.simulate(deck, CMD, dict(DEFAULT_CFG, turns=20, **CFG), seed)
        for k in tot:
            tot[k] += r[k]
    check("SM2 smoke: the new Sagas' counters fire in 40 games",
          sorted(k for k, v in tot.items() if v <= 0), [])


def _old_dryad():
    """The old Dryad reading, written out (its switch `dryad_basic_types`
    removed in Stage 3.4, §0z335): no basic land types, and under Dryad
    every land's unit rendmaw's hard-coded B/G/C. Returns its undo."""
    real_on, real_colours = EN.dryad_on, EN.land_colours
    EN.dryad_on = lambda g: False
    EN.land_colours = lambda g, card: (frozenset("BGC") if g.has(EN.DRYAD)
                                       else real_colours(g, card))

    def undo():
        EN.dryad_on, EN.land_colours = real_on, real_colours
    return undo


def main():
    if not MUTATE:
        return 1 if run_cases() else 0
    real_cost = SA.SagaGame.cost_of
    real_dmg = SA.SagaGame.deal_pod_damage
    real_drops = SA.SagaGame.turn_land_drops
    real_const = SA.CONSTELLATION_DRAWERS
    real_comp = SA.SagaGame.composer
    real_tg = SA.SagaGame.creature_ability_cost
    real_tapped = SA._tapped_bodies
    real_victims = SA._war_victims
    real_surplus = SA._surplus_lands
    real_flux2 = SA.CHAPTERS["The Flux"][2]
    real_bryn1 = SA.CHAPTERS["Summon: Brynhildr"][1]
    real_esper2 = SA.CHAPTERS["Summon: Esper Valigarmanda"][2]

    def printed_cost():
        SA.SagaGame.cost_of = lambda self, card: card.cost

    def no_damage():
        SA.SagaGame.deal_pod_damage = lambda self, *a, **k: None

    def one_drop():
        SA.SagaGame.turn_land_drops = lambda self: 1

    def no_tracker():
        SA.CONSTELLATION_DRAWERS = tuple(
            n for n in real_const if n != "Entity Tracker")

    def no_composer():
        SA.SagaGame.composer = lambda self, q: None

    def no_grounds():
        SA.SagaGame.creature_ability_cost = lambda self, cost: cost

    def no_tapped():
        SA._tapped_bodies = lambda g, one=False: 0

    def no_victims():
        SA._war_victims = lambda g: []

    def no_surplus():
        SA._surplus_lands = lambda g: []

    def flux_blind():
        SA.CHAPTERS["The Flux"][2] = SA._blind

    def bryn_short():
        SA.CHAPTERS["Summon: Brynhildr"][1] = SA._impulse(0)

    def esper_mana_only():
        SA.CHAPTERS["Summon: Esper Valigarmanda"][2] = SA._float("R", 2)

    muts = [
        ("cost_of returns the printed cost", {"GT", "LS1"}, None,
         printed_cost),
        ("deal_pod_damage does nothing", {"LS2", "EW1"}, None, no_damage),
        ("turn_land_drops is 1", {"DY1"}, None, one_drop),
        ("the old Dryad reading", {"DY2", "DY3"}, None, _old_dryad),
        ("Entity Tracker out of CONSTELLATION_DRAWERS", {"ET1", "ET2"},
         None, no_tracker),
        ("composer does nothing", {"CS1", "CS3", "SM"}, None, no_composer),
        ("creature_ability_cost returns the cost", {"TG1", "TG2"}, None,
         no_grounds),
        ("composer_creature_mv 9", {"CS3"}, {"composer_creature_mv": 9},
         None),
        ("_tapped_bodies returns 0", {"SV", "SC", "SM2"}, None, no_tapped),
        ("_war_victims returns nothing", {"EW1", "EW2"}, None, no_victims),
        ("_surplus_lands returns nothing", {"EW3", "IF", "SM2"}, None,
         no_surplus),
        ("The Flux II is blind", {"FX"}, None, flux_blind),
        ("Brynhildr I's card playable this turn only", {"BR"}, None,
         bryn_short),
        ("Esper Valigarmanda II only floats its mana", {"EV"}, None,
         esper_mana_only),
        ("elder_war_start 1", {"EW2"}, {"elder_war_start": 1}, None),
    ]
    bad = 0
    for label, want, cfg, patch in muts:
        CFG.clear()
        if cfg:
            CFG.update(cfg)
        undo = patch() if patch else None
        try:
            got = run_cases()
        finally:
            if callable(undo):
                undo()
            SA.SagaGame.cost_of = real_cost
            SA.SagaGame.deal_pod_damage = real_dmg
            SA.SagaGame.turn_land_drops = real_drops
            SA.CONSTELLATION_DRAWERS = real_const
            SA.SagaGame.composer = real_comp
            SA.SagaGame.creature_ability_cost = real_tg
            SA._tapped_bodies = real_tapped
            SA._war_victims = real_victims
            SA._surplus_lands = real_surplus
            SA.CHAPTERS["The Flux"][2] = real_flux2
            SA.CHAPTERS["Summon: Brynhildr"][1] = real_bryn1
            SA.CHAPTERS["Summon: Esper Valigarmanda"][2] = real_esper2
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {len(muts) - (len(muts) - bad)} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

"""
edhmc.azusa — a landfall/ramp/big-creature engine for Azusa, Lost but Seeking.

    Azusa, Lost but Seeking  {2}{G}  1/2
      You may play two additional lands on each of your turns.

Verified against Scryfall 2026-09-07. Two spreadsheet mana values were wrong
and are corrected in `decks/azusa_v1.py`, not the sheet: Avenger of Zendikar
is {5}{G}{G} (MV 7, not 8) and Lotus Cobra is {1}{G} (MV 2, not 3).

THE CENTRAL MODELLING FACT
---------------------------
This deck's whole plan is to play more lands than one a turn and have that
matter twice: once for the mana, once for every LANDFALL trigger that land
sets off. `land_entered()` is the one hook every landfall payoff in the deck
runs through, the same way `on_creature_death` is the aristocrats hook in
`edhmc.shilgengar`. Extra land drops stack additively from several sources
(Azusa +2, Exploration +1, Oracle of Mul Daya +1, Wayward Swordtooth +1 once
Ascended) and are computed fresh each turn in `land_drops_for_turn()`.

ASHAYA'S SECOND CLAUSE IS LIVE AS OF 2026-09-13 (§0z18), and it changes what
"a land" means everywhere in this file. While Ashaya is on the battlefield,
every NONTOKEN creature you control is a Forest land: it taps for {G} once it
is not summoning sick, it counts in `land_count()` and `forests()`, it fires
LANDFALL as it enters (the official ruling, not 603.6a's other half), and its
death is a land death for Titania. `ashaya_lands=False` restores the old
behaviour. Read `creature_land_mana` before touching `available_mana`.

FETCH LANDS ARE MODELLED AS TWO LANDFALL TRIGGERS, ON PURPOSE. Playing
Terramorphic Expanse / Windswept Heath / Wooded Foothills is a land ETB
(landfall #1); cracking it fetches a second land that also enters the
battlefield (landfall #2) and the fetch itself goes to the graveyard, which is
a THIRD event (Titania's "land you control is put into a graveyard from the
battlefield"). This is a large part of why real pilots of this archetype like
fetches, and it is exactly the kind of doubled trigger this project's
`Blood Artist paid 3x its drain` and `Elas il-Kor` corrections were about
getting right rather than approximating.

WHAT IS MODEL-BLIND AND WHY (see `KNOWN_BLIND["azusa"]` in `ablation.py` for
the complete, reasoned list)
-----------------------------------------------------------------------------
The pod's lands are its deck's (Wasteland, Strip Mine, Dust Bowl and Tectonic
Edge each take one, §0z344); its creatures (§0z342)
and its artifacts, enchantments and planeswalkers (§0z344) are objects your
answers aim at. Each has a library, a hand and a graveyard (§0z348), so an
opponent drawing a card (Mind's Eye) is an event.

LAND ANIMATION, WHICH USED TO BE THE HOLE IN THIS ENGINE
---------------------------------------------------------
The deck has four ways to turn its lands into creatures and until 2026-09-07
ONE of them was implemented as animation at all. Sylvan Awakening set a
turn-scoped flag; Rude Awakening was modelled as its untap mode only; and both
Nissas had no activated abilities, so a five-mana Planeswalker was a 0/0
permanent that did nothing whatsoever. `ablation_azusa.txt` scored Sylvan
Awakening +0.0017 and Rude Awakening +0.0019, both inside their own bars, and
the honest reading of those rows was "untested", not "disproved".

`self.animations` now holds the real continuous effects. Four things about
them are load-bearing and none of the four was true before:

  1. THE SET OF LANDS IS CAPTURED AT RESOLUTION. "All lands you control
     become 2/2 creatures" applies to the lands you control AS IT RESOLVES --
     a land played afterwards is not animated. In a deck that plays three
     lands a turn after its spells resolve, treating this as a static ability
     would have been a large silent overcount.
  2. DURATION IS PER-CARD AND IT DECIDES WHETHER THEY BLOCK. Sylvan Awakening
     lasts UNTIL YOUR NEXT TURN, so its lands are still creatures during the
     pod's round and count as blockers in `opponents.combat_share` -- under
     pod v3 that is a real defensive effect and it was not modelled at all.
     Rude Awakening's mode and Nissa's +1 last until END OF TURN and are gone
     before the pod acts.
  3. HASTE IS THE DIFFERENCE BETWEEN THE TWO AWAKENINGS. `make_permanent`
     now forces every land to enter `sick=True`, so a land played this turn
     cannot attack unless the effect grants haste -- and only Sylvan Awakening
     does. Every land call site used to pass `sick=False`, which was harmless
     while no land was ever a creature and is not any more.
  4. AN ANIMATED LAND THAT ATTACKS IS TAPPED, so it cannot also be tapped for
     mana in the postcombat main phase. `spend()` taps lands before creatures,
     so the attack gets whatever the main phase left over. That makes every
     animation number here a FLOOR: a pilot who wanted the alpha strike would
     hold the mana back instead of casting the spell.

INDESTRUCTIBLE AND REACH ARE READ SINCE §0z231 (`indestructible_granted`,
`reach_granted`; the old rule's switch is removed, §0z335). WHAT FOLLOWS
IS THE OLD STATE, kept for its reasoning. INDESTRUCTIBLE AND REACH ARE
CARRIED BUT NOT READ, AND SINCE THE COMBAT FLIP
THEY CAN MATTER (§0z204; item 46, §0z197 D). `spot_removal` and `board_wipe`
both exclude lands, so the pod's removal still cannot kill an animated land.
Combat can: under A1 a blocked attacker dies (§0z198) and under A2 your
untapped creatures block (§0z199), where an indestructible land lives and a
reach land blocks a flier (an animated land blocks only at lethal,
`your_utility`). Neither is read for an animation: `is_hardy` and
`your_blockers` ask the card's tags and named grants, and only `trample_of`
reads `animation_of`. So Sylvan Awakening's indestructible and reach are a
FLOOR, not the zero this paragraph used to call them (it said "this engine
never blocks with your creatures").

PLANESWALKER LOYALTY, SCOPED TO THIS ENGINE
--------------------------------------------
Nothing else in this project tracks loyalty, and the note here used to say
that inventing the machinery "for one card" was not worth it. There are two
cards, both Nissas, and between them they are a repeatable land drop, a
ritual, two land animations and an ultimate that puts every basic Forest left
in the library onto the battlefield -- in a deck whose payoffs all read
"whenever a land enters". `PLANESWALKERS` holds starting loyalty,
`Permanent.counters` holds the current value (no new field on a dataclass
five other engines share), and `planeswalker_step()` activates at most one
ability per walker per turn at sorcery speed, which is the whole rule. It runs
twice a turn so a walker cast this turn still activates the turn it lands.

Two deliberate omissions, both of which make these two cards a FLOOR. Nissa,
Sage Animist's -2 (a 4/4 Ashaya token) was never taken (since §0z276 it is,
when the pod's next round is predicted to kill her: `nissa_doomed`), and NO
OPPONENT EVER ATTACKED A PLANESWALKER (since A5, §0z221, it does). The old
reason, kept for the record: the +1 is a
land drop and a card every turn in a 40-land deck and the -7 is the plan. And
NO OPPONENT EVER ATTACKS A PLANESWALKER, because the pod's combat is a float
and not a set of attackers, so loyalty here only ever goes up and the
ultimates arrive sooner than they would at a real table. The pod can still
answer a Nissa with spot removal, which is the only pressure on her, and it is
why `threat` on both cards matters.

SUBTYPES AND `Card.tags`
------------------------
`Card.types` is card types, not creature types — same limitation
`edhmc.shilgengar` documents. Nothing in this engine needs a creature-type
tag; Cavern of Souls's "choose a type" restriction is not modelled (see
below) so no card here cares what type another one is.
"""

from __future__ import annotations

import dataclasses
import inspect
import random
import re

from edhmc.engine import (
    late_land_main2, backwoods_pool, BaseGame, draw_is_safe, lookahead_pick,
    cast_rank, Metrics, Board, Card, Permanent, can_pay, available_mana, spend,
    devotion, ManaUnits, engine_cfg, choose_mode_cost, can_afford, CRNStreams,
    crn_shuffle, make_rng, tutor_take, sylvan_library, abundance_draw,
    remove_card, spell_mastery, convoke_pool, x_plan, x_cost, largest_x,
    run_game)
from edhmc.decks._evasion import ELF_ELEMENTAL, FOREST, HUMAN, PLANT, LAND_RULES
from edhmc import opponents as OPP
from edhmc import attach as AT                    # §0z400
from edhmc import pod_decks as PD
from edhmc import pod_permanents as PP
from edhmc import pod_theft as TH
from edhmc import pod_yokes as YO
from edhmc import pod_colours as CO
from edhmc import engine as EN

# TOKENS ARE NOT CARDS, so they are not in the generated FOREST set and cannot
# be: `tag_flying.py` reads Scryfall, and Scryfall has no entry for "the token
# Awaken the Woods makes". The set is therefore written here, next to the one
# effect that makes one, and `is_forest()` below is the ONE place the question
# "is this permanent a Forest" is answered -- §0u's rule, applied before the
# second copy of the rule could be written. Both consumers (Sapling Nursery's
# affinity and Nissa Who Shakes the World's doubler) read it.
FOREST_TOKENS = frozenset({"Forest Dryad token",
                           # Verdant Kraken (Reality Fracture, preview
                           # text 2026-09-20): "a 3/3 green Forest
                           # Tentacle LAND CREATURE token". Same four
                           # properties as Awaken's token, four a round.
                           "Forest Tentacle token"})


# What `ranger_loop` is worth running for: a landfall that adds up. Seer's
# Sundial and Horn of Greed are not here (one costs {2}, one wants a land
# played).
LOOP_PAYOFFS = ("Lotus Cobra", "Tireless Provisioner", "Scute Swarm",
                "Rampaging Baloths", "Avenger of Zendikar",
                "Springheart Nantuko", "Greensleeves, Maro-Sorcerer",
                "Mole Man, Moloid Master", "Mossborn Hydra",
                "Tireless Tracker", "Courser of Kruphix",
                "Nissa, Resurgent Animist", "Bristly Bill, Spine Sower")


class FloatingMana:
    """One point of floating mana, with somewhere to record that it was spent.

    §0z37. Lotus Cobra's, Tireless Provisioner's and Nissa, Resurgent Animist's
    landfall mana used to be appended to the pool with `owner=None`, on the
    reasoning that "nothing on the battlefield taps for it, so `spend` must not
    try". That is true and it was the defect: `engine.spend` consumes a unit BY
    TAPPING ITS OWNER, so a unit with no owner was paid with and never consumed.
    One Lotus Cobra trigger funded every spell cast that turn, which is what let
    `main_phase` recast Awaken the Woods 258 times in a single turn.

    The fix gives each point an owner that is not a permanent but does have a
    `tapped` flag, so the EXISTING consumption mechanism applies with no change
    to `spend` and no change to any of azusa's payment sites. That matters:
    the two pools in this repo that were already correct -- lorehold's
    Treasures and this engine's own Castle Garenbrig `creature_mana` -- each
    deduct by index arithmetic AT THE CALL SITE, and adding a third spelling of
    that would have been §0u's shape for the fourth time.

    Not a `Permanent`: it is never on the battlefield, is not a land, dies to
    nothing, and empties at the end of each step and phase like the unspent
    mana it represents (`AzusaGame.empty_mana_pool`, CR 500.5, §0z177).
    """

    __slots__ = ("colours", "tapped")

    def __init__(self, colours):
        self.colours = colours
        self.tapped = False


class TreasureMana(FloatingMana):
    """A TREASURE TOKEN as one point of mana (§0z153, `provisioner_treasure`):
    "{T}, Sacrifice this token: Add one mana of any color." Spent, it is
    sacrificed (`tapped`, and gone at the next untap); unspent, it is still on
    the battlefield next turn -- a `FloatingMana` emptied with the turn."""

    __slots__ = ()


def is_forest(card) -> bool:
    """Does this card have the Forest subtype? (305.6 gives it "{T}: Add {G}".)"""
    return card.name in FOREST or card.name in FOREST_TOKENS

# Cards whose value is realised PER LAND DROP, so they have to be on the
# battlefield BEFORE the drops are spent or they do nothing that turn. This is
# the set `main_phase(enablers_only=True)` deploys in the pre-land main phase.
#
# Three kinds are in here and it is worth knowing which is which:
#   - drop COUNT     Azusa, Exploration, Oracle of Mul Daya, Wayward Swordtooth
#   - drop ZONES     Courser / Augur / Oracle (top), Crucible / Excavator (yard)
#   - drop PAYOFFS   the landfall triggers themselves
#
# AVENGER OF ZENDIKAR IS A DELIBERATE JUDGEMENT CALL, not an obvious one. Its
# ETB makes a Plant per land you control, so playing lands FIRST makes more
# Plants -- but its landfall clause then pumps every Plant on each later drop,
# and with three drops a turn that is +3/+3 on the whole squad against one
# extra 0/1. Avenger first is much stronger, so it deploys first.
#
# THIS SET IS CHECKED, not merely asserted -- see check_land_enabler_coverage()
# at the bottom of this module, which runs at import. It was a bare
# hand-maintained name set when it was written, carrying the identical hazard
# `ablation.SCRIPTED_*` has been bitten by twice (KNOWN_ISSUES.md 0q): a
# landfall card added to the deck and not added here is deployed AFTER the
# land drops, contributes nothing on the turn it lands, and nothing anywhere
# says so -- it just quietly scores low.
# Cards whose printed P/T is */* equal to the number of lands you control.
# A NAME SET, so it is checked: check_dynamic_pt_coverage() at the bottom of
# this module raises at import if a card here is not in the deck or the
# candidate list, and every one of them is defined with power=0/toughness=0 so
# a missing entry would silently make it a 0/0 and die on arrival. That is the
# §0q rule -- a hand-maintained set is a claim, so derive or check it.
DYNAMIC_PT_LANDS = frozenset({
    # ASHAYA IS FULLY IMPLEMENTED AS OF 2026-09-13 (§0z18, queued 15). Both
    # sentences, verified against Scryfall the same day:
    #
    #   "Ashaya's power and toughness are each equal to the number of lands
    #    you control. NONTOKEN CREATURES YOU CONTROL ARE FOREST LANDS IN
    #    ADDITION TO THEIR OTHER TYPES."
    #
    # The second sentence lives in `ashaya_lands` / `is_creature_land` /
    # `creature_lands` / `land_count` and the five places that read them:
    # the {G} mana ability (305.7), the landfall a nontoken creature fires as
    # it ENTERS, Titania reading creature deaths as land deaths, `forests()`
    # for Sapling Nursery and Nissa, and this P/T set, which now counts the
    # creature-lands and therefore counts Ashaya itself -- the second official
    # ruling says so explicitly.
    #
    # Its row WAS not evidence about the card and a cut of it was staged and
    # withdrawn on 2026-09-10 for that reason (§0z). That is now history: the
    # row is evidence again, and Ashaya has moved back from PARTLY_MODELLED
    # into SCRIPTED_AZUSA.
    "Ashaya, Soul of the Wild",
    "Greensleeves, Maro-Sorcerer",
    "Cultivator Colossus",
    "Lumra, Bellow of the Woods",       # candidate, §0z388
})

# Cards printed */* equal to the number of DIFFERENTLY NAMED lands you control
# (`named_land_count`) -- DYNAMIC_PT_LANDS' shape with a different count, so
# the same check covers it (`check_dynamic_pt_coverage`). Captain Pike
# (candidate, 2026-10-23): "Strange new worlds -- Captain Pike's power and
# toughness are each equal to the number of differently named lands you
# control."
DYNAMIC_PT_NAMED_LANDS = frozenset({"Captain Pike, Fullness of Time"})

# Cards printed 0/0 that "enter with N +1/+1 counters". Applied in
# `make_permanent`, so EVERY way the card arrives gets them -- cast, tutored,
# Genesis Wave, a Springheart token copy (the copy copies the replacement
# effect). A NAME SET, so `check_dynamic_pt_coverage` checks it: a 0/0 creature
# in neither this set nor DYNAMIC_PT_LANDS is literally a 0/0. §0z101.
BOUNTY = "Primeval Bounty"
LUMRA = "Lumra, Bellow of the Woods"


def wave_keeps(card, x) -> bool:
    """Genesis Wave's filter, "permanent cards with mana value X or less"
    (§0z210). A function, not a line inside `wave`, so the rule lives in one
    place and its test can move it."""
    return card.is_permanent and card.mv <= x


ENTERS_WITH_COUNTERS = {
    "Mossborn Hydra": 1,
}

# A runaway guard on a counter count that DOUBLES, not a rule. Mossborn Hydra
# doubles on every landfall and Bristly Bill doubles everything; with
# Greenwarden and Chocobo out one land is three doublings, so a long game
# overflows a float in `damage_through`. A million is past every opponent's
# life total by four orders of magnitude, so the cap changes no outcome.
COUNTER_CAP = 1_000_000

# Lands that SACRIFICE THEMSELVES to draw a card, and the exact cost of doing
# it: {name: (mana cost, does the cost include {T}, minimum lands required)}.
#
# Table-driven rather than four special cases, because the four differ only in
# those three numbers and the differences are the entire comparison between
# them. Note the two that matter most:
#
#   Scene of the Crime pays NO {T}, so it can be cracked the turn it enters
#   and while tapped -- which is what pays for it entering tapped.
#
#   Cryptic Caves is the only one with a printed land-count condition, and at
#   five it is met on essentially every turn this ability would be wanted.
#
# The activation POLICY -- when a pilot actually cracks one -- is shared and
# lives in activations(), because it is a judgement about the deck rather than
# about the card. See KNOWN_ISSUES §0z2/§0z3.
# The scripts a fetch land may carry: how the land it finds enters (§0z113).
ELDRAZI_TITANS = frozenset({"Kozilek, Butcher of Truth",
                            "Ulamog, the Infinite Gyre"})
FETCH_SCRIPTS = frozenset({"fetch", "fetch_tapped", "fetch_untap4"})

# §0z260: the lands whose OTHER ability is "{cost}, {T}, Sacrifice this land:
# destroy target land" -- (cost, which lands it may target). Each is a land
# death of yours (Titania, a land to replay from the graveyard); what it does
# to the pod's land is NOT modelled (its lands are pre-rolled counts, §0z236).
SAC_DESTROY_LANDS = {
    "Strip Mine":    ({},          "any"),
    "Wasteland":     ({},          "nonbasic"),
    "Ghost Quarter": ({},          "any"),
    "Tectonic Edge": ({"gen": 1},  "nonbasic"),
}

# Every land `utility_land_step` acts on (its loop skips the rest).
UTILITY_LANDS = frozenset(SAC_DESTROY_LANDS) | {"Dust Bowl", "Buried Ruin",
                                                "Scavenger Grounds"}

# What `stone_step` asks the wipe gate about: a symmetric destroy.
STONE_WIPE = Card(name="Oblivion Stone", types=frozenset({"Artifact"}),
                  cost={"gen": 5}, tags=frozenset({"wipe"}))

SAC_DRAW_LANDS = {
    "Cryptic Caves":       ({"gen": 1},          True,  5),
    "Horizon of Progress": ({"gen": 1},          True,  0),
    "Scene of the Crime":  ({"gen": 2},          False, 0),
    "The Hunter Maze":     ({"gen": 1, "G": 1},  True,  0),
}

# §0z257: this list's ETB answer creatures (`OPP.ETB_ANSWERS`), whose ETB
# fires on an entry that is NOT its cast (a tutor, Genesis Wave) or is a COPY
# (Springheart): the cast's ETB `OPP.countered` resolves. Each value is the
# switch that restored the cast-only rule, removed in Stage 3.4 (§0z335) and
# refused by `run_game`. Checked against the census at import
# (`check_etb_answer_knobs`), as shilgengar's is.
ETB_ANSWER_KNOBS = {"Terastodon": "terastodon_etb_returns"}


# §0z253: Journey of Discovery takes its drops mode (unentwined) only when the
# hand holds this many lands more than the drops left -- so both extra drops
# are played now. A pilot's rule, not a tuned knob.
JOURNEY_SPARE = 2


def journey_pre_land(g) -> bool:
    """Is Journey of Discovery cast in the PRE-LAND main phase, before this
    turn's drops (§0z253, `journey_pre_land`)? A pilot casts it first: its
    basics are then this turn's drops, and its extra drops are played in
    the first land step. Off, it waits for the main phase like any sorcery,
    after the drops -- the old timing. A sorcery, so not in LAND_ENABLERS,
    which `check_land_enabler_coverage` derives from `has()` reads."""
    return bool(g.cfg.get("journey_pre_land", True))


LAND_ENABLERS = frozenset({
    "Exploration", "Oracle of Mul Daya", "Wayward Swordtooth",
    "Courser of Kruphix", "Augur of Autumn",
    "Crucible of Worlds", "Ramunap Excavator",
    "Lotus Cobra", "Horn of Greed", "Seer's Sundial",
    # Star Trek candidate, 2026-10-23: lands from the top (`top_access`).
    "Captain Pike, Fullness of Time",
    "Tireless Provisioner", "Tireless Tracker",
    "Scute Swarm", "Rampaging Baloths", "Avenger of Zendikar",
    "Titania, Protector of Argoth",
    # Reads a land ETB to transform herself -- see land_entered().
    "Nissa, Vastwood Seer // Nissa, Sage Animist",
    # 2026-09-10 draw batch. Ka-Zar is read by top_access(); the four
    # sac-draw lands are read by activations() via SAC_DRAW_LANDS.
    "Ka-Zar of the Savage Land",
    "Cryptic Caves",
    "Horizon of Progress",
    "Scene of the Crime",
    "The Hunter Maze",
    # --- 2026-09-09 candidates (decks/azusa_candidates.py). These are NOT in
    # the deck; they are here because check_land_enabler_coverage() scans the
    # four land methods for `self.has(...)` and raises on any name it finds
    # that is missing from this set. That check firing is the system working:
    # a land-relevant card the deck deploys AFTER its land drops scores low
    # for no stated reason, which is what this set exists to prevent.
    "Case of the Locked Hothouse",
    "Ancient Greenwarden",
    "Conduit of Worlds",
    "Walk-In Closet // Forgotten Cellar",
    "Greensleeves, Maro-Sorcerer",
    "Springheart Nantuko",
    "Cultivator Colossus",
    # --- 2026-09-10 third batch. Sapling Nursery is a landfall payoff and has
    # to be out BEFORE the drops like every other one; War Room and Castle
    # Garenbrig are lands themselves and are read by land_step() and by
    # activations(). Nissa, Who Shakes the World is here because her mana
    # doubler is what PAYS for the turn's casting, so deploying her after the
    # drops would waste the Forests played this turn.
    "Sapling Nursery",
    "Nissa, Who Shakes the World",
    "War Room",
    "Castle Garenbrig",
    # --- 2026-09-13 fourth batch. Both are read by the land logic and both
    # have to be on the battlefield BEFORE the drops: Nissa, Resurgent Animist
    # is a landfall payoff, and Traveling Chocobo both doubles those payoffs
    # and grants top-of-library land access, so deploying it after the drops
    # would waste the whole turn's worth of both.
    "Nissa, Resurgent Animist",
    "Traveling Chocobo",
    # --- ZENDIKAR'S ROIL WAS MISSING FROM THIS SET from its 2026-09-16
    # implementation until 2026-10-03, so it was cast AFTER the turn's land
    # drops and its +0.0133 row (§0z25) is a FLOOR. Found when the coverage
    # check below was widened to read `_landfall_payoffs` (§0z101).
    "Zendikar's Roil",
    # --- 2026-10-03 sixth batch (§0z101): seven landfall payoffs, all read by
    # `_landfall_payoffs` / `_landfall_last` (and Mole Man by
    # `yard_land_access`), so all must be out before the drops.
    "Elfsworn Giant",
    "Chocobo Racetrack",
    "Dancing from Dark to Dawn",
    "Mole Man, Moloid Master",
    "Mossborn Hydra",
    "Bristly Bill, Spine Sower",
    "Glacier Godmaw",
    "Primeval Bounty",                  # candidate, §0z388: 3 life a land
})

# Starting loyalty. `Permanent.counters` carries the current value from there.
# Checked against the deck at import by check_planeswalker_coverage(), because
# a hand-written name set is a claim and claims rot (KNOWN_ISSUES.md 0q) -- a
# Planeswalker added to this list and forgotten here would enter with zero
# loyalty and silently never do anything, which is precisely the failure this
# engine already had for both Nissas.
PLANESWALKERS = {
    "Nissa, Worldwaker": 3,
    "Nissa, Sage Animist": 3,          # the transformed back face, below
    "Nissa, Who Shakes the World": 5,  # 2026-09-10 candidate
}

# Cards whose cost is not the cost printed on them, and what reduces it. Both
# entries are the CARD rather than a discount effect, which is why they live
# here and are applied in cost_of() rather than in a rules-wide reducer:
#
#   The Great Henge   "{X} less, where X is the greatest power among creatures
#                     you control" -- {7}{G}{G} on a board with a 5/5 is
#                     {2}{G}{G}, and with Ashaya or Greensleeves out (both */*
#                     equal to your land count) it is {G}{G}. engine.py already
#                     models this for the Rendmaw list in cost_after_reduction;
#                     this is the same rule in this engine's own hook.
#   Sapling Nursery   "Affinity for Forests" -- {1} less per FOREST, which is a
#                     land SUBTYPE and therefore read from the generated
#                     decks/_evasion.py set, not from Card.types.
#
# A NAME SET, so it is checked: check_dynamic_cost_coverage() at the bottom of
# this module raises at import if a name here is not a real card, for the same
# reason DYNAMIC_PT_LANDS is checked -- a misspelling would silently leave the
# card at its printed nine or eight mana, which in both cases is a cost nobody
# ever pays and a card that never resolves.
DYNAMIC_COST = frozenset({"The Great Henge", "Sapling Nursery"})

# The back face of Nissa, Vastwood Seer. It is not in the deck list because it
# is never drawn, cast or shuffled -- it only ever arrives by transforming the
# front face, which is why it is built here rather than in decks/azusa_v1.py.
# `threat` is what makes the pod willing to spend removal on her.
NISSA_SAGE_ANIMIST = Card(
    name="Nissa, Sage Animist", types=frozenset({"Planeswalker"}),
    cost={"gen": 2, "G": 1}, priority=7.5, threat=7.5,
    tags=frozenset({"Legendary"}))


class AzusaGame(BaseGame):
    def __init__(self, deck, commander, cfg, seed):
        # A PRIVATE copy: the cfg.setdefault block below stamps this
        # engine's defaults, and doing that to the CALLER'S dict let the
        # first engine constructed decide them for every later one.
        # See engine.engine_cfg.
        self.cfg = cfg = engine_cfg(cfg)
        self.rng = make_rng(seed, cfg)
        # Mid-game randomness lives here, NOT on self.rng. §0z17.
        self.crn = CRNStreams(seed)
        self.seed = seed          # only the legacy shuffle path reads it
        self.library = list(deck)
        self.rng.shuffle(self.library)
        self.hand: list[Card] = []
        self.board: Board = Board()
        self.graveyard: list[Card] = []
        self.commander = commander
        self.commander_cast = False
        self.commander_tax = 0
        self.turn = 0
        self.land_drops = 1
        self.land_drops_used = 0
        self.journey_drops = 0          # Journey of Discovery's, this turn
        self.spells_this_turn = 0
        self.ascended = False           # Wayward Swordtooth's city's blessing
        self.hothouse_solved = False    # Case of the Locked Hothouse
        self.jar_exiled = None          # Memory Jar's hand, §0z228
        self.reach_tokens = set()       # Sapling Nursery's Treefolk, §0z231
        self.nissa_emblem = False       # Nissa, Who Shakes the World's -8
        self.springheart_made = (0, 0)  # (turn, copies made in it)
        self.craterhoof_bonus = 0
        self.craterhoof_pumped = {}     # id -> [perm, +X], §0z258
        # §0z212: the ETBs a tutor or Genesis Wave queues while a spell is
        # resolving, fired by `resolve` once the spell has left the stack.
        self._etb_queue = []
        self._resolving = False
        # §0z213: the turn `combat` last ran, so a main phase knows whether
        # it is before combat (convoke offers only the sick creatures then),
        # and the Chord plan the cast chose, read as it resolves.
        self.combat_turn = -1
        self.chord_plan = None
        self.cast_x = None       # item 45: (card, X) for the spell resolving
        self.gsz_plan = None     # item 45: Green Sun's Zenith's x_plan
        self.wildspeaker_bonus = 0      # Return of the Wildspeaker, non-Humans
        # PER-PERMANENT until-end-of-turn effects (§0z101). Craterhoof's bonus
        # above is one number for the whole board, which is right for its text
        # and wrong for these: Glacier Godmaw pumps and hastes the creatures
        # on the battlefield AS ITS TRIGGER RESOLVES, and a Racetrack Bird
        # pumps itself. id(perm) -> [perm, +power, +toughness] / id -> perm;
        # the perm is held as the value and every Permanent is held for the
        # game anyway (§0z98, §0z100). Reset with the turn, like the bonus.
        self.eot_pt: dict = {}
        self.eot_haste: dict = {}
        self.eot_vigilance: dict = {}   # Godmaw's vigilance, §0z186
        self.creature_mana: list[frozenset] = []   # Castle Garenbrig's six {G}
        self.animations: list[dict] = []   # live land-animation effects
        # walkers already activated this turn, id -> the walker, HELD so the
        # id cannot be reused by a new permanent within the turn (§0z98)
        self.pw_used: dict = {}
        self.legacy_animation = False      # the pre-2026-09-07 Sylvan flag

        # Each 2026-09-07 fix behind its own knob, defaulting to the corrected
        # behaviour, so the committed table can be reproduced and each claim
        # measured on its own. See diag_azusa_animation.py.
        # Read once; see ashaya_lands() for why this one and not the others.
        self._ashaya_cfg = cfg.get("ashaya_lands", True)
        cfg.setdefault("land_animation", "full")     # "full"|"legacy"|"off"
        # FloatingMana, not frozensets, since §0z37 -- each point needs
        # somewhere to record that it was spent. Cleared with the turn.
        self.bonus_mana: list = []              # Lotus Cobra: this PHASE only
        # "IF THIS IS THE SECOND TIME this ability has resolved THIS TURN" --
        # Nissa, Resurgent Animist. Resolutions, not land drops, so a doubler
        # reaches the second one on the first land. Reset in take_turn.
        self.animist_resolutions = 0

        # SHUFFLE EFFECTS MUST NOT BREAK COMMON RANDOM NUMBERS, and a cracked
        # fetch land shuffles. If a mid-game shuffle drew from `self.rng`,
        # deck A and deck B would consume different numbers of draws the
        # moment their boards diverged and every later draw would decorrelate
        # -- the exact failure `opponents.py`'s docstring is about, and this
        # project's whole method rests on not having it.
        #
        # So the seeds are PRE-ROLLED from a dedicated stream and indexed by
        # how many shuffles have happened, not by when they happened. The Nth
        # shuffle in both branches therefore applies the SAME index
        # permutation to two equal-length libraries, which is precisely the
        # property that makes the OPENING shuffle CRN-safe and keeps the
        # swapped card in the same slot.
        # THIS ENGINE HAD THE ONLY CORRECT IMPLEMENTATION IN THE PROJECT and
        # it is now the shared one: `engine.CRNStreams` is this pattern
        # generalised from shuffles to every mid-game draw, and all six
        # engines use it (§0z17). The private `shuffle_seeds` list is gone
        # rather than kept alongside it, because a rule implemented twice is
        # implemented two different ways -- six instances of that on record,
        # §0u. The permutations differ from the pre-2026-09-13 ones, so this
        # deck's numbers move even though its behaviour is unchanged.

        self.opponents, self.opp_rolls, self.counter_rolls = OPP.make_pod(cfg, seed)
        OPP.init_life(self)
        self.hall_on = False                         # `pod_yokes.hall`

        self.m = Metrics({
            "damage": 0.0, "combat_damage": 0.0,
            "cards_drawn": 0, "mana_spent": 0, "mana_floated": 0,
            "stranded_mv": 0, "turn_lethal": 99, "turn_won": 99,
            "removal_eaten": 0, "ae_removal_eaten": 0, "wipes_suffered": 0,
            "countered": 0, "protected": 0, "loss_route": 0, "win_route": 0,
            "cast_test_card": 0, "test_card_turn": 99,
            "test_card_answered": 0, "test_card_removed": 0,
            "test_card_countered": 0,
            "lands_played": 0, "landfall_triggers": 0, "fetches_cracked": 0,
            "ranger_loops": 0,                       # §0z386
            "horn_opp_draws": 0,                     # §0z400
            "etbs_doubled": 0, "bane_bodies": 0, "grounds_exiles": 0,
            "homeward_returns": 0, "nylea_burns": 0, "nylea_burn_kills": 0,
            "quirion_bounces": 0, "quirion_tapped_bounces": 0,   # item 24
            # §0z18 -- Ashaya's second clause, counted so the mechanism can be
            # read directly rather than inferred from win rate.
            "ashaya_landfall": 0, "ashaya_land_deaths": 0,
            # 2026-09-16 proposals. Counted so each card's MECHANISM can be
            # read directly -- a card whose counter is zero is unimplemented
            # or uncastable, which win rate cannot tell you apart.
            "guardian_project_draws": 0, "reclaimed_lands": 0,
            "library_shuffles": 0, "lands_from_hand": 0,
            "lands_from_library": 0, "lands_from_graveyard": 0,
            "reroll_fetches": 0,
            "scute_swarms_made": 0, "tokens_made": 0, "life_gained": 0,
            "single_reanimations": 0, "creatures_sacrificed": 0,
            "lands_animated": 0, "animated_attacks": 0,
            "animated_damage": 0.0, "animated_blocker_turns": 0,
            "pw_activations": 0, "pw_ultimates": 0, "nissa_transforms": 0,
            "entwines": 0,
            # 2026-09-09 candidate counters. REGISTERED HERE, not created on
            # first use: `self.m` is a plain dict, so `self.m[k] += 1` on an
            # unregistered key is a KeyError that only fires in the games
            # where the card actually resolves -- which for a 7-drop is a
            # minority of them, in a worker process, inside a harness that
            # would have reported it as a crash 20 minutes in.
            "colossus_lands": 0,        # lands put onto the battlefield by
                                        # Cultivator Colossus's ETB loop
            "springheart_copies": 0,    # token copies of the bestow host;
                                        # the Insect mode is in tokens_made
            "springheart_bestowed": 0,  # 1 if it ever found a host at all
            "springheart_etbs": 0,      # token copies whose ETB fired (item 16)
            "springheart_legend_dies": 0,  # ... and copies the legend rule
                                           # killed on arrival
            "caves_cracked": 0,         # Cryptic Caves sacrificed for a card
            "hothouse_solved_turn": 99, # 99 = never solved, matching the
                                        # turn_won / turn_lethal convention
            # 2026-09-10 third batch, registered here for the same reason the
            # 2026-09-09 ones are: a KeyError in a worker, in the minority of
            # games where an eight-drop resolves, reads as a crash 20 minutes
            # into a run.
            "henge_draws": 0,           # nontoken creatures that drew off The
                                        # Great Henge
            "henge_life": 0,            # life from tapping it at end of turn
            "war_room_draws": 0,
            "castle_activations": 0,    # Castle Garenbrig's six {G}, made
            "castle_mana_spent": 0,     # ... and actually spent on a creature
            "floating_mana_lost": 0,    # unspent pool emptied at a step's end
                                        # (CR 500.5, §0z177), and where:
            "floating_lost_main1": 0,   # ... the end of main phase 1
            "floating_lost_combat": 0,  # ... the end of combat
            "floating_lost_main2": 0,   # ... the end of main phase 2
            "floating_lost_pod_upkeep": 0,  # ... an opponent's upkeep (§0z179)
            "castle_mana_lost": 0,      # ... of it, Castle Garenbrig's {G}
            "wildspeaker_draws": 0,     # cards actually drawn off the draw mode
            "wildspeaker_asked": 0,     # ... and what it asked for. The gap is
                                        # the library running out, and it is
                                        # the card's ceiling -- see §0z4.
            "wildspeaker_pumps": 0,     # times the pump mode was chosen
            "finale_from_yard": 0,      # Finale targets taken from the
                                        # graveyard rather than the library
            # 2026-09-13 fourth batch, registered here for the same reason
            # every batch above is: `self.m` is a plain dict, so a counter
            # created on first use is a KeyError in the minority of games where
            # the card resolves, inside a worker, twenty minutes into a run.
            "landfall_ability_resolutions": 0,  # land ETBs x (1 + doublers).
                                        # `landfall_triggers` counts the
                                        # EVENTS; this counts the ABILITIES,
                                        # and the gap between them IS what a
                                        # Greenwarden or a Chocobo is worth.
            "animist_mana": 0,          # Nissa, Resurgent Animist: rituals
            "animist_cards": 0,         # ... and cards actually found
            "animist_whiffs": 0,        # ... reveals that found no Elf or
                                        # Elemental at all
            "animist_revealed": 0,      # cards moved off the top by it, which
                                        # is the cost the top-of-library
                                        # enablers pay for it
            "awaken_tokens": 0,         # Forest Dryad land creature tokens
            # Reality Fracture candidates, 2026-09-20 (preview text).
            "kraken_tokens": 0,         # Verdant Kraken: Forest Tentacles
            "shaper_lands": 0,          # Simulacrum Shaper: basics fetched
            "shaper_draws": 0,          # ... and its death trigger
            "charm_lands": 0,           # Archdruid's Charm, mode 1, land half
            "charm_creatures": 0,       # ... and its creature half
            "map_cracked": 0,           # Expedition Map activations
            "zuran_sacs": 0,            # lands sacrificed to Zuran Orb
            "zuran_life": 0,            # ... and the life it made
            # 2026-10-03 sixth batch (§0z101), one counter per clause.
            "elfsworn_tokens": 0,       # Elfsworn Giant: Elf Warriors
            "racetrack_birds": 0,       # Chocobo Racetrack: Birds made
            "racetrack_pumps": 0,       # ... and +1/+0 a Bird took
            "dancing_bears": 0,         # Dancing from Dark to Dawn: Bears
            "dancing_counters": 0,      # ... and counters off creature casts
            "moloids_made": 0,          # Mole Man: Moloid tokens
            "moloid_mills": 0,          # ... cards a Moloid milled
            "moloid_mill_lands": 0,     # ... of which lands
            "wave_casts": 0,            # Genesis Wave resolved (either rule)
            "wave_revealed": 0,         # ... cards revealed, by its text
            "wave_put": 0,              # ... of which put onto the battlefield
            "wave_milled": 0,           # ... and the rest, milled (§0z210)
            "wave_guard_held": 0,       # ... a cast the decking guard declined
            "awakening_revealed": 0,    # Animist's Awakening: cards revealed
            "awakening_lands": 0,       # ... lands put onto the battlefield
            "awakening_mastery": 0,     # ... resolutions with spell mastery
            "tutor_etbs": 0,            # ETBs of tutored / Waved creatures
            "chord_seen": 0,            # main-phase passes with Chord in hand
            "chord_casts": 0,           # Chord of Calling by the shared rule
            "chord_x": 0,               # ... the X paid, summed
            "chord_convoked": 0,        # ... creatures tapped for it
            # item 45 (§0z248): an X spell cast at the X the pool affords
            "x_spells_paid": 0,
            # §0z249: Hexhaven Invigorator's damage trigger
            "hexhaven_triggers": 0, "hexhaven_damage": 0, "hexhaven_lands": 0,
            "gsz_seen": 0, "gsz_x_casts": 0, "gsz_x": 0,
            "wave_x_casts": 0, "wave_x": 0,
            "animist_x_casts": 0, "animist_x": 0,
            "nylea_x_casts": 0, "nylea_x": 0,
            "mossborn_doublings": 0,    # Mossborn Hydra: counter doublings
            "bounty_beasts": 0,         # Primeval Bounty (§0z388)
            "bounty_counters": 0,
            "bounty_life": 0,
            "lumra_milled": 0,
            "lumra_lands": 0,           # Lumra: lands returned (§0z388)
            "bristly_counters": 0,      # Bristly Bill: landfall counters
            "bristly_activations": 0,   # ... the {3}{G}{G} doubling
            "bristly_counters_added": 0,  # ... and counters it added
            "godmaw_pumps": 0,          # Glacier Godmaw: landfall resolutions
            "godmaw_hasted": 0,         # ... sick creatures it let attack
            "landers_made": 0,          # Lander tokens created
            "landers_cracked": 0,       # ... and sacrificed for a basic
        })
        self.damage_by_turn = []

    # -- helpers ---------------------------------------------------------

    # -- land animation ----------------------------------------------------

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with the mana you held up through the pod's turn
        (item 24 change 3, §0z134; `opponents.respond`). `dry` only asks
        whether it could be paid. ONLY called under `pod_responses`."""
        return self.can_afford(cost) if dry else self.pay(cost)

    def animate_lands(self, power, toughness, *, targets, haste=False,
                      trample=False, indestructible=False, reach=False,
                      through_pod_round=False, permanent=False, source=""):
        """Register one continuous animation effect.

        `targets` is the set of land permanents the effect applies to, CAPTURED
        BY THE CALLER AT RESOLUTION -- see point 1 of the module docstring. It
        is keyed by `id()` rather than by object because `Permanent` is an
        unfrozen dataclass and therefore unhashable, and because two Forests
        compare equal field-for-field -- and the VALUE is the permanent, so
        the id cannot outlive it (§0z98). It was a bare set of ids, safe only
        under `engine.begin_game`'s central hold (§0z100): with that hold off,
        a dead animated land's id went to the next permanent allocated, which
        inherited the animation (§0z158).
        """
        if not targets or self.cfg.get("land_animation", "full") != "full":
            return
        self.animations.append({
            "power": power, "toughness": toughness, "haste": haste,
            "trample": trample, "indestructible": indestructible,
            "reach": reach, "through_pod_round": through_pod_round,
            "expires_turn": self.turn, "source": source,
            "permanent": permanent,
            "targets": {id(p): p for p in targets},
        })
        self.m["lands_animated"] += len(targets)

    def animation_of(self, perm):
        """The animation covering this permanent, biggest first, or None.

        Layers are simplified to "the biggest body wins", which only ever
        matters if two animations overlap on one land in one turn -- Nissa's
        +1 on top of an Awakening. The real layer rules would apply the later
        timestamp; taking the larger is within a point of power of that and
        does not need a timestamp on every effect.
        """
        best = None
        for a in self.animations:
            if id(perm) in a["targets"] and (best is None
                                             or a["power"] > best["power"]):
                best = a
        return best

    def animated_lands(self, targeted=False):
        """`opponents.animated_lands`'s hook (§0z400): what the pod's wraths
        and removal see. Lands were never creatures to them here."""
        if not self.animations:
            return []
        return [p for p in self.board if p.card.is_land
                and not p.card.is_creature
                and self.animation_of(p) is not None]

    def land_put_in_yard(self, perm):
        """TITANIA: "Whenever a land you control is put into a graveyard from
        the battlefield, create a 5/3 green Elemental" -- the pod's removal
        and a dying land creature included (§0z400)."""
        if OPP.watching(self, "Titania, Protector of Argoth", perm):
            self.make_tokens(1, 5, 3, "Elemental")

    def on_pod_land_played(self, o) -> None:
        """HORN OF GREED: "Whenever a player plays a land, that player draws a
        card." -- the opponents' half (§0z400)."""
        for _ in range(self.count("Horn of Greed")):
            PD.draw(self, o, 1)
            self.m["horn_opp_draws"] += 1

    def response_cast(self, card) -> None:
        """A spell cast on the pod's turn is a spell cast: PRIMEVAL BOUNTY's
        "Whenever you cast a noncreature spell" (§0z400)."""
        self.spell_cast(card)

    def indestructible_granted(self, perm) -> bool:
        """`opponents.indestructible_of`'s hook (§0z231, §0z206 floors 2 and
        3): an animated land's "indestructible" (Sylvan Awakening), and
        Nissa, Who Shakes the World's emblem, "Lands you control have
        indestructible" -- which matters in combat, where an animated land
        can die, and nowhere else (the pod's removal excludes lands)."""
        if self.nissa_emblem and perm.card.is_land:
            return True
        anim = self.animation_of(perm)
        return bool(anim and anim.get("indestructible"))

    def reach_granted(self, perm) -> bool:
        """`opponents.reach_of`'s hook (§0z231, §0z206 floors 2 and 4): an
        animated land's "reach" (Sylvan Awakening) and Sapling Nursery's
        "3/4 green Treefolk creature token with reach". Under A2 a reach
        blocker can take a flier."""
        if id(perm) in self.reach_tokens:
            return True
        anim = self.animation_of(perm)
        return bool(anim and anim.get("reach"))

    # -- Ashaya's second clause (queued 15, §0z18) -------------------------

    def ashaya_lands(self) -> bool:
        """Is "nontoken creatures you control are Forest lands" live?

        Ashaya, Soul of the Wild, verified against Scryfall 2026-09-13:

            Ashaya's power and toughness are each equal to the number of
            lands you control. Nontoken creatures you control are Forest
            lands in addition to their other types. (They're still affected
            by summoning sickness.)

        THE KNOB IS READ ONCE, at construction, because this is one of the
        hottest predicates in the engine -- 626,800 calls in 120 games, since
        `creature_lands`, `land_count`, `forests` and `available_mana` all ask
        it per permanent. `cfg` is a private copy stamped in `__init__` (see
        `engine_cfg`) and nothing mutates it mid-game, so the cached flag and
        the lookup cannot disagree.
        """
        return (self._ashaya_cfg
                and "Ashaya, Soul of the Wild" in self.board.names)

    def is_creature_land(self, perm) -> bool:
        """Is this permanent a land ONLY because of Ashaya?

        `not perm.card.is_land` excludes Dryad Arbor, which is already a Land
        Creature -- Forest Dryad -- and would otherwise be counted twice in
        every land count in this engine.
        """
        return (perm.card.is_creature and not perm.is_token
                and not perm.card.is_land)

    def creature_land_mana(self, perm) -> bool:
        """Does this permanent tap for Ashaya's Forest {G}?

        THE WHOLE RULE IN ONE PLACE, because each clause of it is a separate
        claim and a test has to be able to break them one at a time. Inlined
        in `available_mana` it was three conditions in an `elif` chain that no
        mutation could reach individually, which is the shape §0z15 warns
        about -- a check that cannot fail for part of what it covers.

          305.7   a Forest has the intrinsic "{T}: Add {G}"
          one {T} a creature that already has a mana ability does NOT get a
                  second: it gains Forest's, but there is one tap to spend, so
                  it uses its own. Without this every dork in the list doubles.
          302.6   and not the turn it arrives; the reminder text says so
        """
        if not self.ashaya_lands() or not self.is_creature_land(perm):
            return False
        if perm.card.mana_ability:
            return False
        if self.cauldron_live():
            return False          # it would go back to hand (§0z135)
        return not perm.sick

    def land_mana_live(self, perm) -> bool:
        """Can this LAND tap for mana right now? (302.6.)

        A plain land has no summoning sickness; a land that is ALSO A CREATURE
        does, because 302.6 gates "a creature's activated ability with the tap
        symbol" and says nothing about what else that permanent is. Two
        permanents in this project are in that position and NEITHER was
        modelled -- `available_mana` read `c.is_land` and never looked at
        `sick`:

          Dryad Arbor         Land Creature -- Forest Dryad, in this list since
                              2026-09-07, tapping for {G} on the turn it was
                              played for the life of the project. Small (one
                              card, ~one drop a game) and wrong.
          Forest Dryad token  Awaken the Woods, whose own reminder text says
                              "(They're affected by summoning sickness.)" --
                              which is why the gap had to be closed before that
                              card could be measured at all, rather than after.

        `make_permanent` already forces every land to enter `sick=True`. That
        was written for the ANIMATION rules -- a land animated the turn it
        lands cannot attack -- and is exactly the flag this needs, which is why
        no new bookkeeping appears here.

        WHAT THIS IS DELIBERATELY BLIND TO, written down rather than left to be
        discovered (§0z15): an ANIMATED land. `perm.card.is_creature` is a fact
        about the card, so a plain land turned into a creature this turn by
        Sylvan Awakening or Nissa, Who Shakes the World is not covered -- and
        both of those grant HASTE, which under 702.10b lets it tap anyway, so
        the only unmodelled case is Rude Awakening's hasteless animate mode on
        a land played the same turn. All three of those cards are cut from the
        list as of 2026-09-10. The 302.6 half is `engine.land_taps_now`, a
        rule with no switch (§0z332: `land_creature_sick` was removed).
        """
        if perm.is_token and self.cauldron_live():
            return False          # it would cease to exist (§0z135)
        return EN.land_taps_now(self, perm)       # 302.6, shared (§0z332)

    def creature_lands(self):
        """The permanents Ashaya's clause turns into lands.

        NOT MEMOISED, AND THAT WAS MEASURED RATHER THAN ASSUMED. This is
        O(board) and three callers ask it on paths that run per permanent
        (`land_count`, which `power_of` asks for every */* card; `forests`;
        `your_lands`), which made it look like the obvious cache -- 842,029
        calls to `is_creature_land` in 120 games. A `Board.version` stamp plus
        a cache here measured **1.01x on azusa and 0.99x on rendmaw**:
        nothing, in both directions.

        The reason is the guard on the next line. Ashaya is on the battlefield
        in a minority of games, so the expensive branch is already skipped in
        most of them, and the call count was concentrated in the few games
        where it is out. The cache was removed rather than kept: it put an
        invariant on every Board mutator (bump the stamp) and an invalidation
        obligation on a shared class, to buy noise.
        """
        if not self.ashaya_lands():
            return []
        return [p for p in self.board if self.is_creature_land(p)]

    def land_count(self) -> int:
        """Lands you control, Ashaya's clause included.

        Ashaya's own */* reads this, and the second official ruling is
        explicit that it counts ITSELF: "As long as Ashaya is on the
        battlefield, it's affected by its second ability and thus its first
        ability counts itself."
        """
        return (sum(1 for p in self.board if p.card.is_land)
                + len(self.creature_lands()))

    def named_land_count(self) -> int:
        """DIFFERENTLY NAMED lands you control (Captain Pike's "strange new
        worlds"): `land_count`'s permanents, each name once -- five Forests
        are one. Ashaya's creature-lands count by their own names."""
        return len({p.card.name for p in self.board if p.card.is_land}
                   | {p.card.name for p in self.creature_lands()})

    def counts_as_creature(self, perm):
        """Is this permanent a creature RIGHT NOW?

        NOT named `is_creature_now`, which is what the question is actually
        called elsewhere: `karlov.is_creature_now(g, card)` is a MODULE-LEVEL
        function taking a Card, and `opponents.your_creatures` discovers this
        hook by name on the game object. Two things with one name and
        different signatures, one of them found by `getattr`, is a silent
        failure waiting for whoever turns karlov's into a method.

        The same question `karlov.is_creature_now` asks for Heliod and
        `engine.devotion` asks for Erebos, with the same reason for asking it
        at the call site rather than stamping it at ETB: the answer changes
        during the turn. `opponents.combat_share` reads this through
        `OPP.your_creatures`, which is how animated lands come to count as
        blockers.
        """
        return perm.card.is_creature or (perm.card.is_land
                                         and self.animation_of(perm) is not None)

    def empty_mana_pool(self, where: str) -> None:
        """CR 500.5: "As a step or phase ends ... any unspent mana left in a
        player's mana pool empties." (§0z177.) Lotus Cobra's, Nissa,
        Resurgent Animist's, Nykthos's and Crystal Vein's mana (`bonus_mana`)
        and Castle Garenbrig's six {G} (`creature_mana`) were cleared only at
        the start of the next turn, so the first main phase's leftover paid
        for combat's and the second main phase's activations -- and the
        second main phase's paid for responses on the pod's turn, which read
        `available_mana` (`response_pay`). A TREASURE is a permanent, not
        mana, and stays (`TreasureMana`, §0z153).

        Called at the end of the first main phase (after `precombat_step`,
        which spends "the mana the main phase left"), at the end of combat
        and at the end of the second main phase. Upkeep and the draw step
        make no floating mana in this engine, so no call is needed there.
        `azusa_pool_empties=False` is the old pool, kept for the turn."""
        if not self.cfg.get("azusa_pool_empties", True):   # §0z177
            return
        self.floating_sink(where)                          # §0z183
        kept, lost = [], 0
        for f in self.bonus_mana:
            if isinstance(f, TreasureMana):
                kept.append(f)
            elif not f.tapped:
                lost += 1
        self.bonus_mana = kept
        if self.creature_mana:
            lost += len(self.creature_mana)
            self.m["castle_mana_lost"] += len(self.creature_mana)
            self.creature_mana = []
        self.m["floating_mana_lost"] += lost
        self.m[f"floating_lost_{where}"] += lost

    def floating_units(self):
        """The floating mana that is about to empty, alone, as a ManaUnits:
        the untapped `FloatingMana` points of `available_mana()` (Lotus
        Cobra, Nissa, Resurgent Animist, Nykthos, Crystal Vein). Not a
        TREASURE, which keeps, and not Castle Garenbrig's `creature_mana`,
        which only creature spells and creatures' abilities may spend."""
        u = self.available_mana()
        idx = [i for i, o in enumerate(u.owners)
               if type(o) is FloatingMana and not o.tapped]
        return ManaUnits([u[i] for i in idx], [u.owners[i] for i in idx],
                         [u.weights[i] for i in idx], surplus=u.surplus)

    def floating_sink(self, where: str) -> None:
        """The pool is about to empty (CR 500.5): spend what floats on the
        activations that would otherwise wait for it (§0z183, the question
        §0z177 left). Eye of Ugin first, then Clues, the order `activations`
        uses -- and paid from the FLOATING mana ONLY, never a land or a
        Treasure, so it spends nothing that would have survived the step:
        an activation it makes is one the old pilot made later with mana
        that keeps, or never made because the mana was gone. Both are
        abilities, not spells, so they are legal at any of the boundaries
        `empty_mana_pool` is called at, the pod's upkeep included.

        THE POLICY, said out loud: it cracks a Clue BEFORE combat, so the
        card is drawn a step earlier than `activations` would draw it, and
        holds nothing back for anything else -- there is nothing else this
        mana can pay for once the main phase has passed on it.
        `azusa_floating_sink=False` is §0z177's engine."""
        if not self.cfg.get("azusa_floating_sink", True):
            return
        if not any(type(f) is FloatingMana and not f.tapped
                   for f in self.bonus_mana):
            return
        self.eye_of_ugin_step(units_of=self.floating_units)
        if getattr(self, "clues", 0) > 0:
            self.crack_clues(self.floating_units(), where=where)

    def expire_animations(self, end_of_turn=False):
        """`end_of_turn` drops the "until end of turn" effects, before the pod
        acts; otherwise this drops the "until your next turn" ones, which have
        survived the pod's round and are what makes Sylvan Awakening a
        defensive card as well as an offensive one."""
        if end_of_turn:
            self.animations = [a for a in self.animations
                               if a["through_pod_round"] or a["permanent"]]
        else:
            self.animations = [a for a in self.animations
                               if a["expires_turn"] >= self.turn
                               or a["permanent"]]

    def _pump(self, perm):
        """Turn-scoped pump that applies to this permanent.

        Craterhoof's bonus is unconditional; Return of the Wildspeaker's is
        NON-HUMAN ONLY, which is the difference between the two and the reason
        this is not one counter. Both reset in take_turn.
        """
        bonus = self.craterhoof_bonus
        if bonus and self.cfg.get("craterhoof_snapshot", True):
            bonus = self.craterhoof_reach(perm)
        if self.wildspeaker_bonus and perm.card.name not in HUMAN:
            bonus += self.wildspeaker_bonus
        return bonus

    def craterhoof_reach(self, perm) -> int:
        """§0z258: Craterhoof's +X for `perm` -- what it was given as a
        Craterhoof resolved this turn, 0 for a creature that entered after."""
        e = self.craterhoof_pumped.get(id(perm))
        return e[1] if e is not None and e[0] is perm else 0

    def craterhoof_reaches(self, perm) -> bool:
        """`opponents.trample_of`'s question: does this turn's Craterhoof
        trample reach `perm`? The whole team under the old rule
        (`craterhoof_snapshot=False`)."""
        return (not self.cfg.get("craterhoof_snapshot", True)
                or self.craterhoof_reach(perm) > 0)

    def _eot(self, perm, i):
        """Glacier Godmaw's and a Racetrack Bird's until-end-of-turn bonus to
        this permanent: i=1 power, i=2 toughness. Zero for anything they did
        not touch. §0z101."""
        e = self.eot_pt.get(id(perm))
        return e[i] if e is not None and e[0] is perm else 0

    def add_eot(self, perm, dp, dt):
        e = self.eot_pt.get(id(perm))
        if e is None or e[0] is not perm:
            e = self.eot_pt[id(perm)] = [perm, 0, 0]
        e[1] += dp
        e[2] += dt

    @property
    def springheart_host(self):
        """The creature SPRINGHEART NANTUKO is bestowed on: an Aura and not a
        creature while it is (702.103b, §0z399), a creature again once the host
        is gone (`attach.drop_auras`)."""
        return AT.bearer(self, "Springheart Nantuko") if self.attached else None

    def power_of(self, perm):
        anim = self.animation_of(perm) if perm.card.is_land else None
        if anim is not None:
            # An animation SETS power and toughness; it does not add to them.
            return OPP.shrunk_to(self, perm, anim["power"] + perm.counters
                                 + self._pump(perm) + self._eot(perm, 1), 0)
        base = perm.base_p if perm.is_token else perm.card.power
        if perm.card.name in DYNAMIC_PT_LANDS:
            # The */* sets the BASE (613.4a, layer 7a); +1/+1 counters apply on
            # top of it (layer 7c). Until 2026-10-03 the land count REPLACED
            # `base + counters`, so a counter on Greensleeves, Ashaya or
            # Cultivator Colossus -- The Great Henge's, Springheart's bestow --
            # was silently discarded. Nothing in the committed list put one
            # there; Bristly Bill and Dancing from Dark to Dawn would (§0z101).
            base = self.land_count()
        elif perm.card.name in DYNAMIC_PT_NAMED_LANDS:
            base = self.named_land_count()
        p = base + perm.counters
        if self.attached:
            p += AT.bonus(self, perm)[0]            # Springheart's +1/+1
        p += self._pump(perm) + self._eot(perm, 1)
        return OPP.shrunk_to(self, perm, p, 0)

    def toughness_of(self, perm):
        anim = self.animation_of(perm) if perm.card.is_land else None
        if anim is not None:
            return OPP.shrunk_to(self, perm, anim["toughness"] + perm.counters
                                 + self._pump(perm) + self._eot(perm, 2))
        base = perm.base_t if perm.is_token else perm.card.toughness
        if perm.card.name in DYNAMIC_PT_LANDS:
            base = self.land_count()
        elif perm.card.name in DYNAMIC_PT_NAMED_LANDS:
            base = self.named_land_count()
        t = base + perm.counters
        if self.attached:
            t += AT.bonus(self, perm)[1]
        t += self._pump(perm) + self._eot(perm, 2)
        return OPP.shrunk_to(self, perm, t)

    def gain_life(self, amount):
        if amount <= 0:
            return
        self.your_life += amount
        self.m["life_gained"] += amount

    def enters_with(self, card) -> int:
        return ENTERS_WITH_COUNTERS.get(card.name, 0)

    def make_permanent(self, card, sick=True, tapped=False, is_token=False,
                       counters=0):
        if card.is_land:
            # A LAND THAT ENTERS THIS TURN IS SUMMONING SICK the moment
            # something animates it, and cannot attack unless the effect
            # grants haste. Every land call site in this engine passed
            # sick=False, which was harmless while lands were never creatures
            # -- `available_mana` does not read `sick` for a land -- and is
            # load-bearing now. Forced here rather than fixed at eight call
            # sites, so a ninth cannot reintroduce it.
            sick = True
        if card.name in PLANESWALKERS and not counters:
            counters = PLANESWALKERS[card.name]     # loyalty
        # "This creature enters with a +1/+1 counter on it" -- a replacement
        # effect on ENTERING, so it is here and not in `etb`: a tutored,
        # Waved or Springheart-copied Mossborn Hydra gets it too (§0z101).
        counters += self.enters_with(card)
        perm = Permanent(card=card, sick=sick, tapped=tapped,
                         is_token=is_token, counters=counters,
                         base_p=card.power, base_t=card.toughness)
        self.board.append(perm)
        # THE GREAT HENGE: "Whenever a NONTOKEN creature you control enters,
        # put a +1/+1 counter on it and draw a card."
        #
        # Hooked HERE rather than in resolve() on purpose, and that is the
        # whole difference between this card being a five-drop that draws a few
        # cards and being this deck's card engine. A creature enters from six
        # zones in this engine -- cast from hand, Genesis Wave, Finale of
        # Devastation, Green Sun's Zenith, Chord of Calling, Woodland Bellower
        # -- and only the first of those goes through resolve(). Queued item 16
        # is the same observation from the other side: make_permanent does not
        # run the ETB dispatch resolve() does, so anything hooked only into
        # resolve() misses every tutored creature.
        #
        # Dryad Arbor is a nontoken LAND CREATURE and does trigger this, which
        # is correct and is the kind of card a by-hand reading misses.
        entering = self.etb_reps(card, perm) if card.is_creature else 1
        if (card.is_creature and not is_token
                and card.name != "The Great Henge" and self.has("The Great Henge")):
            for _ in range(entering):
                perm.counters += 1
                self.draw(1)
                self.m["henge_draws"] += 1
        # GUARDIAN PROJECT: "Whenever a NONTOKEN creature you control enters,
        # if it doesn't have the same name as another creature you control or
        # a creature card in your graveyard, draw a card."
        #
        # Hooked at the same site and for the same reason as The Great Henge
        # above: a creature enters this engine from six zones and only one of
        # them goes through resolve().
        #
        # THE NAME CLAUSE IS THE CARD and is checked against BOTH zones the
        # text names. `perm` is already on `self.board` by this point, so the
        # battlefield half must exclude it by identity -- comparing on name
        # alone would make every creature see itself and the card would draw
        # exactly zero times, which is the §0f failure (a card implemented as
        # something that is not its text) rather than a conservative one.
        #
        # Scute Swarm's copies are TOKENS, so they never trigger this and
        # never block it; that is `not is_token` doing real work in a deck
        # whose best card makes dozens of same-named bodies.
        if (card.is_creature and not is_token
                and self.has("Guardian Project")):
            same_board = any(q is not perm and q.card.is_creature
                             and q.card.name == card.name for q in self.board)
            same_yard = any(c.is_creature and c.name == card.name
                            for c in self.graveyard)
            if not (same_board or same_yard):
                for _ in range(entering):
                    self.draw(1)
                    self.m["guardian_project_draws"] += 1
        # TWO CARDS, ONE HOOK, AND THE §0z28 INDENTATION. The Henge's draw
        # used to sit AFTER this block, and inserting the Guardian Project
        # branch between the Henge's counter and its draw swallowed the draw
        # into this `if`: the Henge stopped drawing and Guardian Project drew
        # twice per creature, which is how it measured +0.0481 (§0z25). Each
        # card's draw now lives inside its own `if`, and
        # tests/test_azusa_batch3.py pins the Henge's; run `python -m tests`
        # after touching either.
        # SIMULACRUM SHAPER (Reality Fracture, preview text 2026-09-20): "When
        # this creature enters, you may search your library for a basic land
        # card, put that card onto the battlefield TAPPED, then shuffle."
        #
        # ITS OWN `if`, NOT an `elif` chained to anything above, because §0z28
        # is the finding that inserting a second card into a shared hook moved
        # the first card's draw inside the new branch. Three of this deck's
        # payoffs read the land that arrives, so the `land_entered` call is the
        # card: the body is a 2/2 for three.
        #
        # TAPPED, and `make_permanent` forces `sick` for a land anyway, so the
        # basic makes no mana this turn -- it is a landfall trigger and a land
        # drop you did not spend, not a ritual. "You MAY" is taken always: there
        # is no case in this list where fetching a Forest is wrong.
        # AUTUMN WILLOW, HARMONY (§0z74): "When Autumn Willow enters, create a
        # 1/1 green Forest Dryad land creature token." ITS OWN `if`, §0z28.
        if card.name == "Autumn Willow, Harmony" and not is_token:
            self.forest_dryad_tokens(entering, "willow_dryads")
        for _ in range(entering if card.name == "Simulacrum Shaper"
                       and not is_token else 0):
            basic = next((c for c in self.library
                          if c.is_land and c.name == "Forest"), None)
            if basic is not None:
                remove_card(self.library, basic)
                self.make_permanent(basic, tapped=True)
                self.m["shaper_lands"] += 1
                self.searched()
                self.land_entered(basic, played=False)

        # ASHAYA: A NONTOKEN CREATURE ENTERING IS A LAND ENTERING, AND THAT
        # FIRES LANDFALL. The official ruling is explicit and it is the
        # opposite of what docs/COMP_RULES.md used to say:
        #
        #   "You can't play creature cards as lands; you'll still have to
        #    cast them as spells, and THEY'LL ENTER THE BATTLEFIELD AS LANDS
        #    (in addition to their other types)."  (2020-09-25)
        #
        # 603.6a is about the OTHER direction -- a creature already on the
        # battlefield when Ashaya resolves gains the type without an
        # enters-the-battlefield event, so it fires nothing. Both halves
        # matter and only one of them was written down. In a 28-creature
        # landfall list this branch is the larger half of the card.
        #
        # `played=False`: this is not a land drop. The same ruling says so --
        # you cast the creature, you do not play it as a land -- so Horn of
        # Greed's "whenever a player PLAYS a land" is correctly not triggered.
        if self.ashaya_lands() and self.is_creature_land(perm):
            self.m["ashaya_landfall"] += 1
            self.land_entered(card, played=False)
        return perm

    def make_tokens(self, n, p, t, subtype=""):
        """Returns the permanents made (§0z231: Sapling Nursery's reach)."""
        made = []
        for _ in range(int(n)):
            tok = Card(name=f"{subtype or 'Token'} token",
                       types=frozenset({"Creature"}), power=p, toughness=t)
            made.append(self.make_permanent(tok, sick=True, is_token=True))
            self.m["tokens_made"] += 1
        return made

    def available_mana(self):
        """The shared pool (`engine.available_mana`: lands, rocks, dorks, the
        302.6 rule, a land that makes no mana offering none, Temple of the
        False God's "five or more lands"), with azusa's own sources on it
        through two hooks -- `land_mana_live` (a Cauldron-returned token
        offers nothing) and `extra_mana` (the doublers, each on its own
        permanent) -- then the floating mana. Stage 2.3 (§0z332): this was a
        full copy of the shared pool with azusa's rules spliced in."""
        # Read once per pool, not once per permanent: `extra_mana` asks them
        # of every permanent, and this loop runs on every payment decision --
        # 800,962 calls to `ashaya_lands` in 120 games when it was not hoisted.
        self._pool_flags = (self.has("Nissa, Who Shakes the World"),
                            self.has("Autumn Willow, Harmony"),
                            self.ashaya_lands())
        try:
            units = super().available_mana()
        finally:
            self._pool_flags = None
        # Lotus Cobra's, Tireless Provisioner's and Nissa, Resurgent Animist's
        # floating mana. Its owner is a FloatingMana rather than a permanent,
        # so `spend` consumes it by the same tap it uses for a land (§0z37),
        # and a point already spent this turn is simply not offered again.
        #
        # SPENT FIRST, since it empties at the end of the phase (§0z177): a
        # pilot pays with the mana that is about to vanish before tapping a
        # land that keeps until the next phase. Rank -1 sorts it ahead of every
        # land (rank 0) wherever the solver's earlier keys tie -- a Lotus
        # Cobra {G} against a Forest. A TREASURE keeps, so it keeps the old
        # (9, 0, 0): spent last, a one-shot permanent. `azusa_floating_first`
        # False is the old order, in which floating mana was spent LAST.
        first = (self.cfg.get("azusa_floating_first", True)
                 and self.cfg.get("azusa_pool_empties", True))
        # A Treasure's weight is FOREIGN's, or under `treasure_demand` the
        # hand's demand for its colours (item 60, §0z334).
        extra, owners, weights = [], [], []
        demand = None
        for f in self.bonus_mana:
            if f.tapped:
                continue
            extra.append(f.colours)
            owners.append(f)
            if isinstance(f, TreasureMana):
                if demand is None:
                    demand = EN.hand_colour_demand(self)
                weights.append(EN.treasure_unit_weight(self, f.colours, demand))
            else:
                weights.append((-1, 0, 0) if first else (9, 0, 0))
        if extra:
            units = ManaUnits(list(units) + extra, units.owners + owners,
                              units.weights + weights, surplus=units.surplus)
        return self.hall_dye(units)

    hall_colour = None          # Hall of Gemstone's, in another player's turn

    def hall_dye(self, units):
        """HALL OF GEMSTONE: "Until end of turn, lands tapped for mana produce
        mana of the chosen color instead of any other color." The opponent
        whose upkeep it was chose it; yours you name green (§0z400)."""
        if self.hall_colour is None or not self.has("Hall of Gemstone"):
            return units
        dyed = frozenset({self.hall_colour})
        out = [dyed if u != self.C_UNIT and (p := units.owners[i]) is not None
               and getattr(p, "card", None) is not None
               and (p.card.is_land or self.ashaya_lands()
                    and self.is_creature_land(p)) else u
               for i, u in enumerate(units)]
        return ManaUnits(out, units.owners, units.weights,
                         surplus=units.surplus)

    def hall_chooses(self, opp) -> None:
        colour = YO._named(opp)
        self.hall_colour = next(
            (c for c, bit in CO.LETTERS.items() if bit == colour), None)
        if self.hall_colour == "G":
            self.hall_colour = None
    def extra_mana(self, perm):
        """`engine.available_mana`'s hook: what this deck's doublers add on
        `perm`, after its own units and on the same owner, so one tap covers
        both (§0z4's Nissa pattern; `spend` taps each owner once).

          NISSA, WHO SHAKES THE WORLD  "Whenever you tap a Forest for mana,
              add an additional {G}." A static ability, live from the moment
              she resolves. `is_forest`, not `c.name in FOREST`: Awaken the
              Woods' tokens are Forests the generated set cannot name.
          AUTUMN WILLOW, HARMONY (§0z74)  "Whenever you tap a LAND CREATURE
              for mana, add an additional {G}" -- as a land, as a dork Ashaya
              has made a land, and as an Ashaya Forest.
          ASHAYA, SOUL OF THE WILD  nontoken creatures are Forest lands:
              `creature_land_mana` is the whole rule, asked of every
              permanent (NOT an `elif`: §0u's shape, the rule in one place),
              and False for a card with its own mana ability, so a dork
              still taps once.
        """
        flags = self._pool_flags
        if flags is None:                  # asked outside `available_mana`
            flags = (self.has("Nissa, Who Shakes the World"),
                     self.has("Autumn Willow, Harmony"), self.ashaya_lands())
        nissa, willow, ashaya = flags
        c = perm.card
        out = []
        # TEMPLE OF THE FALSE GOD: "Activate only if you control five or more
        # lands." -- Ashaya's creature-lands are lands (§0z400; the shared
        # count, `engine.named_land_mana`, reads land cards only).
        if c.name == "Temple of the False God" and ashaya \
                and EN.named_land_mana(self, perm) == 0 \
                and self.land_count() >= 5:
            out.append((self.C_UNIT, 2))
        if c.is_land:
            if nissa and is_forest(c):
                out.append((self.G_UNIT, 1))
            if willow and self.is_land_creature_now(perm):
                out.append((self.G_UNIT, 1))
        elif c.mana_ability:
            if willow and ashaya and self.is_creature_land(perm):
                out.append((self.G_UNIT, 1))
        if ashaya and self.creature_land_mana(perm):
            out.append((self.G_UNIT, 1))
            if willow:
                out.append((self.G_UNIT, 1))
        return out

    G_UNIT = frozenset({"G"})
    C_UNIT = frozenset({"C"})
    _pool_flags = None

    # -- landfall --------------------------------------------------------

    def spell_countered(self, card):
        """ULAMOG: "When you cast this spell, destroy target permanent." A
        cast trigger: it resolves though the spell is countered (§0z400)."""
        super().spell_countered(card)
        if card.name == "Ulamog, the Infinite Gyre":
            OPP.answer_pod_threat(self, card)
        self.titan_shuffle()

    def on_land_given(self, perm):
        self.land_entered(perm.card)

    def land_entered(self, card, played=False):
        """The one hook every landfall payoff in the deck runs through.

        `played` distinguishes an actual land drop (counts for Horn of
        Greed's "whenever a player plays a land") from a land that entered
        via search/fetch/tutor (Cultivate, a cracked fetch land, Titania's
        ETB) — none of those are "playing a land".
        """
        self.cauldron_flush()          # §0z135: queued triggers first
        self.m["landfall_triggers"] += 1
        # ANCIENT GREENWARDEN: "if a land entering causes a triggered ability
        # of a permanent you control to trigger, that ability triggers an
        # ADDITIONAL time." So every payoff below fires twice, not once, and
        # that is the whole card -- modelling it as a static bonus would be
        # the "a doubled trigger, modelled as one" error this project has
        # already corrected for Blood Artist and Elas il-Kor.
        #
        # `landfall_triggers` is counted ONCE above on purpose: one land
        # entered, and the metric counts land-entry events. What doubles is
        # the ABILITIES, which the payoff counters below record. Counting the
        # event twice would make the mechanism counter disagree with the game.
        #
        # TRAVELING CHOCOBO CARRIES THE SAME SENTENCE and therefore STACKS:
        # "if a land or Bird you control entering the battlefield causes a
        # triggered ability of a permanent you control to trigger, that ability
        # triggers an additional time." Two such effects mean one land fires
        # every payoff THREE times, not four -- each adds one instance, they do
        # not multiply. Counting them is why this is `count` rather than `has`:
        # a second copy of either would add a third rep, which is what
        # `_landfall_payoffs`' own docstring demands of every payoff here.
        reps = (1 + self.count("Ancient Greenwarden")
                + self.count("Traveling Chocobo"))
        self.m["landfall_ability_resolutions"] += reps
        # HORN OF GREED IS NOT A LANDFALL PAYOFF and is deliberately OUTSIDE
        # the doubled loop (2026-09-22, §0z41). "Whenever a player PLAYS a
        # land" triggers on the special action, not on the land entering, and
        # Scryfall's ruling on Ancient Greenwarden (2020-09-25) says so in as
        # many words: "An ability that triggers whenever you play a land won't
        # trigger an additional time." Traveling Chocobo carries the same
        # "entering causes" sentence, so the same holds for it. Until this
        # fix the draw sat inside `_landfall_payoffs`, so with both doublers
        # out one land drop drew THREE cards -- and in a deck whose measured
        # constraint is cards, that inflated both doublers' rows.
        self.horn_of_greed(played)
        # WHO HAS A TRIGGER, read BEFORE any of them resolves (§0z101). A
        # landfall ability triggers when the land enters, so a Racetrack Bird,
        # a Mossborn Hydra or a Godmaw made BY one of this land's own triggers
        # (a Springheart copy, a Racetrack's new Bird) did not see the land and
        # must not be pumped or doubled by it. A selection is a snapshot and
        # the zone is live -- §0z19's rule, pointed at a trigger list.
        birds = [p for p in self.board
                 if p.is_token and p.card.name == "Bird token"]
        hydras = [p for p in self.board if p.card.name == "Mossborn Hydra"]
        godmaws = [p for p in self.board if p.card.name == "Glacier Godmaw"]
        for _ in range(reps):
            self._landfall_payoffs(card, played, birds)
        self._landfall_last(reps, hydras, godmaws)

    def _landfall_last(self, reps, hydras, godmaws):
        """The two landfall triggers a pilot puts at the BOTTOM of the stack,
        so they resolve after every other trigger of the same land (§0z101).

        All of one land's triggers go on the stack together and their
        controller orders them (603.3b). Mossborn Hydra DOUBLES, so it goes
        after every trigger that ADDS a counter (Bristly Bill's, and Bill on
        the Hydra itself is the reason Bill's target policy prefers it).
        Glacier Godmaw pumps and hastes the creatures on the battlefield AS IT
        RESOLVES, so it goes after every token maker -- the Beasts, Badgers
        and Insects this land made get the +1/+1 and can attack. Godmaw last
        of all, because its pump is until end of turn and a doubled COUNTER
        is permanent; the order between the two changes nothing.

        `reps` is the land's trigger multiplicity (Greenwarden, Chocobo):
        each rep is one more trigger of each, so a Hydra doubles `reps` times.
        `hydras` and `godmaws` are the snapshot `land_entered` took -- a copy
        made by this land's own Springheart trigger is not in them.
        """
        for p in hydras:
            if p not in self.board:
                continue                    # left before its trigger resolved
            for _ in range(reps):
                p.counters = min(COUNTER_CAP, p.counters * 2)
                self.m["mossborn_doublings"] += 1
        for g in godmaws:
            if g not in self.board:
                continue
            for _ in range(reps):
                # "Creatures you control get +1/+1 and gain vigilance and haste
                # until end of turn." Vigilance is read since §0z186
                # (`grants_vigilance`): a tapped creature no longer blocks.
                for p in self.board:
                    if not self.counts_as_creature(p):
                        continue
                    self.add_eot(p, 1, 1)
                    if p.sick and id(p) not in self.eot_haste:
                        self.eot_haste[id(p)] = p
                    self.eot_vigilance[id(p)] = p
                self.m["godmaw_pumps"] += 1

    def counter_target(self):
        """Where a "+1/+1 counter on target creature" goes -- Bristly Bill's
        landfall, Dancing from Dark to Dawn's cast trigger. A POLICY, and
        `counter_target` (cfg) chooses between two (§0z101):

            "spread"  THE DEFAULT. Mossborn Hydra; else the SMALLEST creature,
                    ties to the one with fewer counters. The owner's
                    (2026-10-03): one enormous creature does little without
                    evasion, and in this model the pod chump-blocks the BIGGEST
                    attackers (§0v), so a counter on a small body is power that
                    connects -- and it leaves more creatures carrying counters
                    for Bill's doubling. MEASURED BETTER, paired on the same
                    seeds (diagnostics/run_counter_spread.py): spread minus
                    focus is +0.0105 +-0.0021 at T20 with Bristly Bill and
                    +0.0039 +-0.0015 with Dancing from Dark to Dawn, with the
                    same number of counters placed -- the gain is WHERE they go.
          "focus"   Mossborn Hydra; else an EVASIVE creature (flying or
                    trample right now), so a chump block does not soak the
                    counter; else the highest power. The first rule written,
                    kept so the comparison reproduces.

        Mossborn Hydra is first under both, because a counter there is
        DOUBLED by its own trigger on every later land; it is the one target
        whose value is not "one more power".

        Creatures only, never a land: a counter on an animated land outlives
        the animation and does nothing while it is a land. None if you control
        no creature, and the trigger then does nothing (the opponents' boards
        are not objects, §4).
        """
        mine = [p for p in self.board
                if p.card.is_creature and not p.card.is_land]
        if not mine:
            return None
        hydra = [p for p in mine if p.card.name == "Mossborn Hydra"]
        if hydra:
            return hydra[0]
        if self.cfg.get("counter_target", "spread") == "spread":
            return min(mine, key=lambda p: (self.power_of(p), p.counters))
        return max(mine, key=lambda p: (
            OPP.flying_of(self, p) or OPP.trample_of(self, p),
            self.power_of(p)))

    def make_lander(self):
        """A Lander token: 'an artifact with "{2}, {T}, Sacrifice this token:
        Search your library for a basic land card, put it onto the
        battlefield tapped, then shuffle."' A real permanent rather than a
        count (unlike Tireless Tracker's Clues), so it counts toward the
        city's blessing and Bane of Progress sees it, as the rules say."""
        tok = Card(name="Lander token", types=frozenset({"Artifact"}))
        self.make_permanent(tok, sick=False, is_token=True)
        self.m["landers_made"] += 1

    def horn_of_greed(self, played) -> None:
        """Horn of Greed: "Whenever a player plays a land, that player
        draws a card." Once a land PLAYED, outside the doubled loop
        (`land_entered`, §0z41). A method so a test can put the old rule
        back without a switch (§0z335)."""
        if played:
            self.draw(self.count("Horn of Greed"))

    def _landfall_payoffs(self, card, played=False, birds=()):
        """The payoffs themselves, split out so Ancient Greenwarden can run
        them twice. Everything here is a triggered ability of a permanent you
        control, which is exactly the set Greenwarden doubles.

        EVERY PAYOFF SCALES ON `count`, NOT `has`. Until 2026-09-10 all of
        them except Scute Swarm and Nissa were keyed on the BOOLEAN `has()`,
        so a second Lotus Cobra or a second Tireless Provisioner did exactly
        nothing. That was invisible and harmless while the list was singleton
        and no effect copied a nontoken creature -- `make_tokens` names its
        tokens "Beast token" and so on, which never collide with a card name.

        It stopped being harmless the moment Springheart Nantuko's copy mode
        was implemented, because that mode's entire point is a SECOND COPY of
        a landfall payoff. A naive Springheart would have made the token and
        the token would have been inert, and the combo would have measured as
        zero for a reason that has nothing to do with the card. See
        KNOWN_ISSUES §0z1.

        Converting to `count` is behaviour-neutral for every list in this
        project today -- checked, not argued, with check_unchanged_decks.py.
        """
        # Horn of Greed used to draw HERE, once per doubled rep -- the bug
        # §0z41 fixed (its switch removed, §0z335).
        # Zabu, Ka-Zar's token: "Landfall -- whenever a land you control
        # enters, put a +1/+1 counter on Zabu." Legendary, so at most one, and
        # it is a TOKEN, so it grows rather than multiplying -- the opposite
        # shape to Scute Swarm and the reason Ka-Zar is a card-advantage card
        # with a body attached rather than a go-wide one.
        for p in self.board:
            if p.card.name == "Zabu":
                p.counters += 1
                break
        # AVENGER: "put a +1/+1 counter on each PLANT creature you control" --
        # its own Plant tokens AND any Plant creature card (the generated PLANT
        # set: Bristly Bill, Cultivator Colossus, Verdant Kraken). Until
        # 2026-10-03 only the tokens were read; no card in the committed list
        # is a Plant, so that was a gap only a candidate could fall into.
        for _ in range(self.count("Avenger of Zendikar")):
            for p in self.board:
                if ((p.is_token and p.card.name == "Plant token")
                        or (p.card.name in PLANT and p.card.is_creature)):
                    p.counters += 1
        self.gain_life(self.count("Courser of Kruphix"))
        # PRIMEVAL BOUNTY (candidate, §0z388): "Landfall -- ... you gain 3
        # life." Its other two triggers are `spell_cast`.
        n = 3 * self.count("Primeval Bounty")
        if n:
            self.gain_life(n)
            self.m["bounty_life"] += n
        for _ in range(self.count("Lotus Cobra")):
            self.bonus_mana.append(FloatingMana(frozenset({"G"})))
        self.make_tokens(self.count("Rampaging Baloths"), 4, 4, "Beast")
        # ZENDIKAR'S ROIL: "Landfall -- whenever a land you control
        # enters, create a 2/2 green Elemental creature token." The
        # Rampaging Baloths shape exactly, smaller body. `count` not
        # `has`, for this function's own stated reason.
        self.make_tokens(self.count("Zendikar's Roil"), 2, 2, "Elemental")
        self.make_tokens(self.count("Greensleeves, Maro-Sorcerer"), 3, 3,
                         "Badger")
        # Sapling Nursery: "Landfall -- whenever a land you control enters,
        # create a 3/4 green Treefolk creature token with reach." The reach is
        # NOT READ: `your_blockers` reads the generated REACH set by card
        # name, and a token is not in it -- a floor, since under A2 the 3/4
        # blocks and a reach blocker could take a flier (§0z199; item 46
        # corrected "this engine never blocks"). The 3/4 body is the rest,
        # the Rampaging Baloths shape one size down on power and one up on
        # toughness.
        made = self.make_tokens(self.count("Sapling Nursery"), 3, 4,
                                "Treefolk")
        # ...and its reach is read since §0z231 (`reach_granted`; the
        # comment above is the old state).
        self.reach_tokens.update(id(p) for p in made or ())
        # --- 2026-10-03 sixth batch (§0z101). Each its OWN statement, none
        # nested in a neighbour's `if` -- §0z28's indentation. ---------------
        # ELFSWORN GIANT: "create a 1/1 green Elf Warrior creature token."
        n = self.count("Elfsworn Giant")
        self.make_tokens(n, 1, 1, "Elf Warrior")
        self.m["elfsworn_tokens"] += n
        # CHOCOBO RACETRACK'S BIRDS: "Whenever a land you control enters, this
        # token gets +1/+0 until end of turn." Each Bird's own trigger, for
        # the Birds that were here when the land entered (`birds`, snapshot)
        # -- one per rep, because Greenwarden doubles the Bird's trigger too.
        for b in birds:
            if b in self.board:
                self.add_eot(b, 1, 0)
                self.m["racetrack_pumps"] += 1
        # CHOCOBO RACETRACK: "create a 2/2 green Bird creature token with ..."
        n = self.count("Chocobo Racetrack")
        self.make_tokens(n, 2, 2, "Bird")
        self.m["racetrack_birds"] += n
        # DANCING FROM DARK TO DAWN: "create a 2/2 green Bear creature token."
        # Its cast-trigger half is `creature_spell_cast`.
        n = self.count("Dancing from Dark to Dawn")
        self.make_tokens(n, 2, 2, "Bear")
        self.m["dancing_bears"] += n
        # MOLE MAN: "create a 1/1 green Minion creature token named Moloid
        # with 'Whenever this token attacks, you may mill a card.'" The mill
        # is in `combat`; the token's name is what finds it there.
        n = self.count("Mole Man, Moloid Master")
        self.make_tokens(n, 1, 1, "Moloid")
        self.m["moloids_made"] += n
        # BRISTLY BILL: "put a +1/+1 counter on target creature." Ordered
        # before Mossborn Hydra's doubling by `_landfall_last`.
        for _ in range(self.count("Bristly Bill, Spine Sower")):
            t = self.counter_target()
            if t is not None:
                t.counters = min(COUNTER_CAP, t.counters + 1)
                self.m["bristly_counters"] += 1
        for _ in range(self.count("Springheart Nantuko")):
            self.springheart_landfall()
        # FIELD OF THE DEAD: "Whenever this land or another land you control
        # enters, if you control seven or more lands with different names,
        # create a 2/2 black Zombie creature token." (Scryfall, 2026-10-06;
        # §0z113.) A triggered ability of a permanent you control, so it is in
        # the doubled loop like every payoff here. The condition is read as
        # the trigger resolves -- the land that entered is already counted.
        fields = sum(1 for p in self.board
                     if p.card.script == "field_of_the_dead")
        if fields:
            if self.named_land_count() >= 7:      # Ashaya's Forests too
                self.make_tokens(fields, 2, 2, "Zombie")
                self.m["field_zombies"] += fields
        if self.has("Scute Swarm"):
            n_lands = self.land_count()           # Ashaya's Forests too
            n_swarms = self.count("Scute Swarm")
            for _ in range(n_swarms):
                if n_lands >= 6 and len(self.board) < 90:   # sane hard cap
                    tok = Card(name="Scute Swarm", types=frozenset({"Creature"}),
                              power=1, toughness=1, flying=False)
                    self.make_permanent(tok, sick=True, is_token=True)
                    self.m["scute_swarms_made"] += 1
                else:
                    self.make_tokens(1, 1, 1, "Insect")
        # NISSA, RESURGENT ANIMIST: "Landfall -- whenever a land you control
        # enters, add one mana of any color. Then IF THIS IS THE SECOND TIME
        # this ability has resolved this turn, reveal cards from the top of
        # your library until you reveal an Elf or Elemental card. Put that card
        # into your hand and the rest on the bottom of your library in a random
        # order."
        #
        # THE SECOND, AND ONLY THE SECOND. An Azusa turn routinely resolves
        # this three or four times and the third and fourth add mana only, so
        # this is ONE CARD A TURN with a ritual attached -- not a card per
        # land. Anyone quoting it as the latter is quoting a different card.
        #
        # The counter is RESOLUTIONS, not land drops, which is what makes it
        # interact with the doublers above exactly as the rules say: with
        # Greenwarden or Chocobo out, the FIRST land of the turn already
        # resolves this ability twice and the reveal happens on that land.
        for _ in range(self.count("Nissa, Resurgent Animist")):
            self.bonus_mana.append(
                FloatingMana(frozenset({"W", "U", "B", "R", "G", "C"})))
            self.m["animist_mana"] += 1
            self.animist_resolutions += 1
            if self.animist_resolutions == 2:
                self.animist_reveal()
        for _ in range(self.count("Tireless Provisioner")):
            # "create a Food or a Treasure token" -- modelled as the
            # Treasure mode (immediately useful mana), the same
            # single-more-useful-mode simplification the deck's other choose-
            # one lands effects make. A Treasure TOKEN, kept until spent
            # (§0z153); it emptied with the turn like floating mana.
            kind = (TreasureMana if self.cfg.get("provisioner_treasure", True)
                    else FloatingMana)
            self.bonus_mana.append(
                kind(frozenset({"W", "U", "B", "R", "G", "C"})))
        self.clues = getattr(self, "clues", 0) + self.count("Tireless Tracker")
        if self.count("Nissa, Vastwood Seer // Nissa, Sage Animist"):
            # "Whenever a land you control enters, IF YOU CONTROL SEVEN OR
            # MORE LANDS, exile Nissa, then return her to the battlefield
            # transformed." The trigger did not exist: only her ETB Forest
            # search was modelled, so in a deck that reaches seven lands
            # around turn five she stayed a 2/2 for the rest of the game.
            if self.land_count() >= 7:
                self.transform_nissa()
        for _ in range(self.count("Seer's Sundial")):
            # "you MAY pay {2}" -- a pilot declines it rather than deck
            # (engine.draw_is_safe, queued item 17).
            if not draw_is_safe(self, 1) or not self.sundial_pays():
                break
            if self.pay({"gen": 2}):
                self.m["sundial_draws"] += 1
                self.draw(1)

    def sundial_pays(self) -> bool:
        """Does the pilot pay Seer's Sundial's {2} for this land? THE PILOT'S
        RULE, `sundial_pay` (§0z375): "spare", not when a spell in hand it
        could cast now could not be cast after -- the lands come before the
        spells, and paying for each one ate the turn. "first", not when that
        is so of the spell it would cast first; "always", as before; "never"."""
        rule = self.cfg.get("sundial_pay", "spare")
        if rule in ("always", "never"):
            return rule == "always"
        return self.spares({"gen": 2}, rule)

    def spares(self, cost, rule) -> bool:
        """Is `cost` payable without pricing out a spell in hand?"""
        units = self.available_mana()
        pay = can_pay(cost, units)
        if pay is None:
            return True                            # nothing to decide
        left = [u for i, u in enumerate(units) if i not in set(pay)]
        wants = [c for c in self.hand if not c.is_land
                 and can_pay(self.cost_of(c), units) is not None]
        if not self.commander_cast and can_pay(
                self.commander_cost(), units) is not None:
            wants = [self.commander] if rule == "first" else (
                wants + [self.commander])
        elif rule == "first" and wants:
            wants = [max(wants, key=lambda c: cast_rank(self, c))]
        return all(can_pay(self.commander_cost() if c is self.commander
                           else self.cost_of(c), left) is not None
                   for c in wants)

    def animist_reveal(self):
        """Nissa, Resurgent Animist's second-resolution reveal.

        "Reveal cards from the top of your library until you reveal an Elf or
        Elemental card. Put that card into your hand and the rest on the bottom
        of your library in a random order."

        THREE THINGS HERE ARE THE CARD RATHER THAN DECORATION.

        1. IT CANNOT FAIL TO FIND unless the library holds no Elf or Elemental
           at all, in which case the whole library is revealed and goes to the
           bottom -- a shuffle that draws nothing. ELF_ELEMENTAL is generated
           from Scryfall into decks/_evasion.py, because a subtype is data
           (§0z4) and a hand-written list of "the elves, probably" would decide
           this card's number by how good someone's memory was.

        2. THE REST GO TO THE BOTTOM, so this DIGS: every card it passes over
           leaves the top of the library. That is a real cost in a deck whose
           four top-of-library enablers play lands from up there, and a real
           benefit when the top card is one it cannot use -- it re-rolls it,
           the same way cracking a fetch does (see `choose_land`).

        3. "IN A RANDOM ORDER" is a mid-game randomisation, so it goes through
           the addressed CRN stream like every other one (§0z17), not through
           `g.rng`.
        """
        revealed = []
        found = None
        while self.library:
            c = self.library.pop()
            if c.name in ELF_ELEMENTAL:
                found = c
                break
            revealed.append(c)
        if found is not None:
            self.hand.append(found)
            self.m["animist_cards"] += 1
        else:
            self.m["animist_whiffs"] += 1
        self.m["animist_revealed"] += len(revealed) + (found is not None)
        crn_shuffle(self, "animist_bottom", revealed)
        # Index 0 is the BOTTOM of the library here -- `draw` and `land_step`
        # both take from the end. Reversed or not, these are shuffled; what
        # matters is that they leave the top.
        self.library = revealed + self.library

    # -- Springheart Nantuko ---------------------------------------------
    #
    # "Bestow {1}{G}. Enchanted creature gets +1/+1. Landfall -- whenever a
    #  land you control enters, you may pay {1}{G} if this permanent is
    #  attached to a creature you control. If you do, create a token that's a
    #  copy of that creature. If you didn't create a token this way, create a
    #  1/1 green Insect creature token."
    #
    # THE ATTACHMENT IS THE WHOLE CARD, and modelling it is why this was left
    # as a floor until 2026-09-10. `springheart_host` is a single Permanent
    # reference rather than a general Aura relation -- this is the only
    # attachment in the project, and inventing a framework for one card would
    # be the wrong trade. If a second bestow card ever arrives, generalise it
    # then.
    #
    # BESTOW COSTS EXACTLY WHAT THE CREATURE MODE COSTS ({1}{G} either way),
    # so choosing is free and a pilot bestows whenever a host is worth
    # copying. That is unusual and it is why this card is a build-around.

    # What a copy is WORTH per landfall, best first. A pilot picks the host
    # whose copy compounds, not the biggest body.
    #
    # RE-RANKED 2026-09-10 WHEN COPIES STARTED RE-TRIGGERING ETBs (queued item
    # 16), because the old order was a ranking of what a BARE BODY was worth
    # and that is no longer what a copy is. Two things changed shape:
    #
    #   * THE ETB CREATURES BECAME ELIGIBLE AT ALL. Craterhoof Behemoth,
    #     Woodland Bellower, Eternal Witness and Titania were not in this list
    #     -- the queued item names them as the copies a pilot most wants, and
    #     they were absent precisely BECAUSE their ETBs did nothing, which is
    #     a hand-maintained list encoding an engine limitation as a judgement
    #     about cards. That is the §0q failure wearing a different hat.
    #   * A LEGENDARY HOST'S COPY NOW DIES to the legend rule, so it is worth
    #     ITS ETB AND NOTHING ELSE. That reverses two entries: Titania stays,
    #     because her ETB returns a land from the graveyard and the land is
    #     the point; GREENSLEEVES IS REMOVED, because her value is a LANDFALL
    #     trigger and a copy that dies on arrival never sees a landfall. It
    #     used to rank fifth and was worth a permanent, illegal second
    #     Badger-maker.
    #
    # THE ORDER IS A POLICY, NOT A MEASUREMENT, and it is a fixed rank where a
    # real pilot chooses in context. `springheart_hosts` overrides it so the
    # ranking can be measured rather than argued.
    SPRINGHEART_HOSTS = (
        "Scute Swarm",                 # copies double every landfall
        "Craterhoof Behemoth",         # ETB pumps the WHOLE team, per landfall
        "Avenger of Zendikar",         # ETB: a Plant per land you control
        "Glacier Godmaw",              # 2026-10-03 candidate: ETB Lander, and a
                                       # second team pump + haste per landfall
        "Lotus Cobra",                 # +1 mana per landfall, compounding
        "Mossborn Hydra",              # 2026-10-03 candidate: the copy enters
                                       # with its counter and doubles too
        "Tireless Provisioner",        # +1 Treasure per landfall
        "Woodland Bellower",           # ETB tutors a 3-drop onto the field
        "Rampaging Baloths",           # a 4/4 per landfall, per copy
        "Elfsworn Giant",              # 2026-10-03 candidate: a 1/1 per landfall
        "Eternal Witness",             # ETB returns your best card
        "Titania, Protector of Argoth",  # LEGENDARY: the copy dies, but its
                                         # ETB returns a land -> a landfall
        "Courser of Kruphix",
        "Tireless Tracker",
        # Greensleeves, Maro-Sorcerer was HERE and is deliberately gone: see
        # the legend-rule note above. Copying her is now worth zero. Mole Man
        # and Bristly Bill (2026-10-03) are legendary and have no ETB, so they
        # are absent for the same reason.
    )

    def springheart_pick_host(self):
        """The creature to bestow onto, or None to enter as a creature."""
        hosts = tuple(self.cfg.get("springheart_hosts")
                      or self.SPRINGHEART_HOSTS)
        best, best_rank = None, len(hosts)
        for p in self.board:
            if not p.card.is_creature or p.card.name == "Springheart Nantuko":
                continue
            try:
                rank = hosts.index(p.card.name)
            except ValueError:
                continue
            if rank < best_rank:
                best, best_rank = p, rank
        return best

    def springheart_landfall(self):
        """One Springheart trigger.

        The copy is a TOKEN, so it is summoning sick and cannot tap for mana
        the turn it arrives -- which matters for a Lotus Cobra copy, whose
        landfall trigger fires anyway because a trigger is not a tap ability.

        THE COPY IS A "MAY", AND A LOOP IS STOPPED WITH IT (§0z391): Titania
        copies pass the spent fetch lands round, each a landfall, and Lotus
        Cobra and Ancient Greenwarden pay for the next, a 5/3 each time.
        Nothing in the text ends it, so past `springheart_chain` (40) copies
        in one turn the pilot takes the Insect.
        """
        AT.drop_auras(self)
        host = self.springheart_host
        if host is not None:
            turn, made = self.springheart_made
            made = made if turn == self.turn else 0
            if (made < self.cfg.get("springheart_chain", 40)
                    and self.pay({"gen": 1, "G": 1})):
                self.springheart_made = (self.turn, made + 1)
                # THE TOKEN'S OWN CARD (§0z175): `host.card` itself made the
                # token share the host's Card OBJECT, so when the host died its
                # card went to the graveyard while the token still held it --
                # one object in two zones. A copy has the copiable values
                # (707.2), not the object. No switch since Stage 3.4 (§0z335).
                card = dataclasses.replace(host.card)
                tok = self.make_permanent(card, sick=True, is_token=True)
                self.m["springheart_copies"] += 1
                # THE COPY'S ETB FIRES. Queued item 16: `make_permanent` does
                # not run the ETB dispatch that `resolve` does, so a copy of
                # Avenger of Zendikar was a 5/5 with no Plants and a copy of
                # Craterhoof Behemoth pumped nothing -- which are exactly the
                # copies a pilot pays {1}{G} a land for. "Create a token that's
                # a copy of that creature" copies the printed card, and an ETB
                # trigger reads the battlefield it arrives on, so a copy made
                # on the fifth landfall of the turn sees five more lands than
                # the original did.
                #
                # THE LEGEND RULE then applies to the copy, and it is a real
                # cost rather than a technicality: a token copy of a legendary
                # creature is put into the graveyard immediately as a
                # state-based action, and you keep only the ETB. Titania is
                # worth copying FOR HER TRIGGER, so the copy is made, the land
                # comes back, and the body goes. Before this, copying
                # Greensleeves left a permanent second Badger-maker on the
                # battlefield, which is illegal and which `count()`-based
                # payoffs then doubled (the §0z1 change is what made that
                # visible); she is no longer an eligible host.
                #
                # Both halves are rules (603.6a: the copy's ETB triggers;
                # 704.5j: the legend rule), so neither keeps a switch since
                # Stage 3.4 (§0z335). The two switches that turned them off
                # reproduced every azusa number published before 2026-09-10.
                self.etb(host.card, tok, is_copy=True)
                self.m["springheart_etbs"] += 1
                if "Legendary" in host.card.tags and tok in self.board:
                    self.board.remove(tok)
                    self.m["springheart_legend_dies"] += 1
                return
        self.make_tokens(1, 1, 1, "Insect")

    def transform_nissa(self):
        """Exile Nissa, Vastwood Seer and return her transformed.

        She comes back as a NEW OBJECT with fresh loyalty, which is why this
        is a swap rather than a retype -- and she is not summoning sick,
        because a Planeswalker never is: she can activate the same turn.
        """
        perm = next((p for p in self.board
                     if p.card.name
                     == "Nissa, Vastwood Seer // Nissa, Sage Animist"), None)
        if perm is None:
            return
        self.board.remove(perm)
        self.make_permanent(EN.turned(NISSA_SAGE_ANIMIST, perm.card),
                            sick=False)
        self.m["nissa_transforms"] += 1

    def shuffle_library(self):
        """A shuffle from a card effect, drawn from a pre-rolled stream so it
        cannot decorrelate the A/B pair. See __init__ and engine.CRNStreams.

        THE LEGACY BRANCH IS NOT `g.rng`, WHICH IS THE POINT. Everywhere else
        `crn_streams=False` restores the pre-2026-09-13 behaviour by falling
        back to the game RNG, because that is what those sites used to do. This
        site never did: azusa had the project's only correct implementation
        already, so its "old behaviour" is its OWN pre-rolled seed list, and
        routing it to `g.rng` under the knob would not reproduce the old
        numbers -- it would introduce a leak this engine never had, in the one
        engine that got it right. The old seeds are rebuilt here exactly as
        `__init__` used to, so azusa's pre-2026-09-13 numbers stay reproducible
        (§0z17).
        """
        if not self.cfg.get("crn_streams", True):
            if not hasattr(self, "_legacy_shuffle_seeds"):
                _shuf = random.Random(self.seed ^ 0x5F0F)
                self._legacy_shuffle_seeds = [_shuf.getrandbits(32)
                                              for _ in range(64)]
                self._legacy_shuffles_done = 0
            if self._legacy_shuffles_done >= len(self._legacy_shuffle_seeds):
                return                  # absurdly long game; stop shuffling
            seed = self._legacy_shuffle_seeds[self._legacy_shuffles_done]
            self._legacy_shuffles_done += 1
            random.Random(seed).shuffle(self.library)
        else:
            crn_shuffle(self, "library", self.library)
        self.m["library_shuffles"] += 1

    def land_died(self, card):
        """A land you control was put into a graveyard from the battlefield
        (fetch cracks; nothing else in this list sacrifices a land)."""
        self.graveyard.append(card)
        if self.has("Titania, Protector of Argoth"):
            self.make_tokens(1, 5, 3, "Elemental")

    def crack_fetch(self, fetchland_card):
        """Terramorphic Expanse / Windswept Heath / Wooded Foothills. Always
        fetches a Forest -- this list has no other basic land type. Two
        landfall events: the fetch itself (already counted by the caller) and
        the Forest it finds. Terramorphic's fetched land enters TAPPED; the
        two true fetches do not, and pay 1 life (charged, below; this said
        "unmodelled" until §0z209 item 13)."""
        # A TRUE FETCH PAYS 1 LIFE (§0z115): "{T}, Pay 1 life, Sacrifice this
        # land" -- the number from its oracle text (`LAND_RULES`). Never the last life point.
        if not any(p.card is fetchland_card for p in self.board):
            return                    # Titania's return cracked it already
        life = LAND_RULES.get(fetchland_card.name, {}).get("fetch", (0,))[0]
        if life and not EN.would_pay_life(self, life):
            return
        if life:
            EN.pay_life(self, life)
            self.m["life_lost_to_own_cards"] += life
            self.m["fetch_life"] += life
        self.board.remove(next(p for p in self.board
                               if p.card is fetchland_card))
        self.land_died(fetchland_card)
        # `is_land` FIRST in every library search for a land by name (§0z146):
        # only a land can be a Forest (205.3i: land types are on lands), so
        # the answer is the same, and the nonlands passed read only a field
        # their ablation blank shares -- a name read made the game
        # unskippable for every card above the first Forest (§0z145).
        forest = next((c for c in self.library
                       if c.is_land and c.name == "Forest"), None)
        if forest is None and fetchland_card.script not in ("fetch_tapped",
                                                            "fetch_untap4") \
                and fetchland_card.name != "Terramorphic Expanse":
            # A "Forest card": Dryad Arbor, with no basic left (§0z400).
            forest = next((c for c in self.library
                           if c.is_land and c.name == "Dryad Arbor"), None)
        if forest is None:
            return
        remove_card(self.library, forest)
        # TAPPED for Terramorphic Expanse and Evolving Wilds; Fabled Passage
        # untaps it "if you control four or more lands" (§0z113).
        enters_tapped = (fetchland_card.name == "Terramorphic Expanse"
                         or fetchland_card.script in ("fetch_tapped",
                                                      "fetch_untap4"))
        perm = self.make_permanent(forest, sick=False, tapped=enters_tapped)
        if (fetchland_card.script == "fetch_untap4" and perm is not None
                and self.land_count() >= 4):
            perm.tapped = False
        self.m["fetches_cracked"] += 1
        # "...put it onto the battlefield, THEN SHUFFLE." The shuffle is part
        # of the ability's resolution and finishes before the landfall trigger
        # goes on the stack, so it happens here rather than after
        # land_entered. It is also the whole point of replaying a fetch out of
        # the graveyard with Courser/Oracle out: a dead top card gets re-rolled
        # into a fresh look. See choose_land().
        self.shuffle_library()
        self.land_entered(forest, played=False)

    # -- item 24 change 4: the shared want order's azusa inputs --------------

    def lands_wanted(self, lands_in_hand):
        """A land is wanted while the hand holds fewer than this turn's land
        drops: Azusa plays three, and every land is a landfall trigger, so
        the shared default (one land, a cap of seven) would understate it."""
        return lands_in_hand < self.land_drops_for_turn()

    def land_rank(self, card):
        """Which land a search takes: a FETCH first (two landfall triggers
        and a land in the graveyard for one drop, §0z113's measured pair),
        then one that makes GREEN, then one that enters untapped. DERIVED
        from the card, not a name list. Blind to the utility lands' own
        abilities -- Eye of Ugin's search, Nykthos's devotion mana -- which a
        pilot might fetch first: a floor on both search cards."""
        return (2.0 * (card.script in FETCH_SCRIPTS)
                + 1.0 * ("G" in card.produces)
                + 0.5 * (not card.tapped))

    def draw(self, n=1):
        """ABUNDANCE replaces every draw while it is out (`engine.
        abundance_draw`); otherwise the shared draw."""
        if not self.has("Abundance"):
            return super().draw(n)
        for _ in range(int(n)):
            abundance_draw(self)

    def searched(self):
        """"... then shuffle." (§0z153, `search_shuffle`.) Every spell and
        ability here that searches the library says it; the fetches and four
        other searches shuffled and Cultivate, Seek the Horizon, Journey of
        Discovery, Nylea's Intervention, Nissa's ETB, Simulacrum Shaper,
        Yavimaya Elder, Perilous Forays and the creature tutors did not -- in
        the deck with five ways to know its top card."""
        if self.cfg.get("search_shuffle", True):
            self.shuffle_library()

    def realms_value(self, card) -> float:
        """What a land is worth to find with Realms Uncharted: `land_rank`
        (a fetch, green, untapped) and the synergies the owner named
        (2026-10-22) that this engine models -- Eye of Ugin and Eldrazi Temple
        while an Eldrazi is still to cast and the game is late (six lands
        out), Nykthos once green devotion pays for it."""
        v = self.land_rank(card)
        late = (sum(1 for p in self.board if p.card.is_land)
                >= self.cfg.get("realms_late_lands", 6))
        eldrazi = any(c.name in ("Kozilek, Butcher of Truth",
                                 "Ulamog, the Infinite Gyre")
                      for c in self.hand + self.library)
        if card.name in ("Eye of Ugin", "Eldrazi Temple") and eldrazi and late:
            v += 2.5
        if (card.name == "Nykthos, Shrine to Nyx"
                and devotion(self, "G") >= 3):
            v += 1.5
        return v

    def on_your_creature_damaged(self, perm, n):
        """HEXHAVEN INVIGORATOR (§0z249; Scryfall, 2026-11-22): "Whenever
        this creature is dealt damage, you may search your library for up to
        that many land cards, put them onto the battlefield tapped, then
        shuffle." Called by the pod's combat (`opponents.
        your_creatures_damaged`) for each of your creatures it dealt `n`,
        after the deaths -- the trigger resolves even if this one died, as a
        triggered ability does. By name, so a Springheart copy (a token with
        its text) triggers too.

        THE PILOT'S CHOICES, said out loud: the `land_rank` order every land
        search here takes (a fetch first, then green, then untapped); "up
        to" stops where the decking guard would (`draw_is_safe`, as Genesis
        Wave's reveal); with nothing to take, "you may" declines, and so no
        shuffle. The lands enter as one event, then each landfall (CR
        603.6a), as Animist's Awakening's do."""
        if perm.card.name != "Hexhaven Invigorator":
            return
        self.m["hexhaven_triggers"] += 1
        self.m["hexhaven_damage"] += n
        take = []
        for c in sorted((c for c in self.library if c.is_land),
                        key=self.land_rank, reverse=True):
            if len(take) >= n or not draw_is_safe(self, len(take) + 1):
                break
            take.append(c)
        if not take:
            return
        for c in take:
            remove_card(self.library, c)
        for c in take:
            self.make_permanent(c, sick=False, tapped=True)
        self.searched()
        for c in take:
            self.land_entered(c, played=False)
        self.m["hexhaven_lands"] += len(take)

    def realms_uncharted(self):
        """REALMS UNCHARTED: "Search your library for up to four land cards
        with different names and reveal them. An opponent chooses two of
        those cards. Put the chosen cards into your graveyard and the rest
        into your hand. Then shuffle." (§0z153, `realms_text`; it was two
        Forests to hand.) You take the four `realms_value` ranks highest, of
        different names -- also the best reply to the opponent, who bins the
        two you value most (the owner, 2026-10-22); you keep the other two."""
        lands, seen = [], set()
        for c in sorted((c for c in self.library if c.is_land),
                        key=self.realms_value, reverse=True):
            if c.name not in seen:
                seen.add(c.name)
                lands.append(c)
            if len(lands) == 4:
                break
        for c in lands:
            remove_card(self.library, c)
        ranked = sorted(lands, key=self.realms_value, reverse=True)
        self.graveyard.extend(ranked[:2])
        self.hand.extend(ranked[2:])
        self.m["realms_binned"] += len(ranked[:2])
        self.searched()

    def sylvan_scrying(self):
        """SYLVAN SCRYING (item 24 change 4; was KNOWN_BLIND), verified
        against Scryfall 2026-10-14: "Search your library for a land card,
        reveal it, put it into your hand, then shuffle." The land is
        `land_rank`'s."""
        pick = tutor_take(self, [c for c in self.library if c.is_land],
                          "sylvan_scrying")
        if pick is not None:
            self.hand.append(pick)

    def land_death_pays(self) -> bool:
        """§0z260: is a land of yours dying worth something now? With Titania
        each is a 5/3; with the graveyard playable (`yard_land_access`) it is
        a land to replay -- a landfall trigger for a spare drop. Neither, and
        a sacrificed land is only a land lost."""
        return (self.has("Titania, Protector of Argoth")
                or self.yard_land_access())

    def utility_land_step(self) -> None:
        """§0z260 -- the utility lands' abilities, after combat, from spare
        mana (Scryfall, 2026-11-25):

          Strip Mine "{T}, Sacrifice this land: Destroy target land."
          Wasteland "... Destroy target nonbasic land."
          Ghost Quarter "... Destroy target land. Its controller may search
            their library for a basic land card, put it onto the battlefield,
            then shuffle."
          Tectonic Edge "{1}, {T}, Sacrifice ...: Destroy target nonbasic
            land. Activate only if an opponent controls four or more lands."
          Dust Bowl "{3}, {T}, Sacrifice a land: Destroy target nonbasic land."
          Buried Ruin "{2}, {T}, Sacrifice this land: Return target artifact
            card from your graveyard to your hand."

        THE PILOT'S RULES, said out loud, each a judgement:
        - the land-count floor Cryptic Caves uses (`cryptic_caves_min_lands`,
          6, or a recursion card out), so a sacrifice never cuts the mana;
        - a land-destroyer is used only when a land death pays
          (`land_death_pays`: Titania, or the graveyard playable) -- its
          target is an OPPONENT's land (`pod_permanents.destroy_land`,
          §0z344);
        - but Ghost Quarter targets YOUR OWN basic when a basic is left to
          find: two land deaths and a basic onto the battlefield, a landfall
          trigger, for one land fewer -- what an Azusa pilot uses it for;
        - Dust Bowl sacrifices the land a pilot misses least (Crop Rotation's
          rule: tapped, then not a creature, then the lowest `land_rank`);
        - Buried Ruin returns the artifact with the highest priority, whenever
          one is in the graveyard -- it needs no land-death payoff.
        Each switch counts its reach in both legs (`*_ready`)."""
        recursion = (self.has("Crucible of Worlds")
                     or self.has("Ramunap Excavator")
                     or self.has("Ancient Greenwarden"))
        floor = self.cfg.get("cryptic_caves_min_lands", 6)
        pays = self.land_death_pays()
        # Only the lands named below act, so the rest of the board is not
        # walked (a speedup: on a token board the land count below was
        # taken once per untapped token). Same games: a permanent that is
        # not one of these did nothing in the loop but, at most, end it.
        if not any(self.has(n) for n in UTILITY_LANDS):
            return
        for pm in list(self.board):
            name = pm.card.name
            if name not in UTILITY_LANDS:
                continue
            if pm.tapped or pm not in self.board:
                continue
            n_lands = sum(1 for p in self.board if p.card.is_land)
            if not (recursion or n_lands >= floor):
                return                       # re-read after each sacrifice
            if name in SAC_DESTROY_LANDS and pays:
                cost, targets = SAC_DESTROY_LANDS[name]
                if name == "Tectonic Edge" and not any(
                        (row := OPP.pod_mana_row(self, o,
                                                 max(0, OPP.pod_turn(self) - 1)))
                        is not None and row.lands >= 4
                        for o in OPP.living(self)):
                    continue                 # its printed condition
                if not self.utility_pay(pm, cost):
                    continue
                self.m["strip_lands_ready"] += 1
                if not self.cfg.get("strip_lands", True):
                    continue
                self.utility_spend(pm, cost)
                self.board.remove(pm)
                self.land_died(pm.card)
                self.m["utility_land_sacs"] += 1
                if name == "Ghost Quarter":
                    # At an opponent it is a basic for its land: nothing.
                    self.ghost_quarter_own()
                else:
                    PP.destroy_land(self, targets == "nonbasic")
            elif name == "Dust Bowl" and pays:
                others = [p for p in self.board if p.card.is_land
                          and p is not pm and not p.is_token]
                if not others or not self.utility_pay(pm, {"gen": 3}):
                    continue
                self.m["dust_bowl_ready"] += 1
                if not self.cfg.get("dust_bowl_sac", True):
                    continue
                self.utility_spend(pm, {"gen": 3})
                pm.tapped = True
                sac = min(others, key=lambda p: (not p.tapped,
                                                 p.card.is_creature,
                                                 self.land_rank(p.card)))
                self.board.remove(sac)
                self.land_died(sac.card)
                PP.destroy_land(self, True)
                self.m["dust_bowl_sacs"] += 1
            elif name == "Scavenger Grounds":
                self.grounds_step(pm)
            elif name == "Buried Ruin":
                arts = [c for c in self.graveyard
                        if "Artifact" in c.types and not c.is_land]
                if not arts or not self.utility_pay(pm, {"gen": 2}):
                    continue
                self.m["buried_ruin_ready"] += 1
                if not self.cfg.get("buried_ruin", True):
                    continue
                self.utility_spend(pm, {"gen": 2})
                self.board.remove(pm)
                self.land_died(pm.card)
                best = max(arts, key=lambda c: (c.priority, c.mv))
                remove_card(self.graveyard, best)
                self.hand.append(best)
                self.m["buried_ruin_returns"] += 1

    def grounds_step(self, pm) -> None:
        """SCAVENGER GROUNDS: "{2}, {T}, Sacrifice a Desert: Exile all
        graveyards." THE PILOT'S RULE (`grounds_yard_mv`, 15): when the
        opponents' graveyards hold that much mana value of creatures, and
        your own holds nothing you are about to use (§0z400)."""
        theirs = sum(c.mv for o in OPP.living(self) for c in o.deck.graveyard
                     if c.kind == "creature")
        if theirs < self.cfg.get("grounds_yard_mv", 15):
            return
        if self.yard_land_access() and any(c.is_land for c in self.graveyard):
            return
        if any(c.name in ("Eternal Witness", "Splendid Reclamation",
                          "Titania, Protector of Argoth") for c in self.hand):
            return
        if not self.utility_pay(pm, {"gen": 2}):
            return
        self.utility_spend(pm, {"gen": 2})
        self.board.remove(pm)
        self.land_died(pm.card)
        while OPP.exile_a_graveyard(self):
            pass
        self.graveyard.clear()
        self.m["grounds_exiles"] += 1

    def homeward_step(self) -> None:
        """HOMEWARD PATH: "{T}: Each player gains control of all creatures
        they own." Used whenever an opponent holds one of yours (§0z400)."""
        path = next((p for p in self.board if p.card.name == "Homeward Path"
                     and not p.tapped), None)
        if path is None:
            return
        mine = [(o, b) for o in OPP.living(self)
                for b in OPP.pod_bodies(self, o)
                if b.card is not None and b.card.taken
                and b.card.owner is None]
        if not mine:
            return
        path.tapped = True
        for o, b in mine:
            at = next(k for k, x in enumerate(o.bodies) if x is b)
            getattr(o, "pt_base", {}).pop(id(b), None)
            OPP._body_leaves(o, at)
            TH.give_back(self, b.card)
            self.m["homeward_returns"] += 1

    def utility_pay(self, pm, cost) -> bool:
        """Can the mana pay `cost` with `pm` tapping for its own {T} (it is
        part of the cost, so it cannot also pay -- §0z135)?"""
        if not cost:
            return True
        units = self.available_mana()
        if not self.cfg.get("land_pays_own_activation", False):
            backwoods_pool(units, pm)
        return can_pay(cost, units) is not None

    def utility_spend(self, pm, cost) -> None:
        if not cost:
            return
        units = self.available_mana()
        if not self.cfg.get("land_pays_own_activation", False):
            backwoods_pool(units, pm)
        pay = can_pay(cost, units)
        self.pay_from(cost, units, pay)

    def ghost_quarter_own(self) -> None:
        """Ghost Quarter at your own basic: it dies, and you may search for a
        basic and put it onto the battlefield (untapped -- the text does not
        say tapped), then shuffle. Only when a basic is left to find; else
        its target is an opponent's land (not modelled)."""
        own = [p for p in self.board if p.card.is_land and p.card.name == "Forest"
               and not p.is_token]
        find = next((c for c in self.library
                     if c.is_land and c.name == "Forest"), None)
        if not own or find is None:
            return
        target = min(own, key=lambda p: not p.tapped)   # a tapped one first
        self.board.remove(target)
        self.land_died(target.card)
        remove_card(self.library, find)
        self.make_permanent(find, sick=False)
        self.land_entered(find, played=False)
        self.searched()
        self.m["ghost_quarter_basics"] += 1

    crop_card = Card(name="Crop Rotation", types=frozenset({"Instant"}),
                     cost={"G": 1})

    def crop_rotation(self):
        """CROP ROTATION (item 24 change 4; was KNOWN_BLIND), verified
        against Scryfall 2026-10-14: "As an additional cost to cast this
        spell, sacrifice a land. Search your library for a land card, put
        that card onto the battlefield, then shuffle."

        THE SACRIFICE is the land a pilot misses least: a TAPPED one (its mana
        is already spent -- the {G} may come from the land itself), then the
        lowest `land_rank`. It dies as a land (`land_died`: the graveyard,
        Titania). THE FIND is `land_rank`'s, onto the battlefield untapped
        unless it enters tapped; it is a landfall trigger, and a fetch found
        this way is cracked at once, as `land_step` cracks a played one.
        The sacrifice is the cost (`pay_sacrifice`, §0z400). The removal half
        (Strip Mine, Dust Bowl) is `utility_land_step`'s (§0z344)."""
        if self.paid_cost is None:          # not cast: the cost is owed
            if not self.can_pay_sacrifice(self.crop_card):
                return
            self.pay_sacrifice(self.crop_card)
        self.paid_cost = None
        pick = tutor_take(self, [c for c in self.library if c.is_land],
                          "crop_rotation")
        if pick is None:
            return
        self.make_permanent(pick, sick=False, tapped=bool(pick.tapped))
        self.land_entered(pick, played=False)
        if pick.script in FETCH_SCRIPTS:
            self.crack_fetch(pick)

    def elder_step(self, spare=False) -> None:
        """YAVIMAYA ELDER: "{2}, Sacrifice this creature: Draw a card", and
        dying is two basics to hand (§0z399: only the death was read, and
        nothing here made it die). THE POLICY: before the land drops when the
        hand holds fewer lands than drops -- the two Forests pay the {2} back
        -- and otherwise on mana the turn left (`spare`)."""
        for p in [p for p in self.board if p.card.name == "Yavimaya Elder"]:
            lands = sum(1 for c in self.hand if c.is_land)
            if not spare and lands >= (self.land_drops_for_turn()
                                       - self.land_drops_used):
                return
            if not draw_is_safe(self, 1) or not self.pay({"gen": 2}):
                return
            self.board.remove(p)
            if not p.is_token:
                self.graveyard.append(p.card)
            self.m["creatures_sacrificed"] += 1
            self.on_creature_death(1, p)
            self.draw(1)
            self.m["elder_sacrifices"] += 1

    def stone_step(self) -> None:
        """OBLIVION STONE: "{5}, {T}, Sacrifice this artifact: Destroy each
        nonland permanent without a fate counter on it." (§0z399; no line read
        it.) THE POLICY is the wipe gate's, asked as main phase 1 begins, so
        the turn rebuilds after it. The {4} fate counters are not modelled."""
        stone = next((p for p in self.board if p.card.name == "Oblivion Stone"
                      and not p.tapped), None)
        if stone is None or not OPP.should_cast_own_wipe(self, STONE_WIPE) \
                or not self.pay({"gen": 5}):
            return
        self.board.remove(stone)
        self.graveyard.append(stone.card)
        OPP.resolve_own_wipe(self)
        OPP.wipe_permanents(self, None, scope="nonland")
        for p in [p for p in self.board
                  if not p.card.is_land and not p.card.is_creature]:
            OPP.destroy(self, p, destroys=True)
        self.m["stone_wipes"] += 1

    def rude_step(self) -> bool:
        """RUDE AWAKENING, cast as Sylvan Awakening is (§0z398, §0z399). It was
        cast in its place in the order, and the spells after it tapped the
        lands it had just animated. AS AN ATTACK: entwined, before the turn's
        spells, when every land that can attack makes a kill
        (`awakening_need`). AS A RITUAL: with more spells in hand than mana,
        the lands are tapped first, and their mana floats while it untaps
        them. True when it was the attack."""
        card = next((c for c in self.hand if c.name == "Rude Awakening"), None)
        if card is None or self.cfg.get("awakening_policy",
                                        "strike") != "strike":
            return False
        units = self.available_mana()
        both = dict(self.cost_of(card))
        both["gen"], both["G"] = both.get("gen", 0) + 2, both.get("G", 0) + 1
        self.rude_mode = None
        if can_pay(both, units) is not None:
            lands = [p for p in self.board
                     if p.card.is_land and not p.card.is_creature and not p.sick]
            bodies = [p for p in self.board if p.card.is_creature
                      and not p.tapped and not p.sick]
            if self.swing_kills(bodies, lands, 2, haste=False):
                self.rude_mode = "both"
        wants = sum(sum(self.cost_of(c).values()) for c in self.hand
                    if not c.is_land and c is not card)
        pay = can_pay(self.cost_of(card), units)
        if self.rude_mode is None:
            if pay is None or wants <= len(units) - 5 or len(units) < 8:
                return False
            self.rude_mode = "untap"
            for i, o in enumerate(units.owners):
                if i not in set(pay) and getattr(
                        getattr(o, "card", None), "is_land", False):
                    o.tapped = True
                    self.bonus_mana.append(FloatingMana(units[i]))
        n, attack = self.m["rude_awakenings"], self.rude_mode == "both"
        self.main_phase(only=("Rude Awakening",))
        self.rude_mode = None                  # countered, it was not read
        return attack and self.m["rude_awakenings"] > n

    def swing_kills(self, bodies, lands, size, haste) -> bool:
        """Would `lands` as size/size creatures kill somebody `bodies` alone
        would not, and leave one opponent at most (`awakening_need`)?"""
        m = dict(self.m)
        alone = self.can_kill(bodies)
        self.animations.append({
            "power": size, "toughness": size, "haste": haste,
            "trample": False, "indestructible": True, "reach": True,
            "through_pod_round": True, "permanent": False,
            "expires_turn": self.turn, "source": "asked",
            "targets": {id(p): p for p in lands}})
        try:
            swing = self.can_kill(bodies + lands)
        finally:
            self.animations.pop()
            self.m.clear()
            self.m.update(m)
        return swing > alone and (
            self.cfg.get("awakening_need", "final") == "kill"
            or len(OPP.living(self)) <= 2)

    def land_drops_for_turn(self):
        n = 1
        if self.commander_cast:
            n += 2
        if self.has("Exploration"):
            n += 1
        if self.has("Oracle of Mul Daya"):
            n += 1
        if self.has("Wayward Swordtooth"):
            n += 1          # the blessing is for attacking and blocking only
        if self.has("Case of the Locked Hothouse"):
            n += 1          # "an additional land on each of your turns" --
                            # unconditional, NOT gated on being solved
        if self.cauldron_live():
            n += 1          # Storm Cauldron: "Each player may play an
                            # additional land during each of their turns."
        n += self.journey_drops         # Journey of Discovery, §0z253
        return n

    def landfall_bodies(self) -> bool:
        """Does a land entering make a creature token right now?"""
        return any(self.has(n) for n in (
            "Greensleeves, Maro-Sorcerer", "Mole Man, Moloid Master",
            "Springheart Nantuko", "Scute Swarm", "Avenger of Zendikar"))

    def cauldron_live(self) -> bool:
        """STORM CAULDRON, verified against Scryfall 2026-10-14: "Each player
        may play an additional land during each of their turns. Whenever a
        land is tapped for mana, return it to its owner's hand." (§0z135)

        In this deck it is an engine: a land tapped for mana comes back to
        hand and a spare land drop replays it -- one more mana and one more
        landfall trigger a drop. The land step already interleaves "play a
        land, cast what it paid for", so a land returned mid-turn is replayed
        by the drops left. THE POD'S HALF IS NOT MODELLED (their lands bounce
        too, and they get the extra drop; the pod has no mana, §4) -- it slows
        them, so this is a floor. Two pilot rules, said out loud: a TOKEN land
        is not tapped for mana under it (it would cease to exist), nor is an
        Ashaya creature-land (the creature would go back to hand), in
        `land_mana_live` and `creature_land_mana`. The old blank's switch is
        removed (§0z335)."""
        return self.has("Storm Cauldron")

    def land_tapped_for_mana(self, p) -> None:
        """`engine.on_mana_tap`'s hook: queue a LAND for Storm Cauldron."""
        card = getattr(p, "card", None)
        if card is not None and card.is_land and self.cauldron_live():
            self.__dict__.setdefault("cauldron_queue", []).append(p)

    def cauldron_flush(self) -> None:
        """Storm Cauldron's queued triggers resolve: each land tapped for
        mana returns to hand. A TRIGGER, so it resolves after the spell or
        activation the mana paid for -- a land SACRIFICED as part of that
        cost (Scene of the Crime's draw, Cryptic Caves) is gone by then and
        the trigger does nothing. Run at the pilot's next decision: the next
        payment (`available_mana`), the next land drop (`playable_lands`),
        and before the pod's turn."""
        queue = self.__dict__.pop("cauldron_queue", None)
        for p in queue or ():
            # BY IDENTITY: two tapped Forests are equal permanents, and the
            # one that was tapped is the one that returns.
            at = next((i for i, q in enumerate(self.board) if q is p), None)
            if at is None:
                continue
            self.board.pop(at)
            if not p.is_token:
                self.hand.append(p.card)
            self.m["cauldron_returns"] += 1

    def playable_lands(self):
        """Everywhere this deck can play a land FROM, this turn: hand, the
        top of the library (Augur of Autumn / Courser of Kruphix / Oracle of
        Mul Daya), and the graveyard (Ramunap Excavator / Crucible of
        Worlds). Returns (card, zone) pairs."""
        self.cauldron_flush()          # §0z135
        out = [(c, "hand") for c in self.hand if c.is_land]
        if self.library and self.library[-1].is_land and self.top_access():
            out.append((self.library[-1], "library"))
        if self.yard_land_access():
            out += [(c, "graveyard") for c in self.graveyard if c.is_land]
        return out

    def cant_block(self, perm) -> bool:
        """`opponents.your_blockers`' hook: WAYWARD SWORDTOOTH "can't attack or
        block unless you have the city's blessing" (§0z399)."""
        if perm.card.name != "Wayward Swordtooth":
            return False
        self.ascended = self.ascended or len(self.board) >= 10
        return not self.ascended

    def yard_land_access(self):
        """Can you play lands from your graveyard right now? A BOOLEAN over
        six cards, which is the redundancy Mole Man's half of the text runs
        into (§0z101): with Crucible or Ramunap out it adds nothing. One
        method, read by `playable_lands` and by the Moloids' mill policy, so
        the two cannot disagree (§0u)."""
        return (self.has("Ramunap Excavator") or self.has("Crucible of Worlds")
                or self.has("Conduit of Worlds")
                or self.has("Ancient Greenwarden")
                or self.has("Walk-In Closet // Forgotten Cellar")
                or self.has("Mole Man, Moloid Master"))

    def top_access(self):
        """Can you play a land off the top of your library right now?

        Case of the Locked Hothouse grants this only once SOLVED (seven or
        more lands), which is why it is not a bare `has` like the other three
        -- an unsolved Case is a land drop and nothing else. `solved` is
        maintained in `end_step`, where the card says to check it.
        """
        return (self.has("Augur of Autumn") or self.has("Courser of Kruphix")
                or self.has("Oracle of Mul Daya")
                or self.has("Ka-Zar of the Savage Land")
                # "You may play lands and cast Bird spells from the top of your
                # library." The Bird half is worth nothing in a list whose only
                # Bird is the Chocobo itself; the land half is this, and it is
                # a FIFTH source of the same boolean -- which is the redundancy
                # Ka-Zar's own entry was staged in spite of (§0z3).
                or self.has("Traveling Chocobo")
                # Captain Pike (candidate, 2026-10-23): "You may play lands
                # from the top of your library." The same boolean again.
                or self.has("Captain Pike, Fullness of Time")
                or (self.has("Case of the Locked Hothouse")
                    and self.hothouse_solved))

    def choose_land(self, options):
        """Which land to play, and from where. The preference order is this
        deck's, not a generic one.

        1. A FETCH LAND FROM THE GRAVEYARD, when top-of-library access is live
           and the top card is NOT a land. Cracking it searches and then
           SHUFFLES, which re-rolls a dead top card into a fresh look -- and
           it costs no card at all, because the fetch is already in the yard.
           It is also the densest drop available: two landfall triggers (the
           fetch itself, then what it finds) plus a land-to-graveyard event
           for Titania, for one land drop. Needs multiple drops a turn to be
           worth it, which is exactly what this commander does.
        2. A LAND FROM THE TOP OF THE LIBRARY. Free: the hand land keeps, and
           playing off the top is the whole reason Courser / Augur / Oracle
           are card advantage rather than a scry.
        3. ANY OTHER LAND FROM THE GRAVEYARD -- also free relative to hand.
        4. A LAND FROM HAND, last, because it is the only one that costs a
           real card.

        Within a zone a fetch outranks a plain land: two landfall triggers
        instead of one.

        THE OLD RULE WAS `max(options, key=mv)`, AND IT WAS BACKWARDS. Every
        land has mana value 0, so the key was constant, `max` returned the
        first option, and `playable_lands` builds the hand first -- so the
        engine played hand lands until the hand was empty and only then
        touched the top of the library or the graveyard.
        """
        if not options:
            return None
        top_live = self.top_access()
        top_is_land = bool(self.library) and self.library[-1].is_land
        if top_live and not top_is_land:
            for c, z in options:
                if z == "graveyard" and c.script in FETCH_SCRIPTS:
                    self.m["reroll_fetches"] += 1
                    return c, z
        for want in ("library", "graveyard", "hand"):
            picks = [(c, z) for c, z in options if z == want]
            if picks:
                picks.sort(key=lambda it: it[0].script not in FETCH_SCRIPTS)
                return picks[0]
        return None

    def quirion_ranger_bounce(self) -> bool:
        """QUIRION RANGER, verified against Scryfall 2026-10-13: "Return a
        Forest you control to its owner's hand: Untap target creature.
        Activate only once each turn." KNOWN_BLIND until item 24, as "untaps a
        target creature once a turn for no modelled payoff" -- but the COST is
        the payoff in this deck: a Forest back in hand is a land drop this
        deck has spare, so it is replayed for a landfall trigger and, when
        the Forest returned was already tapped, one more {G}.

        THE POLICY, said out loud: only when a land drop is left and nothing
        else is playable, once a turn, returning a TAPPED Forest if there is
        one (the mana line), else an untapped one (landfall alone). Never a
        token (it would cease to exist) nor a creature-land (Ashaya's or an
        animated one: a body). The untap is spent on the Ranger: this list
        has no creature with a {T} ability that pays. Untapping an attacker
        to block on the pod's turn is not used, a floor since A2 lets your
        untapped creatures block (§0z199; item 46 corrected "your creatures
        never block"). The old blank's switch is removed (§0z335)."""
        if (not self.has("Quirion Ranger")
                or getattr(self, "quirion_turn", None) == self.quirion_key()):
            return False
        pool = [p for p in self.board
                if p.card.is_land and is_forest(p.card) and not p.is_token
                and not p.card.is_creature
                and self.animation_of(p) is None]
        if not pool:
            return False
        pick = max(pool, key=lambda p: (p.tapped, p.card.name == "Forest"))
        self.board.remove(pick)
        self.hand.append(pick.card)
        self.quirion_turn = self.quirion_key()
        self.m["quirion_bounces"] += 1
        self.m["quirion_tapped_bounces"] += int(pick.tapped)
        return True

    def return_pick(self, pool):
        """ETERNAL WITNESS and REGROWTH's "return target card from your
        graveyard to your hand" (§0z277; the owner, 2026-11-27, Tier 4
        item 15: "lets try highest winrate card instead of highest CMC").
        The nonland card with the highest T20 win-rate row in azusa's
        table (`decks/_return_rank.py`, GENERATED from the ablation cache);
        a card with no row (one staged since the table) after every card
        with one, by mana value; a land only when no nonland is there, as
        before. `return_by_row=False` is the old rule, the highest mana
        value. Both picks are made, so the reach is counted in both legs."""
        from edhmc.decks._return_rank import RANK
        rank = RANK.get("azusa", {})

        def by_row(c):
            r = rank.get(c.name)
            return (not c.is_land, r is not None,
                    r if r is not None else 0.0, c.mv)
        new = max(pool, key=by_row)
        old = max(pool, key=lambda c: c.mv)
        self.m["return_rule_differs"] += int(new is not old)   # the reach
        return new if self.cfg.get("return_by_row", True) else old

    def ranger_loop(self) -> int:
        """ASHAYA + QUIRION RANGER (§0z386). Ashaya makes every nontoken
        creature you control a Forest, the Ranger too: "Return a Forest you
        control to its owner's hand: Untap target creature." Return the
        Ranger, untap a creature, tap it for {G} (305.6), cast the Ranger
        with that {G}. She enters as a land, so each pass is a landfall, and
        as a new object (400.7), so "only once each turn" starts again.

        THE POLICY, said: at the end of either main phase, `ranger_loop_cap`
        (40) passes -- "as many as it takes", 0 never loops -- if a
        landfall payoff is out (LOOP_PAYOFFS). The creature tapped is the one
        of least power that is not summoning sick (302.6), so the best
        attacker keeps attacking. Each cast is a spell the pod may counter,
        and the pod may answer the combo before the first pass (A6, §0z221)."""
        n = 0
        while self.result is None and n < self.cfg.get("ranger_loop_cap", 40):
            if (not self.ashaya_lands() or self.cauldron_live()
                    or not any(self.has(c) for c in LOOP_PAYOFFS)
                    or not draw_is_safe(self, 1)):
                break
            ranger = next((p for p in self.board if not p.is_token
                           and p.card.name == "Quirion Ranger"), None)
            pool = [p for p in self.board if self.is_creature_land(p)
                    and not p.sick and p is not ranger
                    and (not p.card.mana_ability
                         or "G" in p.card.produces)]
            if (ranger is None or not pool
                    or (n == 0 and getattr(self, "quirion_turn", None)
                        == self.quirion_key())
                    or self.cost_of(ranger.card) != {"G": 1}):
                break
            helper = min(pool, key=self.power_of)
            if n == 0:
                pieces = [ranger] + [p for p in self.board if p.card.name
                                     == "Ashaya, Soul of the Wild"]
                OPP.held_answer_window(self, "combo", pieces=pieces)
                if any(p not in self.board for p in pieces + [helper]):
                    break
            self.board.remove(ranger)
            helper.tapped = True              # untapped by her, tapped for {G}
            self.m["mana_spent"] += 1
            idx = self.spells_this_turn
            self.spells_this_turn += 1
            n += 1
            self.spell_cast(ranger.card)
            if OPP.countered(self, ranger.card, idx):
                self.spell_countered(ranger.card)
                break
            self.resolve(ranger.card)
        self.m["ranger_loops"] += n
        return n

    def quirion_key(self):
        """"Activate only once each turn": your turn, or the pod seat's
        whose turn it is (§0z275) -- every opponent's turn is a turn."""
        return (self.turn, getattr(self, "pod_seat", None))

    def quirion_block_untap(self, i: int) -> bool:
        """QUIRION RANGER on opponent `i`'s turn (§0z275, Tier 4 item 19):
        "Return a Forest you control to its owner's hand: Untap target
        creature. Activate only once each turn." Your creature that tapped
        to attack does not block on the pod's turns (§0z184); the Ranger
        untaps one.

        THE POLICY, said: at that opponent's upkeep, once its combat is
        live (`first_attack_turn`) and it has a combat body, untap your
        tapped creature with the most toughness (then power), returning a
        Forest that is ALREADY TAPPED -- it makes no mana until your untap
        either way, and comes back as a land drop and a landfall on your
        turn. Never an untapped Forest (the mana held for your responses),
        a token, or a land that is a creature. `quirion_block=False` is
        the old rule (never on the pod's turn)."""
        if (not self.has("Quirion Ranger")
                or getattr(self, "quirion_turn", None) == self.quirion_key()
                or not OPP.you_block_on(self)
                or OPP.pod_turn(self) < OPP.first_attack(self)):
            return False
        o = self.opponents[i]
        if not o.alive or not OPP.combat_bodies(OPP.pod_bodies(self, o)):
            return False
        tapped = [p for p in self.board if p.tapped
                  and OPP.is_creature_now(self, p) and not p.card.is_land]
        forests = [p for p in self.board
                   if p.card.is_land and is_forest(p.card) and p.tapped
                   and not p.is_token and not p.card.is_creature
                   and self.animation_of(p) is None]
        if not tapped or not forests:
            return False
        self.m["quirion_block_seen"] += 1           # the reach, either rule
        if not self.cfg.get("quirion_block", True):
            return False
        target = max(tapped, key=lambda p: (self.toughness_of(p),
                                            self.power_of(p)))
        pick = forests[0]
        self.board.remove(pick)
        self.hand.append(pick.card)
        target.tapped = False
        self.quirion_turn = self.quirion_key()
        self.m["quirion_block_untaps"] += 1
        return True

    def crack_idle_fetches(self) -> None:
        """A fetchland that came in some other way than your land drop --
        Animist's Awakening, Genesis Wave, Nissa, Titania, Hexhaven -- is
        cracked at the next land step it stands untapped (§0z389). Only a
        played one ever was, so the rest sat there for the game making no
        mana."""
        for p in [p for p in self.board
                  if p.card.script in FETCH_SCRIPTS and not p.tapped]:
            if any(q is p for q in self.board):
                self.m["idle_fetches"] += 1
                self.crack_fetch(p.card)

    def titan_shuffle(self) -> None:
        """KOZILEK, BUTCHER OF TRUTH and ULAMOG, THE INFINITE GYRE: "When
        this is put into a graveyard from anywhere, its owner shuffles their
        graveyard into their library" (§0z389). Asked after each spell and
        combat and before each cast (§0z400)."""
        if not any(c.name in ELDRAZI_TITANS for c in self.graveyard):
            return
        self.library += self.graveyard
        self.graveyard = []
        self.shuffle_library()
        self.m["titan_shuffles"] += 1

    def greater_good_step(self) -> None:
        """GREATER GOOD on your own turn (§0z389): "Sacrifice a creature: Draw
        cards equal to the sacrificed creature's power, then discard three
        cards." After combat, as often as it pays (§0z400): a creature of
        power `greater_good_min` or more (99: never), a token before a card,
        while the hand holds `greater_good_hand` cards or fewer."""
        while self.has("Greater Good") \
                and len(self.hand) <= self.cfg.get("greater_good_hand", 3):
            floor = self.cfg.get("greater_good_min", 6)
            food = [p for p in self.board
                    if p.card.is_creature and not p.card.is_land
                    and p.card is not self.commander
                    and self.power_of(p) >= floor
                    and draw_is_safe(self, self.power_of(p))]
            if not food:
                return
            victim = min(food, key=lambda p: (not p.is_token, self.power_of(p)))
            n = self.power_of(victim)
            OPP.destroy(self, victim, destroys=False)
            self.m["creatures_sacrificed"] += 1
            self.draw(n)
            for c in EN.want_order(self, self.hand)[::-1][:3]:
                remove_card(self.hand, c)
                EN.put_discarded(self, c)
            self.titan_shuffle()
            self.m["greater_good_turns"] += 1
            self.m["greater_good_cards"] += n

    def land_step(self):
        self.crack_idle_fetches()
        self.land_drops = self.land_drops_for_turn()
        # Re-read every drop: Exploration, Oracle or Azusa can arrive between
        # two of them (§0z400).
        while self.land_drops_used < (drops := self.land_drops_for_turn()):
            self.land_drops = max(self.land_drops, drops)
            options = self.playable_lands()
            choice = self.choose_land(options)
            if choice is None and self.quirion_ranger_bounce():
                choice = self.choose_land(self.playable_lands())
            if choice is None:
                break
            card, zone = choice
            # A LAND DROP IS OPTIONAL, AND HORN OF GREED'S DRAW IS NOT. With
            # the Horn out, playing a land draws, so a pilot one card from an
            # empty library stops playing lands (queued item 17). This was
            # 24 of azusa's 28 decking losses once the optional draws were
            # guarded. A land played off the top costs that card as well.
            horn = self.count("Horn of Greed")
            if horn and not draw_is_safe(self, horn + (zone == "library")):
                break
            self.m[f"lands_from_{zone}"] += 1
            if zone == "hand":
                remove_card(self.hand, card)
            elif zone == "library":
                self.library.pop()
            else:
                remove_card(self.graveyard, card)
            self.land_drops_used += 1
            self.m["lands_played"] += 1
            # A LAND IS DEPLOYED HERE AND NEVER GOES THROUGH resolve(), so the
            # watch counters have to be set here too or every land candidate
            # reports P(deploy) = 0.000 and test_card_resolved = 0 -- which
            # reads as "the card never arrived" when it arrived every game.
            # Found 2026-09-10 measuring War Room and Castle Garenbrig, the
            # first land candidates to go through candidates.py.
            if card.name in self.cfg.get("watch", ()):
                self.m["cast_test_card"] = 1
                self.m["test_card_turn"] = min(self.m["test_card_turn"],
                                               self.turn)
            # CASTLE GARENBRIG: "This land enters tapped unless you control a
            # Forest." Conditional, so `Card.tapped` cannot carry it -- the
            # module has tapped=False and the condition is applied here, which
            # is also why audit_cards.py's `unless` rule passes it rather than
            # flagging it as an untapped tapped-land. In a list with 21 Forests
            # the condition is met nearly always, and "nearly" is the point:
            # modelling it as unconditionally untapped would be a small free
            # gift, and as unconditionally tapped a large false cost.
            tapped = card.tapped
            if card.name == "Castle Garenbrig" and not self.forests():
                tapped = True
            self.make_permanent(card, sick=False, tapped=tapped)
            self.land_entered(card, played=True)
            if card.script in FETCH_SCRIPTS:
                self.crack_fetch(card)
            # INTERLEAVE: play a land, THEN deploy anything it just paid for,
            # then play the next one. A one-shot enabler phase before any land
            # is played cannot cast a two-mana Lotus Cobra on turn two -- the
            # mana for it comes from the land drop itself. With multiple drops
            # a turn this is the difference between Cobra seeing none of them
            # and seeing all but the first. Enablers only, so this cannot turn
            # into the whole main phase running mid-land-step.
            if self.land_drops_used < self.land_drops_for_turn():
                self.main_phase(enablers_only=True)

    # -- casting -----------------------------------------------------------

    def cost_of(self, card):
        cost = dict(card.cost)
        if card.name in ("Kozilek, Butcher of Truth", "Ulamog, the Infinite Gyre") \
                and self.has("Eye of Ugin"):
            cost["gen"] = max(0, cost.get("gen", 0) - 2)
        # ELDRAZI TEMPLE: "{T}: Add {C}. {T}: Add {C}{C}. Spend this mana only
        # to cast colorless Eldrazi spells or activate abilities of colorless
        # Eldrazi." (§0z115.) Its {C} is in the pool; the SECOND {C} it makes
        # for an Eldrazi is this {1} off -- while it is untapped, once a turn
        # (`eldrazi_temple_turn`). If the payment leaves the Temple untapped,
        # the other sources paid one less and its {C} is still there: the
        # same total. `eldrazi_temple` restores the plain {C}.
        if (card.name in ("Kozilek, Butcher of Truth",
                          "Ulamog, the Infinite Gyre")
                and self.eldrazi_temple_ready()):
            cost["gen"] = max(0, cost.get("gen", 0) - 1)
        elif card.name == "The Great Henge":
            # "This spell costs {X} less to cast, where X is the greatest power
            # among creatures you control." The reduction applies to the
            # GENERIC part only -- {G}{G} is always paid, which is why the card
            # is never free however big the board gets. `counts_as_creature`
            # rather than `card.is_creature` so an animated land counts, as it
            # legally does.
            best = max([self.power_of(p) for p in self.board
                        if self.counts_as_creature(p)] or [0])
            cost["gen"] = max(0, cost.get("gen", 0) - best)
        elif card.name == "Sapling Nursery":
            # "Affinity for Forests (This spell costs {1} less to cast for each
            # Forest you control.)" FOREST is the generated subtype set: in
            # this list that is the 20 basic Forests and Dryad Arbor, and NOT
            # Cavern of Souls or Nykthos however green they are.
            cost["gen"] = max(0, cost.get("gen", 0) - self.forests())
        return cost

    def forests(self):
        """Forests you control. A SUBTYPE, so it is read from the generated
        set rather than from Card.types -- see decks/_evasion.py.

        Ashaya's creature-lands are FORESTS specifically, not generic lands,
        so they count here as well as in `land_count`. Two live consumers,
        both flagged as floors in docs/COMP_RULES.md: Sapling Nursery's
        Affinity for Forests, and Nissa Who Shakes the World's "whenever you
        tap a Forest for mana".
        """
        return (sum(1 for p in self.board if is_forest(p.card))
                + len(self.creature_lands()))

    def resolve(self, card):
        """Resolve a spell, then fire the ETBs it queued (§0z212).

        A creature a tutor or Genesis Wave puts onto the battlefield triggers
        as it enters, and the trigger resolves AFTER the spell that put it
        there (CR 603.3) -- by then Chord, Finale or the Wave is in the
        graveyard and Green Sun's Zenith is shuffled away, so a tutored
        Eternal Witness can return the Chord that found it. `queue_etb` holds
        them while `_resolving`; this fires them when the outermost
        resolution ends."""
        outer = self._resolving
        self._resolving = True
        try:
            self._resolve(card)
        finally:
            self._resolving = outer
        if not outer:
            self.flush_etbs()
            self.titan_shuffle()

    def queue_etb(self, card, perm):
        """The ETB of a creature a tutor or Genesis Wave put in (§0z209 item
        3): queued while a spell resolves, fired at once otherwise -- a
        Woodland Bellower's own ETB tutoring from `flush_etbs`, or a
        Springheart copy's from a landfall trigger."""
        self.m["tutor_etbs"] += 1
        if self._resolving:
            self._etb_queue.append((card, perm))
        else:
            self.etb(card, perm, cast=False)

    def flush_etbs(self):
        while self._etb_queue:
            card, perm = self._etb_queue.pop(0)
            self.etb(card, perm, cast=False)

    def _resolve(self, card):
        if card.name in self.cfg.get("watch", ()):
            self.m["cast_test_card"] = 1
            self.m["test_card_turn"] = min(self.m["test_card_turn"], self.turn)

        if "wipe" in card.tags:
            OPP.resolve_own_wipe(self, spare_own="onesided" in card.tags,
                                 card=card)

        script = card.script
        if script == "draw3":
            self.draw(3)
        elif script == "regrowth1":
            if self.graveyard:
                best = self.return_pick(self.graveyard)      # §0z277
                remove_card(self.graveyard, best)
                self.hand.append(best)
        elif script == "splendid_reclamation":
            # "Return all land cards from your graveyard to the battlefield
            # tapped." Each one ENTERS, so each is its own landfall trigger --
            # which is the whole reason the card is in a Scute Swarm deck and
            # not a ramp deck.
            #
            # THE POOL IS SNAPSHOTTED AND THE ZONE IS LIVE (§0z19): every land
            # returned can trigger a payoff that touches the graveyard --
            # Titania reads land deaths, Springheart copies, Ancient
            # Greenwarden doubles every trigger. Iterating `self.graveyard`
            # directly while make_permanent mutates it is the exact defect
            # §0z19 found twice in one day, so the list is taken first and
            # each card re-checked for membership before it is moved.
            #
            # `played=False`: these are not land DROPS, so Horn of Greed and
            # Wayward Swordtooth do not see them -- the same distinction
            # land_entered()'s own docstring draws for Cultivate and fetches.
            pool = [c for c in self.graveyard if c.is_land]
            for c in pool:
                if c not in self.graveyard:
                    continue
                remove_card(self.graveyard, c)
                self.make_permanent(c, tapped=True)
                self.land_entered(c, played=False)
                self.m["reclaimed_lands"] += 1
        elif script == "loam":
            pool = [c for c in self.graveyard if c.is_land][:3]
            for c in pool:
                remove_card(self.graveyard, c)
                self.hand.append(c)
        elif (script == "realms_uncharted"
              and self.cfg.get("realms_text", True)):
            self.realms_uncharted()
        elif script == "journey_of_discovery":
            self.m["journey_resolved"] += 1
            self.journey_of_discovery()
        elif script in ("cultivate", "seek_horizon", "realms_uncharted"):
            n = {"cultivate": 2, "seek_horizon": 3,
                 "realms_uncharted": 2}[script]
            to_battlefield = 1 if script == "cultivate" else 0
            for _ in range(to_battlefield):
                land = next((c for c in self.library if c.is_land and c.name == "Forest"), None)
                if land is None:
                    break
                remove_card(self.library, land)
                self.make_permanent(land, sick=False, tapped=True)
                self.land_entered(land, played=False)
            for _ in range(n - to_battlefield):
                land = next((c for c in self.library if c.is_land and c.name == "Forest"), None)
                if land is None:
                    break
                remove_card(self.library, land)
                self.hand.append(land)
            self.searched()                  # "... then shuffle."
        elif script == "green_sun":
            if self.gsz_plan is not None:              # item 45, §0z248
                self.planned_tutor(self.gsz_plan, "gsz_x")
            else:
                self.tutor_creature(3)
        elif script == "chord_of_calling":
            if self.chord_plan is not None:
                self.chord_resolve(self.chord_plan)
            else:
                self.tutor_creature(4)
        elif script == "finale":
            # Finale of Devastation {X}{G}{G}: "Search your library AND/OR
            # GRAVEYARD for a creature card with mana value X or less and put
            # it onto the battlefield." Fixed X=6, the project's X-spell
            # convention (see wave()); the graveyard half is the real
            # difference from Green Sun's Zenith and is modelled. The X>=10
            # mode -- +X/+X and haste to the team -- is NOT: it needs twelve
            # mana, and pretending a fixed X of 6 sometimes reaches ten would
            # be inventing a number rather than approximating one.
            self.tutor_creature(6, include_graveyard=True)
        elif script == "return_wildspeaker":
            self.return_of_the_wildspeaker()
        elif script == "genesis_wave":
            self.wave(self.x_paid(card, "wave_x"), count=3)
        elif script == "animist":
            self.wave(self.x_paid(card, "animist_x"), lands_only=True)
        elif script == "nylea_land" and self.nylea_burns(card):
            pass
        elif script == "nylea_land":
            # "Search your library for up to X LAND cards" (§0z256): any
            # land, the best by `land_rank` (a fetch, then green, then
            # untapped) -- it took Forests only, the old rule (§0z335).
            # Recomputed per pick, so the X picks are X distinct cards.
            for _ in range(self.x_paid(card, "nylea_x")):
                land = self.nylea_pick()
                if land is None:
                    break
                remove_card(self.library, land)
                self.hand.append(land)
                self.m["nylea_lands"] += 1
                if land.name != "Forest":
                    self.m["nylea_nonforest"] += 1
            self.searched()
        elif script == "rude_awakening":
            self.rude_awakening()
        elif script == "sylvan_awakening":
            self.m["awakenings"] += 1
            # "UNTIL YOUR NEXT TURN, all lands you control become 2/2
            # Elemental creatures with reach, indestructible, and haste.
            # They're still lands." The duration is the whole difference
            # between this card and Rude Awakening's animate mode: these
            # lands are still creatures during the pod's round, so they
            # block. Haste is the other difference -- lands played this turn
            # are `sick` and only this card lets them attack anyway.
            self.animate_lands(2, 2, targets=self.your_lands(), haste=True,
                               reach=True, indestructible=True,
                               through_pod_round=True,
                               source="Sylvan Awakening")
            if self.cfg.get("land_animation") == "legacy":
                self.legacy_animation = True
        elif script == "momentous_fall":
            paid, self.paid_cost = self.paid_cost, None
            if paid is None:
                self.sac_for_value(momentous=True)
            else:
                self.draw(paid[0])
                self.gain_life(paid[1])
        elif script == "awaken_woods":
            # X COMES FROM THE CARD, and there is deliberately no knob. The
            # cost and the number of tokens are the SAME X: `cost` carries it
            # as generic mana and `x_pips` records how much of that is the X.
            # A cfg knob for the token count would be a second place to say one
            # thing (§0u), and the first sweep written that way measured "eight
            # tokens for the price of six" without anyone noticing -- the
            # deploy rate was identical at every X, which is the tell. Varying
            # X means varying the CARD; see diag_azusa_batch4.py's `awaken_at`.
            self.awaken_the_woods(card.x_pips)
        elif script == "archdruid_charm":
            self.archdruids_charm()
        elif card.name == "Sylvan Scrying":
            self.sylvan_scrying()
        elif card.name == "Crop Rotation":
            self.crop_rotation()

        if not card.is_permanent:
            if (script == "green_sun"
                    and self.cfg.get("gsz_shuffle", True)):
                # "Shuffle Green Sun's Zenith into its owner's library" --
                # never the graveyard, where Regrowth and Eternal Witness
                # could rebuy it (§0z118). Trostani's resolution, its own
                # stream so no other shuffle's draw moves.
                self.library.append(card)
                crn_shuffle(self, "gsz", self.library)
                self.m["gsz_shuffled"] += 1
                return
            self.graveyard.append(card)
            return

        perm = self.make_permanent(card, sick=not card.haste,
                                   tapped=bool(card.tapped))
        self.ascended = self.ascended or len(self.board) >= 10
        self.etb(card, perm)

    def etb_reps(self, card, perm) -> int:
        """ANCIENT GREENWARDEN: "If a land entering causes a triggered ability
        of a permanent you control to trigger, that ability triggers an
        additional time." TRAVELING CHOCOBO: "a land or Bird". A creature that
        is a land (Ashaya, Dryad Arbor) entering counts for its own enters
        ability and every other (§0z400)."""
        warden = self.count("Ancient Greenwarden")
        chocobo = self.count("Traveling Chocobo")
        if not (warden or chocobo):
            return 1
        land = card.is_land or self.ashaya_lands() \
            and self.is_creature_land(perm)
        bird = card.name in ("Traveling Chocobo", "Bird token")
        return 1 + (warden if land else 0) + (chocobo if land or bird else 0)

    def etb(self, card, perm, is_copy=False, cast=True):
        reps = self.etb_reps(card, perm) \
            if card.name != "Springheart Nantuko" else 1
        for k in range(reps):
            self.enter_ability(card, perm, is_copy, cast)
            if k and cast and not is_copy and card.name in ETB_ANSWER_KNOBS:
                OPP.answer_on_entry(self, card)   # the cast's extra trigger
        if reps > 1:
            self.m["etbs_doubled"] += reps - 1

    def enter_ability(self, card, perm, is_copy, cast):
        """Everything a permanent does AS IT ENTERS.

        SPLIT OUT OF resolve() ON 2026-09-10 to close queued item 16. It was
        inline, so the ONLY way to trigger an ETB was to cast the card from
        hand. A copy of Avenger of Zendikar was a 5/5 with no Plants.

        WHO CALLS IT (§0z209 item 3, §0z212 -- this docstring used to list
        six paths and two of them called it): `resolve` for a cast
        permanent; Springheart's token copy; and `queue_etb`, which
        `tutor_creature` (Green Sun's Zenith, Chord of Calling, Finale,
        Woodland Bellower) and `wave_enter` (Genesis Wave) call, behind
        `tutor_etb`. Titania and Nissa's ultimates put LANDS in, which have
        no ETB here; they call `land_entered`.

        `is_copy` marks a token copy of another permanent, and `cast=False`
        a permanent that was PUT onto the battlefield, not cast (`queue_etb`,
        §0z212). One ETB reads them, Springheart's bestow -- an alternative
        cost, paid only by casting -- and the rest fire either way, because
        the whole point is that they do. (This said "two ETBs" until
        §0z212; Springheart's is the only one.)
        """
        if card.name in ETB_ANSWER_KNOBS and (not cast or is_copy):
            # §0z257: put in, or a copy -- the cast's ETB is `countered`'s.
            self.m["etb_answer_returns"] += 1
            OPP.answer_on_entry(self, card)
        if card.name == "Avenger of Zendikar":
            self.make_tokens(self.land_count(), 0, 1, "Plant")
        elif card.name == "Craterhoof Behemoth":
            # Animated lands are creatures too (Sylvan Awakening, §0z389).
            n = sum(1 for p in self.board if self.counts_as_creature(p))
            self.craterhoof_bonus += n
            self.m["craterhoof_etbs"] += 1      # either rule: the reach
            # §0z258: "creatures you control gain trample and get +X/+X" --
            # the creatures you control AS IT RESOLVES, not one that enters
            # later this turn. Recorded per permanent (held, so the id cannot
            # be reused, §0z98); `craterhoof_bonus` stays the live flag the
            # cleanup ends (`AzusaGame.EOT_STATE`). The count above is the
            # one the old rule used, unchanged.
            for p in self.board:
                if self.counts_as_creature(p):
                    e = self.craterhoof_pumped.get(id(p))
                    if e is None or e[0] is not p:
                        self.craterhoof_pumped[id(p)] = [p, n]
                    else:
                        e[1] += n
        elif card.name == "Eternal Witness":
            if self.graveyard:
                best = self.return_pick(self.graveyard)      # §0z277
                remove_card(self.graveyard, best)
                self.hand.append(best)
        elif card.name == "Woodland Bellower":
            self.tutor_creature(3, nonlegendary_only=True)
        elif card.name == "Nissa, Vastwood Seer // Nissa, Sage Animist":
            land = next((c for c in self.library if c.is_land and c.name == "Forest"), None)
            if land is not None:
                remove_card(self.library, land)
                self.hand.append(land)
            self.searched()
        elif card.name == "Titania, Protector of Argoth":
            pool = [c for c in self.graveyard if c.is_land]
            if pool:
                best = max(pool, key=self.land_rank)     # a fetch first
                remove_card(self.graveyard, best)
                self.make_permanent(best, sick=False, tapped=bool(best.tapped))
                self.land_entered(best, played=False)
                self.crack_idle_fetches()
        elif card.name == "Bane of Progress":
            self.m["bane_etbs"] += 1            # either rule: the reach
            self.bane_etb(perm)
        elif card.name == LUMRA:
            self.lumra_enters()
        elif card.name == "Ka-Zar of the Savage Land":
            # "When Ka-Zar enters, create Zabu, a legendary 2/2 green Cat
            # creature token with 'Landfall -- whenever a land you control
            # enters, put a +1/+1 counter on Zabu.'"
            zabu = Card(name="Zabu", types=frozenset({"Creature"}),
                        power=2, toughness=2)
            self.make_permanent(zabu, sick=True, is_token=True)
            self.m["tokens_made"] += 1
        elif card.name == "Springheart Nantuko" and not is_copy and cast:
            # BESTOW OR NOT, decided as it resolves. Both modes cost {1}{G},
            # so there is no mana question -- only whether a host worth
            # copying is on the battlefield. If none is, it stays a 1/1
            # creature and makes Insects, which is the mode this engine
            # modelled exclusively until 2026-09-10.
            #
            # `not is_copy`: bestow is an alternative COST paid as the spell is
            # cast, so a token copy of a bestowed Springheart is a plain 1/1
            # creature and re-running the bestow decision would let a copy
            # re-attach. springheart_pick_host() already refuses Springheart
            # as a host, so this cannot arise today; it is guarded because the
            # next copy effect will not know that. `cast`: a Springheart a
            # tutor puts in was never cast, so it was never bestowed either
            # (§0z212; the first census of tutored ETBs found it attaching).
            host = self.springheart_pick_host()
            if host is not None:
                AT.bestow(self, perm, host)
                self.m["springheart_bestowed"] = 1
        elif card.name == "Cultivator Colossus":
            # "You may put a land card from your hand onto the battlefield
            # TAPPED. If you do, draw a card AND REPEAT THIS PROCESS." A real
            # loop, not a fixed number: each draw can find another land, so it
            # empties the hand of lands and replaces every one with a card.
            #
            # It does NOT consume land drops -- "put onto the battlefield" is
            # not playing a land -- so land_entered is called with
            # played=False, which is also what denies it Horn of Greed. That
            # distinction is the one this hook already exists to make.
            #
            # The cap is a runaway guard, not a rule: with Scute Swarm out,
            # each land doubles the board, and the loop is bounded by the hand
            # in reality but by nothing in a model that can draw more lands.
            for _ in range(40):
                land = next((c for c in self.hand if c.is_land), None)
                if land is None:
                    break
                remove_card(self.hand, land)
                self.make_permanent(land, tapped=True)
                self.m["colossus_lands"] += 1
                self.land_entered(land, played=False)
                self.draw(1)
        elif card.name == "Yavimaya Elder":
            pass   # its DEATH trigger is in on_creature_death
        elif card.name == "Glacier Godmaw":
            # "When this creature enters, create a Lander token." A COPY makes
            # one too -- the copy's ETB is the printed card's (queued item 16).
            # Cracked in `precombat_step`. §0z101.
            self.make_lander()

    def lumra_enters(self):
        """LUMRA, BELLOW OF THE WOODS (candidate, §0z388; Scryfall
        2026-12-26): "When Lumra enters, mill four cards. Then return all land
        cards from your graveyard to the battlefield tapped." The lands
        enter as ONE event, so every one of them sees each land's landfall
        (`wave_enter`'s rule); none is a land drop. Her */* is
        DYNAMIC_PT_LANDS; reach and vigilance are generated."""
        for _ in range(min(4, len(self.library))):
            self.graveyard.append(self.library.pop())
            self.m["lumra_milled"] += 1
        lands = [c for c in self.graveyard if c.is_land]
        for c in lands:
            remove_card(self.graveyard, c)
        for c in lands:
            self.make_permanent(c, tapped=True)
        self.m["lumra_lands"] += len(lands)
        for c in lands:
            self.land_entered(c, played=False)

    def bane_etb(self, perm) -> int:
        """BANE OF PROGRESS (Scryfall, 2026-11-25): "When this creature
        enters, destroy all artifacts and enchantments. Put a +1/+1 counter
        on this creature for each permanent destroyed this way."

        The old rule destroyed your nonland artifacts and enchantments on
        the battlefield and nothing else (`bane_text=False`). §0z258 adds,
        each counted and each a +1/+1 counter:
        - the pod's artifacts and enchantments (the sweeper's
          `artifacts_enchantments` scope, `opponents.wipe_permanents`);
        - your Treasures (`TreasureMana` in `bonus_mana`; Tireless
          Provisioner's Food is played as its Treasure) and Clues, which this
          engine keeps off the battlefield;
        - a land that is an artifact or enchantment (Scene of the Crime): a
          land death (`land_died`), as its own sacrifice is.
        The pilot still casts it with no gate on either side
        -- a policy, unchanged."""
        def is_ae(p):
            return "Artifact" in p.card.types or "Enchantment" in p.card.types
        new = self.cfg.get("bane_text", True)
        victims = [p for p in self.board
                   if p is not perm and is_ae(p)
                   and (new or not p.card.is_land)]
        for v in victims:
            self.board.remove(v)
            if v.card.is_land:
                self.land_died(v.card)
                self.m["bane_lands"] += 1
            elif not v.is_token:
                self.graveyard.append(v.card)
        n = len(victims)
        if new:
            if self.cfg.get("bane_response", True):
                self.bane_respond()
            pieces = OPP.wipe_permanents(self, perm.card,
                                         scope="artifacts_enchantments")
            treasures = [f for f in self.bonus_mana
                         if isinstance(f, TreasureMana) and not f.tapped]
            self.bonus_mana = [f for f in self.bonus_mana
                               if not any(f is t for t in treasures)]
            clues = getattr(self, "clues", 0)
            self.clues = 0
            self.m["bane_pieces"] += pieces
            self.m["bane_treasures"] += len(treasures)
            self.m["bane_clues"] += clues
            # Its artifact and enchantment CREATURES are permanents too.
            made = sum(OPP.kill_pod_bodies(
                self, o, lambda b: b.card is not None
                and ("A" in b.card.types or "E" in b.card.types),
                destroy=True) for o in OPP.living(self))
            self.m["bane_bodies"] += made
            n += pieces + len(treasures) + clues + made
        perm.counters += n
        self.m["bane_destroyed"] += n
        return n

    def sweep_artifact_tokens(self, to_graveyard) -> int:
        """The Treasures (in `bonus_mana`) and the Clues, as Bane of Progress
        takes them (`opponents.sweep_counted_tokens`, §0z380)."""
        kept = [f for f in self.bonus_mana if not isinstance(f, TreasureMana)]
        n = len(self.bonus_mana) - len(kept) + getattr(self, "clues", 0)
        self.bonus_mana = kept
        self.clues = 0
        return n

    def bane_respond(self) -> None:
        """THE PILOT'S RESPONSE to Bane of Progress's ETB, which goes on the
        stack (603.3) with you holding priority (§0z258, `bane_response`;
        False is the naive pilot, whose Treasures and Clues all die):
        crack every Clue the mana pays for (`crack_clues`, its own draw
        guard), then sacrifice each untapped Treasure for one mana, which
        floats for the rest of the phase (`FloatingMana`). A sacrificed
        Treasure is not destroyed, so it gives Bane no counter -- the rule
        the text states, not a cost."""
        clues = getattr(self, "clues", 0)
        self.crack_clues(self.available_mana())
        self.m["bane_clues_cracked"] += clues - getattr(self, "clues", 0)
        kept = []
        for f in self.bonus_mana:
            if isinstance(f, TreasureMana) and not f.tapped:
                kept.append(FloatingMana(f.colours))
                self.m["bane_treasures_floated"] += 1
            else:
                kept.append(f)
        self.bonus_mana = kept

    def your_lands(self):
        return [p for p in self.board if p.card.is_land] + self.creature_lands()

    def rude_awakening(self):
        """Rude Awakening {4}{G}, entwine {2}{G}. Verified 2026-09-07.

            Choose one --
            * Untap all lands you control.
            * Until end of turn, lands you control become 2/2 creatures that
              are still lands.
            Entwine {2}{G} (Choose both if you pay the entwine cost.)

        THE ANIMATE MODE AND THE ENTWINE DID NOT EXIST. The engine untapped
        the lands and stopped, which is the mode a pilot takes when they are
        ramping and the WRONG one when they are killing somebody -- and
        entwining is how this card actually ends games: untap every land and
        then swing with all of them, which is why the untap half is printed on
        an animation card in the first place.

        Entwine is paid here rather than through `Card.alt_costs` because the
        cost model is one-cost-per-card (KNOWN_ISSUES.md 1b) and `alt_costs`
        is a REPLACEMENT cost, not an additional one. This is an extra
        payment made on resolution, the same shape as Seer's Sundial's {2}.
        """
        self.m["rude_awakenings"] += 1
        mode = self.__dict__.pop("rude_mode", None)
        both = mode != "untap" and self.pay({"gen": 2, "G": 1})
        if both:
            self.m["entwines"] += 1

        # Which single mode, when the entwine is unaffordable. Untapping is
        # only worth anything if there is something left to spend it on, so
        # the question "does this turn on a spell in hand" is the whole
        # decision and it is computable rather than a judgement call.
        tapped_lands = [p for p in self.board if p.card.is_land and p.tapped]
        # Never choose a mode the configuration cannot deliver: with
        # `land_animation` off or "legacy", `animate_lands` is a no-op, and
        # picking the animate mode would make the card do NOTHING AT ALL
        # rather than fall back to the untap it used to have.
        can_animate = self.cfg.get("land_animation", "full") == "full"
        animate = can_animate and mode != "untap" and (
            both or not self._untap_would_help(tapped_lands))
        if both or not animate:
            for p in self.board:
                if p.card.is_land:
                    p.tapped = False
        if animate:
            # No haste and no indestructible on this mode, and it is gone by
            # the pod's round -- so unlike Sylvan Awakening these lands never
            # block and the ones played this turn cannot attack.
            self.animate_lands(2, 2, targets=self.your_lands(),
                               source="Rude Awakening")

    def nylea_burns(self, card) -> bool:
        """NYLEA'S INTERVENTION's other mode: "deals twice X damage to each
        creature with flying." THE PILOT'S RULE (`nylea_fly_power`, 6): the
        damage when the fliers it kills have that much power more than yours
        it kills; else the lands (§0z400)."""
        x = (self.cast_x[1] if self.cast_x and self.cast_x[0] is card
             else card.x_pips)

        def dies(b):
            return b.reach and not b.reach_only and b.toughness <= 2 * x
        theirs = sum(b.power for o in OPP.living(self)
                     for b in OPP.pod_bodies(self, o) if dies(b))
        mine = [p for p in self.board if OPP.is_creature_now(self, p)
                and OPP.flying_of(self, p)
                and self.toughness_of(p) <= 2 * x]
        if theirs - sum(map(self.power_of, mine)) < self.cfg.get(
                "nylea_fly_power", 6):
            return False
        with OPP.simultaneous(self):
            self.m["nylea_burn_kills"] += sum(OPP.kill_pod_bodies(
                self, o, dies, destroy=True) for o in OPP.living(self))
            for p in mine:
                OPP.destroy(self, p, destroys=True)
        self.m["nylea_burns"] += 1
        return True

    def nylea_pick(self):
        """Nylea's Intervention's next land (§0z256): any land in the
        library, the best by `land_rank`; None when none is left."""
        pool = [c for c in self.library if c.is_land]
        return max(pool, key=self.land_rank) if pool else None

    def journey_of_discovery(self):
        """JOURNEY OF DISCOVERY {2}{G}, Sorcery (Scryfall, 2026-11-25):

            Choose one --
            * Search your library for up to two basic land cards, reveal
              them, put them into your hand, then shuffle.
            * You may play up to two additional lands this turn.
            Entwine {2}{G} (Choose both if you pay the entwine cost.)

        §0z253. Only the first mode existed (that rule's switch is removed,
        §0z335). Entwine is paid here, on resolution, as Rude Awakening's is
        (the cost model is one cost a card, item 1b).

        THE PILOT'S RULES, said out loud:
        - ENTWINE whenever {2}{G} more is affordable -- both modes, two
          basics to hand and two more drops to play them with. Rude
          Awakening's rule; the mana could have cast something else, and
          that is not priced.
        - Otherwise ONE mode, by arithmetic: the drops when the hand already
          holds at least two lands more than this turn's drops left (both
          extra drops are played now, from hand); otherwise the basics,
          which are two cards and the next drops' lands. Lands from the top
          or the graveyard are not counted -- a floor on the drops mode.
        The extra drops are read by `land_drops_for_turn`, so a land step
        already running, the second one after combat and main 2's late drop
        all see them."""
        both = self.pay({"gen": 2, "G": 1})
        if both:
            self.m["entwines"] += 1
            self.m["journey_entwined"] += 1
            drops = True
        else:
            drops_left = self.land_drops_for_turn() - self.land_drops_used
            in_hand = sum(1 for c in self.hand if c.is_land)
            drops = in_hand - drops_left >= JOURNEY_SPARE
        if both or not drops:
            for _ in range(2):
                land = next((c for c in self.library
                             if c.is_land and c.name == "Forest"), None)
                if land is None:
                    break
                remove_card(self.library, land)
                self.hand.append(land)
                self.m["journey_basics"] += 1
            self.searched()                  # "... then shuffle."
        if drops:
            self.journey_drops += 2
            self.m["journey_drops"] += 2
            # A land step running now reads `land_drops`; give it the two.
            self.land_drops = self.land_drops_for_turn()

    def _untap_would_help(self, cands):
        """Would untapping these lands turn on a spell we cannot cast now?

        This is the whole untap-versus-animate decision, and it is arithmetic
        rather than a judgement call: mana you cannot spend is worth nothing,
        so untap when it buys a spell and animate when it does not.
        """
        if not cands:
            return False
        units = self.available_mana()
        after = units + [p.card.produces for p in cands]
        for c in self.hand:
            if c.is_land:
                continue
            cost = self.cost_of(c)
            if not can_afford(cost, units) and can_afford(cost, after):
                return True
        return False

    def on_creature_death(self, n=1, perm=None):
        # ASHAYA + TITANIA. Titania reads "whenever a LAND you control is put
        # into a graveyard from the battlefield", and under Ashaya every
        # nontoken creature you control is a land -- so every creature death
        # is a Titania trigger and a 5/3 Elemental. Both cards are in this
        # list and neither half of the interaction existed before §0z18.
        #
        # Tokens are excluded by `is_creature_land`, which is what stops
        # Titania feeding on the Insect tokens Scute Swarm makes -- and stops
        # her own 5/3 Elementals feeding her, which would be a loop.
        if (perm is not None and self.ashaya_lands()
                and self.is_creature_land(perm)):
            self.m["ashaya_land_deaths"] += 1
            # "Whenever a land you control is put into a graveyard" -- no
            # ANOTHER, and under Ashaya Titania is a land: look-back sees her
            # own death and a Titania that died earlier in the wipe (§0z76).
            if OPP.watching(self, "Titania, Protector of Argoth", perm):
                self.make_tokens(1, 5, 3, "Elemental")
        # SIMULACRUM SHAPER: "When this creature dies, draw a card." Beside the
        # Elder's trigger because this is the one death hook (§0u), and OUTSIDE
        # the `for _ in range(n)` loop below on purpose: the Shaper is one
        # permanent, so its trigger fires once however many creatures died in
        # the same wipe. `destroy` calls this per permanent with n=1, and a
        # wipe that kills the Shaper calls it once for the Shaper.
        if perm is not None and perm.card.name == "Simulacrum Shaper":
            self.draw(1)
            self.m["shaper_draws"] += 1
        for _ in range(n):
            if perm is not None and perm.card.name == "Yavimaya Elder":
                for _ in range(2):
                    land = next((c for c in self.library
                                if c.is_land and c.name == "Forest"), None)
                    if land is None:
                        break
                    remove_card(self.library, land)
                    self.hand.append(land)
                self.searched()

    def tutor_creature(self, max_mv, nonlegendary_only=False,
                       include_graveyard=False, source="bellower"):
        """Search for a creature of mana value <= max_mv, onto the battlefield.

        `include_graveyard` is Finale of Devastation's "library AND/OR
        GRAVEYARD". The graveyard is searched FIRST when it holds an equally
        big target, because a card taken from the yard does not thin the
        library -- and in this deck the yard fills with the creatures the pod
        has already killed, which are the expensive ones.
        """
        pool = [(c, "library") for c in self.library if c.is_creature
                and c.mv <= max_mv
                and (not nonlegendary_only or "Legendary" not in c.tags)]
        if include_graveyard:
            pool += [(c, "graveyard") for c in self.graveyard if c.is_creature
                     and c.mv <= max_mv
                     and (not nonlegendary_only or "Legendary" not in c.tags)]
        if not pool:
            return
        if self.cfg.get("tutor_by_row", True) and not include_graveyard:
            # §0z389: the biggest mana value, and among a dozen three-drops
            # that was whichever lay first in the library. The best of them by
            # `return_pick`'s order (the table's rows).
            best, zone = EN.fetch_pick(self, source, [c for c, _z in pool],
                                       self.return_pick), "library"
        else:
            best, zone = max(pool, key=lambda it: (it[0].mv,
                                                   it[1] == "graveyard"))
        if zone == "graveyard":
            remove_card(self.graveyard, best)
            self.m["finale_from_yard"] += 1
        else:
            remove_card(self.library, best)
            self.searched()          # Chord, Zenith, Bellower, Finale
        perm = self.make_permanent(best, sick=True)
        if best.is_land:                      # Dryad Arbor, §0z400
            self.land_entered(best, played=False)
        self.ascended = self.ascended or len(self.board) >= 10
        if self.cfg.get("tutor_etb", True):                   # §0z212
            self.queue_etb(best, perm)
        return perm

    def wave(self, x, count=None, lands_only=False):
        """Genesis Wave / Animist's Awakening at X. By default X is the old
        fixed X (`x_pips`: 6 and 4, the convention Debt to the Deathless and
        Torment of Hailfire used too); ITEM 45 (§0z248) pays the largest X
        the main phase affords instead (`x_paid`, `x_limit`): Genesis
        Wave's `genesis_wave_x` and Animist's `animist_x`, both ON (the
        owner flipped them, 2026-11-22 and 2026-11-23).

        GENESIS WAVE BY ITS TEXT (§0z210): "Reveal the top X cards of your
        library. You may put any number of permanent cards with mana value X
        or less from among them onto the battlefield. Then put all cards
        revealed this way that weren't put onto the battlefield into your
        graveyard." The top X, not the library; every permanent of mana
        value X or less among them, not the best `count`; the rest MILLED.
        "Any number" is a policy and the pilot takes all of them (no card
        in the list is worse on the battlefield than in the graveyard while
        a Waved creature fires no ETB -- §0z209 item 3, which is what would
        make Bane of Progress a choice). `genesis_wave_reveal=False` is the
        old rule exactly: the `count` highest-mana-value permanents of mana
        value X or less from ANYWHERE in the library, nothing milled
        (§0z209 item 1). No random draw: the reveal reads the library's top,
        already shuffled on the game's own stream (§0z17)."""
        if not lands_only:
            self.m["wave_casts"] += 1
        if lands_only:
            self.awakening_reveal(x)                          # §0z211
            return
        if self.cfg.get("genesis_wave_reveal", True):      # §0z210
            revealed = [self.library.pop()
                        for _ in range(min(x, len(self.library)))]
            put = [c for c in revealed if wave_keeps(c, x)]
            kept = {id(c) for c in put}
            milled = [c for c in revealed if id(c) not in kept]
            # Every revealed card has left the library before anything
            # enters -- the 2026-09-07 crash below is why -- and the milled
            # ones are in the graveyard before a trigger resolves, as they
            # are when the spell finishes resolving (Ramunap Excavator and
            # Crucible of Worlds can play a milled land at once).
            self.graveyard.extend(milled)
            self.m["wave_revealed"] += len(revealed)
            self.m["wave_put"] += len(put)
            self.m["wave_milled"] += len(milled)
            self.wave_enter(put)
            return
        pool = sorted([c for c in self.library
                      if c.is_permanent and c.mv <= x],
                     key=lambda c: -c.mv)[:count or 99]
        # TAKE THEM OUT OF THE LIBRARY FIRST, THEN resolve any ETB. Genesis
        # Wave reveals the top X and puts the permanents onto the battlefield
        # as one action, so the cards have all left the library before a
        # single trigger goes on the stack -- and doing it in the other order
        # is not just a rules nicety, it CRASHED: `land_entered` can fire
        # Seer's Sundial, which draws, which pops the library, which can take
        # a card this loop still holds a reference to and was about to
        # `remove()`. Found 2026-09-07 by the first full-size ablation run.
        for c in pool:
            remove_card(self.library, c)
        for c in pool:
            self.make_permanent(c, sick=not c.haste, tapped=bool(c.tapped))
            if c.is_land:
                self.land_entered(c, played=False)

    def awakening_reveal(self, x):
        """ANIMIST'S AWAKENING BY ITS TEXT (§0z211): "Reveal the top X cards
        of your library. Put all land cards from among them onto the
        battlefield tapped and the rest on the bottom of your library in a
        random order. Spell mastery -- If there are two or more instant
        and/or sorcery cards in your graveyard, untap those lands."

        The lands AMONG the top X, not the first X lands anywhere -- the old
        rule (its switch removed, §0z335) took `next(c for c in self.library if
        c.is_land)` four times, and index 0 is the library's BOTTOM, so it
        took the four deepest lands (§0z209 item 2). The rest go under the
        library on their own addressed stream (§0z17), in place, so no
        reference to `self.library` goes stale (§0z19). The lands enter as
        one event (CR 603.6a): all of them first, then each landfall.
        Spell mastery reads the graveyard on resolution (`spell_mastery`);
        entering tapped and untapping at once is entering untapped here,
        since nothing in this engine sees the lands between the two."""
        revealed = [self.library.pop()
                    for _ in range(min(x, len(self.library)))]
        lands = [c for c in revealed if c.is_land]
        rest = [c for c in revealed if not c.is_land]
        crn_shuffle(self, "awakening_bottom", rest)
        self.library[0:0] = rest
        mastery = spell_mastery(self)
        self.m["awakening_revealed"] += len(revealed)
        self.m["awakening_lands"] += len(lands)
        self.m["awakening_mastery"] += mastery
        for c in lands:
            self.make_permanent(c, sick=False, tapped=not mastery)
        for c in lands:
            self.land_entered(c, played=False)

    def x_paid(self, card, metric):
        """The X `card` resolves with: what the main phase paid (item 45,
        `cast_x`), else the old fixed X (`x_pips`) -- every other way it
        resolves, and every switch off. Counted under `metric`."""
        if self.cast_x is None or self.cast_x[0] is not card:
            return card.x_pips
        self.m[metric + "_casts"] += 1
        self.m[metric] += self.cast_x[1]
        return self.cast_x[1]

    def planned_tutor(self, plan, metric):
        """Green Sun's Zenith by its plan (item 45, §0z248), the way
        `chord_resolve` takes Chord's: the target X was paid for, else the
        biggest creature X affords. Counted under `metric`."""
        target, cost = plan[0], plan[1]
        x = cost.get("gen", 0)
        self.m[metric + "_casts"] += 1
        self.m[metric] += x
        EN.fetch_note(self, "zenith", [c for c in self.library
                                       if c.is_creature and c.mv <= x])
        if any(c is target for c in self.library):
            remove_card(self.library, target)
            self.searched()
            perm = self.make_permanent(target, sick=True)
            if target.is_land:
                self.land_entered(target, played=False)
            self.ascended = self.ascended or len(self.board) >= 10
            if self.cfg.get("tutor_etb", True):
                self.queue_etb(target, perm)
            return
        self.tutor_creature(x)

    def chord_resolve(self, plan):
        """Chord of Calling by the shared plan (§0z213): "Search your library
        for a creature card with mana value X or less, put it onto the
        battlefield, then shuffle." X was paid for `plan`'s target, so the
        target is the card searched for; if it has left the library since
        the cast (nothing in this engine moves it in between), the biggest
        creature X affords, as the old rule chose."""
        target, cost = plan[0], plan[1]
        self.m["chord_casts"] += 1
        self.m["chord_x"] += cost.get("gen", 0)
        EN.fetch_note(self, "chord", [c for c in self.library if c.is_creature
                                      and c.mv <= cost.get("gen", 0)])
        if any(c is target for c in self.library):
            remove_card(self.library, target)
            self.searched()
            perm = self.make_permanent(target, sick=True)
            if target.is_land:
                self.land_entered(target, played=False)
            self.ascended = self.ascended or len(self.board) >= 10
            if self.cfg.get("tutor_etb", True):
                self.queue_etb(target, perm)
            return
        self.tutor_creature(cost.get("gen", 0))

    def wave_enter(self, cards):
        """Genesis Wave's permanents enter as ONE event, so every one of them
        -- the newcomers included -- sees each land's landfall (CR 603.6a): a
        Rampaging Baloths revealed below two lands makes two Beasts. All of
        them onto the battlefield first, then each land's trigger. The old
        rule's loop (`genesis_wave_reveal=False`) interleaves, and is left
        as it was; it sorted lands, mana value 0, after every creature, so
        it reached the same answer for the cards it took."""
        perms = [(c, self.make_permanent(c, sick=not c.haste,
                                         tapped=bool(c.tapped)))
                 for c in cards]
        for c in cards:
            if c.is_land:
                self.land_entered(c, played=False)
        # §0z212: each creature's ETB, AFTER the lands' landfall -- a Zabu
        # made by a Waved Ka-Zar did not exist when the lands entered, so it
        # must not be on the board when `land_entered` reads it -- and
        # queued, so it resolves once the Wave is in the graveyard.
        if self.cfg.get("tutor_etb", True):
            for c, p in perms:
                if not c.is_land:
                    self.queue_etb(c, p)

    def awaken_the_woods(self, x):
        """Awaken the Woods {X}{G}{G}: "Create X 1/1 green Forest Dryad LAND
        CREATURE tokens. (They're affected by summoning sickness.)"

        FOUR PROPERTIES, AND EVERY ONE OF THEM IS LOAD-BEARING HERE:

          they are LANDS       so X of them entering is X LANDFALL TRIGGERS, at
                               once, off one card. In a list holding Scute
                               Swarm, Rampaging Baloths, Avenger of Zendikar
                               and Greensleeves that is the whole card, and it
                               is why this is not "a bad Hydra".
          they are FORESTS     305.6 gives them "{T}: Add {G}" with no text
                               box, and they count for Sapling Nursery's
                               affinity and Nissa Who Shakes the World's
                               doubler. `is_forest()` is where that is said.
          they are CREATURES   so they die to the pod's wraths like any other
                               body -- `opponents.is_creature_now` reads the
                               card's type line and these say Creature, which
                               is the correct answer and NOT the one animated
                               lands get (see that function's note).
          they are SICK        302.6: a creature's {T} ability needs it to have
                               been under your control since the turn began, so
                               they make no mana the turn they arrive. The
                               card's own reminder text says so, and
                               `land_mana_live` is what enforces it.

        X IS FIXED, the project's X-spell convention (Genesis Wave 6, Animist's
        Awakening 4, Finale 6), and unlike most fixed X's it IS load-bearing --
        X is this card's entire text. It is therefore SWEPT rather than
        asserted, and the sweep varies the whole card (cost and effect) rather
        than a knob: see `diag_azusa_batch4.awaken_at` and
        results/azusa_batch4_knob_sweeps.txt.
        """
        self.forest_dryad_tokens(x, "awaken_tokens")

    def forest_dryad_tokens(self, n, counter):
        """"1/1 green Forest Dryad land creature token(s)" -- Awaken the Woods'
        and Autumn Willow's (§0z74) token, written ONCE (§0u) so the four
        properties above cannot drift between the two cards. `counter` is the
        card's own mechanism counter."""
        for _ in range(int(n)):
            tok = Card(name="Forest Dryad token",
                       types=frozenset({"Creature", "Land"}),
                       is_land=True, produces=frozenset({"G"}),
                       power=1, toughness=1)
            self.make_permanent(tok, is_token=True)
            self.m[counter] += 1
            self.m["tokens_made"] += 1
            self.land_entered(tok, played=False)

    def is_land_creature_now(self, perm) -> bool:
        """Is this permanent a LAND CREATURE right now? Autumn Willow's
        question (§0z74). Three ways in this engine: a land whose card is a
        creature (Dryad Arbor, the Dryad and Tentacle tokens) or that is
        animated -- both are `counts_as_creature` on a land -- or a nontoken
        creature Ashaya has made a Forest."""
        card = getattr(perm, "card", None)
        if card is None:
            return False                  # floating mana has no permanent
        if card.is_land:
            return self.counts_as_creature(perm)
        return self.ashaya_lands() and self.is_creature_land(perm)

    def pod_upkeep(self, i: int) -> None:
        """Opponent `i`'s upkeep (§0z179): Verdant Kraken's "at the beginning
        of EACH PLAYER'S upkeep" -- one token, at that upkeep, and its
        landfall's floating mana (Lotus Cobra) empties when the step does
        (CR 500.5, `empty_mana_pool`, §0z177)."""
        self.titan_shuffle()
        YO.hall(self, self.opponents[i])             # Hall of Gemstone, §0z382
        if self.has("Hall of Gemstone"):
            self.hall_chooses(self.opponents[i])
        if azusa_seat_upkeeps(self):
            self.verdant_kraken_tokens(1)
            self.empty_mana_pool("pod_upkeep")
        self.minds_eye(i)
        self.quirion_block_untap(i)                  # §0z275

    def minds_eye(self, i: int) -> None:
        """MIND'S EYE (§0z246, item 52): "Whenever an opponent draws a card,
        you may pay {1}. If you do, draw a card." Opponent `i` draws in the
        draw step that follows this upkeep -- every turn, its first included
        (103.8c) -- and you pay from what you left untapped on your own turn
        (502.3: it stays untapped through theirs), a Treasure included, when
        the draw is safe (§0z42)."""
        if not (self.has("Mind's Eye") and self.opponents[i].alive):
            return
        # Its draw step's card, and with a real deck those it drew by its
        # spells and engines since its last turn (§0z348).
        o = self.opponents[i]
        for _ in range(max(1, o.deck.before)):
            self.m["minds_eye_triggers"] += 1
            if not draw_is_safe(self, 1) or not self.pay({"gen": 1}):
                return
            self.draw(1)
            self.m["minds_eye_draws"] += 1

    def verdant_kraken_tokens(self, upkeeps: int):
        """Verdant Kraken: "At the beginning of EACH PLAYER'S upkeep, you
        create a 3/3 green Forest Tentacle land creature token. (It has
        '{T}: Add {G}.' It's affected by summoning sickness until your next
        turn.)"  Preview text, Scryfall, 2026-09-20.

        EACH PLAYER'S is the whole card. One upkeep a round is a 3/3 that
        taps for {G}; FOUR is a landfall engine, and this deck's payoffs are
        all keyed on `land_entered`. `upkeeps` is how many of them this call
        stands for -- 1 for yours at the top of your turn, 3 for the pod's,
        taken where the pod's round is modelled (see take_turn).

        THE TOKEN IS AWAKEN THE WOODS' TOKEN ONE SIZE UP, deliberately built
        through the same four properties rather than a second implementation
        of them (§0u): a Forest (`FOREST_TOKENS`, so `is_forest` says yes and
        Sapling Nursery's affinity and Nissa's doubler both read it), a land
        (so `land_entered` fires every payoff), a creature (so the pod's
        wraths kill it, and so it raises the board threat that draws the
        pod's removal -- this card is NOT free in this model), and SICK
        (302.6; `make_permanent` forces it for a land and `land_mana_live`
        enforces it, which is why the token makes no mana the turn it lands).

        WHAT IS NOT MODELLED, named rather than hidden: an opponent's upkeep
        is not a real step in this engine -- the pod is one block at the end
        of your turn (§0z30) -- so all three of the pod's tokens arrive at
        once rather than spread across three turns. The landfall triggers they
        cause therefore resolve at a moment when their mana cannot be spent,
        which is right (it is not your turn), but any payoff that counts
        RESOLUTIONS PER TURN sees them inside your own turn's count: Nissa,
        Resurgent Animist's "second time this turn" is the one card in this
        list that reads that way. The effect is to spend her window on a
        trigger that only adds mana, which understates her and cannot
        overstate her.
        """
        for _ in range(int(upkeeps) * self.count("Verdant Kraken")):
            tok = Card(name="Forest Tentacle token",
                       types=frozenset({"Creature", "Land"}),
                       is_land=True, produces=frozenset({"G"}),
                       power=3, toughness=3)
            self.make_permanent(tok, is_token=True)
            self.m["kraken_tokens"] += 1
            self.m["tokens_made"] += 1
            self.land_entered(tok, played=False)

    def archdruids_charm(self):
        """Archdruid's Charm {G}{G}{G}, Instant. Verified 2026-09-13.

            Choose one --
            * Search your library for a creature or land card and reveal it.
              Put it onto the battlefield tapped if it's a land card.
              Otherwise, put it into your hand. Then shuffle.
            * Put a +1/+1 counter on target creature you control. It deals
              damage equal to its power to target creature you don't control.
            * Exile target artifact or enchantment.

        MODES 2 AND 3 ARE MODEL-BLIND AND THE CARD IS THEREFORE A FLOOR. §4:
        opponents own no permanent objects here -- no creature to fight, no
        artifact to exile -- so two thirds of a modal card are unrepresentable
        and the mode choice is not a real choice in this model. That is stated
        in the candidate's own block in decks/azusa_v1.py and it is why this
        card belongs in PARTLY_MODELLED rather than being read as measured.

        MODE 1 IS TWO CARDS IN ONE and the split matters:

          the LAND half   goes to the BATTLEFIELD, tapped. It costs no land
                          drop, so it is a landfall trigger the deck could not
                          otherwise have had this turn -- and this deck's
                          problem is cards, not drops (2.77 granted against
                          1.33 used, §0z4).
          the CREATURE    goes only to HAND. It is a tutor, not a reanimation:
            half          you still have to cast it, and the best creature in
                          this list costs eight.

        THE CHOICE IS A STATED POLICY, not an optimiser, and `archdruid_mode`
        measures it rather than arguing it:

          "auto"      (default) take the LAND while any land-relevant permanent
                      is out, because the trigger is immediate and the creature
                      is not; otherwise tutor the best creature to hand.
                      LAND_ENABLERS is the derived set that answers "does a
                      land entering do anything here" -- reusing it rather than
                      writing a second list of payoff names is §0q's rule.
          "land"      always the land.
          "creature"  always the creature.

        WHICH LAND IS ALSO A POLICY, and it is deliberately the dull one: a
        FOREST. The exciting answers -- Strip Mine, Wasteland, Homeward Path --
        were all MODEL-BLIND (their sacrifice is a land death since §0z260;
        this pick is unchanged and not re-measured), so fetching one would be
        fetching a blank, and
        picking the best modelled land would make this card look better than a
        pilot's honest average. A Forest is what it is worth here, and the
        utility-land upside is a FLOOR nobody should quote as a measurement.
        """
        mode = self.cfg.get("archdruid_mode", "auto")
        if mode == "auto":
            mode = "land" if any(self.has(n) for n in LAND_ENABLERS) else "creature"
        if mode == "land":
            land = next((c for c in self.library if c.is_land and c.name == "Forest"), None)
            if land is not None:
                remove_card(self.library, land)
                self.make_permanent(land, tapped=True)
                self.m["charm_lands"] += 1
                self.shuffle_library()      # "Then shuffle."
                self.land_entered(land, played=False)
                return
            # No Forest left: fall through to the creature half rather than
            # fizzling. "Creature OR land" is one mode, and a pilot who cannot
            # find a land names a creature.
        pool = [c for c in self.library if c.is_creature]
        if not pool:
            self.shuffle_library()
            return
        best = max(pool, key=lambda c: c.mv)
        remove_card(self.library, best)
        self.hand.append(best)
        self.m["charm_creatures"] += 1
        self.shuffle_library()

    def expedition_map_step(self):
        """Expedition Map: "{2}, {T}, Sacrifice this artifact: Search your
        library for a land card, reveal it, put it into your HAND, then
        shuffle."

        THREE MANA AND THE CARD ITSELF FOR ONE LAND IN HAND, which in a deck
        with 35 lands is a rate that has to be justified by WHICH land -- and
        in this model the lands worth naming (Strip Mine, Wasteland, Ghost
        Quarter, Homeward Path) were MODEL-BLIND when this was written; since
        §0z260 their sacrifice is a land death of yours, and the pick here is
        unchanged -- not re-measured. What is
        left is the honest modelled floor: a FETCH LAND, which is the densest
        land in the deck -- two landfall triggers and a land in the graveyard
        for Titania -- and a Forest when none is left.

        THE POLICY: crack it when the mana is spare (this runs after combat,
        like every other activation) and the land can actually be used -- an
        unused land drop this turn, or an empty hand of lands so the drop is
        there next turn. A Map cracked for a land that sits in hand behind
        three other lands has converted three mana into nothing.
        """
        for pm in list(self.board):
            if pm.card.name != "Expedition Map" or pm.tapped:
                continue
            has_land_in_hand = any(c.is_land for c in self.hand)
            drops_left = self.land_drops_used < self.land_drops
            if has_land_in_hand and not drops_left:
                continue
            units = self.available_mana()
            pay = can_pay({"gen": 2}, units)
            if pay is None:
                continue
            target = next((c for c in self.library if c.is_land and c.script == "fetch"), None)
            if target is None:
                target = next((c for c in self.library if c.is_land and c.name == "Forest"),
                              None)
            if target is None:
                continue
            self.pay_from({"gen": 2}, units, pay)
            self.board.remove(pm)
            self.graveyard.append(pm.card)
            remove_card(self.library, target)
            self.hand.append(target)
            self.shuffle_library()
            self.m["map_cracked"] += 1

    def zuran_orb_step(self):
        """Zuran Orb {0}: "Sacrifice a land: You gain 2 life."

        THE POLICY IS THE WHOLE CARD, and the honest version of it is narrow.
        Two life for a land is a BAD RATE, so a policy that sacrificed lands
        for life alone would be asserting this deck wants to be a land short
        every turn. It fires only where the sacrifice is paid for:

          TITANIA IS OUT      every land death is a 5/3 Elemental
                              (`land_died`), which is the reason this card
                              appears in a Titania list at all.
          RECURSION IS OUT    Crucible of Worlds / Ramunap Excavator / Ancient
                              Greenwarden / Conduit of Worlds / Walk-In Closet
                              all replay lands from the graveyard, so the land
                              comes back as a future drop -- and this deck has
                              spare drops (2.77 granted, 1.33 used). The sac is
                              then free and the replay is another landfall.
          YOU ARE DYING       at or below `zuran_life_floor` life, two life a
                              land is what the card is for. This is the only
                              part of its real function this model can express
                              at all -- see below.

        Only TAPPED lands are sacrificed, so the mana was already spent this
        turn and the sacrifice costs nothing the turn it happens; and never
        below `zuran_keep` lands, so it cannot strand the deck.

        WHAT THIS CANNOT MODEL, which is most of why the card is played: it is
        a FREE, INSTANT-SPEED outlet held up in response to land destruction
        and to lethal damage. This engine has no instant speed, the pod runs no
        land destruction, and damage arrives as a lump at end of turn rather
        than on a stack you can respond to. Its number here is a FLOOR.
        """
        if not self.has("Zuran Orb"):
            return
        panic = self.your_life <= self.cfg.get("zuran_life_floor", 8)
        titania = self.has("Titania, Protector of Argoth")
        recursion = (self.has("Crucible of Worlds")
                     or self.has("Ramunap Excavator")
                     or self.has("Ancient Greenwarden")
                     or self.has("Conduit of Worlds")
                     or self.has("Walk-In Closet // Forgotten Cellar"))
        if not (panic or titania or recursion):
            return
        keep = 3 if panic else self.cfg.get("zuran_keep", 6)
        cap = self.cfg.get("zuran_max_sacs", 4 if panic else 2)
        for pm in list(self.board):
            if cap <= 0:
                break
            if not pm.card.is_land or not pm.tapped:
                continue
            # An Ashaya creature-land is a land you could legally sacrifice to
            # this. Deliberately not offered: sacrificing your own creatures
            # for two life is not what this card is for, and a policy that did
            # it would be inventing a play rather than modelling one.
            if sum(1 for p in self.board if p.card.is_land) <= keep:
                break
            self.board.remove(pm)
            if pm.is_token:
                self.m["zuran_sacs"] += 1
                self.gain_life(2)
                if titania:
                    self.make_tokens(1, 5, 3, "Elemental")
            else:
                self.land_died(pm.card)     # Titania's trigger lives there
                self.m["zuran_sacs"] += 1
                self.gain_life(2)
            self.m["zuran_life"] += 2
            cap -= 1

    def nonhuman_creatures(self):
        """The creatures Return of the Wildspeaker can see.

        HUMAN is the generated subtype set (decks/_evasion.py). Every token
        this deck makes -- Beast, Badger, Plant, Insect, Treefolk, Scute Swarm
        copies -- is non-Human, and so is every animated land, so the six
        Humans in the list (Augur, Azusa herself, Eternal Witness, Tireless
        Tracker, Yavimaya Elder, the staged Ka-Zar) are the whole of what this
        card cannot touch.
        """
        return [p for p in self.board if self.counts_as_creature(p)
                and p.card.name not in HUMAN]

    def return_of_the_wildspeaker(self):
        """Return of the Wildspeaker {4}{G}, Instant. Verified 2026-09-10.

            Choose one --
            * Draw cards equal to the greatest power among non-Human creatures
              you control.
            * Non-Human creatures you control get +3/+3 until end of turn.

        THE MODE CHOICE IS A POLICY, NOT AN OPTIMISER, and it is said out loud
        here because the card's whole evaluation turns on it. A pilot draws
        unless the pump actually finishes someone:

            PUMP when +3/+3 across the attackers would kill a player this turn
            who would otherwise survive -- that is the only thing the pump does
            that the draw cannot do later.
            DRAW otherwise, because this deck's one measured weakness is cards
            (2.77 land drops granted a turn, 1.33 used), and a 5/5 in a deck of
            them draws five.

        `wildspeaker_mode` forces the hand ("draw" / "pump") so the two halves
        can be measured apart, the same way every 2026-09-07 animation fix got
        its own knob.

        A FLOOR IN ONE RESPECT, and it is worth stating: this is an INSTANT and
        this engine has no instant speed. A real pilot holds it up, draws off
        the biggest creature AFTER blockers are declared, or pumps in response
        to a wipe. Modelled as a sorcery, cast in the main phase, which is
        strictly the worst of the three.
        """
        forced = self.cfg.get("wildspeaker_mode", "auto")
        mine = self.nonhuman_creatures()
        if not mine:
            return
        draw_n = max(self.power_of(p) for p in mine)

        pump = False
        if forced == "pump":
            pump = True
        elif forced == "auto" and not draw_is_safe(self, draw_n):
            # THE MODE IS THE PILOT'S, and a draw that empties the library
            # is a loss (queued item 17). The pump is always legal.
            pump = True
        elif forced == "auto":
            # Would the pump kill somebody the unpumped attack would not? The
            # attackers are the ones combat() will send: untapped, not sick.
            attackers = [p for p in mine if not p.tapped and not p.sick]
            extra = 3 * len(attackers)
            alive = OPP.living(self)
            if alive and attackers:
                # The pod splits one attack across defenders, so the honest
                # question is whether the extra damage covers the smallest
                # life total still standing that the raw attack cannot.
                raw = sum(self.power_of(p) for p in attackers)
                weakest = min(o.life for o in alive)
                pump = raw < weakest <= raw + extra
        if pump:
            self.wildspeaker_bonus += 3
            self.m["wildspeaker_pumps"] += 1
        else:
            # COUNT WHAT WAS DRAWN, NOT WHAT WAS ASKED FOR. Measured at
            # N=4,000 this asks for 30.0 cards a resolution and receives 8.2,
            # because the greatest power on a Craterhoof-pumped Scute Swarm
            # board runs into the hundreds and the library is 99 cards deep.
            # Recording draw_n here would put a number in the diagnostics that
            # is nearly four times the number of cards that actually moved.
            #
            # THE GAP WAS ALSO THE CARD'S CEILING until 2026-09-22: `draw()`
            # stopped at an empty library and nothing lost to decking. It
            # loses now (§0z42), which is why the mode choice above picks the
            # pump when the draw would empty the library. See §0z4.
            before = self.m["cards_drawn"]
            self.draw(draw_n)
            self.m["wildspeaker_draws"] += self.m["cards_drawn"] - before
            self.m["wildspeaker_asked"] += draw_n

    def _sac_fodder(self):
        return [p for p in self.board if p.is_token and p.card.is_creature
                and not p.sick]

    def draws_on_resolve(self, card) -> int:
        """How many cards resolving `card` would make you draw -- the number
        a pilot reads before CASTING it, which is optional even when the draw
        on resolution is not (queued item 17, `engine.draw_is_safe`).

        Only the scripts that draw a fixed or board-determined count. Momentous
        Fall's is the one that matters: "draw cards equal to the sacrificed
        creature's power", and after a Craterhoof every creature on this board
        has power in the hundreds -- it asked for 135 cards a decked game on
        2026-09-22 and was the largest single cause of decking.
        """
        if card.script == "draw3":
            return 3
        if (card.script == "genesis_wave"
                and self.cfg.get("genesis_wave_reveal", True)):
            # Not a draw, but the same cards leave the library: the reveal
            # takes the top X whatever is kept (§0z210). Measured unguarded
            # first -- the naive pilot (§0z42) -- `drew_from_empty` rose
            # 0.0001 -> 0.0011 a game; the old rule took three at most and
            # stays unguarded, as it was.
            return card.x_pips
        if (card.name == "Kozilek, Butcher of Truth"
                and self.cfg.get("kozilek_cast_draw", True)):
            return 4                 # "When you cast this spell, draw four"
        if card.name == LUMRA:
            return 4                 # milled, not drawn: the same cards gone
        if card.script == "momentous_fall":
            if self.cfg.get("momentous_biggest", True):
                victim = self.momentous_victim()
                return self.power_of(victim) if victim is not None else 0
            fodder = self._sac_fodder()
            return min((self.power_of(p) for p in fodder), default=0)
        return 0

    def momentous_victim(self):
        """MOMENTOUS FALL's sacrifice -- "draw cards equal to the sacrificed
        creature's power, then gain life equal to its toughness". THE OWNER'S
        POLICY (2026-10-22, §0z153, `momentous_biggest`): the non-commander,
        non-land creature with the highest power whose draw is still safe
        (`draw_is_safe`, §0z42's standing rule); none safe, the smallest. It
        was the smallest summoning-ready token."""
        pool = [p for p in self.board if p.card.is_creature
                and not p.card.is_land and p.card is not self.commander]
        if not pool:
            return None
        safe = [p for p in pool if draw_is_safe(self, self.power_of(p))]
        return (max(safe, key=self.power_of) if safe
                else min(pool, key=self.power_of))

    paid_cost = None            # what was sacrificed to cast the spell, §0z400

    def pay_sacrifice(self, card) -> None:
        """"As an additional cost to cast this spell, sacrifice a creature"
        (MOMENTOUS FALL) / "a land" (CROP ROTATION). Paid as it is cast, so a
        counterspell keeps neither (601.2h, §0z400)."""
        self.paid_cost = None
        if card.script == "momentous_fall":
            victim = self.momentous_victim()
            self.paid_cost = (self.power_of(victim), self.toughness_of(victim))
            OPP.destroy(self, victim, destroys=False)
            self.m["creatures_sacrificed"] += 1
        elif card.name == "Crop Rotation":
            lands = [p for p in self.board
                     if p.card.is_land or self.ashaya_lands()
                     and self.is_creature_land(p)]
            sac = min(lands, key=lambda p: (p.card.is_creature, not p.tapped,
                                            self.land_rank(p.card)))
            OPP.destroy(self, sac, destroys=False)
            self.m["crop_rotation_sacrificed"] += 1
            self.paid_cost = True

    def can_pay_sacrifice(self, card) -> bool:
        if card.script == "momentous_fall":
            return self.momentous_victim() is not None
        if card.name == "Crop Rotation":
            return any(p.card.is_land for p in self.board)
        return True

    def sac_for_value(self, momentous=False):
        if momentous and self.cfg.get("momentous_biggest", True):
            victim = self.momentous_victim()
            fodder = [victim] if victim is not None else []
        else:
            fodder = self._sac_fodder()
        if not fodder:
            return
        victim = min(fodder, key=self.power_of)
        p_, t_ = self.power_of(victim), self.toughness_of(victim)
        self.board.remove(victim)
        if not victim.is_token:
            self.graveyard.append(victim.card)             # it vanished, §0z389
        self.m["creatures_sacrificed"] += 1
        if momentous:
            self.draw(p_)
            self.gain_life(t_)
        self.on_creature_death(1, victim)

    def castle_step(self, units):
        """Castle Garenbrig: "{2}{G}{G}, {T}: Add six {G}. Spend this mana only
        to cast creature spells or activate abilities of creatures."

        Verified 2026-09-10 -- it is SIX mana for four, not the four-for-two it
        is often remembered as. Net +2, restricted.

        THE RESTRICTION IS WHY THIS IS NOT JUST +2 MANA, and it is the whole
        reason the ability is modelled as a separate pool rather than as
        `bonus_mana`. Six {G} that can only cast creatures is worth a great deal
        in a list holding Kozilek, Ulamog, Terastodon and Craterhoof, and
        nothing at all on a turn whose play is Genesis Wave or a land tutor.

        FIRED ONLY WHEN IT UNLOCKS SOMETHING. A pilot does not activate it for
        the sake of activating it: the check is whether some creature in hand is
        uncastable on the real mana and castable on what is left after paying
        the {2}{G}{G} plus the six. That is conservative in one known way -- it
        never activates to cast a creature it could already afford in order to
        hold the real mana open for something else -- and this engine has no
        instant-speed play to hold it open for, so the cost of that is zero.

        Returns True if it fired, so the caller knows to re-read the mana.
        """
        if self.creature_mana or not self.has("Castle Garenbrig"):
            return False
        castle = next((p for p in self.board
                       if p.card.name == "Castle Garenbrig" and not p.tapped),
                      None)
        if castle is None:
            return False
        cost = {"gen": 2, "G": 2}
        pay = can_pay(cost, units)
        if pay is None:
            return False
        used = set(pay)
        left = [u for i, u in enumerate(units) if i not in used]
        extra = [frozenset({"G"})] * 6
        unlocks = any(
            c.is_creature and not can_afford(self.cost_of(c), units)
            and can_afford(self.cost_of(c), left + extra)
            for c in self.hand)
        if not unlocks:
            return False
        self.pay_from(cost, units, pay)
        castle.tapped = True
        self.creature_mana = list(extra)
        self.m["castle_activations"] += 1
        return True

    def eldrazi_temple_ready(self) -> bool:
        """An untapped Eldrazi Temple whose second {C} has not been spent on
        an Eldrazi this turn (`cost_of`, §0z115)."""
        return (self.cfg.get("eldrazi_temple", True)
                and getattr(self, "eldrazi_temple_turn", None) != self.turn
                and any(p.card.name == "Eldrazi Temple" and not p.tapped
                        for p in self.board))

    def nykthos_step(self, units):
        """NYKTHOS, SHRINE TO NYX: "{T}: Add {C}. {2}, {T}: Choose a color.
        Add an amount of mana of that color equal to your devotion to that
        color." (Scryfall, 2026-10-06; §0z115.) Green, in this list. It was
        listed as a land tapping for {G}, which it never does, and the
        devotion ability did not exist.

        Castle Garenbrig's policy, said out loud: FIRED ONLY WHEN IT UNLOCKS
        SOMETHING -- a card in hand uncastable on the real mana and castable
        on what is left after the {2} plus the devotion mana -- and only at
        devotion 4 or more, below which tapping it for {C} is as good. The
        mana is unrestricted, so it floats in `bonus_mana` (§0z37) until the
        phase ends (§0z177). Conservative in Castle's way: never fired to cast a
        second spell beside one already affordable."""
        if not self.cfg.get("nykthos_devotion", True):
            return False
        nyk = next((p for p in self.board if p.card.name
                    == "Nykthos, Shrine to Nyx" and not p.tapped), None)
        if nyk is None:
            return False
        d = devotion(self, "G")
        if d < 4:
            return False
        own = [i for i, o in enumerate(units.owners) if o is nyk]
        rest = ManaUnits([u for i, u in enumerate(units) if i not in own],
                         [o for i, o in enumerate(units.owners)
                          if i not in own],
                         [w for i, w in enumerate(units.weights)
                          if i not in own])
        pay = can_pay({"gen": 2}, rest)
        if pay is None:
            return False
        used = set(pay)
        left = [u for i, u in enumerate(rest) if i not in used]
        extra = [frozenset({"G"})] * d
        unlocks = any(
            not c.is_land and not can_afford(self.cost_of(c), units)
            and can_afford(self.cost_of(c), left + extra)
            for c in self.hand)
        if not unlocks:
            return False
        self.pay_from({"gen": 2}, rest, pay)
        nyk.tapped = True
        self.bonus_mana.extend(FloatingMana(frozenset({"G"}))
                               for _ in range(d))
        self.m["nykthos_activations"] += 1
        self.m["nykthos_mana"] += d
        return True

    # -- turn loop -----------------------------------------------------------

    def main_phase(self, enablers_only=False, only=None):
        """`enablers_only` is the PRE-LAND main phase: deploy only what pays
        off per land drop (LAND_ENABLERS, and the commander above all), so
        that this turn's drops actually see them.

        Before this existed, `land_step` ran once before any spell resolved,
        which meant nothing cast on turn T could affect turn T's land drops at
        all. Measured cost of that, over 3,000 games: on the turn AZUSA
        HERSELF resolved the deck got 1.08 land drops instead of 3; Lotus
        Cobra was too late to see a drop in 51% of the games it resolved in;
        and 12.8% of all turns ended with an unused drop while a land was
        sitting somewhere legal to play it from. See diag_azusa_lands.py.
        """
        while True:
            self.titan_shuffle()
            units = self.available_mana()
            if not self.commander_cast and only is None:
                ccost = self.commander_cost()
                pay = can_pay(ccost, units)
                if pay is not None:
                    self.pay_from(ccost, units, pay)
                    idx = self.spells_this_turn
                    self.spells_this_turn += 1
                    self.spell_cast(self.commander)
                    if OPP.countered(self, self.commander, idx):
                        self.commander_countered()
                        continue
                    self.make_permanent(self.commander, sick=True)
                    self.commander_cast = True
                    self.ascended = self.ascended or len(self.board) >= 10
                    continue

            # CASTLE GARENBRIG, if it unlocks something, BEFORE the options are
            # built -- the six {G} are only worth making when a creature is
            # waiting on them.
            if only is None:
                if self.nykthos_step(units):
                    units = self.available_mana()
                if self.crystal_vein_step(units):
                    units = self.available_mana()
                if self.castle_step(units):
                    units = self.available_mana()
            n_real = len(units)

            # ONLY THE CARD CAST IS PRICED (§0z147). Every castable card is an
            # option, but the pick reads `rank` alone -- and `lookahead_pick`
            # reads payments only with `cast_lookahead` on -- so an option
            # carries None for its payment and `pay_of` builds it on first
            # use, from the mode and pool the option was found affordable in.
            # A third of this engine's time was payments built and discarded.
            options = []
            mode_cost = {}
            pools = {}
            pays = {}
            # CHORD OF CALLING BY THE SHARED RULE (§0z213; §0z197 A7):
            # convoke and an X chosen for the target, `engine.convoke_pool`
            # and `engine.x_plan`, as trostani plays it. `chord_convoke=False`
            # is the old rule exactly: a fixed {4}{G}{G}{G}, the biggest
            # creature of mana value 4 or less.
            chord_rule = self.cfg.get("chord_convoke", True)
            cpool = None
            plans = {}
            gsz_plans = {}           # item 45: Green Sun's Zenith's plan
            xs = {}                  # item 45: the X each option pays
            chord_in_hand = any(c.name == "Chord of Calling"
                                for c in self.hand)
            if chord_in_hand:
                self.m["chord_seen"] += 1    # either rule: the A/B's reach
            if any(c.script == "green_sun" for c in self.hand):
                self.m["gsz_seen"] += 1      # item 45: either rule, the reach
            if any(c.script == "nylea_land" for c in self.hand):
                # §0z256, either rule: the reach. Nylea's X cap ranks its
                # option in this phase whether or not it is cast.
                self.m["nylea_seen"] += 1
            if chord_rule and chord_in_hand:
                cpool = convoke_pool(self, units,
                                     self.combat_turn != self.turn)

            def pay_of(it):
                if it[1] is not None:
                    return it[1]
                k = id(it[0])
                if k not in pays:
                    pays[k] = can_pay(mode_cost[k], pools[k])
                return pays[k]

            for c in self.hand:
                if c.is_land:
                    continue
                if self.awakening_waits(c, only):
                    continue
                if (enablers_only and c.name not in LAND_ENABLERS
                        and not (c.script == "journey_of_discovery"
                                 and journey_pre_land(self))):
                    continue
                if not self.can_pay_sacrifice(c):
                    continue
                if not OPP.own_wipe_castable(self, c):
                    continue
                if OPP.hold_answer(self, c):      # item 24, change 2
                    continue
                n_draw = self.draws_on_resolve(c)
                if n_draw and not draw_is_safe(self, n_draw):
                    if c.script == "genesis_wave":
                        self.m["wave_guard_held"] += 1     # §0z210
                    continue        # casting is optional; decking is a loss
                if chord_rule and c.name == "Chord of Calling":
                    plan = x_plan(self, c, cpool)
                    if plan is not None:
                        plans[id(c)] = plan
                        options.append((c, plan[2]))
                        mode_cost[id(c)] = plan[1]
                        pools[id(c)] = cpool
                    continue
                # ITEM 45 (§0z248): each fixed-X spell's own X, behind its
                # own switch, OFF until measured. Green Sun's Zenith plans its
                # X for a target by the shared rule (`engine.x_plan`, as
                # trostani plays the same card); the other three pay the
                # LARGEST X the pool affords, never below the old fixed X
                # (`engine.largest_x`), so each is castable exactly when it
                # was and only ever cast bigger.
                if self.x_switch(c.script):
                    if c.script == "green_sun":
                        plan = x_plan(self, c, units)
                        if plan is not None:
                            gsz_plans[id(c)] = plan
                            options.append((c, plan[2]))
                            mode_cost[id(c)] = plan[1]
                            pools[id(c)] = units
                        continue
                    base = self.cost_of(c)
                    x = largest_x(c, base, units, ok=self.x_limit(c))
                    if x is not None:
                        options.append((c, None))
                        mode_cost[id(c)] = x_cost(c, base, x)
                        pools[id(c)] = units
                        xs[id(c)] = x
                    continue
                # "Spend this mana only to cast CREATURE SPELLS or activate
                # abilities of creatures", so the restricted pool is offered to
                # creatures and to nothing else. It sits AFTER the real units,
                # which is what lets the payment below tell the two apart.
                # `units + []` is a copy of `units`, so an empty restricted
                # pool is skipped rather than copied for every creature.
                pool = (units + self.creature_mana
                        if c.is_creature and self.creature_mana else units)
            # §1b: every way the card can be cast, not just the printed
            # cost. No card in this list declares one today; the point is
            # that one CAN, and check_alt_cost_coverage enforces it.
                _m = choose_mode_cost(c, self.cost_of(c), pool, g=self)
                if _m is not None:
                    options.append((c, None))
                    mode_cost[id(c)] = _m[0]
                    pools[id(c)] = pool
            if (not enablers_only and only is None and self.library
                    and self.has("Augur of Autumn")):
                top = self.library[-1]
                if top.is_creature and self._coven():
                    pay = can_pay(self.cost_of(top), units)
                    if pay is not None:
                        options.append((top, pay))
                        mode_cost[id(top)] = self.cost_of(top)
            if not options:
                break
            rank = lambda it: cast_rank(self, it[0])   # item 42
            # item 18's lookahead prices every option against ONE pool, and
            # Castle Garenbrig's restricted mana is offered to creatures only,
            # so with any of it floating this turn falls back to greedy.
            if self.creature_mana:
                pick = max(options, key=rank)
            else:
                pick = lookahead_pick(
                    self, options, units, rank,
                    cost_of=lambda it: mode_cost[id(it[0])],
                    pay_of=pay_of)
            # A CLUE BEFORE A WEAK SPELL (§0z398, `clue_rank`): when the best
            # spell left ranks below it, the {2} cracks a Clue first.
            if (not enablers_only and only is None
                    and getattr(self, "clues", 0) > 0
                    and pick[0].priority < self.cfg.get("clue_rank", 4)):
                n = self.clues
                self.crack_clues(self.available_mana(), most=1)
                if self.clues < n:
                    self.m["clues_before_spell"] += 1
                    continue
            card, pay = pick[0], pay_of(pick)
            if id(card) in plans:
                # Chord's payment is from the convoke pool: the real units
                # first, the creatures after them (`spend` taps each owner).
                self.pay_from(mode_cost[id(card)], cpool, pay)
                self.m["chord_convoked"] += sum(1 for i in pay
                                                if i >= n_real)
                remove_card(self.hand, card)
                idx = self.spells_this_turn
                self.spells_this_turn += 1
                self.spell_cast(card)
                if OPP.countered(self, card, idx):
                    self.spell_countered(card)
                    continue
                self.chord_plan = plans[id(card)]
                self.resolve(card)
                self.chord_plan = None
                continue
            if id(card) in gsz_plans:
                # Item 45: Green Sun's Zenith at the X its target needs, paid
                # from the real units (no convoke on this card).
                self.pay_from(mode_cost[id(card)], units, pay)
                self.m["x_spells_paid"] += 1
                remove_card(self.hand, card)
                idx = self.spells_this_turn
                self.spells_this_turn += 1
                self.spell_cast(card)
                if OPP.countered(self, card, idx):
                    self.spell_countered(card)
                    continue
                self.gsz_plan = gsz_plans[id(card)]
                self.resolve(card)
                self.gsz_plan = None
                continue
            # Only the REAL units tap a permanent. Anything the payment took
            # from Castle Garenbrig's pool is mana that has already been paid
            # for -- charging it to the lands as well would tap four of them to
            # spend mana the Castle made, which would make the ability a cost
            # with no benefit.
            real = [i for i in pay if i < n_real]
            from_castle = len(pay) - len(real)
            self.pay_from(mode_cost[id(card)], units, real)
            if from_castle:
                del self.creature_mana[:from_castle]
                self.m["castle_mana_spent"] += from_castle
            self.m["mana_spent"] += from_castle   # `spend` counted the real half (§0z330)
            if id(card) in xs:
                self.m["x_spells_paid"] += 1     # item 45: paid, countered or not
            from_top = bool(self.library) and card is self.library[-1]
            if from_top:
                self.library.pop()
            else:
                remove_card(self.hand, card)
            self.pay_sacrifice(card)
            idx = self.spells_this_turn
            self.spells_this_turn += 1
            if card.script == "journey_of_discovery":
                # §0z253, either rule: the A/B's reach is the CAST -- one
                # countered before the drops never resolves, and its leg
                # still differs.
                self.m["journey_cast"] += 1
            self.spell_cast(card)
            if OPP.countered(self, card, idx):
                self.spell_countered(card)
                continue
            self.cast_x = (card, xs[id(card)]) if id(card) in xs else None
            self.resolve(card)
            self.cast_x = None

    def x_switch(self, script) -> bool:
        """Item 45 (§0z248): each fixed-X spell's own switch, read as a
        literal so `tools.knobs` finds each one. All four ON: Genesis
        Wave's since 2026-11-22, Green Sun's, Animist's and Nylea's since
        2026-11-23 (the owner: "flip the switch on ALL X cards") --
        those three measured inside their bars."""
        if script == "green_sun":
            return self.cfg.get("gsz_x_plan", True)      # x_plan, FLIPPED
        if script == "genesis_wave":
            return self.cfg.get("genesis_wave_x", True)   # FLIPPED, §0z248
        if script == "animist":
            return self.cfg.get("animist_x", True)        # FLIPPED, §0z248
        if script == "nylea_land":
            return self.cfg.get("nylea_x", True)          # FLIPPED, §0z248
        return False

    def x_limit(self, card):
        """Item 45 (§0z248): the caller's limit on an X `engine.largest_x`
        may pay, each a judgement said here. None is no limit but the mana.

        GENESIS WAVE: the reveal takes the top X whatever is kept, so X stops
          where the decking guard would (`draw_is_safe`, the old rule's
          guard at its fixed 6, §0z210).
        ANIMIST'S AWAKENING: no more than the library holds -- a bigger X
          reveals nothing more.
        NYLEA'S INTERVENTION: no more than the lands left -- "up to X land
          cards", so mana past them finds nothing (§0z256)."""
        if card.script == "genesis_wave":
            return lambda x: draw_is_safe(self, x)
        if card.script == "animist":
            return lambda x: x <= max(card.x_pips, len(self.library))
        if card.script == "nylea_land":
            lands = sum(1 for c in self.library if c.is_land)
            return lambda x: x <= max(card.x_pips, lands)
        return None

    def spell_cast(self, card):
        """You cast a spell, any spell, from any of the four places this
        engine casts one; before the counterspell check, as a cast trigger is.

        PRIMEVAL BOUNTY (candidate, §0z388; Scryfall 2026-12-26): "Whenever
        you cast a creature spell, create a 3/3 green Beast creature token.
        Whenever you cast a noncreature spell, put three +1/+1 counters on
        target creature you control." The target is `counter_target`'s."""
        if card.is_creature:
            self.creature_spell_cast(card)
        for _ in range(self.count(BOUNTY)):
            if card.is_creature:
                self.make_tokens(1, 3, 3, "Beast")
                self.m["bounty_beasts"] += 1
                continue
            t = self.counter_target()
            if t is not None:
                t.counters = min(COUNTER_CAP, t.counters + 3)
                self.m["bounty_counters"] += 3

    def creature_spell_cast(self, card):
        """A creature SPELL was just cast (§0z101). Called from the two places
        this engine casts one -- the commander, and `main_phase`'s loop, which
        includes Augur of Autumn's cast from the top -- and from nowhere else:
        Chord of Calling, Green Sun's Zenith, Finale, Genesis Wave and Woodland
        Bellower put a creature onto the battlefield WITHOUT casting it, and a
        Springheart copy is not cast either. Called BEFORE the counterspell
        check, because the trigger is on CAST: a countered spell still fired it.

        DANCING FROM DARK TO DAWN: "Whenever you cast a creature spell, put X
        +1/+1 counters on target creature you control, where X is that
        spell's mana value." X is the PRINTED mana value -- a cost reduction
        (Eye of Ugin, The Great Henge) changes what you pay, not the MV.
        """
        # KOZILEK, BUTCHER OF TRUTH: "When you cast this spell, draw four
        # cards." (Scryfall, 2026-10-06; §0z114.) A CAST trigger, so it draws
        # even if the spell is countered -- and it is mandatory, which is why
        # `draws_on_resolve` reports it and the pilot does not cast Kozilek
        # into an empty library. It was missing while the card sat in
        # SCRIPTED_AZUSA, which claimed it was implemented.
        if card.name in ("Kozilek, Butcher of Truth",
                         "Ulamog, the Infinite Gyre"):
            if any(p.card.name == "Eldrazi Temple" for p in self.board):
                self.eldrazi_temple_turn = self.turn        # §0z115
        if (card.name == "Kozilek, Butcher of Truth"
                and self.cfg.get("kozilek_cast_draw", True)):
            self.draw(4)
            self.m["kozilek_draws"] += 4
        for _ in range(self.count("Dancing from Dark to Dawn")):
            t = self.counter_target()
            if t is not None and card.mv > 0:
                t.counters = min(COUNTER_CAP, t.counters + card.mv)
                self.m["dancing_counters"] += card.mv

    def _coven(self):
        # "If you control three or more creatures with different powers" --
        # an animated land IS a creature with a power while the animation
        # lasts, so it counts, same as it does for the blocker count.
        mine = [p for p in self.board if self.counts_as_creature(p)]
        powers = {self.power_of(p) for p in mine}
        return len(mine) >= 3 and len(powers) >= 3

    def planeswalker_step(self, late=True):
        """At most one loyalty ability per walker per turn, sorcery speed.

        Called twice a turn — once after the land step so the untap modes can
        feed the main phase, once after it so a Nissa cast THIS turn still
        activates the turn she lands, which is the actual rule. `pw_used`
        makes the second call a no-op for a walker the first one already used.
        """
        for perm in list(self.board):
            if perm.card.name not in PLANESWALKERS or id(perm) in self.pw_used:
                continue
            if (not late and perm.card.name == "Nissa, Worldwaker"
                    and perm.counters < 7):
                continue        # her untap is worth four mana once it is spent
            self.pw_used[id(perm)] = perm
            self.m["pw_activations"] += 1
            if perm.card.name == "Nissa, Worldwaker":
                self._nissa_worldwaker(perm)
            elif perm.card.name == "Nissa, Who Shakes the World":
                self._nissa_who_shakes(perm)
            else:
                self._nissa_sage_animist(perm)

    def _nissa_worldwaker(self, perm):
        """Nissa, Worldwaker {3}{G}{G}, loyalty 3. Verified 2026-09-07.

            +1: Target land you control becomes a 4/4 Elemental creature with
                trample. It's still a land.
            +1: Untap up to four target Forests.
            -7: Search your library for any number of basic land cards, put
                them onto the battlefield, then shuffle. Those lands become
                4/4 Elemental creatures with trample.

        The ultimate is a pile of LANDS ENTERING in a deck built entirely on
        landfall, which is why it is worth implementing even though it needs
        four turns of ticking up to reach.
        """
        if perm.counters >= 7:
            perm.counters -= 7
            basics = [c for c in self.library if c.is_land and c.name == "Forest"]
            # EVERY CARD LEAVES THE LIBRARY BEFORE ANY OF THEM ENTERS. A
            # landfall trigger can draw (Horn of Greed) or tutor, and popping
            # the library out from under this loop is the exact crash that
            # took down Genesis Wave on 2026-09-07.
            for c in basics:
                remove_card(self.library, c)
            got = []
            for c in basics:
                got.append(self.make_permanent(c, sick=True))
                self.land_entered(c, played=False)
            self.shuffle_library()
            self.animate_lands(4, 4, targets=got, trample=True,
                               permanent=True, source="Nissa, Worldwaker -7")
            self.m["pw_ultimates"] += 1
            return

        perm.counters += 1
        forests = [p for p in self.board
                   if p.card.name == "Forest" and p.tapped][:4]
        if self._untap_would_help(forests):
            for p in forests:
                p.tapped = False
            return
        # Otherwise animate the best land that could actually attack: an
        # untapped one that has been here since the turn began, and that some
        # other effect has not already animated into something bigger.
        # "Becomes a 4/4 ... It's still a land": no duration, so for good
        # (§0z399; it ended with the turn). A tapped land then still blocks
        # from the next untap step.
        lands = [p for p in self.board if p.card.is_land
                 and not p.card.is_creature and self.animation_of(p) is None]
        target = min(lands, key=lambda p: (p.tapped, p.sick), default=None)
        if target is not None:
            self.animate_lands(4, 4, targets=[target], trample=True,
                               permanent=True, source="Nissa, Worldwaker +1")

    def _nissa_who_shakes(self, perm):
        """Nissa, Who Shakes the World {3}{G}{G}, loyalty 5. Verified against
        Scryfall 2026-09-10.

            Whenever you tap a Forest for mana, add an additional {G}.
            +1: Put three +1/+1 counters on up to one target noncreature land
                you control. Untap it. It becomes a 0/0 Elemental creature with
                vigilance and haste that's still a land.
            -8: You get an emblem with "Lands you control have indestructible."
                Search your library for any number of Forest cards, put them
                onto the battlefield tapped, then shuffle.

        THE STATIC ABILITY IS NOT HERE. It is in `available_mana` and
        `engine.spend`, because it is not a loyalty ability and does not wait
        for this method -- it is live the turn she resolves, which is most of
        why she is a five-drop worth casting in a deck with 21 Forests.

        THE +1 IS A RITUAL AS WELL AS A BODY, and the untap is the half that is
        easy to miss: a land that has already been tapped for mana this turn
        comes back untapped, so the ability pays for part of itself. It is
        therefore preferred on a TAPPED land, which is the opposite of Nissa,
        Worldwaker's +1 (that one does not untap, so it wants a land that can
        still attack).

        THE ULTIMATE IS THE SAME SHAPE AS WORLDWAKER'S -7 and is implemented
        the same way, with one difference that matters in this deck: these
        lands enter TAPPED, so they are mana next turn rather than this one --
        but every one of them is still a landfall trigger as it enters. The
        emblem is not modelled: `spot_removal`, `ae_removal` and `board_wipe`
        all exclude lands already, so against the pod's removal "lands you
        control have indestructible" is worth zero. In combat it is not: an
        animated land that attacks into a block can die since §0z198, and
        the emblem would save it -- a floor (item 46, §0z197 D). Said out
        loud so the row is not read as a measurement of the whole card.
        """
        if perm.counters >= 8:
            perm.counters -= 8
            # The emblem, read since §0z231 (`indestructible_granted`); the
            # paragraph above is the old state.
            self.nissa_emblem = True
            forests = [c for c in self.library if c.is_land and c.name in FOREST]
            # Out of the library FIRST, then onto the battlefield -- the
            # Genesis Wave crash of 2026-09-07, and Worldwaker's -7 above,
            # for the same reason: a landfall trigger can draw.
            for c in forests:
                remove_card(self.library, c)
            for c in forests:
                self.make_permanent(c, sick=True, tapped=True)
                self.land_entered(c, played=False)
            self.shuffle_library()
            self.m["pw_ultimates"] += 1
            return

        perm.counters += 1
        # "up to one target NONCREATURE land": Dryad Arbor is a creature land
        # and is not a legal target, and a land some other effect has already
        # animated is a creature too. A tapped land is preferred for the untap.
        targets = [p for p in self.board if p.card.is_land
                   and not p.card.is_creature
                   and self.animation_of(p) is None]
        if not targets:
            return
        target = max(targets, key=lambda p: p.tapped)
        target.tapped = False
        target.counters += 3
        # 0/0 with three +1/+1 counters. `animate_lands` supplies the 0/0 and
        # `power_of` adds `perm.counters`, so the land is a 3/3 -- and it stays
        # a 3/3 if anything else puts counters on it later, which is the right
        # behaviour and not something a flat 3/3 animation would give.
        # For good: "lasts indefinitely" (ruling 2019-05-03; §0z399, it ended
        # with the turn), and with vigilance (`grants_vigilance`).
        self.animate_lands(0, 0, targets=[target], haste=True, permanent=True,
                           source="Nissa, Who Shakes the World +1")

    def nissa_doomed(self, perm) -> bool:
        """Is Nissa predicted to die in the pod's next round, after a +1
        (§0z276, the owner's rule (a))? Since §0z278 the pilot's own read
        of the pod's swing at her (`opponents.predicted_at_walker`): each
        combat body's chance to attack your side times what it gets through
        your blocks for her -- the expected damage reaching her loyalty
        + 1. §0z276's first predictor summed the pod's combat power, no
        attack rate and no blocks, and read her doomed seven times as often
        as she died. Off under A5's switch: the pod never attacks a walker
        there."""
        if not OPP.pod_knob(self.cfg, "pod_attacks_walkers"):
            return False
        if self.cfg.get("nissa_doom_rule", "expected") == "power":
            # §0z276's first predictor, kept to reproduce its measure
            if not OPP.you_block_on(self) or OPP.pod_turn(self) + 1 < \
                    OPP.first_attack(self):
                return False
            power = 0
            for o in OPP.living(self):
                bodies = OPP.pod_bodies(self, o)
                power += sum(bodies[k].power
                             for k in OPP.combat_bodies(bodies))
            return power >= perm.counters + 1
        after = perm.counters + 1
        return OPP.predicted_at_walker(self, after) >= after

    def _nissa_sage_animist(self, perm):
        """Nissa, Sage Animist, loyalty 3 — the back face. Verified 2026-09-07.

            +1: Reveal the top card of your library. If it's a land card, put
                it onto the battlefield. Otherwise, put it into your hand.
            -2: Create Ashaya, the Awoken World, a legendary 4/4 green
                Elemental creature token.
            -7: Untap up to six target lands. They become 6/6 Elemental
                creatures. They're still lands.

        The -2 is taken since §0z276 when she is predicted to die anyway
        (`nissa_doomed`, the owner's rule); otherwise as below. In a 40-land deck the
        +1 is a free land drop three times in five and a card the rest of the
        time, and spending to 1 loyalty gives up the -7 that untaps six lands
        as 6/6s — which, unlike the -2, can end the game on the spot.
        """
        if perm.counters >= 7:
            perm.counters -= 7
            targets = sorted((p for p in self.board if p.card.is_land),
                             key=lambda p: (not p.tapped, p.sick))[:6]
            for p in targets:
                p.tapped = False
            # "They become 6/6 Elemental creatures." No duration (§0z400).
            self.animate_lands(6, 6, targets=targets, permanent=True,
                               source="Nissa, Sage Animist -7")
            self.m["pw_ultimates"] += 1
            return

        # A second Ashaya is legendary, so one would only die (704.5j).
        if perm.counters >= 2 and not any(
                p.card.name == "Ashaya, the Awoken World" for p in self.board) \
                and self.nissa_doomed(perm):
            # §0z276, the owner's rule (a): "use the -2 when the pod's next
            # round is predicted to kill Nissa anyway" -- a 4/4 kept instead
            # of a walker lost for nothing.
            self.m["nissa_doomed_seen"] += 1         # the reach, either rule
            # ON since §0z278, with the tighter predictor (`nissa_doomed`):
            # a null, +0.0010 at T20. §0z276's first predictor lost -0.0043
            # (`nissa_doom_rule="power"` reproduces it).
            if self.cfg.get("nissa_minus_two", True):
                perm.counters -= 2
                self.make_tokens(1, 4, 4, "Ashaya, the Awoken World")
                self.m["nissa_ashaya"] += 1
                if perm.counters <= 0:
                    from edhmc.engine import walker_dies_at_zero
                    walker_dies_at_zero(self, perm)
                return

        perm.counters += 1
        if not self.library:
            return
        top = self.library.pop()
        if top.is_land:
            self.make_permanent(top, sick=True, tapped=bool(top.tapped))
            self.land_entered(top, played=False)
            self.m["lands_from_library"] += 1
        else:
            # "Put it into your hand" is not a draw, so it is deliberately not
            # counted in cards_drawn -- nothing that reads a draw trigger
            # should see this.
            self.hand.append(top)

    def eye_of_ugin_step(self, units_of=None):
        """EYE OF UGIN: "{7}, {T}: Search your library for a colorless
        creature card, reveal it, put it into your hand, then shuffle."
        (Scryfall, 2026-10-06; §0z114.) It was not implemented at all: the
        cost reduction was, so the land was a {2} discount on two cards and
        a land that taps for nothing -- the land ablation read it at -0.0109
        against a Forest.

        THE POLICY, said out loud (`eye_tutor`, default "on"): after combat,
        on the mana the turn left, FIRST among the activations -- a ten-drop
        is worth more than a Clue -- and only while no colourless creature
        is already in hand, so it fetches one at a time. It takes the
        cheapest one (Kozilek, Butcher of Truth before Ulamog, the Infinite
        Gyre), because Kozilek also draws four on cast. "Colorless creature"
        is derived: a nonland creature with no coloured pip -- Dryad Arbor's
        empty cost is a land's, and it is green."""
        if self.cfg.get("eye_tutor", "on") != "on":
            return
        eye = next((p for p in self.board if p.card.name == "Eye of Ugin"
                    and not p.tapped), None)
        if eye is None:
            return

        def colourless_creature(c):
            return (c.is_creature and not c.is_land
                    and not any(c.cost.get(k) for k in "WUBRG"))
        if any(colourless_creature(c) for c in self.hand):
            return
        targets = [c for c in self.library if colourless_creature(c)]
        if not targets:
            return
        eye.tapped = True                    # {T} is in the cost
        units = (units_of or self.available_mana)()
        pay = can_pay({"gen": 7}, units)
        if pay is None:
            eye.tapped = False
            return
        self.pay_from({"gen": 7}, units, pay)
        pick = min(targets, key=lambda c: (c.mv, c.name))
        remove_card(self.library, pick)
        self.hand.append(pick)
        self.shuffle_library()
        self.m["eye_tutors"] += 1
        if units_of is not None:
            self.m["floating_eye_tutors"] += 1       # `floating_sink`, §0z183

    def crack_clues(self, units, where=None, most=None):
        """Clue: "{2}, Sacrifice this artifact: Draw a card." Cracked while
        `units` pays {2} and a draw is safe (a Clue is optional), each one a
        counter on Tireless Tracker. `units` is computed once by the caller
        and spent from in place. `where` names a pool-emptying boundary when
        `floating_sink` is the caller (§0z183), and is counted. `most`: stop
        after that many."""
        clues = getattr(self, "clues", 0)
        stop = 0 if most is None else max(0, clues - most)
        once = self.cfg.get("clue_pay_once", True)
        if clues >= 2:
            # §0z259, either rule: the reach -- with one Clue there is no
            # second payment for the old rule to reuse.
            self.m["clue_multi_calls"] += 1
        while clues > stop and draw_is_safe(self, 1):   # a Clue is optional
            pay = can_pay({"gen": 2}, units)
            if pay is None:
                break
            self.pay_from({"gen": 2}, units, pay)
            if once:
                # §0z259: `spend` taps what it paid with and leaves it in
                # `units`, and `can_pay` does not read `tapped` -- so the
                # next Clue was paid with the SAME {2}, and every Clue cracked
                # for the price of one. The paid units leave the pool here,
                # owners and weights with them (`ManaUnits.__delitem__`), as
                # rendmaw's activations pop theirs. `clue_pay_once=False` is
                # the old free crack.
                for i in sorted(pay, reverse=True):
                    del units[i]
            self.draw(1)
            clues -= 1
            if where is not None:
                self.m["floating_clues"] += 1
                self.m[f"floating_clues_{where}"] += 1
            self.m["clues_cracked"] += 1
            for p in self.board:         # each Tracker's own trigger: a copy
                if p.card.name == "Tireless Tracker":      # has one too
                    p.counters += 1
                    self.m["tracker_counters"] += 1
        self.clues = clues

    def clue_step(self):
        """THE PILOT'S CLUES (§0z398, `clue_step`): one at a time in a main
        phase, after its spells, and what the draw gives -- a land for a drop
        still unused, a spell the mana still casts -- is played before the
        next. In main 1 that is a bigger Tireless Tracker in this attack and
        a land drop that is not lost; at the end of main 2 it is the Clues of
        the lands that came late. Eye of Ugin's search still goes first."""
        if not self.cfg.get("clue_step", True):
            return
        while getattr(self, "clues", 0) > 0 and self.result is None:
            before = self.clues
            self.eye_of_ugin_step()
            self.crack_clues(self.available_mana(), most=1)
            if self.clues >= before:
                return
            self.m["clue_steps"] += 1
            self.land_step()
            self.main_phase()

    def awakening_strikes(self) -> bool:
        """SYLVAN AWAKENING CAST AS AN ATTACK (§0z398): would it, cast now
        with every land not paying for it left untapped, kill an opponent
        this combat that the board alone does not, and leave one at most
        (`awakening_need`; "kill" asks only for the kill)? The turn's mana is
        the price: with two left to punish it, it is too much. Or is
        Craterhoof Behemoth castable behind it, with three lands to swing?"""
        card = next((c for c in self.hand if c.name == "Sylvan Awakening"),
                    None)
        if card is None:
            return False
        units = self.available_mana()
        pay = can_pay(self.cost_of(card), units)
        if pay is None:
            return False
        used = {id(units.owners[i]) for i in pay}
        lands = [p for p in self.board if p.card.is_land and not p.tapped
                 and id(p) not in used and not p.card.is_creature]
        bodies = [p for p in self.board if p.card.is_creature
                  and not p.tapped and not p.sick]
        hoof = next((c for c in self.hand
                     if c.name == "Craterhoof Behemoth"), None)
        if hoof is not None:
            keep = [i for i in range(len(units)) if i not in set(pay)]
            left = ManaUnits([units[i] for i in keep],
                             [units.owners[i] for i in keep],
                             [units.weights[i] for i in keep],
                             surplus=units.surplus)
            hp = can_pay(self.cost_of(hoof), left)
            if hp is not None:
                hu = {id(left.owners[i]) for i in hp}
                if sum(1 for p in lands if id(p) not in hu) >= 3:
                    return True
        return self.swing_kills(bodies, lands, 2, haste=True)

    def can_kill(self, attackers) -> int:
        """How many living opponents this force would each kill, alone."""
        return sum(OPP.damage_through(self, attackers, defender=o) >= o.life
                   for o in OPP.living(self)) if attackers else 0

    def awakening_waits(self, card, only) -> bool:
        """Is `card` not for this pass: outside `only`, or Sylvan Awakening,
        which only `awakening_step` casts?"""
        if only is not None:
            return card.name not in only
        return (card.name in ("Sylvan Awakening", "Rude Awakening")
                and self.cfg.get("awakening_policy", "strike") == "strike")

    def awakening_step(self, leftover=False) -> bool:
        """Cast Sylvan Awakening if it strikes; with `leftover`, after the
        main phase, if `awakening_leftover` (4) lands would still be untapped
        to swing with it. True when it was cast."""
        if self.cfg.get("awakening_policy", "strike") != "strike":
            return False
        if leftover:
            card = next((c for c in self.hand
                         if c.name == "Sylvan Awakening"), None)
            units = self.available_mana()
            pay = card and can_pay(self.cost_of(card), units)
            if not pay:
                return False
            used = {id(units.owners[i]) for i in pay}
            if sum(1 for p in self.board if p.card.is_land and not p.tapped
                   and id(p) not in used) < self.cfg.get(
                       "awakening_leftover", 4):
                return False
        elif not self.awakening_strikes():
            return False
        n = self.m["awakenings"]
        self.main_phase(only=("Sylvan Awakening",))
        if self.m["awakenings"] == n:
            return False                               # countered
        self.m["awakening_leftovers" if leftover
               else "awakening_strikes"] += 1
        if not leftover:
            self.main_phase(only=("Craterhoof Behemoth",))
        return True

    def activations(self):
        self.eye_of_ugin_step()
        self.crack_clues(self.available_mana())

        # CRYPTIC CAVES: "{1}, {T}, Sacrifice this land: Draw a card.
        # Activate only if you control five or more lands."
        #
        # THE POLICY IS THE WHOLE CARD, so it is stated rather than buried.
        # Cracking it trades a land for a card, which is a bad rate in most
        # decks and a good one here -- this deck is CARD-limited and land-rich
        # (2.77 drops granted a turn against 1.33 used). It fires when:
        #
        #   * the printed condition is met (five or more lands), AND
        #   * {1} is available and the land itself is untapped, AND
        #   * EITHER a graveyard-land recursion effect is out -- Crucible of
        #     Worlds, Ramunap Excavator or Ancient Greenwarden -- in which
        #     case the land comes BACK and the whole thing is free and
        #     repeatable, and replaying it is another landfall trigger on a
        #     drop that was going begging;
        #   * OR you control six or more lands, so sacrificing one still
        #     leaves the five the ability wants and does not cut your mana.
        #
        # The SIX is a deliberately mild threshold rather than a tuned one.
        # A stricter gate would be the "conservatism that asserts a card does
        # nothing" failure this project has paid for three times (§0r, §0s,
        # §0v); a looser one would crack it on turn five holding exactly five
        # lands, which no pilot does. `cryptic_caves_min_lands` is the knob.
        for pm in list(self.board):
            spec = SAC_DRAW_LANDS.get(pm.card.name)
            if spec is None:
                continue
            cost, needs_tap, min_lands = spec
            if needs_tap and pm.tapped:
                continue            # {T} is in the cost; a tapped land cannot
            n_lands = sum(1 for p in self.board if p.card.is_land)
            if n_lands < min_lands:
                continue            # the card's own printed condition
            recursion = self.yard_land_access()
            floor = self.cfg.get("cryptic_caves_min_lands", 6)
            if not (recursion or n_lands >= floor):
                continue
            if not draw_is_safe(self, 1):
                continue            # an activation the pilot may decline
            units = self.available_mana()
            # Its {T} is part of the cost, so it cannot also tap for the
            # {1} (§0z135, rendmaw's `backwoods_pool` rule). It could: the
            # pool held the land's own {C}, which Storm Cauldron then
            # returned to hand mid-activation. `land_pays_own_activation=True`
            # restores the old pool.
            if needs_tap and not self.cfg.get("land_pays_own_activation",
                                               False):
                backwoods_pool(units, pm)
            pay = can_pay(cost, units)
            if pay is None:
                continue
            self.pay_from(cost, units, pay)
            self.board.remove(pm)
            self.land_died(pm.card)
            self.draw(1)
            self.m["caves_cracked"] += 1

        self.utility_land_step()                 # §0z260

        # WAR ROOM: "{3}, {T}, Pay life equal to the number of colors in your
        # commanders' color identity: Draw a card." Azusa is mono-green, so
        # ONE life -- and this is one of the very few life payments in this
        # project that is actually charged. §0i is the standing finding that
        # life-loss drawbacks are free here; `your_life` is real, it is read at
        # the end of every turn by `opponents.life_check`, and nothing stopped
        # this card paying properly, so it does.
        #
        # It runs AFTER the main phase, so the {3} is genuinely spare mana: a
        # pilot with a spell to cast casts it. The tap is the real cost and it
        # is modelled by the tap -- a War Room that draws produced no mana this
        # turn, which is why a colourless utility land that draws is not
        # strictly better than a Forest in a deck with {G}{G} costs in it.
        for pm in list(self.board):
            if pm.card.name != "War Room" or pm.tapped:
                continue
            if not draw_is_safe(self, 1):
                continue            # an activation the pilot may decline
            if not EN.would_pay_life(self, 1):
                continue            # 119.4, and the last life is not paid
            if not self.pay({"gen": 3}):
                continue
            pm.tapped = True
            EN.pay_life(self, 1)
            self.draw(1)
            self.m["war_room_draws"] += 1

        # The 2026-09-13 candidates' activated abilities. Both run here, after
        # combat, for the reason War Room's note gives: the mana they spend is
        # then genuinely spare -- a pilot with a spell to cast casts it.
        self.expedition_map_step()
        self.zuran_orb_step()

        # Perilous Forays: {1}, sac a creature -> tutor a basic land to the
        # battlefield tapped. Token fodder only -- see the shilgengar.py
        # aristocrats-policy note this mirrors: never sac a real card.
        if self.has("Perilous Forays"):
            # No {T}: a token made this turn is fodder too, and only mana and
            # Forests limit it (§0z399; it was two a turn, unsick). THE
            # POLICY: tokens a landfall will replace, or of power 1 or less.
            for _ in range(60):
                fodder = [p for p in self.board
                          if p.is_token and p.card.is_creature]
                p = min(fodder, key=lambda p: (self.power_of(p), not p.tapped),
                        default=None)
                if p is None or (self.power_of(p) > 1
                                 and not self.landfall_bodies()):
                    break
                land = next((c for c in self.library if c.is_land and c.name == "Forest"), None)
                if land is None or not self.pay({"gen": 1}):
                    break
                self.board.remove(p)
                self.m["creatures_sacrificed"] += 1
                self.on_creature_death(1, p)
                remove_card(self.library, land)
                self.make_permanent(land, sick=False, tapped=True)
                self.searched()              # before the landfall it causes
                self.land_entered(land, played=False)
        self.myriad_landscape_step()
        self.petrified_field_step()

    def petrified_field_step(self):
        """PETRIFIED FIELD: "{T}: Add {C}. {T}, Sacrifice this land: Return
        target land card from your graveyard to your hand." (Scryfall,
        2026-10-06; §0z115.) Not modelled before: a colourless land.

        THE POLICY: after combat, while it is untapped, when the graveyard
        holds a land and the hand holds fewer lands than next turn's drops,
        and only while nothing already lets the deck play lands from the
        graveyard (`yard_land_access`: then the yard IS a hand). It returns
        a fetch first -- two landfalls when replayed -- else the land the
        deck has least of. The Field itself goes to the graveyard (a land
        dying, `land_died`)."""
        if not self.cfg.get("petrified_field", True) or self.yard_land_access():
            return
        field = next((p for p in self.board if p.card.name
                      == "Petrified Field" and not p.tapped), None)
        if field is None:
            return
        yard = [c for c in self.graveyard if c.is_land]
        if not yard:
            return
        if sum(1 for c in self.hand if c.is_land) >= self.land_drops_for_turn():
            return
        pick = max(yard, key=lambda c: (c.script in FETCH_SCRIPTS,
                                        c.name != "Forest", c.name))
        self.board.remove(field)
        self.land_died(field.card)
        remove_card(self.graveyard, pick)
        self.hand.append(pick)
        self.m["petrified_returns"] += 1

    def crystal_vein_step(self, units):
        """CRYSTAL VEIN: "{T}: Add {C}. {T}, Sacrifice this land: Add {C}{C}."
        (Scryfall, 2026-10-06; §0z115.) Castle Garenbrig's policy: only when
        the extra {C} unlocks a card in hand this turn. The two {C} float in
        `bonus_mana` (§0z37); the Vein goes to the graveyard (`land_died`)."""
        if not self.cfg.get("crystal_vein", True):
            return False
        vein = next((p for p in self.board if p.card.name == "Crystal Vein"
                     and not p.tapped), None)
        if vein is None:
            return False
        rest = [u for u, o in zip(units, units.owners) if o is not vein]
        extra = rest + [frozenset({"C"})] * 2
        if not any(not c.is_land and not can_afford(self.cost_of(c), units)
                   and can_afford(self.cost_of(c), extra)
                   for c in self.hand):
            return False
        self.board.remove(vein)
        self.land_died(vein.card)
        self.bonus_mana.extend(FloatingMana(frozenset({"C"})) for _ in range(2))
        self.m["crystal_vein_sacs"] += 1
        return True

    def myriad_landscape_step(self):
        """Myriad Landscape: "{2}, {T}, Sacrifice this land: Search your
        library for up to two basic land cards that share a land type, put
        them onto the battlefield tapped, then shuffle." (Scryfall,
        2026-10-06; §0z113.) Two Forests here -- the only basic type in the
        list. POLICY: after combat, on spare mana, once it can tap (it enters
        tapped), while a Forest is left to find -- War Room's reasoning above.
        Two landfall triggers, and the sacrifice is a land leaving."""
        for pm in [p for p in self.board if p.card.script == "myriad"]:
            if pm.tapped or pm not in self.board:
                continue
            if not any(c.is_land and c.name == "Forest" for c in self.library):
                return
            pm.tapped = True                 # {T} is in the cost
            if not self.pay({"gen": 2}):
                pm.tapped = False
                return
            self.board.remove(pm)
            self.land_died(pm.card)
            found = []
            for _ in range(2):
                forest = next((c for c in self.library if c.is_land and c.name == "Forest"),
                              None)
                if forest is None:
                    break
                remove_card(self.library, forest)
                self.make_permanent(forest, sick=False, tapped=True)
                found.append(forest)
            self.shuffle_library()           # "...then shuffle", before landfall
            for forest in found:
                self.land_entered(forest, played=False)
            self.m["myriad_cracked"] += 1

    def precombat_step(self):
        """Activated abilities a pilot uses BEFORE attacking, with the mana
        the main phase left (§0z101). Everything else this engine activates
        waits for `activations()`, after combat, so that its mana is spare;
        these two are here because what they buy is only worth it BEFORE the
        attack.

        LANDER TOKENS first: "{2}, {T}, Sacrifice this token: Search your
        library for a basic land card, put it onto the battlefield tapped,
        then shuffle." The land ENTERS, so it is a landfall trigger, and
        cracking it before combat is what lets Glacier Godmaw's pump and
        haste, Bristly Bill's counter and a Racetrack Bird's +1/+0 reach this
        attack. Always cracked when a Forest is left to find -- a land and a
        landfall for {2} has no case in this list where holding it is right.

        BRISTLY BILL second, so it doubles the counters the Landers' landfall
        just placed: "{3}{G}{G}: Double the number of +1/+1 counters on each
        creature you control." Repeatable, so it is activated while
        affordable and while your creatures carry at least
        `bristly_min_counters` counters between them (default 2): five mana
        for one counter is a bad trade a pilot would not make, and the
        postcombat main phase can still want the mana.
        """
        for pm in list(self.board):
            if pm.card.name != "Lander token" or pm.tapped:
                continue
            forest = next((c for c in self.library if c.is_land and c.name == "Forest"), None)
            if forest is None:
                break
            if not self.pay({"gen": 2}):
                break
            self.board.remove(pm)
            remove_card(self.library, forest)
            self.make_permanent(forest, tapped=True)
            self.shuffle_library()
            self.m["landers_cracked"] += 1
            self.land_entered(forest, played=False)
        if not self.has("Bristly Bill, Spine Sower"):
            return
        floor = self.cfg.get("bristly_min_counters", 2)
        for _ in range(20):             # a runaway guard, not a rule
            mine = [p for p in self.board
                    if self.counts_as_creature(p) and p.counters > 0
                    and "Planeswalker" not in p.card.types]
            total = sum(p.counters for p in mine)
            if total < floor:
                break
            if not self.pay({"gen": 3, "G": 2}):
                break
            for p in mine:
                p.counters = min(COUNTER_CAP, p.counters * 2)
            self.m["bristly_activations"] += 1
            self.m["bristly_counters_added"] += total

    def grants_vigilance(self, perm) -> bool:
        """`opponents.vigilant`'s engine hook: Glacier Godmaw's "gain
        vigilance ... until end of turn" this turn (§0z186)."""
        if id(perm) in self.eot_vigilance:
            return True
        anim = self.animation_of(perm) if perm.card.is_land else None
        return (anim is not None
                and anim["source"] == "Nissa, Who Shakes the World +1")

    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------
    # Attackers tap as they are DECLARED (508.1f), through the shared
    # `BaseGame.declare_attackers`, as in every engine; the damage step and
    # the end of combat are the shared ones too. ONE attack at the whole pod,
    # and `dmg` is the BOUNDED figure -- damage past a player's life total is
    # meaningless and in this deck it was 98.5% of the number; `raw_damage`
    # keeps the unbounded total. This engine tapped
    # them after combat damage until §0z329, so an attacking land or mana
    # creature could still pay a landfall cost mid-combat. There is no
    # switch back: it was a rules violation, not a choice
    # (`tests/test_attackers_tap.py`).
    def combat_begins(self):
        AT.drop_auras(self)
        self.combat_turn = self.turn                         # §0z213

    def choose_attackers(self):
        # GLACIER GODMAW's haste (§0z101): a creature that was sick when one of
        # its triggers resolved this turn may attack. `eot_haste` holds only
        # those; nothing else grants a creature haste in this engine.
        hasted = self.eot_haste
        attackers = [p for p in self.board if p.card.is_creature
                    and not p.tapped and (not p.sick or id(p) in hasted)
                    and not (p.card.name == "Wayward Swordtooth" and not self.ascended)]
        self.m["godmaw_hasted"] += sum(1 for p in attackers
                                      if p.sick and id(p) in hasted)
        # ANIMATED LANDS ATTACK AS THEMSELVES. They used to be fabricated as
        # throwaway 2/2 token Permanents that were never on the battlefield,
        # which meant tapping them for the attack tapped nothing: the same
        # lands then paid for the postcombat main phase. The real permanent is
        # tapped below with every other attacker, so the mana is really spent.
        if self.legacy_animation:
            # THE PRE-2026-09-07 PATH, kept so the committed ablation table
            # can be reproduced. Every untapped land became a throwaway 2/2
            # Permanent that was never on the battlefield: it could not be
            # tapped by attacking, so the same lands still paid for the
            # postcombat main phase, and it vanished at end of turn so it
            # never blocked. `cfg["land_animation"]="legacy"` selects it.
            for p in self.board:
                if p.card.is_land and not p.tapped:
                    tok = Card(name="animated land",
                               types=frozenset({"Creature"}),
                               power=2, toughness=2)
                    attackers.append(Permanent(card=tok, sick=False,
                                               tapped=False))
        n_animated = 0
        for p in self.board:
            if p.card.is_creature or p.tapped:
                continue          # creature-lands are already in `attackers`
            anim = self.animation_of(p)
            if anim is None or (p.sick and not anim["haste"]
                                and id(p) not in hasted):
                continue
            attackers.append(p)
            n_animated += 1
        # BLOCKERS FOR THE POD (§0z186), once the animated lands are in the
        # attack; `n_animated` counts the ones still sent.
        if not self.legacy_animation:
            sent = OPP.hold_back(self, attackers)
            if len(sent) < len(attackers):
                n_animated = sum(1 for p in sent if not p.card.is_creature)
                attackers = sent
        if n_animated:
            self.m["animated_attacks"] += n_animated
            # What the animation was WORTH this combat, defined as its
            # marginal contribution: the damage that got through with the
            # lands in the attack, minus what would have got through without
            # them. Chump blocks make that smaller than the lands' total
            # power, which is the point of measuring it this way rather than
            # summing their power.
            without = OPP.damage_through(
                self, [p for p in attackers
                       if p.card.is_creature or self.animation_of(p) is None])
            self.m["animated_damage"] += (OPP.damage_through(self, attackers)
                                          - without)
        # Annihilator 4: Kozilek / Ulamog force the defending opponent to
        # sacrifice up to four permanents. Approximated as reducing that
        # opponent's abstract `creatures` float -- value denial, not damage.
        for p in attackers:
            if p.card.name in ("Kozilek, Butcher of Truth", "Ulamog, the Infinite Gyre"):
                living = OPP.living(self)
                if living:
                    victim = min(living, key=lambda o: o.life)
                    if OPP.RZ.on(self):
                        OPP.RZ.rival_gives(self, victim, 4)       # §0z366
                    else:
                        # "sacrifices": the defender gives up its smallest,
                        # and each is a death (item 24, change 1)
                        OPP.kill_pod_count(self, victim, 4, biggest=False)
        # MOLE MAN'S MOLOIDS: "Whenever this token attacks, you MAY mill a
        # card." A POLICY (§0z101): mill only while a land in the graveyard is
        # playable AND a land drop is still unused this turn, so a land milled
        # here can be played in the second land step -- otherwise the mill is
        # a coin flip that loses a card nearly two times in three. Never below
        # `moloid_mill_floor` cards, because decking is a loss (§0z42) and a
        # mill is not a draw `draw_is_safe` would see.
        floor = self.cfg.get("moloid_mill_floor", 10)
        for p in attackers:
            if p.card.name != "Moloid token":
                continue
            if not (self.yard_land_access()
                    and self.land_drops_used < self.land_drops_for_turn()
                    and len(self.library) > floor):
                continue
            c = self.library.pop()
            self.graveyard.append(c)
            self.m["moloid_mills"] += 1
            if c.is_land:
                self.m["moloid_mill_lands"] += 1
        return attackers



    # ---- the turn's phases (BaseGame.take_turn, §0z328) ---------------
    EOT_STATE = ("craterhoof_bonus",   # Craterhoof Behemoth
                 "wildspeaker_bonus",  # Return of the Wildspeaker
                 "eot_pt",             # Glacier Godmaw, Racetrack Bird
                 "eot_haste",          # Glacier Godmaw
                 "eot_vigilance")      # Glacier Godmaw (§0z186)
    # A decided game stops after main 1, and where `turn_main2` returns True
    # (not at its end: its pool emptied after the last check).
    TURN_GATES = frozenset({"main1"})
    TURN_STATE = {"craterhoof_bonus": 0,
                  "craterhoof_pumped": dict,        # §0z258: "until end of turn"
                  "wildspeaker_bonus": 0,
                  "eot_pt": dict,                   # Godmaw / Racetrack Bird pumps
                  "eot_haste": dict,                # Godmaw's haste, §0z101
                  "eot_vigilance": dict,            # Godmaw's vigilance, §0z186
                  # Castle Garenbrig's pool empties with the turn.
                  "creature_mana": list,
                  # "the second time this ability has resolved THIS TURN"
                  # (Nissa, Resurgent Animist): a per-turn counter.
                  "animist_resolutions": 0,
                  "pw_used": dict,
                  "legacy_animation": False,
                  "journey_drops": 0}               # §0z253: "this turn" ends here

    def before_untap(self):
        AT.drop_auras(self)
        # Floating mana empties with the turn; an unspent Treasure stays (§0z153).
        self.bonus_mana = [f for f in self.bonus_mana
                           if isinstance(f, TreasureMana) and not f.tapped]
        # "Until your next turn" ends HERE, at the start of it -- which is what
        # gave Sylvan Awakening's lands the pod's whole round as blockers.
        self.expire_animations()

    def turn_upkeep(self):
        # UPKEEP, which is a real step and only matters for one card so far.
        # Verdant Kraken triggers "at the beginning of each player's upkeep",
        # and YOURS is the one that happens here -- after the untap (so the
        # token that arrives is sick, 302.6) and before the draw. The pod's
        # three are taken where the pod's round is (`after_float`).
        YO.hall(self)                                # Hall of Gemstone, §0z382
        self.hall_colour = None
        self.verdant_kraken_tokens(1)
        self.titan_shuffle()

    def turn_draw(self):
        before = len(self.hand)
        self.draw(1)
        # SYLVAN LIBRARY (item 24 change 4; was KNOWN_BLIND): the draw step's
        # two more, the shared rule. No-ops without the card.
        sylvan_library(self, before)
        memory_jar_crack(self)              # §0z228: before the land drops

    def turn_main1(self):
        # ENABLERS BEFORE DROPS. Azusa's own +2, Exploration, Oracle, and
        # every landfall payoff have to be on the battlefield before the land
        # drops are spent, or they contribute nothing on the turn they arrive.
        self.stone_step()
        self.homeward_step()
        self.main_phase(enablers_only=True)
        self.elder_step()
        self.land_step()
        # Sorcery speed, before the main phase, so an untap mode feeds it.
        self.planeswalker_step(late=False)
        if self.awakening_step() or self.rude_step():
            return                          # the mana is attacking, §0z398
        self.main_phase()
        if self.ranger_loop() and self.result is None:        # §0z386
            self.main_phase()
        # A drop the main phase unlocked is used before combat, §0z400.
        if self.result is None and self.playable_lands() \
                and self.land_drops_used < self.land_drops_for_turn():
            self.land_step()
        self.clue_step()
        self.awakening_step(leftover=True)

    def turn_combat(self):
        # Again, so a walker CAST this main phase still activates the turn she
        # lands. `pw_used` makes this a no-op for one that already has.
        self.planeswalker_step()
        self.precombat_step()               # Landers, Bristly Bill (§0z101)
        self.empty_mana_pool("main1")       # the end of main phase 1, §0z177
        self.combat()
        self.titan_shuffle()
        self.empty_mana_pool("combat")      # the end of combat

    def turn_main2(self):
        self.titan_shuffle()
        self.homeward_step()
        self.greater_good_step()
        self.elder_step(spare=True)
        self.activations()
        # A SECOND LAND STEP, mirroring rendmaw's two `play_land` calls: drops
        # granted or unlocked by something cast after the first one (a Wayward
        # Swordtooth that only just Ascended, an Oracle cast postcombat) are
        # still usable, and `land_drops_for_turn()` is re-read here.
        self.land_step()
        self.main_phase()
        self.planeswalker_step()      # one cast in main 2 activates now, §0z400
        if self.result is not None:
            return True
        # A LAND DRAWN IN MAIN 2 (§0z187, `late_land_main2`): the land step
        # above ran as main 2 began. Azusa's land step reads its own zones
        # (hand, the library's top, the graveyard), so it is asked directly
        # rather than through `late_land_drop`'s hand-only gate -- but ONLY
        # when a drop is left and a land is playable, so this call plays a
        # land or does nothing: with none, `land_step` would ask Quirion
        # Ranger for a bounce, a new play rather than a land drawn in main 2.
        # The main phase re-runs only when a land was played. Not
        # bit-identical when it plays nothing (§0z187): two COUNTERS can move
        # -- `reroll_fetches`, counted when `choose_land` picks a fetch that
        # Horn of Greed's check then declines, and `animated_blocker_turns`,
        # when `playable_lands` flushes Storm Cauldron's returns before that
        # end-of-turn count instead of after.
        if (late_land_main2(self) and self.cfg.get("late_land_drop", True)
                and self.land_drops_used < self.land_drops_for_turn()
                and self.playable_lands()):
            before = self.land_drops_used
            self.land_step()
            if self.land_drops_used > before:
                self.m["late_land_drops"] += 1
                self.main_phase()
                if self.result is not None:
                    return True
        if self.ranger_loop():                                # §0z386
            if self.result is None:
                self.main_phase()
            if self.result is not None:
                return True
        self.clue_step()
        if self.result is not None:
            return True
        self.empty_mana_pool("main2")       # the end of main phase 2: none for the pod

    def turn_end(self):
        # THE GREAT HENGE's second half: "{T}: Add {G}{G}. You gain 2 life."
        # The mana is a `mana_ability` and needs no code. The LIFE is taken
        # HERE, at the end of the turn and after the last main phase, because
        # that is when a pilot takes it: tapping the Henge earlier would hand
        # it two mana the casting might have wanted. Two life a turn is small
        # and it is not nothing -- life decides games since pod v3 (§0i).
        for p in self.board:
            if p.card.name == "The Great Henge" and not p.tapped:
                p.tapped = True
                self.gain_life(2)
                self.m["henge_life"] += 2

    def floated_mana(self) -> int:
        return len(self.available_mana())

    def after_float(self):
        # "To solve -- you control seven or more lands. (If unsolved, solve at
        # the BEGINNING OF YOUR END STEP.)" Checked here rather than
        # continuously, because the card says so: a Case that reaches seven
        # lands mid-turn does not give you top access until the next turn.
        # Once solved it stays solved -- there is no unsolve.
        if not self.hothouse_solved and self.has("Case of the Locked Hothouse"):
            if sum(1 for p in self.board if p.card.is_land) >= 7:
                self.hothouse_solved = True
                self.m["hothouse_solved_turn"] = self.turn
        memory_jar_return(self)             # "at the beginning of the next end step"
        # END OF TURN. Rude Awakening's mode and Nissa's +1 stop here; Sylvan
        # Awakening's does not, which is the only reason its lands ever block.
        self.expire_animations(end_of_turn=True)
        self.m["animated_blocker_turns"] += sum(
            1 for p in self.board if not p.card.is_creature
            and self.animation_of(p) is not None)
        # THE POD'S THREE UPKEEPS. `pod_phase` is one block standing for the
        # whole round (§0z30), so the three opponents' upkeep triggers are
        # taken here, BEFORE it: the tokens exist while the pod acts, which
        # means they are bodies in `board_threat` drawing removal and attacks
        # at you. A real cost of the card, and the model sees it.
        if not azusa_seat_upkeeps(self):
            self.verdant_kraken_tokens(3)   # each opponent's own, under §0z179
        self.cauldron_flush()               # §0z135: before the pod's turn


def azusa_seat_upkeeps(g) -> bool:
    """Do the pod's upkeep triggers (Verdant Kraken) run AT each opponent's
    upkeep, one per opponent who takes a turn (§0z179,
    `azusa_seat_upkeeps`)?"""
    return (g.cfg.get("opponents", True)
            and g.cfg.get("azusa_seat_upkeeps", True))


MEMORY_JAR = "Memory Jar"


def memory_jar_crack(g) -> None:
    """MEMORY JAR (Scryfall 2026-11-17): "{T}, Sacrifice this artifact: Each
    player exiles all cards from their hand face down and draws seven cards.
    At the beginning of the next end step, each player discards their hand
    and returns to their hand each card they exiled this way." §0z184 item 8,
    §0z228.

    WHEN is a pilot's rule, said out loud: after your draw step and before
    the land step, so the seven feed the land drops and both main phases, on
    a turn when the hand holds `memory_jar_hand` (2) cards or fewer -- a
    weak hand, which seven new cards beat and which comes back at the end
    step. Never when the seven would deck you (`draw_is_safe`). A Jar cast
    this turn waits for the next: it is cracked here only. The artifact
    needs no mana and has no summoning sickness (302.6 is creatures).

    THE POD'S HALF (§0z348, with real decks) is only what it costs them:
    seven cards of each library, into the graveyard. NOT MODELLED: the
    instants among the seven, for your turn: a small ceiling. The old rule was the card blank (§0z335)."""
    if g.jar_exiled is not None:
        return
    jar = next((p for p in g.board if p.card.name == MEMORY_JAR
                and not p.tapped), None)
    if jar is None or len(g.hand) > g.cfg.get("memory_jar_hand", 2):
        return
    if not draw_is_safe(g, 7):
        return
    g.board.remove(jar)
    g.graveyard.append(jar.card)
    g.jar_exiled, g.hand = g.hand, []
    g.draw(7)
    PD.they_mill(g, 7)
    g.m["memory_jar_cracks"] += 1


def memory_jar_return(g) -> None:
    """Memory Jar's delayed trigger, at the beginning of your end step:
    discard the hand (a land discarded is in the graveyard, where this deck
    can play it), return the exiled cards."""
    if g.jar_exiled is None:
        return
    g.m["memory_jar_discarded"] += len(g.hand)
    g.graveyard.extend(g.hand)
    g.hand, g.jar_exiled = g.jar_exiled, None


def take_turn(g):
    """The module's entry point, kept for its callers: the turn itself is
    `engine.BaseGame.take_turn` (§0z328)."""
    g.take_turn()


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: AzusaGame(deck, commander, cfg, seed),   # §0z328
                    take_turn, cfg)


# ---------------------------------------------------------------------------
# The LAND_ENABLERS set, checked rather than claimed
# ---------------------------------------------------------------------------

def check_land_enabler_coverage():
    """Every card this engine reads BY NAME when deciding how many lands it
    may play, where it may play them from, or what happens when one enters,
    must also be in LAND_ENABLERS -- or it will be deployed after the land
    drops and do nothing on the turn it arrives.

    WHY THIS IS DERIVED AND NOT A SECOND HAND-WRITTEN LIST. A name set that
    nothing checks is a claim, and this repo has been bitten by that exact
    shape twice already: `ablation.SCRIPTED_*` printed five fully-implemented
    cards as MODEL-BLIND on 2026-09-04, and `tag_flying.py` measured two
    fliers as ground creatures on 2026-09-05. Both were a hand-written list
    that the deck moved past. So the authority here is the ENGINE ITSELF --
    the three methods below ARE the definition of "land-relevant" -- and the
    set is checked against them at import. A new landfall payoff added to
    `land_entered` and forgotten here fails loudly instead of silently
    scoring low. KNOWN_ISSUES.md 0q.
    """
    # WIDENED 2026-10-03 (§0z101). It watched the four methods above and NOT
    # the payoffs themselves, which live in `_landfall_payoffs` -- so the
    # payoff list, the thing this set most exists for, was exactly what the
    # check could not see (§0z15: a check that skips a category has its blind
    # spot there). `top_access` and `yard_land_access` are the zone grants
    # that `playable_lands` delegates to.
    watched = (AzusaGame.land_entered, AzusaGame.land_drops_for_turn,
               AzusaGame.playable_lands, AzusaGame.land_died,
               AzusaGame._landfall_payoffs, AzusaGame._landfall_last,
               AzusaGame.top_access, AzusaGame.yard_land_access)
    named = set()
    for fn in watched:
        named |= set(re.findall(r'self\.(?:has|count)\("([^"]+)"\)',
                                inspect.getsource(fn)))
    missing = named - LAND_ENABLERS
    if missing:
        raise AssertionError(
            "edhmc/azusa.py: these cards are read by the land logic but are "
            "NOT in LAND_ENABLERS, so they would be deployed after the land "
            "drops and do nothing the turn they land:\n"
            + "".join(f"    {n}\n" for n in sorted(missing))
            + "Add them to LAND_ENABLERS, or take them out of the land logic.")
    return named


def check_planeswalker_coverage():
    """Every Planeswalker in the deck must have a starting loyalty here.

    Same rule as check_land_enabler_coverage() above and the same reason for
    it (KNOWN_ISSUES.md 0q): a walker missing from PLANESWALKERS enters with
    counters=0, is never picked up by planeswalker_step(), and sits there as
    an inert permanent scoring like a blank -- which is exactly the state BOTH
    Nissas were in until 2026-09-07, with nothing anywhere saying so.

    CANDIDATES ARE CHECKED TOO, added 2026-09-10, because a candidate is where
    a new Planeswalker actually enters this project -- `candidates.py` swaps it
    into the list and measures it, and a walker with no entry here would be
    measured as an inert permanent and reported as a bad card. Nissa, Who
    Shakes the World arrived exactly that way. This is the same widening
    check_dynamic_pt_coverage() already has, and for the same reason.

    The deck is imported inside the function because decks import the engine,
    not the other way round.
    """
    from edhmc.decks import azusa_v1
    deck, _ = azusa_v1.build()
    module_cards = [v for a in dir(azusa_v1) if a.isupper()
                    for v in [getattr(azusa_v1, a)]
                    if type(v).__name__ == "Card"]
    missing = ({c.name for c in list(deck) + module_cards
                if "Planeswalker" in c.types}
               - set(PLANESWALKERS))
    if missing:
        raise AssertionError(
            "edhmc/azusa.py: these Planeswalkers have no entry in "
            "PLANESWALKERS, so they would enter with zero loyalty and never "
            "activate an ability:\n"
            + "".join(f"    {n}\n" for n in sorted(missing)))
    return missing


def check_dynamic_pt_coverage():
    """Every name in DYNAMIC_PT_LANDS must be a real card somewhere.

    These cards are printed */* and are therefore DEFINED with power=0 and
    toughness=0, with `power_of` / `toughness_of` supplying the land count.
    A name misspelled here is silently a 0/0: it enters, dies as a
    state-based action, and its row reads as a bad card rather than a broken
    one. That is the §0q failure with a worse symptom than usual, because a
    0/0 does not merely under-score -- it never exists.

    Checked against the deck AND the candidate list, because a candidate is
    exactly where a new */* card enters this project.
    """
    from edhmc.decks import azusa_v1
    deck, cmd = azusa_v1.build()
    known = {c.name for c in deck} | {cmd.name}
    # Module-level candidates too, discovered the same way audit_cards.py
    # discovers them, so this cannot drift from what that tool checks.
    module_cards = [v for a in dir(azusa_v1) if a.isupper()
                    for v in [getattr(azusa_v1, a)]
                    if type(v).__name__ == "Card"]
    known |= {c.name for c in module_cards}
    # DYNAMIC_PT_NAMED_LANDS (Captain Pike, 2026-10-23) is the same shape
    # with a different count, so every clause below covers it too.
    dynamic = DYNAMIC_PT_LANDS | DYNAMIC_PT_NAMED_LANDS
    unknown = dynamic - known
    if unknown:
        raise AssertionError(
            "edhmc/azusa.py: DYNAMIC_PT_LANDS names no card in the deck or "
            "the candidate list, so nothing would ever match it and the "
            "card it was meant to describe is a 0/0:\n"
            + "".join(f"    {n}\n" for n in sorted(unknown)))
    # A card in this set that is NOT defined 0/0 was almost certainly added by
    # accident, and the symptom is silent and large: its printed P/T is
    # DISCARDED and replaced by the land count, so a 3/2 becomes a 16/16 in a
    # deck that reaches sixteen lands. This fired for real on 2026-09-10 --
    # Ka-Zar of the Savage Land was added to this set instead of
    # LAND_ENABLERS by a sed whose anchor matched both blocks, and it was
    # MEASURED as a */* before anyone noticed. §0z3.
    wrong_pt = {c.name for c in module_cards
                if c.name in dynamic and c.is_creature
                and (c.power, c.toughness) != (0, 0)}
    if wrong_pt:
        raise AssertionError(
            "edhmc/azusa.py: these cards are in DYNAMIC_PT_LANDS but are NOT "
            "defined 0/0, so their printed power and toughness are being "
            "silently thrown away and replaced by your land count:\n"
            + "".join(f"    {n}\n" for n in sorted(wrong_pt)))

    # And the reverse: a */* card defined 0/0 that nobody added here.
    zero_pt = {c.name for c in module_cards
               if c.is_creature and c.power == 0 and c.toughness == 0}
    # A 0/0 that ENTERS WITH COUNTERS (Mossborn Hydra) is not stranded -- but
    # only if the name in ENTERS_WITH_COUNTERS is a real card, checked below,
    # or a misspelling would exempt nothing and silence the check (§0z101).
    stranded = zero_pt - dynamic - set(ENTERS_WITH_COUNTERS)
    unknown_ewc = set(ENTERS_WITH_COUNTERS) - known
    if unknown_ewc:
        raise AssertionError(
            "edhmc/azusa.py: ENTERS_WITH_COUNTERS names no card in the deck "
            "or the candidate list:\n"
            + "".join(f"    {n}\n" for n in sorted(unknown_ewc)))
    if stranded:
        raise AssertionError(
            "edhmc/azusa.py: these candidate creatures are defined 0/0 but "
            "are not in DYNAMIC_PT_LANDS, so they are literally 0/0 and die "
            "on arrival:\n"
            + "".join(f"    {n}\n" for n in sorted(stranded)))
    return unknown


def check_dynamic_cost_coverage():
    """Every name in DYNAMIC_COST must be a real card, and must be the same set
    cost_of() actually special-cases.

    The failure this prevents is quiet in both directions. A name misspelled
    HERE leaves the card at its printed cost -- The Great Henge at nine mana
    and Sapling Nursery at eight, neither of which anybody ever pays -- so the
    card resolves in a handful of games and its row reads as a bad card. A card
    reduced in cost_of() and missing from here is the opposite: nothing checks
    it at all, and the set stops describing the engine, which is how
    `SCRIPTED_*` went stale twice (§0q).
    """
    from edhmc.decks import azusa_v1
    deck, cmd = azusa_v1.build()
    known = {c.name for c in deck} | {cmd.name}
    known |= {v.name for a in dir(azusa_v1) if a.isupper()
              for v in [getattr(azusa_v1, a)] if type(v).__name__ == "Card"}
    unknown = DYNAMIC_COST - known
    if unknown:
        raise AssertionError(
            "edhmc/azusa.py: DYNAMIC_COST names no card in the deck or the "
            "candidate list, so the reduction would never apply and the card "
            "would be cast at its printed cost:\n"
            + "".join(f"    {n}\n" for n in sorted(unknown)))
    # And the reverse: what cost_of() actually reduces, read off the source.
    reduced = set(re.findall(r'card\.name == "([^"]+)"',
                             inspect.getsource(AzusaGame.cost_of)))
    drift = reduced - DYNAMIC_COST
    if drift:
        raise AssertionError(
            "edhmc/azusa.py: cost_of() reduces the cost of these cards but "
            "they are not in DYNAMIC_COST, so the set no longer describes the "
            "engine:\n" + "".join(f"    {n}\n" for n in sorted(drift)))
    return unknown


def check_etb_answer_knobs(knobs=None, run_by=None) -> None:
    """§0q: ETB_ANSWER_KNOBS is hand-kept, so it is checked against the
    census -- every name an ETB answer, every ETB answer in azusa's lists
    with a switch (§0z257)."""
    from edhmc.decks import _removal
    knobs = ETB_ANSWER_KNOBS if knobs is None else knobs
    run_by = _removal.RUN_BY.get("azusa", ()) if run_by is None else run_by
    stray = set(knobs) - OPP.ETB_ANSWERS
    missing = (set(run_by) & OPP.ETB_ANSWERS) - set(knobs)
    if stray or missing:
        raise SystemExit(
            f"\nazusa.ETB_ANSWER_KNOBS has drifted from the census (§0z257): "
            f"not ETB answers {sorted(stray)}; ETB answers in the list with "
            f"no switch {sorted(missing)}.")


check_etb_answer_knobs()
check_land_enabler_coverage()
check_planeswalker_coverage()
check_dynamic_pt_coverage()
check_dynamic_cost_coverage()

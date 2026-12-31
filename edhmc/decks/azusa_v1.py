"""
Azusa, Lost but Seeking v1 — deck definition.

    Azusa, Lost but Seeking  {2}{G}  1/2
      You may play two additional lands on each of your turns.

Costs verified against Scryfall 2026-09-07. Two of the submitted list's mana
values were wrong and are corrected here, not in the source table:

    Avenger of Zendikar   given as MV 8, real cost is {5}{G}{G}  (MV 7)
    Lotus Cobra           given as MV 3, real cost is {1}{G}     (MV 2)

**THE SUBMITTED LIST WAS 99 CARDS, NOT 100.** Counted programmatically before
writing this file: 79 named cards at quantity 1 plus 20 Forest = 99. This
file adds a 21st Forest to reach the legal 100 — the least invasive fix, and
flagged here rather than silently applied. If a different 100th card was
intended, swap it in for one Forest.

THIS IS THE LEAST TUNED OF THE SIX DECKS -- a first-pass list, not one that
has been through ablation. See `edhmc.azusa`'s module docstring for what the
engine implements, what it approximates, and what it leaves MODEL-BLIND
(mostly: land destruction and removal aimed at opponents, since this project
tracks no opponent land or permanent objects at all, only an aggregate
creature count and a life total — the same limitation every other deck in
this project has for removal).

X-spells are modelled at a fixed, hardcoded X rather than a dynamic one — the
same convention `Debt to the Deathless` (Karlov) and `Torment of Hailfire`
(Tivit) already use. Said once here rather than at each card.
"""

from edhmc.engine import Card
from edhmc.decks._evasion import FLYING, INDESTRUCTIBLE


def C(name, types, cost=None, p=0, t=0, script=None, priority=0.0, tags=(),
      threat=0.0, mana=None, tapped=False, haste=False, x_pips=0):
    return Card(name=name, types=frozenset(types.split("/")), cost=cost or {},
                power=p, toughness=t, script=script, priority=priority,
                threat=threat, tags=frozenset(tags),
                mana_ability=(mana[0], frozenset(mana[1])) if mana else None,
                tapped=tapped, haste=haste, x_pips=x_pips,
                flying=name in FLYING,
                indestructible=name in INDESTRUCTIBLE)


def L(name, produces, tapped=False, types="Land", script=None, p=0, t=0):
    return Card(name=name, types=frozenset(types.split("/")), is_land=True,
                produces=frozenset(produces), tapped=tapped, script=script,
                power=p, toughness=t,
                indestructible=name in INDESTRUCTIBLE)


COMMANDER = C("Azusa, Lost but Seeking", "Creature", {"gen": 2, "G": 1},
              1, 2, priority=10, threat=8.0)

# ---------------------------------------------------------------------------
# Creatures / Planeswalkers — 26 as of 2026-09-10 (was 25: -1 Nissa,
# Worldwaker, +3 Greenwarden / Greensleeves / Springheart). Dryad Arbor is a
# land-creature and is
# listed in LANDS instead, matching the spreadsheet's own placement of it
# among the land count)
# ---------------------------------------------------------------------------
CREATURES = [
    # CUT 2026-09-10 for Springheart Nantuko: Nissa, Worldwaker was +0.0079
    # +-0.0025, the DEAREST of the four animation cuts, and the swap still
    # measured +0.0118 +-0.0035 (§0y, §0z1). Her PLANESWALKERS entry stays in
    # edhmc/azusa.py -- the back face of Nissa, Vastwood Seer is still in the
    # deck and still needs the loyalty machinery.
    #
    # ADDED 2026-09-10, all three measured as real swaps at N=15,000 (§0y):
    C("Ancient Greenwarden", "Creature", {"gen": 4, "G": 2}, 5, 7,
      priority=8.5, threat=8.5),
    C("Greensleeves, Maro-Sorcerer", "Creature", {"gen": 3, "G": 2}, 0, 0,
      priority=8.5, threat=8.5),
    C("Springheart Nantuko", "Creature/Enchantment", {"gen": 1, "G": 1}, 1, 1,
      priority=7.0, threat=5.0),
    C("Augur of Autumn", "Creature", {"gen": 1, "G": 2}, 2, 3,
      priority=8, threat=6.0),
    C("Ashaya, Soul of the Wild", "Creature", {"gen": 3, "G": 2}, 0, 0,
      priority=7, threat=8.0, tags=("Legendary",)),
    C("Avenger of Zendikar", "Creature", {"gen": 5, "G": 2}, 5, 5,
      priority=8.5, threat=9.0),
    C("Bane of Progress", "Creature", {"gen": 4, "G": 2}, 2, 2,
      priority=5, threat=7.0),
    C("Courser of Kruphix", "Creature/Enchantment", {"gen": 1, "G": 2}, 2, 4,
      priority=9, threat=6.0),
    C("Craterhoof Behemoth", "Creature", {"gen": 5, "G": 3}, 5, 5,
      priority=9, threat=9.0, haste=True),
    C("Eternal Witness", "Creature", {"gen": 1, "G": 2}, 2, 1,
      priority=7, threat=5.0),
    C("Kozilek, Butcher of Truth", "Creature", {"gen": 10}, 12, 12,
      priority=7, threat=9.5, tags=("Legendary",)),
    C("Lotus Cobra", "Creature", {"gen": 1, "G": 1}, 2, 1,
      priority=9, threat=6.5),
    C("Nissa, Vastwood Seer // Nissa, Sage Animist", "Creature",
      {"gen": 2, "G": 1}, 2, 2, priority=7.5, threat=6.5, tags=("Legendary",)),
    C("Oracle of Mul Daya", "Creature", {"gen": 3, "G": 1}, 2, 2,
      priority=8.5, threat=7.5),
    C("Quirion Ranger", "Creature", {"G": 1}, 1, 1, priority=4, threat=3.5),
    C("Rampaging Baloths", "Creature", {"gen": 4, "G": 2}, 6, 6,
      priority=8, threat=8.0),
    C("Ramunap Excavator", "Creature", {"gen": 2, "G": 1}, 2, 3,
      priority=7.5, threat=5.5),
    C("Scute Swarm", "Creature", {"gen": 2, "G": 1}, 1, 1,
      priority=8, threat=6.0),
    C("Terastodon", "Creature", {"gen": 6, "G": 2}, 9, 9,
      priority=6, threat=8.5),
    C("Tireless Provisioner", "Creature", {"gen": 2, "G": 1}, 3, 2,
      priority=8, threat=6.5),
    C("Tireless Tracker", "Creature", {"gen": 2, "G": 1}, 3, 2,
      priority=8, threat=6.5),
    C("Titania, Protector of Argoth", "Creature", {"gen": 3, "G": 2}, 5, 3,
      priority=7.5, threat=7.5, tags=("Legendary",)),
    C("Ulamog, the Infinite Gyre", "Creature", {"gen": 11}, 10, 10,
      priority=7, threat=9.5, tags=("Legendary",)),
    # CUT 2026-10-03 for Mole Man, Moloid Master, into Wayward Swordtooth's
    # EXACT list position (the head-to-head swapped it in place): the owner's
    # decision on §0z101's evidence. Swordtooth's row was +0.0032 +-0.0030,
    # inside its bar -- the deck is short of LANDS to play, not of permission
    # (§0z99) -- and Mole Man is the one card of batch 6 that adds land
    # SUPPLY: REAL SWAP +0.0275 +-0.0031 at T10, +0.0352 +-0.0041 at T20.
    # The same Card as MOLE_MAN below; `_check_mole_man` holds them equal.
    C("Mole Man, Moloid Master", "Creature", {"gen": 2, "G": 1}, 1, 1,
      priority=7.5, threat=5.0, tags=("Legendary",)),
    C("Woodland Bellower", "Creature", {"gen": 4, "G": 2}, 6, 5,
      priority=6.5, threat=7.0),
    # CUT 2026-09-22 for Traveling Chocobo: Yavimaya Elder was +0.0023
    # +-0.0023, inside its own bar and MODEL-EVALUATED -- the cut the owner
    # named (queued item 21). The swap measured +0.0173 +-0.0028 at T10 and
    # +0.0222 +-0.0041 at T20 on the §0z41/§0z42 engine, significant at both.
    #
    # IT TAKES THE ELDER'S EXACT POSITION IN THIS LIST, and that is not
    # tidiness. The library is `rng.shuffle(list(deck))`, which permutes by
    # POSITION, and `_swap_many` staged the Chocobo into this index -- so the
    # committed list is card-for-card and index-for-index the list the
    # rebuilt 2026-09-22 table was measured against, and that table stays
    # valid. Appending it anywhere else would deal every game differently
    # and cost a second two-hour rebuild for numbers that would not move.
    #
    # NOT RANKED OVER NISSA, said out loud: on the same engine Chocobo ->
    # Nissa, Resurgent Animist in this slot is -0.0027 [-0.0069, +0.0013] at
    # T20, inside its bar. About 40% of the extra cards the first ranking
    # credited to this card were Horn of Greed being tripled (§0z41). Either
    # card is a sound swap; this one is the owner's choice.
    C("Traveling Chocobo", "Creature", {"gen": 2, "G": 1}, 3, 2,
      priority=8.5, threat=6.5),
]

# ---------------------------------------------------------------------------
# Artifacts — 7 as of 2026-09-30 (was 8: -Oblivion Stone, §0z88)
# ---------------------------------------------------------------------------
ARTIFACTS = [
    C("Sol Ring", "Artifact", {"gen": 1}, priority=10, threat=4.0, mana=(2, "C")),
    C("Horn of Greed", "Artifact", {"gen": 3}, priority=7, threat=5.0),
    C("Crucible of Worlds", "Artifact", {"gen": 3}, priority=6.5, threat=6.0),
    # In Seer's Sundial's position (2026-12-30).
    C("Nissa, Who Shakes the World", "Planeswalker", {"gen": 3, "G": 2},
      priority=8.5, threat=8.0, tags=("Legendary",)),
    # In Storm Cauldron's position (2026-12-26).
    C("Primeval Bounty", "Enchantment", {"gen": 5, "G": 1},
      priority=9, threat=7.0),
    C("Mind's Eye", "Artifact", {"gen": 5}, priority=2, threat=5.5),
    C("Memory Jar", "Artifact", {"gen": 5}, priority=3, threat=5.0),
]

# ---------------------------------------------------------------------------
# Enchantments — 6
# ---------------------------------------------------------------------------
ENCHANTMENTS = [
    C("Sylvan Library", "Enchantment", {"gen": 1, "G": 1}, priority=3, threat=6.0),
    C("Exploration", "Enchantment", {"G": 1}, priority=9, threat=6.0),
    C("Hall of Gemstone", "Enchantment", {"gen": 1, "G": 2}, priority=2, threat=3.0),
    C("Greater Good", "Enchantment", {"gen": 2, "G": 2}, priority=3, threat=6.0),
    # Committed 2026-12-20 in Perilous Forays's slot (§0z338): the position the staged
    # list measured, so the committed list plays the same games.
    C("Hexhaven Invigorator", "Creature", {"G": 4}, 6, 6,
        priority=8),
    C("Abundance", "Enchantment", {"gen": 2, "G": 2}, priority=3, threat=5.0),
]

# ---------------------------------------------------------------------------
# Instants — 6
# ---------------------------------------------------------------------------
INSTANTS = [
    C("Crop Rotation", "Instant", {"G": 1}, priority=2, threat=3.0),
    C("Krosan Grip", "Instant", {"gen": 2, "G": 1}, priority=3),
    C("Realms Uncharted", "Instant", {"gen": 2, "G": 1}, priority=6,
      script="realms_uncharted"),
    C("Beast Within", "Instant", {"gen": 2, "G": 1}, priority=3),
    C("Chord of Calling", "Instant", {"gen": 4, "G": 3}, priority=7,
      threat=6.0, script="chord_of_calling", x_pips=4),
    C("Momentous Fall", "Instant", {"gen": 2, "G": 2}, priority=5,
      threat=5.0, script="momentous_fall"),
]

# ---------------------------------------------------------------------------
# Sorceries — 13 as of 2026-09-30 (14 until 2026-09-10: -Rude Awakening,
# -Sylvan Awakening; Sylvan Awakening RETURNED 2026-09-30, §0z88, and was
# CUT AGAIN 2026-12-31 for Essence Warden, a creature in its slot, §0z401)
# ---------------------------------------------------------------------------
SORCERIES = [
    C("Animist's Awakening", "Sorcery", {"gen": 4, "G": 1}, priority=6,
      threat=5.0, script="animist", x_pips=4),
    C("Cultivate", "Sorcery", {"gen": 2, "G": 1}, priority=8, threat=4.0,
      script="cultivate"),
    C("Genesis Wave", "Sorcery", {"gen": 6, "G": 3}, priority=8.5,
      threat=7.5, script="genesis_wave", x_pips=6),
    C("Green Sun's Zenith", "Sorcery", {"gen": 3, "G": 1}, priority=7,
      threat=5.0, script="green_sun", x_pips=3),
    C("Harmonize", "Sorcery", {"gen": 2, "G": 2}, priority=6.5, threat=5.5,
      script="draw3"),
    C("Journey of Discovery", "Sorcery", {"gen": 2, "G": 1}, priority=6,
      threat=4.0, script="journey_of_discovery"),
    C("Kodama's Reach", "Sorcery", {"gen": 2, "G": 1}, priority=8,
      threat=4.0, script="cultivate"),
    # CUT 2026-10-03 for Mossborn Hydra, into Life from the Loam's EXACT list
    # position (a creature in the sorceries section: position, not section,
    # is what the head-to-head measured). The owner's decision on §0z102's
    # paired run: -Loam +Hydra +0.0213 +-0.0032 at T10, +0.0201 +-0.0042 at
    # T20, and the Hydra beat Nissa, Resurgent Animist in this slot. The same
    # Card as MOSSBORN_HYDRA below; `_check_inline_copies` holds them equal.
    C("Mossborn Hydra", "Creature", {"gen": 2, "G": 1}, 0, 0,
      priority=8, threat=6.0),
    C("Nylea's Intervention", "Sorcery", {"gen": 3, "G": 2}, priority=5.5,
      threat=4.0, script="nylea_land", x_pips=3),
    C("Regrowth", "Sorcery", {"gen": 1, "G": 1}, priority=6, threat=4.0,
      script="regrowth1"),
    # CUT 2026-09-10 for Ancient Greenwarden and Greensleeves respectively:
    #   Rude Awakening    +0.0061 +-0.0026, replaced at +0.0271 +-0.0042
    #   Sylvan Awakening  +0.0052 +-0.0018, replaced at +0.0277 +-0.0043
    # THE OWNER MOVED GREENWARDEN'S CUT on 2026-09-30 (§0z88): Oblivion Stone
    # goes instead, and Sylvan Awakening was back below until 2026-12-31 (§0z401).
    # The whole land-animation pillar was measured as nearly a blank in §0s --
    # 9.24 marginal damage a game in a deck whose damage runs into the
    # thousands -- and §0y measured its replacement from the other side. The
    # `rude_awakening` and `sylvan_awakening` scripts stay in edhmc/azusa.py:
    # they are still exercised by diag_azusa_animation.py, which is the
    # evidence for this cut.
    # In Sylvan Awakening's position (2026-12-31).
    C("Essence Warden", "Creature", {"G": 1}, 1, 1, priority=7, threat=3.5),
    C("Seek the Horizon", "Sorcery", {"gen": 3, "G": 1}, priority=6,
      threat=4.0, script="seek_horizon"),
    C("Sylvan Scrying", "Sorcery", {"gen": 1, "G": 1}, priority=5.5,
      threat=4.0),
]

# ---------------------------------------------------------------------------
# Lands — 41 as of 2026-09-10: 20 nonbasic utility lands (+Scene of the Crime),
# Dryad Arbor (a land AND a creature), and 20 Forest (was 21; Scene of the
# Crime took a Forest slot -- §0z3). See the module docstring on the
# 99-vs-100 count.
# ---------------------------------------------------------------------------
LANDS = [
    L("Dryad Arbor", "G", types="Land/Creature", p=1, t=1),
    L("Buried Ruin", "C"),
    L("Cavern of Souls", "G"),
    L("Crystal Vein", "C"),
    L("Dust Bowl", "C"),
    L("Eldrazi Temple", "C"),
    L("Eye of Ugin", ""),   # no mana ability on the current oracle text
    L("Ghost Quarter", "C"),
    L("Homeward Path", "C"),
    L("Nykthos, Shrine to Nyx", "C"),   # {T}: Add {C}; the devotion ability is azusa.nykthos_step (§0z115)
    L("Petrified Field", "C"),
    L("Reliquary Tower", "C"),
    L("Scavenger Grounds", "C"),
    L("Strip Mine", "C"),
    L("Tectonic Edge", "C"),
    L("Temple of the False God", "C"),
    # The three fetches have NO plain mana ability of their own -- only the
    # sac-to-search one -- so `produces` is empty; `land_step` cracks them
    # for a Forest the instant they are played (see `crack_fetch`), so they
    # never sit on the battlefield untapped anyway.
    L("Terramorphic Expanse", "", script="fetch"),
    L("Wasteland", "C"),
    L("Windswept Heath", "", script="fetch"),
    L("Wooded Foothills", "", script="fetch"),
    # ADDED 2026-09-10 for a Forest, taking the Forest count 21 -> 20 (§0z3).
    # "{2}, Sacrifice this land: Draw a card" -- with NO {T} in that cost,
    # which is why it beat three otherwise-cheaper sacrifice lands: the
    # binding constraint on this deck's utility lands is the TAP, not the
    # mana. Recurs with Crucible of Worlds, Ramunap Excavator and now Ancient
    # Greenwarden, so it converts the land drops this deck cannot otherwise
    # spend into cards. It taps for {C} here; its second ability makes any
    # colour and is modelled as the one that matters in mono-green.
    L("Scene of the Crime", "C", tapped=True, types="Artifact/Land"),
] + [
    # Committed 2026-12-20 for two Forests (§0z338), in the first two Forests'
    # slots: the positions the staged list measured, so the committed list
    # plays the same games. Texts at the constants below.
    L("Fabled Passage", "", script="fetch_untap4"),
    L("Evolving Wilds", "", script="fetch_tapped"),
] + [L("Forest", "G") for _ in range(18)]


def build():
    deck = CREATURES + ARTIFACTS + ENCHANTMENTS + INSTANTS + SORCERIES + LANDS
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    return deck, COMMANDER


# ---------------------------------------------------------------------------
# CANDIDATE ADDITIONS — nine cards submitted 2026-09-09. NOT in the deck.
#
# Module-level constants, like every other deck's candidates, and that is
# load-bearing rather than stylistic: `audit_cards.py` and `tag_flying.py`
# discover cards by walking the UPPERCASE attributes of each `<deck>_v<N>.py`
# module (see decks/__init__.py). A candidate defined anywhere else is checked
# against Scryfall by nothing and tagged by nothing — which is §0c exactly,
# where two fliers were measured as ground creatures because `tag_flying.py`
# walked `build()` only. A first draft of these lived in a separate
# `azusa_candidates.py` and was silently unaudited for that reason.
#
# Costs, types and P/T verified against Scryfall 2026-09-09, and re-verified
# by `python -m tools.audit_cards` on every run.
#
# WHAT IS AND IS NOT MODELLED. Read this before quoting any number: three of
# the nine are partly or wholly unmodelled, and their figures are FLOORS or
# blanks rather than evaluations.
#
#   Greensleeves            FULL. Landfall -> 3/3 Badger, the Rampaging
#                           Baloths shape. */* reads the land count.
#   Ancient Greenwarden     FULL, and the most invasive: lands from the
#                           graveyard, a 5/7 reach body, and the LANDFALL
#                           DOUBLER — every payoff in `land_entered` runs
#                           twice, because "that ability triggers an
#                           additional time" is the card.
#   Cultivator Colossus     FULL. The ETB land-loop is a real loop, bounded
#                           by lands in hand.
#   Case of the Locked      MOSTLY. Extra land drop, and the seven-land solve
#     Hothouse              gating top-of-library LAND access, checked at end
#                           step as printed. FLOOR: casting creatures and
#                           enchantments off the top is NOT modelled.
#   Conduit of Worlds       PARTIAL, FLOOR. Lands from the graveyard is real;
#                           the {T} recast-a-permanent ability is not — it
#                           costs your whole turn's casting, which the greedy
#                           policy cannot represent honestly.
#   Walk-In Closet //       PARTIAL, FLOOR, and §1b in its purest form: a Room
#     Forgotten Cellar      has two halves and two costs, and `Card` holds
#                           one. Modelled as the {2}{G} half only. Cost is MV
#                           3, NOT the MV 8 Scryfall reports — Scryfall sums
#                           both halves of a split card and nobody pays 8.
#   Springheart Nantuko     HEAVILY SIMPLIFIED, FLOOR. Modelled as the
#                           unattached mode: landfall -> a 1/1 Insect.
#                           Bestow, and the pay-{1}{G}-to-COPY-the-enchanted-
#                           creature mode that is the actual card, need an
#                           attachment relation the engine does not have.
#                           DO NOT read its row as a verdict on the card.
#   Burgeoning              MODEL-BLIND. It triggers on an OPPONENT playing a
#                           land. Opponents here are a creature count, a life
#                           total and a clock; they own no lands and play
#                           none, so there is no event to trigger on.
#   Constant Mists          MODEL-BLIND. A recurring fog. The engine has no
#                           way to spend a card on defence: `incidental_
#                           damage` is a flat per-turn life subtraction and
#                           `resolve_clocks` is threat-weighted and never
#                           reads combat at all.
#
# Priorities are set against this deck's own scale: commander 10, Sol Ring
# 9.5, Lotus Cobra 9, Courser 8.5, Avenger 8, Craterhoof 7.5.
# ---------------------------------------------------------------------------

# */* equal to lands you control -- defined 0/0 on purpose, with
# azusa.DYNAMIC_PT_LANDS supplying the real figure at every call site.
# azusa.check_dynamic_pt_coverage() raises at import if these two facts ever
# disagree, because the failure mode is a silent 0/0 that dies on arrival.
# COMMITTED to the deck 2026-09-10 -- these three are in CREATURES above and
# Scene of the Crime is in LANDS. The constants are KEPT because the harnesses
# that measured them (run_azusa_animation_swap.py, run_azusa_draw.py) still
# reference them by name, the same reason rendmaw_v12 keeps SKULLCLAMP and
# MARCH_OF_THE_WORLD_OOZE. They are NO LONGER in CANDIDATES_MODELLED, so
# candidates.py will refuse to measure them as additions (§0o).
GREENSLEEVES = C("Greensleeves, Maro-Sorcerer", "Creature",
                 {"gen": 3, "G": 2}, 0, 0, priority=8.5, threat=8.5)

ANCIENT_GREENWARDEN = C("Ancient Greenwarden", "Creature",
                        {"gen": 4, "G": 2}, 5, 7, priority=8.5, threat=8.5)

CULTIVATOR_COLOSSUS = C("Cultivator Colossus", "Creature",
                        {"gen": 4, "G": 3}, 0, 0, priority=8.0, threat=8.0)

CASE_OF_THE_LOCKED_HOTHOUSE = C("Case of the Locked Hothouse", "Enchantment",
                                {"gen": 3, "G": 1}, priority=8.5, threat=3.0)

CONDUIT_OF_WORLDS = C("Conduit of Worlds", "Artifact",
                      {"gen": 2, "G": 2}, priority=6.0, threat=2.0)

WALK_IN_CLOSET = C("Walk-In Closet // Forgotten Cellar", "Enchantment",
                   {"gen": 2, "G": 1}, priority=6.0, threat=2.0)

SPRINGHEART_NANTUKO = C("Springheart Nantuko", "Creature/Enchantment",
                        {"gen": 1, "G": 1}, 1, 1, priority=7.0, threat=5.0)

# The two the model cannot see. Defined anyway, so the harness can print them
# as explicitly MODEL-BLIND rather than omitting them -- an absent row and a
# zero row mean different things, and this project has been bitten twice by
# the second being read as the first.
BURGEONING = C("Burgeoning", "Enchantment", {"G": 1},
               priority=8.0, threat=2.0)

CONSTANT_MISTS = C("Constant Mists", "Instant", {"gen": 1, "G": 1},
                   priority=4.0, threat=1.0)

# Greensleeves, Ancient Greenwarden and Springheart Nantuko were candidates
# here until 2026-09-10 and are now COMMITTED deck members; a card in the deck
# is not a candidate (§0o: measuring a second copy in a singleton-illegal
# 101-card list). The CANDIDATES_MODELLED / CANDIDATES_BLIND tuples that once
# grouped the survivors were read by nothing and were removed on 2026-09-17;
# `tools/candidates.py` and `edhmc/pending.py` import the cards by name.


# ---------------------------------------------------------------------------
# CARD-DRAW CANDIDATES — 2026-09-10, second batch. NOT in the deck.
#
# Aimed at the deck's ONE measured weakness. The corrected table's finding is
# that this deck is CARD-limited, not drop-limited: it is granted 2.77 land
# drops a turn and uses 1.33 (48%), and 57.9% of turns end with an unused drop
# and NO land anywhere to play. Everything that scores well attacks the card
# constraint -- Horn of Greed +0.0419, Seer's Sundial +0.0293, Tireless
# Tracker +0.0281 -- and everything that adds a FOURTH land drop does not.
#
# Costs and P/T verified against Scryfall 2026-09-10.
#
#   Cryptic Caves       A LAND THAT SACRIFICES ITSELF TO DRAW, and in this
#                       deck that is repeatable rather than one-shot: Crucible
#                       of Worlds and Ramunap Excavator are already in the
#                       list (Ancient Greenwarden is staged), so it comes back
#                       from the graveyard, and replaying it is a landfall
#                       trigger on a drop that was going begging anyway. It
#                       converts the deck's most abundant resource into its
#                       scarcest. Swaps for a Forest, of which there are 21.
#
#   Ka-Zar of the       THE FOURTH TOP-OF-LIBRARY ENABLER. Courser (+0.0172),
#     Savage Land       Augur (+0.0208) and Oracle (+0.0211) are the shape
#                       that roughly doubled once land sequencing was fixed,
#                       because the top of the library is a card source that
#                       does not cost a draw. Ka-Zar is a fourth on a body,
#                       plus Zabu -- a 2/2 that takes a +1/+1 counter on every
#                       landfall. EXPECT REDUNDANCY: three of these are
#                       already in the list, and `top_access()` is a boolean.
#                       That is the Conduit-of-Worlds shape and it is the
#                       reason this is worth measuring rather than assuming.
# ---------------------------------------------------------------------------

CRYPTIC_CAVES = L("Cryptic Caves", "C")

KA_ZAR = C("Ka-Zar of the Savage Land", "Creature", {"gen": 4, "G": 1},
           3, 2, priority=8.0, threat=6.5)

# The other three self-sacrificing draw lands, added 2026-09-10 for review
# against Cryptic Caves. They differ ONLY in the cost of the draw, and those
# differences are the whole comparison -- see azusa.SAC_DRAW_LANDS.
#
#   Horizon of Progress   {1},{T},sac -- same as Caves but with NO land-count
#       condition, and it taps for any type a land you control could produce
#       (so {G} here) rather than {C}. FLOOR: its "{3},{T}: put a land from
#       hand onto the battlefield tapped" is NOT modelled -- it competes with
#       the sac for the same tap, and this deck's problem is that it has no
#       lands in hand, which is what that ability needs. Its "pay 1 life" is
#       also free in this model (§0i), a small overstatement.
#   Scene of the Crime    {2},sac with NO {T} IN THE COST, so it can be
#       cracked the turn it lands and while tapped -- which is what pays for
#       it entering tapped. Costs {2} rather than {1}.
#       An Artifact Land; the engine's own Bane of Progress wipe excludes
#       lands, so it survives a wipe it should legally die to. Noted, tiny.
#   The Hunter Maze       {1}{G},{T},sac. The dearest draw of the four, and
#       the only one that taps for {G} -- which is not nothing in a deck
#       running 13 colourless-only utility lands. Enters tapped.
HORIZON_OF_PROGRESS = L("Horizon of Progress", "G")
SCENE_OF_THE_CRIME = L("Scene of the Crime", "C", tapped=True,
                       types="Artifact/Land")
THE_HUNTER_MAZE = L("The Hunter Maze", "G", tapped=True)

# Scene of the Crime won this comparison and is COMMITTED (in LANDS above).
# Ka-Zar remains STAGED, not committed. Cryptic Caves, Horizon of Progress and
# The Hunter Maze lost and are kept as the provenance for that decision --
# §0z3. (`run_azusa_draw.py` and `pending.py` import them by name; the
# DRAW_CANDIDATES tuple that once grouped them was read by nothing.)


# ---------------------------------------------------------------------------
# THIRD BATCH — seven cards submitted 2026-09-10. NOT in the deck.
#
# Costs, types, P/T and oracle text verified against Scryfall 2026-09-10, and
# two of the seven are NOT what they are usually remembered as:
#
#   Return of the Wildspeaker reads NON-HUMAN creatures, not creatures. The
#   deck's six Humans are Augur of Autumn, Azusa herself, Eternal Witness,
#   Tireless Tracker, Yavimaya Elder and the staged Ka-Zar -- all small, so the
#   DRAW mode is barely affected (the greatest power in this deck is never a
#   Human) and the PUMP mode misses six bodies. The set is generated into
#   decks/_evasion.py by tag_flying.py rather than written here; see §0q.
#
#   Castle Garenbrig's big ability is "{2}{G}{G}, {T}: Add six {G}", not the
#   four-mana version it is often quoted as. Net +2 mana, creature-spells only.
#
# WHAT IS AND IS NOT MODELLED. Read this before quoting any number.
#
#   The Great Henge        FULL. The cost reduction is the card -- {7}{G}{G}
#                          minus the greatest power you control, which in this
#                          deck is routinely 5-10 -- and it is implemented in
#                          azusa.cost_of() the same way engine.py already does
#                          it for the Rendmaw list. The nontoken-creature ETB
#                          draw fires from every zone a creature can enter
#                          from, and {T}: {G}{G} + 2 life is real, including
#                          the life, which this model does track.
#   Sapling Nursery        FULL on the two halves that matter: Affinity for
#                          Forests (20 Forests + Dryad Arbor) and the landfall
#                          3/4 reach Treefolk. FLOOR: the {1}{G} exile-for-
#                          indestructible ability is not modelled, and it is
#                          real wipe protection in a pod that wipes.
#   Nissa, Who Shakes      FULL, and the most invasive of the seven. The
#     the World            static Forest doubler needed a change to the shared
#                          `spend()` -- a Forest now taps for two -- which is
#                          the Crypt Ghast branch already there. +1 animates a
#                          land as a 3/3 vigilance haste and UNTAPS it, which
#                          is a ritual as well as a body; -8 puts every Forest
#                          left in the library onto the battlefield, which in
#                          this deck is a landfall detonation.
#   Return of the          MOSTLY. Both modes are implemented and the mode
#     Wildspeaker          CHOICE is a stated policy, not an optimiser -- see
#                          azusa.wildspeaker_mode(). FLOOR: it is an INSTANT
#                          and this engine has no instant speed, so it is cast
#                          in a main phase like a sorcery.
#   Finale of Devastation  MOSTLY, at a FIXED X of 6 -- the same convention
#                          Genesis Wave (6) and Animist's Awakening (4)
#                          already use here, and the reason its number is an
#                          approximation rather than a floor or a ceiling: a
#                          real pilot scales X to the mana available, which is
#                          a lot in this deck. Searching the GRAVEYARD as well
#                          as the library IS modelled; the X>=10 team pump is
#                          not.
#   War Room               FULL, and one of the very few cards in this project
#                          whose life payment is actually charged -- one life
#                          per draw, mono-green, and `your_life` is read at
#                          end of turn. Competes with itself for the tap: a
#                          War Room that draws produces no mana that turn.
#   Castle Garenbrig       FULL. Enters untapped only if you control a Forest,
#                          checked as the card says; the six {G} is a
#                          restricted pool that only creature spells may spend,
#                          which is why it is not simply +2 mana.
#
# Priorities are on this deck's own scale: commander 10, Sol Ring 10, Lotus
# Cobra 9, Craterhoof 9, Greenwarden 8.5, Courser 8, Avenger 8.5.
# ---------------------------------------------------------------------------

RETURN_OF_THE_WILDSPEAKER = C(
    "Return of the Wildspeaker", "Instant", {"gen": 4, "G": 1},
    priority=6.5, threat=0.0, script="return_wildspeaker")

# {X}{G}{G} modelled at X=6: cost {6}{G}{G}, tutoring a creature of mana value
# 6 or less. x_pips carries the X so audit_cards.py can reconcile the cost with
# Scryfall's cmc 2 (which is X=0), the same way Genesis Wave and Chord do.
FINALE_OF_DEVASTATION = C(
    "Finale of Devastation", "Sorcery", {"gen": 6, "G": 2},
    priority=7.5, threat=6.0, script="finale", x_pips=6)

# {7}{G}{G} PRINTED, and essentially never paid: "this spell costs {X} less to
# cast, where X is the greatest power among creatures you control". The cost
# here is the printed one and azusa.cost_of() applies the reduction, which is
# also how engine.py models it for the Rendmaw list. mana=(2, "G") is the
# "{T}: Add {G}{G}" half -- NOT modelled in rendmaw_v12, modelled here.
THE_GREAT_HENGE = C(
    "The Great Henge", "Artifact", {"gen": 7, "G": 2},
    priority=8.0, threat=7.0, tags=("Legendary",), mana=(2, "G"))

# {6}{G}{G} PRINTED, with Affinity for Forests. azusa.cost_of() subtracts the
# Forests you control, so in this list it is routinely a {G}{G} to {3}{G}{G}
# enchantment rather than an eight-drop.
SAPLING_NURSERY = C(
    "Sapling Nursery", "Enchantment", {"gen": 6, "G": 2},
    priority=8.0, threat=7.5)

# COMMITTED 2026-12-30, in Seer's Sundial's position: THAT object.
NISSA_WHO_SHAKES_THE_WORLD = next(
    c for c in ARTIFACTS if c.name == 'Nissa, Who Shakes the World')

# "{3}, {T}, Pay life equal to the number of colors in your commanders' color
# identity: Draw a card." Mono-green, so one life.
WAR_ROOM = L("War Room", "C")

# "This land enters tapped unless you control a Forest" -- tapped=False here
# and the condition applied in azusa.land_step(), which is why audit_cards.py
# passes it (its `unless` rule) rather than flagging it.
CASTLE_GARENBRIG = L("Castle Garenbrig", "G")

BATCH3_CANDIDATES = (RETURN_OF_THE_WILDSPEAKER, FINALE_OF_DEVASTATION,
                     THE_GREAT_HENGE, SAPLING_NURSERY,
                     NISSA_WHO_SHAKES_THE_WORLD, WAR_ROOM, CASTLE_GARENBRIG)


# ---------------------------------------------------------------------------
# FOURTH BATCH — six cards submitted 2026-09-13. NOT in the deck.
#
# Costs, types, P/T and oracle text verified against Scryfall 2026-09-13, and
# THREE of the six are not what they are usually remembered as:
#
#   Nissa, Resurgent Animist's reveal is "IF THIS IS THE SECOND TIME this
#   ability has resolved this turn" -- the second, and only the second. The
#   third and fourth land drops of an Azusa turn add mana and nothing else, so
#   this is one card a turn, not one per land. The MANA half is every land.
#
#   Traveling Chocobo is a SECOND ANCIENT GREENWARDEN for the half that
#   matters here -- "if a land or Bird you control entering causes a triggered
#   ability of a permanent you control to trigger, that ability triggers an
#   additional time" is Greenwarden's second sentence word for word, with
#   Bird added and the graveyard half replaced by top-of-library access.
#   Greenwarden is the #2 card in this deck's table (+0.0380), so the prior on
#   this one is high and the REDUNDANCY question is the real one.
#
#   Archdruid's Charm is {G}{G}{G}, not {1}{G}{G}, and its first mode searches
#   for "a creature OR LAND card" -- the land goes to the BATTLEFIELD tapped
#   (a landfall trigger that costs no land drop), the creature only to HAND.
#
# WHAT IS AND IS NOT MODELLED. Read this before quoting any number.
#
#   Nissa, Resurgent       FULL, both halves. The mana is a landfall ritual on
#     Animist              `bonus_mana`, the same path Lotus Cobra uses; the
#                          reveal walks the library until it hits an Elf or
#                          Elemental CARD, and that set is generated from
#                          Scryfall into decks/_evasion.py rather than typed
#                          here (§0z4 -- subtypes are data). "The rest on the
#                          bottom in a random order" is modelled, and it is not
#                          cosmetic: it is what re-rolls a dead top card for
#                          Courser / Augur / Oracle / Ka-Zar.
#                          FLOOR: "add one mana of ANY COLOR" is offered as any
#                          colour, which in mono-green is {G} in practice.
#   Traveling Chocobo      FULL on both live halves: the doubler (which STACKS
#                          with Ancient Greenwarden -- two "triggers an
#                          additional time" effects make one land fire three
#                          times) and playing lands off the top. FLOOR: "cast
#                          Bird spells from the top of your library" is worth
#                          nothing in a list whose only Bird is this card.
#   Archdruid's Charm      PARTLY. Mode 1 is modelled in full, both halves.
#                          Modes 2 and 3 -- fight-removal and exile an artifact
#                          or enchantment -- are MODEL-BLIND (§4: opponents own
#                          no permanent objects), so its number is a FLOOR and
#                          a low score is not evidence about the card. It is
#                          also an INSTANT cast at sorcery speed, a second
#                          floor.
#   Awaken the Woods       FULL at a FIXED X, the Genesis Wave (6) / Animist's
#                          Awakening (4) / Finale (6) convention. The tokens
#                          are LAND CREATURES: they fire landfall as they enter
#                          (X triggers at once), they are Forests for Sapling
#                          Nursery and Nissa Who Shakes the World, they tap for
#                          {G} -- but NOT the turn they arrive, because a
#                          creature's {T} ability needs no summoning sickness
#                          (302.6, and the card's own reminder text says so).
#                          `awaken_x` is the knob and it is load-bearing.
#   Expedition Map         FULL. {1} to cast, {2} + {T} + sacrifice to find a
#                          land and put it IN HAND -- three mana and the card
#                          itself for one land. The land it finds is chosen by
#                          a stated policy (a fetch first, for two landfall
#                          triggers and a Titania fodder land), not by an
#                          optimiser.
#   Zuran Orb              PARTLY, and the missing half is the REASON THE CARD
#                          IS PLAYED at a real table: it is a free sacrifice
#                          outlet held up in response to land destruction and
#                          to lethal damage, and this engine has no instant
#                          speed and no opponent land destruction to respond
#                          to. What IS modelled is the half this deck actually
#                          wants -- lands sacrificed for Titania triggers and
#                          for a recursion loop, and the two life, which is
#                          real since pod v3. Its number is a FLOOR.
#
# Priorities are on this deck's own scale: commander 10, Sol Ring 10, Lotus
# Cobra 9, Craterhoof 9, Greenwarden 8.5, Courser 8, Avenger 8.5.
# ---------------------------------------------------------------------------

# Legendary, so a Springheart copy of her dies to the legend rule -- the same
# note Titania and Greensleeves carry.
NISSA_RESURGENT_ANIMIST = C(
    "Nissa, Resurgent Animist", "Creature", {"gen": 2, "G": 1}, 3, 3,
    priority=8.5, threat=7.0, tags=("Legendary",))

TRAVELING_CHOCOBO = C(
    "Traveling Chocobo", "Creature", {"gen": 2, "G": 1}, 3, 2,
    priority=8.5, threat=6.5)

ARCHDRUIDS_CHARM = C(
    "Archdruid's Charm", "Instant", {"G": 3},
    priority=6.5, threat=0.0, script="archdruid_charm")

# {X}{G}{G} modelled at X=6: cost {6}{G}{G}, six tokens. x_pips carries the X
# so audit_cards.py reconciles it with Scryfall's cmc 2, the same way Genesis
# Wave and Finale of Devastation do.
AWAKEN_THE_WOODS = C(
    "Awaken the Woods", "Sorcery", {"gen": 6, "G": 2},
    priority=7.5, threat=6.0, script="awaken_woods", x_pips=6)

# Priority 6.0 is a JUDGEMENT and it is the kind that decides a number: a
# one-mana artifact is cast on the turn nothing better is affordable, which is
# what a mid-table priority expresses. Lower would assert the pilot hoards it;
# higher would have them spend turn one on it ahead of a land enabler.
EXPEDITION_MAP = C(
    "Expedition Map", "Artifact", {"gen": 1}, priority=6.0, threat=1.0)

# Cost {} -- genuinely free, mana value 0. Priority barely matters for a card
# that consumes no mana: the greedy main phase reaches it in the same phase
# whatever it is, because casting it cannot make anything else unaffordable.
ZURAN_ORB = C("Zuran Orb", "Artifact", {}, priority=5.0, threat=0.5)

# ---------------------------------------------------------------------------
# 2026-09-16 fifth batch. Oracle text verified against api.scryfall.com the
# same day; see edhmc/pending.py's PROPOSED entries for the text and the
# argument for each. All three are MONO-GREEN, which is not a throwaway remark:
# two earlier proposals in this batch (Felidar Retreat, Omnath Locus of Rage)
# were off-colour for this deck and were caught by check_proposals().
# ---------------------------------------------------------------------------
# "Whenever a nontoken creature you control enters, if it doesn't have the
# same name as another creature you control or a creature card in your
# graveyard, draw a card." Hooked in make_permanent beside The Great Henge.
GUARDIAN_PROJECT = C("Guardian Project", "Enchantment", {"gen": 3, "G": 1},
                     priority=7.5, threat=2.0)

# "Return all land cards from your graveyard to the battlefield tapped."
# Each returned land is its own landfall trigger.
SPLENDID_RECLAMATION = C("Splendid Reclamation", "Sorcery", {"gen": 3, "G": 1},
                         priority=7.0, threat=0.0,
                         script="splendid_reclamation")

# "Landfall -- whenever a land you control enters, create a 2/2 green
# Elemental creature token." The Rampaging Baloths shape, smaller body.
ZENDIKARS_ROIL = C("Zendikar's Roil", "Enchantment", {"gen": 3, "G": 2},
                   priority=7.5, threat=4.0)

# ---------------------------------------------------------------------------
# REALITY FRACTURE (Scryfall set `fra`), 2026-09-20. THE SET IS NOT OUT: it
# releases 2026-10-02, so this text is PREVIEW text fetched from Scryfall on
# 2026-09-20 and it can still change before release. A number measured on it is
# a claim with a date on it. This deck already contains no `fra` card; karlov's
# Enlightened Confidant is the project's first and was imported the same way.
# ---------------------------------------------------------------------------

# "At the beginning of each player's upkeep, you create a 3/3 green Forest
# Tentacle land creature token. (It has '{T}: Add {G}.' It's affected by
# summoning sickness until your next turn.)"
#
# FOUR TOKENS A ROUND, and every property that makes Awaken the Woods' token
# matter makes this one matter (see azusa.awaken_the_woods): they are LANDS, so
# each is a landfall trigger; they are FORESTS, so they tap for {G} and count
# for Sapling Nursery and Nissa Who Shakes the World; they are CREATURES, so
# they die to the pod's wraths; and they are SICK until your next turn. The
# difference from Awaken is that this is a rate rather than a one-off, and that
# three of the four arrive on turns that are not yours.
VERDANT_KRAKEN = C("Verdant Kraken", "Creature", {"gen": 4, "G": 3}, 6, 6,
                   priority=8, threat=8.0)

# "When this creature enters, you may search your library for a basic land
# card, put that card onto the battlefield tapped, then shuffle.
#  When this creature dies, draw a card."
#
# A three-mana body that ramps AND replaces itself: the ETB is a landfall
# trigger on the turn it lands (this deck's whole engine), and the death
# trigger is the reason it is not just a worse Wood Elves in a pod that wraths.
SIMULACRUM_SHAPER = C("Simulacrum Shaper", "Creature", {"gen": 1, "G": 2}, 2, 2,
                      priority=8, threat=5.0)

FRA_CANDIDATES = (VERDANT_KRAKEN, SIMULACRUM_SHAPER)

BATCH5_CANDIDATES = (GUARDIAN_PROJECT, SPLENDID_RECLAMATION, ZENDIKARS_ROIL)

# ---------------------------------------------------------------------------
# 2026-10-03 sixth batch: seven LANDFALL PAYOFFS (§0z101). Oracle text verified
# against api.scryfall.com the same day; edhmc/pending.py's PROPOSED entries
# carry it verbatim with the argument for each. All mono-green. Priorities are
# placed beside the payoffs already in the list (Rampaging Baloths 8, Scute
# Swarm 8, Zendikar's Roil 7.5, Avenger 8.5) -- a policy, not a measurement.
# ---------------------------------------------------------------------------
# "Reach / Landfall -- create a 1/1 green Elf Warrior creature token."
ELFSWORN_GIANT = C("Elfsworn Giant", "Creature", {"gen": 3, "G": 2}, 5, 3,
                   priority=7.5, threat=6.5)

# "Landfall -- create a 2/2 green Bird creature token with 'Whenever a land you
# control enters, this token gets +1/+0 until end of turn.'"
CHOCOBO_RACETRACK = C("Chocobo Racetrack", "Artifact", {"gen": 3, "G": 2},
                      priority=7.5, threat=4.5)

# "Whenever you cast a creature spell, put X +1/+1 counters on target creature
# you control, where X is that spell's mana value. / Landfall -- create a 2/2
# green Bear creature token."
DANCING_FROM_DARK_TO_DAWN = C("Dancing from Dark to Dawn", "Enchantment",
                              {"gen": 3, "G": 2}, priority=7.5, threat=4.5)

# "You may play lands from your graveyard. / Landfall -- create a 1/1 green
# Minion creature token named Moloid with 'Whenever this token attacks, you
# may mill a card.'"  Legendary, so a Springheart copy dies on arrival.
MOLE_MAN = C("Mole Man, Moloid Master", "Creature", {"gen": 2, "G": 1}, 1, 1,
             priority=7.5, threat=5.0, tags=("Legendary",))

# "Trample / This creature enters with a +1/+1 counter on it. / Landfall --
# double the number of +1/+1 counters on this creature."  DEFINED 0/0 ON
# PURPOSE: the counter is applied as it enters (azusa.ENTERS_WITH_COUNTERS),
# which is what lets a copy or a tutored one get it too.
MOSSBORN_HYDRA = C("Mossborn Hydra", "Creature", {"gen": 2, "G": 1}, 0, 0,
                   priority=8, threat=6.0)

# "Landfall -- put a +1/+1 counter on target creature. / {3}{G}{G}: Double the
# number of +1/+1 counters on each creature you control."
BRISTLY_BILL = C("Bristly Bill, Spine Sower", "Creature", {"gen": 1, "G": 1},
                 2, 2, priority=8, threat=6.0, tags=("Legendary",))

# "Trample / When this creature enters, create a Lander token. / Landfall --
# creatures you control get +1/+1 and gain vigilance and haste until end of
# turn."
GLACIER_GODMAW = C("Glacier Godmaw", "Creature", {"gen": 5, "G": 2}, 6, 6,
                   priority=8.5, threat=9.0)

BATCH6_CANDIDATES = (ELFSWORN_GIANT, CHOCOBO_RACETRACK,
                     DANCING_FROM_DARK_TO_DAWN, MOLE_MAN, MOSSBORN_HYDRA,
                     BRISTLY_BILL, GLACIER_GODMAW)

BATCH4_CANDIDATES = (NISSA_RESURGENT_ANIMIST, TRAVELING_CHOCOBO,
                     ARCHDRUIDS_CHARM, AWAKEN_THE_WOODS,
                     EXPEDITION_MAP, ZURAN_ORB)

# ---------------------------------------------------------------------------
# MYSTERY BOOSTER COMMANDER EDITION (Scryfall `mbc`), text fetched 2026-09-29.
# The set releases 2026-11-09 and its new cards read `not_legal` in Commander
# on Scryfall; the owner's table plays them (2026-09-29). §0z74.
# ---------------------------------------------------------------------------

# AUTUMN WILLOW, HARMONY  {3}{G}{G}  3/3  Legendary Creature - Avatar
#   "Hexproof. When Autumn Willow enters, create a 1/1 green Forest Dryad land
#    creature token. (It's affected by summoning sickness.) Whenever you tap a
#    land creature for mana, add an additional {G}."
#
# The token is Awaken the Woods' token exactly (`azusa.forest_dryad_tokens`),
# so it is a landfall trigger. The doubler reads every LAND CREATURE: the
# Dryads, Dryad Arbor, an animated land, and -- with Ashaya out -- every
# nontoken creature, which Ashaya makes a Forest.
AUTUMN_WILLOW_HARMONY = C("Autumn Willow, Harmony", "Creature",
                          {"gen": 3, "G": 2}, 3, 3, priority=7.5, threat=6.0)

MBC_CANDIDATES = (AUTUMN_WILLOW_HARMONY,)


# ---------------------------------------------------------------------------
# LAND CANDIDATES, 2026-10-06 (§0z113). Oracle text from Scryfall that day; the
# Proposals in edhmc/pending.py carry it verbatim. The fetches crack through
# azusa.crack_fetch (`script` names how the fetched Forest enters); the true
# fetches' 1 life is not charged -- a CEILING, as for the deck's own.
# ---------------------------------------------------------------------------
VERDANT_CATACOMBS = L("Verdant Catacombs", "", script="fetch")
MISTY_RAINFOREST = L("Misty Rainforest", "", script="fetch")
PRISMATIC_VISTA = L("Prismatic Vista", "", script="fetch")
# "...put it onto the battlefield tapped" -- Terramorphic Expanse's text.
EVOLVING_WILDS = next(c for c in LANDS if c.name == "Evolving Wilds")
# "...tapped, then shuffle. Then if you control four or more lands, untap
# that land."
FABLED_PASSAGE = next(c for c in LANDS if c.name == "Fabled Passage")
# "This land enters tapped. {T}: Add {C}. {2}, {T}, Sacrifice this land:
# Search your library for up to two basic land cards that share a land type,
# put them onto the battlefield tapped, then shuffle." azusa.activations.
MYRIAD_LANDSCAPE = L("Myriad Landscape", "C", tapped=True, script="myriad")
# "This land enters tapped. {T}: Add {C}. Whenever this land or another land
# you control enters, if you control seven or more lands with different names,
# create a 2/2 black Zombie creature token." azusa._landfall_payoffs.
FIELD_OF_THE_DEAD = L("Field of the Dead", "C", tapped=True,
                      script="field_of_the_dead")

LAND_CANDIDATES = (VERDANT_CATACOMBS, MISTY_RAINFOREST, PRISMATIC_VISTA,
                   EVOLVING_WILDS, FABLED_PASSAGE, MYRIAD_LANDSCAPE,
                   FIELD_OF_THE_DEAD)


# STAR TREK, 2026-10-23 (the owner's set review). Oracle text from
# api.scryfall.com, recorded verbatim on the Proposal in edhmc/ledger/azusa.py.
# "Strange new worlds -- Captain Pike's power and toughness are each equal to
# the number of differently named lands you control. You may look at the top
# card of your library any time. You may play lands from the top of your
# library." */* -- defined 0/0; azusa.DYNAMIC_PT_NAMED_LANDS supplies the
# count, and `top_access` the zone.
CAPTAIN_PIKE = C("Captain Pike, Fullness of Time", "Creature",
                 {"gen": 1, "G": 2}, 0, 0, priority=8.5, threat=6.0,
                 tags=("Legendary",))

STAR_TREK_CANDIDATES = (CAPTAIN_PIKE,)


# ---------------------------------------------------------------------------
# HEXHAVEN INVIGORATOR, proposed by the owner 2026-11-22 (§0z249). Reality
# Fracture; text from api.scryfall.com that day, verbatim on the Proposal in
# edhmc/ledger/azusa.py:
#   {G}{G}{G}{G}  6/6  Creature - Chimera Horror
#   "Vigilance / Whenever this creature is dealt damage, you may search your
#    library for up to that many land cards, put them onto the battlefield
#    tapped, then shuffle."
# Vigilance is generated (`tools.tag_flying`), never typed. The trigger is
# `AzusaGame.on_your_creature_damaged`, which the pod's combat calls with the
# damage each of your creatures was dealt (`opponents.damage_to_attacker`,
# `damage_to_blockers`).
HEXHAVEN_INVIGORATOR = next(c for c in ENCHANTMENTS if c.name == 'Hexhaven Invigorator')
# The card it replaced, CUT 2026-12-20 when this swap was committed
# (§0z338, the owner); kept so its text and its tests stay.
PERILOUS_FORAYS = C("Perilous Forays", "Enchantment", {"gen": 3, "G": 2}, priority=6.5, threat=6.0)

HEXHAVEN_CANDIDATES = (HEXHAVEN_INVIGORATOR,)


# ---------------------------------------------------------------------------
# THE CARD SCREEN'S LEADERS, 2026-12-26 (§0z387, §0z388). Oracle text from
# api.scryfall.com that day, verbatim on the Proposals in
# edhmc/ledger/azusa.py.
# "Whenever you cast a creature spell, create a 3/3 green Beast creature
# token. / Whenever you cast a noncreature spell, put three +1/+1 counters on
# target creature you control. / Landfall -- ... you gain 3 life."
# COMMITTED 2026-12-26, in Storm Cauldron's position: THAT object.
PRIMEVAL_BOUNTY = next(c for c in ARTIFACTS if c.name == 'Primeval Bounty')

# ---------------------------------------------------------------------------
# CUT 2026-12-26 (§0z390, the owner), kept as constants for the tests and a way back.
STORM_CAULDRON = C("Storm Cauldron", "Artifact", {"gen": 5}, priority=3, threat=6.5)
# CUT 2026-12-30 (§0z399, the owner), for Nissa, Who Shakes the World.
SEERS_SUNDIAL = C("Seer's Sundial", "Artifact", {"gen": 4}, priority=6, threat=5.0)
# "Reach, vigilance / Lumra's power and toughness are each equal to the number
# of lands you control. / When Lumra enters, mill four cards. Then return all
# land cards from your graveyard to the battlefield tapped."
LUMRA = C("Lumra, Bellow of the Woods", "Creature", {"gen": 4, "G": 2}, 0, 0,
          priority=8.5, threat=7.5)
SCREEN_CANDIDATES = (PRIMEVAL_BOUNTY, LUMRA)



# THE WIDE SEARCH'S LEADER, 2026-12-30 (§0z395, §0z401). Oracle text from
# api.scryfall.com that day, verbatim on the Proposal in edhmc/ledger/azusa.py.
# COMMITTED 2026-12-31, in Sylvan Awakening's position: THAT object.
ESSENCE_WARDEN = next(c for c in SORCERIES
                      if c.name == 'Essence Warden')
# CUT 2026-12-31 (§0z401, the owner), kept as a constant for the tests and a way back.
SYLVAN_AWAKENING = C("Sylvan Awakening", "Sorcery", {"gen": 2, "G": 1}, priority=7,
                     threat=6.5, script="sylvan_awakening")
LEADS_2026_12_30 = (ESSENCE_WARDEN,)


def _check_inline_copies():
    """The list's committed batch-6 cards and the catalog's constants are ONE
    card written twice each (the list cannot reference a constant defined
    below it). Two copies of one card drift -- CLAUDE.md, "the same rule,
    implemented twice" -- so they are compared field for field at import."""
    deck = build()[0]
    for const in (MOLE_MAN, MOSSBORN_HYDRA):
        listed = next(c for c in deck if c.name == const.name)
        if repr(listed) != repr(const):
            raise AssertionError(f"azusa_v1: the deck list's {const.name} "
                                 f"differs from its catalog constant")


_check_inline_copies()

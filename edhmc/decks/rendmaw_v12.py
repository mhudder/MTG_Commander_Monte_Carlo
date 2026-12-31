"""
Rendmaw, Creaking Nest v12 — deck definition.

Costs are hand-authored (the spreadsheet only stores mana *value*, which cannot
express colour screw — and colour screw is exactly the kind of thing a Monte
Carlo run is good at surfacing). Format:

    C(name, "types", cost, power, toughness, script=..., priority=..., tags=...)

cost keys: "gen" generic, plus W/U/B/R/G/C for coloured/true-colourless pips.
priority: casting preference when several spells are affordable (higher first).
"""

from edhmc.engine import Card
from edhmc.decks._evasion import FLYING, INDESTRUCTIBLE


def C(name, types, cost=None, p=0, t=0, script=None, priority=0.0, tags=(),
      threat=0.0, mana=None, pod_damage=0.0, land_face=(), x_pips=0,
      alt_costs=(), lifelink=False):
    """mana: (amount, "BGC") if the permanent taps for mana.
    pod_damage: drain/burn dealt across the three opponents.
    threat: how badly opponents want it dead (0 = derive from power/MV).

    This is the knob that decides what eats the pod's removal. Anything that
    would make a table say "we have to deal with that" belongs above ~7.
    """
    ma = (mana[0], frozenset(mana[1])) if mana else None
    return Card(name=name,
                types=frozenset(types.split("/")),
                cost=cost or {},
                power=p, toughness=t,
                script=script, priority=priority, mana_ability=ma,
                threat=threat, tags=frozenset(tags), pod_damage=pod_damage,
                land_face=land_face, x_pips=x_pips,
                alt_costs=alt_costs, lifelink=lifelink,
                flying=name in FLYING,
                indestructible=name in INDESTRUCTIBLE)


def L(name, produces, tapped=False, types="Land", script=None, tags=(), p=0, t=0):
    # `indestructible` is consulted here as well as in C() because two of the
    # four indestructible cards in the four lists are LANDS, and both of them
    # are in THIS deck: Darkmoss Bridge and Darksteel Citadel, below. Inert
    # today -- spot_removal and ae_removal both exclude is_land, so a land is
    # never a removal target -- but Card.indestructible was "inert today" too,
    # right up until Erebos.
    return Card(name=name, types=frozenset(types.split("/")),
                is_land=True, produces=frozenset(produces),
                tapped=tapped, script=script, tags=frozenset(tags), power=p, toughness=t,
                indestructible=name in INDESTRUCTIBLE)


COMMANDER = C("Rendmaw, Creaking Nest", "Artifact/Creature",
              {"gen": 3, "B": 1, "G": 1}, 5, 5, priority=9, threat=9.0)

# --------------------------------------------------------------------------
# Nonland cards (63)
# --------------------------------------------------------------------------
NONLANDS = [
    # --- mana ---
    C("Sol Ring", "Artifact", {"gen": 1}, priority=10, tags=("ramp",), threat=4.0, mana=(2, "C")),
    C("Arcane Signet", "Artifact", {"gen": 2}, priority=8, tags=("ramp",), mana=(1, "BGC")),
    C("Golgari Signet", "Artifact", {"gen": 2}, priority=8, tags=("ramp",), mana=(1, "BGC")),
    C("Copper Myr", "Artifact/Creature", {"gen": 2}, 1, 1, priority=7, tags=("ramp",), mana=(1, "G")),
    C("Leaden Myr", "Artifact/Creature", {"gen": 2}, 1, 1, priority=7, tags=("ramp",), mana=(1, "B")),
    C("Palladium Myr", "Artifact/Creature", {"gen": 3}, 2, 2, priority=7, tags=("ramp",), mana=(2, "C")),
    C("Ornithopter of Paradise", "Artifact/Creature", {"gen": 2}, 0, 2, priority=6, tags=("ramp",), mana=(1, "BGC")),
    # Taps for one mana of ANY colour, not just colourless.
    C("Twitching Doll", "Artifact/Creature", {"gen": 1, "G": 1}, 2, 2, priority=6, tags=("ramp",), mana=(1, "BGC")),
    # In Dryad of the Ilysian Grove's position (2026-12-26).
    C("Poison-Tip Archer", "Creature",
      {"gen": 2, "B": 1, "G": 1}, 2, 3, priority=7, threat=6.0),
    C("Sakura-Tribe Elder", "Creature", {"gen": 1, "G": 1}, 1, 1, priority=5, tags=("ramp",)),
    C("Burnished Hart", "Artifact/Creature", {"gen": 3}, 2, 2, priority=5, tags=("ramp",)),
    C("Solemn Simulacrum", "Artifact/Creature", {"gen": 4}, 2, 2, script="draw1", priority=5,
      tags=("ramp",)),
    C("Overlord of the Hauntwoods", "Enchantment/Creature", {"gen": 3, "G": 2}, 6, 5,
      script="overlord", priority=7, tags=("ramp",), threat=7.5,
      alt_costs=(({"gen": 1, "G": 2}, "impending"),)),
    C("Enduring Vitality", "Enchantment/Creature", {"gen": 1, "G": 2}, 3, 3,
      priority=8, tags=("ramp",), threat=7.0),
    C("The Great Henge", "Artifact", {"gen": 7, "G": 2}, priority=8, tags=("ramp",), threat=9.5,
      mana=(2, "G")),

    # --- token engines ---
    C("Bitterblossom", "Kindred/Enchantment", {"gen": 1, "B": 1}, script="bitterblossom",
      priority=9, threat=6.5),
    C("Ophiomancer", "Creature", {"gen": 2, "B": 1}, 2, 2, script="ophiomancer", priority=7, threat=5.5),
    C("Tendershoot Dryad", "Creature", {"gen": 4, "G": 1}, 2, 2, script="tendershoot", priority=7, threat=6.5),
    C("Grist, the Hunger Tide", "Planeswalker/Creature", {"gen": 1, "B": 1, "G": 1},
      script="grist", priority=7, threat=6.5),
    C("Grave Titan", "Creature", {"gen": 4, "B": 2}, 6, 6, script="grave_titan", priority=8, threat=8.5),
    C("Arasta of the Endless Web", "Enchantment/Creature", {"gen": 2, "G": 2}, 3, 5, priority=6, threat=4.0),
    C("Filigree Familiar", "Artifact/Creature", {"gen": 3}, 2, 2, priority=4),
    C("Woe Strider", "Creature", {"gen": 2, "B": 1}, 3, 2, script="woe_strider", priority=5),
    # In Dockside Chef's position (2026-12-31).
    C("Essence Warden", "Creature", {"G": 1}, 1, 1, priority=7, threat=3.5),

    # --- token payoffs / anthems ---
    # Creatures you control have base P/T 6/6 and are Oozes. The Elephant
    # trigger ("whenever an opponent casts a spell, if it's not their turn")
    # is `engine.march_elephant` since §0z47, and fires only on opponents'
    # counterspells -- the one opponent spell the model puts on your turn --
    # so its numbers are still a floor, a higher one.
    C("March of the World Ooze", "Enchantment", {"gen": 3, "G": 3},
      priority=8, tags=("pump",), threat=9.0),
    C("Metallic Mimic", "Artifact/Creature", {"gen": 2}, 2, 1, priority=6, threat=5.0),
    C("Idol of Oblivion", "Artifact", {"gen": 2}, priority=7, threat=5.0),
    C("Primal Vigor", "Enchantment", {"gen": 4, "G": 1}, priority=7, threat=8.5),
    C("Ohran Frostfang", "Creature", {"gen": 3, "G": 2}, 2, 6, priority=7, threat=7.0),
    C("Verdurous Gearhulk", "Artifact/Creature", {"gen": 3, "G": 2}, 4, 4,
      script="gearhulk", priority=6, tags=("pump",)),
    C("Beastmaster Ascension", "Enchantment", {"gen": 2, "G": 1}, priority=4, tags=("pump",), threat=6.0),
    C("Coat of Arms", "Artifact", {"gen": 5}, priority=5, tags=("pump",), threat=8.0),
    C("Overwhelming Stampede", "Sorcery", {"gen": 3, "G": 2}, priority=6,
      tags=("pump",), script="stampede"),
    C("Steel Overseer", "Artifact/Creature", {"gen": 2}, 1, 1, priority=5, threat=5.5),
    C("Roaming Throne", "Artifact/Creature", {"gen": 4}, 4, 4, priority=8, threat=6.0),

    # --- aristocrats / draw ---
    C("Blood Artist", "Creature", {"gen": 1, "B": 1}, 0, 1, priority=6, threat=5.5),
    # In Erebos, Bleak-Hearted's position (2026-12-26).
    C("Creakwood Liege", "Creature", {"gen": 1, "B": 3}, 2, 2,
      priority=7, threat=7.0,
      alt_costs=(({"gen": 1, "B": 2, "G": 1}, "hybrid"),
                 ({"gen": 1, "B": 1, "G": 2}, "hybrid"),
                 ({"gen": 1, "G": 3}, "hybrid"))),
    C("The Meathook Massacre", "Enchantment", {"gen": 2, "B": 2}, priority=4, threat=6.5,
      x_pips=2),
    C("Midnight Reaper", "Creature", {"gen": 2, "B": 1}, 3, 2, priority=5, threat=4.5),
    C("Deathreap Ritual", "Enchantment", {"gen": 2, "B": 1, "G": 1}, priority=5, threat=4.5),
    C("Whip of Erebos", "Artifact/Enchantment", {"gen": 2, "B": 2}, priority=4, threat=5.0),
    C("Village Rites", "Instant", {"B": 1}, priority=1),
    C("Reap", "Instant", {"gen": 1, "G": 1}, priority=1),
    C("Shigeki, Jukai Visionary", "Enchantment/Creature", {"gen": 1, "G": 1}, 1, 3, priority=5),
    C("Gloomshrieker", "Enchantment/Creature", {"gen": 1, "B": 1, "G": 1}, 2, 1, priority=5),
    C("Pygmy Kavu", "Creature", {"gen": 3, "G": 1}, 1, 2, priority=1),
    C("Ashnod's Altar", "Artifact", {"gen": 3}, priority=4, threat=4.5),

    # --- artifacts matter ---
    C("Foundry Inspector", "Artifact/Creature", {"gen": 3}, 3, 2, priority=6),
    C("Junk Diver", "Artifact/Creature", {"gen": 3}, 1, 1, priority=4),
    C("Myr Retriever", "Artifact/Creature", {"gen": 2}, 1, 1, priority=5),
    C("Scrap Trawler", "Artifact/Creature", {"gen": 3}, 3, 2, priority=3),
    C("Biotransference", "Enchantment", {"gen": 2, "B": 2}, priority=5, threat=6.0),

    # --- interaction (goldfish: bodies + Rendmaw triggers only) ---
    C("Haywire Mite", "Artifact/Creature", {"gen": 1}, 1, 1, priority=4),
    C("Massacre Wurm", "Creature", {"gen": 3, "B": 3}, 6, 5, priority=4, threat=6.0, tags=("wipe", "onesided",)),
    C("Bow of Nylea", "Artifact/Enchantment", {"gen": 1, "G": 2}, priority=3,
      threat=4.5),
    C("Lignify", "Kindred/Enchantment", {"gen": 1, "G": 1}, priority=2,
      threat=1.0),
    C("Nameless Inversion", "Kindred/Instant", {"gen": 1, "B": 1}, priority=2),
    C("Assassin's Trophy", "Instant", {"B": 1, "G": 1}, priority=2),
    C("Beast Within", "Instant", {"gen": 2, "G": 1}, priority=2),
    # Kindred Instant — TWO card types, so it triggers Rendmaw.
    C("Eyeblight's Ending", "Kindred/Instant", {"gen": 2, "B": 1}, priority=2),
    C("Heroic Intervention", "Instant", {"gen": 1, "G": 1}, priority=2),
    C("Culling Ritual", "Sorcery", {"gen": 2, "B": 1, "G": 1}, priority=1, tags=("wipe",)),
    C("Toxic Deluge", "Sorcery", {"gen": 2, "B": 1}, priority=1, tags=("wipe",)),
    # MDFC: {2}{B}{B} instant on the front, Hagra Broodpit (tapped, taps for B)
    # on the back. The engine now plays whichever face it needs.
    C("Hagra Mauling", "Instant", {"gen": 2, "B": 2}, priority=2,
      land_face=("B", True)),
]

# --------------------------------------------------------------------------
# Lands (36)
# --------------------------------------------------------------------------
LANDS = (
    [L("Forest", "G") for _ in range(7)] +
    [L("Swamp", "B") for _ in range(6)] +
    [
        L("Command Tower", "BG"),
        L("Overgrown Tomb", "BG"),
        L("Llanowar Wastes", "BGC"),
        L("Darkbore Pathway", "BG"),
        L("Deathcap Glade", "BG"),
        L("Necroblossom Snarl", "BG"),
        L("Cavern of Souls", "BG"),
        L("Tainted Wood", "BG"),
        L("Golgari Rot Farm", "BG", tapped=True, tags=("bounce",)),
        L("Woodland Chasm", "BG", tapped=True),
        L("Darkmoss Bridge", "BG", tapped=True, types="Artifact/Land"),
        L("Bojuka Bog", "B", tapped=True),
        L("Witch's Cottage", "B", tapped=True),
        L("Castle Locthwain", "B"),
        L("Khalni Garden", "G", tapped=True, script="khalni_garden"),
        L("Grim Backwoods", "C"),
        L("High Market", "C"),
        L("Darksteel Citadel", "C", types="Artifact/Land"),
        L("Treasure Vault", "C", types="Artifact/Land"),
        L("Vault of Whispers", "B", types="Artifact/Land"),
        L("Tree of Tales", "G", types="Artifact/Land"),
        L("Dryad Arbor", "G", types="Land/Creature", p=1, t=1),
    ]
)


def build():
    deck = [c for c in NONLANDS] + [c for c in LANDS]
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    return deck, COMMANDER


# --------------------------------------------------------------------------
# The candidate swap
# --------------------------------------------------------------------------
NOXIOUS_GEARHULK = C("Noxious Gearhulk", "Artifact/Creature",
                     {"gen": 4, "B": 2}, 5, 4, priority=6, threat=7.0)
# Artifact Creature -> 2 card types -> triggers Rendmaw. ETB removal is not
# modelled (opponents' boards are a blocker count).

BABA_LYSAGA = C("Baba Lysaga, Night Witch", "Creature",
                {"gen": 1, "B": 1, "G": 1}, 3, 3, priority=8, threat=7.5,
                script="baba")
# {T}, Sac up to three permanents: if 3+ CARD TYPES among them, each opponent
# loses 3, gain 3, draw 3. This deck is built out of multi-type permanents.

EZURIS_PREDATION = C("Ezuri's Predation", "Sorcery", {"gen": 5, "G": 3},
                     priority=6, threat=8.0, script="predation")

MARCH_OF_THE_WORLD_OOZE = C("March of the World Ooze", "Enchantment",
                            {"gen": 3, "G": 3}, priority=8, tags=("pump",), threat=9.0)
# In the deck as of v12, and referenced by name from validate.py's real
# comparison. (It was also kept for run_swap.py, which was deleted on
# 2026-09-09 as dead code -- it named cards cut from the deck in 2026-08.)

# Cut in v12, kept so validate.py can still measure CRN on the same real
# comparison it always has (now run in the other direction: March -> Clamp).
SKULLCLAMP = C("Skullclamp", "Artifact", {"gen": 1}, priority=9, threat=2.5)


# ---------------------------------------------------------------------------
# 2026-09-04 candidates
# ---------------------------------------------------------------------------
# "Whenever a creature you control dies, each opponent loses 1 life and you
# gain 1 life." — a Meathook Massacre drain half on a 3-mana artifact, plus
# "{1}{B}{G}, {T}, Sacrifice a creature: return target creature card from your
# graveyard to the battlefield. Activate only as a sorcery."
# ONE card type, so it does NOT trigger Rendmaw.
CAULDRON_OF_ESSENCE = C("Cauldron of Essence", "Artifact",
                        {"gen": 1, "B": 1, "G": 1}, priority=7, threat=6.5)

# MDFC. Front: {B/G} instant, "+1/+1 counter on target creature, it gains
# indestructible until end of turn". Back: Old-Growth Grove, a tapped BG land.
# The hybrid pip is expressed as {B} with a {G} alternative cost, which is what
# hybrid actually is for a payment solver. One card type on the front face, so
# no Rendmaw trigger.
REVITALIZING_REPAST = C("Revitalizing Repast", "Instant", {"B": 1},
                        priority=2, script="repast",
                        alt_costs=(({"G": 1}, "hybrid"),),
                        land_face=("BG", True))

# {6} 6/6 deathtouch lifelink; dies -> a 3/3 deathtouch Wurm and a 3/3 lifelink
# Wurm. Artifact Creature = TWO card types, so it triggers Rendmaw.
# Deathtouch is not modelled (this engine only prices it for Ohran Frostfang,
# as a blocker deterrent), so this is a floor.
WURMCOIL_ENGINE = C("Wurmcoil Engine", "Artifact/Creature", {"gen": 6}, 6, 6,
                    priority=7, threat=8.0, lifelink=True)

# ---------------------------------------------------------------------------
# 2026-09-16 proposals (§0z26). Oracle text verified against api.scryfall.com
# the same day; see edhmc/pending.py's PROPOSED entries.
# ---------------------------------------------------------------------------
# "If an effect would create one or more tokens under your control, it creates
# twice that many of those tokens instead." Primal Vigor without the symmetry.
PARALLEL_LIVES = C("Parallel Lives", "Enchantment", {"gen": 3, "G": 1},
                   priority=8.0, threat=3.0)

# "Devour 2 ... At the beginning of your upkeep, create a 1/1 green Saproling
# creature token for each +1/+1 counter on this creature."
MYCOLOTH = C("Mycoloth", "Creature", {"gen": 3, "G": 2}, 4, 4,
             priority=8.0, threat=7.0, script="mycoloth")

BATCH_2026_09_16 = (PARALLEL_LIVES, MYCOLOTH)

# "Whenever another creature you control dies, create a Treasure token."
# {3}{B} 1/4 Creature -- Human Pirate. Proposed 2026-09-16 and abandoned in
# §0z26 because rendmaw had no Treasures; §0z64 gave it them
# (`engine.rendmaw_mana`). ONE card type, so no Rendmaw trigger. Threat as
# shilgengar_v1's copy; priority at this list's Blood Artist, the payoff it
# sits beside (priorities are per-deck scales, so not shilgengar's 7).
PITILESS_PLUNDERER = C("Pitiless Plunderer", "Creature", {"gen": 3, "B": 1},
                       1, 4, priority=6, threat=5.5)

# ---------------------------------------------------------------------------
# REALITY FRACTURE (Scryfall `fra`), 2026-09-21. PREVIEW TEXT -- the set
# releases 2026-10-02, so this can still change before release.
# ---------------------------------------------------------------------------

# "{2}{B} 5/5 Legendary Creature -- Human Rogue. Threshold -- You can't cast
# this spell unless there are seven or more cards in your graveyard. Menace.
# {B}, Discard this card: Target creature gets -3/-1 until end of turn."
#
# A THREE-MANA 5/5 WITH A CONDITION THIS DECK MEETS BY ITSELF: it sacrifices its
# own tokens and mills itself through Deathreap Ritual and Dockside Chef, so
# seven cards in the yard is a mid-game formality rather than a real cost. The
# gate is modelled in engine.main_phase as a castability restriction (601.3),
# so an early Proft is simply not an option.
#
# TWO CLAUSES ARE NOT MODELLED and both are small: MENACE, because this engine
# never blocks with your creatures and the pod's blocks are abstract (§4); and
# the discard ability, which is a -3/-1 shrink aimed at a creature the pod does
# not own as an object. The row is a floor by both.
PROFT_SINISTER_MASTERMIND = C("Proft, Sinister Mastermind", "Creature",
                              {"gen": 2, "B": 1}, 5, 5,
                              priority=8, threat=7.5)

FRA_CANDIDATES = (PROFT_SINISTER_MASTERMIND,)

# ---------------------------------------------------------------------------
# MYSTERY BOOSTER COMMANDER EDITION (Scryfall `mbc`), text fetched 2026-09-29.
# The set releases 2026-11-09 and its new cards read `not_legal` in Commander
# on Scryfall; the owner's table plays them (2026-09-29). §0z74.
# ---------------------------------------------------------------------------

# DAVVOL, EVINCAR OF RATH  {2}{B}{G}  2/2  Legendary Creature - Phyrexian Noble
#   "Whenever another creature you control enters, you lose 1 life and add {B}."
#
# MANDATORY, and in the deck that makes the most tokens in the project. Every
# Bird, Saproling, Faerie and Spider is {B} -- spendable only in the step it
# arrives in -- and a point of life. `engine.davvol_trigger`.
DAVVOL_EVINCAR_OF_RATH = C("Davvol, Evincar of Rath", "Creature",
                           {"gen": 2, "B": 1, "G": 1}, 2, 2,
                           priority=6.5, threat=6.0)

# THOMIL, THE DESTROYER  {3}{B}{B}  Legendary Planeswalker, loyalty 4
#   "+2: Create a 2/2 black Zombie creature token.
#     0: You may sacrifice a creature. If you do, add {B}{B}{B}.
#    -5: Create a Lord of the Pit token."
THOMIL_THE_DESTROYER = C("Thomil, the Destroyer", "Planeswalker",
                         {"gen": 3, "B": 2}, priority=7, threat=7.0)

MBC_CANDIDATES = (DAVVOL_EVINCAR_OF_RATH, THOMIL_THE_DESTROYER)


# LAND CANDIDATES, 2026-10-06 (§0z113). Oracle text from api.scryfall.com,
# recorded verbatim on each Proposal in edhmc/pending.py. Measured in place of
# the basic they would replace (diagnostics/run_land_candidates.py).
# "{T}: Add {G} for each creature you control." -- engine.named_land_mana.
GAEAS_CRADLE = L("Gaea's Cradle", "G")
# "{T}: Add {C}{C}. This land deals 2 damage to you."
ANCIENT_TOMB = L("Ancient Tomb", "C")
LAND_CANDIDATES = (GAEAS_CRADLE, ANCIENT_TOMB)


# ---------------------------------------------------------------------------
# THE OWNER'S MULTI-TYPE BATCH, 2026-10-10 (§0z125). A Scryfall search for
# cards with two or more card types that fit the deck's flying, token and
# forced-combat themes; the owner asked for these five to be modelled, and
# named H.E.R.B.I.E. regardless. Oracle text verbatim on each Proposal in
# edhmc/pending.py. EVERY ONE IS TWO CARD TYPES, so every cast is a Rendmaw
# trigger -- that is the half of each card this engine already had.
# ---------------------------------------------------------------------------

# {2} 1/1 Legendary Artifact Creature -- Robot Scout. "Flying / At the
# beginning of combat on your turn, if you've cast a noncreature spell this
# turn, surveil 1. / {T}: Add {C}. / {1}, {T}: Add one mana of any color."
# A mana creature on the Copper Myr line. The filter ({1},{T}: any colour) is
# net zero mana and is not modelled -- a floor on fixing. The surveil is
# `herbie_surveil`, at the beginning of combat.
HERBIE_LOVABLE_ROBOT = C("H.E.R.B.I.E., Lovable Robot", "Artifact/Creature",
                         {"gen": 2}, 1, 1, priority=7, tags=("ramp",),
                         mana=(1, "C"))

# {2}{B}{G} 2/3 Legendary Artifact Creature -- Scarecrow. "When The
# Swarmweaver enters, create two 1/1 black and green Insect creature tokens
# with flying. / Delirium -- As long as there are four or more card types
# among cards in your graveyard, Insects and Spiders you control get +1/+1
# and have deathtouch." The pump is in `Game.power_of`/`toughness_of`
# (`swarmweaver_bonus`); deathtouch is §4-blind.
THE_SWARMWEAVER = C("The Swarmweaver", "Artifact/Creature",
                    {"gen": 2, "B": 1, "G": 1}, 2, 3,
                    script="swarmweaver", priority=7, threat=6.0)

# {3}{B} 4/3 Artifact Creature -- Scarecrow. "You may cast this card from your
# graveyard by paying 2 life and sacrificing an artifact or creature in
# addition to paying its other costs." Cast from the graveyard by
# `main_phase` (`wickerfolk_option`): every recast is a Rendmaw trigger.
WICKERFOLK_INDOMITABLE = C("Wickerfolk Indomitable", "Artifact/Creature",
                           {"gen": 3, "B": 1}, 4, 3, priority=5)

# {2}{B} 0/4 Artifact Creature -- Wall. "Defender, reach / Whenever you
# attack, create a 2/1 colorless Construct artifact creature token with
# flying named Ballistic Boulder that's tapped and attacking. Sacrifice that
# token at the beginning of the next end step." `enters_attacking` and
# `boulder_end_step`; defender from the generated `_evasion.DEFENDER`.
FIRE_NAVY_TREBUCHET = C("Fire Navy Trebuchet", "Artifact/Creature",
                        {"gen": 2, "B": 1}, 0, 4, priority=6, threat=4.5)

# {2}{B} 3/3 Artifact Creature -- Dalek. "Menace / Myriad" -- one token copy
# per opponent other than the defending player, tapped and attacking, exiled
# at end of combat. `enters_attacking` and `myriad_exile`.
DALEK_SQUADRON = C("Dalek Squadron", "Artifact/Creature",
                   {"gen": 2, "B": 1}, 3, 3, priority=6)

BATCH_2026_10_10 = (HERBIE_LOVABLE_ROBOT, THE_SWARMWEAVER,
                    WICKERFOLK_INDOMITABLE, FIRE_NAVY_TREBUCHET,
                    DALEK_SQUADRON)


# THE CARD SCREEN'S LEADERS, 2026-12-26 (§0z387, §0z388). Oracle text from
# api.scryfall.com that day, verbatim on the Proposals in
# edhmc/ledger/rendmaw.py. Read by NAME in edhmc/rendmaw.py. The Liege's
# {B/G}{B/G}{B/G} is the convention for a hybrid pip: the printed cost and one
# "hybrid" mode for each other way to pay.
# COMMITTED 2026-12-26, in Dryad of the Ilysian Grove's position: THAT object.
POISON_TIP_ARCHER = next(c for c in NONLANDS if c.name == 'Poison-Tip Archer')
# COMMITTED 2026-12-26, in Erebos, Bleak-Hearted's position: THAT object.
CREAKWOOD_LIEGE = next(c for c in NONLANDS if c.name == 'Creakwood Liege')

# ---------------------------------------------------------------------------
# CUT 2026-12-26 (§0z390, the owner), kept as constants for the tests and a way back.
# NOT a creature while devotion to black is under five
# (engine.DEVOTION_CONDITIONAL_CREATURES), indestructible (tagged by
# tag_flying.py, not by hand), and its card draw is a death TRIGGER rather
# than the sac-for-a-card the engine used to give it.
EREBOS = C("Erebos, Bleak-Hearted", "Enchantment/Creature", {"gen": 3, "B": 1}, 5, 6, priority=6, threat=6.0)
DRYAD_OF_THE_ILYSIAN_GROVE = C("Dryad of the Ilysian Grove", "Enchantment/Creature", {"gen": 2, "G": 1}, 2, 4,
                               priority=9, tags=("ramp",), threat=5.5)
SCREEN_CANDIDATES = (POISON_TIP_ARCHER, CREAKWOOD_LIEGE)


# THE WIDE SEARCH'S LEADER, 2026-12-30 (§0z395, §0z401). Oracle text from
# api.scryfall.com that day, verbatim on the Proposal in edhmc/ledger/rendmaw.py.
# COMMITTED 2026-12-31, in Dockside Chef's position: THAT object.
ESSENCE_WARDEN = next(c for c in NONLANDS
                      if c.name == 'Essence Warden')
# CUT 2026-12-31 (§0z401, the owner), kept as a constant for the tests and a way back.
DOCKSIDE_CHEF = C("Dockside Chef", "Enchantment/Creature", {"B": 1}, 1, 2, priority=5)
LEADS_2026_12_30 = (ESSENCE_WARDEN,)

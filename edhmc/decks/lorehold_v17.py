"""
Lorehold, the Historian v17 — deck definition.

v17 (2026-10-10) commits two of the owner's three staged swaps from §0z124:
-Verge Rangers +Furygale Flocking and -Lightning Greaves +Profound Journey,
each in its cut's EXACT list position, so the list is card for card the one
the head-to-heads measured. -Boros Charm +Immolating Gyre followed on
2026-12-23, in Boros Charm's position.

    Lorehold, the Historian  {3}{R}{W}  5/5 Elder Dragon, flying haste
      Each instant and sorcery card in your hand has miracle {2}.
      At the beginning of each opponent's upkeep, you may discard a card.
      If you do, draw a card.

Costs are hand-authored and were verified card-by-card against Scryfall oracle
text on 2026-09-03; see ORACLE_AUDIT_LOREHOLD.md. Before that audit this
docstring claimed the real cost was always used — it was wrong for 20 cards,
so if a cost here disagrees with Scryfall now, Scryfall is right and this file
is a regression.
"""

from edhmc.engine import Card
from edhmc.decks._evasion import FLYING, INDESTRUCTIBLE


def C(name, types, cost=None, p=0, t=0, script=None, priority=0.0, tags=(),
      threat=0.0, miracle=None, treasures=0, mana=None,
      pod_damage=0.0, tokens=(), discards=0, land_face=(), x_pips=0,
      haste=False, alt_costs=()):
    """mana: (amount, "RWC") if the permanent taps for mana.
    pod_damage: direct damage dealt across the three opponents.
    tokens: (count, power, toughness) created on resolution."""
    ma = (mana[0], frozenset(mana[1])) if mana else None
    return Card(name=name, types=frozenset(types.split("/")), cost=cost or {},
                power=p, toughness=t, script=script, priority=priority,
                threat=threat, tags=frozenset(tags), mana_ability=ma,
                miracle_cost=miracle or {}, treasures=treasures,
                pod_damage=pod_damage, tokens=tokens, discards=discards,
                land_face=land_face, x_pips=x_pips, haste=haste,
                alt_costs=alt_costs,
                flying=name in FLYING,
                indestructible=name in INDESTRUCTIBLE)


def L(name, produces, tapped=False, types="Land", tags=()):
    return Card(name=name, types=frozenset(types.split("/")), is_land=True,
                produces=frozenset(produces), tapped=tapped,
                tags=frozenset(tags),
                # No land in this list is indestructible; read from the same
                # generated set anyway so every L() in the project agrees.
                indestructible=name in INDESTRUCTIBLE)


# "Flying, haste" (Scryfall). The haste was untagged until item 46 (§0z197
# E) and still is read where the commander is cast (`sick=False` in
# lorehold.py); the tag is the data `audit_cards` checks.
COMMANDER = C("Lorehold, the Historian", "Creature",
              {"gen": 3, "R": 1, "W": 1}, 5, 5, priority=10, threat=9.0,
              haste=True)

# ---------------------------------------------------------------------------
# Artifacts (12)
# ---------------------------------------------------------------------------
ARTIFACTS = [
    C("Sol Ring", "Artifact", {"gen": 1}, priority=10, tags=("ramp",), threat=4.0,
      mana=(2, "C")),
    C("Arcane Signet", "Artifact", {"gen": 2}, priority=8, tags=("ramp",), mana=(1, "RW")),
    C("Boros Signet", "Artifact", {"gen": 2}, priority=8, tags=("ramp",), mana=(1, "RW")),
    C("Talisman of Conviction", "Artifact", {"gen": 2}, priority=8, tags=("ramp",),
      mana=(1, "RWC")),
    # Committed 2026-12-20 in Ruby Medallion's slot (§0z338): the position the staged
    # list measured, so the committed list plays the same games.
    C("Prisoner's Dilemma", "Sorcery", {"gen": 3, "R": 2},
        priority=4, script="prisoners_dilemma"),
    C("Bender's Waterskin", "Artifact", {"gen": 3}, priority=7, tags=("ramp", "cross_turn"),
      threat=4.5, mana=(1, "RW")),
    # "{T}: A player of your choice adds {C}" — colourless only, unlike
    # Bender's Waterskin, which really is any colour.
    C("Victory Chimes", "Artifact", {"gen": 3}, priority=7, tags=("ramp", "cross_turn"),
      threat=4.5, mana=(1, "C")),
    C("Sensei's Divining Top", "Artifact", {"gen": 1}, priority=8.5, threat=6.5),
    C("Scroll Rack", "Artifact", {"gen": 2}, priority=9.5, threat=7.5),
    C("Library of Leng", "Artifact", {"gen": 1}, priority=9.8, threat=7.0),
    # COMMITTED 2026-10-10 into Lightning Greaves' exact list position (the
    # order is the library order every measurement shuffled), so a sorcery
    # sits in the artifact block. -Lightning Greaves +Profound Journey,
    # §0z124. {5}{W}{W}: "Return target permanent card from your graveyard
    # to the battlefield. Rebound." Rebound from `_evasion.REBOUND`.
    C("Profound Journey", "Sorcery", {"gen": 5, "W": 2},
      priority=5, script="profound_journey"),
    C("Monument to Endurance", "Artifact", {"gen": 3}, priority=6, threat=5.0),
]

# ---------------------------------------------------------------------------
# Creatures (11 + commander)
# ---------------------------------------------------------------------------
CREATURES = [
    # In Mother of Runes's position (2026-12-26).
    C("Impulsivity", "Creature", {"gen": 6, "R": 1}, 7, 5,
      priority=6, threat=7.5),
    # In Dragon's Rage Channeler's position (2026-12-26).
    C("Increasing Devotion", "Sorcery", {"gen": 3, "W": 2},
      priority=5, script="devotion"),
    # Reach; noncreature spells cost {1} less; 2 damage to EACH opponent on
    # every noncreature cast. A second Guttersnipe that also ramps.
    C("Longshot, Rebel Bowman", "Creature", {"gen": 3, "R": 1}, 3, 3,
      priority=9, threat=7.5, script="longshot"),
    C("Guttersnipe", "Creature", {"gen": 2, "R": 1}, 2, 2, priority=6, threat=6.5),
    C("Pinnacle Monk", "Creature", {"gen": 3, "R": 2}, 2, 2, priority=3,
      tags=("mdfc",), land_face=("R", True)),
    # COMMITTED 2026-10-10 into Verge Rangers' exact list position, so a
    # sorcery sits in the creature block. -Verge Rangers +Furygale Flocking,
    # §0z124. {8}{R}{R}: "This spell costs {1} less to cast for each instant
    # and sorcery card in your graveyard. For each opponent, create two 3/3
    # blue and red Elemental creature tokens with flying that attack that
    # opponent this turn if able. They gain haste until end of turn."
    C("Furygale Flocking", "Sorcery", {"gen": 8, "R": 2},
      priority=7, script="furygale"),
    C("Hexing Squelcher", "Creature", {"gen": 1, "R": 1}, 2, 2, priority=4),
    C("Storm-Kiln Artist", "Creature", {"gen": 3, "R": 1}, 2, 2, priority=7, threat=7.0),
    C("Monastery Mentor", "Creature", {"gen": 2, "W": 1}, 2, 2,
      priority=8, threat=7.5, script="mentor"),
    C("The Dawning Archaic", "Creature", {"gen": 10}, 7, 7,
      priority=8, threat=8.5),
    # In Goliath Daydreamer's position (2026-12-31).
    C("Return to the Light Realms", "Sorcery", {"gen": 7, "W": 2},
      priority=8, script="light_realms"),
]

# ---------------------------------------------------------------------------
# Enchantments (6)
# ---------------------------------------------------------------------------
ENCHANTMENTS = [
    C("Land Tax", "Enchantment", {"W": 1}, priority=7, threat=5.5),
    # In Artist's Talent's position (2026-12-26).
    C("Dance with Calamity", "Sorcery", {"gen": 7, "R": 1},
      priority=7, script="calamity"),
    C("Double Vision", "Enchantment", {"gen": 3, "R": 2}, priority=9.0, threat=8.0),
    C("Penance", "Enchantment", {"gen": 2, "W": 1}, priority=8, threat=6.0),
    C("Arcane Bombardment", "Enchantment", {"gen": 4, "R": 2},
      priority=10.2, threat=8.5),
    C("Smothering Tithe", "Enchantment", {"gen": 3, "W": 1}, priority=9, threat=8.5),
]

# ---------------------------------------------------------------------------
# Instants (15)
# ---------------------------------------------------------------------------
INSTANTS = [
    C("Swords to Plowshares", "Instant", {"W": 1}, priority=2),
    C("Path to Exile", "Instant", {"W": 1}, priority=2),
    C("Enlightened Tutor", "Instant", {"W": 1}, priority=6, script="tutor"),
    # A sorcery in Boros Charm's position (2026-12-23).
    # {4}{R}{R} sorcery. "Immolating Gyre deals X damage to each creature and
    # planeswalker you don't control, where X is the number of instant and
    # sorcery cards in your graveyard." ONE-SIDED, by each creature's toughness.
    C("Immolating Gyre", "Sorcery", {"gen": 4, "R": 2},
      priority=4, tags=("wipe", "onesided"), script="gyre"),
    C("Thrill of Possibility", "Instant", {"gen": 1, "R": 1}, priority=3, script="draw2", discards=1),
    C("Sejiri Shelter", "Instant", {"gen": 1, "W": 1}, priority=1, tags=("mdfc",),
      land_face=("W", True)),
    C("Dawn's Truce", "Instant", {"gen": 1, "W": 1}, priority=2),
    C("Chaos Warp", "Instant", {"gen": 2, "R": 1}, priority=2),
    C("Generous Gift", "Instant", {"gen": 2, "W": 1}, priority=2),
    C("Big Score", "Instant", {"gen": 3, "R": 1}, priority=4, script="draw2_treasure", treasures=2, discards=1),
    C("Unexpected Windfall", "Instant", {"gen": 2, "R": 2}, priority=4,
      script="draw2_treasure", treasures=2, discards=1),
    C("Bolt Bend", "Instant", {"gen": 3, "R": 1}, priority=1),
    C("Invoke Calamity", "Instant", {"gen": 1, "R": 4}, priority=5, threat=6.0,
      script="invoke_calamity"),
    C("Perch Protection", "Instant", {"gen": 4, "W": 2}, priority=3),
    # NOT a wipe: each opponent exiles their single greatest-power creature,
    # plus spell-mastery damage. Modelled as an edict, not a board sweep.
    C("Olórin's Searing Light", "Instant", {"gen": 2, "R": 1, "W": 1},
      priority=4, script="searing_light"),
]

# ---------------------------------------------------------------------------
# Sorceries (21)
# ---------------------------------------------------------------------------
SORCERIES = [
    C("Faithless Looting", "Sorcery", {"R": 1}, priority=3, script="draw2", discards=2),
    C("Gamble", "Sorcery", {"R": 1}, priority=3),
    # OVERLOAD IS A DECLARED MODE as of 2026-09-13 (§1b / §0z20), not a
    # hand-written branch in main_phase with the cost typed out twice. The
    # +1.0 preference is what says "dearer AND better": copy EVERY instant
    # and sorcery in the graveyard rather than one, so take it whenever the
    # mana is there. See engine.castable_modes.
    C("Mizzix's Mastery", "Sorcery", {"gen": 3, "R": 1}, priority=7, threat=7.5,
      script="mastery",
      alt_costs=(({"gen": 5, "R": 3}, "overload", 1.0),)),
    # Modal wheel-for-what-you-pitched, not a flat draw 2. See lorehold.py's
    # `borrowed_knowledge` script and KNOWN_ISSUES §0f.
    C("Borrowed Knowledge", "Sorcery", {"gen": 2, "R": 1, "W": 1}, priority=3,
      script="borrowed_knowledge"),
    C("Promise of Loyalty", "Sorcery", {"gen": 4, "W": 1}, priority=3, tags=("wipe",)),
    C("Reforge the Soul", "Sorcery", {"gen": 3, "R": 2}, priority=6, script="wheel",
      miracle={"gen": 1, "R": 1}),
    C("Ultima", "Sorcery", {"gen": 3, "W": 2}, priority=5, threat=6.0, tags=("wipe",)),
    C("Farewell", "Sorcery", {"gen": 4, "W": 2}, priority=4, tags=("wipe",)),
    C("Approach of the Second Sun", "Sorcery", {"gen": 6, "W": 1}, priority=5,
      threat=8.0, script="approach"),
    C("Emeria's Call", "Sorcery", {"gen": 4, "W": 3}, priority=5, tags=("mdfc",),
      tokens=(2, 4, 4, "Angel"), land_face=("W", True)),
    # Discover 10, not a flat 5 Treasures. See lorehold.discover and §0f.
    C("Hit the Mother Lode", "Sorcery", {"gen": 4, "R": 3}, priority=4,
      script="mother_lode"),
    C("Improvisation Capstone", "Sorcery", {"gen": 5, "R": 2}, priority=6, threat=7.0,
      script="capstone"),
    C("Restoration Seminar", "Sorcery", {"gen": 5, "W": 2}, priority=5, threat=7.5,
      script="seminar"),
    C("Volcanic Vision", "Sorcery", {"gen": 5, "R": 2}, priority=4, threat=6.5,
      script="volcanic_vision"),
    C("Ondu Inversion", "Sorcery", {"gen": 6, "W": 2}, priority=3, tags=("wipe", "mdfc",),
      land_face=("W", True)),
    C("Call Forth the Tempest", "Sorcery", {"gen": 5, "R": 3}, priority=5, threat=7.0),
    C("Blasphemous Act", "Sorcery", {"gen": 8, "R": 1}, priority=5, tags=("wipe",)),
    C("Soulfire Eruption", "Sorcery", {"gen": 6, "R": 3}, priority=6, threat=8.0,
      script="soulfire"),
    # Exile seven and add TEN MANA of one colour, not draw 4. The mana is
    # the card in a list holding Rise of the Eldrazi. See lorehold.apex_of_power.
    C("Apex of Power", "Sorcery", {"gen": 7, "R": 3}, priority=5, threat=8.5,
      script="apex"),
    C("Storm Herd", "Sorcery", {"gen": 8, "W": 2}, priority=7, threat=8.5,
      script="storm_herd"),
    # {9}{C}{C}{C} — three TRUE colourless pips. A Boros deck pays those only
    # from Geier Reach, Mikokoro, Reliquary Tower, Slayers' Stronghold,
    # Sunhome and Battlefield Forge, so this strands far more than {10}{R}{R}.
    C("Rise of the Eldrazi", "Sorcery", {"gen": 9, "C": 3}, priority=7, threat=9.0,
      script="extra_turn"),
]

# ---------------------------------------------------------------------------
# Lands (34)
# ---------------------------------------------------------------------------
LANDS = (
    [L("Mountain", "R") for _ in range(6)] +
    [L("Plains", "W") for _ in range(6)] +
    [
        L("Command Tower", "RW"),
        L("Sacred Foundry", "RW"),
        L("Battlefield Forge", "RWC"),
        L("Clifftop Retreat", "RW"),
        L("Needleverge Pathway", "RW"),
        L("Rugged Prairie", "RWC"),
        L("Sundown Pass", "RW"),
        L("Spectator Seating", "RW"),
        L("Cavern of Souls", "RWC"),
        L("Plaza of Heroes", "RWC"),
        L("Sunbaked Canyon", "RW"),
        L("Arid Mesa", "RW"),
        L("Prismatic Vista", "RW"),
        L("Fabled Passage", "RW", tapped=True),
        L("Boros Garrison", "RW", tapped=True, tags=("bounce",)),
        L("Elegant Parlor", "RW", tapped=True),
        L("Temple of Triumph", "RW", tapped=True),
        L("Geier Reach Sanitarium", "C"),
        L("Mikokoro, Center of the Sea", "C"),
        L("Reliquary Tower", "C"),
        L("Slayers' Stronghold", "C"),
        L("Sunhome, Fortress of the Legion", "C"),
    ]
)


def build():
    deck = ARTIFACTS + CREATURES + ENCHANTMENTS + INSTANTS + SORCERIES + LANDS
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    return deck, COMMANDER


# ---------------------------------------------------------------------------
# The candidates
# ---------------------------------------------------------------------------
# Monastery Mentor, The Dawning Archaic, Double Vision and Arcane Bombardment
# are DECK MEMBERS, defined once in the lists above. Each also had a
# module-level constant here, byte-identical today and read by nothing -- the
# §0u shape (one rule, two copies, drifting apart) waiting to happen. Removed
# 2026-09-17 with Witch Enchanter, a candidate nothing measured.

GALVANOTH = C("Galvanoth", "Creature", {"gen": 3, "R": 2}, 3, 3,
              priority=8.5, threat=8.0, script="galvanoth")
# Upkeep: look at the top card; if it is an instant or sorcery, cast it FREE.
# Fires before the draw step, so the miracle window is still live afterwards.

RADIANT_SCROLLWIELDER = C("Radiant Scrollwielder", "Creature",
                          {"gen": 2, "R": 1, "W": 1}, 2, 4,
                          priority=7, threat=7.0, script="scrollwielder")
# Upkeep: exile an instant or sorcery AT RANDOM FROM YOUR GRAVEYARD; you may
# cast it this turn. THE ZONE IS THE GRAVEYARD, not the top of the library --
# this comment said "the top card" until 2026-09-05 and the engine believed it.
# See lorehold.radiant_scrollwielder(). Not free, unlike Galvanoth, and the
# exile happens whether or not you pay.
#
# "Instant and sorcery spells you control have lifelink" is modelled since
# §0z50 (lorehold.scrollwielder_lifelink); every number measured before it is
# a floor for that reason.

GOLDSPAN_DRAGON = C("Goldspan Dragon", "Creature", {"gen": 3, "R": 2}, 4, 4,
                    priority=8, threat=8.5, script="goldspan", haste=True)
# 4/4 flying haste; a Treasure on attack, and YOUR Treasures tap for two mana.

MOLECULE_MAN = C("Molecule Man", "Creature", {"gen": 6}, 5, 5,
                 priority=9.9, threat=9.5)

# ---------------------------------------------------------------------------
# 2026-09-04 candidates
# ---------------------------------------------------------------------------
# {5}{R} enchantment. "Whenever you cast a spell from your hand, reveal the top
# X cards, X = that spell's mana value; you may cast a spell with mana value X
# or less from among them free." Only spells cast FROM HAND trigger it, which
# includes miracles (a miracled card is cast from hand) but excludes Galvanoth,
# Radiant Scrollwielder, The Dawning Archaic, Bombardment and Mastery copies.
SUNBIRDS_INVOCATION = C("Sunbird's Invocation", "Enchantment",
                        {"gen": 5, "R": 1}, priority=9.0, threat=8.5)

# {6}{R} sorcery. "For each land you control, create a Treasure token."
BRASSS_BOUNTY = C("Brass's Bounty", "Sorcery", {"gen": 6, "R": 1},
                  priority=6, threat=6.0, script="brass_bounty")

# {1}{R} enchantment. Escape for everything in the graveyard at full mana cost
# plus exiling three other cards, then it sacrifices itself at the end step.
UNDERWORLD_BREACH = C("Underworld Breach", "Enchantment", {"gen": 1, "R": 1},
                      priority=6, threat=7.0)

# ---------------------------------------------------------------------------
# Notes on the spreadsheet
# ---------------------------------------------------------------------------
# - Sejiri Shelter, Emeria's Call and Ondu Inversion are modal double-faced
#   cards. The sheet counts them as spells, so the deck plays 34 lands but has
#   37 land-capable cards. They are tagged "mdfc" and counted as lands for
#   mulligan purposes only; the engine does not yet play their land halves.
# - Blasphemous Act and The Dawning Archaic both have cost reductions that the
#   engine applies in `reduce_cost`.


# ---------------------------------------------------------------------------
# 2026-09-04, second batch
# ---------------------------------------------------------------------------
# {3}{R}{R} 3/3 flying Dragon. "Whenever you cast an instant or sorcery spell,
# put a +1/+1 counter on this creature. THEN this creature deals damage equal
# to its power to target opponent." Counter first, so the first trigger hits
# for 4. Single target, not each opponent.
CALDERA_PYREMAW = C("Caldera Pyremaw", "Creature", {"gen": 3, "R": 2}, 3, 3,
                    priority=8.5, threat=8.5)

# {6}{W}{W} sorcery. "Count the number of cards in your library. Your life
# total becomes that number." An 8-MV miracle target that sets, not gains.
INVINCIBLE_HYMN = C("Invincible Hymn", "Sorcery", {"gen": 6, "W": 2},
                    priority=5, threat=6.0, script="invincible_hymn")

# {6}{W}{W} sorcery. "Redistribute any number of players' life totals."
REVERSE_THE_SANDS = C("Reverse the Sands", "Sorcery", {"gen": 6, "W": 2},
                      priority=5, threat=6.5, script="reverse_sands")


# Cut in v16 for Double Vision. Kept so the top-setter package can still be
# measured — its ability costs no mana, the card on top IS the cost, but it
# needs a target instant or sorcery on the stack, so it is gated on the
# opponents actually casting one.
HIDDEN_RETREAT = C("Hidden Retreat", "Enchantment", {"gen": 2, "W": 1},
                   priority=8, threat=6.0)

# ---------------------------------------------------------------------------
# 2026-09-16 proposals (§0z26). Oracle text verified against api.scryfall.com
# the same day; see edhmc/pending.py's PROPOSED entries.
# ---------------------------------------------------------------------------
# Mode 1 counts an OPPONENT'S HAND, which this pod does not have (§4), so only
# mode 2 is modelled and the row is a FLOOR -- PARTLY_MODELLED, the same
# classification and the same reason as Borrowed Knowledge (§0z14).
JESKAS_WILL = C("Jeska's Will", "Sorcery", {"gen": 2, "R": 1},
                priority=7.5, threat=0.0, script="jeskas_will")

# "Each instant and sorcery card in your graveyard gains flashback until end of
# turn. The flashback cost is equal to its mana cost." Full price, so it is
# bounded by mana rather than by a card cap -- NOT a free-cast card.
PAST_IN_FLAMES = C("Past in Flames", "Sorcery", {"gen": 3, "R": 1},
                   priority=7.0, threat=0.0, script="past_in_flames")

BATCH_2026_09_16 = (JESKAS_WILL, PAST_IN_FLAMES)

# ---------------------------------------------------------------------------
# REALITY FRACTURE (Scryfall `fra`), 2026-09-21. PREVIEW TEXT -- the set
# releases 2026-10-02, so this can still change before release.
# ---------------------------------------------------------------------------

# "{1}{R} 2/1. Haste. When this creature enters, target instant or sorcery card
# in your graveyard gains flashback until end of turn. The flashback cost is
# equal to its mana cost."
#
# Past in Flames for ONE card, on a two-mana hasty body. The same function
# implements both (`past_in_flames(cap=1)`), so it inherits the honest reading:
# flashback costs FULL PRICE, nothing is cheated, and with an empty graveyard
# it does nothing.
STINGCASTER_MAGE = C("Stingcaster Mage", "Creature", {"gen": 1, "R": 1}, 2, 1,
                     priority=7.5, threat=4.0, haste=True)

FRA_CANDIDATES = (STINGCASTER_MAGE,)

# ---------------------------------------------------------------------------
# MYSTERY BOOSTER COMMANDER EDITION (Scryfall `mbc`), text fetched 2026-09-29.
# The set releases 2026-11-09 and its new cards read `not_legal` in Commander
# on Scryfall; the owner's table plays them (2026-09-29). §0z74.
# ---------------------------------------------------------------------------

# CHIEF MAGISTRATE OF MERCADIA  {4}{R}{W}  3/3  Legendary Creature - Human Noble
#   "When Chief Magistrate of Mercadia enters, you become the monarch.
#    At the beginning of your upkeep, create a 2/1 red Goblin creature token
#    with haste. Then if you're the monarch, for each creature token you
#    control, create a token that's a copy of it."
#
# The monarch is §0z39's machinery, shared by six engines. The copy clause
# DOUBLES the token board every upkeep the crown is held, which is the card;
# `lorehold.magistrate_upkeep` and its `magistrate_token_cap` knob.
CHIEF_MAGISTRATE_OF_MERCADIA = C("Chief Magistrate of Mercadia", "Creature",
                                 {"gen": 4, "R": 1, "W": 1}, 3, 3,
                                 priority=6.5, threat=7.5)

MBC_CANDIDATES = (CHIEF_MAGISTRATE_OF_MERCADIA,)


# LAND CANDIDATES, 2026-10-06 (§0z113). Oracle text from api.scryfall.com,
# recorded verbatim on each Proposal in edhmc/pending.py. Measured in place of
# the basic they would replace (diagnostics/run_land_candidates.py).
# "{T}: Add {C}{C}. This land deals 2 damage to you."
ANCIENT_TOMB = L("Ancient Tomb", "C")
# "{T}: Add {C}. {T}, Sacrifice this land: Put your commander into your hand
# from the command zone." -- `lorehold.command_beacon`, by name.
COMMAND_BEACON = L("Command Beacon", "C")
LAND_CANDIDATES = (ANCIENT_TOMB, COMMAND_BEACON)

# ---------------------------------------------------------------------------
# 2026-10-09, the owner's proposal. Oracle text from api.scryfall.com the same
# day, verbatim on the Proposal in edhmc/pending.py.
# ---------------------------------------------------------------------------
# {3}{R}{R} sorcery. "Each opponent secretly chooses silence or snitch ... If
# each opponent chose silence, 4 damage to each of them. If each chose snitch,
# 8 damage to each of them. Otherwise, 12 damage to each opponent who chose
# silence. Flashback {5}{R}{R}." The choice is the knob `dilemma_choice`
# (lorehold.prisoners_dilemma); the flashback cost comes from Scryfall
# through `_evasion.FLASHBACK`, not from here.
PRISONERS_DILEMMA = next(c for c in ARTIFACTS if c.name == "Prisoner's Dilemma")
# The card it replaced, CUT 2026-12-20 when this swap was committed
# (§0z338, the owner); kept so its text and its tests stay.
RUBY_MEDALLION = C("Ruby Medallion", "Artifact", {"gen": 2}, priority=9, tags=("ramp",), threat=6.0)

BATCH_2026_10_09 = (PRISONERS_DILEMMA,)

# ---------------------------------------------------------------------------
# 2026-10-09, the owner's second batch: high-mana-value Boros instants and
# sorceries that Lorehold's miracle {2} makes cheap. Oracle text from
# api.scryfall.com the same day, verbatim on each Proposal in edhmc/pending.py.
# ---------------------------------------------------------------------------
# {8}{R}{R} sorcery. "This spell costs {1} less to cast for each instant and
# sorcery card in your graveyard. For each opponent, create two 3/3 blue and
# red Elemental creature tokens with flying that attack that opponent this
# turn if able. They gain haste until end of turn." The reduction applies to
# the miracle {2} too (601.2f) -- `lorehold.self_reduction`.
# COMMITTED in v17 (2026-10-10): the list holds the card, and this name is
# THAT object, not a second definition of it (§0u).
FURYGALE_FLOCKING = next(c for c in CREATURES if c.name == "Furygale Flocking")
# {8}{R} instant. "Searing Wind deals 10 damage to any target."
SEARING_WIND = C("Searing Wind", "Instant", {"gen": 8, "R": 1},
                 priority=5, script="searing_wind")
# {7}{R} instant. "Explosive Welcome deals 5 damage to any target and 3 damage
# to any other target. Add {R}{R}{R}."
EXPLOSIVE_WELCOME = C("Explosive Welcome", "Instant", {"gen": 7, "R": 1},
                      priority=5, script="explosive_welcome")
# {5}{W}{W} instant. "Create four 2/2 white Knight creature tokens with
# vigilance. Spell mastery -- If there are two or more instant and/or sorcery
# cards in your graveyard, creatures you control gain indestructible until end
# of turn."
GIDEONS_PHALANX = C("Gideon's Phalanx", "Instant", {"gen": 5, "W": 2},
                    priority=5, script="phalanx")
# {4}{R}{R} instant. "Sneak {2}{R} ... Each player may discard their hand and
# draw seven cards." Reforge the Soul's wheel, at instant speed and without
# its own miracle cost.
RAPHAELS_TECHNIQUE = C("Raphael's Technique", "Instant", {"gen": 4, "R": 2},
                       priority=6, script="wheel")
# COMMITTED 2026-12-23, in the instant block: THAT object. Its cut is kept.
IMMOLATING_GYRE = next(c for c in INSTANTS if c.name == "Immolating Gyre")
BOROS_CHARM = C("Boros Charm", "Instant", {"R": 1, "W": 1}, priority=3,
                pod_damage=4.0)
# {5}{W}{W} sorcery. "Return target permanent card from your graveyard to the
# battlefield. Rebound." Rebound is read from Scryfall (`_evasion.REBOUND`).
# COMMITTED in v17 (2026-10-10), in the artifact block: THAT object.
PROFOUND_JOURNEY = next(c for c in ARTIFACTS if c.name == "Profound Journey")

# THE TWO CUTS, kept as constants so the swaps can be re-measured in reverse
# (rendmaw_v12's SKULLCLAMP precedent). Text as in v16.
VERGE_RANGERS = C("Verge Rangers", "Creature", {"gen": 2, "W": 1}, 3, 3,
                  priority=7, threat=5.0)
LIGHTNING_GREAVES = C("Lightning Greaves", "Artifact", {"gen": 2},
                      priority=6, threat=4.0)

BATCH_2026_10_09_SPELLS = (FURYGALE_FLOCKING, SEARING_WIND, EXPLOSIVE_WELCOME,
                           GIDEONS_PHALANX, RAPHAELS_TECHNIQUE,
                           IMMOLATING_GYRE, PROFOUND_JOURNEY)


# STAR TREK COMMANDER, 2026-10-23 (the owner's set review). Oracle text from
# api.scryfall.com, recorded verbatim on the Proposal in
# edhmc/ledger/lorehold.py.
# {5}{W}{W} sorcery. "Destroy all creatures. Create X 1/1 colorless Borg
# artifact creature tokens, where X is the number of nonartifact creatures
# destroyed this way." Miracle {2} off the commander. The wipe is
# `resolve_own_wipe` (a destroy); the Borgs are `lorehold.join_the_collective`.
JOIN_THE_COLLECTIVE = C("Join the Collective", "Sorcery", {"gen": 5, "W": 2},
                        priority=4, tags=("wipe",), script="join_collective")
STAR_TREK_CANDIDATES = (JOIN_THE_COLLECTIVE,)


# THE OWNER'S PROPOSAL, 2026-12-23. Oracle text from api.scryfall.com, verbatim
# on the Proposal in edhmc/ledger/lorehold.py. {5} artifact. "At the beginning of
# each upkeep, each player exiles the top card of their library. The player who
# exiled the card with the greatest mana value takes an extra turn after this
# one." The rule and the turns are `edhmc/timesifter.py`.
TIMESIFTER = C("Timesifter", "Artifact", {"gen": 5}, priority=8, threat=6.5)


# THE CARD SCREEN'S LEADERS, 2026-12-26 (§0z387, §0z388). Oracle text from
# api.scryfall.com that day, verbatim on the Proposals in
# edhmc/ledger/lorehold.py. The spells are read by `script` in
# `lorehold.apply_spell_effects`; Increasing Devotion's flashback {7}{W}{W} is
# generated (`_evasion.FLASHBACK`).
# COMMITTED 2026-12-26, in Artist's Talent's position: THAT object.
DANCE_WITH_CALAMITY = next(c for c in ENCHANTMENTS if c.name == 'Dance with Calamity')
# COMMITTED 2026-12-26, in Mother of Runes's position: THAT object.
IMPULSIVITY = next(c for c in CREATURES if c.name == 'Impulsivity')
# COMMITTED 2026-12-26, in Dragon's Rage Channeler's position: THAT object.
INCREASING_DEVOTION = next(c for c in CREATURES if c.name == 'Increasing Devotion')

# ---------------------------------------------------------------------------
# CUT 2026-12-26 (§0z390, the owner), kept as constants for the tests and a way back.
ARTISTS_TALENT = C("Artist's Talent", "Enchantment", {"gen": 1, "R": 1}, priority=9, threat=7.0)
MOTHER_OF_RUNES = C("Mother of Runes", "Creature", {"W": 1}, 1, 1, priority=6, threat=6.0)
DRAGONS_RAGE_CHANNELER = C("Dragon's Rage Channeler", "Creature", {"R": 1}, 1, 1, priority=5, threat=3.5)
SCREEN_CANDIDATES = (DANCE_WITH_CALAMITY, IMPULSIVITY, INCREASING_DEVOTION)


# THE WIDE SEARCH'S LEADER, 2026-12-30 (§0z395, §0z401). Oracle text from
# api.scryfall.com that day, verbatim on the Proposal in edhmc/ledger/lorehold.py.
# COMMITTED 2026-12-31, in Goliath Daydreamer's position: THAT object.
RETURN_TO_THE_LIGHT_REALMS = next(c for c in CREATURES
                                  if c.name == 'Return to the Light Realms')
# CUT 2026-12-31 (§0z401, the owner), kept as a constant for the tests and a way back.
GOLIATH_DAYDREAMER = C("Goliath Daydreamer", "Creature", {"gen": 2, "R": 2}, 4, 4, priority=5, threat=6.0)
LEADS_2026_12_30 = (RETURN_TO_THE_LIGHT_REALMS,)

"""
The owner's Dathon list, draft 5, on the Saga engine (§0z290); at the table
since the owner promoted it on 2026-12-08 (§0z313).

THE OWNER'S LIST, NOT A SIMULATOR DRAFT. `results/dathon_list_draft5.md` is
the list as the owner chose it (§0z288, §0z289): 26 Sagas, 14 Saga and
enchantment engines, 10 ramp, 4 draw, 8 interaction, 37 lands. It is a
DIFFERENT deck from `decks/dathon_v1.py`, which is the simulator's draft
built slot for slot from the green-white draft for the commander comparison
(§0z287) and stays as it is: a `dathon_v2.py` would have shadowed it in
`discover_current_decks()`, and the generators (`tag_flying`, `audit_cards`,
`saga.check_tables`) read only current modules, so v1's own Sagas would
have lost their generated chapters. Hence its own registry name.

    Dathon, His Heart Open            {G}{U}{R}     3/3
      Whenever you cast an enchantment spell, draw a card. If it's a Saga
      spell, Dathon deals 2 damage to each opponent. {2}: Choose a counter on
      target enchantment you control. Put another counter of that kind on
      it. Activate only as a sorcery.

A DRAFT (`registry.DRAFT`) until §0z313: out of every review and out of
the pod's CENSUS (`tools.removal_census` reads `POD_DECKS`), so Arcane
Denial, Swan Song and Cyclonic Rift, which no deck at the table ran, were
HELD and never cast (`saga.CENSUS_BLIND`). PROMOTED by the owner on
2026-12-08: the census reads this list, all three are cast (Swan Song's
"enchantment, instant, or sorcery" is its own counter kind), and every
deck's pod moved with the census. Like azusa, it has no .xlsx: this module
is the system of record.

Every card's cost, card types and power/toughness were generated from
Scryfall's data (2026-12-02), not typed. FLYING, INDESTRUCTIBLE, the land
rules and the Saga chapters come from `decks/_evasion.py`
(`tools.tag_flying`). Priorities are each card's from the deck that
already ran it (saga_v1, dathon_v1, trostani, tivit, azusa, rendmaw,
lorehold), and a FIRST GUESS for the 31 cards no deck ran: priority is the
greedy casting order, not a measurement. Threat, how badly the pod wants a
permanent dead, is on the other lists' scale since §0z358: a Saga is the line
through their scores less 1, because it leaves by itself, and an engine is what
its role scores there (`tests/test_threat_scale.py`).
"""

from edhmc.decks.saga_v1 import C, L

IDENTITY = "GUR"

DATHON = C("Dathon, His Heart Open", "Creature", {"G": 1, "U": 1, "R": 1},
           3, 3, priority=10, threat=8.0)
COMMANDER = DATHON

# ---------------------------------------------------------------------------
# Sagas (25), and in Year of Hell's position Thought Vessel (§0z312). Creature
# Sagas ("Summon: ...") are Enchantment Creatures.
# ---------------------------------------------------------------------------

SAGAS = [
    C("Fable of the Mirror-Breaker", "Enchantment", {"gen": 2, "R": 1},
      priority=5, threat=5.0),
    C("Summon: Fenrir", "Creature/Enchantment", {"gen": 2, "G": 1}, 3, 2,
      priority=9, threat=5.0),
    C("Summon: Titan", "Creature/Enchantment", {"gen": 3, "G": 2}, 7, 7,
      priority=8, threat=6.0),
    C("There and Back Again", "Enchantment", {"gen": 3, "R": 2}, priority=3,
      threat=6.0),
    C("The Legend of Kyoshi", "Enchantment", {"gen": 4, "G": 2}, priority=5,
      threat=6.5),
    C("The Mending of Dominaria", "Enchantment", {"gen": 3, "G": 2},
      priority=5, threat=6.0),
    C("The Legend of Roku", "Enchantment", {"gen": 2, "R": 2}, priority=6,
      threat=5.5),
    C("City of Death", "Enchantment", {"gen": 2, "G": 1}, priority=6,
      threat=5.0),
    C("Maximum Carnage", "Enchantment", {"gen": 4, "R": 1}, priority=7,
      threat=6.0),
    C("Song of Freyalise", "Enchantment", {"gen": 1, "G": 1}, priority=6,
      threat=4.5),
    C("Azusa's Many Journeys", "Enchantment", {"gen": 1, "G": 1}, priority=6,
      threat=4.5),
    C("The Bath Song", "Enchantment", {"gen": 3, "U": 1}, priority=4,
      threat=5.5),
    C("Kiora Bests the Sea God", "Enchantment", {"gen": 5, "U": 2},
      priority=2, threat=7.0),
    C("Summon: Kujata", "Creature/Enchantment", {"gen": 5, "R": 1}, 7, 5,
      priority=5, threat=7.0, haste=True),
    C("The Legend of Kuruk", "Enchantment", {"gen": 2, "U": 2}, priority=6,
      threat=5.5),
    C("Jugan Defends the Temple", "Enchantment", {"gen": 2, "G": 1},
      priority=6, threat=5.0),
    C("The First Iroan Games", "Enchantment", {"gen": 2, "G": 1}, priority=4,
      threat=5.0),
    C("Boseiju Reaches Skyward", "Enchantment", {"gen": 3, "G": 1},
      priority=8, threat=5.5),
    C("The Misty Mountains Cold", "Enchantment", {"gen": 2, "R": 1},
      priority=6, threat=5.0),
    C("Song of Eärendil", "Enchantment", {"gen": 3, "G": 1, "U": 1},
      priority=6, threat=6.0),
    C("Summon: Bahamut", "Creature/Enchantment", {"gen": 9}, 9, 9, priority=6,
      threat=9.0),
    C("The Wrath of Khan", "Enchantment", {"gen": 2, "R": 1}, priority=8,
      threat=5.0),
    # §0z312: the owner's swap, in Year of Hell's position. "You have no
    # maximum hand size. {T}: Add {C}." (§0z304's candidate)
    C("Thought Vessel", "Artifact", {"gen": 2}, priority=9, mana=(1, "C")),
    C("All Good Things...", "Enchantment", {"gen": 3, "G": 1, "U": 1},
      priority=3, threat=6.0),
    C("Summon: Valefor", "Creature/Enchantment", {"gen": 4, "U": 1}, 5, 4,
      priority=5, threat=6.0),
    C("The Aesir Escape Valhalla", "Enchantment", {"gen": 2, "G": 1},
      priority=6, threat=5.0),
]

# ---------------------------------------------------------------------------
# Saga and enchantment engines (14).
# ---------------------------------------------------------------------------

ENGINES = [
    C("Sanctum Weaver", "Creature/Enchantment", {"gen": 1, "G": 1}, 0, 2,
      priority=8.5, threat=5.5),
    C("Eidolon of Blossoms", "Creature/Enchantment", {"gen": 2, "G": 2}, 2, 2,
      priority=6, threat=6.0),
    # In Enchantress's Presence's position (2026-12-26).
    C("Summon: Fat Chocobo", "Creature/Enchantment",
      {"gen": 4, "G": 1}, 4, 4, priority=7, threat=5.0),
    C("Setessan Champion", "Creature", {"gen": 2, "G": 1}, 1, 3, priority=6,
      threat=6.0),
    C("Destiny Spinner", "Creature/Enchantment", {"gen": 1, "G": 1}, 2, 3,
      priority=7.5, threat=4.5),
    # §0z302: the owner's swaps, in the cuts' positions. "You may play an
    # additional land on each of your turns." (Argothian Enchantress's)
    C("Exploration", "Enchantment", {"G": 1}, priority=9, threat=5.0),
    # {U}{R}, Enchantment -- Saga (§0z299). (Verduran Enchantress's)
    C("Heaven Sent", "Enchantment", {"U": 1, "R": 1}, priority=7, threat=4.5),
    C("Herald of the Pantheon", "Creature", {"gen": 1, "G": 1}, 2, 2,
      priority=8.5, threat=5.0),
    C("Weaver of Harmony", "Creature/Enchantment", {"gen": 1, "G": 1}, 2, 2,
      priority=7.5, threat=4.5),
    C("Wildsear, Scouring Maw", "Creature", {"gen": 3, "R": 1, "G": 1}, 6, 6,
      priority=7, threat=6.0),
    C("Power Conduit", "Artifact", {"gen": 2}, priority=4, threat=5.0),
    # In Pia, Aether Ascetic's position (2026-12-26).
    C("The Hunger Tide Rises", "Enchantment",
      {"gen": 2, "G": 1}, priority=8, threat=5.0),
    # §0z320: the owner's swap, in O'aka, Traveling Merchant's position.
    # "Flying. Noncreature spells you cast cost {1} less to cast." (§0z319)
    C("Geist of Saint Thalia", "Creature", {"gen": 1, "U": 1}, 1, 2,
      priority=10.5, threat=5.0),
    # In Rydia, Summoner of Mist's position (2026-12-26).
    C("Flux Channeler", "Creature", {"gen": 2, "U": 1}, 2, 2,
      priority=8.5, threat=5.0),
]

# ---------------------------------------------------------------------------
# Ramp (10). The three land Auras' mana is `SagaGame.available_mana`'s.
# ---------------------------------------------------------------------------

RAMP = [
    C("Sol Ring", "Artifact", {"gen": 1}, priority=10, threat=4.0,
      mana=(2, "C")),
    # "{T}: Add one mana of any color in your commander's color identity."
    C("Arcane Signet", "Artifact", {"gen": 2}, priority=9, mana=(1, IDENTITY)),
    # "{T}: Add one mana of any color."
    C("Birds of Paradise", "Creature", {"G": 1}, 0, 1, priority=9,
      mana=(1, "WUBRG")),
    C("Wild Growth", "Enchantment", {"G": 1}, priority=9),
    C("Cultivate", "Sorcery", {"gen": 2, "G": 1}, priority=8.5),
    C("Farseek", "Sorcery", {"gen": 1, "G": 1}, priority=9),
    C("Nature's Lore", "Sorcery", {"gen": 1, "G": 1}, priority=9),
    C("Three Visits", "Sorcery", {"gen": 1, "G": 1}, priority=11),
    C("Utopia Sprawl", "Enchantment", {"G": 1}, priority=9),
    C("Fertile Ground", "Enchantment", {"gen": 1, "G": 1}, priority=6.5),
]

# ---------------------------------------------------------------------------
# Card draw (2); in Mystic Remora's position Llanowar Elves (§0z296), and in
# Sylvan Library's Cloud Key (§0z312).
# ---------------------------------------------------------------------------

DRAW = [
    C("Rhystic Study", "Enchantment", {"gen": 2, "U": 1}, priority=7.5,
      threat=8.5),
    # §0z312: the owner's swap, in Sylvan Library's position. "As this
    # artifact enters, choose artifact, creature, enchantment, instant, or
    # sorcery. Spells you cast of the chosen type cost {1} less to cast."
    C("Cloud Key", "Artifact", {"gen": 3}, priority=10, threat=4.5),
    C("Eternal Witness", "Creature", {"gen": 1, "G": 2}, 2, 1, priority=4,
      threat=4.5),
    # §0z296: Mystic Remora's slot, at the owner's word ("I would recommend
    # removing Mystic Remora and bringing in some type of ramp"). "{T}: Add
    # {G}." The head-to-head's pick of four ramp cards.
    C("Llanowar Elves", "Creature", {"G": 1}, 1, 1, priority=9,
      mana=(1, "G")),
]

# ---------------------------------------------------------------------------
# Interaction and protection (8). Each through the pod's machinery, read
# from the census by name (the module docstring says which are held).
# ---------------------------------------------------------------------------

INTERACTION = [
    C("Counterspell", "Instant", {"U": 2}, priority=2),
    C("Arcane Denial", "Instant", {"gen": 1, "U": 1}, priority=2),
    C("Swan Song", "Instant", {"U": 1}, priority=0.1),
    C("Beast Within", "Instant", {"gen": 2, "G": 1}, priority=1),
    C("Chaos Warp", "Instant", {"gen": 2, "R": 1}, priority=4),
    C("Cyclonic Rift", "Instant", {"gen": 1, "U": 1}, priority=4),
    C("Heroic Intervention", "Instant", {"gen": 1, "G": 1}, priority=2),
    C("Blasphemous Act", "Sorcery", {"gen": 8, "R": 1}, priority=2,
      tags=("wipe",)),
]

# ---------------------------------------------------------------------------
# Lands (37). Entry rules (shock, check, slow, the "two or more opponents"
# lands, Triome) and the fetchlands' searches are NOT tagged here:
# `engine.land_enters_tapped` and `engine.after_land_enters` read them from
# the generated LAND_RULES. A fetchland's `produces` is what it can find in
# this list (it is a search, not a mana source: `engine.fetch_waits`), so
# the land drop's colour choice sees it. Exotic Orchard makes "any color
# that a land an opponent controls could produce": in play it reads the pod's
# lands (`engine.their_colours`, §0z403); what is written here is what the
# land drop's choice and the opening hand expect of it.
# ---------------------------------------------------------------------------

LANDS = [
    L("Command Tower", IDENTITY),
    L("Reliquary Tower", "C"),
    L("Karn's Bastion", "C"),
    L("Boseiju, Who Endures", "G"),
    L("Otawara, Soaring City", "U"),
    # §0z322: each fetch's colours are what it can FIND in this list, which
    # for every one is green, blue and red -- Ketria Triome is a Forest
    # Island Mountain, and each finds a shock or a basic of a third colour.
    # They were typed as the fetch's own two land types' colours, or one
    # (Polluted Delta "U"), so `play_land`'s colour ranking undervalued them
    # as fixers. `check_fetch_colours` (in `build`) recomputes it.
    L("Misty Rainforest", IDENTITY),    # Forest or Island
    L("Wooded Foothills", IDENTITY),    # Mountain or Forest
    L("Scalding Tarn", IDENTITY),       # Island or Mountain
    L("Fabled Passage", IDENTITY),      # a basic land
    L("Polluted Delta", IDENTITY),      # Island or Swamp
    L("Flooded Strand", IDENTITY),      # Plains or Island
    L("Bloodstained Mire", IDENTITY),   # Swamp or Mountain
    L("Windswept Heath", IDENTITY),     # Forest or Plains
    L("Verdant Catacombs", IDENTITY),   # Swamp or Forest
    L("Arid Mesa", IDENTITY),           # Mountain or Plains
    L("Prismatic Vista", IDENTITY),     # a basic land
    L("Breeding Pool", "GU"),
    L("Steam Vents", "UR"),
    L("Stomping Ground", "RG"),
    L("Sulfur Falls", "UR"),
    L("Hinterland Harbor", "GU"),
    L("Rootbound Crag", "RG"),
    L("Training Center", "UR"),
    L("Rejuvenating Springs", "GU"),
    L("Spire Garden", "RG"),
    L("Exotic Orchard", IDENTITY),
    L("Ketria Triome", IDENTITY, tapped=True),
]
BASICS = ([L("Forest", "G") for _ in range(6)]
          + [L("Island", "U") for _ in range(2)]
          + [L("Mountain", "R") for _ in range(2)])


# ---------------------------------------------------------------------------
# CANDIDATES (§0z296): ramp for Mystic Remora's slot, the owner, 2026-12-03:
# "I would recommend removing Mystic Remora and bringing in some type of
# ramp." Module constants, not in the list: the generators read them, and
# the ledger's CATALOG names them. Costs and types from Scryfall. Llanowar
# Elves won the head-to-head and is in the list (DRAW, Remora's position).
# MYSTIC_REMORA is the cut, kept so its rule's test and the head-to-head's
# reference arm still have the card.
# ---------------------------------------------------------------------------

MYSTIC_REMORA = C("Mystic Remora", "Enchantment", {"U": 1}, priority=8,
                  threat=3.0)
WOLFWILLOW_HAVEN = C("Wolfwillow Haven", "Enchantment", {"gen": 1, "G": 1},
                     priority=9)
OVERGROWTH = C("Overgrowth", "Enchantment", {"gen": 2, "G": 1}, priority=8.5)
EXPLORATION = next(c for c in ENGINES if c.name == "Exploration")
LLANOWAR_ELVES = next(c for c in DRAW if c.name == "Llanowar Elves")
RAMP_CANDIDATES = (WOLFWILLOW_HAVEN, OVERGROWTH, EXPLORATION, LLANOWAR_ELVES)


# HEAVEN SENT (§0z299), the owner, 2026-12-04: "looks like an excellent card
# for this deck and worth investigating". {U}{R}, Enchantment -- Saga, from
# Scryfall. In the list since §0z302, in Verduran Enchantress's position.
HEAVEN_SENT = next(c for c in ENGINES if c.name == "Heaven Sent")

# THE CUTS (§0z302), the owner, 2026-12-05: "cut my original pick, but its
# for a reason the model can't see. My pod runs a lot of toughness
# reduction effects and board wipes, i believe the enchantment of
# enchantress' presence will perform better". Kept, as Mystic Remora is,
# so their rules' tests and the head-to-heads' reference arms still have
# the cards.
ARGOTHIAN_ENCHANTRESS = C("Argothian Enchantress", "Creature",
                          {"gen": 1, "G": 1}, 0, 1, priority=8.5,
                          threat=5.0)
VERDURAN_ENCHANTRESS = C("Verduran Enchantress", "Creature",
                         {"gen": 1, "G": 2}, 0, 2, priority=8, threat=3.0)


def before_swaps(deck):
    """`deck` with Argothian and Verduran Enchantress back in Exploration's
    and Heaven Sent's positions, and §0z312's cuts back (`before_pair`):
    the list every measurement from §0z296 to §0z301 played, for the
    diagnostics that reproduce them."""
    back = {id(EXPLORATION): ARGOTHIAN_ENCHANTRESS,
            id(HEAVEN_SENT): VERDURAN_ENCHANTRESS}
    return before_pair([back.get(id(c), c) for c in deck])



# CANDIDATES (§0z304), the owner, 2026-12-05: "can you look up Cloud Key
# (choosing enchantment), nesting ground (moving counters from cheap sagas
# onto more expensive sagas), thought vessel, and elixir of immortality (to
# prevent decking) and rank them". Text, cost and legality from Scryfall,
# 2026-12-05 (all four Commander-legal). Cloud Key and Thought Vessel are in
# the list since §0z312, in Sylvan Library's and Year of Hell's positions.
CLOUD_KEY = next(c for c in DRAW if c.name == "Cloud Key")
# "{T}: Add {C}. {1}, {T}: Move a counter from target permanent you control
# onto a second target permanent. Activate only as a sorcery."
NESTING_GROUNDS = L("Nesting Grounds", "C")
# "You have no maximum hand size. {T}: Add {C}."
THOUGHT_VESSEL = next(c for c in SAGAS if c.name == "Thought Vessel")
# "{2}, {T}: You gain 5 life. Shuffle this artifact and your graveyard into
# their owner's library."
ELIXIR_OF_IMMORTALITY = C("Elixir of Immortality", "Artifact", {"gen": 1},
                          priority=6, threat=4.0)
FOUR_CANDIDATES = (CLOUD_KEY, NESTING_GROUNDS, THOUGHT_VESSEL,
                   ELIXIR_OF_IMMORTALITY)

# THE CUTS (§0z312), the owner, 2026-12-08: "commit the Cloud Key for
# Sylvan, Vessel for Year of Hell pair". Kept, as the cuts before them are,
# so their rules' tests and the head-to-heads' reference arms still have
# the cards.
SYLVAN_LIBRARY = C("Sylvan Library", "Enchantment", {"gen": 1, "G": 1},
                   priority=7, threat=5.5)
YEAR_OF_HELL = C("Year of Hell", "Enchantment", {"gen": 1, "U": 1, "R": 1},
                 priority=6)


def before_pair(deck):
    """`deck` with Sylvan Library and Year of Hell back in Cloud Key's and
    Thought Vessel's positions, and §0z320's cut back (`before_geist`): the
    list every measurement up to §0z311 played, for the diagnostics that
    reproduce them."""
    back = {id(CLOUD_KEY): SYLVAN_LIBRARY, id(THOUGHT_VESSEL): YEAR_OF_HELL}
    return [back.get(id(c), c) for c in before_geist(deck)]

def with_remora(deck):
    """`deck` with Mystic Remora back in Llanowar Elves's position: the list
    every measurement before §0z296 played (§0z290-§0z295), for the
    diagnostics that reproduce them."""
    return [MYSTIC_REMORA if c is LLANOWAR_ELVES else c for c in deck]


def build():
    """(the 99, Dathon), in draft 5's order."""
    deck = SAGAS + ENGINES + RAMP + DRAW + INTERACTION + LANDS + BASICS
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    assert len({id(c) for c in deck}) == 99, "an aliased card (§0z112)"
    names = [c.name for c in deck if c.name not in ("Forest", "Island",
                                                     "Mountain")]
    assert len(names) == len(set(names)), "not singleton"
    # Colour identity from the cost and a land's colours (Birds' "any color"
    # is a mana ability, not identity). BLIND TO a mana symbol in rules
    # text (§0z15); `audit_cards` reads Scryfall's colour identity.
    off = sorted(c.name for c in deck
                 if (set(c.cost) - {"gen"} if not c.is_land
                     else set(c.produces) - {"C"}) - set(IDENTITY))
    assert not off, f"outside Dathon's identity: {off}"
    check_fetch_colours(deck)
    return deck, COMMANDER


def check_fetch_colours(deck):
    """Each fetchland's `produces` is the colours of the lands it can find
    in `deck` (§0z322): the module's own rule, typed once and checked here,
    since a typed colour set is a claim (§0q). From the generated land
    rules and types, so a land added that a fetch can reach moves it."""
    from edhmc.decks._evasion import LAND_RULES, LAND_TYPES
    basics = {"Forest", "Island", "Mountain", "Plains", "Swamp"}
    bad = []
    for c in deck:
        rule = LAND_RULES.get(c.name, {}).get("fetch")
        if not c.is_land or not rule:
            continue
        types = set(rule[1])
        found = [x for x in deck if x.is_land and x is not c and (
            set(LAND_TYPES.get(x.name, ())) & types if types
            else x.name in basics)]
        want = frozenset().union(*[x.produces for x in found]) - {"C"}
        if found and frozenset(c.produces) != want:
            bad.append(f"{c.name}: {''.join(sorted(c.produces))}, finds "
                       f"{''.join(sorted(want))}")
    assert not bad, "a fetchland's colours are not what it finds: " + \
        "; ".join(bad)


# ---------------------------------------------------------------------------
# CANDIDATES (§0z319), the owner, 2026-12-09: "re-scan EDHREC ... the cards
# on the site that are specifically related to Dathon data pools/existing
# decks. Any cards you find there would be great to evaluate."
# `diagnostics/run_edhrec_dathon_decks.py` read every Dathon deck on EDHREC
# (1,172) in full; these are the most-played cards not in the list that the
# engine can see, batch 1. Costs, types and power/toughness from Scryfall,
# 2026-12-09 (every one Commander-legal); flying, the land rules and the
# Saga chapters are generated (`tools.tag_flying`). Priority is a FIRST
# GUESS beside the list's cards of the same job, not a measurement.
# ---------------------------------------------------------------------------

# "Flying. Noncreature spells you cast cost {1} less to cast." In the list
# since §0z320, in O'aka's position.
GEIST_OF_SAINT_THALIA = next(c for c in ENGINES
                             if c.name == "Geist of Saint Thalia")
# "Reach. Noncreature spells you cast cost {1} less to cast. Whenever you
# cast a noncreature spell, Longshot deals 2 damage to each opponent."
# Priority and threat are lorehold's (`lorehold_v17`), the deck that ran it
# first: one card, one reading (§0z319 measured it at 7.5 / 6.0 first).
LONGSHOT = C("Longshot, Rebel Bowman", "Creature", {"gen": 3, "R": 1}, 3, 3,
             priority=8, threat=7.5)
# "You may play an additional land on each of your turns. Lands you control
# are every basic land type in addition to their other types."
# Priority and threat are rendmaw's (`rendmaw_v12`), as Longshot's are
# lorehold's (§0z319 measured it at 8.5 / 3.0 first).
DRYAD_OF_THE_ILYSIAN_GROVE = C("Dryad of the Ilysian Grove",
                               "Creature/Enchantment", {"gen": 2, "G": 1},
                               2, 4, priority=9, threat=5.5)
# "Flash. Eerie -- Whenever an enchantment you control enters and whenever
# you fully unlock a Room, draw a card."
ENTITY_TRACKER = C("Entity Tracker", "Creature", {"gen": 2, "U": 1}, 2, 3,
                   priority=8, threat=4.0)
# "Constellation -- Whenever an enchantment you control enters, you may put
# a land card from your hand onto the battlefield tapped. If you control six
# or more enchantments, instead you may put a creature or land card from
# your hand onto the battlefield tapped."
COMPOSER_OF_SPRING = C("Composer of Spring", "Creature", {"gen": 1, "G": 1},
                       1, 3, priority=8.5, threat=3.0)
# "Activated abilities of creatures you control cost {2} less to activate.
# This effect can't reduce the mana in that cost to less than one mana."
TRAINING_GROUNDS = C("Training Grounds", "Enchantment", {"U": 1},
                     priority=8, threat=4.0)
# Sagas the engine already models (their chapters in `saga.CHAPTERS`, from
# the drafts saga_v1 and dathon_v1); the same cost and priority as there.
ROAR_OF_ENDLESS_SONG = C("Roar of Endless Song", "Enchantment",
                         {"gen": 2, "G": 1, "U": 1, "R": 1}, priority=6,
                         threat=6.0)
SUMMON_MAGUS_SISTERS = C("Summon: Magus Sisters", "Creature/Enchantment",
                         {"gen": 4, "G": 1}, 5, 5, priority=6, haste=True)
THE_WEATHERSEED_TREATY = C("The Weatherseed Treaty", "Enchantment",
                           {"gen": 2, "G": 1}, priority=6, threat=5.0)
BURN_BURN_TREE_AND_FERN = C("Burn, Burn, Tree and Fern", "Enchantment",
                            {"gen": 3, "R": 1}, priority=6, threat=5.5)
EDHREC_SPELLS = (GEIST_OF_SAINT_THALIA, LONGSHOT, DRYAD_OF_THE_ILYSIAN_GROVE,
                 ENTITY_TRACKER, COMPOSER_OF_SPRING, TRAINING_GROUNDS,
                 ROAR_OF_ENDLESS_SONG, SUMMON_MAGUS_SISTERS,
                 THE_WEATHERSEED_TREATY, BURN_BURN_TREE_AND_FERN)

# Lands. Their entry rules and the painlands' damage are generated from the
# oracle text (`LAND_RULES`): the slow lands "enter tapped unless you control
# two or more other lands"; the painlands "{T}: Add {C}. {T}: Add {X} or {Y}.
# This land deals 1 damage to you."
ROCKFALL_VALE = L("Rockfall Vale", "RG")
DREAMROOT_CASCADE = L("Dreamroot Cascade", "GU")
STORMCARVED_COAST = L("Stormcarved Coast", "UR")
YAVIMAYA_COAST = L("Yavimaya Coast", "GUC")
SHIVAN_REEF = L("Shivan Reef", "URC")
KARPLUSAN_FOREST = L("Karplusan Forest", "RGC")
EDHREC_LANDS = (ROCKFALL_VALE, DREAMROOT_CASCADE, STORMCARVED_COAST,
                YAVIMAYA_COAST, SHIVAN_REEF, KARPLUSAN_FOREST)

# Batch 2 (§0z319): the most-played Sagas the engine had no chapters for,
# each chapter in `saga.CHAPTERS` quoting its text. Costs, types and
# power/toughness from Scryfall, 2026-12-09; read ahead and flying generated.
SUMMON_SHIVA = C("Summon: Shiva", "Creature/Enchantment", {"gen": 3, "U": 2},
                 4, 5, priority=5, threat=5.0)
SCROLL_OF_ISILDUR = C("Scroll of Isildur", "Enchantment", {"gen": 2, "U": 1},
                      priority=6, threat=5.0)
THE_ELDER_DRAGON_WAR = C("The Elder Dragon War", "Enchantment",
                         {"gen": 2, "R": 2}, priority=6, threat=5.5)
THE_FLUX = C("The Flux", "Enchantment", {"gen": 2, "R": 2}, priority=6,
             threat=5.5)
SUMMON_GF_IFRIT = C("Summon: G.F. Ifrit", "Creature/Enchantment",
                    {"gen": 2, "R": 1}, 3, 2, priority=6)
SUMMON_ESPER_VALIGARMANDA = C("Summon: Esper Valigarmanda",
                              "Creature/Enchantment", {"gen": 3, "R": 1},
                              3, 3, priority=5, threat=4.0, haste=True)
SUMMON_BRYNHILDR = C("Summon: Brynhildr", "Creature/Enchantment",
                     {"gen": 1, "R": 1}, 2, 1, priority=6)
EDHREC_SAGAS = (SUMMON_SHIVA, SCROLL_OF_ISILDUR, THE_ELDER_DRAGON_WAR,
                THE_FLUX, SUMMON_GF_IFRIT, SUMMON_ESPER_VALIGARMANDA,
                SUMMON_BRYNHILDR)


# THE CUT (§0z320), the owner, 2026-12-12: "commit geist for O'Aka, but keep
# Longshot as planned for now." Kept, as the cuts before it are, so its
# rule's test and the head-to-heads' reference arms still have the card.
OAKA = C("O'aka, Traveling Merchant", "Creature", {"gen": 1, "U": 1}, 1, 2,
         priority=7, threat=3.0)


def before_geist(deck):
    """`deck` with O'aka back in Geist of Saint Thalia's position: the list
    every measurement from §0z312 to §0z319 played, for the diagnostics that
    reproduce them (`--as-of=0z319`)."""
    return [OAKA if c is GEIST_OF_SAINT_THALIA else c for c in deck]


# THE CARD SCREEN'S LEADERS, 2026-12-26 (§0z387, §0z388). Oracle text from
# api.scryfall.com that day, verbatim on the Proposals in
# edhmc/ledger/dathonlist.py. Doubling Season is `SagaGame.season`; the other
# three were implemented for the simulator's drafts (saga_v1, dathon_v1) and
# are defined here at this list's priorities.
DOUBLING_SEASON = C("Doubling Season", "Enchantment", {"gen": 4, "G": 1},
                    priority=8, threat=8.0)
# COMMITTED 2026-12-26, in Enchantress's Presence's position: THAT object.
SUMMON_FAT_CHOCOBO = next(c for c in ENGINES if c.name == 'Summon: Fat Chocobo')
# COMMITTED 2026-12-26, in Pia, Aether Ascetic's position: THAT object.
THE_HUNGER_TIDE_RISES = next(c for c in ENGINES if c.name == 'The Hunger Tide Rises')
# COMMITTED 2026-12-26, in Rydia, Summoner of Mist's position: THAT object.
FLUX_CHANNELER = next(c for c in ENGINES if c.name == 'Flux Channeler')

# ---------------------------------------------------------------------------
# CUT 2026-12-26 (§0z390, the owner), kept as constants for the tests and a way back.
ENCHANTRESSS_PRESENCE = C("Enchantress's Presence", "Enchantment", {"gen": 2, "G": 1},
                          priority=8, threat=6.0)
RYDIA = C("Rydia, Summoner of Mist", "Creature", {"R": 1, "G": 1}, 1, 2,
          priority=7, threat=5.0)
PIA = C("Pia, Aether Ascetic", "Creature", {"gen": 2, "G": 1}, 2, 2,
        priority=7, threat=5.0)
SCREEN_CANDIDATES = (DOUBLING_SEASON, SUMMON_FAT_CHOCOBO,
                     THE_HUNGER_TIDE_RISES, FLUX_CHANNELER)

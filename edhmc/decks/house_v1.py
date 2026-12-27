"""
Mr. House, President and CEO: the owner's draft 1, 37 lands (§0z324,
§0z325), five swaps since (§0z386), on the dice engine (`edhmc/house.py`).

    Mr. House, President and CEO     {R}{W}{B}     0/4
      Whenever you roll a 4 or higher, create a 3/3 colorless Robot artifact
      creature token. If you rolled 6 or higher, instead create that token
      and a Treasure token.
      {4}, {T}: Roll a six-sided die plus an additional six-sided die for
      each mana from Treasures spent to activate this ability.

`results/house_list_draft1.md` is the list and why each card is in it
(EDHREC inclusion on Mr. House's page, every Mardu card that rolls a die).
The owner, 2026-12-15: "37 lands is good, keep holding back the cards you
listed in the .md, and go ahead with the dice engine" -- Pitiless Plunderer
out, a Mountain in (red has 30 of the list's 69 coloured pips).

A DRAFT (`registry.DRAFT`): out of every review and out of the pod's census
(`tools.removal_census` reads `POD_DECKS`), so no other deck's pod moves
with this list. Its removal the census does not read is answered by the
engine itself (`HouseGame.creature_answer`); Swords to Plowshares, Path to
Exile and Chaos Warp are in other decks' lists, so the census reads them
already. Like azusa it has no .xlsx: this
module is the system of record.

Every card's cost, card types and power/toughness were generated from
Scryfall's data (2026-12-15), not typed; each land's colours are Scryfall's
`produced_mana`, a fetchland's what it can find (`check_fetch_colours`).
FLYING, INDESTRUCTIBLE, LEGENDARY and the land rules come from
`decks/_evasion.py` (`tools.tag_flying`). Priority is the greedy casting
order and threat how badly the pod wants a permanent dead: FIRST GUESSES,
not measurements.
"""

import dataclasses

from edhmc.decks.saga_v1 import C, L
from edhmc.decks.dathonlist_v1 import check_fetch_colours

IDENTITY = "BRW"

HOUSE = C("Mr. House, President and CEO", "Artifact/Creature",
          {"R": 1, "W": 1, "B": 1}, 0, 4, priority=10, threat=7.0)
COMMANDER = HOUSE


def X(card):
    """An {X} card: one generic pip of its cost stands for X (`Card.x_pips`,
    the engine's convention; off the stack its mana value is `free_mv`).
    The engine casts it for every land and rock left (`HouseGame.cost_of`)."""
    return dataclasses.replace(card, x_pips=1)


def ARTIFACT_LAND(card):
    """Treasure Vault is an Artifact Land: an artifact entering (Reckless
    Fireweaver) and for metalcraft (Dispatch)."""
    return dataclasses.replace(card, types=frozenset({"Artifact", "Land"}))

# Dice: rollers, re-rollers and roll payoffs (31) -- every roll of 4+ is a 3/3 Robot, 6+ adds a Treasure
DICE = [
    C('Barbarian Class', 'Enchantment', {'R': 1}, priority=11, threat=4.0),
    # In Wyll, Blade of Frontiers's position (2026-12-26).
    C("Adeline, Resplendent Cathar", "Creature", {"gen": 1, "W": 2},
      0, 4, priority=8, threat=7.5),
    C('Vexing Puzzlebox', 'Artifact', {'gen': 3}, priority=10, mana=(1, 'WUBRG')),
    C('Hoarding Ogre', 'Creature', {'gen': 3, 'R': 1}, 3, 3, priority=7),
    C('Contraband Livestock', 'Instant', {'gen': 1, 'W': 1}, priority=5),
    C('Delina, Wild Mage', 'Creature', {'gen': 3, 'R': 1}, 3, 2, priority=6),
    C("Wyll's Reversal", 'Instant', {'gen': 2, 'R': 1}, priority=4),
    C('Wand of Wonder', 'Artifact', {'gen': 3, 'R': 1}, priority=5),
    C('Component Pouch', 'Artifact', {'gen': 3}, priority=9),
    C("Myrkul's Edict", 'Sorcery', {'gen': 1, 'B': 1}, priority=5),
    C('The Deck of Many Things', 'Artifact', {'gen': 5}, priority=5),
    C('Lightfoot Rogue', 'Creature', {'gen': 1, 'B': 1}, 2, 1, priority=5),
    C('Chaos Dragon', 'Creature', {'gen': 1, 'R': 2}, 4, 4, priority=6, haste=True),
    C('Comet, Stellar Pup', 'Planeswalker', {'gen': 2, 'R': 1, 'W': 1}, priority=8),
    C('Brazen Dwarf', 'Creature', {'gen': 1, 'R': 1}, 1, 3, priority=8, threat=4.0),
    C('Maddening Hex', 'Enchantment', {'gen': 1, 'R': 2}, priority=6),
    C('Chaos Channeler', 'Creature', {'gen': 2, 'R': 2}, 4, 3, priority=6),
    C('Iron Mastiff', 'Artifact/Creature', {'gen': 4}, 4, 4, priority=5),
    X(C('Attempted Murder', 'Sorcery', {'gen': 1, 'B': 2}, priority=5)),
    C('Danse Macabre', 'Sorcery', {'gen': 3, 'B': 2}, priority=4),
    C('Celebr-8000', 'Artifact/Creature', {'gen': 5}, 3, 3, priority=5),
    X(C('Clown Car', 'Artifact', {'gen': 1}, 1, 1, priority=3)),
    C('Treasure Chest', 'Artifact', {'gen': 3}, priority=4),
    C('Ancient Copper Dragon', 'Creature', {'gen': 4, 'R': 2}, 6, 5, priority=6, threat=6.0),
    C('Revivify', 'Instant', {'gen': 2, 'W': 1}, priority=4),
    C('Luck Bobblehead', 'Artifact', {'gen': 3}, priority=7, mana=(1, 'WUBRG')),
    C('Six-Sided Die', 'Instant', {'gen': 2, 'B': 1}, priority=5),
    C('Night Shift of the Living Dead', 'Enchantment', {'gen': 3, 'B': 1}, priority=7),
    C('Reckless Endeavor', 'Sorcery', {'gen': 5, 'R': 2}, priority=3),
    C('Ancient Gold Dragon', 'Creature', {'gen': 5, 'W': 2}, 7, 10, priority=7, threat=6.0),
    C("Berserker's Frenzy", 'Instant', {'gen': 2, 'R': 1}, priority=2),
]

# Robots, Treasures and artifact payoffs (16; Pitiless Plunderer cut for the 37th land)
ROBOTS = [
    C('Xorn', 'Creature', {'gen': 2, 'R': 1}, 3, 2, priority=8, threat=4.0),
    C('Jan Jansen, Chaos Crafter', 'Creature', {'R': 1, 'W': 1, 'B': 1}, 3, 3, priority=6, haste=True),
    C('Mirkwood Bats', 'Creature', {'gen': 3, 'B': 1}, 2, 3, priority=7),
    C('Reckless Fireweaver', 'Creature', {'gen': 1, 'R': 1}, 1, 3, priority=7),
    C('Securitron Squadron', 'Artifact/Creature', {'gen': 1, 'W': 1}, 2, 2, priority=6),
    C('Goldspan Dragon', 'Creature', {'gen': 3, 'R': 2}, 4, 4, priority=7, threat=6.0, haste=True),
    C('Professional Face-Breaker', 'Creature', {'gen': 2, 'R': 1}, 2, 3, priority=6),
    C('Mondrak, Glory Dominus', 'Creature', {'gen': 2, 'W': 2}, 4, 4, priority=8, threat=5.0),
    C('Anointed Procession', 'Enchantment', {'gen': 3, 'W': 1}, priority=6, threat=5.0),
    C('Smothering Tithe', 'Enchantment', {'gen': 3, 'W': 1}, priority=10, threat=5.0),
    C('Idol of Oblivion', 'Artifact', {'gen': 2}, priority=6),
    # §0z386: what pays for the tokens coming and going
    C("Nadier's Nightblade", 'Creature', {'gen': 2, 'B': 1}, 1, 3, priority=5),
    C('Weftstalker Ardent', 'Creature', {'gen': 2, 'R': 1}, 2, 3, priority=7),
    C('Marionette Apprentice', 'Creature', {'gen': 1, 'B': 1}, 1, 2, priority=5),
    C('Impact Tremors', 'Enchantment', {'gen': 1, 'R': 1}, priority=7),
    C('Ingenious Artillerist', 'Creature', {'gen': 2, 'R': 1}, 3, 1, priority=7),
]

# Ramp (5)
RAMP = [
    C('Sol Ring', 'Artifact', {'gen': 1}, priority=10, threat=4.0, mana=(2, 'C')),
    C('Arcane Signet', 'Artifact', {'gen': 2}, priority=9, mana=(1, IDENTITY)),
    C('Talisman of Conviction', 'Artifact', {'gen': 2}, priority=9, mana=(1, 'RWC')),
    C('Talisman of Indulgence', 'Artifact', {'gen': 2}, priority=9, mana=(1, 'BRC')),
    C('Talisman of Hierarchy', 'Artifact', {'gen': 2}, priority=9, mana=(1, 'WBC')),
]

# Card draw (3)
DRAW = [
    C('Deadly Dispute', 'Instant', {'gen': 1, 'B': 1}, priority=6),
    C('Black Market Connections', 'Enchantment', {'gen': 2, 'B': 1}, priority=7),
    C('Big Score', 'Instant', {'gen': 3, 'R': 1}, priority=5),
]

# Interaction and protection (7)
INTERACTION = [
    C('Swords to Plowshares', 'Instant', {'W': 1}, priority=5),
    C('Path to Exile', 'Instant', {'W': 1}, priority=5),
    C('Dispatch', 'Instant', {'W': 1}, priority=5),
    C('Chaos Warp', 'Instant', {'gen': 2, 'R': 1}, priority=5),
    C('Ruinous Ultimatum', 'Sorcery', {'R': 2, 'W': 3, 'B': 2}, priority=4, tags=('wipe', 'onesided')),
    C("Teferi's Protection", 'Instant', {'gen': 2, 'W': 1}, priority=4),
    C('Lightning Greaves', 'Artifact', {'gen': 2}, priority=4),
]

LANDS = [
    L('Command Tower', IDENTITY),
    L('Exotic Orchard', IDENTITY),
    L('Nomad Outpost', IDENTITY, tapped=True),
    L('Savai Triome', IDENTITY, tapped=True),
    L('Clifftop Retreat', 'RW'),
    L('Dragonskull Summit', 'BR'),
    L('Isolated Chapel', 'BW'),
    L('Smoldering Marsh', 'BR'),
    L('Godless Shrine', 'BW'),
    L('Sacred Foundry', 'RW'),
    L('Blood Crypt', 'BR'),
    L('Luxury Suite', 'BR'),
    L('Spectator Seating', 'RW'),
    L('Vault of Champions', 'BW'),
    L('Underdark Rift', 'C'),
    ARTIFACT_LAND(L('Treasure Vault', 'C')),
    L('Bloodstained Mire', IDENTITY),
    L('Arid Mesa', IDENTITY),
    L('Marsh Flats', IDENTITY),
    L('Windswept Heath', IDENTITY),
    L('Flooded Strand', IDENTITY),
    L('Polluted Delta', IDENTITY),
    L('Wooded Foothills', IDENTITY),
    L('Scalding Tarn', IDENTITY),
    L('Verdant Catacombs', IDENTITY),
    L('Prismatic Vista', IDENTITY),
]

BASICS = ([L("Plains", "W") for _ in range(4)]
          + [L("Swamp", "B") for _ in range(3)]
          + [L("Mountain", "R") for _ in range(4)])

# The cut for the 37th land (the owner, 2026-12-15), kept so a measurement
# can put it back.
PITILESS_PLUNDERER = C("Pitiless Plunderer", "Creature", {"gen": 3, "B": 1},
                       1, 4, priority=6)

# The five the owner cut on 2026-12-26 (§0z386), kept for a measurement and for
# the token path's tests.
CUT_20261226 = (
    C('Sword of Hours', 'Artifact', {'gen': 2}, priority=4),
    C('Academy Manufactor', 'Artifact/Creature', {'gen': 3}, 1, 3, priority=8, threat=4.0),
    C('Losheel, Clockwork Scholar', 'Creature', {'gen': 2, 'W': 1}, 2, 4, priority=7),
    C('Anguished Unmaking', 'Instant', {'gen': 1, 'W': 1, 'B': 1}, priority=5),
    C('Generous Gift', 'Instant', {'gen': 2, 'W': 1}, priority=5),
)


# THE CARD SCREEN'S LEADER, 2026-12-26 (§0z387, §0z388). Oracle text from
# api.scryfall.com that day, verbatim on the Proposal in edhmc/ledger/house.py.
# Her power is `HouseGame.base_pt`'s; the 0 here is the printed star.
# COMMITTED 2026-12-26, in Wyll, Blade of Frontiers's position: THAT object.
ADELINE = next(c for c in DICE if c.name == 'Adeline, Resplendent Cathar')

# ---------------------------------------------------------------------------
# CUT 2026-12-26 (§0z390, the owner), kept as constants for the tests and a way back.
WYLL = C('Wyll, Blade of Frontiers', 'Creature', {'gen': 1, 'R': 1}, 1, 1, priority=9, threat=4.0)
SCREEN_CANDIDATES = (ADELINE,)


def build():
    """(the 99, Mr. House), in draft 1's order."""
    deck = DICE + ROBOTS + RAMP + DRAW + INTERACTION + LANDS + BASICS
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    assert len({id(c) for c in deck}) == 99, "an aliased card (§0z112)"
    names = [c.name for c in deck if c.name not in ("Plains", "Swamp",
                                                     "Mountain")]
    assert len(names) == len(set(names)), "not singleton"
    off = sorted(c.name for c in deck
                 if (set(c.cost) - {"gen"} if not c.is_land
                     else set(c.produces) - {"C"}) - set(IDENTITY))
    assert not off, f"outside Mr. House's identity: {off}"
    check_fetch_colours(deck)
    return deck, COMMANDER

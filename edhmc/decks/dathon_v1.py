"""
Dathon's Saga deck v1 -- a DRAFT list for choosing a commander (§0z287).

NOT THE OWNER'S LIST. The owner, 2026-12-01: "build a Dathon list so we can
compare him too". `saga_v1` is green-white and not legal under Dathon
(green-blue-red), so this is its own deck on the same engine
(`edhmc/saga.py`), registered as a DRAFT (`registry.DRAFT`): out of every
review and of the pod's census, like `saga`.

    Dathon, His Heart Open            {G}{U}{R}     3/3
      Whenever you cast an enchantment spell, draw a card. If it's a Saga
      spell, Dathon deals 2 damage to each opponent. {2}: Choose a counter on
      target enchantment you control. Put another counter of that kind on
      it. Activate only as a sorcery.

BUILT FROM `saga_v1`, SLOT FOR SLOT. Every card of the green-white draft
that Dathon's identity allows -- the green Sagas, the green payoffs, the
ramp, the Forests, Karn's Bastion -- is the SAME card at the SAME position;
each white card and each white-producing land is replaced IN ITS SLOT
(`SWAPS`, `LAND_SWAPS`). The shuffle is common to every build, so the shared
cards are drawn on the same turns in Dathon's games and Narci's: a
commander comparison against this list is deck against deck, but the
difference is these swaps and the commander, not a different library.

THE REPLACEMENTS, each for a card of a similar job: 19 blue, red and
multicolour Sagas whose chapters this model can see (tokens, Treasures,
cards, counters, damage to each opponent), chosen from Scryfall's
commander-legal Sagas in Dathon's identity; and five payoffs for a deck that
puts lore counters on Sagas -- Inexorable Tide and Flux Channeler
(proliferate on a cast), Thrummingbird (proliferate on combat damage), Ezuri,
Stalker of Spheres (a card whenever you proliferate), Chong and Lily,
Nomads (a lore counter on each Saga when a Bard attacks). Guru Pathik was
the first choice for Ezuri's slot; its {G/U} hybrid cost is not a cost the
deck modules can say.

Costs, card types and P/T were read from Scryfall's data (2026-12-01), not
typed from memory. FLYING, INDESTRUCTIBLE, the land rules and the Saga
chapters come from `decks/_evasion.py` (`tools.tag_flying`). Priorities are
the slot's card's, give or take: a FIRST GUESS, as every deck's were on its
first day.
"""

from edhmc.decks import saga_v1 as GW
from edhmc.decks.saga_v1 import C, L

COMMANDER = GW.DATHON
IDENTITY = "GUR"

# Each white card of saga_v1 -> the card in its slot here.
SWAPS = {
    # Sagas
    "Summon: Knights of Round":
        C("Summon: Kujata", "Creature/Enchantment", {"gen": 5, "R": 1}, 7, 5,
          priority=5, threat=7.0, haste=True),
    "Elspeth Conquers Death":
        C("Burn, Burn, Tree and Fern", "Enchantment", {"gen": 3, "R": 1},
          priority=6),
    "Summon: Ixion":
        C("Kumano Faces Kakkazan", "Enchantment", {"R": 1}, priority=7),
    "Of Herbs and Stewed Rabbit":
        C("Korvold and the Noble Thief", "Enchantment", {"gen": 3, "R": 1},
          priority=6),
    "Summon: Good King Mog XII":
        C("Roar of Endless Song", "Enchantment",
          {"gen": 2, "G": 1, "U": 1, "R": 1}, priority=6),
    "Three Blind Mice":
        C("The Misty Mountains Cold", "Enchantment", {"gen": 2, "R": 1},
          priority=6),
    "Battle for Bretagard":
        C("Arni Slays the Troll", "Enchantment", {"R": 1, "G": 1},
          priority=6),
    "The Restoration of Eiganjo":
        C("Fable of the Mirror-Breaker", "Enchantment", {"gen": 2, "R": 1},
          priority=7),
    "Love Song of Night and Day":
        C("The Bath Song", "Enchantment", {"gen": 3, "U": 1}, priority=6),
    "The Birth of Meletis":
        C("Book of Mazarbul", "Enchantment", {"gen": 2, "R": 1}, priority=6),
    "Battle at the Helvault":
        C("There and Back Again", "Enchantment", {"gen": 3, "R": 2},
          priority=5),
    "Summon: Choco/Mog":
        C("The Apprentice's Folly", "Enchantment",
          {"gen": 2, "U": 1, "R": 1}, priority=6),
    "Tale of Tinúviel":
        C("The First Tyrannic War", "Enchantment",
          {"gen": 2, "G": 1, "U": 1, "R": 1}, priority=5),
    "History of Benalia":
        C("Origin of the Hidden Ones", "Enchantment", {"gen": 3, "R": 1},
          priority=6),
    "The Mountain-king's Return":
        C("Vault 87: Forced Evolution", "Enchantment",
          {"gen": 3, "G": 1, "U": 1}, priority=5),
    "Triumph of Gerrard":
        C("The Legend of Kuruk", "Enchantment", {"gen": 2, "U": 2},
          priority=6),
    "Fall of the Impostor":
        C("Song of Eärendil", "Enchantment", {"gen": 3, "G": 1, "U": 1},
          priority=6),
    "Origin of Spider-Man":
        C("Behold the Unspeakable", "Enchantment", {"gen": 3, "U": 2},
          priority=5),
    "Origin of the Avengers":
        C("Maximum Carnage", "Enchantment", {"gen": 4, "R": 1}, priority=5),
    # Payoffs
    "Satsuki, the Living Lore":
        C("Chong and Lily, Nomads", "Creature", {"gen": 3, "R": 1}, 3, 3,
          priority=8, threat=4.0),
    "Sythis, Harvest's Hand":
        C("Inexorable Tide", "Enchantment", {"gen": 3, "U": 2}, priority=8.5,
          threat=5.0),
    "Mesa Enchantress":
        C("Flux Channeler", "Creature", {"gen": 2, "U": 1}, 2, 2,
          priority=8.5, threat=4.0),
    "Satyr Enchanter":
        C("Ezuri, Stalker of Spheres", "Creature", {"gen": 2, "G": 1, "U": 1},
          3, 3, priority=8, threat=5.0),
    "Grateful Apparition":
        C("Thrummingbird", "Creature", {"gen": 1, "U": 1}, 1, 1, priority=7),
}

# Each white-producing land of saga_v1 -> its slot's land here, by entry
# rule where one exists: a shock for a shock, a check for a check.
LAND_SWAPS = {
    "Temple Garden": L("Breeding Pool", "GU"),
    "Sunpetal Grove": L("Hinterland Harbor", "GU"),
    "Canopy Vista": L("Cinder Glade", "RG"),
    "Scattered Groves": L("Sheltered Thicket", "RG", tapped=True),
    "Blossoming Sands": L("Thornwood Falls", "GU", tapped=True),
    "Selesnya Sanctuary": L("Simic Growth Chamber", "GU", tapped=True,
                            tags=("bounce",)),
    # Hall's {1}{W} ability puts white in its identity.
    "Hall of Heliod's Generosity": L("Ketria Triome", "GUR", tapped=True),
}

# saga_v1's six own-colour slots (Narci's), and its ten Plains: five
# Islands and five Mountains, in that order.
OWN_LANDS = [
    L("Steam Vents", "UR"),
    L("Stomping Ground", "RG"),
    L("Sulfur Falls", "UR"),
    L("Rootbound Crag", "RG"),
    L("Frontier Bivouac", "GUR", tapped=True),
    L("Spirebluff Canal", "UR"),
]
BASIC_SWAPS = ([L("Island", "U") for _ in range(5)]
               + [L("Mountain", "R") for _ in range(5)])


def build():
    """(the 99, Dathon), slot for slot from saga_v1's Narci build."""
    base, _ = GW.build(GW.NARCI)
    own = {c.name for c in GW.own_lands(GW.NARCI)}
    basics = iter(BASIC_SWAPS)
    owns = iter(OWN_LANDS)
    deck = []
    for c in base:
        if c.name in SWAPS:
            deck.append(SWAPS[c.name])
        elif c.name in LAND_SWAPS:
            deck.append(LAND_SWAPS[c.name])
        elif c.name == "Plains":
            deck.append(next(basics))
        elif c.name in own:
            deck.append(next(owns))
        elif c.name == "Arcane Signet":
            deck.append(GW.arcane_signet(COMMANDER))
        elif c.name == "Command Tower":
            deck.append(GW.command_tower(COMMANDER))
        else:
            deck.append(c)
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    assert next(basics, None) is None and next(owns, None) is None
    # Colour identity from the cost and a land's colours. BLIND TO a mana
    # symbol in rules text (§0z15): Hall of Heliod's {1}{W} ability is why it
    # is swapped above, and this check would not have said so.
    off = sorted(c.name for c in deck
                 if (set(c.cost) - {"gen"} if not c.is_land
                     else set(c.produces) - {"C"}) - set(IDENTITY))
    assert not off, f"outside Dathon's identity: {off}"
    return deck, COMMANDER

"""Cards of the pod's whose row the census's grammar gets wrong and no other
card shares (§0z396, queue item 74). Read last, by `pod_deck_census.cards_of`.

    name: (words its oracle text must still hold, the changes)

THE WORDS ARE THE CHECK: `apply` raises when Scryfall's text no longer holds
them, so an entry cannot outlive the card it was written for, and
`tests/test_pod_prices.py` holds every entry to a card of the lists. Changes:
`mv`, `kind`, `data`; `effects`, the whole of them; `drop`, those of these
`when`s, or (when, what); `add`. Anything a rule can say belongs in the
grammar: two cards with one entry's words are a rule.

WHAT AN ENTRY LEAVES OUT IS SAID BESIDE IT. A judgement: a pilot takes the two
cheaper modes of Black Market Connections, and Austere Command's two for
creatures.
"""
from tools.pod_permanent_census import front


def _if(*conds):
    return lambda *effects: ("if", conds, effects)


def _pay(*price):
    return ("paid", (price,))


SQUIRREL = ("token", "token+!kin:squirrel", 1, 1, 1, False, ("squirrel",))
AURA = {"kind": "answer", "data": ("one", "exile", "C", 1, 99, 0, 0),
        "effects": ()}                 # the commander it locks goes home: a floor
FIXES = {
    # what it does for its own player, or to it
    "Sylvan Library": ("pay 4 life or put the card on top", {"effects": (
        ("turn",) + _if(_pay("life", 4))(("draw", 1)),)}),
    "Black Market Connections": ("hire a mercenary", {"effects": (
        ("turn",) + _if(_pay("life", 1))(("treasure", 1)),
        ("turn",) + _if(_pay("life", 2))(("draw", 1)))}),
    "Ripples of Undeath": ("you may pay {1} and 3 life", {"effects": (
        ("turn", "mill", 3),
        ("turn",) + _if(_pay("mana", 1), _pay("life", 3))(("draw", 1)))}),
    "Necropotence": ("skip your draw step", {"effects": (
        ("static", "nodraw"), ("end", "necro", 1))}),
    "Vilis, Broker of Blood": ("whenever you lose life, draw", {"effects": (
        ("act",) + ("if", 1, (_pay("life", 2),), (("draw", 2),)),)}),
    "The Gitrog Monster": ("unless you sacrifice a land", {"add": (
        ("turn",) + _if(_pay("sac", "L", 1, False))(("draw", 1)),)}),
    "Braids, Arisen Nightmare": ("for each opponent who doesn't", {"effects": (
        ("end",) + _if(_pay("sac", "ACELP", 1, False))(
            ("drain", 2), ("draw", 2)),)}),
    "Descent into Avernus": ("then each player creates x treasure", {
        "effects": (("turn", "drain", 2), ("turn", "lose", 2))}),
    "Gamble": ("discard a card at random", {"add": (("cast", "toss", 1),)}),
    "Arcane Denial": ("you draw a card at the beginning", {"add": (
        ("cast", "draw", 1),)}),
    "Sensei's Divining Top": ("then put this artifact on top", {
        "effects": (("static", "none"),)}),               # it digs, no more
    "Scapeshift": ("sacrifice any number of lands", {
        "kind": "spell", "data": None, "effects": ()}),
    "Rites of Flourishing": ("each player may play an additional land", {
        "add": (("static", "lands", 1),)}),
    "Teferi's Ageless Insight": ("draw two cards instead", {"effects": (
        ("static", "moredraw"),)}),
    "Twilight Prophet": ("if you have the city's blessing", {"effects": (
        ("turn",) + _if(("city",))(("draw", 1), ("drain", 3), ("life", 3)),)}),
    "Padeem, Consul of Innovation": ("tied for the greatest mana value", {
        "add": (("turn",) + _if(("have", "artifact+mv>=4", 1))(
            ("draw", 1)),)}),
    "Growing Rites of Itlimoc": ("look at the top four cards", {"effects": (
        ("etb", "draw", 1),)}),                           # never the land
    "Tribute to the World Tree": ("if its power is 3 or greater", {
        "effects": (("enters", "draw", "creature+power>=3", 1),)}),
    "Selvala, Heart of the Wilds": ("greater than each other creature's", {
        "drop": ("oenters", "enters"),
        "add": (("enters", "draw", "creature+power>=5", 1),)}),
    "Narset, Parter of Veils": ("noncreature, nonland card from among", {
        "effects": (("walker", "draw", -2, 1),)}),        # you draw freely
    "Meren of Clan Nel Toth": ("experience counter", {"effects": (
        ("end", "recur", 0),)}),
    "Haliya, Guided by Light": ("gained 3 or more life this turn", {"add": (
        ("enters", "life", "creature|artifact", 1),), "drop": ("enters",)}),
    "Archfiend of Depravity": ("chooses up to two creatures they control", {
        "effects": (("end", "answer", "edict", "dies", "C", 1, 99, 0, 0),)}),
    # what it hears
    "Charismatic Conqueror": ("they may tap that permanent", {"add": (
        ("oenters", "token", "creature|artifact@once", 1, 1, 1, False,
         ("vampire",)),)}),                               # one a turn does not
    "Aurelia, the Law Above": ("attacks with three or more creatures", {
        "effects": (("end",) + _if(("attacked", 3))(("draw", 1)),
                    ("end",) + _if(("attacked", 5))(
                        ("drain", 3), ("life", 3)))}),    # its own attacks
    "Breena, the Demagogue": ("whenever a player attacks one of your", {
        "effects": (("swing", "draw", "", 1),)}),         # its own attacks
    "The Council of Four": ("draws their second card during their turn", {
        "effects": (("odraw", "draw", "@2", 1, 0),
                    ("ocast", "token", "@2", 1, 2, 2, False, ("knight",),
                     0))}),
    "Uthros Research Craft": ("whenever you cast an artifact spell, draw", {
        "effects": (("ycast", "draw", "artifact@once", 1),)}),  # one: station
    "Well of Lost Dreams": ("you may pay {x}, where x is less than", {
        "effects": (("gain", "if", "@once", (_pay("mana", 2),),
                     (("draw", 2),)),)}),
    "Ghostly Pilferer": ("becomes untapped, you may pay {2}", {"effects": (
        ("turn",) + _if(_pay("mana", 2))(("draw", 1)),)}),
    "Roiling Vortex": ("at the beginning of each player's upkeep", {
        "effects": (("turn", "drain", 1), ("turn", "lose", 1))}),
    "Manabarbs": ("whenever a player taps a land for mana", {"effects": (
        ("turn", "drain", 3), ("turn", "lose", 3))}),     # three lands a turn
    "Wilhelt, the Rotcleaver": ("if it didn't have decayed", {"effects": (
        ("ydies", "token", "kin:zombie+nontoken", 1, 2, 2, False, ("zombie",)),
        ("end",) + _if(_pay("sac", "C", 1, False))(("draw", 1)))}),
    "Clavileño, First of the Blessed": ("isn't a demon becomes a demon", {
        "effects": tuple(("ydies", e[0], "kin:vampire+!kin:demon@once")
                         + e[1:] for e in (("draw", 1), (
                             "token", 1, 4, 3, True, ("vampire", "demon"))))}),
    "Y'shtola, Night's Blessed": ("lost 4 or more life this turn", {"add": (
        ("end", "draw", 1),)}),                           # somebody did
    "Jadar, Ghoulcaller of Nephalia": ("no creatures with decayed", {"add": (
        ("end",) + _if(("lack", "kin:zombie+token", 1))(
            ("token", 1, 2, 2, False, ("zombie",))),)}),
    "Kodama of the West Tree": ("whenever a modified creature you control", {
        "add": (("hits", "ramp", "pumped@batch", 1),)}),
    "Kutzil, Malamet Exemplar": ("greater than its base power", {"add": (
        ("hits", "draw", "pumped@batch", 1),)}),
    "Nadier's Nightblade": ("a token you control leaves", {"effects": (
        ("ydies", "drain", "token", 1), ("ydies", "life", "token", 1),
        ("ysac", "drain", "kin:treasure", 1),
        ("ysac", "life", "kin:treasure", 1))}),
    "Zurgo Stormrender": ("a creature token you control leaves", {"effects": (
        ("ydies", "drain", "token", 1),)}),
    "Marionette Apprentice": ("another creature or artifact you control", {
        "effects": (("ydies", "drain", "creature|artifact", 1),
                    ("ysac", "drain", "kin:treasure", 1))}),
    "Talion, the Kindly Lord": ("equal to the chosen number", {"effects": (
        ("ocast", "hurt", "mv>=2+mv<=2", 2, 0),
        ("ocast", "draw", "mv>=2+mv<=2", 1, 0))}),
    "Painful Quandary": ("unless they discard a card", {"effects": (
        ("ocast", "discard", "", 1, 0),)}),
    "All Will Be One": ("whenever you put one or more counters", {"effects": (
        ("ycount", "ping", "creature", -3),)}),
    "Beastmaster Ascension": ("seven or more quest counters", {
        "data": ("E", 3, "anthem", 0, 0, False), "effects": (
            ("attacks", "tally", "creature", 1),
            ("static", "quest", 7, 5, 5, "creature"))}),
    "Magda, Brazen Outlaw": ("a dwarf you control becomes tapped", {"add": (
        ("attacks", "treasure", "kin:dwarf", 1),)}),
    "Ainok Strike Leader": ("this creature and/or your commander", {"add": (
        ("attack", "token", 3, 1, 1, False, ("goblin",)),)}),
    "Reflections of Littjara": ("whenever you cast a spell of the chosen", {
        "effects": (("enters", "copythat", "creature+chosen+nontoken", 1),)}),
    "Delney, Streetwise Lookout": ("with power 2 or less triggers", {
        "effects": (("static", "again", (), "power<=2"),)}),
    "Chatterfang, Squirrel General": ("plus that many 1/1 green squirrel", {
        "effects": (("enters",) + SQUIRREL,)}),
    "Sheoldred, Whispering One": ("that player sacrifices a creature", {
        "add": (("turn", "answer", "edict", "dies", "C", 1, 99, 0, 0),)}),
    "Archon of Cruelty": ("discards a card, and loses 3 life", {"add": tuple(
        (w,) + e for w in ("etb", "attack")
        for e in (("ping", 3), ("life", 3)))}),           # keeps its card
    "The Reaver Cleaver": ("create that many treasure tokens", {"add": (
        ("hit", "treasure", 3),)}),
    "Six": ("put a land card from among them into your hand", {"add": (
        ("attack", "landhand", 1),)}),
    # what it puts into play, or makes bigger or cheaper
    "Etali, Primal Conqueror": ("each player exiles cards from the top", {
        "effects": (("etb", "etali", 1),)}),
    "Ghalta, Stampede Tyrant": ("any number of creature cards from your hand", {
        "effects": (("etb", "unload", 1),)}),
    "Ureni of the Unwritten": ("look at the top eight cards", {"effects": tuple(
        (w, "dig", 8, "kin:dragon", 1) for w in ("etb", "attack"))}),
    "Gishath, Sun's Avatar": ("reveal that many cards", {"effects": (
        ("hit", "dig", 7, "kin:dinosaur", 7),)}),
    "Green Sun's Zenith": ("a green creature card with mana value x", {
        "effects": (("cast", "fetchplay", -1, "green"),)}),
    "Dracogenesis": ("without paying their mana costs", {"effects": (
        ("static", "less", 20, "kin:dragon"),)}),         # its pips are paid
    "Goblin Anarchomancer": ("each spell you cast that's red or green", {
        "effects": (("static", "less", 1, "red|green"),)}),
    "Shalai, Voice of Plenty": ("other creatures you control have hexproof", {
        "add": (("static", "lord", 0, 0, ("hexproof",), "creature", True),)}),
    "Bastion Protector": ("commander creatures you control", {"effects": (
        ("static", "lord", 2, 2, ("indestructible",), "commander", False),)}),
    "Unnatural Growth": ("double the power and toughness", {"effects": (
        ("static", "twofold"),)}),
    "Jodah, the Unifier": ("number of legendary creatures you control", {
        "effects": (("static", "many", "legendary", "legendary+creature",
                     0),)}),
    "Coat of Arms": ("shares at least one creature type", {"effects": (
        ("static", "many", "chosen", "creature+chosen", 1),)}),  # yours not
    # what it does to the others
    "Torment of Hailfire": ("repeat the following process x times", {
        "effects": (("cast", "torment", -1),)}),
    "Crackle with Power": ("five times x damage", {"effects": (
        ("cast", "crackle", -1),)}),
    "Austere Command": ("mana value 4 or greater", {"data": (
        "all", "destroy", "C", 99, 99, 0, 0)}),
    "Chandra's Ignition": ("damage equal to its power to each other", {
        "kind": "answer", "data": ("all", "destroy", "C", 99, -1, 0, 0),
        "effects": (("static", "x", "power"), ("cast", "drain", -1))}),
    "Curse of the Swine": ("exile x target creatures", {
        "mv": 3, "kind": "answer", "effects": (),
        "data": ("one", "exile", "C", 1, 99, 0, 0)}),     # X is 1
    "Dispatch": ("if you control three or more artifacts", {
        "kind": "answer", "data": ("one", "exile", "C", 1, 99, 0, 0),
        "effects": (("needs", (("have", "artifact", 3),)),)}),
    "Sink into Stupor": ("return target spell or nonland permanent", {
        "kind": "answer", "data": ("one", "hand", "CAEP", 1, 99, 0, 0)}),
    "Pest Infestation": ("create twice x", {"effects": (
        ("cast", "token", -1, 1, 1, False, ("pest",)),
        ("cast", "token", -1, 1, 1, False, ("pest",)),
        ("cast", "answer", "one", "destroy", "AE", 1, 99, 0, 0))}),
    "Darksteel Mutation": ("loses all other abilities", AURA),
    "Kenrith's Transformation": ("loses all abilities", dict(AURA, effects=(
        ("cast", "draw", 1),))),
    "Imprisoned in the Moon": ("loses all other card types", AURA),
    "Song of the Dryads": ("colorless forest land", AURA),
}
FIELDS = {"mv": 2, "kind": 3, "data": 4}


def apply(row, card) -> tuple:
    """The row with this card's entry, if it has one; raises when the card no
    longer says what the entry was written for."""
    if row[0] not in FIXES:
        return row
    words, change = FIXES[row[0]]
    text = " ".join((front(card).get("oracle_text") or "").lower().split())
    if words not in text:
        raise SystemExit(f"pod_deck_fixes: {row[0]} no longer says {words!r}")
    row = list(row)
    for field, k in FIELDS.items():
        if field in change:
            row[k] = change[field]
    effects = change.get("effects", row[5])
    effects = tuple(e for e in effects if e[0] not in change.get("drop", ())
                    and e[:2] not in change.get("drop", ()))
    row[5] = effects + tuple(change.get("add", ()))
    return tuple(row)

"""
Karlov of the Ghost Council v2 — deck definition.

v2 (2026-09-04) commits three changes, all measured as a single 3-for-3 swap
under pod v3, 6,000 paired games: win rate +0.0362 [+0.0300, +0.0425] at ten
turns and +0.0638 [+0.0550, +0.0727] at twenty.

    -Swamp              +Starscape Cleric     (37 lands -> 36)
    -Whispersilk Cloak  +Enduring Tenacity
    -Lightning Greaves  +Exemplar of Light

Enduring Tenacity is a FOURTH Exquisite Blood combo piece — its trigger is
Sanguine Bond's word for word — so `karlov.COMBO_LOOP` knows about it. The
cost of the package is mana: stranded_mv +5.56 at ten turns, from a land cut
and two cheap cards replaced by a two- and a four-drop.

    Karlov of the Ghost Council  {W}{B}  2/2
      Whenever you gain life, put two +1/+1 counters on Karlov.
      {W}{B}, Remove six +1/+1 counters from Karlov: Exile target creature.

Costs are hand-authored and were verified against Scryfall oracle text on
2026-09-03; see ORACLE_AUDIT_KARLOV.md.

NOTE: the spreadsheet previously "corrected" Damn and Fracture to MV 3. Both
are MV 2 ({B}{B} and {W}{B}); the correction was the error and has been undone
on both legs. Damn's wrath mode is its overload cost {2}{W}{W}, an alternative
cost: its MV stays 2. The `wipe` tag used to make it a {B}{B} wrath; since
§0z118 the main phase casts it as the wrath only at the overload
(`opponents.OVERLOAD_WIPES`), and never as the single-target spell, which is
blind here.
"""

from edhmc.engine import Card
from edhmc.decks._evasion import FLYING, INDESTRUCTIBLE


def C(name, types, cost=None, p=0, t=0, script=None, priority=0.0, tags=(),
      threat=0.0, mana=None, lifegain=0.0, drain=0.0, lifelink=False, x_pips=0,
      alt_costs=()):
    # `indestructible` used to be a hand-passed argument and Heliod, Sun-Crowned
    # was the only card that set it. It is now derived from the GENERATED
    # INDESTRUCTIBLE set for the same reason `flying` is: a keyword tagged from
    # memory on the cards you happen to think of biases the whole table toward
    # them. The generated set agrees with the old hand-tag on Heliod and adds
    # three cards nobody had tagged. See tag_flying.py.
    ma = (mana[0], frozenset(mana[1])) if mana else None
    return Card(name=name, types=frozenset(types.split("/")), cost=cost or {},
                power=p, toughness=t, script=script, priority=priority,
                threat=threat, tags=frozenset(tags), mana_ability=ma,
                lifegain=lifegain, drain=drain, lifelink=lifelink,
                x_pips=x_pips, alt_costs=alt_costs,
                flying=name in FLYING,
                indestructible=name in INDESTRUCTIBLE)


def L(name, produces, tapped=False, types="Land", lifegain=0.0, tags=(),
      script=None):
    """tags: "swamp" marks a land with the SWAMP SUBTYPE, which is what Crypt
    Ghast reads — not merely a land that produces black. In this list that is
    the eleven basics and Godless Shrine, and nothing else: Tainted Field,
    Caves of Koilos, Concealed Courtyard, Isolated Chapel, Fetid Heath, Temple
    of Silence, Bojuka Bog, Barren Moor and Shizo all make black without being
    Swamps."""
    return Card(name=name, types=frozenset(types.split("/")), is_land=True,
                produces=frozenset(produces), tapped=tapped, lifegain=lifegain,
                tags=frozenset(tags), script=script,
                # No land in this list is indestructible; read from the same
                # generated set anyway so every L() in the project agrees.
                indestructible=name in INDESTRUCTIBLE)


COMMANDER = C("Karlov of the Ghost Council", "Creature",
              {"W": 1, "B": 1}, 2, 2, priority=8, threat=9.0)

CREATURES = [
    C("Soul Warden", "Creature", {"W": 1}, 1, 1, priority=9.5, threat=6.5),
    C("Soul's Attendant", "Creature", {"W": 1}, 1, 1, priority=9.5, threat=6.5),
    # Committed 2026-12-20 in Soulmender's slot (§0z338): the position the staged
    # list measured, so the committed list plays the same games.
    C("Bloodthirsty Conqueror", "Creature",
        {"gen": 3, "B": 2}, 5, 5, priority=10.5, threat=8.0),
    C("Mother of Runes", "Creature", {"W": 1}, 1, 1, priority=8, threat=6.0),
    C("Serra Ascendant", "Creature", {"W": 1}, 1, 1, priority=6, threat=7.0,
      lifelink=True),
    C("Elas il-Kor, Sadistic Pilgrim", "Creature", {"W": 1, "B": 1}, 2, 2,
      priority=8, threat=7.0),
    C("Vizkopa Guildmage", "Creature", {"W": 1, "B": 1}, 2, 2, priority=8,
      threat=7.5),
    C("Blood Artist", "Creature", {"gen": 1, "B": 1}, 0, 1, priority=8, threat=7.0),
    C("Suture Priest", "Creature", {"gen": 1, "W": 1}, 1, 1, priority=8.5, threat=6.5),
    C("Auriok Champion", "Creature", {"W": 2}, 1, 1, priority=9, threat=7.0),
    # Committed 2026-12-20 in Daxos, Blessed by the Sun's slot (§0z338): the position the staged
    # list measured, so the committed list plays the same games.
    C("South Wind Avatar", "Creature", {"gen": 3, "B": 1}, 3, 4,
        priority=7.5, threat=7.5),
    C("Voice of the Blessed", "Creature", {"W": 2}, 2, 2, priority=7,
      threat=7.0),
    C("Cliffhaven Vampire", "Creature", {"gen": 2, "W": 1, "B": 1}, 2, 4,
      priority=7.5, threat=7.5),
    C("Drana's Emissary", "Creature", {"gen": 1, "W": 1, "B": 1}, 2, 2,
      priority=7, threat=6.5),
    C("Marauding Blight-Priest", "Creature", {"gen": 2, "B": 1}, 3, 2,
      priority=7.5, threat=7.5),
    C("Kambal, Consul of Allocation", "Creature", {"gen": 1, "W": 1, "B": 1}, 2, 3,
      priority=7.5, threat=7.0),
    # {1}{W/B}{W/B}: the printed cost is one of three ways to pay it, and the
    # other two are `alt_costs` tagged "hybrid" -- the convention Revitalizing
    # Repast set in rendmaw. `engine.hybrid_pips` reads them for devotion
    # (§0z52): two hybrid pips are TWO devotion to white.
    C("Lurrus of the Dream-Den", "Creature", {"gen": 1, "W": 1, "B": 1}, 3, 2,
      priority=6, threat=6.0, lifelink=True,
      alt_costs=(({"gen": 1, "W": 2}, "hybrid"), ({"gen": 1, "B": 2}, "hybrid"))),
    C("Vito, Thorn of the Dusk Rose", "Creature", {"gen": 2, "B": 1}, 1, 3,
      priority=9, threat=8.5),
    C("Ranger of Eos", "Creature", {"gen": 3, "W": 1}, 3, 2, priority=6,
      threat=5.5, script="ranger_of_eos"),
    C("Kalitas, Traitor of Ghet", "Creature", {"gen": 2, "B": 2}, 3, 4,
      priority=7, threat=7.5, lifelink=True),
    C("Sunscorch Regent", "Creature", {"gen": 3, "W": 2}, 4, 3, priority=6,
      threat=7.0),
    C("Archangel of Thune", "Creature", {"gen": 3, "W": 2}, 3, 4, priority=8.5,
      threat=8.5, lifelink=True),
    C("Syr Konrad, the Grim", "Creature", {"gen": 3, "B": 2}, 5, 4, priority=4,
      threat=7.0),
    C("Felidar Sovereign", "Creature", {"gen": 4, "W": 2}, 4, 6, priority=9,
      threat=8.0, lifelink=True),  # §0z44: priority 7 -> 9, adopted 2026-09-25
    C("Sun Titan", "Creature", {"gen": 4, "W": 2}, 6, 6, priority=5, threat=7.0),
    # --- v2 additions ---
    # "Whenever you gain life, each opponent loses 1 life" — Marauding
    # Blight-Priest's trigger at half the mana, on a two-power flier.
    C("Starscape Cleric", "Creature", {"gen": 1, "B": 1}, 2, 1,
      priority=8.5, threat=7.0),
    # "Whenever you gain life, target opponent loses that much life" —
    # Sanguine Bond on a body, so it loops with Exquisite Blood unaided.
    C("Enduring Tenacity", "Enchantment/Creature", {"gen": 2, "B": 2}, 4, 3,
      priority=9.5, threat=8.5),
    # A +1/+1 counter per lifegain EVENT, and a card the first time each turn.
    C("Exemplar of Light", "Creature", {"gen": 2, "W": 2}, 3, 3,
      priority=8, threat=7.5),
]

PLANESWALKERS = [
    C("Sorin, Solemn Visitor", "Planeswalker", {"gen": 2, "W": 1, "B": 1},
      priority=8, threat=7.0),  # §0z44: priority 6 -> 8, adopted 2026-09-25
    C("Sorin, Vengeful Bloodlord", "Planeswalker", {"gen": 2, "W": 1, "B": 1},
      priority=7, threat=7.5),
]

ARTIFACTS = [
    C("Sensei's Divining Top", "Artifact", {"gen": 1}, priority=6, threat=5.5),
    C("Fountain of Renewal", "Artifact", {"gen": 1}, priority=7, threat=5.0),
    C("Sol Ring", "Artifact", {"gen": 1}, priority=10, threat=4.0, mana=(2, "C")),
    C("Orzhov Signet", "Artifact", {"gen": 2}, priority=8, mana=(1, "WBC")),
    C("Swiftfoot Boots", "Artifact", {"gen": 2}, priority=6, threat=4.5),
    C("Umezawa's Jitte", "Artifact", {"gen": 2}, priority=6, threat=7.0),
    C("Pristine Talisman", "Artifact", {"gen": 3}, priority=9, threat=5.0,
      mana=(1, "C"), lifegain=0),
    C("Cosmos Elixir", "Artifact", {"gen": 4}, priority=6, threat=6.0),
    # In Well of Lost Dreams's position (2026-12-31).
    C("Splinter's Technique", "Sorcery", {"gen": 3, "B": 1}, priority=9),
    C("Aetherflux Reservoir", "Artifact", {"gen": 4}, priority=7, threat=8.5),
]

ENCHANTMENTS = [
    C("Phyrexian Reclamation", "Enchantment", {"B": 1}, priority=5, threat=4.5),
    C("Authority of the Consuls", "Enchantment", {"W": 1}, priority=8, threat=6.0),
    C("Land Tax", "Enchantment", {"W": 1}, priority=7, threat=5.5),
    C("Dawn of Hope", "Enchantment", {"gen": 1, "W": 1}, priority=4.5, threat=6.0),
    C("Ajani's Mantra", "Enchantment", {"gen": 1, "W": 1}, priority=5, threat=4.5),
    C("Blind Obedience", "Enchantment", {"gen": 1, "W": 1}, priority=7.5, threat=6.0),
    # Cast after the turn's other spells (it was 8): its cards are mana this
    # list does not have (§0z410).
    C("Necropotence", "Enchantment", {"B": 3}, priority=4, threat=8.0),
    C("Phyrexian Arena", "Enchantment", {"gen": 1, "B": 2}, priority=7, threat=6.5),
    C("Exquisite Blood", "Enchantment", {"gen": 4, "B": 1}, priority=11.5, threat=9.0),
    C("Sanguine Bond", "Enchantment", {"gen": 3, "B": 2}, priority=9.5, threat=9.0),
]

SPELLS = [
    C("Swords to Plowshares", "Instant", {"W": 1}, priority=3),
    C("Path to Exile", "Instant", {"W": 1}, priority=3),
    C("Enlightened Tutor", "Instant", {"W": 1}, priority=6),
    C("Anguished Unmaking", "Instant", {"gen": 1, "W": 1, "B": 1}, priority=3),
    C("Benevolent Offering", "Instant", {"gen": 3, "W": 1}, priority=6,
      script="benevolent_offering"),
    C("Fracture", "Instant", {"W": 1, "B": 1}, priority=3),
    C("Return to Dust", "Instant", {"gen": 2, "W": 2}, priority=3),
    # {B}{B} as cast; the wrath is its overload cost {2}{W}{W}, not modelled.
    C("Damn", "Sorcery", {"B": 2}, priority=3, tags=("wipe",)),
    C("Toxic Deluge", "Sorcery", {"gen": 2, "B": 1}, priority=3, tags=("wipe",)),
    # {X}{W}{W}{B}{B} with X=3, so gen:3 IS the X and each opponent loses 2X=6.
    C("Debt to the Deathless", "Sorcery", {"gen": 3, "W": 2, "B": 2},
      priority=7, threat=8.0, script="debt", x_pips=3),
    C("Austere Command", "Sorcery", {"gen": 4, "W": 2}, priority=3, tags=("wipe",)),
    C("Farewell", "Sorcery", {"gen": 4, "W": 2}, priority=3, tags=("wipe",)),
    C("Damnation", "Sorcery", {"gen": 2, "B": 2}, priority=3, tags=("wipe",)),
]

LANDS = (
    [L("Plains", "W") for _ in range(7)]
    # Bolas's Citadel, committed 2026-12-20 for a Swamp (§0z338), sits in the
    # first Swamp's slot: the position the staged list measured, so the
    # committed list plays the same games. An artifact, not a land.
    + [C("Bolas's Citadel", "Artifact", {"gen": 3, "B": 3},
         priority=8.5, threat=8.5, tags=("Legendary",))]
    + [L("Swamp", "B", tags=("swamp",)) for _ in range(9)] +
    [
        L("Barren Moor", "B", tapped=True),
        L("Radiant Fountain", "C", lifegain=2),
        L("Tainted Field", "WB"),
        L("Secluded Steppe", "W", tapped=True),
        L("Opal Palace", "C"),
        L("Cavern of Souls", "WB"),
        L("Rogue's Passage", "C", script="rogues_passage"),
        L("Temple of the False God", "C"),
        L("Caves of Koilos", "WBC"),
        L("Command Tower", "WB"),
        L("Bojuka Bog", "B", tapped=True),
        L("Reliquary Tower", "C"),
        L("Temple of Silence", "WB", tapped=True),
        L("Vault of the Archangel", "C"),
        L("Concealed Courtyard", "WB"),
        L("Isolated Chapel", "WB"),
        L("Fetid Heath", "WB"),
        L("Shizo, Death's Storehouse", "B"),
        L("Godless Shrine", "WB", tags=("swamp",)),
    ]
)


def build():
    deck = CREATURES + PLANESWALKERS + ARTIFACTS + ENCHANTMENTS + SPELLS + LANDS
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    return deck, COMMANDER


# ---------------------------------------------------------------------------
# 2026-09-04 candidates
# ---------------------------------------------------------------------------
# {2}{W} 5/5 indestructible God. Not a creature while devotion to white < 5.
# "Whenever you gain life, put a +1/+1 counter on target creature or
# enchantment you control." {1}{W}: another target creature gains lifelink.
HELIOD_SUN_CROWNED = C("Heliod, Sun-Crowned", "Enchantment/Creature",
                       {"gen": 2, "W": 1}, 5, 5, priority=9, threat=8.0)
# Indestructible comes from the generated INDESTRUCTIBLE set now, not from a
# hand-passed argument here. Verified identical: Scryfall's keywords array has
# it, which is what the old hand-tag was claiming.

# {2}{W}{W} 3/3 flier. A +1/+1 counter on itself per lifegain event, and a
# card the first time each turn it gets one.
# IN THE DECK as of v2.
EXEMPLAR_OF_LIGHT = C("Exemplar of Light", "Creature", {"gen": 2, "W": 2}, 3, 3,
                      priority=8, threat=7.5)

# {W} 1/2. "Whenever another creature you control enters, you gain 1 life and
# get {E}." Whenever you attack, pay {E}{E}{E} for two +1/+1 counters and a
# flying counter on an attacking creature.
GUIDE_OF_SOULS = C("Guide of Souls", "Creature", {"W": 1}, 1, 2,
                   priority=9.5, threat=6.5)

# {2}{B}{B} 4/3. "Whenever you gain life, target opponent loses that much
# life" — Sanguine Bond on a body, so it is also an Exquisite Blood combo
# piece. Returns as a noncreature enchantment when it dies.
# IN THE DECK as of v2.
ENDURING_TENACITY = C("Enduring Tenacity", "Enchantment/Creature",
                      {"gen": 2, "B": 2}, 4, 3, priority=9.5, threat=8.5)

# {1}{B} 2/1 flier that can't block, Offspring {2}{B}. "Whenever you gain life,
# each opponent loses 1 life" — Marauding Blight-Priest at half the cost.
# IN THE DECK as of v2. Kept so run_swaps_0904.py and candidates.py resolve.
STARSCAPE_CLERIC = C("Starscape Cleric", "Creature", {"gen": 1, "B": 1}, 2, 1,
                     priority=8.5, threat=7.0)

# {2}{W}{W} legendary artifact. White spells cost {1} less; lifegain is
# doubled; {4}{W}{W}, {T}: creatures gain flying and lifelink.
THE_WIND_CRYSTAL = C("The Wind Crystal", "Artifact", {"gen": 2, "W": 2},
                     priority=8, threat=7.0)

# ---------------------------------------------------------------------------
# 2026-09-12 candidate — Bolas's Citadel
# ---------------------------------------------------------------------------
# {3}{B}{B}{B} Legendary Artifact, MV 6. Verified against Scryfall 2026-09-12:
#
#   "You may look at the top card of your library any time.
#    You may play lands and cast spells from the top of your library. If you
#    cast a spell this way, pay life equal to its mana value rather than pay
#    its mana cost.
#    {T}, Sacrifice ten nonland permanents: Each opponent loses 10 life."
#
# PRIORITY AND THREAT ARE CALIBRATED AGAINST NECROPOTENCE (8 / 8.0), which is
# this list's other black engine that turns life into cards. The Citadel is
# strictly the bigger effect and costs three more mana; 8.5 / 8.5 puts it just
# above Necropotence and just below the combo pieces (9.5 / 9.0), which is
# where a six-mana engine that demands an answer belongs.
#
# THE TRIPLE BLACK IS A REAL COST AND IS MODELLED: {B}{B}{B} in a W/B list
# with 22 black sources, and `can_pay` has proved colour-correct payment since
# §0z8, so the engine will decline to cast it on a white-heavy board rather
# than waving the pips through.
# NO `script=`, DELIBERATELY. The first draft of this entry carried
# script="citadel" and nothing dispatched it: `karlov.resolve` branches on
# `card.script == "debt"` / `"draw2"` and an unknown script silently does
# nothing. That is §0z15's dormant tag — a claim that the engine does
# something on resolve, sitting next to an implementation that does not read
# it. The Citadel is a PERSISTENT BATTLEFIELD EFFECT, not an on-resolve one,
# so `citadel_land_step` / `citadel_step` check the board by name each turn,
# which is where the behaviour actually belongs.
BOLASS_CITADEL = next(c for c in LANDS if c.name == "Bolas's Citadel")


# ---------------------------------------------------------------------------
# 2026-09-04, second batch
# ---------------------------------------------------------------------------
# {1}{W} 2/1 lifelink. "At the beginning of your end step, IF YOU GAINED LIFE
# THIS TURN, surveil 1. If you put a card with mana value less than or equal to
# the amount of life you gained this turn into your graveyard this way, put
# that card into your hand." The threshold is the turn's TOTAL, not one
# trigger's worth.
# ---------------------------------------------------------------------------
# REALITY FRACTURE (Scryfall `fra`), 2026-09-20. PREVIEW TEXT -- the set
# releases 2026-10-02 and this can still change. Enlightened Confidant below
# is also a `fra` card, imported 2026-09-04, which is how long this project
# has been measuring previews without writing that down.
# ---------------------------------------------------------------------------

# "{W} 1/1. Whenever another creature or planeswalker you control enters, you
# gain 1 life.  {1}, {T}, Discard a card: Another target creature or
# planeswalker you control gains hexproof until end of turn."
#
# A one-mana lifegain-EVENT engine, which is the axis this deck's payoffs
# count: Karlov's own counters, Exemplar of Light, Voice of the Blessed and
# Vito all read the EVENT, not the amount. The hexproof half is unmodelled
# (karlov.py says why), so the row is a floor by that clause.
LILIANA_THE_FAULTLESS = C("Liliana the Faultless", "Creature", {"W": 1}, 1, 1,
                          priority=8, threat=5.0)

# "{W}{B} 2/3. Whenever another creature or planeswalker you control dies, you
# gain 1 life.  {2}, Sacrifice another creature or planeswalker: Put a +1/+1
# counter on Edgar. He gains menace until end of turn."
#
# Turns the pod's wraths into a pile of lifegain EVENTS. The activated half is
# unmodelled (no sac-outlet policy in this engine), so this is a floor too.
EDGAR_ANCIENT_BLOODLORD = C("Edgar, Ancient Bloodlord", "Creature",
                            {"W": 1, "B": 1}, 2, 3, priority=8, threat=6.0)

ENLIGHTENED_CONFIDANT = C("Enlightened Confidant", "Creature",
                          {"gen": 1, "W": 1}, 2, 1, priority=8, threat=6.5,
                          lifelink=True)

# {3}{B} 2/2. Extort, plus "whenever you tap a SWAMP for mana, add an
# additional {B}" — twelve Swamp-typed lands in this list, ELEVEN once the
# staged -Swamp +Bolas's Citadel commits. Crypt Ghast is a CANDIDATE and not a
# deck member, so this is a note about the list rather than a live count.
CRYPT_GHAST = C("Crypt Ghast", "Creature", {"gen": 3, "B": 1}, 2, 2,
                priority=8, threat=7.0, tags=("ramp",))

# {1}{B} 2/1. "At the beginning of your upkeep, reveal the top card of your
# library and put that card into your hand. You lose life equal to its mana
# value." The life loss is NOT a lifegain event and must not feed Karlov.
DARK_CONFIDANT = C("Dark Confidant", "Creature", {"gen": 1, "B": 1}, 2, 1,
                   priority=8, threat=7.5)

# ---------------------------------------------------------------------------
# 2026-09-16 proposals (§0z26). Oracle text verified against api.scryfall.com
# the same day; see edhmc/pending.py's PROPOSED entries.
# ---------------------------------------------------------------------------
# "Flying, deathtouch. Whenever an opponent loses life, you gain that much
# life." WORD FOR WORD EXQUISITE BLOOD'S TRIGGER on a 5/5 body, so the engine
# reads it as a second COMBO_A half rather than as a new effect.
BLOODTHIRSTY_CONQUEROR = next(c for c in CREATURES if c.name == 'Bloodthirsty Conqueror')
# The card it replaced, CUT 2026-12-20 when this swap was committed
# (§0z338, the owner); kept so its text and its tests stay.
SOULMENDER = C("Soulmender", "Creature", {"W": 1}, 1, 1, priority=6, threat=4.0)

# "If you would gain life, you gain twice that much life instead. If you would
# draw a card except the first one you draw in each of your draw steps, draw
# two cards instead."
ALHAMMARRETS_ARCHIVE = C("Alhammarret's Archive", "Artifact", {"gen": 5},
                         priority=7.0, threat=4.0)

BATCH_2026_09_16 = (BLOODTHIRSTY_CONQUEROR, ALHAMMARRETS_ARCHIVE)

# REALITY FRACTURE (Scryfall `frc`), 2026-09-22. PREVIEW TEXT -- the set
# releases 2026-10-02 and the text can change; re-run `audit_cards` after.
#
# GINGER, QUEEN OF SWEETS  {6}  6/4  Legendary Artifact Creature - Food Noble
#   "When Ginger enters, you become the monarch."
#   "{2}, {T}, Sacrifice Ginger: You gain 6 life."
#   "At the beginning of each upkeep, if you're the monarch, create a
#    Gingerbrute token."  (a {1} 1/1 Food Golem artifact creature with haste,
#    "{1}: This token can't be blocked this turn except by creatures with
#    haste," and "{2}, {T}, Sacrifice this token: You gain 3 life.")
#
# COLOUR IDENTITY IS EMPTY, so this card is legal in all six lists. It is
# here rather than in tivit -- the strongest raw fit, where Gingerbrute is a
# FOOD and would trigger Academy Manufactor, be doubled by the staged Anointed
# Procession and feed Time Sieve (§0m) -- precisely BECAUSE of that: three
# interactions at once is a number nobody can attribute to this card (§0z27
# on what redundancy does to a row). In karlov its value decomposes: the
# crown, bodies that attack (§0v rewards width), and a lifegain EVENT per
# sacrifice, which is the payoff this whole deck counts.
GINGER_QUEEN_OF_SWEETS = C("Ginger, Queen of Sweets", "Artifact/Creature",
                           {"gen": 6}, 6, 4, script="ginger",
                           priority=8.0, threat=7.5)

BATCH_2026_09_22 = (GINGER_QUEEN_OF_SWEETS,)

# ---------------------------------------------------------------------------
# MYSTERY BOOSTER COMMANDER EDITION (Scryfall `mbc`), text fetched 2026-09-29.
# The set releases 2026-11-09 and its new cards read `not_legal` in Commander
# on Scryfall; the owner's table plays them (2026-09-29). §0z74.
# ---------------------------------------------------------------------------

# SELENIA, THE CURSED HEART  {4}{W}{B}  2/5  Legendary Creature - Angel Warrior
#   "Flying, lifelink. If you would gain life, you gain twice that much life
#    instead. When Selenia dies, create a legendary black Aura Curse
#    enchantment token named Selenia's Curse attached to target opponent. The
#    token has enchant player and 'If enchanted player would lose life, they
#    lose twice that much life instead.'"
#
# A THIRD copy of The Wind Crystal's replacement (`karlov.gain_life`), so it
# doubles the AMOUNT and never the event count: Karlov still gets two
# counters. What the amount feeds here is Sanguine Bond's and Vito's drain,
# Well of Lost Dreams, and the life thresholds (Serra Ascendant, Felidar).
SELENIA_THE_CURSED_HEART = C("Selenia, the Cursed Heart", "Creature",
                             {"gen": 4, "W": 1, "B": 1}, 2, 5, priority=8.0,
                             threat=7.5, lifelink=True)

# PEARL COLLECTOR  {2}{B}  3/3  Creature - Human Warlock  (colour identity BW)
#   "Deathtouch, Lifelink. At the beginning of your second main phase, if you
#    gained 4 or more life this turn, conjure a card named Mox Pearl into your
#    hand. This ability triggers only once. {2}{W}: Another target creature
#    perpetually gains lifelink."
PEARL_COLLECTOR = C("Pearl Collector", "Creature", {"gen": 2, "B": 1}, 3, 3,
                    priority=6.5, lifelink=True)

MBC_CANDIDATES = (SELENIA_THE_CURSED_HEART, PEARL_COLLECTOR)


# LAND CANDIDATES, 2026-10-06 (§0z113). Oracle text from api.scryfall.com,
# recorded verbatim on each Proposal in edhmc/pending.py. Measured in place of
# the basic they would replace (diagnostics/run_land_candidates.py).
# "This land enters tapped. When this land enters, you gain 1 life.
# {T}: Add {W} or {B}." The life goes through karlov's land `lifegain` hook.
SCOURED_BARRENS = L("Scoured Barrens", "WB", tapped=True, lifegain=1)
# "This land enters tapped. When this land enters, you gain 2 life.
# {T}: Add {W}."
KABIRA_CROSSROADS = L("Kabira Crossroads", "W", tapped=True, lifegain=2)
# "{T}: Add {C}{C}. This land deals 2 damage to you." -- engine.named_land_mana
# and engine.on_mana_tap.
ANCIENT_TOMB = L("Ancient Tomb", "C")
LAND_CANDIDATES = (SCOURED_BARRENS, KABIRA_CROSSROADS, ANCIENT_TOMB)


# THE OWNER'S SCRYFALL SEARCH, 2026-10-12 (§0z128). Oracle text from
# api.scryfall.com, recorded verbatim on each Proposal in
# edhmc/ledger/karlov.py.
# "Deathtouch. Whenever another creature you control dies, you gain life equal
# to its toughness. Whenever you gain life, each opponent loses 1 life."
# Marauding Blight-Priest's trigger, so the same threat.
SOUTH_WIND_AVATAR = next(c for c in CREATURES if c.name == 'South Wind Avatar')
# The card it replaced, CUT 2026-12-20 when this swap was committed
# (§0z338, the owner); kept so its text and its tests stay.
# Daxos's toughness is * -- his devotion to white -- supplied live by
# `karlov.daxos_toughness` since §0z72. It was a fixed 4, "this list's
# typical white devotion once the early drops are down".
DAXOS_BLESSED_BY_THE_SUN = C("Daxos, Blessed by the Sun", "Enchantment/Creature", {"W": 2}, 2, 0,
      priority=8, threat=6.0)
# "Whenever you gain life, each opponent loses 1 life."
EPICURE_OF_BLOOD = C("Epicure of Blood", "Creature", {"gen": 4, "B": 1}, 4, 4,
                     priority=7.0, threat=7.5)
# "Whenever a land an opponent controls enters, that player loses 2 life and
# you gain 2 life." karlov.polluted_bonds, on the pod's turn.
POLLUTED_BONDS = C("Polluted Bonds", "Enchantment", {"gen": 3, "B": 2},
                   priority=7.0, threat=7.0)
# "{T}: Add one mana of any color. Whenever you tap this land for mana, target
# opponent creates a 1/1 colorless Spirit creature token." Any colour is W or
# B in this list. karlov.orchard_tapped, from spend_lg.
FORBIDDEN_ORCHARD = L("Forbidden Orchard", "WB")
# "When this creature enters, each opponent creates a 1/1 white Human creature
# token. Whenever a creature an opponent controls dies, put a +1/+1 counter on
# this creature." karlov.resolve, by script.
SLAUGHTER_SPECIALIST = C("Slaughter Specialist", "Creature", {"gen": 1, "B": 1},
                         3, 3, script="slaughter_specialist", priority=7.5)

KARLOV_2026_10_12 = (SOUTH_WIND_AVATAR, EPICURE_OF_BLOOD, POLLUTED_BONDS,
                     SLAUGHTER_SPECIALIST)


# STAR TREK, 2026-10-23 (the owner's set review). Oracle text from
# api.scryfall.com, recorded verbatim on the Proposal in edhmc/ledger/karlov.py.
# "If you gaining life causes a triggered ability of a permanent you control
# to trigger, that ability triggers an additional time. Whenever you gain
# life, put a +1/+1 counter on Dr. Crusher." karlov._gain_life, by name.
DR_BEVERLY_CRUSHER = C("Dr. Beverly Crusher", "Creature", {"gen": 2, "W": 1},
                       2, 2, priority=8.0)

KARLOV_2026_10_23 = (DR_BEVERLY_CRUSHER,)


# THE WIDE SEARCH'S LEADER, 2026-12-30 (§0z395, §0z401). Oracle text from
# api.scryfall.com that day, verbatim on the Proposal in edhmc/ledger/karlov.py.
# COMMITTED 2026-12-31, in Well of Lost Dreams's position: THAT object.
SPLINTERS_TECHNIQUE = next(c for c in ARTIFACTS
                           if c.name == "Splinter's Technique")
# CUT 2026-12-31 (§0z401, the owner), kept as a constant for the tests and a way back.
WELL_OF_LOST_DREAMS = C("Well of Lost Dreams", "Artifact", {"gen": 4}, priority=7.5, threat=7.5)
LEADS_2026_12_30 = (SPLINTERS_TECHNIQUE,)

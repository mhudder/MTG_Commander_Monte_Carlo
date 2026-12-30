"""
edhmc.saga -- an engine for a Saga deck, with four commanders (§0z286).

The owner is choosing a commander for a Saga deck among four (2026-12-01):
Narci, Fable Singer; Sigurd, Jarl of Ravensthorpe; Garnet, Princess of
Alexandria; Dathon, His Heart Open. Their text is quoted in
`decks/saga_v1.py`. ONE engine plays all four, so a comparison changes the
commander and nothing else: each commander's text is a branch here, read
only while that card is the commander AND on the battlefield.

THE SAGA RULES are not here. They are `edhmc.sagas` (CR 714), functions any
engine calls; this engine supplies what each chapter DOES (`CHAPTERS`, keyed
by name and checked at import against the generated chapters -- §0q).

WHAT EACH COMMANDER DOES HERE
-----------------------------
  * NARCI. Lifelink. "Whenever you sacrifice an enchantment, draw a card":
    every Saga that reaches its final chapter is SACRIFICED (714.4), so it
    draws -- unless its last chapter exiled it (a flip Saga), which is not a
    sacrifice. "Whenever the final chapter ability of a Saga you control
    resolves, each opponent loses X life and you gain X life, where X is
    that Saga's mana value" -- the FRONT face's mana value, the card that
    was cast. Both are `on_final_chapter` / `sacrifice`.
  * SIGURD. "Whenever you put a lore counter on a Saga you control, put a
    +1/+1 counter on up to one other target creature": once per COUNTER
    (603.2c), including the one a Saga enters with (122.6). BOAST {1}, once
    a turn, only if Sigurd attacked: a lore counter on one Saga
    (`sigurd_boast`), right after attackers are declared so a pump chapter
    counts in that combat. Vigilance, trample, lifelink are its card's.
  * GARNET. "Whenever Garnet attacks, you may remove a lore counter from
    each of any number of Sagas you control. Put a +1/+1 counter on Garnet
    for each lore counter removed." A Saga rewound by one counter triggers
    the SAME chapter again after your next draw step: Garnet loops chapters.
    Which Sagas is a policy (`garnet_rewind`, below).
  * DATHON. "Whenever you cast an enchantment spell, draw a card. If it's a
    Saga spell, Dathon deals 2 damage to each opponent." "{2}: Choose a
    counter on target enchantment you control. Put another counter of that
    kind on it. Activate only as a sorcery." -- no once-a-turn limit, so it
    is a mana sink that advances Sagas (`dathon_sink`). His lists are
    `decks/dathon_v1.py` (§0z287): the green-white draft with its white
    cards swapped slot for slot; and `decks/dathonlist_v1.py` (§0z290):
    THE OWNER'S list, draft 5.

POLICIES, SAID OUT LOUD -- every one is a knob in docs/KNOBS.md
----------------------------------------------------------------
  * `cast_draw_guard` True (§0z290): §0z42's decking guard on what the
    pilot need not do -- an enchantment cast whose MANDATORY draws (Dathon,
    the enchantresses, constellation: `cast_draws`) would leave fewer than
    `decking_reserve` cards is not cast; Dathon's sink, Rydia's Summon,
    Kiki-Jiki's copy, Weaver's copy and a lore rewind are not activated
    when the draws they force (`chapter_draws`, read from the generated
    chapter text) would. False is the naive pilot, which decked the
    owner's list in a third of its games.
  * `garnet_rewind` "all": Garnet removes a counter from EVERY Saga, so each
    loops the chapter it last resolved for as long as she attacks. "none"
    removes nothing. A pilot rewinds Saga by Saga; which chapters are worth
    looping is a judgement this engine does not yet make.
  * `sigurd_boast` "add": the boast puts a counter on the Saga with the
    highest mana value. "off" never boasts.
  * `dathon_sink` True: after main phase 1's spells (and again in main
    phase 2), Dathon's {2} puts lore counters, one at a time, on the Saga
    closest to its final chapter, while mana is left beyond a held
    response's (`dathon_keep`). Under `dathon_skip` "ending" (§0z314) it
    never takes a creature Saga or a non-flip Saga one counter from its end;
    the creature-last order is read only under "none". What the chapters it
    fires make or draw is spent and cast in the same main phase
    (`sink_then_cast`, §0z322).
  * `commander_attacks`: Narci and Dathon stay home (their value is their
    triggers, and a 3/3 dies to the pod's blocks); Garnet and Sigurd attack,
    because their abilities need it.
  * `read_ahead_start` (1): a read-ahead Saga starts at chapter I.
  * `proliferate_sagas` True: proliferate puts a lore counter on the Sagas
    it chooses -- Dathon's sink's choices and the draw guard
    (`proliferate_takes`, §0z322) -- and a +1/+1 counter on every creature
    that has one.
  * Every "+1/+1 counter on target creature" goes on the creature with the
    greatest power, the commander first on a tie (`best_creature`).
  * Treasures and Gold are spent only when lands and rocks cannot pay.

THE DATHON LIST'S CARDS (§0z287, `decks/dathon_v1.py`)
------------------------------------------------------
  * FLOATING MANA: a chapter's "Add {R}" is `add_mana`, spent first (it
    empties when the phase ends, `empty_pool`, CR 106.4); chapters resolve
    as main phase 1 begins, so main phase 1 spends it.
  * COPIES enter as their card does (`tokens` -> `etb`): a copy of Ezuri
    pays for its proliferates, a copy of a Summon creature is a Saga and
    starts at chapter I. Reflection of Kiki-Jiki copies the nonlegendary
    creature with the greatest power after main phase 1 (`kiki_step`) and
    sacrifices it at the end step; The Apprentice's Folly copies the best
    nontoken creature, and III sacrifices the copies.
  * Inexorable Tide and Flux Channeler proliferate on the cast, before the
    spell resolves; Ezuri draws on every proliferate (mandatory) and pays
    {3} on entering whenever it can.
  * `chong_mode` "lore": Chong and Lily's attack trigger puts a lore counter
    on every Saga; "pump" is the other mode.
  * Summon: Kujata III discards the card with the greatest mana value (its
    damage). Fable II discards surplus lands only, once five are out. The
    Bath Song III shuffles the Saga cards back. The First Tyrannic War I
    puts the best creature card in hand onto the battlefield.

THE OWNER'S DATHON LIST (§0z290, `decks/dathonlist_v1.py`)
----------------------------------------------------------
  * AN UPKEEP (`upkeep`): Mystic Remora's cumulative upkeep {1} -- paid
    while its age is at most `remora_keep` (3), else sacrificed -- and what
    the pod's casting owes you since your last upkeep: Rhystic Study's
    draws (`opponents.pod_cast`, the shared rule) and Mystic Remora's
    ("whenever an opponent casts a NONCREATURE spell ... unless that player
    pays {4}"), each settled as Rhystic's is: at once on your turn and a
    rival's, at its end step on its own (`on_pod_cast`, `pod_end_step`).
    Both are optional draws (§0z42).
  * SYLVAN LIBRARY is the shared rule (`engine.sylvan_library`).
  * THE LAND AURAS (Wild Growth, Utopia Sprawl, Fertile Ground) enchant
    the untapped unenchanted land, a basic first (Utopia: a Forest), and
    add their mana as a second unit OWNED BY THAT LAND, as Crypt Ghast's
    is (`available_mana`): tapping the land for either spends both. Utopia
    Sprawl's colour is the one the battlefield has fewest land sources of.
    An Aura whose land has left goes to the graveyard (704.5m,
    `prune_auras`).
  * COSTS (`cost_of`): Herald of the Pantheon, {1} less per Herald for an
    enchantment spell; Blasphemous Act, {1} less per creature on the
    battlefield, the pod's counted (lorehold's rule, §0z153).
  * DESTINY SPINNER's "can't be countered" is `opponents.uncounterable`'s.
  * WILDSEAR: an enchantment spell cast FROM HAND cascades (`cascade`):
    the first nonland card with lesser mana value is cast free unless the
    pilot would hold it (an answer, a response, a gated wipe, an Aura with
    no land); the rest go to the bottom in a random order (addressed,
    §0z17).
  * WEAVER OF HARMONY does not copy by default (`weaver_copies` False,
    §0z297: its {G} cost more than the copies were worth). With True it
    copies a SAGA CHAPTER, the first one that resolves
    while it is untapped and {G} can be paid (`weaver_copy`): not a flip, a
    blind chapter or one that moves its Saga (`NO_COPY`). Its copies of
    Enchantress's Presence's, Eidolon of Blossoms's and Mystic Remora's
    triggers are not taken (understates). Its +1/+1 to other enchantment
    creatures is `bonus`.
  * O'AKA and POWER CONDUIT LOCK a Saga (`counter_remove` "lock", the
    default since §0z297, the owner's play): with its final chapter on the
    stack a lore counter comes off, so it is not sacrificed and the chapter
    repeats next turn (`plan_triggers`, `lock_saga`). In main phase 2
    (`counter_removal`) a spare one takes an age counter, else a +1/+1
    counter a creature can spare. O'aka draws; Conduit puts a +1/+1
    counter on the best creature. "rewind" is the old rule (a lore counter
    off the Saga with the most, repeating a middle chapter).
  * RYDIA: landfall rummages a surplus land once five are out (Fable's
    rule); her Summon returns the best Saga card she can pay X for, in
    main phase 1 before Dathon's sink, with haste and a FINALITY counter
    (`exiled_instead_of_dying`, and `sacrifice` exiles it).
  * PIA discards the worst card for the enchantment the want order likes
    best; ETERNAL WITNESS returns by `return_pick` (§0z298).
  * THE LEGEND OF ROKU I's three cards are PLAYABLE until the end of your
    next turn (`playable`, a zone of its own: not your hand, so no discard
    or hand count reads them); Avatar Roku's {8} Dragon is a main phase 2
    sink. THE LEGEND OF KYOSHI I draws by the greatest power; Avatar
    Kyoshi taps for that many of one colour (the colour the hand wants).
  * THE AESIR ESCAPE VALHALLA exiles the permanent card in your graveyard
    the pilot most wants back; III returns both to hand (Dathon's trigger
    again on the recast). ALL GOOD THINGS... exiles a land while every
    card it exiled is a land and one can be spared, for IV's 10 life.
  * HELD, NEVER CAST (`CENSUS_BLIND`): Arcane Denial, Swan Song, Cyclonic
    Rift. The pod's machinery knows a counterspell or an answer by its
    census entry, and a DRAFT list is out of the census.

THE SIX §0z290 LEFT BLIND (§0z291)
----------------------------------
  * HEXPROOF AND SHROUD: a permanent's own keyword is generated
    (`_evasion.HEXPROOF`) and the pod's targeted removal skips it
    (`opponents.untargetable`): Argothian Enchantress. The Kraken token's is
    on its own card (§0z340).
  * EARTHBEND (701.66a, Kyoshi II): the land is a creature HERE
    (`creatures`, `base_pt` 0/0, haste, X counters) and, through the
    optional `animated_lands` hook, to the pod's wrath, its spot removal and
    your own sweeper; Avatar Kyoshi gives it trample (`animation_of`) and
    hexproof. "Return it tapped" when it dies or is exiled is
    `earthbend_returns`. THE PILOT'S RULE (`earthbend_attacks`): its mana is
    not spent before combat, so it attacks. It never blocks the pod's
    attacks (your blocks read `is_creature_now`); the Island's {U} is not
    modelled.
  * STUNS (Kiora II, Valefor II-IV): `opponents.stun_body` -- the pod's body
    is tapped now and stays tapped through its controller's next untap
    step (A2's `body_tapped`); Kiora takes every body of the opponent with
    the most power, Valefor the pod's biggest body.
  * THE EDICT (The Wrath of Khan III): each opponent sacrifices a LAND, its
    least loss and the one the pod's mana can feel (`opponents.pod_edict`,
    `edict_takes`).
  * YEAR OF HELL's cards for the opponents: each draws one, into its hand.
  * CHANNEL (Boseiju, Who Endures; Otawara, Soaring City): an answer, before
    the land drop, once `channel_min_lands` (5) lands are out and a target
    it can hit is out (`channel_step`); Boseiju's opponent gets its land.
  * VALEFOR I bounces each opponent's greatest-mana-value creature
    (`opponents.bounce_greatest_mv`).

WHAT IS MODEL-BLIND OR PARTLY MODELLED (§4)
-------------------------------------------
  * Chapters on an opponent's permanents reach the pod as answers
    (`answer_chapter`, under `pod_threats`); the "until this Saga leaves"
    return is not modelled (the permanent stays gone).
  * Elspeth Conquers Death II (a tax), Fall of Gil-galad III (a fight and a
    death-draw grant), Amok Time I and Magus Sisters' fight (fights), Kraven's
    Last Hunt I's damage, the Binding of the Titans II's exile, Love Song's
    and Fall of the First's opponent's draws: the pod has no such object.
  * Granted TRAMPLE, FIRST STRIKE and DOUBLE STRIKE reach the pod's combat
    through `keyword_granted` (§0z321); a TEAM's trample is `stampede_bonus`
    (`opponents.trample_of`).
  * A shield counter (Magus Sisters) is not modelled; its 3 life is.
  * Remnant of the Rising Star's "you may pay {X}" is declined.
  * Sanctum Weaver's X mana is ONE colour, the commander's colour the hand
    wants most (green on a tie, `one_colour`, §0z322; it was W or G only);
    what the payment that taps it does not spend is lost,
    where a pilot would float it for the next spell (understates).
"""

from __future__ import annotations

import re
from dataclasses import replace

from edhmc.engine import (BaseGame, Board, Card, Permanent, Metrics, finish,
                          cleanup_step, lookahead_pick, cast_rank, can_pay,
                          choose_mode,
                          available_mana as shared_available_mana, spend,
                          engine_cfg, CRNStreams, crn_shuffle, crn_randrange,
                          make_rng, draw_is_safe, ManaUnits, play_land,
                          enter_land, after_land_enters, coloured_tap_life,
                          BASIC_LANDS, run_game)
from edhmc import engine as EN
from edhmc import opponents as OPP
from edhmc import attach as AT                    # §0z400
from edhmc import pod_decks as PD
from edhmc import pod_permanents as PP
from edhmc import pod_theft as TH
from edhmc import sagas as S
from edhmc.decks._evasion import (FOREST, LEGENDARY,
                                  CREATURE_SUBTYPES, LAND_TYPES)

NARCI = "Narci, Fable Singer"
SIGURD = "Sigurd, Jarl of Ravensthorpe"
GARNET = "Garnet, Princess of Alexandria"
DATHON = "Dathon, His Heart Open"
SEASON = "Doubling Season"
COMMANDERS = (NARCI, SIGURD, GARNET, DATHON)

ANY = frozenset("WUBRG")

# CONSTELLATION's draw, "Whenever an enchantment you control enters ... draw
# a card": Setessan Champion (and a +1/+1 counter), Eidolon of Blossoms
# ("this creature or another enchantment": itself as well, which the
# readers add), Entity Tracker's Eerie (§0z319). One tuple, read by `etb`,
# `cast_draws` and `entry_draws`, so the guard counts what the trigger draws.
CONSTELLATION_DRAWERS = ("Setessan Champion", "Eidolon of Blossoms",
                         "Entity Tracker")


# ---------------------------------------------------------------------------
# Tokens and back faces. Module constants, never mutated: a token's CARD is
# shared by every token of its kind. Each is the text that makes it, quoted.
# ---------------------------------------------------------------------------

def tok(name, p=0, t=0, types="Creature", tags=(), flying=False,
        lifelink=False, vigilance=False, indestructible=False, mana=None,
        haste=False, hexproof=False):
    return Card(name=name, types=frozenset(types.split("/")), power=p,
                toughness=t, tags=frozenset(tags) | {"token"},
                flying=flying, lifelink=lifelink, vigilance=vigilance,
                indestructible=indestructible, haste=haste, hexproof=hexproof,
                mana_ability=(mana[0], frozenset(mana[1])) if mana else None)


TREASURE = tok("Treasure", types="Artifact", tags=("treasure",),
               mana=(1, ANY))
GOLD = tok("Gold", types="Artifact", tags=("gold",), mana=(1, ANY))
FOOD = tok("Food", types="Artifact", tags=("food",))
# "Investigate. (Create a Clue token. It's an artifact with '{2},
# Sacrifice this token: Draw a card.')" -- Heaven Sent I, II (§0z299).
CLUE = tok("Clue", types="Artifact", tags=("clue",))
KNIGHT = tok("Knight token", 2, 2, tags=("knight",))       # Knights of Round
KNIGHT_VIG = tok("Knight token (vigilance)", 2, 2, tags=("knight",),
                 vigilance=True)                            # History of Benalia
MOOGLE = tok("Moogle token", 1, 2, tags=("moogle",), lifelink=True)
CHOCOBO_BIRD = tok("Bird token (Wark)", 2, 2, tags=("wark",))
MONK = tok("Human Monk token", 1, 1, mana=(1, "G"))         # "{T}: Add {G}."
SAPROLING = tok("Saproling token", 1, 1)
SOLDIER = tok("Human Soldier token", 1, 1)
MOUSE = tok("Mouse token", 1, 1)
HUMAN_WARRIOR = tok("Human Warrior token", 1, 1)
ELF_WARRIOR = tok("Elf Warrior token", 1, 1, tags=("elf",))
HUMAN = tok("Human token", 1, 1)
INSECT = tok("Insect token", 1, 1)
BEAST = tok("Beast token", 3, 3)
SPIRIT = tok("Spirit token", 1, 1)
BIRD = tok("Bird token", 1, 1, flying=True)                 # Love Song
WALL = tok("Wall token", 0, 4, types="Artifact/Creature", tags=("defender",))
AVACYN = tok("Avacyn", 8, 8, tags=("legendary",), flying=True, vigilance=True,
             indestructible=True)
HALFLING = tok("Halfling token", 1, 1)
CITIZEN = tok("Citizen token", 1, 1)
SPIDER = tok("Spider token", 2, 1)
ELF = tok("Elf token", 1, 1, tags=("elf",))                 # Down in the Valley
# The Dathon list's (§0z287), each quoting its maker:
GOBLIN_SHAMAN = tok("Goblin Shaman token", 2, 2)   # "attacks, create a Treasure"
SMAUG = tok("Smaug", 6, 6, tags=("legendary",), flying=True, haste=True)
SONG_BIRD = tok("Bird token (Song of Earendil)", 2, 2, flying=True)
ELEPHANT = tok("Elephant token", 5, 5)
DRAGON = tok("Dragon token", 6, 6, flying=True)     # The Misty Mountains Cold
ORC_ARMY = tok("Orc Army token", 0, 0, tags=("army",))
ASSASSIN = tok("Assassin token", 1, 1)  # its menace is blind (§4: by name)
KURUK_SPIRIT = tok("Spirit token (Kuruk)", 1, 1)
# The owner's Dathon list's (§0z290), each quoting its maker:
# "with hexproof": not tagged, and not needed -- the pod's spot removal never
# targets a token (`opponents.untargetable` reads a card's own hexproof).
KRAKEN = tok("Kraken token", 8, 8, hexproof=True)   # §0z340: a token can be aimed at
# The Elder Dragon War III (§0z319): "a 4/4 red Dragon creature token with
# flying".
WAR_DRAGON = tok("Dragon token (Elder Dragon War)", 4, 4, flying=True)
ROKU_DRAGON = tok("Dragon token (Roku)", 4, 4, flying=True)  # firebending 4:
                                                             # `combat_mana`

# Back faces of the flip Sagas ("Exile this Saga, then return it to the
# battlefield transformed"). Not deck-module constants: `audit_cards`
# compares a named constant with the card's FRONT face.
LIKENESS = Card(name="Likeness of the Seeker",
                types=frozenset({"Enchantment", "Creature"}), power=3,
                toughness=3)        # its blocked trigger untaps lands: blind
REMNANT = Card(name="Remnant of the Rising Star",
               types=frozenset({"Enchantment", "Creature"}), power=2,
               toughness=2, flying=True)
BRANCH = Card(name="Branch of Boseiju",
              types=frozenset({"Enchantment", "Creature"}), power=0,
              toughness=0)          # "+1/+1 for each land you control"
ARCHITECT = Card(name="Architect of Restoration",
                 types=frozenset({"Enchantment", "Creature"}), power=3,
                 toughness=4, vigilance=True)
# "{1}, {T}: Create a token that's a copy of another target nonlegendary
# creature you control, except it has haste. Sacrifice it at the beginning
# of the next end step." (`kiki_step`)
KIKI = Card(name="Reflection of Kiki-Jiki",
            types=frozenset({"Enchantment", "Creature"}), power=2,
            toughness=2)
# "Whenever you cast a spell, create a 1/1 colorless Spirit" (`on_cast`);
# its waterbend extra turn is `kuruk_waterbend`'s.
KURUK = Card(name="Avatar Kuruk", types=frozenset({"Creature"}), power=4,
             toughness=3, tags=frozenset({"legendary"}))
ETCHING = Card(name="Etching of Kumano",
               types=frozenset({"Enchantment", "Creature"}), power=2,
               toughness=2, haste=True)   # its exile clause is blind
# "Flying, trample. This creature gets +1/+1 for each card in your hand."
# Its trample is the engine's `keyword_granted` (§0z321): a token is in no
# generated set by name.
VISION = Card(name="Vision of the Unspeakable",
              types=frozenset({"Enchantment", "Creature"}), power=0,
              toughness=0, flying=True)
# "Lands you control have trample and hexproof. {T}: Add X mana of any one
# color, where X is the greatest power among creatures you control."
# (`available_mana`; the lands' keywords are blind -- no land attacks.)
KYOSHI = Card(name="Avatar Kyoshi", types=frozenset({"Creature"}), power=5,
              toughness=4, tags=frozenset({"legendary"}))
# "Firebending 4" adds {R}{R}{R}{R} until end of combat: nothing here is
# cast in combat, so it is blind. "{8}: Create a 4/4 red Dragon creature
# token with flying and firebending 4." (`roku_dragons`)
ROKU = Card(name="Avatar Roku", types=frozenset({"Creature"}), power=4,
            toughness=4, tags=frozenset({"legendary"}))
BACK_FACE = {
    "The Legend of Kyoshi": KYOSHI,
    "The Legend of Roku": ROKU,
    "Fable of the Mirror-Breaker": KIKI,
    "The Legend of Kuruk": KURUK,
    "Kumano Faces Kakkazan": ETCHING,
    "Behold the Unspeakable": VISION,
    "Azusa's Many Journeys": LIKENESS,
    "Jugan Defends the Temple": REMNANT,
    "Boseiju Reaches Skyward": BRANCH,
    "The Restoration of Eiganjo": ARCHITECT,
}

# "Whenever you cast an enchantment spell" -> (draw, may, life).
ENCHANTRESS = {
    "Sythis, Harvest's Hand": (1, False, 1),
    "Enchantress's Presence": (1, False, 0),
    "Satyr Enchanter": (1, False, 0),
    "Mesa Enchantress": (1, True, 0),
    "Verduran Enchantress": (1, True, 0),
    "Argothian Enchantress": (1, False, 0),
    # "Whenever you cast an enchantment spell, you gain 1 life." Its cost
    # reduction is `cost_of`'s.
    "Herald of the Pantheon": (0, False, 1),
}

# THE LAND AURAS (§0z290): "Whenever enchanted land is tapped for mana, its
# controller adds an additional" {G} (Wild Growth), "one mana of the chosen
# color" (Utopia Sprawl, "Enchant Forest"), "one mana of any color" (Fertile
# Ground). The kind of the extra unit.
AURAS = {
    "Wild Growth": "G",
    "Utopia Sprawl": "chosen",
    "Fertile Ground": "any",
    # §0z296, candidates for Mystic Remora's slot: "an additional {G}"
    # (Wolfwillow Haven; its "{4}{G}, Sacrifice this Aura: Create a 2/2
    # green Wolf" is not modelled) and "an additional {G}{G}" (Overgrowth):
    # a unit per symbol.
    "Wolfwillow Haven": "G",
    "Overgrowth": "GG",
}

# HELD, NEVER CAST (§0z290). The pod's machinery reads a counterspell's and
# an answer's clause from the census (`_removal.COUNTERS`, `INTERACTION`),
# and the census reads only `registry.POD_DECKS`; a card it has not read
# would be a blank that spends mana. The owner's Dathon list was promoted
# into the census (§0z313), so its three are read now: each of these is
# held only while the census has no entry for it (`census_blind`).
CENSUS_BLIND = frozenset({"Arcane Denial", "Swan Song", "Cyclonic Rift"})

# THE CHANNEL LANDS (§0z291): name -> (the channel cost, the piece types its
# target can be, whether the opponent gets a land). Boseiju's "nonbasic land"
# is not a piece type; Otawara's four types are every piece type.
CHANNEL = {
    "Boseiju, Who Endures": ({"gen": 1, "G": 1},
                             frozenset({"Artifact", "Enchantment"}), True),
    "Otawara, Soaring City": ({"gen": 3, "U": 1},
                              frozenset(OPP.PIECE_TYPES), False),
}


def copy_of(card):
    """A token copy of `card`. "If a permanent ... is a copy of the back face
    of a ... double-faced object, the mana value of the copy is 0" (202.3b,
    §0z400)."""
    made = EN.token_of(card)
    if card.name in {b.name for b in BACK_FACE.values()}:
        made = replace(made, cost={})
    return made


def subtypes(card) -> frozenset:
    """A card's creature subtypes from the generated table; a token's from
    its tags."""
    got = set(CREATURE_SUBTYPES.get(card.name, ()))
    for t in ("knight", "moogle", "elf"):
        if t in card.tags:
            got.add(t.capitalize())
    return frozenset(got)


# §0z290: THE DRAWS A CHAPTER FORCES, read from its generated text -- an
# UPPER bound ("if you do" and "may" are counted, a conditional is counted as
# met), which only makes the pilot's guard more cautious. "Draw cards equal
# to the greatest power among ..." is read as your creatures' greatest power.
# §0z322: five to seven too -- Heaven Sent III's "draw seven cards" read as
# none, so the guards never saw a mandatory seven.
_DRAW_N = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
           "six": 6, "seven": 7, "that many": 2}
_DRAW_RE = re.compile(r"\bdraws? (a|one|two|three|four|five|six|seven|"
                      r"that many) cards?\b")


def chapter_draws(g, card, n) -> int:
    if not S.is_saga(card):
        return 0
    text = S.chapters(card).get(n, "").lower()
    k = sum(_DRAW_N[m.group(1)] for m in _DRAW_RE.finditer(text))
    if "draw cards equal to the greatest power" in text:
        k += max((g.power_of(p) for p in g.creatures()), default=0)
    return k


class SagaGame(BaseGame):

    def __init__(self, deck, commander, cfg, seed):
        self.cfg = cfg = engine_cfg(cfg)
        # THE OWNER'S ADOPTION, 2026-12-05 (§0z303): a reserve of ten for
        # this engine's draw guards, where the shared default is five
        # (§0z42). This engine's lists draw past their library (§0z294);
        # +0.0104 / +0.0089 at T20 on two blocks over five, on top of the
        # late land drop. A shared knob, so set here, as azusa sets its
        # own: a cfg that names it still wins (the sweeps, `--cfg`).
        cfg.setdefault("decking_reserve", 10)
        self.rng = make_rng(seed, cfg)
        self.crn = CRNStreams(seed)                 # §0z17
        self.library = list(deck)
        self.rng.shuffle(self.library)
        self.hand: list[Card] = []
        self.board: Board = Board()
        self.graveyard: list[Card] = []
        self.exile: list[Card] = []
        self.commander = commander
        self.commander_cast = False
        self.commander_tax = 0
        self.turn = 0
        self.land_drops = 1
        self.land_drops_used = 0
        self.spells_this_turn = 0
        self.in_draw_step = False
        self.held: list = []                        # §0z98
        self.lore: dict = {}                        # edhmc.sagas
        # Until-end-of-turn effects, ended at the cleanup step (514.2).
        self.eot: dict = {}                         # id(perm) -> [p, t]
        self.flying_eot: set = set()
        # Trample, first strike, double strike granted until end of turn, by
        # id (`keyword_granted`, `opponents.keyword_granted`, §0z321).
        self.keywords_eot: dict = {}
        self.lifelink_eot: set = set()
        self.vigilance_eot: set = set()
        self.indestructible_eot: set = set()
        self.stampede_bonus = 0                     # TEAM trample this turn
        self.mog_copies = 0                         # Good King Mog II, III
        self.fenrir_next = 0                        # Summon: Fenrir II
        self.extra_land_turn = 0                    # Azusa's Many Journeys I
        # Lasting grants.
        self.indestructible_counters: set = set()   # Knights of Round V
        self.tinuviel: dict = {}                    # id(saga) -> perm
        self.freyalise_until = 0                    # your turn it ends on
        self.valley: set = set()                    # id(saga): its landfall
        self.attacked = False
        self.boasted = False
        # The Dathon list (§0z287).
        self.floating: list = []                    # "Add {R}": this phase only
        self.hasty: set = set()                     # copies "with haste"
        self.exhausted: set = set()                 # "only once" (§0z393)
        self.turns_waterbent = 0                    # Avatar Kuruk's
        self.sac_at_end: list = []                  # Kiki-Jiki's copies
        self.reflections: set = set()               # The Apprentice's Folly
        self.mutants: set = set()                   # Vault 87
        self.flying_counters: set = set()           # Song of Earendil III
        self.hidden_ones = False                    # Origin of the Hidden Ones III
        # The owner's Dathon list (§0z290).
        self.aura_colour: dict = {}                 # id(Utopia Sprawl) -> colour
        self.khan_mark = None                       # Wrath of Khan I's target
        self.borrowed: list = []                    # (perm, o, body, base)
        self.held_back: dict = {}                   # There and Back I, by Saga
        self.islands: dict = {}                     # Kyoshi II's, id -> land
        self.age: dict = {}                         # id(Mystic Remora) -> age
        self.remora_owed = 0                        # draws, collected in upkeep
        self.remora_pending: dict = {}              # seat -> its own turn's
        self.playable: list = []                    # The Legend of Roku I
        self.playable_until: dict = {}              # id(card) -> last turn
        # id(card) -> what put it there, for the cast counters (§0z322:
        # every cast from exile was counted as Roku's).
        self.playable_src: dict = {}
        # Every land entry, in order (`engine.enter_land` appends here when
        # an engine has it, shilgengar's §0z215): a fetchland is TWO entries,
        # itself and the land it finds, and each is a landfall (§0z322).
        self.land_entry_log: list = []
        # Summon: Esper Valigarmanda I's exiled instants and sorceries, by
        # the Saga's id (§0z319): castable on its later chapters.
        self.esper_pile: dict = {}
        self.finality: set = set()                  # id(perm): Rydia's Summon
        # §0z297: the start-of-turn batch's plan (`plan_triggers`).
        self.in_batch = False
        self.lock_plan: set = set()
        self.weaver_plan: list = []
        self.weaver_floor = 0
        self.aesir: dict = {}                       # id(saga) -> exiled card
        self.agt: dict = {}                         # id(saga) -> exiled cards
        self.spun: set = set()                      # Destiny Spinner's, a turn
        self.earthbent: dict = {}                   # id(land) -> land, 701.66a
        self.precombat = False                      # main phase 1 to combat

        cfg.setdefault("shroud_sources", ())
        # PROTECTION (§0z322): no `protection_cards` default here, so the
        # shared one stands (Heroic Intervention, `opponents.try_protect`).
        # The draft this engine was written for held no protection and set
        # it to (), which the owner's list inherited: its Heroic
        # Intervention played seed for seed as a blank.
        self.opponents, self.opp_rolls, self.counter_rolls = \
            OPP.make_pod(cfg, seed)
        OPP.init_life(self)

        self.m = Metrics({
            "damage": 0.0, "combat_damage": 0.0, "drain_damage": 0.0,
            "cards_drawn": 0, "mana_spent": 0, "mana_floated": 0,
            "stranded_mv": 0, "turn_lethal": 99, "turn_won": 99,
            "removal_eaten": 0, "ae_removal_eaten": 0, "wipes_suffered": 0,
            "countered": 0, "protected": 0, "loss_route": 0, "win_route": 0,
            "cast_test_card": 0, "test_card_turn": 99,
            "test_card_answered": 0, "test_card_removed": 0,
            "test_card_countered": 0,
            "tokens_made": 0, "life_gained": 0.0,
            "sagas_entered": 0, "lore_counters": 0, "chapters_resolved": 0,
            "final_chapters": 0, "sagas_sacrificed": 0,
        })
        self.damage_by_turn = []

    # -- the protocol hooks opponents.py asks for ---------------------------

    def response_cost(self, card):
        """`opponents._cast_response`'s hook (§0z322): a response cast on the
        pod's turn costs what `cost_of` says -- Geist of Saint Thalia's {1}
        off a noncreature spell holds there too."""
        return self.cost_of(card)

    def response_pay(self, cost, dry=False, now=False) -> bool:
        """Pay `cost` with mana held up through the pod's turn (§0z134).
        ONLY called under `pod_responses`."""
        return self.can_afford(cost) if dry else self.pay(cost)

    def flying_granted(self, perm) -> bool:
        return id(perm) in self.flying_eot or id(perm) in self.flying_counters

    def hexproof_granted(self, perm) -> bool:
        """Avatar Kyoshi: "Lands you control have trample and hexproof." """
        return perm.card.is_land and self.has(KYOSHI.name)

    def indestructible_granted(self, perm) -> bool:
        if id(perm) in self.indestructible_counters \
                or id(perm) in self.indestructible_eot:
            return True
        return any(t is perm and any(id(q) == s for q in self.board)
                   for s, t in self.tinuviel.items())

    def keyword_granted(self, perm, kw) -> bool:
        """`opponents.keyword_granted`'s hook (§0z321): a keyword a chapter
        granted until end of turn, and VISION OF THE UNSPEAKABLE's own
        trample ("Flying, trample") -- a token, so in no generated set."""
        if kw in self.keywords_eot.get(id(perm), ()):
            return True
        if kw == "trample" and perm.card.name == REMNANT.name and self.remnant_on():
            # "As long as you control five or more modified creatures, ...
            # gets +5/+5 and has trample" -- the +5/+5 was `bonus`'s, the
            # trample nobody's (§0z322).
            return True
        return kw == "trample" and perm.card.name == VISION.name

    def remnant_on(self) -> bool:
        """REMNANT OF THE RISING STAR's "five or more modified creatures"
        (one reading for its +5/+5 and its trample, §0z322)."""
        # "Equipment, Auras you control, and counters are modifications"
        # (§0z400: only +1/+1 counters were counted).
        worn = AT.hosts(self)
        other = (self.flying_counters | self.indestructible_counters
                 | self.finality)
        return sum(1 for q in self.creatures() if q.counters > 0
                   or id(q) in other or id(q) in worn) >= 5

    def cant_be_blocked(self) -> list:
        """AVATAR KURUK's Spirits: "can't block or be blocked by non-Spirit
        creatures" (§0z389). A Spirit of the pod's is not told apart."""
        if self.board.names.get(KURUK_SPIRIT.name):
            return [p for p in self.board
                    if p.card.name == KURUK_SPIRIT.name]
        return []

    def cant_block(self, perm) -> bool:
        """`opponents.your_blockers`' hook (§0z322): AVATAR KURUK's Spirits,
        "This token can't block or be blocked by non-Spirit creatures" --
        no body of the pod is a Spirit, so they never block."""
        return perm.card.name == KURUK_SPIRIT.name

    def reach_granted(self, perm) -> bool:
        """`opponents.reach_of`'s hook (§0z322): BRANCH OF BOSEIJU's
        "Reach", a back face, in no generated set by name."""
        return perm.card.name == BRANCH.name

    def grant(self, perm, *kws):
        """"Target creature gains <keywords> until end of turn"."""
        if perm is not None:
            self.keywords_eot.setdefault(id(perm), set()).update(kws)
            self.m["keywords_granted"] += len(kws)

    def grants_vigilance(self, perm) -> bool:
        return id(perm) in self.vigilance_eot

    def lifelink_of(self, perm) -> bool:
        return bool(perm.card.lifelink) or id(perm) in self.lifelink_eot

    # -- characteristics ------------------------------------------------------

    def creatures(self):
        # An EARTHBENT land (701.66a, §0z291) is a creature here; the pod's
        # `is_creature_now` never broadens, so its wrath, its spot removal
        # and your own sweeper read it through `animated_lands`.
        return [p for p in self.board if OPP.is_creature_now(self, p)
                or id(p) in self.earthbent]

    def animated_lands(self, targeted=False):
        """`opponents.animated_lands`'s hook: the earthbent lands on the
        battlefield -- not, for a targeted spell, while Avatar Kyoshi gives
        "Lands you control ... hexproof"."""
        if not self.earthbent or (targeted and self.has(KYOSHI.name)):
            return []
        return [p for p in self.board if id(p) in self.earthbent]

    def animation_of(self, perm):
        """`opponents.trample_of`'s optional hook: an earthbent land has
        trample while Avatar Kyoshi says "Lands you control have trample"."""
        if id(perm) in self.earthbent and self.has(KYOSHI.name):
            return {"trample": True}
        return None

    def earthbend(self, n):
        """EARTHBEND N (701.66a): "Target land you control becomes a 0/0 land
        creature with haste in addition to its other types. Put N +1/+1
        counters on it. When that land dies or is put into exile, return it
        to the battlefield tapped under your control." The land: untapped,
        not earthbent, no Aura, a basic first. N 0 kills it (704.5f) and it
        returns tapped: a tapped land is chosen then, and it only taps."""
        lands = [p for p in self.board if p.card.is_land
                 and not EN.fetch_waits(self, p.card)]
        if not lands:
            return None
        aura = AT.hosts(self)
        if n <= 0:
            land = min(lands, key=lambda p: (not p.tapped,
                                             id(p) in self.earthbent))
            land.tapped = True
            self.m["earthbend_zero"] += 1
            return land
        land = min(lands, key=lambda p: (p.tapped, id(p) in self.earthbent,
                                         id(p) in aura,
                                         p.card.name not in BASIC_LANDS))
        self.earthbent[id(land)] = land
        self.add_counters(land, n)
        self.m["earthbends"] += 1
        self.m["earthbend_counters"] += n
        return land

    def earthbend_returns(self):
        """"When that land dies or is put into exile, return it to the
        battlefield tapped": asked at the start of your turn and after
        combat, where it can have died (a bounced land stays in hand)."""
        for k, land in list(self.earthbent.items()):
            if any(q is land for q in self.board):
                continue
            del self.earthbent[k]
            if k in self.spun:                 # Destiny Spinner's: it is dead
                continue
            if self.take(self.graveyard, land.card) \
                    or self.take(self.exile, land.card):
                self.put_land(land.card, tapped=True)
                self.m["earthbend_returns"] += 1

    def base_pt(self, perm):
        c = perm.card
        if id(perm) in self.earthbent:
            return 0, 0                                # "a 0/0 land creature"
        if c.name == BRANCH.name:
            n = sum(1 for p in self.board if p.card.is_land)
            return n, n
        if c.name == VISION.name:
            return len(self.hand), len(self.hand)
        if perm.is_token:
            return perm.base_p, perm.base_t
        return c.power, c.toughness

    def bonus(self, perm):
        p, t = self.eot.get(id(perm), (0, 0))
        if perm.card.name == REMNANT.name and self.remnant_on():
            p, t = p + 5, t + 5          # "five or more modified creatures"
        if "Enchantment" in perm.card.types and perm.card.is_creature:
            # WEAVER OF HARMONY: "Other enchantment creatures you control get
            # +1/+1." (Asked only of a creature: `power_of`'s callers.)
            w = self.count("Weaver of Harmony") - (
                perm.card.name == "Weaver of Harmony")
            if w > 0:
                p, t = p + w, t + w
        return p, t

    def power_of(self, perm):
        b, _ = self.base_pt(perm)
        return b + perm.counters + self.bonus(perm)[0]

    def toughness_of(self, perm):
        _, b = self.base_pt(perm)
        return b + perm.counters + self.bonus(perm)[1]

    def on_board(self, name) -> "Permanent | None":
        for p in self.board:
            if p.card.name == name:
                return p
        return None

    def commander_perm(self, name=None):
        """The commander on the battlefield, if it is `name` (any name when
        None) -- a commander's text is read only while it is there."""
        if name is not None and self.commander.name != name:
            return None
        for p in self.board:
            if p.card is self.commander:
                return p
        return None

    # -- zones ----------------------------------------------------------------

    def take(self, zone, card) -> bool:
        """Remove `card` from `zone` BY IDENTITY."""
        for i, c in enumerate(zone):
            if c is card:
                zone.pop(i)
                return True
        return False

    def make_permanent(self, card, sick=True, tapped=False, is_token=False,
                       counters=0):
        perm = Permanent(card=card, sick=sick, tapped=tapped,
                         is_token=is_token, counters=counters,
                         base_p=card.power, base_t=card.toughness)
        self.board.append(perm)
        self.held.append(perm)
        return perm

    def may_draw(self, n=1) -> bool:
        """An OPTIONAL draw (§0z42), and the pacing pilot's (`paced`)."""
        if not draw_is_safe(self, n):
            self.m["draws_declined"] += 1
            return False
        if not self.paced(n):
            self.m["draws_paced"] += 1
            return False
        self.draw(n)
        return True

    def mill(self, n):
        for _ in range(min(int(n), len(self.library))):
            self.graveyard.append(self.library.pop())
        self.m["milled"] += n

    # -- life -----------------------------------------------------------------

    def gain_life(self, amount, source=""):
        if amount <= 0:
            return
        self.your_life += amount
        self.m["life_gained"] += amount

    def lose_life(self, n):
        self.your_life -= n           # 0 or less loses at once (704.5a, §0z340)

    # -- mana -----------------------------------------------------------------

    def available_mana(self, sacrificial=True):
        """The shared pool, plus SANCTUM WEAVER ("{T}: Add X mana of any one
        color, where X is the number of enchantments you control"), SONG OF
        FREYALISE I/II ("creatures you control gain '{T}: Add one mana of
        any color'") -- and, only when `sacrificial`, Treasures and Gold."""
        units = shared_available_mana(self)
        extra, owners, weights = [], [], []
        keep = [i for i, o in enumerate(units.owners)
                if sacrificial or o is None
                or not (o.card.tags & {"treasure", "gold"})]
        base = [units[i] for i in keep]
        b_owners = [units.owners[i] for i in keep]
        if self.freyalise_until > self.turn:
            # SONG OF FREYALISE: "creatures you control gain '{T}: Add one
            # mana of any color'", a mana creature too (§0z400).
            base = [ANY if o is not None and o.card.mana_ability
                    and OPP.is_creature_now(self, o) else u
                    for u, o in zip(base, b_owners)]
        b_weights = [units.weights[i] for i in keep]
        for land in self.islands.values():
            # "That land becomes an Island in addition to its other types":
            # one of its units may be {U} (§0z400).
            for i, o in enumerate(b_owners):
                if o is land:
                    base[i] = base[i] | {"U"}
                    break
        n_ench = sum(1 for p in self.board
                     if "Enchantment" in p.card.types)
        song = self.freyalise_until > self.turn
        # "any ONE color": the commander's colour the hand wants most, green
        # on a tie (`one_colour`, Avatar Kyoshi's rule). §0z322: it was W or
        # G only -- the green-white draft's -- so in the Dathon list the
        # Weaver never paid a {U} or an {R}. `weaver_colour_legacy` True
        # restores it.
        if self.cfg.get("weaver_colour_legacy", False):
            want = EN.hand_colour_demand(self)
            weave = frozenset("W" if want.get("W", 0) > want.get("G", 0)
                              else "G")
        else:
            weave = self.one_colour()
        for p in self.board:
            if p.tapped or p.sick or not OPP.is_creature_now(self, p):
                continue
            if p.card.name == "Sanctum Weaver":
                extra += [weave] * n_ench
                owners += [p] * n_ench
                weights += [(2, 0, 0)] * n_ench
            elif p.card.name == KYOSHI.name:
                # AVATAR KYOSHI: "{T}: Add X mana of any one color, where X
                # is the greatest power among creatures you control."
                x = max((self.power_of(q) for q in self.creatures()),
                        default=0)
                one = self.one_colour()
                extra += [one] * x
                owners += [p] * x
                weights += [(2, 0, 0)] * x
            elif song and not p.card.mana_ability:
                extra.append(ANY)
                owners.append(p)
                weights.append((3, 0, self.power_of(p)))
        # THE LAND AURAS (§0z290): a second unit owned by the enchanted land,
        # as Crypt Ghast's is -- tapping the land spends both.
        if self.attached:
            self.prune_auras()
            for a in self.board:
                land = AT.host_of(self, a)
                kind = AURAS.get(a.card.name)
                if kind is None or land is None or land.tapped:
                    continue
                if kind == "any":
                    add = [ANY]
                elif kind == "chosen":
                    add = [frozenset(self.aura_colour.get(id(a), "G"))]
                else:
                    add = [frozenset(c) for c in kind]   # a unit a symbol
                extra += add
                owners += [land] * len(add)
                weights += [(0, 0, 0)] * len(add)
        # FLOATING MANA, first: a chapter's "Add {R}" (§0z287), spent before
        # anything is tapped, gone when the phase ends (`empty_pool`). No
        # owner -- `spend` taps nothing for it; `pay_from` removes it.
        if self.earthbent and self.precombat \
                and self.cfg.get("earthbend_attacks", True):
            # THE PILOT'S RULE (§0z291): an earthbent land that can attack
            # is not tapped for mana before combat -- the greedy main phase
            # tapped it on 9 turns in 10, and it never swung.
            keep = [i for i, o in enumerate(b_owners)
                    if not (o is not None and id(o) in self.earthbent
                            and self.power_of(o) > 0)]
            base = [base[i] for i in keep]
            b_owners = [b_owners[i] for i in keep]
            b_weights = [b_weights[i] for i in keep]
            keep = [i for i, o in enumerate(owners)
                    if not (o is not None and id(o) in self.earthbent
                            and self.power_of(o) > 0)]
            extra = [extra[i] for i in keep]
            owners = [owners[i] for i in keep]
            weights = [weights[i] for i in keep]
        if self.earthbent:
            # An earthbent land attacks: tapped for mana last, as a mana
            # creature is (`engine.tap_reluctance`'s tier 2).
            b_weights = [(2, w[1], self.power_of(o))
                         if o is not None and id(o) in self.earthbent else w
                         for w, o in zip(b_weights, b_owners)]
            weights = [(2, w[1], self.power_of(o))
                       if o is not None and id(o) in self.earthbent else w
                       for w, o in zip(weights, owners)]
        if self.cfg.get("nesting_when", "main1") == "spare":
            # NESTING GROUNDS kept for its move (§0z304): tapped for mana
            # after every other land and rock, as Ancient Tomb is
            # (`engine.PAINFUL_RANK`), so it is untapped in main phase 2
            # exactly when the turn's mana was spare.
            b_weights = [(EN.PAINFUL_RANK, w[1], w[2])
                         if o is not None and o.card.name == "Nesting Grounds"
                         else w for w, o in zip(b_weights, b_owners)]
        k = len(self.floating)
        return ManaUnits(list(self.floating) + base + extra,
                         [None] * k + b_owners + owners,
                         [(-1, 0, 0)] * k + b_weights + weights,
                         surplus=units.surplus)

    def one_colour(self):
        """"Any one color": the commander's colour the hand wants most,
        green on a tie -- Avatar Kyoshi's and, since §0z322, Sanctum
        Weaver's."""
        want = EN.hand_colour_demand(self)
        cols = sorted(set(self.commander.cost) - {"gen"}) or ["G"]
        return frozenset(max(cols, key=lambda c: (want.get(c, 0), c == "G")))

    def prune_auras(self):
        """704.5m: an Aura attached to nothing is put into its owner's
        graveyard -- the land it enchanted has left."""
        AT.drop_auras(self)

    def aura_target(self, card):
        """The land a land Aura enchants: untapped first (its mana is there
        this turn), then one no Aura enchants, then a basic. Utopia Sprawl:
        a Forest. None: the Aura has no legal target and is not cast."""
        taken = AT.hosts(self)
        pool = [p for p in self.board if p.card.is_land
                and not EN.fetch_waits(self, p.card)
                and (card.name != "Utopia Sprawl"
                     or "Forest" in EN.land_types_now(self, p.card))]
        if not pool:
            return None
        return min(pool, key=lambda p: (p.tapped, id(p) in taken,
                                        p.card.name not in BASIC_LANDS))

    def sprawl_colour(self):
        """Utopia Sprawl: "As this Aura enters, choose a color" -- the one the
        battlefield has fewest land sources of, the hand's demand on a tie."""
        want = EN.hand_colour_demand(self)
        cols = sorted(set(self.commander.cost) - {"gen"}) or ["G"]

        def sources(c):
            return sum(1 for p in self.board
                       if p.card.is_land and c in p.card.produces)
        return min(cols, key=lambda c: (sources(c), -want.get(c, 0), c))

    def cost_of(self, card):
        """What `card` costs to cast now (§0z290). HERALD OF THE PANTHEON:
        "Enchantment spells you cast cost {1} less to cast." CLOUD KEY, the
        type it was given (§0z304). BLASPHEMOUS
        ACT: "This spell costs {1} less to cast for each creature on the
        battlefield" -- the pod's too, lorehold's rule (§0z153).
        GEIST OF SAINT THALIA and LONGSHOT, a noncreature spell (§0z319)."""
        cost = card.cost
        red = 0
        if "Enchantment" in card.types:
            red += self.count("Herald of the Pantheon")
        # CLOUD KEY (§0z304): "As this artifact enters, choose artifact,
        # creature, enchantment, instant, or sorcery. Spells you cast of the
        # chosen type cost {1} less to cast." The choice is the pilot's,
        # `cloud_key_type` ("Enchantment", the owner's).
        if self.cfg.get("cloud_key_type", "Enchantment") in card.types:
            red += self.count("Cloud Key")
        # GEIST OF SAINT THALIA and LONGSHOT, REBEL BOWMAN (§0z319):
        # "Noncreature spells you cast cost {1} less to cast." Lorehold's
        # Longshot rule (`lorehold.reduce_cost`), the same reading.
        if not card.is_creature:
            red += (self.count("Geist of Saint Thalia")
                    + self.count("Longshot, Rebel Bowman"))
        if card.name == "Blasphemous Act":
            red += min(9, len(self.creatures()) + OPP.pod_creatures(self))
        if red and cost.get("gen", 0):
            cost = dict(cost)
            cost["gen"] = max(0, cost["gen"] - red)
        return cost

    def empty_pool(self):
        """Mana empties between steps and phases (CR 106.4, 500.5)."""
        self.m["floating_lost"] += len(self.floating)
        self.floating = []

    def add_mana(self, colours, n=1):
        """A chapter's "Add {R}": `n` units of `colours`, floating."""
        self.floating += [frozenset(colours)] * n
        self.m["chapter_mana"] += n

    def pay_from(self, cost, units, idx):
        k = 0
        while k < len(units) and k < len(self.floating) \
                and units.owners[k] is None:
            k += 1
        for i in sorted((i for i in idx if i < k), reverse=True):
            del self.floating[i]               # floating mana, spent
        lost = coloured_tap_life(self, cost, idx, units)
        spend(self, idx, units)
        # "Add X mana": what this payment does not use stays in the pool
        # until the phase ends (106.4, §0z400).
        done = set()
        for i in idx:
            src = units.owners[i]
            if src is None or id(src) in done or src.card.name not in (
                    "Sanctum Weaver", KYOSHI.name):
                continue
            done.add(id(src))
            self.floating += [units[j] for j, o in enumerate(units.owners)
                              if o is src and j not in idx]
        if lost:
            self.lose_life(lost)
        # A spent Treasure or Gold is sacrificed with its mana.
        for p in [p for p in self.board if p.tapped and p.is_token
                  and p.card.tags & {"treasure", "gold"}]:
            self.board.remove(p)

    def pool_for(self, cost):
        """The pool that pays `cost`: without the sacrificial tokens when
        that is enough."""
        units = self.available_mana(sacrificial=False)
        idx = can_pay(cost, units)
        if idx is not None:
            return units, idx
        units = self.available_mana(sacrificial=True)
        return units, can_pay(cost, units)

    def pay(self, cost) -> bool:
        units, idx = self.pool_for(cost)
        if idx is None:
            return False
        self.pay_from(cost, units, idx)
        return True

    def can_afford(self, cost) -> bool:
        return self.pool_for(cost)[1] is not None

    # -- tokens and counters ------------------------------------------------

    def tokens(self, card, n=1, tapped=False, hasty=False):
        """`n` tokens of `card` -- a token's own card, or a COPY of a card
        (Kiki-Jiki, The Apprentice's Folly), which enters as that card does:
        its ETB, constellation, a Saga's lore (`etb`)."""
        made = []
        # DOUBLING SEASON (candidate, §0z388): "If an effect would create one
        # or more tokens under your control, it creates twice that many".
        k = self.season(int(n))
        self.m["season_tokens"] += k - int(n)
        for _ in range(k):
            old = None
            if "legendary" in card.tags and self.has(card.name):
                # THE LEGEND RULE, 704.5j (§0z322): the token IS created,
                # then one of the two goes to the graveyard -- a death, so
                # Smaug's "When Smaug dies, create fourteen Treasure tokens"
                # triggers. It was never made (no switch since Stage 3.4,
                # §0z335). The new one is kept (no damage on it, haste for
                # this turn's attack).
                old = next(p for p in self.board if p.card.name == card.name)
            perm = self.make_permanent(card, sick=True, tapped=tapped,
                                       is_token=True)
            if old is not None:
                self.board.remove(old)
                self.m["legend_rule_deaths"] += 1
                if old.card.is_creature:
                    self.on_creature_death(1, old)
            made.append(perm)
            self.m["tokens_made"] += 1
            if hasty:
                self.hasty.add(id(perm))
            self.etb(perm)
        return made

    def copy_token(self, saga_ok=True):
        """"Create a token that's a copy of target [non-Saga] token you
        control": the best creature token by power and toughness, else a
        Treasure, Gold or Food. Never a legendary one (the copy would die
        to the legend rule)."""
        pool = [p for p in self.board if p.is_token
                and "legendary" not in p.card.tags
                and (saga_ok or not S.is_saga(p.card))]
        if not pool:
            return []
        # By what the COPY gets -- the copiable size (`base_pt`), not the
        # counters and pumps on the original (§0z322: a 1/1 with three
        # counters was copied over a 2/2, and the copy came out 1/1).
        best = max(pool, key=lambda p: (p.card.is_creature,
                                        sum(self.base_pt(p)),
                                        "treasure" in p.card.tags))
        self.m["tokens_copied"] += 1
        return self.tokens(copy_of(best.card), 1)

    def best_creature(self, exclude=None, among=None):
        """The creature a "+1/+1 counter on target creature" goes on: the
        greatest power, the commander first on a tie."""
        pool = [p for p in (among if among is not None else self.creatures())
                if p is not exclude]
        if not pool:
            return None
        return max(pool, key=lambda p: (self.power_of(p),
                                        p.card is self.commander,
                                        not p.is_token))

    def best_creatures(self, k):
        out = []
        for _ in range(k):
            b = self.best_creature(among=[p for p in self.creatures()
                                          if not any(p is q for q in out)])
            if b is None:
                break
            out.append(b)
        return out

    def season(self, n) -> int:
        return n * 2 ** self.count(SEASON)

    def effect_counters(self, n) -> int:
        """DOUBLING SEASON (candidate, §0z388): "If an effect would put one or
        more counters on a permanent you control, it puts twice that many of
        those counters on that permanent instead." Every +1/+1 counter
        (`add_counters`) and every lore counter an effect puts
        (`sagas.effect_counters` has which)."""
        k = self.season(n)
        self.m["season_counters"] += k - n
        return k

    def add_counters(self, perm, n):
        if perm is None or n <= 0:
            return
        n = self.effect_counters(n)
        perm.counters += n
        self.m["plus_counters"] += n

    def pump(self, perm, p, t):
        if perm is None:
            return
        cur = self.eot.setdefault(id(perm), [0, 0])
        cur[0] += p
        cur[1] += t

    def pump_team(self, p, t, other=None, pred=None):
        for q in self.creatures():
            if q is other or (pred is not None and not pred(q)):
                continue
            self.pump(q, p, t)

    def proliferate(self):
        """"Choose any number of permanents and/or players, then give each
        another counter of each kind already there." Every Saga
        (`proliferate_sagas`) and every creature with +1/+1 counters."""
        self.m["proliferates"] += 1
        # EZURI: "Whenever you proliferate, draw a card." Mandatory.
        for _ in range(self.count("Ezuri, Stalker of Spheres")):
            self.draw(1)
            self.m["ezuri_draws"] += 1
        for q in self.creatures():
            if q.counters > 0:
                self.add_counters(q, 1)
        if self.cfg.get("proliferate_sagas", True):
            S.prune(self)
            for s in S.sagas(self):
                if self.result is not None:
                    return
                if S.lore_of(self, s) > 0 and self.proliferate_takes(s):
                    S.put_lore(self, s, 1)

    def proliferate_takes(self, saga) -> bool:
        """"Choose any number": a Saga proliferate grows (§0z322). Dathon's
        sink's choices (`dathon_skips`: not a creature Saga, nor one the
        counter would end, under `dathon_skip`) and §0z42's guard on the
        draws its chapter forces (701.34a: "choose any number"). No switch
        since Stage 3.4 (§0z335)."""
        return (not self.dathon_skips(saga)
                and self.draws_ok(self.lore_draws(saga, self.season(1))))

    # -- entering -----------------------------------------------------------

    def creature_entered(self, perm):
        """Summon: Fenrir II -- handled at the cast. Nothing else here reads a
        creature entering yet."""
        return None

    def enter_permanent(self, card, tapped=False):
        """A nonland permanent card onto the battlefield."""
        perm = self.make_permanent(card, sick=True, tapped=tapped)
        return self.etb(perm)

    def etb(self, perm):
        """What a permanent entering does, card or token copy alike: its own
        ETB by name, constellation, and a Saga's lore counters (714.3a)."""
        card = perm.card
        if card.is_creature:
            self.creature_entered(perm)
        if card.name == "Ezuri, Stalker of Spheres":
            # "you may pay {3}. If you do, proliferate twice."
            if self.pay({"gen": 3}):
                self.m["ezuri_etb"] += 1
                self.proliferate()
                self.proliferate()
        if card.name == "Wood Elves":
            # "search your library for a Forest card, put that card onto the
            # battlefield" -- untapped by the land's own rule (§0z322).
            self.fetch_land(lambda c: c.name in FOREST, to="battlefield",
                            tapped=None)
        if card.name in ("Exploration", "Dryad of the Ilysian Grove"):
            # It enters in the main phase: this turn's extra drop is open
            # now (§0z296), as Azusa's Many Journeys I's is. Dryad's is the
            # same clause (§0z319).
            self.land_drops += 1
            self.land_step(every_drop=False)
        if card.name == "Eternal Witness":
            # "When this creature enters, you may return target card from
            # your graveyard to your hand." `return_pick` (§0z298).
            best = self.return_pick(list(self.graveyard))
            if best is not None:
                self.take(self.graveyard, best)
                self.hand.append(best)
                self.m["witness_returns"] += 1
        if card.name == "Pia, Aether Ascetic":
            # "When Pia enters, you may discard a card. If you do, search
            # your library for an enchantment card, reveal it, put it into
            # your hand, then shuffle." The worst card for the want order's
            # best enchantment.
            gone = _worst(self)
            if gone is not None and any(c.is_enchantment
                                        for c in self.library):
                _discard(self, gone)
                got = EN.best_where(self.library,
                                    lambda pool: EN.want_best(self, pool),
                                    lambda c: c.is_enchantment)
                self.take(self.library, got)
                self.hand.append(got)
                crn_shuffle(self, "pia", self.library)
                self.m["pia_tutors"] += 1
        if "Enchantment" in card.types:
            # CONSTELLATION. Setessan Champion: "+1/+1 counter on this
            # creature and draw a card". Eidolon of Blossoms: "this creature
            # or another enchantment" -- itself too.
            # ENTITY TRACKER (§0z319): "Eerie -- Whenever an enchantment
            # you control enters ..., draw a card." Not itself: it is no
            # enchantment.
            for q in [q for q in self.board
                      if q.card.name in CONSTELLATION_DRAWERS]:
                if q.card.name == "Setessan Champion":
                    self.add_counters(q, 1)
                self.draw(1)
                self.m["constellation_draws"] += 1
            for q in [q for q in self.board
                      if q.card.name == "Composer of Spring"]:
                if self.result is not None:
                    break
                self.composer(q)
        if S.is_saga(card):
            chosen = (self.read_ahead_pick(card)
                        if S.read_ahead(card) else None)
            S.enter(self, perm, chosen)
        if card.is_creature:
            self.rising_star(perm)
        return perm

    def read_ahead_pick(self, card) -> int:
        """Read ahead's chapter: `read_ahead_start` (1) for every Saga but
        THE ELDER DRAGON WAR (§0z319), whose chapter I ("2 damage to each
        creature and each opponent") kills your own small creatures too. The
        pilot's rule (`elder_war_start`, "auto"): chapter I when it kills at
        least as many of the pod's bodies as of your creatures, else II (a
        rummage, then the Dragon). A number forces that chapter."""
        start = self.cfg.get("read_ahead_start", 1)
        if card.name != "The Elder Dragon War":
            return start
        rule = self.cfg.get("elder_war_start", "auto")
        if rule != "auto":
            return int(rule)
        mine = len(_war_victims(self))
        theirs = sum(1 for o in OPP.living(self)
                     for b in OPP.pod_bodies(self, o) if b.toughness <= 2)
        return 1 if theirs >= mine else 2

    # -- lands ----------------------------------------------------------------

    def play_card_trigger(self, card):
        """`engine.play_land`'s hook: nothing here triggers on a play."""
        return None

    def composer(self, q):
        """COMPOSER OF SPRING (§0z319): "Constellation -- Whenever an
        enchantment you control enters, you may put a land card from your
        hand onto the battlefield tapped. If you control six or more
        enchantments, instead you may put a creature or land card from your
        hand onto the battlefield tapped."

        The pilot's rule (`composer_creature_mv`, 3): at six enchantments,
        the dearest creature in hand of at least that mana value (what it
        saves) whose entering forces no draw past the guard; else a land --
        but not the only land in hand while this turn's land drop is unused,
        which would put tapped a land the drop plays untapped."""
        six = sum(1 for p in self.board if "Enchantment" in p.card.types) >= 6
        if six:
            floor = self.cfg.get("composer_creature_mv", 3)
            pool = [c for c in self.hand if c.is_creature and not c.is_land
                    and c.mv >= floor and self.draws_ok(self.entry_draws(c))]
            if pool:
                card = max(pool, key=lambda c: (c.mv, c.priority))
                self.take(self.hand, card)
                self.enter_permanent(card, tapped=True)
                self.m["composer_creatures"] += 1
                return
        lands = [c for c in self.hand if c.is_land]
        if not lands or (len(lands) == 1
                         and self.land_drops_used < self.land_drops):
            return
        card = max(lands, key=self.land_rank)
        self.take(self.hand, card)
        self.put_land(card, tapped=True)
        self.m["composer_lands"] += 1

    def landfalls(self, before, mark):
        """A landfall for each land that entered since `mark` in the entry
        log -- a fetchland and the land it found, two (§0z322) -- or, under
        `fetch_two_landfalls` False, the old reading: each land on the
        battlefield now that was not in `before`, so a cracked fetch none (no
        switch since Stage 3.4, §0z335: 603.2, each land entering triggers)."""
        new = self.land_entry_log[mark:]
        del self.land_entry_log[mark:]
        # And a land that entered without `enter_land` (a modal card's land
        # face, `engine.play_land`), which the log never saw.
        seen = {id(p) for p in new}
        new += [p for p in self.board if p.card.is_land
                and id(p) not in before and id(p) not in seen]
        for p in new:
            self.landfall(p)

    def land_step(self, every_drop=True):
        before = {id(p) for p in self.board if p.card.is_land}
        mark = len(self.land_entry_log)
        # THE LEGEND OF ROKU I's lands may be played (§0z290): offered to the
        # one land rule with the hand's, and taken back if not played.
        extra = [c for c in self.playable if c.is_land]
        # §0z322: an exiled land is played BEFORE a hand land -- it is gone
        # when its window closes, a hand land waits. The shared `play_land`
        # ranks by colour and tapped only, and passed over an exiled land
        # that expired that turn (8 in 40 games, 19 hand lands left). So
        # the first drop is offered the exiled lands alone.
        # `exiled_lands_first` False is the old single offer.
        if extra and self.cfg.get("exiled_lands_first", True) \
                and self.land_drops_used < self.land_drops:
            held = [c for c in self.hand if c.is_land]
            for c in held:
                self.take(self.hand, c)
            self.hand += extra
            used = self.land_drops_used
            self.play_one_land()
            self.hand += held
            if self.land_drops_used > used and not every_drop:
                for c in extra:
                    if not self.take(self.hand, c):
                        self.take(self.playable, c)
                        self.m["roku_lands"] += 1
                self.landfalls(before, mark)
                return
        else:
            self.hand += extra
        # Every drop the turn has (Exploration, §0z296): `play_land` plays
        # one a call and returns at once when they are used. An effect that
        # grants ONE drop mid-turn plays one (`every_drop=False`): Azusa's
        # Many Journeys I played one land as it resolved and the rest at the
        # turn's land step before this loop, and it still does -- WHEN a
        # land is played is a modelling decision (§0z30), not this one's.
        while self.land_drops_used < self.land_drops:
            used = self.land_drops_used
            self.play_one_land()
            if self.land_drops_used == used or not every_drop:
                break
        for c in extra:
            if not self.take(self.hand, c):
                self.take(self.playable, c)
                self.m["roku_lands"] += 1
        self.landfalls(before, mark)

    def play_one_land(self):
        """One land drop through the shared `play_land`. TOWER FIRST
        (§0z301, `tower_first`, off by default): with a land in hand whose
        text says "You have no maximum hand size" (Reliquary Tower;
        `engine.NO_MAX_HAND_SIZE`, generated) it is the land played,
        whatever colours the others would add -- the shared rule ranks a
        land by the new colours it brings, and the Tower's {C} lost to any
        land of a missing colour. Off, the shared rule alone."""
        tower = (next((c for c in self.hand if c.is_land
                       and c.name in EN.NO_MAX_HAND_SIZE), None)
                 if self.cfg.get("tower_first", False) else None)
        if tower is None:
            play_land(self)
            return
        saved = list(self.hand)
        self.hand = [c for c in saved
                     if c is tower or not (c.is_land or c.land_face)]
        play_land(self)
        kept = {id(c) for c in self.hand}
        new = [c for c in self.hand if not any(c is s for s in saved)]
        self.hand = [c for c in saved if id(c) in kept
                     or (c is not tower and (c.is_land or c.land_face))] + new
        self.m["tower_first"] += tower not in self.hand

    def land_rank(self, card) -> float:
        """`engine.want_order`'s rank among lands: Reliquary Tower first
        under `tower_first` (§0z301), so the land a cleanup keeps
        (`cleanup_keep_lands`) is the Tower. 0 for every other land, as
        the shared default."""
        if card.name in EN.NO_MAX_HAND_SIZE and self.cfg.get("tower_first",
                                                             False):
            return 1.0
        return 0.0

    def cleanup_pick(self):
        """The card cleanup discards next (CR 514.1), for `cleanup_step`'s
        `pick`: the shared want order's worst, except a land while the hand
        holds no more than `cleanup_keep_lands` of them (§0z301). The shared
        order ranks a land the pilot is not short of BELOW every spell, so
        a hand of eight with one land threw the land away and the next
        turn's drop was missed unless a land was drawn. With 0 this is the
        shared order's tail, one card at a time -- the same cards, into the
        graveyard worst first rather than best first."""
        keep = int(self.cfg.get("cleanup_keep_lands", 0))
        order = EN.want_order(self, self.hand)
        lands = sum(1 for c in self.hand if c.is_land)
        for c in reversed(order):
            if c.is_land and lands <= keep:
                continue
            return c
        return order[-1]

    def cleanup(self) -> int:
        """Your cleanup step (CR 514.1-514.2, `engine.cleanup_step`):
        discard to seven by the shared want order, or by `cleanup_pick`
        while `cleanup_keep_lands` is set (§0z301)."""
        return cleanup_step(self, pick=(
            SagaGame.cleanup_pick
            if self.cfg.get("cleanup_keep_lands", 0) else None))

    def late_land(self, step="main") -> bool:
        """§0z182's late land drop, which this engine did not take
        (§0z301): its draws come on enchantment casts in main phase 1,
        AFTER the land step, so a land drawn there waited a turn with the
        drop unused -- and was the first card cleanup discarded. The shared
        `engine.late_land_drop` through this engine's own land step (Roku's
        lands, landfall). `saga_late_land` gates it -- True since the
        owner adopted it, 2026-12-05 (§0z303); False is the old engine --
        and the shared `late_land_drop` still turns it off."""
        if not self.cfg.get("saga_late_land", True):
            return False
        # §0z322: an exiled land (The Legend of Roku I) is a land to play
        # late too; the shared gate looks at the hand only, so with no land
        # in hand and the drop unused it never asked.
        if (self.cfg.get("exiled_lands_first", True)
                and self.cfg.get("late_land_drop", True)
                and self.result is None
                and self.land_drops_used < self.land_drops
                and not any(c.is_land or c.land_face for c in self.hand)
                and any(c.is_land for c in self.playable)):
            before = self.land_drops_used
            self.land_step(every_drop=False)
            if self.land_drops_used > before:
                self.m["late_land_drops"] += 1
                self.m["late_land_" + step] += 1
                return True
            return False
        played = EN.late_land_drop(self, SagaGame.land_step)
        if played:
            self.m["late_land_" + step] += 1
        return played

    def put_land(self, card, tapped=None):
        before = {id(p) for p in self.board if p.card.is_land}
        mark = len(self.land_entry_log)
        perm = enter_land(self, card, tapped=tapped)
        after_land_enters(self, perm)
        self.landfalls(before, mark)        # it, and what a fetch finds
        return perm

    def on_land_given(self, perm):
        self.landfall(perm)

    def landfall(self, perm):
        """A land you control entered. EVOLUTION SAGE: proliferate. SUMMON:
        FAT CHOCOBO's Bird: "+1/+0 until end of turn". DOWN IN THE VALLEY
        II: "create a 1/1 green Elf"."""
        for _ in range(self.count("Evolution Sage")):
            self.proliferate()
        for _ in range(self.count("Rydia, Summoner of Mist")):
            # RYDIA: "Landfall -- Whenever a land you control enters, you may
            # discard a card. If you do, draw a card." Fable's rule: a
            # surplus land, once five are out.
            # `draws_ok` (§0z322): the guard AND the pacing pilot, as every
            # other optional draw here asks; `draw_is_safe` alone skipped
            # the pacing.
            lands = [c for c in self.hand if c.is_land]
            if (lands and sum(1 for p in self.board if p.card.is_land) >= 5
                    and self.draws_ok(1)):
                _discard(self, lands[0])
                self.draw(1)
                self.m["rydia_rummages"] += 1
        for q in [q for q in self.board if q.card.name == CHOCOBO_BIRD.name]:
            self.pump(q, 1, 0)
        S.prune(self)
        for s in [s for s in self.board if id(s) in self.valley]:
            self.tokens(ELF, 1)

    def fetch_land(self, pred, to="battlefield", tapped=True, n=1):
        """Search for up to `n` lands matching `pred`; the colour the
        battlefield has fewest sources of first. Shuffles. `tapped` True is
        "onto the battlefield tapped"; None is "onto the battlefield", by
        the land's own entry rule (§0z322) -- never False, which would put a
        shock or a Triome in untapped for free."""
        got = 0
        for _ in range(n):
            pool = [c for c in self.library if c.is_land and pred(c)]
            if not pool:
                break

            def sources(col):
                return sum(1 for p in self.board
                           if p.card.is_land and col in p.card.produces)
            pick = min(pool, key=lambda c: (min((sources(col) for col in
                                                 c.produces), default=99),
                                            c.name))
            self.take(self.library, pick)
            got += 1
            if to == "hand":
                self.hand.append(pick)
            else:
                self.put_land(pick, tapped=tapped)
        crn_shuffle(self, "saga_fetch", self.library)
        self.m["lands_fetched"] += got
        return got

    # -- graveyard -----------------------------------------------------------

    def best_card(self, pool):
        return max(pool, key=lambda c: (c.priority, c.mv)) if pool else None

    def regrow(self, pred):
        c = self.best_card([c for c in self.graveyard if pred(c)])
        if c is not None:
            self.take(self.graveyard, c)
            self.hand.append(c)
            self.m["regrown"] += 1
        return c

    def reanimate(self, pred, counters=0, tapped=False):
        c = self.best_card([c for c in self.graveyard
                            if c.is_creature and pred(c)
                            and not (c.name in LEGENDARY and self.has(c.name))])
        if c is None:
            return None
        self.take(self.graveyard, c)
        perm = self.enter_permanent(c, tapped=tapped)
        self.add_counters(perm, counters)
        self.m["reanimated"] += 1
        return perm

    # -- the opponents' permanents -----------------------------------------

    def answer_chapter(self, saga, reach=None, text=None):
        """A chapter that removes an opponent's permanent reaches the pod as
        an answer (`opponents.answer_pieces`), under `pod_threats` only.
        `reach` is read from the chapter's OWN text by the census's reader
        (`answer_reach`) unless the text needs a stated one."""
        if not OPP.pod_threats_on(self):
            self.m["chapter_answers_blind"] += 1
            return 0
        if reach is None:
            reach = OPP.answer_reach(text)
        # It costs no card, so any target will do (§0z389: it was a combo or
        # an engine or nothing, as if a card were spent on it).
        done = OPP.answer_pieces(self, saga.card.name, reach, anything=True)
        self.m["chapter_answers"] += done
        return done

    # -- Sagas: the protocol edhmc.sagas calls ------------------------------

    def resolve_chapter(self, perm, n):
        if n == S.final_chapter(perm.card):
            self.lock_saga(perm, n)
        CHAPTERS[perm.card.name][n](self, perm)
        if self.result is None and self.weavers_ready():
            self.weaver_copy(perm, n)

    # -- the start-of-turn batch (§0z297) -----------------------------------

    def removers_ready(self):
        """Power Conduit and O'aka able to tap now: Conduit first (it draws
        nothing); O'aka is a creature, so not while summoning sick."""
        ready = [p for p in self.board
                 if p.card.name in ("Power Conduit",
                                    "O'aka, Traveling Merchant")
                 and not p.tapped and not (p.card.is_creature and p.sick)]
        return sorted(ready, key=lambda p: p.card.name != "Power Conduit")

    def castable_soon(self, card, extra=0) -> bool:
        """Could `card` (and `extra` mana more) be paid for this turn: the
        mana out now and the turn's land drop, if a land is in hand.
        Colour-blind, a pilot's glance rather than a plan."""
        units = len(self.available_mana())
        if (self.land_drops_used < self.land_drops
                and any(c.is_land for c in self.hand)):
            units += 1
        return units >= card.mv + extra

    def plan_triggers(self):
        """714.3c: as the precombat main phase begins every Saga gets a lore
        counter, and the chapters they cross trigger TOGETHER. The choices
        that read that batch are made on the whole of it, before any of it
        resolves:

        THE LOCK (`counter_remove` "lock"; the owner, 2026-12-04: "with the
        chapter 3 trigger on the stack remove the lore counter so the
        chapter 3 effect can keep triggering every turn without sacrificing
        the saga"): each final chapter in the batch, highest mana value
        first, gets a remover while one is ready (`lock_saga`).

        WEAVER (`weaver_copies` "best"; the owner: "copy the most valuable
        trigger that has or will occur that turn on the basis of CMC"): the
        batch's triggers by their Saga's mana value, one a Weaver -- unless
        the card the main phase will cast first is a Saga with a greater
        mana value, payable with {G} to spare and allowed by the decking
        guard: then the Weaver waits for it (`weaver_floor`). "batch" is
        the same without the wait."""
        self.lock_plan, self.weaver_plan, self.weaver_floor = set(), [], 0
        batch = []
        for sg in S.sagas(self):
            n = S.lore_of(self, sg) + 1
            fn = CHAPTERS.get(sg.card.name, {}).get(n)
            if fn is not None:
                batch.append((sg, n, fn))
        if self.cfg.get("counter_remove", "lock") == "lock":
            finals = sorted((sg for sg, n, fn in batch
                             if n == S.final_chapter(sg.card)
                             and fn not in NO_COPY),
                            key=lambda sg: -sg.card.mv)
            self.lock_plan = {id(sg) for sg in
                              finals[:len(self.removers_ready())]}
        if self.cfg.get("weaver_copies", False) in ("best", "batch"):
            weavers = len(self.weavers_ready())
            cands = sorted(((sg.card.mv, i, id(sg), n) for i, (sg, n, fn)
                            in enumerate(batch) if fn not in NO_COPY),
                           key=lambda t: (-t[0], t[1]))
            top = cands[0][0] if cands else -1
            # The card the greedy main phase casts first: the highest
            # priority it can pay for. Waited for only if it is a bigger
            # Saga, {G} is left beside it, and the decking guard lets it
            # be cast. "batch" never waits.
            first = max((c for c in self.hand if not c.is_land
                         and self.castable_soon(c)),
                        key=lambda c: (c.priority, c.mv), default=None)
            wait = (self.cfg.get("weaver_copies", False) == "best"
                    and first is not None and S.is_saga(first)
                    and first.mv > top
                    and self.castable_soon(first, extra=1)
                    and self.cast_safe(first))
            if weavers and wait:
                self.weaver_floor = first.mv
                self.m["weaver_waits"] += 1
            else:
                self.weaver_plan = [(sid, n) for _mv, _i, sid, n
                                    in cands[:weavers]]

    def lock_saga(self, perm, n):
        """THE LOCK (§0z297): with the final chapter on the stack, a remover
        takes a lore counter off its Saga, so once the chapter resolves the
        Saga is below its final chapter and is not sacrificed (714.4); the
        next lore counter triggers the final chapter again. In the batch,
        the Sagas `plan_triggers` chose; outside it (a Saga cast, a
        proliferate), any final chapter while a remover is ready. Not a
        chapter `NO_COPY` holds (a flip moves its Saga), nor one whose
        repeat would draw past the decking guard."""
        if self.cfg.get("counter_remove", "lock") != "lock":
            return
        if self.in_batch and id(perm) not in self.lock_plan:
            return
        fn = CHAPTERS[perm.card.name][n]
        if S.lore_of(self, perm) > n:
            return      # doubled past the end (§0z388): one off is not enough
        if fn in NO_COPY or not self.draws_ok(
                chapter_draws(self, perm.card, n)):
            return
        for r in self.removers_ready():
            oaka = r.card.name == "O'aka, Traveling Merchant"
            if oaka and not self.draws_ok(1):
                continue
            r.tapped = True
            self.lock_plan.discard(id(perm))
            S.remove_lore(self, perm, 1)
            self.m["lore_counters_removed"] += 1
            self.m["sagas_locked"] += 1
            if oaka:
                if self.may_draw(1):
                    self.m["oaka_draws"] += 1
            else:
                self.m["conduit_uses"] += 1
                self.add_counters(self.best_creature(), 1)
            return

    def weavers_ready(self):
        return [w for w in self.board
                if w.card.name == "Weaver of Harmony" and not w.tapped
                and not w.sick and OPP.is_creature_now(self, w)]

    def weaver_copy(self, perm, n):
        """WEAVER OF HARMONY: "{G}, {T}: Copy target activated or triggered
        ability you control from an enchantment source." A Saga's chapter,
        the first one worth copying that resolves while a Weaver is untapped
        (`NO_COPY`: a flip, a blind chapter, one that moves its Saga), and
        {G} can be paid. The copy resolves after the original (it is put on
        the stack in response, so it resolves FIRST in the game; the order
        matters to no chapter here). `weaver_copies` False, the default
        since §0z297: never -- the {G} spent as the main phase begins cost
        more than the copies were worth. True is that first-come rule;
        "spare" (§0z316) copies only when the {G} costs the main phase
        nothing (`weaver_spare`)."""
        fn = CHAPTERS[perm.card.name][n]
        if fn in NO_COPY or not self.cfg.get("weaver_copies", False) \
                or not self.draws_ok(chapter_draws(self, perm.card, n)):
            return
        if self.cfg.get("weaver_copies") == "spare" and not self.weaver_spare():
            self.m["weaver_unspared"] += 1
            return
        if self.cfg.get("weaver_copies", False) in ("best", "batch"):
            # §0z297: the batch's best by mana value (`plan_triggers`);
            # after it, a chapter from a Saga as big as the one waited for.
            if self.in_batch:
                if (id(perm), n) not in self.weaver_plan:
                    return
                self.weaver_plan.remove((id(perm), n))
            elif perm.card.mv < self.weaver_floor:
                return
        for w in self.weavers_ready():
            if not self.pay({"G": 1}):
                return
            w.tapped = True
            self.m["weaver_copies"] += 1
            fn(self, perm)
            return

    def weaver_spare(self) -> bool:
        """Is a {G} spare now (`weaver_copies="spare"`, §0z316)? The main
        phase's plan from the hand as it stands -- the commander if it is
        not out, then the options the main phase would take (its vetoes),
        by `cast_rank`, each kept while the running total can be paid --
        can still be paid with {G} more. The turn's land drop and draws are
        not counted, so it errs toward keeping the {G}."""
        units = self.available_mana()
        plan = self.planned_cost(units)
        return can_pay(OPP._add_costs(plan, {"G": 1}), units) is not None

    def flip(self, perm):
        """"Exile this Saga, then return it to the battlefield transformed
        under your control." A new object (400.7): sick, no counters."""
        if not S.on_battlefield(self, perm):
            return None
        self.board.remove(perm)
        self.lore.pop(id(perm), None)
        # 202.3b: a transformed permanent keeps its front's mana value
        # (§0z400).
        side = replace(BACK_FACE[perm.card.name], cost=dict(perm.card.cost))
        back = self.make_permanent(EN.turned(side, perm.card), sick=True)
        # §0z322: it ENTERS (712.14a, 603.6a), so everything an entering
        # permanent does -- constellation for an enchantment-creature back
        # face (Reflection of Kiki-Jiki, Likeness of the Seeker, Remnant of
        # the Rising Star, Branch of Boseiju), `creature_entered` -- not
        # `creature_entered` alone, which Eidolon of Blossoms and Setessan
        # Champion never heard. No switch since Stage 3.4 (§0z335).
        self.etb(back)
        self.m["sagas_flipped"] += 1
        return back

    def on_lore_put(self, perm, k):
        """SIGURD: "Whenever you put a lore counter on a Saga you control, put
        a +1/+1 counter on up to one other target creature" -- per counter
        (603.2c)."""
        sig = self.commander_perm(SIGURD)
        if sig is None:
            return
        for _ in range(k):
            self.add_counters(self.best_creature(exclude=sig), 1)
            self.m["sigurd_counters"] += 1

    def on_final_chapter(self, perm):
        """NARCI: "each opponent loses X life and you gain X life, where X is
        that Saga's mana value"."""
        if self.commander_perm(NARCI) is None:
            return
        x = perm.card.mv
        if x <= 0:
            return
        self.deal_pod_damage(x * OPP.pod_size(self), each=True)
        self.gain_life(x)
        self.m["narci_drains"] += 1
        self.m["narci_drain_x"] += x

    def exiled_instead_of_dying(self, perm) -> bool:
        """A FINALITY counter (Rydia's Summon, §0z290): "If a permanent with a
        finality counter on it would be put into a graveyard from the
        battlefield, exile it instead." The optional protocol hook
        `opponents.destroy` asks (§0z75); `sacrifice` asks it too."""
        return id(perm) in self.finality and not perm.is_token

    def sacrifice(self, perm):
        if not any(p is perm for p in self.board):
            return
        self.board.remove(perm)
        self.lore.pop(id(perm), None)
        if perm.card is self.commander:
            self.commander_cast = False
            self.commander_tax += 2
        elif self.exiled_instead_of_dying(perm):
            self.exile.append(perm.card)           # a finality counter
            self.m["finality_exiles"] += 1
        elif not perm.is_token:
            self.graveyard.append(perm.card)
        if "Enchantment" in perm.card.types \
                and self.commander_perm(NARCI) is not None:
            # NARCI: "Whenever you sacrifice an enchantment, draw a card."
            self.draw(1)
            self.m["narci_draws"] += 1
        if perm.card.is_creature:
            self.m["creatures_sacrificed"] += 1
            self.on_creature_death(1, perm)

    def on_creature_death(self, n=1, perm=None):
        """SATSUKI: "When Satsuki dies, choose up to one -- ... Return target
        Saga card from your graveyard to your hand." The Saga card with the
        highest priority."""
        if perm is None:
            return
        if perm.card.name == "Satsuki, the Living Lore":
            if self.regrow(S.is_saga) is not None:
                self.m["satsuki_returns"] += 1
        if perm.card.name == SMAUG.name:
            # "When Smaug dies, create fourteen Treasure tokens."
            self.tokens(TREASURE, 14)
            self.m["smaug_treasures"] += 14

    # -- casting --------------------------------------------------------------

    def on_cast(self, card):
        idx = self.spells_this_turn
        self.spells_this_turn += 1
        if "Enchantment" in card.types:
            for name, (n, may, life) in ENCHANTRESS.items():
                for _ in range(self.count(name)):
                    if life:
                        self.gain_life(life)
                        self.m["enchantress_life"] += life
                    if not n:
                        continue                # Herald of the Pantheon
                    if may:
                        self.may_draw(n)
                    else:
                        self.draw(n)
                    self.m["enchantress_draws"] += 1
            if self.commander_perm(DATHON) is not None:
                self.draw(1)
                self.m["dathon_draws"] += 1
                if S.is_saga(card):
                    self.deal_pod_damage(2 * OPP.pod_size(self), each=True)
                    self.m["dathon_saga_damage"] += 1
        if not card.is_creature:
            # LONGSHOT, REBEL BOWMAN (§0z319): "Whenever you cast a
            # noncreature spell, Longshot deals 2 damage to each opponent."
            # Lorehold's rule (`lorehold.on_cast_triggers`): 2 a head.
            n_long = self.count("Longshot, Rebel Bowman")
            if n_long:
                self.deal_pod_damage(2 * OPP.pod_size(self) * n_long,
                                     each=True)
                self.m["longshot_triggers"] += n_long
            for _ in range(self.mog_copies):
                self.copy_token(saga_ok=False)
                self.m["mog_copies"] += 1
        # PROLIFERATE ON A CAST: Inexorable Tide ("Whenever you cast a
        # spell"), Flux Channeler ("a noncreature spell"). Each resolves
        # before the spell does, as a trigger above it on the stack.
        n = self.count("Inexorable Tide") + (
            0 if card.is_creature else self.count("Flux Channeler"))
        for _ in range(n):
            if self.result is not None:
                break
            self.m["cast_proliferates"] += 1
            self.proliferate()
        # AVATAR KURUK: "Whenever you cast a spell, create a 1/1 colorless
        # Spirit creature token."
        for _ in range(self.count(KURUK.name)):
            self.tokens(KURUK_SPIRIT, 1)
        if card.name in self.cfg.get("watch", ()):
            self.m["cast_test_card"] = 1
            self.m["test_card_turn"] = min(self.m["test_card_turn"], self.turn)
        return idx

    def response_cast(self, card) -> None:
        """A spell cast in a response window is a cast (§0z389)."""
        if self.result is None:
            self.on_cast(card)

    def return_pick(self, pool):
        """ETERNAL WITNESS's return (§0z298). `return_by_row` True (the
        default since §0z298, +0.0083 and +0.0078 at T20), azusa's rule
        (§0z277): the nonland card with the highest T20 win-rate row
        in the owner's Dathon list's table (`decks/_return_rank.py`,
        GENERATED from its ablation cache); a card with no row after every
        card with one, by mana value; a land only when no nonland is there.
        False: the tutor's want order, which past the land count takes the
        castable card of highest `priority` -- in this list a two-mana
        land search on turn 9 (Three Visits, Farseek, Nature's Lore: 604
        of 866 returns in 2,000 games). Both picks are made; the reach is
        `return_rule_differs`."""
        if not pool:
            return None
        from edhmc.decks._return_rank import RANK
        rank = RANK.get("dathonlist", {})

        def by_row(c):
            r = rank.get(c.name)
            return (not c.is_land, r is not None,
                    r if r is not None else 0.0, c.mv)
        new = max(pool, key=by_row)
        old = EN.want_best(self, pool)
        self.m["return_rule_differs"] += int(new is not old)
        return new if self.cfg.get("return_by_row", True) else old

    def crack_clues(self):
        """CLUE: "{2}, Sacrifice this token: Draw a card." In main phase 2
        from spare mana, before Food, under the draw guards (`draws_ok`)
        (§0z299)."""
        for p in [p for p in self.board if "clue" in p.card.tags]:
            if not self.draws_ok(1) or not self.pay({"gen": 2}):
                break
            self.board.remove(p)
            self.draw(1)
            self.m["clues_cracked"] += 1

    def turn_land_drops(self) -> int:
        """EXPLORATION (§0z296): "You may play an additional land on each
        of your turns." One drop, and one more per copy out. DRYAD OF THE
        ILYSIAN GROVE (§0z319), the same clause."""
        return (1 + self.count("Exploration")
                + self.count("Dryad of the Ilysian Grove"))

    def resolve(self, card):
        name = card.name
        if name == "Rampant Growth":
            self.fetch_land(lambda c: c.name in BASIC_LANDS)
        elif name in ("Nature's Lore", "Three Visits"):
            # "put that card onto the battlefield": untapped unless the land
            # itself says otherwise -- a shock pays 2 or enters tapped
            # (`tapped=None`, the land's own rule, §0z322).
            self.fetch_land(lambda c: c.name in FOREST, tapped=None)
        elif name == "Farseek":
            self.fetch_land(lambda c: bool(set(LAND_TYPES.get(c.name, ()))
                                           & {"Plains", "Island", "Swamp",
                                              "Mountain"}))
        elif name in ("Cultivate", "Kodama's Reach"):
            self.fetch_land(lambda c: c.name in BASIC_LANDS)
            self.fetch_land(lambda c: c.name in BASIC_LANDS, to="hand")
        if "wipe" in card.tags:
            # BLASPHEMOUS ACT, the shared rule every engine's own sweeper
            # resolves through (`opponents.resolve_own_wipe`).
            OPP.resolve_own_wipe(self, spare_own="onesided" in card.tags,
                                 card=card)
        if not card.is_permanent:
            self.graveyard.append(card)
            return None
        if card.name in AURAS:
            # "Enchant land" / "Enchant Forest": attached as it enters. A
            # target gone since the cast leaves the Aura with none, and it
            # goes to the graveyard (608.3b).
            land = self.aura_target(card)
            if land is None:
                self.graveyard.append(card)
                self.m["auras_fizzled"] += 1
                return None
            perm = self.make_permanent(card, sick=True)
            AT.attach(self, perm, land)
            if AURAS[card.name] == "chosen":
                self.aura_colour[id(perm)] = self.sprawl_colour()
            self.m["auras_attached"] += 1
            return self.etb(perm)
        return self.enter_with_howl(card)

    def enter_with_howl(self, card):
        """SUMMON: FENRIR II: "When you next cast a creature spell this turn,
        that creature enters with an additional +1/+1 counter on it" -- the
        commander too (§0z400)."""
        fenrir = card.is_creature and self.fenrir_next
        perm = self.enter_permanent(card)
        if fenrir:
            self.fenrir_next = 0
            self.add_counters(perm, 1)
        return perm

    def cast_draws(self, card) -> int:
        """The MANDATORY draws casting `card` now would trigger (§0z290):
        Dathon's, each enchantress whose draw is not a "may", and -- as it
        enters -- constellation (Setessan Champion; Eidolon of Blossoms,
        itself included) and, under `cast_guard_chapter`, a Saga's chapter
        I. The may-draws ask `draw_is_safe` themselves."""
        n = 1 if self.commander_perm(DATHON) is not None else 0
        n += sum(k * self.count(name)
                 for name, (k, may, _life) in ENCHANTRESS.items()
                 if k and not may)
        n += (sum(self.count(c) for c in CONSTELLATION_DRAWERS)
              + (card.name == "Eidolon of Blossoms"))
        # A SAGA'S CHAPTER I (§0z303, `cast_guard_chapter`; True since the
        # owner adopted it, 2026-12-05, False the old guard): its lore
        # counter goes on as it enters and the chapter's
        # draws are as mandatory as the rest, but this guard did not count
        # them, where every optional activation's did (`entry_draws`,
        # `lore_draws`): one rule, two readings (§0u). The generated
        # text's count, an upper bound (`chapter_draws`).
        if self.cfg.get("cast_guard_chapter", True):
            n += sum(chapter_draws(self, card, c)
                     for c in range(1, self.season(1) + 1))
        # Asked last, and only when there is a draw to ask it about.
        return n if n and "Enchantment" in card.types else 0

    def entry_draws(self, card) -> int:
        """The draws a permanent `card` entering forces: constellation if it
        is an enchantment, and a Saga's chapter I."""
        n = 0
        if "Enchantment" in card.types:
            n += (sum(self.count(c) for c in CONSTELLATION_DRAWERS)
                  + (card.name == "Eidolon of Blossoms"))
        return n + sum(chapter_draws(self, card, c)
                       for c in range(1, self.season(1) + 1))

    def lore_draws(self, saga, k=1) -> int:
        """The draws `k` more lore counters on `saga` force -- and a flip
        chapter's back face entering (constellation, §0z322)."""
        have = S.lore_of(self, saga)
        n = sum(chapter_draws(self, saga.card, c)
                for c in range(have + 1, have + k + 1))
        name = saga.card.name
        if name in BACK_FACE:
            n += sum(self.entry_draws(BACK_FACE[name])
                     for c in range(have + 1, have + k + 1)
                     if CHAPTERS.get(name, {}).get(c) is _flip)
        return n

    def trigger_guard(self) -> bool:
        """`commander_trigger_guard` (§0z321): the commanders' optional
        abilities that force chapter draws -- Satsuki's tap, Sigurd's boast,
        Garnet's rewind -- ask `draws_ok`, as Dathon's sink and every other
        optional activation here does. False is the unguarded pilot."""
        return self.cfg.get("commander_trigger_guard", True)

    def draws_ok(self, n) -> bool:
        """§0z42's guard on an OPTIONAL activation that forces `n` draws
        (`cast_draw_guard`, the same switch as the cast's), and the pacing
        pilot's budget (`paced`)."""
        if not n:
            return True
        if self.cfg.get("cast_draw_guard", True) and not draw_is_safe(self, n):
            return False
        return self.paced(n)

    def paced(self, n) -> bool:
        """THE PACING PILOT (§0z295, `pace_until`, off at 0): a pilot past
        the critical mass (§0z294) spreads what is left of the library over
        the turns it expects the game to last. This turn's budget is the
        library as the turn began over the turns to `pace_until` (at least
        one); what has left the library since -- draws, searches, mill --
        is spent from it, and a choice that would take `n` more past it is
        not made. Never asked of a mandatory draw (the draw step, a chapter
        already triggered): only of what the pilot can decline.
        `pace_casts` (True) paces enchantment CASTS too; False paces only
        the optional draws and activations and casts every enchantment."""
        until = self.cfg.get("pace_until", 0)
        if not until or not n:
            return True
        lib0 = getattr(self, "pace_lib0", None)
        if lib0 is None:
            return True
        budget = lib0 / max(1, until - self.turn)
        spent = lib0 - len(self.library)
        return spent + n <= budget + 1e-9

    def cast_wins(self, card) -> bool:
        """"Or simply win": a Saga cast with Dathon out deals 2 to each
        opponent, so it is lethal when every living opponent is at 2 or
        less -- the pacing pilot casts it whatever its draws, and since
        §0z322 the hard guard does too while the library covers them
        (`cast_safe`, `win_beats_reserve`)."""
        if not S.is_saga(card) or self.commander_perm(DATHON) is None:
            return False
        alive = OPP.living(self)
        return bool(alive) and all(o.life <= 2 for o in alive)

    # THE MAIN PHASE'S VETOES (§0z290), one method each so the main phase
    # and the cascade (`worth_casting`) read the same rule, and each is its
    # own site for `tools.deferrals`.

    def census_blind(self, card) -> bool:
        """Held, never cast: one of `CENSUS_BLIND` that the census has not
        read (no `_removal.COUNTERS` or `INTERACTION` entry, §0z313)."""
        if card.name not in CENSUS_BLIND:
            return False
        from edhmc.decks import _removal as RM
        return (card.name not in RM.COUNTERS
                and card.name not in RM.INTERACTION)

    def has_target(self, card) -> bool:
        """A land Aura needs a land to enchant."""
        return card.name not in AURAS or self.aura_target(card) is not None

    def wipe_ok(self, card) -> bool:
        """The wipe gate every engine's own sweeper asks."""
        return OPP.own_wipe_castable(self, card)     # §0z138, one gate (§0z328)

    def cast_safe(self, card) -> bool:
        """§0z42's rule for a spell the pilot need not cast: not when the
        draws it forces would leave fewer than `decking_reserve` cards.
        `cast_draw_guard` False is the naive pilot (§0z290)."""
        n = self.cast_draws(card)
        # §0z322: a cast that wins the game is made whenever the library
        # covers the draws it forces -- the reserve is for the draws AFTER,
        # and a won game has none. It was declined at ten cards or fewer
        # (the reserve) with every opponent dead to it. `win_beats_reserve`
        # False is the old order.
        if (n and self.cfg.get("win_beats_reserve", True)
                and len(self.library) >= n and self.cast_wins(card)):
            return True
        if n and self.cfg.get("cast_draw_guard", True) \
                and not draw_is_safe(self, n):
            self.m["casts_declined_decking"] += 1
            return False
        if n and self.cfg.get("pace_casts", True) and not self.paced(n) \
                and not self.cast_wins(card):
            self.m["casts_paced"] += 1
            return False
        return True

    def worth_casting(self, card) -> bool:
        """The main phase's vetoes, for a cast offered from elsewhere (a
        cascade)."""
        return (not self.census_blind(card) and self.has_target(card)
                and self.wipe_ok(card) and self.cast_safe(card))

    def cast_and_resolve(self, card, from_hand=True) -> bool:
        """`card`, already paid for and out of its zone, is cast: the cast
        triggers, a FROM-HAND enchantment's cascade (Wildsear), the pod's
        counterspell, then resolution. False if it was countered."""
        i = self.on_cast(card)
        if (from_hand and "Enchantment" in card.types
                and self.has("Wildsear, Scouring Maw")):
            self.cascade(card)
        if OPP.countered(self, card, i):
            self.spell_countered(card)
            return False
        self.resolve(card)
        return True

    def cascade(self, card):
        """WILDSEAR, SCOURING MAW: "Enchantment spells you cast from your hand
        have cascade. (Whenever you cast an enchantment spell from your hand,
        exile cards from the top of your library until you exile a nonland
        card that costs less. You may cast it without paying its mana cost.
        Put the exiled cards on the bottom in a random order.)" Cast unless
        the pilot would hold it (`hold_answer`, `worth_casting`)."""
        exiled, hit = [], None
        while self.library:
            c = self.library.pop()
            exiled.append(c)
            if not c.is_land and c.mv < card.mv:
                hit = c
                break
        self.m["cascades"] += 1
        cast = (hit is not None and self.worth_casting(hit)
                and not OPP.hold_answer(self, hit))
        rest = [c for c in exiled if not (cast and c is hit)]
        crn_shuffle(self, "cascade", rest)
        self.library[0:0] = rest                 # the bottom
        if cast:
            self.m["cascade_casts"] += 1
            self.m["cascade_mv"] += hit.mv
            self.cast_and_resolve(hit, from_hand=False)

    def cast_commander(self, units) -> bool:
        ccost = dict(self.commander.cost)
        ccost["gen"] = ccost.get("gen", 0) + self.commander_tax
        idx = can_pay(ccost, units)
        if idx is None:
            return False
        self.pay_from(ccost, units, idx)
        i = self.on_cast(self.commander)
        if OPP.countered(self, self.commander, i):
            self.commander_countered()
            return True
        self.commander_cast = True
        self.enter_with_howl(self.commander)
        return True

    def main_phase(self, precombat):
        while self.result is None:
            units = self.available_mana()
            if not self.commander_cast and self.cast_commander(units):
                continue
            options, mode_cost = [], {}
            for c in self.hand + self.playable:
                if c.is_land:
                    continue
                if self.census_blind(c):
                    continue
                if not self.has_target(c):
                    continue
                if not self.wipe_ok(c):
                    continue
                if not self.cast_safe(c):
                    continue
                if OPP.hold_answer(self, c):
                    continue
                m = choose_mode(c, self.cost_of(c), units, g=self)
                if m is None:
                    continue
                options.append((c, m[2]))
                mode_cost[id(c)] = m[0]
            if not options:
                break
            card, pay = lookahead_pick(
                self, options, units, lambda it: cast_rank(self, it[0]),
                cost_of=lambda it: mode_cost[id(it[0])],
                pay_of=lambda it: it[1])
            self.pay_from(mode_cost[id(card)], units, pay)
            from_hand = self.take(self.hand, card)
            if not from_hand:
                self.take(self.playable, card)  # The Legend of Roku I
                src = self.playable_src.get(id(card), "roku")
                self.m[{"heaven": "heaven_recasts", "roku": "roku_casts",
                        "impulse": "impulse_casts",
                        "esper": "esper_casts"}[src]] += 1
            self.cast_and_resolve(card, from_hand=from_hand)

    # -- activated abilities ------------------------------------------------

    def upkeep(self):
        """YOUR UPKEEP (§0z290). MYSTIC REMORA: "Cumulative upkeep {1} (At
        the beginning of your upkeep, put an age counter on this permanent,
        then sacrifice it unless you pay its upkeep cost for each age
        counter on it.)" -- paid while the age is at most `remora_keep` (3).
        Then what the pod's casting owes you: RHYSTIC STUDY ("you may draw a
        card unless that player pays {1}", `opponents.pod_cast`) and MYSTIC
        REMORA ("whenever an opponent casts a noncreature spell, you may
        draw a card unless that player pays {4}", `on_pod_cast`), each an
        optional draw (§0z42)."""
        for r in [p for p in self.board if p.card.name == "Mystic Remora"]:
            age = self.age.get(id(r), 0) + 1
            self.age[id(r)] = age
            if age <= self.cfg.get("remora_keep", 3) and self.pay({"gen": age}):
                self.m["remora_upkeep_paid"] += age
                continue
            self.m["remora_sacrificed"] += 1
            self.age.pop(id(r), None)
            self.sacrifice(r)
        for _ in range(OPP.take_owed(self, "rhystic")):
            if not self.may_draw(1):
                break
            self.m["rhystic_draws"] += 1
        n, self.remora_owed = self.remora_owed, 0
        for _ in range(n):
            if not self.may_draw(1):
                break
            self.m["remora_draws"] += 1

    def on_pod_cast(self, o, what, piece):
        """MYSTIC REMORA: a noncreature
        spell -- every kind but a body -- owes a draw
        unless `o` pays {4} from what it has left over. On `o`'s own turn
        that is known only at its end step (`pod_end_step`), as Rhystic
        Study's is."""
        if not (self.has("Mystic Remora")):
            return
        if what == "body":
            return
        n = self.count("Mystic Remora")
        if OPP.on_own_turn(self, o):
            i = next(k for k, x in enumerate(self.opponents) if x is o)
            self.remora_pending[i] = self.remora_pending.get(i, 0) + n
        else:
            self.remora_owed += OPP._pay_unless(self, o, n, 4.0, "remora")

    def channel_step(self):
        """CHANNEL (§0z291). BOSEIJU, WHO ENDURES: "Channel -- {1}{G}, Discard
        this card: Destroy target artifact, enchantment, or nonbasic land an
        opponent controls. That player may search their library for a land
        card with a basic land type, put it onto the battlefield, then
        shuffle." OTAWARA, SOARING CITY: "Channel -- {3}{U}, Discard this
        card: Return target artifact, creature, enchantment, or planeswalker
        to its owner's hand." Each "costs {1} less to activate for each
        legendary creature you control." An answer, as a removal spell
        is (`answer_pieces`); Otawara's bounce is replayed as a removal is.
        THE PILOT'S RULE: before the land drop, once `channel_min_lands` (5)
        lands are out and a target it can hit is out -- otherwise it is a land
        like any other. Main phase only: the channel's instant speed in the
        pod's turns is not modelled (understates)."""
        if not OPP.pod_threats_on(self):
            return
        if sum(1 for p in self.board if p.card.is_land) \
                < self.cfg.get("channel_min_lands", 5):
            return
        legends = sum(1 for p in self.creatures()
                      if p.card.name in LEGENDARY
                      or "legendary" in p.card.tags)
        for c in [c for c in self.hand if c.name in CHANNEL]:
            cost, types, gift = CHANNEL[c.name]
            # Boseiju destroys (indestructible holds, §0z400); Otawara returns.
            reach = OPP.Reach(types, 1, 99, 0,
                              destroys=c.name == "Boseiju, Who Endures")
            cost = dict(cost)
            cost["gen"] = max(0, cost["gen"] - legends)
            pick = OPP.answer_target(self, reach)
            if pick is None or self.result is not None:
                continue
            if not self.pay(cost):
                continue
            self.take(self.hand, c)
            EN.put_discarded(self, c)
            self.m["channels"] += 1
            self.m["chapter_answers"] += OPP.answer_pieces(self, c.name,
                                                           reach)
            if gift and OPP.GIFTS_GIVEN:
                OPP.give_land(self, pick[0], 1, False)    # "may search"
                self.m["pod_gift_land"] += 1

    def pod_end_step(self, i):
        """Opponent `i`'s end step: Mystic Remora's triggers of its own turn,
        paid from what it has left over."""
        n = self.remora_pending.pop(i, 0)
        if n:
            self.remora_owed += OPP._pay_unless(self, self.opponents[i], n,
                                                4.0, "remora")

    def hold_back(self, saga):
        """THERE AND BACK AGAIN I: "Up to one target creature can't block for
        as long as you control this Saga" -- ONE creature, the biggest as the
        chapter resolves (§0z400: it was picked again each turn)."""
        if not OPP.you_block_on(self):
            OPP.cant_block_bodies(self, 1)          # counted blind there
            return
        if id(saga) not in self.held_back:
            pool = [(o, b) for o in OPP.living(self)
                    for i, b in enumerate(OPP.pod_bodies(self, o))
                    if not OPP.body_tapped(o, i)]
            if not pool:
                return
            self.held_back[id(saga)] = max(
                pool, key=lambda t: (t[1].power, t[1].toughness))
        o, body = self.held_back[id(saga)]
        bodies = OPP.pod_bodies(self, o) if o.alive else []
        for i, b in enumerate(bodies):
            if b is body:
                o.body_tapped += [False] * (len(bodies) - len(o.body_tapped))
                o.body_tapped[i] = True
                self.m["bodies_cant_block"] += 1
                return

    def take_borrowed(self):
        """THE WRATH OF KHAN I: "At the beginning of the next combat this
        turn, gain control of that creature until end of turn. Untap it. It
        gains haste until end of turn" (§0z400)."""
        mark, self.khan_mark = self.khan_mark, None
        if mark is None or self.result is not None:
            return
        o, body = mark
        if not o.alive:
            return
        for k, b in enumerate(OPP.pod_bodies(self, o)):
            if b is body:
                base = getattr(o, "pt_base", {}).pop(id(body), None)
                OPP._body_leaves(o, k)
                if body.cmdr:
                    o.commander_away = True
                card = TH.your_copy(body)
                perm = Permanent(card=card, sick=False, is_token=True,
                                 base_p=card.power, base_t=card.toughness)
                self.board.append(perm)
                self.hasty.add(id(perm))
                self.borrowed.append((perm, o, body, base))
                self.m["khan_borrowed"] += 1
                return

    def give_borrowed_back(self):
        """"Until end of turn": the creature, if it lived, is theirs again."""
        for perm, o, body, base in self.borrowed:
            if not any(p is perm for p in self.board):
                continue
            self.board.remove(perm)
            if not o.alive:
                continue
            OPP.pod_bodies(self, o)
            o.bodies.append(body)
            o.body_tapped.append(False)
            o.creatures += 1.0
            if base is not None:
                o.pt_base[id(body)] = base
            if body.cmdr:
                o.commander_away = False
        self.borrowed = []

    def planned_cost(self, units) -> dict:
        """What the main phase would still spend from the hand as it stands:
        the commander if it is not out, then the options it would take (its
        vetoes), by `cast_rank`, while the running total can be paid."""
        plan = {}
        if not self.commander_cast:
            c = dict(self.commander.cost)
            c["gen"] = c.get("gen", 0) + self.commander_tax
            if can_pay(c, units) is not None:
                plan = c
        options = []
        for c in self.hand + self.playable:
            if (c.is_land or self.census_blind(c) or not self.has_target(c)
                    or not self.wipe_ok(c) or not self.cast_safe(c)
                    or OPP.hold_answer(self, c)):
                continue
            m = choose_mode(c, self.cost_of(c), units, g=self)
            if m is not None:
                options.append((c, m[0]))
        options.sort(key=lambda it: cast_rank(self, it[0]), reverse=True)
        for c, cost in options:
            more = OPP._add_costs(plan, cost)
            if can_pay(more, units) is not None:
                plan = more
        return plan

    def rising_star(self, entered):
        """REMNANT OF THE RISING STAR: "Whenever another creature you control
        enters, you may pay {X}. When you do, put X +1/+1 counters on that
        creature." THE PILOT'S RULE (`jugan_pay`): X is the mana the main
        phase's casts and the held response leave (§0z400)."""
        for r in [q for q in self.board
                  if q.card.name == REMNANT.name and q is not entered]:
            if (not self.cfg.get("jugan_pay", True) or self.result is not None
                    or not any(p is entered for p in self.board)):
                return
            units = self.available_mana()
            plan = self.planned_cost(units)
            keep = self.dathon_reserve()
            if keep is not None:
                plan = OPP._add_costs(plan, keep)
            if self.commander_perm(DATHON) is not None:
                # a lore counter is worth more than a +1/+1 one: Dathon's
                # sink keeps its {2} for each Saga it would still take
                for _ in [q for q in S.sagas(self)
                          if not self.dathon_skips(q)]:
                    plan = OPP._add_costs(plan, self.dathon_cost())
            x = len(units)
            while x and can_pay(OPP._add_costs(plan, {"gen": x}),
                                units) is None:
                x -= 1
            if not x or not self.pay({"gen": x}):
                return
            self.add_counters(entered, x)
            self.m["jugan_paid"] += 1
            self.m["jugan_counters"] += x

    def dathon_counters(self):
        """DATHON: "Choose a counter on target enchantment you control. Put
        another counter of that kind on it" -- a +1/+1 counter on an
        enchantment creature, after the lore counters and every other sink,
        from mana the held response leaves (`dathon_counters`, §0z400)."""
        if self.commander_perm(DATHON) is None \
                or not self.cfg.get("dathon_sink", True) \
                or not self.cfg.get("dathon_counters", True):
            return
        while self.result is None:
            pool = [p for p in self.creatures()
                    if "Enchantment" in p.card.types and p.counters > 0]
            keep = self.dathon_reserve()
            cost = self.dathon_cost()
            if not pool or keep is not None and not self.can_afford(
                    OPP._add_costs(cost, keep)) or not self.pay(cost):
                return
            self.add_counters(self.best_creature(among=pool), 1)
            self.m["dathon_plus"] += 1

    def rydia_step(self):
        """RYDIA, SUMMONER OF MIST: "Summon -- {X}, {T}: Return target Saga
        card with mana value X from your graveyard to the battlefield with a
        finality counter on it. It gains haste until end of turn. Activate
        only as a sorcery." In main phase 1, after its spells and before
        Dathon's sink: the best Saga card she can pay for."""
        for r in [p for p in self.board
                  if p.card.name == "Rydia, Summoner of Mist"]:
            if r.tapped or r.sick or self.result is not None:
                continue
            # Its {X} after Training Grounds (§0z319).
            pool = [c for c in self.graveyard if S.is_saga(c)
                    and self.can_afford(self.creature_ability_cost(
                        {"gen": c.mv}))
                    and self.draws_ok(self.entry_draws(c))]
            card = self.best_card(pool)
            if card is None or not self.pay(self.creature_ability_cost(
                    {"gen": card.mv})):
                continue
            r.tapped = True
            self.take(self.graveyard, card)
            perm = self.make_permanent(card, sick=True)
            self.finality.add(id(perm))
            self.hasty.add(id(perm))
            self.m["rydia_summons"] += 1
            self.etb(perm)

    def counter_to_remove(self, nonland=False):
        """(permanent, kind) for O'aka and Power Conduit to remove, by
        `counter_remove` ("lock", the default, rewinds no lore here;
        "rewind" is the old rule): an AGE counter off Mystic Remora first
        (its next upkeep costs one less); then a LORE counter off the Saga
        with the most, whose current chapter is worth repeating (714.2b: it
        triggers again on the next counter); then a +1/+1 counter a creature
        can spare. "plus" skips the lore counters; "off" removes none."""
        how = self.cfg.get("counter_remove", "lock")
        if how == "off":
            return None
        for r in self.board:
            if self.age.get(id(r), 0) > 0:
                return r, "age"
        if how == "rewind":       # "lock" rewinds no middle chapter (§0z297)
            S.prune(self)
            pool = [s for s in S.sagas(self) if S.lore_of(self, s) > 0
                    and CHAPTERS[s.card.name].get(S.lore_of(self, s))
                    not in NO_COPY
                    and self.draws_ok(chapter_draws(
                        self, s.card, S.lore_of(self, s)))]
            if pool:
                return max(pool, key=lambda s: S.lore_of(self, s)), "lore"
        pool = [p for p in self.creatures() if p.counters > 0
                and not (nonland and p.card.is_land)
                and self.toughness_of(p) > 1]
        if pool:
            return max(pool, key=lambda p: p.counters), "plus"
        return None

    def remove_counter(self, perm, kind):
        if kind == "age":
            self.age[id(perm)] -= 1
        elif kind == "lore":
            S.remove_lore(self, perm, 1)
        else:
            perm.counters -= 1
        self.m[f"{kind}_counters_removed"] += 1

    def counter_removal(self):
        """O'AKA, TRAVELING MERCHANT: "{T}, Remove a counter from a nonland
        permanent you control: Draw a card." POWER CONDUIT: "{T}, Remove a
        counter from a permanent you control: Choose one -- Put a charge
        counter on target artifact. / Put a +1/+1 counter on target
        creature." -- the creature with the greatest power (the charge
        counter does nothing here). Main phase 2 (`sinks`)."""
        for p in [p for p in self.board
                  if p.card.name in ("O'aka, Traveling Merchant",
                                     "Power Conduit")]:
            if p.tapped or self.result is not None or (
                    p.card.is_creature and p.sick):
                continue
            pick = self.counter_to_remove(
                nonland=p.card.name == "O'aka, Traveling Merchant")
            if pick is None:
                return
            if (p.card.name == "Power Conduit" and pick[1] == "plus"
                    and self.cfg.get("counter_remove", "lock") == "lock"
                    and pick[0] is self.best_creature()):
                continue    # §0z297: a counter moved onto itself
            p.tapped = True
            self.remove_counter(*pick)
            if p.card.name == "Power Conduit":
                self.m["conduit_uses"] += 1
                self.add_counters(self.best_creature(), 1)
            elif self.may_draw(1):
                self.m["oaka_draws"] += 1

    def roku_dragons(self):
        """AVATAR ROKU: "{8}: Create a 4/4 red Dragon creature token with
        flying and firebending 4." While {8} is left, in main phase 2."""
        for _ in range(self.count(ROKU.name) and 10):
            # Avatar Roku is a creature: {8} after Training Grounds.
            if self.result is not None or not self.pay(
                    self.creature_ability_cost({"gen": 8})):
                return
            self.tokens(ROKU_DRAGON, 1)
            self.m["roku_dragons"] += 1

    def combat_mana(self, n):
        """FIREBENDING (§0z393): "add {R}{R}{R}{R}. This mana lasts until end
        of combat." The one thing to spend it on here is Avatar Roku's own
        {8}, the lands paying the rest."""
        while n > 0 and self.count(ROKU.name) and self.result is None:
            cost = self.creature_ability_cost({"gen": 8})["gen"]
            if not self.pay({"gen": max(0, cost - n)}):
                return
            n -= cost
            self.tokens(ROKU_DRAGON, 1)
            self.m["roku_dragons"] += 1
            self.m["firebent_dragons"] += 1

    def kuruk_waterbend(self):
        """AVATAR KURUK (§0z393): "Exhaust -- Waterbend {20}: Take an extra
        turn after this one." Each untapped artifact and creature may be
        tapped for {1} of it, once per object. After combat, so whatever stays
        home helps, and the extra turn untaps it all."""
        for p in [p for p in self.board if p.card.name == KURUK.name]:
            if id(p) in self.exhausted or self.result is not None:
                continue
            cost = self.creature_ability_cost({"gen": 20})["gen"]
            units = self.available_mana()
            mana = {id(o) for o in units.owners if o is not None}
            help_ = [q for q in self.board if not q.tapped
                     and id(q) not in mana
                     and ("Artifact" in q.card.types or q.card.is_creature)
                     ][:cost]
            if len(units) + len(help_) < cost \
                    or not self.pay({"gen": cost - len(help_)}):
                continue
            for q in help_:
                q.tapped = True
            self.exhausted.add(id(p))
            self.turns_waterbent += 1
            self.m["kuruk_extra_turns"] += 1

    def turn_pod(self, extra=False):
        """An extra turn of yours comes before the pod's (500.7)."""
        while self.turns_waterbent and self.result is None:
            self.turns_waterbent -= 1
            self.m["extra_turns_taken"] += 1
            if self.play_your_turn(True):
                return
        super().turn_pod(extra)

    def rift_step(self):
        """CYCLONIC RIFT, overloaded ({6}{U}): "Return each nonland permanent
        you don't control to its owner's hand" (§0z389). In your first main
        phase, so your attack meets no blockers, once the pod's nonland
        permanents are worth `rift_overload_min` (24) mana."""
        c = next((c for c in self.hand if c.name == "Cyclonic Rift"), None)
        if c is None or OPP.nonland_worth(self) < self.cfg.get(
                "rift_overload_min", 24) or not self.pay(
                # Geist of Saint Thalia's {1} off the overload too (§0z400)
                self.cost_of(replace(c, cost={"gen": 6, "U": 1}))):
            return
        self.take(self.hand, c)
        i = self.on_cast(c)
        if OPP.countered(self, c, i):
            self.spell_countered(c)
            return
        self.m["rift_overloads"] += 1
        self.m["rift_bounced"] += OPP.bounce_nonland(self)
        self.graveyard.append(c)

    def spinner_step(self):
        """DESTINY SPINNER: "{3}{G}: Target land you control becomes an X/X
        Elemental creature with trample and haste until end of turn, where X
        is the number of enchantments you control. It's still a land"
        (§0z389). Before combat, on the mana Dathon's counters left, while X
        is `spinner_min` (1) or more. An untapped basic, not tapped for this
        mana."""
        while self.result is None and self.has("Destiny Spinner"):
            x = sum(1 for p in self.board if "Enchantment" in p.card.types)
            aura = AT.hosts(self)
            pool = [p for p in self.board if p.card.is_land and not p.tapped
                    and id(p) not in self.earthbent and id(p) not in aura]
            if x < max(1, self.cfg.get("spinner_min", 1)) or not pool:
                return
            land = min(pool, key=lambda p: (p.card.name not in BASIC_LANDS,
                                            len(p.card.produces)))
            land.tapped = True
            paid = self.pay(self.creature_ability_cost({"gen": 3, "G": 1}))
            land.tapped = False
            if not paid:
                return
            self.earthbent[id(land)] = land
            self.spun.add(id(land))
            self.pump(land, x, x)
            self.grant(land, "trample")
            self.m["spinner_lands"] += 1
            self.m["spinner_power"] += x

    def satsuki_step(self):
        """SATSUKI: "{T}: Put a lore counter on each Saga you control.
        Activate only as a sorcery." Before main phase 1's spells, so a pump
        chapter counts this combat."""
        for p in [p for p in self.board
                  if p.card.name == "Satsuki, the Living Lore"]:
            if p.tapped or p.sick or not S.sagas(self):
                continue
            # §0z42's guard on an optional activation (§0z321): not when the
            # chapters it triggers would draw past the reserve -- the
            # counter goes on every Saga, so all or none.
            if self.trigger_guard() and not self.draws_ok(
                    sum(self.lore_draws(q, self.season(1))
                        for q in S.sagas(self))):
                self.m["commander_guard_skips"] += 1
                continue
            p.tapped = True
            self.m["satsuki_taps"] += 1
            for s in list(S.sagas(self)):
                if self.result is not None:
                    return
                S.put_lore(self, s, 1)

    def nesting_step(self):
        """NESTING GROUNDS (§0z304): "{1}, {T}: Move a counter from target
        permanent you control onto a second target permanent. Activate only
        as a sorcery." The owner's use: a lore counter from a cheap Saga onto
        a dearer one. A move is a removal and a put (122.5), so the dearer
        Saga's next chapter triggers (714.2b) and the cheap one is rewound a
        chapter, which repeats when its next counter goes on. The target is
        the Saga of greatest mana value whose next chapter is live (not
        `_blind`) and whose draws pass the guards (`draws_ok`); the source,
        the Saga of least mana value with a lore counter, cheaper than the
        target. `nesting_when`: "main1" (the default) as main phase 1 begins,
        before a spell taps the land for {C} -- the shared payment taps a
        colourless land first, so in main phase 2 it is rarely untapped;
        "main2" with the sinks; "spare" with the sinks, the land tapped for
        mana LAST (`available_mana`), so it moves only from mana the turn
        did not need; "off" never (a {C} land). `nesting_source`: "cheap"
        (the owner's, above) or "repeat" (the dearest Saga whose current
        chapter is worth firing again)."""
        for p in [p for p in self.board if p.card.name == "Nesting Grounds"]:
            if p.tapped or self.result is not None:
                continue
            S.prune(self)
            sagas = S.sagas(self)
            targets = [s for s in sagas
                       if S.lore_of(self, s) < S.final_chapter(s.card)
                       and CHAPTERS[s.card.name].get(S.lore_of(self, s) + 1)
                       not in (None, _blind)
                       and self.draws_ok(self.lore_draws(s, self.season(1)))]
            if not targets:
                return
            target = max(targets, key=lambda s: (s.card.mv,
                                                 S.lore_of(self, s)))
            if self.cfg.get("nesting_source", "cheap") == "repeat":
                # THE REPEAT (§0z304): the giving Saga's current chapter
                # fires again when its next counter goes on (714.2b), so
                # give from the dearest Saga whose current chapter is live
                # and repeatable (not a flip, not NO_COPY's) and whose
                # repeat's draws pass the guards -- never one whose next
                # chapter is its last (a final, and the lock, kept).
                sources = []
                for s in sagas:
                    lore = S.lore_of(self, s)
                    if s is target or lore < 1 \
                            or lore + 1 >= S.final_chapter(s.card):
                        continue
                    ch = CHAPTERS[s.card.name].get(lore)
                    if ch in (None, _blind) or ch in NO_COPY:
                        continue
                    if not self.draws_ok(chapter_draws(self, s.card, lore)):
                        continue
                    sources.append(s)
                if not sources:
                    return
                source = max(sources, key=lambda s: (s.card.mv,
                                                     S.lore_of(self, s)))
            else:
                sources = [s for s in sagas if s is not target
                           and S.lore_of(self, s) > 0
                           and s.card.mv < target.card.mv]
                if not sources:
                    return
                source = min(sources, key=lambda s: (s.card.mv,
                                                     -S.lore_of(self, s)))
            p.tapped = True                 # its own {T}, not a mana source
            if not self.pay({"gen": 1}):
                p.tapped = False
                return
            self.m["nesting_moves"] += 1
            S.remove_lore(self, source, 1)
            S.put_lore(self, target, 1)

    def elixir_step(self):
        """ELIXIR OF IMMORTALITY (§0z304): "{2}, {T}: You gain 5 life.
        Shuffle this artifact and your graveyard into their owner's
        library." The owner's use: against decking. Activated with the
        sinks, from spare mana, while the library is at most
        `elixir_library` (20) cards or life at most `elixir_life` (10). The
        graveyard goes back with it: Eternal Witness and Rydia lose their
        targets, and the Sagas in it can be drawn again."""
        for p in [p for p in self.board
                  if p.card.name == "Elixir of Immortality"]:
            if p.tapped or self.result is not None:
                continue
            if not (len(self.library) <= self.cfg.get("elixir_library", 20)
                    or self.your_life <= self.cfg.get("elixir_life", 10)):
                continue
            p.tapped = True
            if not self.pay({"gen": 2}):
                p.tapped = False
                continue
            self.m["elixir_uses"] += 1
            self.m["elixir_returned"] += len(self.graveyard) + 1
            self.gain_life(5)
            self.board.remove(p)
            self.library += [p.card] + self.graveyard
            self.graveyard = []
            crn_shuffle(self, "elixir", self.library)

    def dathon_step(self, phase="main2"):
        """DATHON: "{2}: Choose a counter on target enchantment you control.
        Put another counter of that kind on it. Activate only as a sorcery."
        A lore counter, while {2} is left (`dathon_sink`).

        The pilot's choices (§0z314). ADOPTED 2026-12-08, on two seed
        blocks (+0.0092 / +0.0149 at T20 over the rule before, which is
        `dathon_keep=False, dathon_skip="none"`): keep a response's cost,
        skip a Saga the counter would end. The rest stay at the old rule:
        `dathon_pick` -- which Saga: "near" the one closest to its last
        chapter, "far" the one with the most chapters left, "dear" the
        highest mana value; a noncreature Saga first in each. `dathon_keep`
        -- True keeps the cost of the cheapest held response (a counterspell
        or an instant answer, `reserve_holds`' set) untapped. `dathon_when`
        -- "both" sinks in main phase 1 before combat and in main phase 2,
        "main2" in main phase 2 only. `dathon_skip` -- which Sagas it never
        takes: "none"; "creature", a creature Saga (its last chapter
        sacrifices the body); "ending", a creature Saga and any Saga one
        counter from its last chapter that does not flip (`BACK_FACE`),
        since that chapter ends it."""
        if self.commander_perm(DATHON) is None \
                or not self.cfg.get("dathon_sink", True):
            return
        if phase == "main1" and self.cfg.get("dathon_when", "both") == "main2":
            return
        how = self.cfg.get("dathon_pick", "near")
        for _ in range(int(self.cfg.get("dathon_max", 20))):
            # The held response, read each step (§0z322, §0z19): a chapter
            # this sink fires can draw one (Kuruk II drew a Counterspell and
            # the next step spent its {U}{U}).
            keep = (self.dathon_reserve()
                    if self.cfg.get("dathon_keep", True) else None)
            S.prune(self)
            pool = [s for s in S.sagas(self) if S.lore_of(self, s) > 0
                    and self.draws_ok(self.lore_draws(s, self.season(1)))
                    and not self.dathon_skips(s)]
            if not pool or self.result is not None:
                return
            if how == "far":
                key = (lambda s: (s.card.is_creature,
                                  S.lore_of(self, s) - S.final_chapter(s.card)))
            elif how == "dear":
                key = (lambda s: (s.card.is_creature, -s.card.mv))
            else:
                key = (lambda s: (s.card.is_creature,
                                  S.final_chapter(s.card) - S.lore_of(self, s)))
            pick = min(pool, key=key)
            if keep is not None and not self.can_afford(
                    OPP._add_costs(self.dathon_cost(), keep)):
                self.m["dathon_kept"] += 1
                return
            if not self.pay(self.dathon_cost()):
                return
            self.m["dathon_lore"] += 1
            S.put_lore(self, pick, 1)

    def creature_ability_cost(self, cost):
        """TRAINING GROUNDS (§0z319): "Activated abilities of creatures you
        control cost {2} less to activate. This effect can't reduce the mana
        in that cost to less than one mana." Off the generic part only (a
        coloured pip is not reduced), and never below one mana in all."""
        n = self.count("Training Grounds")
        if not n:
            return cost
        gen = cost.get("gen", 0)
        cut = min(gen, 2 * n, sum(cost.values()) - 1)
        if cut <= 0:
            return cost
        return dict(cost, gen=gen - cut)

    def dathon_cost(self):
        """Dathon's {2}, after Training Grounds (§0z319)."""
        return self.creature_ability_cost({"gen": 2})

    def dathon_skips(self, saga) -> bool:
        """`dathon_skip` (§0z314): a Saga the sink leaves alone."""
        skip = self.cfg.get("dathon_skip", "ending")
        if skip == "none":
            return False
        if saga.card.is_creature:
            return True
        return (skip == "ending" and saga.card.name not in BACK_FACE
                and S.lore_of(self, saga) + self.season(1)
                >= S.final_chapter(saga.card))

    def dathon_reserve(self):
        """The cost `dathon_keep` holds back: the cheapest held response in
        hand that could be paid now, or None (`OPP.reserve_holds`' set)."""
        held = [c for c in self.hand if OPP.pure_response(self, c)
                or ("Instant" in c.types and c.name in OPP.ANSWERS)]
        if not held:
            return None
        keep = OPP._by_cost(held)[0]
        # What it will cost when cast (`cost_of`, §0z322: Geist's {1} off
        # it), not its printed cost.
        cost = dict(self.cost_of(keep))
        return cost if self.can_afford(cost) else None

    def sigurd_boast(self):
        """SIGURD's boast, {1}, once a turn, only if he attacked: a lore
        counter on the Saga with the highest mana value (`sigurd_boast`)."""
        sig = self.commander_perm(SIGURD)
        if (sig is None or not self.attacked or self.boasted
                or self.cfg.get("sigurd_boast", "add") != "add"):
            return
        S.prune(self)
        pool = S.sagas(self)
        if self.trigger_guard():
            # §0z42's guard (§0z321): only a Saga whose next chapter's draws
            # pass it; none, no boast.
            safe = [q for q in pool
                    if self.draws_ok(self.lore_draws(q, self.season(1)))]
            if pool and not safe:
                self.m["commander_guard_skips"] += 1
            pool = safe
        if not pool or not self.pay({"gen": 1}):
            return
        self.boasted = True
        self.m["sigurd_boasts"] += 1
        S.put_lore(self, max(pool, key=lambda s: s.card.mv), 1)

    def garnet_attacks(self, garnet):
        """GARNET: remove a lore counter from each of any number of Sagas
        (`garnet_rewind`), a +1/+1 counter on her for each."""
        if self.cfg.get("garnet_rewind", "all") == "none":
            return
        S.prune(self)
        took = 0
        for s in S.sagas(self):
            # §0z42's guard (§0z321): a rewound chapter triggers again when
            # the next counter goes on (714.3c) and its draws are not a
            # choice then, so a Saga whose rewound chapter would draw past
            # the reserve is not rewound ("any number of Sagas").
            if self.trigger_guard() and not self.draws_ok(
                    chapter_draws(self, s.card, S.lore_of(self, s))):
                self.m["commander_guard_skips"] += 1
                continue
            took += S.remove_lore(self, s, 1)
        self.add_counters(garnet, took)
        self.m["garnet_rewinds"] += took

    def sinks(self):
        """Main phase 2: what mana is left. Elixir of Immortality (§0z304),
        Dathon's counters, Nesting Grounds under "main2", O'aka's and
        Power Conduit's counter removal, Karn's Bastion ({4}, {T}:
        proliferate), Hall of Heliod's Generosity ({1}{W}, {T}: an
        enchantment card from the graveyard on top), Avatar Roku's Dragons,
        Food ({2}, {T}, sacrifice: gain 3 life)."""
        self.elixir_step()
        if self.cfg.get("nesting_when", "main1") in ("main2", "spare"):
            self.nesting_step()     # before Dathon's: {1}, and a repeat
        self.dathon_step()
        self.counter_removal()
        for p in [p for p in self.board if p.card.name == "Karn's Bastion"]:
            if p.tapped or self.result is not None:
                continue
            if not S.sagas(self) and not any(q.counters for q in self.board):
                continue
            # §0z322: Dathon's sink's guards (§0z314), which this identical
            # sink lacked -- nothing to grow (`proliferate_takes`, creatures
            # with counters), and the held response's mana kept
            # (`dathon_reserve`, under `dathon_keep`).
            grows = (any(q.counters > 0 for q in self.creatures())
                     or any(S.lore_of(self, q) > 0
                            and self.proliferate_takes(q)
                            for q in S.sagas(self)))
            keep = (self.dathon_reserve()
                    if self.cfg.get("dathon_keep", True) else None)
            if not grows or (keep is not None and not self.can_afford(
                    OPP._add_costs({"gen": 4}, keep))):
                self.m["bastion_held"] += 1
                continue
            p.tapped = True                 # its own {T}, not a mana source
            if not self.pay({"gen": 4}):
                p.tapped = False
                continue
            self.m["bastion_proliferates"] += 1
            self.proliferate()
        for p in [p for p in self.board
                  if p.card.name == "Hall of Heliod's Generosity"]:
            card = self.best_card([c for c in self.graveyard
                                   if "Enchantment" in c.types])
            if p.tapped or card is None:
                continue
            p.tapped = True
            if not self.pay({"gen": 1, "W": 1}):
                p.tapped = False
                continue
            self.take(self.graveyard, card)
            self.library.append(card)
            self.m["hall_returns"] += 1
        self.kuruk_waterbend()
        self.roku_dragons()
        self.crack_clues()
        for p in [p for p in self.board if "food" in p.card.tags and not p.tapped]:
            if not self.pay({"gen": 2}):
                break
            self.board.remove(p)
            self.gain_life(3)
            self.m["food_eaten"] += 1
        self.dathon_counters()

    # -- the turn ---------------------------------------------------------------

    def draw_step(self):
        self.in_draw_step = True
        since = len(self.hand)
        self.draw(1)
        self.in_draw_step = False
        # SYLVAN LIBRARY, the shared rule (§0z290).
        EN.sylvan_library(self, since)

    def attackers(self):
        out = []
        for p in self.creatures():
            if p.tapped or (p.sick and not p.card.haste
                                and id(p) not in self.hasty
                                and id(p) not in self.earthbent) \
                    or self.power_of(p) <= 0:
                continue
            if "defender" in p.card.tags:
                continue
            # MAXIMUM CARNAGE I: "each creature attacks each combat if
            # able" -- nobody is kept home (§0z400).
            if not self.attacks_turned_away and (
                    p.card.name in ("Satsuki, the Living Lore",
                                    "Sanctum Weaver")
                    or p.card is self.commander
                    and p.card.name in (NARCI, DATHON)
                    and not self.cfg.get("commander_attacks", False)):
                continue
            out.append(p)
        return out

    # ---- combat (BaseGame.combat, §0z328 Stage 2.1) --------------------
    def attack_candidates(self):
        return self.attackers()

    def declare_attackers(self, attackers):
        self.attacked = any(p.card is self.commander for p in attackers)
        for p in attackers:
            if OPP.taps_to_attack(self, p):
                p.tapped = True
        garnet = self.commander_perm(GARNET)
        if garnet is not None and any(p is garnet for p in attackers):
            self.garnet_attacks(garnet)
        for p in attackers:
            if p.card.name == ARCHITECT.name:
                self.tokens(SPIRIT, 1)       # "attacks or blocks"
            elif p.card.name == GOBLIN_SHAMAN.name:
                self.tokens(TREASURE, 1)     # "attacks, create a Treasure"
        self.chong_and_lily(attackers)
        if self.hidden_ones:
            # ORIGIN OF THE HIDDEN ONES III: "Whenever an Assassin you
            # control attacks this turn, create a 1/1 black Assassin creature
            # token with menace that's tapped and attacking." Entered
            # attacking, so it was never declared (§0z125's rule).
            n = sum(1 for p in attackers if p.card.name == ASSASSIN.name)
            attackers = attackers + self.tokens(ASSASSIN, n, tapped=True)
        self.sigurd_boast()
        return [p for p in attackers if p in self.board]

    def end_of_combat(self, attackers, dmg):
        self.record_combat(dmg)
        OPP.combat_lifelink(self, attackers)
        self.likeness_untaps()
        for p in self.hits_now:
            if p.card.name in ("Grateful Apparition", "Thrummingbird"):
                self.proliferate()
        self.stamp_combat_lethal()

    def likeness_untaps(self):
        """LIKENESS OF THE SEEKER: "Whenever this creature becomes blocked,
        untap up to three lands you control." Blocked: it attacked a player
        and did not connect (§0z400)."""
        if not isinstance(self.attacked, list):
            return
        for _opp, group in self.attacked:
            for p in group:
                if p.card.name != LIKENESS.name \
                        or any(q is p for q in self.hits_now):
                    continue
                tapped = [q for q in self.board if q.card.is_land and q.tapped]
                for q in tapped[:3]:
                    q.tapped = False
                self.m["likeness_blocked"] += 1
                self.m["likeness_untaps"] += min(3, len(tapped))

    def chong_and_lily(self, attackers):
        """CHONG AND LILY, NOMADS: "Whenever one or more Bards you control
        attack, choose one -- Put a lore counter on each of any number of
        target Sagas you control; or creatures you control get +1/+0 until
        end of turn for each lore counter among Sagas you control." The
        lore mode, on every Saga (`chong_mode`)."""
        if not self.has("Chong and Lily, Nomads") or not any(
                "Bard" in subtypes(p.card) for p in attackers):
            return
        S.prune(self)
        self.m["chong_triggers"] += 1
        if self.cfg.get("chong_mode", "lore") == "pump":
            n = sum(S.lore_of(self, s) for s in S.sagas(self))
            self.pump_team(n, 0)
            return
        for s in list(S.sagas(self)):
            if self.result is not None:
                return
            S.put_lore(self, s, 1)

    def kiki_step(self):
        """REFLECTION OF KIKI-JIKI: "{1}, {T}: Create a token that's a copy of
        another target nonlegendary creature you control, except it has
        haste. Sacrifice it at the beginning of the next end step." Sorcery
        timing chosen by the pilot: after main phase 1, so the copy attacks.
        The copy of the creature with the greatest power."""
        for k in [p for p in self.board if p.card.name == KIKI.name]:
            if k.tapped or k.sick or self.result is not None:
                continue
            pool = [p for p in self.creatures() if p is not k
                    and p.card.name not in LEGENDARY
                    and not p.card.is_land
                    and "legendary" not in p.card.tags]
            # The copiable size (`base_pt`, §0z322), not counters or pumps.
            best = max(pool, key=lambda p: (self.base_pt(p)[0],
                                            p.card is self.commander),
                       default=None)
            if best is None or not self.draws_ok(self.entry_draws(best.card)) \
                    or not self.pay({"gen": 1}):
                continue
            k.tapped = True
            self.m["kiki_copies"] += 1
            self.sac_at_end += self.tokens(copy_of(best.card), 1, hasty=True)

    def end_step(self):
        """Your end step: Kiki-Jiki's copies are sacrificed."""
        for p in self.sac_at_end:
            self.sacrifice(p)
        self.sac_at_end = []

    def end_turn(self):
        """514.2: until-end-of-turn effects end at your cleanup step."""
        self.give_borrowed_back()
        self.khan_mark = None
        self.eot = {}
        for k in self.spun:                    # Destiny Spinner's lands
            self.earthbent.pop(k, None)
        self.spun = set()
        self.flying_eot = set()
        self.keywords_eot = {}
        self.lifelink_eot = set()
        self.vigilance_eot = set()
        self.indestructible_eot = set()
        self.stampede_bonus = 0
        self.mog_copies = 0
        self.fenrir_next = 0
        self.hasty = set()
        self.hidden_ones = False
        self.empty_pool()
        # THE LEGEND OF ROKU I: "Until the end of your next turn, you may play
        # those cards." What was not played stays exiled.
        for c in [c for c in self.playable
                  if self.playable_until.get(id(c), 0) <= self.turn]:
            self.take(self.playable, c)
            self.exile.append(c)
            self.m["heaven_expired" if c.name == "Heaven Sent"
                   else "roku_expired"] += 1

    # ---- the turn's phases (BaseGame.take_turn, §0z328) ---------------
    EOT_STATE = ("stampede_bonus",)    # Overwhelming Stampede
    # A decided game stops after every phase up to main 2 (and mid-phase,
    # where a hook returns), and before the pod's round.
    TURN_GATES = frozenset({"upkeep", "draw", "main1", "combat", "main2",
                            "cleanup"})
    TURN_STATE = {"attacked": False, "boasted": False}

    def before_untap(self):
        self.attacks_turned_away = False      # "until your next turn"
        self.earthbend_returns()       # 701.66a: died on the pod's turns

    def after_untap(self):
        self.pace_lib0 = len(self.library)   # §0z295: this turn's draw budget

    def turn_upkeep(self):
        self.upkeep()                  # Mystic Remora, the pod's taxes owed

    def turn_draw(self):
        self.draw_step()

    def turn_main1(self):
        self.precombat = True          # §0z291: earthbent lands kept to attack
        self.plan_triggers()           # §0z297: the batch read whole
        self.in_batch = True
        S.precombat_main(self)         # 714.3c: lore as main phase 1 begins
        self.in_batch = False
        if self.result is not None:
            return
        for s in S.sagas(self):
            if s.card.name == "There and Back Again" \
                    and S.lore_of(self, s) > 1:
                self.hold_back(s)      # "as long as you control this Saga"
        self.channel_step()            # a channel land as an answer, §0z291
        if self.result is not None:
            return
        self.land_step()
        self.satsuki_step()
        if self.cfg.get("nesting_when", "main1") == "main1":
            self.nesting_step()        # before a spell taps it, §0z304
        self.rift_step()
        self.main_phase(precombat=True)
        while self.result is None and self.late_land("main1"):   # §0z301
            self.main_phase(precombat=True)
        if self.result is not None:
            return
        self.rydia_step()              # a Saga back, hasty, before the sink
        if self.result is not None:
            return
        self.dathon_step("main1")      # sorcery speed, before combat
        if self.result is None and self.cfg.get("sink_then_cast", True):
            # §0z322: the chapters the sink fired may float mana (Maximum
            # Carnage II's {R}{R}{R}, Roku II) or draw cards; main phase 1 is
            # still on, so they are spent and cast before the pool empties.
            # `sink_then_cast` False strands them, the old turn.
            self.main_phase(precombat=True)
        self.kiki_step()               # a hasty copy, to attack
        self.spinner_step()            # what mana is left

    def turn_combat(self):
        self.empty_pool()              # main phase 1 ends (106.4)
        self.take_borrowed()           # The Wrath of Khan I
        self.combat()
        self.precombat = False

    def turn_main2(self):
        self.empty_pool()              # combat ends
        self.earthbend_returns()       # 701.66a: died blocked
        self.late_land("main2")        # main 2 begins: combat's draws, §0z301
        self.main_phase(precombat=False)
        if self.result is not None:
            return
        self.sinks()
        if self.result is not None:
            return
        if self.cfg.get("sink_then_cast", True):
            # §0z322: what the sinks' chapters made or drew, cast in the main
            # phase they resolved in, then the sinks once more on what is left.
            self.main_phase(precombat=False)
            if self.result is None:
                self.sinks()
            if self.result is not None:
                return
        while self.result is None and self.late_land("sinks"):   # the sinks' draws
            self.main_phase(precombat=False)
            if self.result is None:
                self.sinks()

    def turn_end(self):
        EN.cycle_step(self, self.pay)  # Scattered Groves, §0z226: the turn's mana
        self.end_step()                # Kiki-Jiki's copies are sacrificed

    def floated_mana(self) -> int:
        return len(self.available_mana(sacrificial=False))

    def turn_cleanup(self):
        self.cleanup()                 # discard to seven, CR 514.1, §0z171

    def after_cleanup(self):
        self.end_turn()                # 514.2


# ---------------------------------------------------------------------------
# CHAPTERS: what each chapter does, by name. The chapter NUMBERS are checked
# against the generated text at import (`sagas.check_chapters`). Each entry
# quotes its card (Scryfall, 2026-12-01).
# ---------------------------------------------------------------------------

def _tokens(card, n=1):
    return lambda g, s: g.tokens(card, n)


def _counters(n, k=1):
    """"Put n +1/+1 counters on [each of up to k] target creature[s]"."""
    def f(g, s):
        for p in g.best_creatures(k):
            g.add_counters(p, n)
    return f


def _counters_each(n):
    def f(g, s):
        for p in g.creatures():
            g.add_counters(p, n)
    return f


def _life(n):
    return lambda g, s: g.gain_life(n)


def _draw(n):
    return lambda g, s: g.draw(n)


def _flip(g, s):
    g.flip(s)


def _blind(g, s):
    g.m["chapters_blind"] += 1


def _bahamut_4(g, s):
    # "deals damage equal to the total mana value of other permanents you
    # control to each opponent"
    # Every other permanent: a token copy of a card has that card's mana
    # value (707.2); a plain token's is 0 (§0z322: tokens were left out).
    x = sum(p.card.mv for p in g.board if p is not s)
    g.deal_pod_damage(x * OPP.pod_size(g), each=True)
    g.m["bahamut_damage"] += x


def _knights_5(g, s):
    # "Other creatures you control get +2/+2 until end of turn. Put an
    # indestructible counter on each of them."
    for p in g.creatures():
        if p is s:
            continue
        g.pump(p, 2, 2)
        g.indestructible_counters.add(id(p))


def _ecd_3(g, s):
    # "Return target creature or planeswalker card from your graveyard to
    # the battlefield. Put a +1/+1 counter or a loyalty counter on it."
    g.reanimate(lambda c: True, counters=1)


def _mending_12(g, s):
    # "Mill two cards, then you may return a creature card from your
    # graveyard to your hand."
    g.mill(2)
    g.regrow(lambda c: c.is_creature)


def _mending_3(g, s):
    # "Return all land cards from your graveyard to the battlefield, then
    # shuffle your graveyard into your library."
    for c in [c for c in g.graveyard if c.is_land]:
        g.take(g.graveyard, c)
        g.put_land(c, tapped=None)      # the land's own rule (§0z322)
    g.library.extend(g.graveyard)
    g.graveyard.clear()
    crn_shuffle(g, "mending", g.library)


def _freyalise_12(g, s):
    # "Until your next turn, creatures you control gain '{T}: Add one mana
    # of any color.'"
    g.freyalise_until = g.turn + 1


def _freyalise_3(g, s):
    # "Put a +1/+1 counter on each creature you control. Those creatures
    # gain vigilance, trample, and indestructible until end of turn."
    for p in g.creatures():
        g.add_counters(p, 1)
        g.vigilance_eot.add(id(p))
        g.indestructible_eot.add(id(p))
    g.stampede_bonus = 1


def _herbs_1(g, s):
    _counters(1)(g, s)
    g.tokens(FOOD, 1)


def _herbs_2(g, s):
    g.draw(1)
    g.tokens(FOOD, 1)


def _herbs_3(g, s):
    # "Create a 1/1 white Halfling creature token for each Food you control."
    g.tokens(HALFLING, sum(1 for p in g.board if "food" in p.card.tags))


def _mog_23(g, s):
    # "Whenever you cast a noncreature spell this turn, create a token
    # that's a copy of a non-Saga token you control."
    g.mog_copies += 1


def _mog_4(g, s):
    # "Put two +1/+1 counters on each other Moogle you control."
    for p in g.creatures():
        if p is not s and "Moogle" in subtypes(p.card):
            g.add_counters(p, 2)


def _azusa_1(g, s):
    # "You may play an additional land this turn."
    g.land_drops += 1
    g.land_step(every_drop=False)


def _weatherseed_1(g, s):
    g.fetch_land(lambda c: c.name in BASIC_LANDS)


def _weatherseed_3(g, s):
    # "Target creature you control gets +X/+X and gains trample until end
    # of turn, where X is the number of basic land types among lands you
    # control." The trample by `grant` (§0z321).
    kinds = set()
    for p in g.board:
        if p.card.is_land:
            kinds |= set(LAND_TYPES.get(p.card.name, ()))
    x = len(kinds)
    target = g.best_creature()
    g.pump(target, x, x)
    g.grant(target, "trample")                      # §0z321


def _iroan_3(g, s):
    # "If you control a creature with power 4 or greater, draw two cards."
    if any(g.power_of(p) >= 4 for p in g.creatures()):
        g.draw(2)


def _boseiju_1(g, s):
    # "Search your library for up to two basic Forest cards ... into your hand"
    g.fetch_land(lambda c: c.name == "Forest", to="hand", n=2)


def _land_to_top(g, s):
    # "Put up to one target land card from your graveyard on top of your
    # library." UP TO ONE: it replaces the next draw with a land, so the
    # pilot takes it only while land-light (§0z322, `boseiju_top`): fewer
    # than `boseiju_top_lands` (6) lands out and none in hand. "always" is
    # the old rule, which did it every time.
    if g.cfg.get("boseiju_top", "light") != "always":
        out = sum(1 for p in g.board if p.card.is_land)
        if (out >= g.cfg.get("boseiju_top_lands", 6)
                or any(c.is_land for c in g.hand)):
            g.m["boseiju_top_declined"] += 1
            return
    c = next((c for c in g.graveyard if c.is_land), None)
    if c is not None:
        g.take(g.graveyard, c)
        g.library.append(c)


def _mice_4(g, s):
    # "Creatures you control get +1/+1 and gain vigilance until end of turn."
    for p in g.creatures():
        g.pump(p, 1, 1)
        g.vigilance_eot.add(id(p))


def _bretagard_3(g, s):
    # "Choose any number of artifact tokens and/or creature tokens you
    # control with different names. For each of them, create a token that's
    # a copy of it."
    seen = {}
    for p in g.board:
        if p.is_token and "legendary" not in p.card.tags \
                and (p.card.is_creature or "Artifact" in p.card.types):
            seen.setdefault(p.card.name, p)
    for p in seen.values():
        g.tokens(p.card, 1)


def _sweettooth_3(g, s):
    # "Put X +1/+1 counters on target creature you control, where X is one
    # plus the number of Foods you control."
    x = 1 + sum(1 for p in g.board if "food" in p.card.tags)
    g.add_counters(g.best_creature(), x)


def _hunger_4(g, s):
    # "Sacrifice any number of creatures. Search your library and/or
    # graveyard for a creature card with mana value less than or equal to
    # the number of creatures sacrificed this way and put it onto the
    # battlefield." Tokens only, the fewest that reach the best card.
    fodder = sorted([p for p in g.creatures() if p.is_token],
                    key=lambda p: g.power_of(p))
    pool = [c for c in g.library + g.graveyard
            if c.is_creature and c.mv <= len(fodder)
            and not (c.name in LEGENDARY and g.has(c.name))]
    pick = g.best_card(pool)
    if pick is None:
        return
    for p in fodder[:pick.mv]:
        g.sacrifice(p)
    from_library = any(c is pick for c in g.library)
    g.take(g.library if from_library else g.graveyard, pick)
    if from_library:
        crn_shuffle(g, "hunger", g.library)
    g.enter_permanent(pick)
    g.m["hunger_tutors"] += 1


def _huntsman_2(g, s):
    # "You may sacrifice a creature. If you do, search your library for a
    # creature or basic land card, reveal it, put it into your hand." The
    # weakest token, for the best creature card.
    toks = [p for p in g.creatures() if p.is_token]
    pick = g.best_card([c for c in g.library if c.is_creature])
    if not toks or pick is None:
        return
    g.sacrifice(min(toks, key=lambda p: g.power_of(p)))
    g.take(g.library, pick)
    g.hand.append(pick)
    crn_shuffle(g, "huntsman", g.library)


def _huntsman_3(g, s):
    # "Up to two target creatures each get +2/+2 and gain trample until end
    # of turn." (§0z321: the trample, by `grant`.)
    for p in g.best_creatures(2):
        g.pump(p, 2, 2)
        g.grant(p, "trample")


def _team_trample(g, s):
    # "Creatures you control gain trample until end of turn."
    g.stampede_bonus = 1


def _plains_to_hand(g, s):
    g.fetch_land(lambda c: c.name == "Plains", to="hand")


def _eiganjo_2(g, s):
    # "You may discard a card. When you do, return target permanent card
    # with mana value 2 or less from your graveyard to the battlefield
    # tapped." A surplus land is discarded, only when there is a target.
    target = g.best_card([c for c in g.graveyard
                          if c.is_permanent and not c.is_land and c.mv <= 2])
    lands = [c for c in g.hand if c.is_land]
    if target is None or len(lands) < 2:
        return
    g.take(g.hand, lands[0])
    EN.put_discarded(g, lands[0])
    g.take(g.graveyard, target)
    g.enter_permanent(target, tapped=True)


def _scry(n):
    return lambda g, s: EN.scry(g, n)


def _helvault_3(g, s):
    g.tokens(AVACYN, 1)


def _tinuviel_1(g, s):
    # "Target creature you control gains indestructible for as long as you
    # control this Saga."
    best = g.best_creature()
    if best is not None:
        g.tinuviel[id(s)] = best


def _tinuviel_3(g, s):
    for p in g.best_creatures(2):
        g.lifelink_eot.add(id(p))


def _choco(g, s):
    # "Other creatures you control get +1/+0 until end of turn."
    g.pump_team(1, 0, other=s)


def _benalia_3(g, s):
    # "Knights you control get +2/+1 until end of turn."
    g.pump_team(2, 1, pred=lambda p: "Knight" in subtypes(p.card))


def _leaves_1(g, s):
    g.mill(3)
    g.tokens(FOOD, 1)


def _leaves_3(g, s):
    # "Draw a card if there's a creature or Lesson card in your graveyard."
    if any(c.is_creature for c in g.graveyard):
        g.draw(1)


def _spider_3(g, s):
    # "Target creature you control gains double strike until end of turn."
    # (§0z321; blind before.)
    g.grant(g.best_creature(), "double strike")


def _hulk_3(g, s):
    # "Target creature you control gets +3/+3 and gains trample until end of
    # turn." (§0z321: the trample, by `grant`.)
    target = g.best_creature()
    g.pump(target, 3, 3)
    g.grant(target, "trample")


def _mountain_1(g, s):
    # "Recruit. (Draw a card, then discard a card. If you discarded a
    # nonland card, create a 1/1 white Human Soldier creature token.)"
    g.draw(1)
    if not g.hand:
        return
    lands = [c for c in g.hand if c.is_land]
    nland = sum(1 for p in g.board if p.card.is_land)
    if lands and nland + len(lands) > 5:
        gone = lands[0]
    else:
        gone = min(g.hand, key=lambda c: (not c.is_land, c.priority))
    g.take(g.hand, gone)
    EN.put_discarded(g, gone)
    if not gone.is_land:
        g.tokens(SOLDIER, 1)


def _mountain_2(g, s):
    g.reanimate(lambda c: c.mv <= 3)


def _gerrard_3(g, s):
    # "gains flying, first strike, and lifelink until end of turn" -- the
    # first strike by `grant` since §0z321.
    best = g.best_creature()
    if best is not None:
        g.flying_eot.add(id(best))
        g.lifelink_eot.add(id(best))
        g.grant(best, "first strike")


def _impostor_3(g, s):
    # "Exile a creature with the greatest power among creatures target
    # opponent controls." The target is the opponent, so `answer_reach`
    # has no permanent to read: the reach is a creature, one.
    g.answer_chapter(s, reach=OPP.Reach(frozenset({"Creature"}), 1, 99, 0))


def _valley_2(g, s):
    # "This Saga gains 'Landfall -- Whenever a land you control enters,
    # create a 1/1 green Elf creature token.'"
    g.valley.add(id(s))


def _valley_34(g, s):
    # "Elves you control get +1/+0 and gain vigilance until end of turn."
    for p in g.creatures():
        if "Elf" in subtypes(p.card):
            g.pump(p, 1, 0)
            g.vigilance_eot.add(id(p))


def _spider_2(g, s):
    g.add_counters(g.best_creature(), 1)


def _kraven_1(g, s):
    g.mill(5)
    _blind(g, s)                  # its damage is to a creature: §4


def _kraven_2(g, s):
    g.pump(g.best_creature(), 2, 2)


def _regrow_creature(g, s):
    g.regrow(lambda c: c.is_creature)


def _binding_3(g, s):
    # "Return target creature or land card from your graveyard to your hand."
    g.regrow(lambda c: c.is_creature or c.is_land)


def _magus(g, s):
    # "Choose one at random -- Combine Powers! (three +1/+1 counters on
    # target creature); Defense! (a shield counter, you gain 3 life);
    # Fight!" Addressed randomness (§0z17).
    mode = crn_randrange(g, "magus_sisters", 3)
    g.m["magus_mode_" + str(mode)] += 1
    if mode == 0:
        g.add_counters(g.best_creature(), 3)
    elif mode == 1:
        g.gain_life(3)                # the shield counter is blind
    else:
        _blind(g, s)


def _avengers_2(g, s):
    # "You may put a Hero creature card with mana value 3 or less from your
    # hand onto the battlefield. If you don't, draw a card." No Heroes.
    g.draw(1)


def _fenrir_2(g, s):
    g.fenrir_next = 1


def _fenrir_3(g, s):
    # "Draw a card if you control the creature with the greatest power or
    # tied for the greatest power." §0z322: against the pod's BODIES, which
    # carry power since §0z200 -- the old reading ("the pod's bodies have no
    # power", a creature of power `fenrir_power` 4 or more) is
    # `fenrir_vs_bodies` False.
    mine = max((g.power_of(p) for p in g.creatures()), default=None)
    if mine is None:
        return
    if g.cfg.get("fenrir_vs_bodies", True):
        theirs = max((b.power for o in OPP.living(g)
                      for b in OPP.pod_bodies(g, o)), default=None)
        if theirs is None or mine >= theirs:
            g.draw(1)
            g.m["fenrir_draws"] += 1
        return
    if mine >= g.cfg.get("fenrir_power", 4):
        g.draw(1)
        g.m["fenrir_draws"] += 1


def _titan_2(g, s):
    # "Return all land cards from your graveyard to the battlefield tapped."
    for c in [c for c in g.graveyard if c.is_land]:
        g.take(g.graveyard, c)
        g.put_land(c, tapped=True)


def _titan_3(g, s):
    # "another target creature you control gains trample and gets +X/+X,
    # where X is the number of lands you control."
    x = sum(1 for p in g.board if p.card.is_land)
    target = g.best_creature(exclude=s)
    g.pump(target, x, x)
    g.grant(target, "trample")                      # §0z321


def _ixion_23(g, s):
    _counters(1, 2)(g, s)
    g.gain_life(2)


def _each_mills_3(g, s):
    g.mill(3)
    PD.they_mill(g, 3)                                       # §0z348


def _love_song_1(g, s):
    g.draw(2)
    # "Target opponent": the one with the fewest cards does least with them.
    PD.they_draw(g, 2, sorted(
        (o for o in OPP.living(g) if o.deck is not None),
        key=lambda o: len(o.deck.hand) + 4 * o.mana_left)[:1])


# ---------------------------------------------------------------------------
# The Dathon list's chapters (§0z287), each quoting its card (Scryfall,
# 2026-12-01).
# ---------------------------------------------------------------------------

def _worst(g):
    """The card a pilot discards (Pia, The Bath Song I/II, All Good
    Things...'s exile): a land once five are out; below that, the nonland
    worth least -- the lowest T20 row in the list's table
    (`decks/_return_rank.py`, Eternal Witness's measure, §0z298; a card with
    no row reads the median), or the lowest priority for a list with no
    table -- and a land only when the hand holds nothing else.

    §0z322: the old key `(not c.is_land, priority, mv)` put a land first AT
    ANY LAND COUNT, against this docstring, and among nonlands took the
    lowest `priority` -- the interaction, which sits at 2 to be cast LAST,
    not because it is worth least. `discard_rule` "legacy" restores it."""
    if not g.hand:
        return None
    if g.cfg.get("discard_rule", "row") == "legacy":
        lands_out = sum(1 for p in g.board if p.card.is_land)
        lands = [c for c in g.hand if c.is_land]
        if lands and lands_out >= 5:
            return lands[0]
        return min(g.hand, key=lambda c: (not c.is_land, c.priority, c.mv))
    lands_out = sum(1 for p in g.board if p.card.is_land)
    lands = [c for c in g.hand if c.is_land]
    if lands and lands_out >= 5:
        return lands[0]
    spells = [c for c in g.hand if not c.is_land]
    if not spells:
        return lands[0]
    from edhmc.decks._return_rank import RANK
    rank = RANK.get(g.cfg.get("rank_deck", "dathonlist"), {})
    if rank:
        rows = sorted(rank.values())
        median = rows[len(rows) // 2]
        return min(spells, key=lambda c: (rank.get(c.name, median), c.mv))
    return min(spells, key=lambda c: (c.priority, c.mv))


def _discard(g, card):
    if card is not None and g.take(g.hand, card):
        EN.put_discarded(g, card)
        g.m["discarded"] += 1


def _fable_2(g, s):
    # "You may discard up to two cards. If you do, draw that many cards."
    # Surplus lands only, once five are out.
    if sum(1 for p in g.board if p.card.is_land) < 5:
        return
    lands = [c for c in g.hand if c.is_land][:2]
    if not lands or not draw_is_safe(g, len(lands)):
        return
    for c in lands:
        _discard(g, c)
    g.draw(len(lands))


def _mountain_to_battlefield(g, s):
    # "Search your library for a Mountain card, put it onto the battlefield"
    # Untapped by the land's own rule (§0z322).
    g.fetch_land(lambda c: "Mountain" in LAND_TYPES.get(c.name, ()),
                 tapped=None)


def _song_1(g, s):
    EN.scry(g, 2)
    g.draw(2)


def _song_2(g, s):
    g.tokens(TREASURE, 1)
    g.tokens(SONG_BIRD, 1)


def _song_3(g, s):
    # "Put a flying counter on each creature you control without flying."
    for p in g.creatures():
        if not OPP.flying_of(g, p):
            g.flying_counters.add(id(p))


def _roar_3(g, s):
    # "Double the power and toughness of each creature you control until
    # end of turn."
    for p in g.creatures():
        g.pump(p, max(0, g.power_of(p)), max(0, g.toughness_of(p)))


def _tyrannic_1(g, s):
    # "You may put a creature card from your hand onto the battlefield."
    # No creature in the list has {X} in its cost.
    best = g.best_card([c for c in g.hand if c.is_creature
                        and not (c.name in LEGENDARY and g.has(c.name))])
    if best is not None:
        g.take(g.hand, best)
        g.enter_permanent(best)
        g.m["tyrannic_puts"] += 1


def _tyrannic_23(g, s):
    # "Double the number of each kind of counter on target creature you
    # control." The creature with the most +1/+1 counters.
    pool = [p for p in g.creatures() if p.counters > 0]
    if pool:
        best = max(pool, key=lambda p: (p.counters, g.power_of(p)))
        g.add_counters(best, best.counters)


def _arni_2(g, s):
    # "Add {R}. Put two +1/+1 counters on up to one target creature you
    # control."
    g.add_mana("R")
    g.add_counters(g.best_creature(), 2)


def _arni_3(g, s):
    # "You gain life equal to the greatest power among creatures you
    # control."
    g.gain_life(max([g.power_of(p) for p in g.creatures()] or [0]))


def _bath_12(g, s):
    # "Draw two cards, then discard a card."
    g.draw(2)
    _discard(g, _worst(g))


def _bath_3(g, s):
    # "Shuffle any number of target cards from your graveyard into your
    # library. Add {U}{U}." The Saga cards go back.
    back = [c for c in g.graveyard if S.is_saga(c)]
    for c in back:
        g.take(g.graveyard, c)
        g.library.append(c)
    if back:
        crn_shuffle(g, "bath_song", g.library)
    g.add_mana("U", 2)


def _kuruk_12(g, s):
    EN.scry(g, 2)
    g.draw(1)


def _misty(g, s):
    # "Create a Treasure token. Then if you control four or more Treasures,
    # sacrifice this Saga. If you do, create a 6/6 red Dragon creature
    # token with flying."
    g.tokens(TREASURE, 1)
    if sum(1 for p in g.board if "treasure" in p.card.tags) >= 4 \
            and S.on_battlefield(g, s):
        g.sacrifice(s)
        g.tokens(DRAGON, 1)
        g.m["misty_dragons"] += 1


def _heaven_3(g, s):
    # HEAVEN SENT III (§0z299): "This Saga deals 1 damage to each opponent.
    # Then if an opponent has 0 or less life, draw seven cards. Otherwise,
    # exile this Saga and you may cast it this turn." An opponent who was
    # alive and is now at 0 or less (its loss is a state-based action, after
    # the ability); the seven draws are mandatory. The recast is The Legend
    # of Roku I's zone (`playable`) until the end of THIS turn, so the main
    # phase casts it as any other card, and Dathon and the enchantresses
    # see a cast.
    alive = OPP.living(g)
    g.deal_pod_damage(1 * OPP.pod_size(g), each=True)
    if any(o.life <= 0 for o in alive):
        g.m["heaven_sevens"] += 1
        if g.result is None:
            g.draw(7)
        return
    if s in g.board:
        g.board.remove(s)
        S.prune(g)
        g.playable.append(s.card)
        g.playable_until[id(s.card)] = g.turn
        g.playable_src[id(s.card)] = "heaven"
        g.m["heaven_exiled"] += 1


def _carnage_3(g, s):
    # "This Saga deals 5 damage to each opponent."
    g.deal_pod_damage(5 * OPP.pod_size(g), each=True)


def _amass(n):
    # "Amass Orcs N. (Put a +1/+1 counter on an Army you control. ... If you
    # don't control an Army, create a 0/0 black Orc Army creature token
    # first.)"
    def f(g, s):
        army = next((p for p in g.board if p.card.name == ORC_ARMY.name), None)
        if army is None:
            army = g.tokens(ORC_ARMY, 1)[0]
        g.add_counters(army, n)
    return f


def _mazarbul_3(g, s):
    # "Creatures you control get +1/+0 and gain menace until end of turn."
    # The menace is blind (the pod reads it by name).
    g.pump_team(1, 0)


def _kumano_1(g, s):
    # "This Saga deals 1 damage to each opponent and each planeswalker they
    # control."
    g.deal_pod_damage(1 * OPP.pod_size(g), each=True)


def _hidden_1(g, s):
    # "This Saga deals 4 damage to any target": the opponent closest to
    # dying (`deal_pod_damage`'s single target).
    g.deal_pod_damage(4, each=False)


def _hidden_3(g, s):
    g.hidden_ones = True


def _vault87_2(g, s):
    # "Put a +1/+1 counter on target creature you control. It becomes a
    # Mutant in addition to its other types."
    best = g.best_creature()
    if best is not None:
        g.add_counters(best, 1)
        g.mutants.add(id(best))


def _vault87_3(g, s):
    # "Draw cards equal to the greatest power among Mutants you control."
    powers = [g.power_of(p) for p in g.creatures() if id(p) in g.mutants]
    if powers and max(powers) > 0:
        g.draw(max(powers))
        g.m["vault87_draws"] += max(powers)


def _folly_12(g, s):
    # "Choose target nontoken creature you control that doesn't have the
    # same name as a token you control. Create a token that's a copy of it,
    # except it isn't legendary, is a Reflection ... and has haste."
    tokens = {p.card.name for p in g.board if p.is_token}
    pool = [p for p in g.creatures() if not p.is_token
            and p.card.name not in tokens]
    best = g.best_creature(among=pool)
    if best is None:
        return
    for p in g.tokens(best.card, 1, hasty=True):
        g.reflections.add(id(p))
        g.m["folly_copies"] += 1


def _folly_3(g, s):
    # "Sacrifice all Reflections you control."
    for p in [p for p in g.board if id(p) in g.reflections]:
        g.sacrifice(p)
    g.reflections = set()


def _behold_2(g, s):
    # "If you have one or fewer cards in hand, draw four cards. Otherwise,
    # scry 2, then draw two cards."
    if len(g.hand) <= 1:
        g.draw(4)
    else:
        EN.scry(g, 2)
        g.draw(2)


def _kujata_1(g, s):
    # "Lightning -- This creature deals 3 damage to each of up to two target
    # creatures." §0z322: an answer, as Burn, Burn, Tree and Fern I, The
    # Wrath of Khan I and The Flux I are -- up to two creatures of
    # toughness 3 or less (a stated reach). It was `_blind`.
    g.answer_chapter(s, reach=OPP.Reach(frozenset({"Creature"}), 2, 3, 0,
                                           destroys=True))


def _kujata_2(g, s):
    # "Ice -- Up to three target creatures can't block this turn." §0z322:
    # the pod's three biggest untapped bodies (`opponents.cant_block_bodies`),
    # in main phase 1, before Kujata's own haste attack. It was `_blind`.
    OPP.cant_block_bodies(g, 3)


def _kujata_3(g, s):
    # "Discard a card, then draw two cards. When you discard a card this
    # way, this creature deals damage equal to that card's mana value to
    # each opponent." The card with the greatest mana value goes.
    gone = max(g.hand, key=lambda c: (c.mv, -c.priority), default=None)
    _discard(g, gone)
    g.draw(2)
    if gone is not None and gone.mv > 0:
        g.deal_pod_damage(gone.mv * OPP.pod_size(g), each=True)
        g.m["kujata_damage"] += gone.mv


def _burn_1(g, s):
    # "This Saga deals 6 damage to target creature an opponent controls."
    # Damage, so toughness 6 or less: a stated reach.
    g.answer_chapter(s, reach=OPP.Reach(frozenset({"Creature"}), 1, 6, 0,
                                           destroys=True))


def _float(colour, n=1):
    return lambda g, s: g.add_mana(colour, n)


# ---------------------------------------------------------------------------
# The owner's Dathon list's chapters (§0z290), each quoting its card
# (Scryfall, 2026-12-02).
# ---------------------------------------------------------------------------

def _kyoshi_1(g, s):
    # "Draw cards equal to the greatest power among creatures you control."
    x = max((g.power_of(p) for p in g.creatures()), default=0)
    if x > 0:
        g.draw(x)
        g.m["kyoshi_draws"] += x


def _kyoshi_2(g, s):
    # "Earthbend X, where X is the number of cards in your hand. That land
    # becomes an Island in addition to its other types." (`earthbend`; the
    # Island's {U} stays with the land, §0z400.)
    land = g.earthbend(len(g.hand))
    if land is not None:
        g.islands[id(land)] = land


def _roku_1(g, s):
    # "Exile the top three cards of your library. Until the end of your next
    # turn, you may play those cards." (`playable`, `end_turn`)
    for _ in range(min(3, len(g.library))):
        c = g.library.pop()
        g.playable.append(c)
        g.playable_until[id(c)] = g.turn + 1
        g.playable_src[id(c)] = "roku"
        g.m["roku_exiled"] += 1


def _kiora_3(g, s):
    # "Gain control of target permanent an opponent controls. Untap it." A
    # permanent of any type, the dearest; a creature or a mana rock is yours
    # from now on, untapped (`pod_theft.to_you`, §0z389).
    pick = PP.answer_perm(g, OPP.Reach(frozenset(OPP.PIECE_TYPES), 1, 99, 0),
                          anything=True)
    if pick is None:
        # nothing nonland to take: a land (§0z400)
        foes = [o for o in OPP.living(g) if o.deck is not None
                and o.deck.lands > 0]
        if foes and TH.to_you(g, max(foes, key=lambda o: o.deck.lands)):
            g.m["kiora_stolen"] += 1
        return
    o, thing = pick
    if isinstance(thing, OPP.PodBody) and not OPP.pay_ward(g, thing):
        return
    engine = not isinstance(thing, OPP.PodBody) and thing.role != "mana"
    if TH.to_you(g, o, thing) and engine:
        # "Gain control": the permanent is yours. Its text is left out, as
        # `pod_theft` leaves it, but it is an enchantment or artifact you
        # control, and has its mana value (§0z400).
        types = frozenset(t for t, k in PP.LETTER.items() if k in thing.types)
        g.board.append(Permanent(card=Card(
            name="Stolen permanent", types=types or frozenset({"Artifact"}),
            cost={"gen": int(thing.mv)}), sick=True, is_token=True))
    g.m["chapter_answers"] += 1
    g.m["kiora_stolen"] += 1


def _carnage_1(g, s):
    # "Until your next turn, each creature attacks each combat if able and
    # attacks a player other than you if able." (§0z389; blind before.)
    g.attacks_turned_away = True


def _there_1(g, s):
    # "Up to one target creature can't block for as long as you control this
    # Saga. The Ring tempts you." The Ring is left out.
    g.held_back.pop(id(s), None)                # a new ability, a new target
    g.hold_back(s)


def _khan_1(g, s):
    # "This Saga deals 4 damage to target creature an opponent controls. At
    # the beginning of the next combat this turn, gain control of that
    # creature until end of turn. Untap it. It gains haste until end of
    # turn." The damage, toughness 4 or less: a stated reach. THE PILOT'S
    # RULE (`khan_borrow`, §0z400): with combat still to come, a creature
    # that survives the 4 and outpowers every one it would kill is borrowed
    # instead of killing one.
    if g.precombat and g.cfg.get("khan_borrow", True) and OPP.pod_threats_on(g):
        bodies = [(o, b) for o in OPP.living(g) for b in OPP.pod_bodies(g, o)]
        big = [t for t in bodies if t[1].toughness > 4]
        small = max((b.power for _o, b in bodies if b.toughness <= 4),
                    default=0)
        if big:
            o, body = max(big, key=lambda t: t[1].power)
            if body.power > small and OPP.pay_ward(g, body):
                g.khan_mark = (o, body)
                return
    g.answer_chapter(s, reach=OPP.Reach(frozenset({"Creature"}), 1, 4, 0,
                                           destroys=True))


def _khan_2(g, s):
    # "You may exile a card from your hand. If you do, draw a card." Fable's
    # rule: a surplus land, once five are out.
    if sum(1 for p in g.board if p.card.is_land) < 5:
        return
    lands = [c for c in g.hand if c.is_land]
    if not lands or not draw_is_safe(g, 1):
        return
    g.take(g.hand, lands[0])
    g.exile.append(lands[0])
    g.draw(1)
    g.m["khan_loots"] += 1


def _year_of_hell(g, s):
    # "Each player draws a card. This Saga deals 2 damage to each player."
    # Your draw, and the damage to you (the shared rule, `damage_you`) and
    # to each opponent. Your 2 first: the
    # conservative order when both would die.
    g.draw(1)
    for o in g.opponents:
        if o.alive:
            PD.they_draw(g, 1, [o])
    if g.result is not None:
        return
    hit = EN.damage_you(g, 2)
    g.m["year_of_hell_self"] += hit
    g.lose_life(hit)
    if g.result is not None:
        return
    g.deal_pod_damage(2 * OPP.pod_size(g), each=True)
    g.m["year_of_hell_damage"] += 2


def _agt_123(g, s):
    # "Draw two cards, then exile a card from your hand." A land while every
    # card this Saga exiled is a land and one can be spared (four out, or
    # two in hand) -- IV's 10 life; else the worst card.
    g.draw(2)
    if not g.hand or g.result is not None:
        return
    gone = g.agt.setdefault(id(s), [])
    lands = [c for c in g.hand if c.is_land]
    out = sum(1 for p in g.board if p.card.is_land)
    if lands and all(c.is_land for c in gone) and (out >= 4
                                                   or len(lands) >= 2):
        pick = lands[0]
    else:
        pick = _worst(g)
    g.take(g.hand, pick)
    g.exile.append(pick)
    gone.append(pick)


def _agt_4(g, s):
    # "If all cards exiled with this Saga share a card type, you gain 10
    # life."
    gone = g.agt.get(id(s), [])
    if gone and frozenset.intersection(*[c.types for c in gone]):
        g.gain_life(10)
        g.m["agt_life"] += 10


def _valefor_1(g, s):
    # "Sonic Wings -- Each opponent chooses a creature with the greatest mana
    # value among creatures they control. Return those creatures to their
    # owners' hands." Each opponent's choice among its bodies,
    # by mana value (`opponents.bounce_greatest_mv`,
    # §0z291).
    for o in OPP.living(g):
        OPP.bounce_greatest_mv(g, o)


def _stun(g, s):
    # "Tap up to one target creature and put a stun counter on it."
    # (`opponents.stun_best_body`, §0z291.)
    OPP.stun_best_body(g)


def _aesir_1(g, s):
    # "Exile a permanent card from your graveyard. You gain life equal to its
    # mana value." The card the pilot most wants back (III returns it).
    card = g.best_card([c for c in g.graveyard if c.is_permanent])
    if card is None:
        return
    g.take(g.graveyard, card)
    g.exile.append(card)
    g.aesir[id(s)] = card
    g.gain_life(card.mv)
    g.m["aesir_exiled_mv"] += card.mv


def _aesir_2(g, s):
    # "Put a number of +1/+1 counters on target creature you control equal to
    # the mana value of the exiled card."
    card = g.aesir.get(id(s))
    if card is not None and card.mv > 0:
        g.add_counters(g.best_creature(), card.mv)


def _aesir_3(g, s):
    # "Return this Saga and the exiled card to their owner's hand." Not a
    # sacrifice: 714.4 finds it gone.
    card = g.aesir.pop(id(s), None)
    if card is not None and g.take(g.exile, card):
        g.hand.append(card)
    if S.on_battlefield(g, s):
        g.board.remove(s)
        g.lore.pop(id(s), None)
        if not s.is_token:
            g.hand.append(s.card)
        g.m["aesir_returns"] += 1


# ---------------------------------------------------------------------------
# The EDHREC candidates' Sagas (§0z319), each quoting its card (Scryfall,
# 2026-12-09).
# ---------------------------------------------------------------------------

def _tapped_bodies(g, one=False) -> int:
    """The pod's tapped creatures, as bodies (`opponents.body_tapped`): each
    opponent's, summed, or the most one opponent has (`one`, "target
    opponent"). Stunned bodies are tapped (§0z291); the rest of the pod's
    tapped state is what its own turns left (A2)."""
    per = [sum(1 for k in range(len(OPP.pod_bodies(g, o)))
               if OPP.body_tapped(o, k)) for o in OPP.living(g)]
    if not per:
        return 0
    return max(per) if one else sum(per)


def _draw_tapped(one):
    # "Draw a card for each tapped creature your opponents control" (Summon:
    # Shiva III); "... target opponent controls" (Scroll of Isildur III).
    def f(g, s):
        n = _tapped_bodies(g, one)
        if n:
            g.draw(n)
            g.m["tapped_draws"] += n
    return f


def _stun_two(g, s):
    # Scroll of Isildur II: "Tap up to two target creatures. Put a stun
    # counter on each of them."
    OPP.stun_best_body(g)
    OPP.stun_best_body(g)


def _scroll_1(g, s):
    # "Gain control of up to one target artifact for as long as you control
    # this Saga. The Ring tempts you." The artifact leaves its side: a
    # stated reach (the return when the Saga goes is not modelled, as no
    # such return is, §4). The Ring's tempting is blind: no Ring-bearer here.
    g.answer_chapter(s, reach=OPP.Reach(frozenset({"Artifact"}), 1, 99, 0))


def _war_victims(g) -> list:
    """Your creatures The Elder Dragon War I's 2 damage kills: toughness 2
    or less, not indestructible (damage, so indestructible survives)."""
    return [p for p in g.creatures() if g.toughness_of(p) <= 2
            and not OPP.is_hardy(g, p)]


def _war_1(g, s):
    # "This Saga deals 2 damage to each creature and each opponent." Your
    # creatures of toughness 2 or less die (`_war_victims`), the pod's bodies
    # of toughness 2 or less die, and the other permanents it reaches go; 2 to each
    # opponent.
    for p in _war_victims(g):
        OPP.destroy(g, p, destroys=True)
        g.m["war_own_deaths"] += 1
    OPP.wipe_permanents(g, s.card, scope="damage_2")
    for o in OPP.living(g):
        g.m["war_pod_deaths"] += OPP.kill_pod_bodies(
            g, o, lambda b: b.toughness <= 2, destroy=True)
    g.deal_pod_damage(2 * OPP.pod_size(g), each=True)


def _surplus_lands(g) -> list:
    """Fable's rule for a rummage (`_khan_2`): the lands in hand, once five
    are out; none before."""
    if sum(1 for p in g.board if p.card.is_land) < 5:
        return []
    return [c for c in g.hand if c.is_land]


def _war_2(g, s):
    # "Discard any number of cards, then draw that many cards." The surplus
    # lands, under the draw guard.
    lands = _surplus_lands(g)
    while lands and not draw_is_safe(g, len(lands)):
        lands.pop()
    for c in lands:
        _discard(g, c)
    if lands:
        g.draw(len(lands))
        g.m["war_rummaged"] += len(lands)


def _rummage_one(g, s):
    # Summon: G.F. Ifrit I, II: "You may discard a card. If you do, draw a
    # card." A surplus land, under the draw guard.
    lands = _surplus_lands(g)
    if lands and draw_is_safe(g, 1):
        _discard(g, lands[0])
        g.draw(1)
        g.m["ifrit_rummages"] += 1


def _impulse(turns):
    # "Exile the top card of your library. You may play that card this turn"
    # (The Flux II-V; `turns` 0). Summon: Brynhildr I's "During any turn you
    # put a lore counter on this Saga, you may play that card": its own turn
    # and II's and III's, the next two (`turns` 2) -- Dathon's sink can add
    # a counter sooner, which this does not follow.
    def f(g, s):
        if not g.library:
            return
        c = g.library.pop()
        g.playable.append(c)
        g.playable_until[id(c)] = g.turn + turns
        g.playable_src[id(c)] = "impulse"
        g.m["impulse_exiled"] += 1
    return f


def _esper_1(g, s):
    # "Exile an instant or sorcery card from each graveyard." Yours: the
    # highest-priority one, which its later chapters may cast. The
    # opponents' graveyards are not objects (§4).
    pool = [c for c in g.graveyard if "Instant" in c.types
            or "Sorcery" in c.types]
    if not pool:
        return
    c = max(pool, key=lambda c: (c.priority, c.mv))
    g.take(g.graveyard, c)
    g.exile.append(c)
    g.esper_pile.setdefault(id(s), []).append(c)
    g.m["esper_exiled"] += 1


def _esper_mana(g, s):
    # II, III, IV: "Add {R} for each lore counter on this Saga. You may cast
    # an instant or sorcery card exiled with this Saga, and mana of any type
    # can be spent to cast that spell." The {R} floats; the exiled card is
    # playable this turn (from exile, `playable`) while it is still there.
    n = S.lore_of(g, s)
    if n:
        g.add_mana("R", n)
        g.m["esper_mana"] += n
    for c in g.esper_pile.get(id(s), []):
        if any(x is c for x in g.exile) and not any(
                x is c for x in g.playable):
            g.take(g.exile, c)
            g.playable.append(c)
            g.playable_until[id(c)] = g.turn
            g.playable_src[id(c)] = "esper"


def _haste_next(g, s):
    # Summon: Brynhildr II, III: "When you next cast a creature spell this
    # turn, it gains haste until end of turn." Not modelled: blind here, an
    # understatement.
    _blind(g, s)


CHAPTERS = {
    "Summon: Bahamut": {1: None, 2: None, 3: _draw(2), 4: _bahamut_4},
    "Summon: Knights of Round": {1: _tokens(KNIGHT, 3), 2: _tokens(KNIGHT, 3),
                                 3: _tokens(KNIGHT, 3), 4: _tokens(KNIGHT, 3),
                                 5: _knights_5},
    "Summon: Fenrir": {1: _weatherseed_1, 2: _fenrir_2, 3: _fenrir_3},
    "Summon: Titan": {1: lambda g, s: g.mill(5), 2: _titan_2, 3: _titan_3},
    "Elspeth Conquers Death": {1: None, 2: _blind, 3: _ecd_3},
    "Summon: Ixion": {1: None, 2: _ixion_23, 3: _ixion_23},
    "The Mending of Dominaria": {1: _mending_12, 2: _mending_12,
                                 3: _mending_3},
    "City of Death": {1: _tokens(TREASURE), 2: lambda g, s: g.copy_token(False),
                      3: lambda g, s: g.copy_token(False),
                      4: lambda g, s: g.copy_token(False),
                      5: lambda g, s: g.copy_token(False),
                      6: lambda g, s: g.copy_token(False)},
    "Song of Freyalise": {1: _freyalise_12, 2: _freyalise_12,
                          3: _freyalise_3},
    "Of Herbs and Stewed Rabbit": {1: _herbs_1, 2: _herbs_2, 3: _herbs_3},
    "Summon: Good King Mog XII": {1: _tokens(MOOGLE, 2), 2: _mog_23,
                                  3: _mog_23, 4: _mog_4},
    "Azusa's Many Journeys": {1: _azusa_1, 2: _life(3), 3: _flip},
    "Jugan Defends the Temple": {1: _tokens(MONK), 2: _counters(1, 2),
                                 3: _flip},
    "The Weatherseed Treaty": {1: _weatherseed_1, 2: _tokens(SAPROLING),
                               3: _weatherseed_3},
    "The First Iroan Games": {1: _tokens(SOLDIER), 2: _counters(3),
                              3: _iroan_3, 4: _tokens(GOLD)},
    "Boseiju Reaches Skyward": {1: _boseiju_1, 2: _land_to_top, 3: _flip},
    "Three Blind Mice": {1: _tokens(MOUSE), 2: lambda g, s: g.copy_token(),
                         3: lambda g, s: g.copy_token(), 4: _mice_4},
    "Battle for Bretagard": {1: _tokens(HUMAN_WARRIOR), 2: _tokens(ELF_WARRIOR),
                             3: _bretagard_3},
    "Welcome to Sweettooth": {1: _tokens(HUMAN), 2: _tokens(FOOD),
                              3: _sweettooth_3},
    "The Hunger Tide Rises": {1: _tokens(INSECT), 2: _tokens(INSECT),
                              3: _tokens(INSECT), 4: _hunger_4},
    "The Huntsman's Redemption": {1: _tokens(BEAST), 2: _huntsman_2,
                                  3: _huntsman_3},
    "Summon: Fat Chocobo": {1: _tokens(CHOCOBO_BIRD), 2: _team_trample,
                            3: _team_trample, 4: _team_trample},
    "The Restoration of Eiganjo": {1: _plains_to_hand, 2: _eiganjo_2,
                                   3: _flip},
    "Fall of Gil-galad": {1: _scry(2), 2: _counters(2), 3: _blind},
    "Love Song of Night and Day": {1: _love_song_1, 2: _tokens(BIRD),
                                   3: _counters(1, 2)},
    "The Birth of Meletis": {1: _plains_to_hand, 2: _tokens(WALL),
                             3: _life(2)},
    "Battle at the Helvault": {1: None, 2: None, 3: _helvault_3},
    "Summon: Choco/Mog": {1: _choco, 2: _choco, 3: _choco, 4: _choco},
    "Tale of Tinúviel": {1: _tinuviel_1, 2: lambda g, s: g.reanimate(
        lambda c: True), 3: _tinuviel_3},
    "History of Benalia": {1: _tokens(KNIGHT_VIG), 2: _tokens(KNIGHT_VIG),
                           3: _benalia_3},
    "Leaves from the Vine": {1: _leaves_1, 2: _counters(1, 2), 3: _leaves_3},
    "Origin of the Hulk": {1: _tokens(CITIZEN), 2: _counters(2), 3: _hulk_3},
    "The Mountain-king's Return": {1: _mountain_1, 2: _mountain_2,
                                   3: _counters(1)},
    "Triumph of Gerrard": {1: _counters(1), 2: _counters(1), 3: _gerrard_3},
    "Fall of the Impostor": {1: _counters(1), 2: _counters(1),
                             3: _impostor_3},
    "Down in the Valley": {1: lambda g, s: g.fetch_land(
        lambda c: c.name in BASIC_LANDS, to="hand"), 2: _valley_2,
        3: _valley_34, 4: _valley_34},
    "Origin of Spider-Man": {1: _tokens(SPIDER), 2: _spider_2, 3: _spider_3},
    "Kraven's Last Hunt": {1: _kraven_1, 2: _kraven_2, 3: _regrow_creature},
    "The Binding of the Titans": {1: _each_mills_3, 2: _blind,
                                  3: _binding_3},
    "Summon: Magus Sisters": {1: _magus, 2: _magus, 3: _magus},
    "Origin of the Avengers": {1: _scry(2), 2: _avengers_2,
                               3: _counters_each(1)},
    "Amok Time": {1: _blind, 2: _life(3), 3: _regrow_creature},
}

# The removal chapters, read from their own text by `answer_reach`:
# Bahamut I, II ("Destroy up to one target nonland permanent."), Elspeth
# Conquers Death I ("Exile target permanent an opponent controls with mana
# value 3 or greater."), Ixion I ("Exile target creature an opponent
# controls until this Saga leaves the battlefield."), Battle at the Helvault
# I, II ("exile up to one target non-Saga, nonland permanent that player
# controls").
# The Dathon list's (§0z287).
CHAPTERS.update({
    "Fable of the Mirror-Breaker": {1: _tokens(GOBLIN_SHAMAN), 2: _fable_2,
                                    3: _flip},
    "There and Back Again": {1: _there_1, 2: _mountain_to_battlefield,
                             3: _tokens(SMAUG)},
    "Song of Eärendil": {1: _song_1, 2: _song_2, 3: _song_3},
    "Roar of Endless Song": {1: _tokens(ELEPHANT), 2: _tokens(ELEPHANT),
                             3: _roar_3},
    "The First Tyrannic War": {1: _tyrannic_1, 2: _tyrannic_23,
                               3: _tyrannic_23},
    "Arni Slays the Troll": {1: _blind, 2: _arni_2, 3: _arni_3},
    "The Bath Song": {1: _bath_12, 2: _bath_12, 3: _bath_3},
    "The Legend of Kuruk": {1: _kuruk_12, 2: _kuruk_12, 3: _flip},
    # HEAVEN SENT: "I, II -- Investigate." III: `_heaven_3`.
    "Heaven Sent": {1: _tokens(CLUE), 2: _tokens(CLUE), 3: _heaven_3},
    "Korvold and the Noble Thief": {1: _tokens(TREASURE), 2: _tokens(TREASURE),
                                    3: _blind},
    "The Misty Mountains Cold": {1: _misty, 2: _misty, 3: _misty, 4: _misty},
    "Maximum Carnage": {1: _carnage_1, 2: _float("R", 3), 3: _carnage_3},
    "Book of Mazarbul": {1: _amass(1), 2: _amass(2), 3: _mazarbul_3},
    "Kumano Faces Kakkazan": {1: _kumano_1, 2: _fenrir_2, 3: _flip},
    "Origin of the Hidden Ones": {1: _hidden_1, 2: _tokens(ASSASSIN, 2),
                                  3: _hidden_3},
    "Vault 87: Forced Evolution": {1: _blind, 2: _vault87_2, 3: _vault87_3},
    "The Apprentice's Folly": {1: _folly_12, 2: _folly_12, 3: _folly_3},
    "Behold the Unspeakable": {1: _blind, 2: _behold_2, 3: _flip},
    "Summon: Kujata": {1: _kujata_1, 2: _kujata_2, 3: _kujata_3},
    "Burn, Burn, Tree and Fern": {1: _burn_1, 2: None, 3: _float("R"),
                                  4: _float("R")},
})
# The owner's Dathon list's (§0z290).
CHAPTERS.update({
    # II: "Earthbend X ... That land becomes an Island": `earthbend`, a land
    # creature (§0z291); the Island's {U} is not modelled.
    "The Legend of Kyoshi": {1: _kyoshi_1, 2: _kyoshi_2, 3: _flip},
    "The Legend of Roku": {1: _roku_1, 2: _float(ANY), 3: _flip},
    # II: "Tap all nonland permanents target opponent controls. They don't
    # untap": its bodies stunned (`opponents.stun_opponent`, §0z291); its
    # rocks' mana gone for a turn (§0z344).
    "Kiora Bests the Sea God": {1: _tokens(KRAKEN),
                                2: lambda g, s: OPP.stun_opponent(g),
                                3: _kiora_3},
    # III: "Each opponent sacrifices a nontoken permanent of their choice":
    # read as what each opponent can best spare: a permanent that does
    # nothing for it, else a land (`opponents.pod_edict`, §0z291, §0z344); no
    # creature is read as its choice.
    "The Wrath of Khan": {1: _khan_1, 2: _khan_2,
                          3: lambda g, s: OPP.pod_edict(g)},
    "Year of Hell": {1: _year_of_hell, 2: _year_of_hell, 3: _year_of_hell},
    "All Good Things...": {1: _agt_123, 2: _agt_123, 3: _agt_123,
                           4: _agt_4},
    # II, III, IV: "Tap up to one target creature and put a stun counter on
    # it": the pod's biggest body stunned (`opponents.stun_best_body`,
    # §0z291).
    "Summon: Valefor": {1: _valefor_1, 2: _stun, 3: _stun, 4: _stun},
    "The Aesir Escape Valhalla": {1: _aesir_1, 2: _aesir_2, 3: _aesir_3},
})

# The EDHREC candidates (§0z319).
CHAPTERS.update({
    "Summon: Shiva": {1: _stun, 2: _stun, 3: _draw_tapped(one=False)},
    "Scroll of Isildur": {1: _scroll_1, 2: _stun_two,
                          3: _draw_tapped(one=True)},
    "The Elder Dragon War": {1: _war_1, 2: _war_2, 3: _tokens(WAR_DRAGON)},
    "The Flux": {1: _khan_1, 2: _impulse(0), 3: _impulse(0), 4: _impulse(0),
                 5: _impulse(0), 6: _float("R", 6)},
    "Summon: G.F. Ifrit": {1: _rummage_one, 2: _rummage_one,
                           3: _float("R"), 4: _float("R")},
    "Summon: Esper Valigarmanda": {1: _esper_1, 2: _esper_mana,
                                   3: _esper_mana, 4: _esper_mana},
    "Summon: Brynhildr": {1: _impulse(2), 2: _haste_next, 3: _haste_next},
})

# What Weaver of Harmony does not copy (`weaver_copy`): a flip (the copy
# finds the Saga gone), a chapter with no effect here, and The Aesir Escape
# Valhalla's, whose "the exiled card" a second exile would make two.
# Heaven Sent III exiles its Saga, as a flip does: no lock, no copy.
NO_COPY = frozenset({_flip, _blind, _aesir_1, _aesir_2, _aesir_3,
                     _heaven_3})

for _name, _ns in (("Summon: Bahamut", (1, 2)),
                   ("Elspeth Conquers Death", (1,)),
                   ("Summon: Ixion", (1,)),
                   ("Battle at the Helvault", (1, 2)),
                   # "Destroy target artifact an opponent controls."
                   ("Burn, Burn, Tree and Fern", (2,))):
    for _n in _ns:
        CHAPTERS[_name][_n] = (lambda n: lambda g, s: g.answer_chapter(
            s, text=S.chapters(s.card)[n]))(_n)


# ---------------------------------------------------------------------------
# The turn
# ---------------------------------------------------------------------------


def take_turn(g):
    """The module's entry point, kept for its callers: the turn itself is
    `engine.BaseGame.take_turn` (§0z328)."""
    g.take_turn()


def outputs(g):
    return finish(g)


def simulate(deck, commander, cfg, seed):
    return run_game(lambda: SagaGame(deck, commander, cfg, seed),   # §0z328
                    take_turn, cfg, outputs)


def check_tables():
    """Every Saga in every list this engine plays has exactly its card's
    chapters here, every name a table holds is in one of those lists, and no
    chapter is left unwritten (§0q). The lists are the registry's decks whose
    engine is this one (`saga`, `dathon`)."""
    from edhmc.registry import DECKS
    names = set()
    for spec in DECKS.values():
        if spec.engine == "saga":
            deck, cmd = spec.build()
            names |= {c.name for c in deck} | {cmd.name}
    S.check_chapters(CHAPTERS, names)
    # A CANDIDATE a deck module defines (a module-level card or a tuple of
    # them, as the generators read it) is a known name too (§0z296); a name
    # in no module still fails.
    known = set(names)
    for spec in DECKS.values():
        if spec.engine == "saga":
            for v in vars(spec.module).values():
                for c in (v if isinstance(v, (list, tuple)) else (v,)):
                    if isinstance(c, Card):
                        known.add(c.name)
    stale = (set(CHAPTERS) | set(BACK_FACE) | set(ENCHANTRESS) | set(AURAS)
             | set(CENSUS_BLIND) | set(CHANNEL)) - known
    if stale:
        raise ImportError(f"edhmc/saga.py names cards no saga list holds: "
                          f"{sorted(stale)} (§0q)")
    empty = [f"{n} {k}" for n, ch in CHAPTERS.items()
             for k, f in ch.items() if f is None]
    if empty:
        raise ImportError(f"edhmc/saga.py: chapters with no effect: {empty}")

check_tables()

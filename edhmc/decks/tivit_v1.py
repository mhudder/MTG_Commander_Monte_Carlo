"""
Tivit, Seller of Secrets v1 — deck definition.

    Tivit, Seller of Secrets  {3}{W}{U}{B}  6/6 Sphinx Rogue, flying, ward {3}
      Council's dilemma — Whenever Tivit enters OR DEALS COMBAT DAMAGE TO A
      PLAYER, starting with you, each player votes for evidence or bribery.
      For each evidence vote, investigate. For each bribery vote, create a
      Treasure token.
      While voting, you may vote an additional time.

THE COMMANDER'S DILEMMA HAS NO BAD OUTCOME. Both halves make an artifact, so
an adversarial pod cannot vote to deny you — they only choose WHICH artifact.
That is unusual and it is why the vote model below can be pessimistic about
opponents without making the deck look bad: pessimism costs Tivit nothing and
costs the *will of the council* cards a great deal.

Costs, types, power/toughness and colour identity were generated directly from
Scryfall (see build_tivit_xlsx.py, which builds the .xlsx from the same fetch)
and are checked by `python audit_cards.py`. Nothing here is hand-typed from
memory.

The deck's engine is artifacts: Tivit makes them, Academy Manufactor triples
them, Treasures pay for blinks that make more, and Time Sieve turns five of
them into an extra turn. See edhmc/tivit.py.
"""

from edhmc.engine import Card
from edhmc.decks._evasion import FLYING, INDESTRUCTIBLE


def C(name, types, cost=None, p=0, t=0, script=None, priority=0.0, tags=(),
      threat=0.0, mana=None, treasures=0, x_pips=0, haste=False,
      land_face=(), lifelink=False):
    """mana: (amount, "WUBC") if the permanent taps for mana.
    tags: "vote" marks a card that CASTS a vote — the Dashboard category and
    the engine's vote hook agree on that set."""
    ma = (mana[0], frozenset(mana[1])) if mana else None
    return Card(name=name, types=frozenset(types.split("/")), cost=cost or {},
                power=p, toughness=t, script=script, priority=priority,
                threat=threat, tags=frozenset(tags), mana_ability=ma,
                treasures=treasures, x_pips=x_pips, haste=haste,
                lifelink=lifelink,
                land_face=land_face, flying=name in FLYING,
                indestructible=name in INDESTRUCTIBLE)


def L(name, produces, tapped=False, types="Land", tags=(), script=None):
    """tags: "artifact_land" is what Time Sieve, Disciple of the Vault and
    Marionette Master actually read — an artifact that happens to be a land.
    The type line carries it too, but the engine's artifact count is a tag
    lookup, so both must agree.

    `indestructible` is consulted here as well as in C() even though NO land in
    this list currently has it — the project's two indestructible lands
    (Darkmoss Bridge, Darksteel Citadel) are both in the Rendmaw list. The tag
    is GENERATED from Scryfall (tag_flying.py) and every `L()` reads the same
    set, so an artifact land added here cannot be missed the way Erebos was."""
    return Card(name=name, types=frozenset(types.split("/")), is_land=True,
                produces=frozenset(produces), tapped=tapped,
                tags=frozenset(tags), script=script,
                indestructible=name in INDESTRUCTIBLE)


COMMANDER = C("Tivit, Seller of Secrets", "Creature",
              {"gen": 3, "W": 1, "U": 1, "B": 1}, 6, 6,
              priority=10, threat=9.5, script="tivit")

# ---------------------------------------------------------------------------
# Voting & Council's Dilemma (19)
# ---------------------------------------------------------------------------
VOTING = [
    # "You choose how each player votes this turn. Draw a card." Total control
    # of one vote — including Tivit's, though Tivit's is already all upside.
    C("Illusion of Choice", "Instant", {"U": 1}, priority=6, threat=5.0,
      script="illusion", tags=("vote_control",)),
    # "Whenever players finish voting, each opponent who voted for a choice you
    # didn't vote for loses 2 life."
    # In Grudge Keeper's position (2026-12-31).
    C("Scour for Scrap", "Instant", {"gen": 3, "U": 1},
      priority=7, script="scour"),
    # In Split Decision's position (2026-12-26).
    C("Teysa, Opulent Oligarch", "Creature", {"gen": 1, "W": 1, "B": 1},
      2, 3, priority=7, threat=6.0),
    # {1}{B}: each opponent sacrifices a creature, or each loses 4 life.
    C("Tyrant's Choice", "Sorcery", {"gen": 1, "B": 1}, priority=5,
      script="tyrants_choice", tags=("vote",)),
    # "While voting, you may vote an additional time."
    C("Ballot Broker", "Creature", {"gen": 2, "W": 1}, 2, 3, priority=8,
      threat=6.0, tags=("extra_vote",)),
    # "While voting, you get an additional vote."
    C("Brago's Representative", "Creature", {"gen": 2, "W": 1}, 1, 4,
      priority=8, threat=6.0, tags=("extra_vote",)),
    C("Tempt with Bunnies", "Sorcery", {"gen": 2, "W": 1}, priority=5,
      threat=5.0, script="tempt_bunnies", tags=("vote",)),
    C("Trial of a Time Lord", "Enchantment", {"gen": 1, "W": 2}, priority=5,
      threat=6.0, script="trial", tags=("vote",)),
    C("Bite of the Black Rose", "Sorcery", {"gen": 3, "B": 1}, priority=4,
      script="bite", tags=("vote",)),
    # "At the beginning of your upkeep ... draw a card, or destroy all nonland
    # permanents." With vote control it draws until you want the wrath.
    C("Coercive Portal", "Artifact", {"gen": 4}, priority=6, threat=6.5,
      script="coercive_portal", tags=("vote",)),
    C("Master of Ceremonies", "Creature", {"gen": 3, "W": 1}, 3, 4,
      priority=8.5, threat=7.0, script="master_of_ceremonies"),
    C("Plea for Power", "Sorcery", {"gen": 3, "U": 1}, priority=7, threat=7.0,
      script="plea", tags=("vote",)),
    C("Tempting Contract", "Artifact", {"gen": 4}, priority=8.5, threat=6.0,
      script="tempting_contract"),  # §0z44: priority 6.5 -> 8.5, adopted 2026-09-25
    C("Vault 11: Voter's Dilemma", "Enchantment", {"gen": 2, "W": 1, "B": 1},
      priority=4, threat=6.0, script="vault11", tags=("vote",)),
    C("Custodi Squire", "Creature", {"gen": 4, "W": 1}, 3, 3, priority=5,
      threat=5.0, script="custodi", tags=("vote",)),
    C("Lieutenants of the Guard", "Creature", {"gen": 4, "W": 1}, 2, 2,
      priority=4.5, threat=5.0, script="lieutenants", tags=("vote",)),
    C("Messenger Jays", "Creature", {"gen": 4, "U": 1}, 2, 1, priority=4.5,
      threat=4.5, script="jays", tags=("vote",)),
    C("Capital Punishment", "Sorcery", {"gen": 4, "B": 2}, priority=4,
      script="capital_punishment", tags=("vote",)),
    # The top end: an extra turn per time vote, steal a permanent per money
    # vote. Tivit's second vote makes it lopsided.
    C("Expropriate", "Sorcery", {"gen": 7, "U": 2}, priority=7.5, threat=9.5,
      script="expropriate", tags=("vote",)),
]

# ---------------------------------------------------------------------------
# Blink & Reuse (6) — the engine that turns one dilemma into many
# ---------------------------------------------------------------------------
BLINK = [
    # "Exile target creature you control, then return it." REBOUND casts it a
    # second time from exile on your next upkeep, so one {W} is two dilemmas.
    C("Ephemerate", "Instant", {"W": 1}, priority=9, script="ephemerate",
      tags=("blink",)),
    C("Soulherder", "Creature", {"gen": 1, "W": 1, "U": 1}, 1, 1,
      priority=9, threat=7.5, script="soulherder", tags=("blink",)),
    # "Whenever you cast a NONCREATURE spell, exile up to one target nonland
    # permanent you control, then return it." A dilemma per noncreature spell.
    C("Displacer Kitten", "Creature", {"gen": 3, "U": 1}, 2, 2, priority=9,
      threat=8.0, script="kitten", tags=("blink",)),
    # End-step blink of an ARTIFACT or creature, so it also rebuys Tamiyo's
    # Journal and Coercive Portal.
    C("Teleportation Circle", "Enchantment", {"gen": 3, "W": 1}, priority=7.5,
      threat=6.5, script="teleport_circle", tags=("blink",)),
    C("Conjurer's Closet", "Artifact", {"gen": 5}, priority=7, threat=6.0,
      script="closet", tags=("blink",)),
    # Soulbond to Tivit: {1}{U} per dilemma, repeatable. With Academy
    # Manufactor a blink makes five Treasures for two mana, which is the
    # deck's actual infinite.
    C("Deadeye Navigator", "Creature", {"gen": 4, "U": 2}, 5, 5, priority=9.5,
      threat=8.5, script="deadeye", tags=("blink",)),
]

# ---------------------------------------------------------------------------
# Token & Artifact Payoffs (10)
# ---------------------------------------------------------------------------
PAYOFFS = [
    # In Disciple of the Vault's position (2026-12-26).
    C("Alela, Artful Provocateur", "Creature",
      {"gen": 1, "W": 1, "U": 1, "B": 1}, 2, 3, priority=8, threat=7.0,
      lifelink=True),
    # {T}, sac five artifacts: take an extra turn.
    C("Time Sieve", "Artifact", {"U": 1, "B": 1}, priority=12, threat=8.5,
      script="time_sieve"),  # §0z86/§0z150: priority 9 -> 11, adopted 2026-10-22
    # "If you would create a Clue, Food, or Treasure token, instead create one
    # of each." Triples every token this deck makes.
    C("Academy Manufactor", "Artifact/Creature", {"gen": 3}, 1, 3,
      priority=9.5, threat=8.0),
    C("Kambal, Profiteering Mayor", "Creature",
      {"gen": 1, "W": 1, "B": 1}, 2, 4, priority=9, threat=8.0,
      tags=("token_drain",)),
    C("Nadier's Nightblade", "Creature", {"gen": 2, "B": 1}, 1, 3, priority=7,
      threat=6.5, tags=("token_leave_drain",)),
    C("Mechanized Production", "Enchantment", {"gen": 2, "U": 2}, priority=6,
      threat=7.5, script="mechanized"),
    C("Mirkwood Bats", "Creature", {"gen": 3, "B": 1}, 2, 3, priority=10,
      threat=7.5, tags=("token_drain", "token_leave_drain")),  # §0z44: priority 8 -> 10, adopted 2026-09-25
    C("Revel in Riches", "Enchantment", {"gen": 4, "B": 1}, priority=7,
      threat=8.0, script="revel"),
    C("Cyberdrive Awakener", "Artifact/Creature", {"gen": 5, "U": 1}, 4, 4,
      priority=6, threat=7.5, script="cyberdrive"),
    # Fabricate 3, then each artifact leaving drains for its power.
    C("Marionette Master", "Creature", {"gen": 4, "B": 2}, 1, 3, priority=8,
      threat=8.0, script="marionette", tags=("artifact_drain",)),
]

# ---------------------------------------------------------------------------
# Card Advantage (4)
# ---------------------------------------------------------------------------
DRAW = [
    C("Demonic Tutor", "Sorcery", {"gen": 1, "B": 1}, priority=7,
      script="tutor"),
    C("Idyllic Tutor", "Sorcery", {"gen": 2, "W": 1}, priority=5,
      script="tutor_ench"),
    C("Rhystic Study", "Enchantment", {"gen": 2, "U": 1}, priority=8.5,
      threat=8.5, script="rhystic"),  # §0z44: priority 9.5 -> 7.5, adopted 2026-09-25
    C("Tamiyo's Journal", "Artifact", {"gen": 5}, priority=6.5, threat=6.0,
      script="journal"),
]

# ---------------------------------------------------------------------------
# Ramp & Fixing (7)
# ---------------------------------------------------------------------------
RAMP = [
    C("Sol Ring", "Artifact", {"gen": 1}, priority=11, threat=4.0,
      mana=(2, "C"), tags=("ramp",)),
    C("Arcane Signet", "Artifact", {"gen": 2}, priority=9, mana=(1, "WUBC"),
      tags=("ramp",)),
    C("Azorius Signet", "Artifact", {"gen": 2}, priority=8, mana=(1, "WUC"),
      tags=("ramp",)),
    C("Dimir Signet", "Artifact", {"gen": 2}, priority=8, mana=(1, "UBC"),
      tags=("ramp",)),
    C("Orzhov Signet", "Artifact", {"gen": 2}, priority=8, mana=(1, "WBC"),
      tags=("ramp",)),
    C("Model of Unity", "Artifact", {"gen": 3}, priority=7, threat=5.0,
      mana=(1, "WUBC"), tags=("ramp", "vote_payoff")),
    C("Monologue Tax", "Enchantment", {"gen": 2, "W": 1}, priority=7.5,
      threat=6.0, script="monologue_tax", tags=("ramp",)),
]

# ---------------------------------------------------------------------------
# Removal & Interaction (15)
# ---------------------------------------------------------------------------
REMOVAL = [
    C("An Offer You Can't Refuse", "Instant", {"U": 1}, priority=2),
    C("Path to Exile", "Instant", {"W": 1}, priority=2),
    C("Swords to Plowshares", "Instant", {"W": 1}, priority=2),
    C("Counterspell", "Instant", {"U": 2}, priority=2),
    C("Damn", "Sorcery", {"B": 2}, priority=3, tags=("wipe",)),
    C("Dovin's Veto", "Instant", {"W": 1, "U": 1}, priority=2),
    C("Muddle the Mixture", "Instant", {"U": 2}, priority=2),
    # {X}{B}{B}; the X is real and is paid from Treasures. x_pips records how
    # much of `gen` stands in for X — here the modelled X is 6, which is what
    # a resolved Tivit plus Academy Manufactor can pay for.
    C("Torment of Hailfire", "Sorcery", {"gen": 6, "B": 2}, priority=8.5,
      threat=9.0, script="torment", x_pips=6),
    C("Council's Judgment", "Sorcery", {"gen": 1, "W": 2}, priority=3,
      tags=("vote",), script="councils_judgment"),
    C("Trap the Trespassers", "Instant", {"gen": 2, "U": 1}, priority=2,
      tags=("vote",)),
    C("Void Rend", "Instant", {"W": 1, "U": 1, "B": 1}, priority=2),
    C("Promise of Loyalty", "Sorcery", {"gen": 4, "W": 1}, priority=3,
      tags=("wipe",)),
    # NOT a wipe: "each player chooses a creature you don't control" is one
    # kill per player, not a board sweep. See tivit.resolve's `shell_game`.
    C("Sadistic Shell Game", "Sorcery", {"gen": 4, "B": 1}, priority=3,
      script="shell_game"),
    C("Farewell", "Sorcery", {"gen": 4, "W": 2}, priority=3, tags=("wipe",)),
    # The wipe is CONDITIONAL on the vote and spares only itself, so it is
    # resolved in the script rather than by the generic `wipe` tag, which
    # would fire unconditionally and spare your whole board.
    C("Magister of Worth", "Creature", {"gen": 4, "W": 1, "B": 1}, 4, 4,
      priority=4, threat=6.0, tags=("vote",),
      script="magister"),
]

# ---------------------------------------------------------------------------
# Protection & Taxation (3)
# ---------------------------------------------------------------------------
PROTECTION = [
    # In Lightning Greaves's position (2026-12-26).
    C("Ethereal Investigator", "Creature",
      {"gen": 3, "U": 1}, 2, 3, priority=7, threat=6.0),
    C("Ghostly Prison", "Enchantment", {"gen": 2, "W": 1}, priority=6,
      threat=5.5, tags=("fog",)),
    C("Propaganda", "Enchantment", {"gen": 2, "U": 1}, priority=6, threat=5.5,
      tags=("fog",)),
]

# ---------------------------------------------------------------------------
# Lands (35)
# ---------------------------------------------------------------------------
LANDS = (
    [L("Plains", "W") for _ in range(6)] + [L("Island", "U") for _ in range(5)] + [L("Swamp", "B") for _ in range(5)] +
    [
        L("Command Tower", "WUB"),
        L("Arcane Sanctum", "WUB", tapped=True),
        L("Raffine's Tower", "WUB", tapped=True),
        L("Exotic Orchard", "WUB"),
        L("Godless Shrine", "WB"),
        L("Hallowed Fountain", "WU"),
        L("Watery Grave", "UB"),
        L("Prairie Stream", "WU"),
        L("Sunken Hollow", "UB"),
        L("Sea of Clouds", "WU"),
        L("Vault of Champions", "WB"),
        # ARTIFACT LANDS. They are live artifacts for Time Sieve, Disciple of
        # the Vault and Marionette Master, which is why they carry the tag as
        # well as the type line.
        L("Ancient Den", "W", types="Artifact/Land", tags=("artifact_land",)),
        L("Seat of the Synod", "U", types="Artifact/Land",
          tags=("artifact_land",)),
        L("Vault of Whispers", "B", types="Artifact/Land",
          tags=("artifact_land",)),
        L("Archway of Innovation", "U", tapped=True),
        # "{T}: Add {C}. {4}, {T}: Investigate." A Clue source that is also a
        # land. {C} ONLY (§0z112): the {B} belongs to the transformed face,
        # Havengul Mystery, which `tivit.havengul_sync` taps for {B} once
        # the land has transformed (§0z274). It was "BC".
        L("Havengul Laboratory // Havengul Mystery", "C",
          script="havengul"),
        L("Bojuka Bog", "B", tapped=True),
        L("Reliquary Tower", "C"),
        L("Rogue's Passage", "C", script="rogues_passage"),
    ]
)


def build():
    deck = (VOTING + BLINK + PAYOFFS + DRAW + RAMP + REMOVAL + PROTECTION
            + LANDS)
    assert len(deck) == 99, f"deck is {len(deck)} cards, expected 99"
    return deck, COMMANDER


# ---------------------------------------------------------------------------
# Candidates — not in the deck. Kept here so candidates.py can resolve them.
# ---------------------------------------------------------------------------
# (An earlier ANOINTED_PROCESSION stood here, priority 8.5 / threat 7.5, with
# a misremembered oracle text. The 2026-09-16 definition below rebound the
# name, so the earlier one was dead from the day the second was written --
# the §0u shape the L1 sweep removed from lorehold_v16.py. Deleted 2026-09-17;
# every number ever measured used the definition below.)

# ---------------------------------------------------------------------------
# 2026-09-16 proposals (§0z26). Oracle text verified against api.scryfall.com
# the same day; see edhmc/pending.py's PROPOSED entries.
# ---------------------------------------------------------------------------
# "If an effect would create one or more tokens under your control, it creates
# twice that many of those tokens instead." Said in BOTH of this engine's token
# paths -- make_tokens() and the module-level make_token() -- or it would cover
# only the creature half and miss every Clue, Food and Treasure.
# §0z44: priority 8.0 -> 10.0, adopted 2026-09-25. This card is STAGED, so
# its staged +0.0113 / +0.0145 was measured at the old priority -- see its
# Change in edhmc/pending.py.
ANOINTED_PROCESSION = C("Anointed Procession", "Enchantment",
                        {"gen": 3, "W": 1}, priority=10.0, threat=3.0)

# "When Urza enters, create a 0/0 colorless Construct artifact creature token
# with 'This token gets +1/+1 for each artifact you control.'" The other two
# abilities are NOT modelled -- see the engine note. PARTLY_MODELLED, a FLOOR.
URZA_LORD_HIGH_ARTIFICER = C("Urza, Lord High Artificer", "Creature",
                             {"gen": 2, "U": 2}, 1, 4,
                             priority=8.5, threat=8.0)

# "Whenever you cast an artifact spell, create a 1/1 colorless Thopter artifact
# creature token with flying."
SAI_MASTER_THOPTERIST = C("Sai, Master Thopterist", "Creature",
                          {"gen": 2, "U": 1}, 1, 4,
                          priority=8.0, threat=5.5)

BATCH_2026_09_16 = (ANOINTED_PROCESSION, URZA_LORD_HIGH_ARTIFICER,
                    SAI_MASTER_THOPTERIST)

# ---------------------------------------------------------------------------
# REALITY FRACTURE (Scryfall `fra`), 2026-09-21. PREVIEW TEXT -- the set
# releases 2026-10-02, so this can still change before release.
# ---------------------------------------------------------------------------

# "{10} 8/9 Legendary Artifact Creature -- Wizard. Indestructible. When Memnarch
# enters, create two 1/1 colorless Myr artifact creature tokens. Whenever
# Memnarch attacks, draw a card for each artifact you control."
#
# TEN MANA, AND THE DRAW READS THE COUNTER THIS DECK IS BUILT ON: it makes 51
# artifacts a game before Anointed Procession and 67 after (§0z33), all of which
# `artifact_count()` sees. The cost is the whole question -- this is a ten-drop
# in a deck whose mana is Sol Ring, three signets and Treasures.
MEMNARCH_THE_WARDEN = C("Memnarch, the Warden", "Artifact/Creature",
                        {"gen": 10}, 8, 9, priority=8, threat=9.0)

FRA_CANDIDATES = (MEMNARCH_THE_WARDEN,)

# ---------------------------------------------------------------------------
# MYSTERY BOOSTER COMMANDER EDITION (Scryfall `mbc`), text fetched 2026-09-29.
# The set releases 2026-11-09 and its new cards read `not_legal` in Commander
# on Scryfall; the owner's table plays them (2026-09-29). §0z74.
# ---------------------------------------------------------------------------

# VENSER, VISIONARY TRAVELER  {3}{W}{U}  Legendary Planeswalker, loyalty 4
#   "Each nontoken creature you control that wasn't cast from your hand enters
#    with two additional +1/+1 counters on it.
#    +1: Exile up to one other target permanent you control. At the beginning
#        of the next end step, return that card to the battlefield under its
#        owner's control.
#    -2: For each opponent, return up to one target nonland permanent that
#        player controls to its owner's hand."
#
# The +1 on Tivit is a FRESH ETB every turn -- a dilemma a turn, taken after
# combat so Tivit still attacks. And Tivit is cast from the COMMAND ZONE, not
# the hand, so the static gives it two counters on the cast as well.
VENSER_VISIONARY_TRAVELER = C("Venser, Visionary Traveler", "Planeswalker",
                              {"gen": 3, "W": 1, "U": 1}, priority=8.0,
                              threat=7.0)

# DYFED, THE GUIDING HAND  {3}{U}{U}  Legendary Planeswalker, loyalty 4
#   "+1: Create two tapped Powerstone tokens. (They're artifacts with '{T}: Add
#        {C}. This mana can't be spent to cast a nonartifact spell.')
#    -X: Untap X target artifacts.
#    -6: Search your library for an artifact card, put it onto the battlefield,
#        then shuffle."
#
# Two ARTIFACT TOKENS a turn in the deck whose engine counts artifacts: Time
# Sieve's fuel, Marionette Master's and Disciple of the Vault's triggers.
DYFED_THE_GUIDING_HAND = C("Dyfed, the Guiding Hand", "Planeswalker",
                           {"gen": 3, "U": 2}, priority=7.5, threat=6.5)

MBC_CANDIDATES = (VENSER_VISIONARY_TRAVELER, DYFED_THE_GUIDING_HAND)


# LAND CANDIDATES, 2026-10-06 (§0z113). Oracle text from api.scryfall.com,
# recorded verbatim on the Proposal in edhmc/pending.py.
# "{T}: Add {C}. {X}{X}, {T}, Sacrifice this land: Create X Treasure
# tokens." -- `staples.treasure_vault`, by name. An artifact land.
TREASURE_VAULT = L("Treasure Vault", "C", types="Artifact/Land",
                   tags=("artifact_land",))
LAND_CANDIDATES = (TREASURE_VAULT,)

# ---------------------------------------------------------------------------
# STAR TREK, 2026-10-23 (the owner's set review). Oracle text from
# api.scryfall.com, recorded verbatim on the Proposal in edhmc/ledger/tivit.py.
# "If you would draw a card, draw two cards instead." `TivitGame.draw`.
MR_SPOCK = C("Mr. Spock, Science Officer", "Creature", {"gen": 2, "U": 2},
             2, 4, priority=8, threat=8.0)
STAR_TREK_CANDIDATES = (MR_SPOCK,)

# ---------------------------------------------------------------------------
# COERCIVE PORTAL'S SLOT, 2026-12-25 (§0z381). Oracle text from
# api.scryfall.com the same day, verbatim on each Proposal in
# edhmc/ledger/tivit.py.
# "When Tataru Taru enters, you draw a card and target opponent may draw a
# card." An opponent's draw off its own turn: a tapped Treasure, once a turn.
TATARU_TARU = C("Tataru Taru", "Creature", {"gen": 1, "W": 1}, 0, 3,
                priority=8.5, threat=5.5)
# "...those tokens plus an additional 1/1 colorless Thopter artifact creature
# token with flying." Before Tivit: it reads his votes.
STRIDEHANGAR_AUTOMATON = C("Stridehangar Automaton", "Artifact/Creature",
                           {"gen": 3}, 1, 4, priority=9, threat=6.5)
# "Whenever one or more tokens you control enter, you may draw a card."
MISTER_FANTASTIC = C("Mister Fantastic, Reed Richards", "Creature",
                     {"gen": 3, "U": 1}, 2, 4, priority=8.5, threat=6.5)
PORTAL_SLOT_CANDIDATES = (TATARU_TARU, STRIDEHANGAR_AUTOMATON,
                          MISTER_FANTASTIC)

# ---------------------------------------------------------------------------
# THE CARD SCREEN'S LEADERS, 2026-12-26 (§0z387, §0z388). Oracle text from
# api.scryfall.com that day, verbatim on the Proposals in
# edhmc/ledger/tivit.py; the triggers are `tivit.on_cast`, `teysa_*` and
# `investigator_*`.
# "Flying, deathtouch, lifelink / Other creatures you control with flying get
# +1/+0. / Whenever you cast an artifact or enchantment spell, create a 1/1
# blue Faerie creature token with flying."
# COMMITTED 2026-12-26, in Disciple of the Vault's position: THAT object.
ALELA = next(c for c in PAYOFFS if c.name == 'Alela, Artful Provocateur')
# "Deathtouch / At the beginning of your end step, investigate for each
# opponent who lost life this turn. / Whenever a Clue you control is put into a
# graveyard from the battlefield, create a 1/1 white and black Spirit creature
# token with flying. This ability triggers only once each turn."
# COMMITTED 2026-12-26, in Split Decision's position: THAT object.
TEYSA = next(c for c in VOTING if c.name == 'Teysa, Opulent Oligarch')
# "Flying / When this creature enters, investigate X times, where X is the
# number of opponents you have. / Whenever you draw your second card each turn,
# create a 1/1 white Spirit creature token with flying."
# COMMITTED 2026-12-26, in Lightning Greaves's position: THAT object.
ETHEREAL_INVESTIGATOR = next(c for c in PROTECTION if c.name == 'Ethereal Investigator')

# ---------------------------------------------------------------------------
# CUT 2026-12-26 (§0z390, the owner), kept as constants for the tests and a way back.
# Haste is real here: Tivit's SECOND dilemma is on combat damage, so
# Greaves is a whole extra vote the turn Tivit lands.
LIGHTNING_GREAVES = C("Lightning Greaves", "Artifact", {"gen": 2}, priority=8, threat=4.0,
                      script="greaves")
SPLIT_DECISION = C("Split Decision", "Instant", {"gen": 1, "U": 1}, priority=4, threat=4.0,
                   script="split_decision", tags=("vote",))
DISCIPLE_OF_THE_VAULT = C("Disciple of the Vault", "Creature", {"B": 1}, 1, 1, priority=7,
                          threat=6.5, tags=("artifact_drain",))
SCREEN_CANDIDATES = (ALELA, TEYSA, ETHEREAL_INVESTIGATOR)


# THE WIDE SEARCH'S LEADER, 2026-12-30 (§0z395, §0z401). Oracle text from
# api.scryfall.com that day, verbatim on the Proposal in edhmc/ledger/tivit.py.
# COMMITTED 2026-12-31, in Grudge Keeper's position: THAT object.
SCOUR_FOR_SCRAP = next(c for c in VOTING
                       if c.name == 'Scour for Scrap')
# CUT 2026-12-31 (§0z401, the owner), kept as a constant for the tests and a way back.
GRUDGE_KEEPER = C("Grudge Keeper", "Creature", {"gen": 1, "B": 1}, 2, 1,
                  priority=7, threat=6.5, tags=("vote_payoff",))
LEADS_2026_12_30 = (SCOUR_FOR_SCRAP,)

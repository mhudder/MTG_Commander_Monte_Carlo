"""dathonlist's ledger entries and swap-in catalog.

DATA ONLY. `edhmc/pending.py` gathers these lists from every deck's
module (in `edhmc/registry.py`'s order) and holds the logic and the
checks; `docs/LEDGER_STATES.md` defines the states. ORDER WITHIN A LIST IS
MEANINGFUL: `build_pending` applies CHANGES in this order, and the cache
fingerprint hashes it. Every entry here must name this deck; the package
refuses one that does not (`edhmc/ledger/__init__.py`).

The owner's Dathon list, draft 5 (§0z290), a DRAFT (`registry.DRAFT`)
until the owner promoted it on 2026-12-08 (§0z313): the list IS the owner's
choice, made in `results/dathon_list_draft5.md`, not a staged change. It
has no .xlsx, so a commit is two legs, as azusa's is. The first head-to-heads against it: ramp for Mystic Remora's
slot, which the owner asked for (§0z296).
"""

from __future__ import annotations

from edhmc.decks import dathonlist_v1
from edhmc.ledger.records import Candidate, Change, Proposal, Simulated


COMMITTED: list[Change] = [
    Change(
        deck="dathonlist",
        remove="Mystic Remora",
        add="Llanowar Elves",
        staged="2026-12-03",
        rationale=(
            "The owner, 2026-12-03: 'I would recommend removing Mystic Remora "
            "and bringing in some type of ramp. I'll leave the ramp card to "
            "your suggestion.' Remora's row was -0.0282+-0.0060 at T20 "
            "(both signals): its cumulative upkeep taxes the early turns and "
            "its draws feed a list that already runs out of library "
            "(§0z294). Of four ramp cards in its slot, Elves gained the most "
            "and held it on fresh seeds (§0z296)."
        ),
        evidence=(
            "REAL SWAP -Mystic Remora +Llanowar Elves, N=15,000 paired, seeds "
            "5000..19999: win T10 +0.0321+-0.0040, T20 +0.0437+-0.0061. "
            "Fresh seeds 20000..34999: T10 +0.0305+-0.0040, T20 "
            "+0.0435+-0.0061; against Exploration in the same slot there "
            "+0.0071+-0.0064 at T20 (results/dathonlist_ramp.txt, "
            "results/dathonlist_ramp_seed20000.txt)."
        ),
        notes=(
            "Mechanism (2,000 games): mana spent by turn 5 14.40 -> 14.68, "
            "Saga chapters by turn 5 1.42 -> 1.54, stranded mana value 226 "
            "-> 215, cards drawn 50.0 -> 49.8. Tempo, not cards. Elves dies "
            "to the pod's removal and this list's own Blasphemous Act, both "
            "modelled. The list has no .xlsx (a DRAFT): two legs."
        ),
        cut_unmeasured=(
            "Mystic Remora is PARTLY modelled: the cumulative upkeep (paid "
            "to age `remora_keep`) and a draw per NONCREATURE spell the pod "
            "casts -- removal, wipes, counterspells, its noncreature route "
            "pieces -- unless its caster pays {4}. NOT: spells the pod model "
            "does not cast (its cantrips, rituals, the rest of a real hand), "
            "most of a real table's noncreature spells. Its row is a floor "
            "and this swap a CEILING by that much. Committed anyway at the "
            "owner's word: the list already draws past its library (§0z294), "
            "so the unmodelled draws are the part it needs least."
        ),
    ),
    Change(
        deck="dathonlist",
        remove="Verduran Enchantress",
        add="Heaven Sent",
        staged="2026-12-05",
        rationale=(
            "The owner, 2026-12-05, choosing this pair over the measured best (Enchantress's Presence and Verduran): 'cut my original pick, but its for a reason the model can't see. My pod runs a lot of toughness reduction effects and board wipes, i believe the enchantment of enchantress' presence will perform better, but i don't want that impacting the engine right now.' "
            "Verduran's row was -0.0154+-0.0052 at T20 (both signals); "
            "Heaven Sent recasts itself every third turn, each recast a "
            "Saga cast for Dathon (§0z299)."
        ),
        evidence=(
            "REAL SWAP, both together, -Verduran Enchantress +Heaven Sent and -Argothian Enchantress +Exploration, each add in its cut's slot, N=15,000 paired, seeds 5000..19999, T20, the lock, the ranked Witness and the late land drop OFF: win T10 +0.0560+-0.0056, T20 +0.0278+-0.0070. The other assignment (Exploration for Verduran, Heaven Sent for Argothian) +0.0271+-0.0070, level with it (+0.0007+-0.0068). Against -Presence +Exploration, -Verduran +Heaven Sent on the same seeds (+0.0459+-0.0070) it is -0.0181+-0.0068 at T20 (results/dathonlist_owner_pair.txt)."
        ),
        notes=(
            "With -Argothian Enchantress +Exploration in the same commit "
            "(§0z302). The list has no .xlsx (a DRAFT): two legs."
        ),
    ),
    Change(
        deck="dathonlist",
        remove="Argothian Enchantress",
        add="Exploration",
        staged="2026-12-05",
        rationale=(
            "The owner, 2026-12-05, choosing this pair over the measured best (Enchantress's Presence and Verduran): 'cut my original pick, but its for a reason the model can't see. My pod runs a lot of toughness reduction effects and board wipes, i believe the enchantment of enchantress' presence will perform better, but i don't want that impacting the engine right now.' "
            "Argothian's row was -0.0103+-0.0055 at T20 (both signals); "
            "Exploration is the owner's backup ramp card (§0z296), a land "
            "drop a turn more for a list short of mana (§0z300)."
        ),
        evidence=(
            "REAL SWAP, both together, -Verduran Enchantress +Heaven Sent and -Argothian Enchantress +Exploration, each add in its cut's slot, N=15,000 paired, seeds 5000..19999, T20, the lock, the ranked Witness and the late land drop OFF: win T10 +0.0560+-0.0056, T20 +0.0278+-0.0070. The other assignment (Exploration for Verduran, Heaven Sent for Argothian) +0.0271+-0.0070, level with it (+0.0007+-0.0068). Against -Presence +Exploration, -Verduran +Heaven Sent on the same seeds (+0.0459+-0.0070) it is -0.0181+-0.0068 at T20 (results/dathonlist_owner_pair.txt)."
        ),
        notes=(
            "With -Verduran Enchantress +Heaven Sent in the same commit "
            "(§0z302). NOT SEEN by the model, at the owner's word: the pod's "
            "toughness reduction and wipes, which kill a creature "
            "enchantress (Argothian, 0/1) and not Enchantress's Presence (an "
            "enchantment); the pod's creature removal and wipes here are a "
            "count against your creatures, not -X/-X effects (§4). The list "
            "has no .xlsx (a DRAFT): two legs."
        ),
    ),
    Change(
        deck="dathonlist",
        remove="Sylvan Library",
        add="Cloud Key",
        staged="2026-12-08",
        rationale=(
            "The owner, 2026-12-08: 'commit the Cloud Key for Sylvan, Vessel for Year of Hell pair', of the two assignments measured level (§0z311). "
            "Sylvan Library's row was -0.0099+-0.0049 at T20 (both signals): "
            "its 4 life a card in a list that ends at ~7 life, and a list "
            "short of mana, not cards (§0z300). Cloud Key, naming "
            "enchantment, makes every Saga {1} cheaper; alone in this slot "
            "+0.0249 / +0.0239 at T20, +0.0280 / +0.0291 at T10 (§0z304)."
        ),
        evidence=(
            "REAL SWAP, both together, -Sylvan Library +Cloud Key and -Year of Hell +Thought Vessel, each add in its cut's slot, the list as committed under §0z303's rules, N=15,000 paired: seeds 5000..19999 win T10 +0.0221+-0.0056, T20 +0.0509+-0.0062; fresh seeds 20000..34999 T10 +0.0229+-0.0056, T20 +0.0501+-0.0063. The other assignment (Vessel for Sylvan, Key for Year of Hell) +0.0502 / +0.0495 at T20, level with it (+0.0007+-0.0052 / +0.0006+-0.0053). Against the sum of its singles -0.0059+-0.0046 / -0.0039+-0.0046 at T20: the second rock loses ~0.004 to the first. At T10, -0.0059 / -0.0060 against -Sylvan +Cloud Key alone (results/dathonlist_pairs_s5000.txt, results/dathonlist_pairs_s20000.txt)."
        ),
        notes=(
            "With -Year of Hell +Thought Vessel in the same commit (§0z312). "
            "The list has no .xlsx (a DRAFT): two legs."
        ),
    ),
    Change(
        deck="dathonlist",
        remove="Year of Hell",
        add="Thought Vessel",
        staged="2026-12-08",
        rationale=(
            "The owner, 2026-12-08: 'commit the Cloud Key for Sylvan, Vessel for Year of Hell pair', of the two assignments measured level (§0z311). "
            "Year of Hell's row was -0.0082+-0.0043 at T20 and a CEILING "
            "(the cards it gives the pod never bring a piece or a land); it "
            "is worth +0.020 at T10, which this swap gives up (§0z310). "
            "Thought Vessel is a {C} rock with no maximum hand size; alone "
            "in this slot +0.0317 / +0.0297 at T20 (§0z310)."
        ),
        evidence=(
            "See -Sylvan Library +Cloud Key, the same measurement (§0z311)."
        ),
        notes=(
            "With -Sylvan Library +Cloud Key in the same commit (§0z312). "
            "The list has no .xlsx (a DRAFT): two legs."
        ),
    ),
    Change(
        deck="dathonlist",
        remove="O'aka, Traveling Merchant",
        add="Geist of Saint Thalia",
        staged="2026-12-12",
        rationale=(
            "The owner, 2026-12-12: 'commit geist for O'Aka, but keep Longshot as planned for now.' "
            "O'aka's row was -0.0042+-0.0037 at T20 (both signals) after §0z317's rebuild, about a blank in its slot (§0z318). "
            "Geist of Saint Thalia, played by 43% of Dathon decks on EDHREC and 59% of those nearest the list (§0z319), "
            "makes every noncreature spell {1} cheaper in a list bound by mana (§0z300); in Rydia's slot +0.0247 / +0.0273 "
            "at T20, ahead of every Saga and ramp candidate head to head on both blocks."
        ),
        evidence=(
            "REAL SWAP -O'aka, Traveling Merchant +Geist of Saint Thalia, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0388+-0.0045, T20 +0.0277+-0.0043. Fresh seeds 20000..34999: T10 +0.0404+-0.0045, T20 +0.0254+-0.0044. WITH -Rydia +Longshot as well (results/dathonlist_edhrec_pairs_s*.txt): -Rydia +Longshot, -O'aka +Geist T20 +0.0556+-0.0057 / +0.0560+-0.0056, T10 +0.1438 / +0.1413; -Rydia +Longshot, -O'aka +Composer T20 +0.0499 / +0.0517, T10 +0.1438 / +0.1400. The two cost reducers overlap: Geist's pair is -0.0047 / -0.0053 under the sum of its singles at T20, Composer's -0.0019 / -0.0037 (inside its bar). (results/dathonlist_edhrec_pairs_s5000.txt, results/dathonlist_edhrec_pairs_s20000.txt)."
        ),
        notes=(
            "§0z320. Longshot for Rydia, the other half of the measured pair, stays SIMULATED at the owner's word. "
            "The list has no .xlsx: two legs."
        ),
    ),
    # §0z390: the owner took sixteen of §0z388's eighteen.
    Change(
        deck='dathonlist', remove="Enchantress's Presence", add='Summon: Fat Chocobo',
        staged="2026-12-26",
        rationale="A Saga creature for the commander's {2}, its tokens and counters doubled by the deck.",
        evidence="IN CONTEXT, N=5,000 paired, seeds 700000.., python 3.13: the deck's whole package +0.0614 +-0.0102 (significant) at T10 and +0.0422 +-0.0109 (significant) at T20; this swap, the others made: +0.0162 +-0.0071 (significant) at T10 and +0.0116 +-0.0076 (significant) at T20. results/screen_swaps_20261226.txt.",
        notes="COMMITTED 2026-12-26 BY THE OWNER (\"Yes, swap out all 16 cards\"; "
              "§0z390), in the cut card's own slot. First measured in §0z388"
              ", on the engine before the scan (§0z389)."),
    Change(
        deck='dathonlist', remove='Rydia, Summoner of Mist', add='Flux Channeler',
        staged="2026-12-26",
        rationale='Every noncreature spell proliferates, so every Saga gains a chapter.',
        evidence="IN CONTEXT, N=5,000 paired, seeds 700000.., python 3.13: the deck's whole package +0.0614 +-0.0102 (significant) at T10 and +0.0422 +-0.0109 (significant) at T20; this swap, the others made: +0.0196 +-0.0070 (significant) at T10 and +0.0102 +-0.0071 (significant) at T20. results/screen_swaps_20261226.txt.",
        notes="COMMITTED 2026-12-26 BY THE OWNER (\"Yes, swap out all 16 cards\"; "
              "§0z390), in the cut card's own slot. First measured in §0z388"
              ", on the engine before the scan (§0z389)."),
    Change(
        deck='dathonlist', remove='Pia, Aether Ascetic', add='The Hunger Tide Rises',
        staged="2026-12-26",
        rationale='A cheap Saga that makes a body each chapter.',
        evidence="IN CONTEXT, N=5,000 paired, seeds 700000.., python 3.13: the deck's whole package +0.0614 +-0.0102 (significant) at T10 and +0.0422 +-0.0109 (significant) at T20; this swap, the others made: +0.0166 +-0.0071 (significant) at T10 and +0.0170 +-0.0075 (significant) at T20. results/screen_swaps_20261226.txt.",
        notes="COMMITTED 2026-12-26 BY THE OWNER (\"Yes, swap out all 16 cards\"; "
              "§0z390), in the cut card's own slot. First measured in §0z388"
              ", on the engine before the scan (§0z389)."),
]


# Exploration, the backup ramp card (§0z296), was committed in §0z302.
MEASURED: list[Candidate] = []


CHANGES: list[Change] = []


WITHDRAWN: list[Change] = []


SIMULATED: list[Simulated] = [
    Simulated(
        deck='dathonlist', remove="Enchantress's Presence", add='Doubling Season',
        measured='2026-12-26', source='results/screen_leaders_20261226.txt',
        result="REAL SWAP -Enchantress's Presence +Doubling Season, IN CONTEXT (build_pending), N=15,000 paired, seeds 400000..414999, T10 read off the T20 game, python 3.13.18: +0.0311 +-0.0041 (significant) at T10 and +0.0206 +-0.0045 (significant) at T20.",
        notes="§0z388, on seeds the screen (§0z387) never saw. With the deck's other leaders (all four; out: Enchantress's Presence, Rydia, Summoner of Mist, Pia, Aether Ascetic, Eidolon of Blossoms): +0.0864 +-0.0064 at T10 and +0.0581 +-0.0069 at T20. NOT STAGED: the owner does not own it (2026-12-26).",
    ),
    Simulated(
        deck="dathonlist", remove="Sylvan Library", add='Thought Vessel',
        measured="2026-12-05",
        result=("REAL SWAP -Sylvan Library +Thought Vessel, N=15,000 paired, seeds "
                "5000..19999, the list as committed (§0z302) under §0z303's rules: win T10 +0.0158+-0.0045, T20 +0.0269+-0.0050. Fresh seeds 20000..34999: T10 +0.0146+-0.0043, T20 +0.0259+-0.0050. Over the blank in the slot +0.0171 / +0.0212 at T20; its 'no maximum hand size' alone +0.0038+-0.0022 (the rest is the {C}). With -Year of Hell +Cloud Key as well (§0z311, 2026-12-08): T10 +0.0234+-0.0055 / +0.0193+-0.0055, T20 +0.0502+-0.0062 / +0.0495+-0.0063 on the two blocks (results/dathonlist_pairs_s5000.txt)."),
        source="results/dathonlist_four.txt",
        notes="§0z304: the owner's four candidates, ranked in one slot."),
    Simulated(
        deck="dathonlist", remove="Sylvan Library", add='Elixir of Immortality',
        measured="2026-12-05",
        result=("REAL SWAP -Sylvan Library +Elixir of Immortality, N=15,000 paired, seeds "
                "5000..19999, the list as committed (§0z302) under §0z303's rules: win T10 +0.0063+-0.0045, T20 +0.0191+-0.0051. Fresh seeds 20000..34999: T10 +0.0037+-0.0044, T20 +0.0180+-0.0050. Over the blank +0.0093 / +0.0133 at T20; its activation alone +0.0071+-0.0015, 0.064 uses a game, 80% at 20 cards or fewer."),
        source="results/dathonlist_four.txt",
        notes="§0z304: the owner's four candidates, ranked in one slot."),
    Simulated(
        deck="dathonlist", remove="Sylvan Library", add='Nesting Grounds',
        measured="2026-12-05",
        result=("REAL SWAP -Sylvan Library +Nesting Grounds, N=15,000 paired, seeds "
                "5000..19999, the list as committed (§0z302) under §0z303's rules: win T10 +0.0021+-0.0046, T20 +0.0138+-0.0053. Fresh seeds 20000..34999: T10 +0.0058+-0.0046, T20 +0.0167+-0.0052. Over the blank +0.0040 / +0.0121 at T20 -- a 38th land; its move LOSES, -0.0061+-0.0029 at T20 against the same card as a {C} land, and in Karn's Bastion's slot the swap is -0.0069 / -0.0052."),
        source="results/dathonlist_four.txt",
        notes="§0z304: the owner's four candidates, ranked in one slot."),
    Simulated(
        deck="dathonlist", remove='Year of Hell', add='Cloud Key',
        measured="2026-12-08",
        result=("REAL SWAP -Year of Hell +Cloud Key, N=15,000 paired, seeds "
                "5000..19999, the list as committed under §0z303's rules: win T10 +0.0122+-0.0044, T20 +0.0283+-0.0049. Fresh seeds 20000..34999: T10 +0.0085+-0.0044, T20 +0.0247+-0.0050. Over the blank +0.0207 / +0.0216 at T20; the only one of the three that does not lose T10 games in this slot. With -Sylvan Library +Thought Vessel as well: see that entry (§0z311)."),
        source='results/dathonlist_year_slot_s5000.txt',
        notes="§0z310: the §0z304 candidates in the slots of the table's two other negative evaluated rows."),
    Simulated(
        deck="dathonlist", remove='Year of Hell', add='Elixir of Immortality',
        measured="2026-12-08",
        result=("REAL SWAP -Year of Hell +Elixir of Immortality, N=15,000 paired, seeds "
                "5000..19999, the list as committed under §0z303's rules: win T10 -0.0107+-0.0043, T20 +0.0222+-0.0049. Fresh seeds 20000..34999: T10 -0.0111+-0.0043, T20 +0.0224+-0.0048. Over the blank +0.0146 / +0.0193 at T20."),
        source='results/dathonlist_year_slot_s5000.txt',
        notes="§0z310: the §0z304 candidates in the slots of the table's two other negative evaluated rows."),
    Simulated(
        deck="dathonlist", remove="O'aka, Traveling Merchant", add='Cloud Key',
        measured="2026-12-08",
        result=("REAL SWAP -O'aka, Traveling Merchant +Cloud Key, N=15,000 paired, seeds "
                "5000..19999, the list as committed under §0z303's rules: win T10 +0.0274+-0.0044, T20 +0.0127+-0.0048. Fresh seeds 20000..34999: T10 +0.0267+-0.0043, T20 +0.0117+-0.0047. Over the blank +0.0055 / +0.0091 at T20."),
        source='results/dathonlist_oak_slot_s5000.txt',
        notes="§0z310: the §0z304 candidates in the slots of the table's two other negative evaluated rows."),
    Simulated(
        deck="dathonlist", remove="O'aka, Traveling Merchant", add='Thought Vessel',
        measured="2026-12-08",
        result=("REAL SWAP -O'aka, Traveling Merchant +Thought Vessel, N=15,000 paired, seeds "
                "5000..19999, the list as committed under §0z303's rules: win T10 +0.0146+-0.0042, T20 +0.0165+-0.0048. Fresh seeds 20000..34999: T10 +0.0120+-0.0041, T20 +0.0129+-0.0047. Over the blank +0.0093 / +0.0102 at T20."),
        source='results/dathonlist_oak_slot_s5000.txt',
        notes="§0z310: the §0z304 candidates in the slots of the table's two other negative evaluated rows."),
    Simulated(
        deck="dathonlist", remove="O'aka, Traveling Merchant", add='Elixir of Immortality',
        measured="2026-12-09",
        result=("REAL SWAP -O'aka, Traveling Merchant +Elixir of Immortality, N=15,000 paired, seeds "
                "5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0001+-0.0041, T20 +0.0062+-0.0043. Fresh seeds 20000..34999: T10 +0.0017+-0.0041, T20 +0.0086+-0.0042. Over the blank +0.0020 / +0.0055 at T20. (§0z310 measured it on the list before §0z312: T20 +0.0090 / +0.0108.)"),
        source="results/dathonlist_oaka_slot_s5000.txt",
        notes="§0z318, replacing §0z310's record of the same swap on the old list. The owner, 2026-12-08: 'do not make this swap yet'."),
    Simulated(
        deck="dathonlist", remove="Enchantress's Presence", add='Heaven Sent',
        measured="2026-12-04",
        result=("REAL SWAP -Enchantress's Presence +Heaven Sent, N=15,000 paired, seeds "
                "5000..19999, the lock and the ranked Witness: win T10 +0.0281+-0.0042, T20 +0.0258+-0.0054. Fresh seeds 20000..34999: T10 +0.0276+-0.0041, T20 +0.0249+-0.0055. Over a blank in the slot +0.0133+-0.0053 at T20."),
        source='results/dathonlist_heaven.txt',
        notes="§0z299: the owner's Heaven Sent; Exploration is the backup (§0z296)."),
    Simulated(
        deck="dathonlist", remove="Enchantress's Presence", add='Exploration',
        measured="2026-12-04",
        result=("REAL SWAP -Enchantress's Presence +Exploration, N=15,000 paired, seeds "
                "5000..19999, the lock and the ranked Witness: win T10 +0.0396+-0.0049, T20 +0.0293+-0.0061. Fresh seeds 20000..34999: T10 +0.0407+-0.0049, T20 +0.0349+-0.0064. With -Verduran Enchantress +Heaven Sent as well: T20 +0.0459+-0.0070, fresh +0.0543+-0.0070 (results/dathonlist_two_swaps.txt)."),
        source='results/dathonlist_presence_slot.txt',
        notes="§0z299: the owner's Heaven Sent; Exploration is the backup (§0z296)."),
    Simulated(
        deck="dathonlist", remove="Mystic Remora", add='Wolfwillow Haven',
        measured="2026-12-03",
        result=("REAL SWAP -Mystic Remora +Wolfwillow Haven, N=15,000 paired, seeds "
                "5000..19999: win T10 +0.0237+-0.0042, T20 +0.0313+-0.0066."
                ""),
        source="results/dathonlist_ramp.txt",
        notes="§0z296: the owner asked for ramp in Remora's slot."),
    Simulated(
        deck="dathonlist", remove="Mystic Remora", add='Overgrowth',
        measured="2026-12-03",
        result=("REAL SWAP -Mystic Remora +Overgrowth, N=15,000 paired, seeds "
                "5000..19999: win T10 +0.0249+-0.0038, T20 +0.0368+-0.0059."
                ""),
        source="results/dathonlist_ramp.txt",
        notes="§0z296: the owner asked for ramp in Remora's slot."),
    Simulated(
        deck="dathonlist", remove="Mystic Remora", add='Exploration',
        measured="2026-12-03",
        result=("REAL SWAP -Mystic Remora +Exploration, N=15,000 paired, seeds "
                "5000..19999: win T10 +0.0346+-0.0042, T20 +0.0413+-0.0063."
                " Fresh seeds 20000..34999: T10 +0.0328+-0.0042, T20 +0.0364+-0.0064."),
        source="results/dathonlist_ramp.txt",
        notes="§0z296: the owner asked for ramp in Remora's slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Overgrowth',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Overgrowth, N=15,000 paired, seeds "
                "5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0154+-0.0045, T20 +0.0080+-0.0046. Fresh seeds 20000..34999: T10 +0.0155+-0.0046, T20 +0.0099+-0.0047. Over the blank in the slot +0.0026 / +0.0059 at T20, +0.0093 / +0.0087 at T10. Beats Wolfwillow Haven on both blocks (+0.0054 / +0.0052 at T20); level with Elixir at T20, ahead at T10 (+0.0107 / +0.0096)."),
        source='results/dathonlist_rydia_slot_s5000.txt',
        notes="§0z318: the catalogue's mana and Elixir in the slots of the rebuilt table's two negative rows."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Wolfwillow Haven',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Wolfwillow Haven, N=15,000 paired, seeds "
                "5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0055+-0.0053, T20 +0.0026+-0.0056. Fresh seeds 20000..34999: T10 +0.0082+-0.0055, T20 +0.0047+-0.0055. Inside its bar at T20 on both blocks; over the blank -0.0028 / +0.0007."),
        source='results/dathonlist_rydia_slot_s5000.txt',
        notes="§0z318: the catalogue's mana and Elixir in the slots of the rebuilt table's two negative rows."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Elixir of Immortality',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Elixir of Immortality, N=15,000 paired, seeds "
                "5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0047+-0.0043, T20 +0.0059+-0.0043. Fresh seeds 20000..34999: T10 +0.0059+-0.0042, T20 +0.0065+-0.0044. Over the blank +0.0005 / +0.0025 at T20: about the blank's own +0.0054 / +0.0040, Rydia's row."),
        source='results/dathonlist_rydia_slot_s5000.txt',
        notes="§0z318: the catalogue's mana and Elixir in the slots of the rebuilt table's two negative rows."),
    Simulated(
        deck="dathonlist", remove="O'aka, Traveling Merchant", add='Overgrowth',
        measured="2026-12-09",
        result=("REAL SWAP -O'aka, Traveling Merchant +Overgrowth, N=15,000 paired, seeds "
                "5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0107+-0.0046, T20 +0.0063+-0.0047. Fresh seeds 20000..34999: T10 +0.0111+-0.0045, T20 +0.0076+-0.0046. Over the blank +0.0021 / +0.0045 at T20, +0.0103 / +0.0086 at T10; level with Elixir at T20, ahead at T10."),
        source='results/dathonlist_oaka_slot_s5000.txt',
        notes="§0z318: the catalogue's mana and Elixir in the slots of the rebuilt table's two negative rows."),
    Simulated(
        deck="dathonlist", remove="O'aka, Traveling Merchant", add='Wolfwillow Haven',
        measured="2026-12-09",
        result=("REAL SWAP -O'aka, Traveling Merchant +Wolfwillow Haven, N=15,000 paired, seeds "
                "5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0061+-0.0054, T20 +0.0077+-0.0056. Fresh seeds 20000..34999: T10 +0.0017+-0.0053, T20 +0.0015+-0.0055. Significant on the first block only; behind Overgrowth on the fresh one (-0.0061 at T20)."),
        source='results/dathonlist_oaka_slot_s5000.txt',
        notes="§0z318: the catalogue's mana and Elixir in the slots of the rebuilt table's two negative rows."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Geist of Saint Thalia',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Geist of Saint Thalia, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0469+-0.0047, T20 +0.0247+-0.0045. Fresh seeds 20000..34999: T10 +0.0457+-0.0045, T20 +0.0273+-0.0045. Over the blank in the slot +0.0193 / +0.0233 at T20, +0.0408 / +0.0388 at T10.'),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Entity Tracker',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Entity Tracker, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 -0.0121+-0.0043, T20 -0.0059+-0.0046. Fresh seeds 20000..34999: T10 -0.0163+-0.0043, T20 -0.0049+-0.0045. Over the blank in the slot -0.0113 / -0.0089 at T20, -0.0181 / -0.0232 at T10. Below the blank on both blocks: a draw engine, and the list is bound by mana, not cards (§0z300). Its flash is not modelled (cast in the main phase): understates a little.'),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Composer of Spring',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Composer of Spring, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0427+-0.0047, T20 +0.0202+-0.0045. Fresh seeds 20000..34999: T10 +0.0450+-0.0047, T20 +0.0223+-0.0045. Over the blank in the slot +0.0148 / +0.0183 at T20, +0.0366 / +0.0381 at T10.'),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Training Grounds',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Training Grounds, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0087+-0.0046, T20 +0.0007+-0.0047. Fresh seeds 20000..34999: T10 +0.0097+-0.0046, T20 +0.0016+-0.0047. Over the blank in the slot -0.0047 / -0.0024 at T20, +0.0026 / +0.0029 at T10. Mechanism (400 games): cast in 63% of games, Dathon's sink 1.79 -> 2.67 lore counters a game; the extra counters do not move win rate (the sink is bound by its skip rules more than by mana)."),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Roar of Endless Song',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Roar of Endless Song, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0312+-0.0046, T20 +0.0122+-0.0045. Fresh seeds 20000..34999: T10 +0.0316+-0.0044, T20 +0.0105+-0.0044. Over the blank in the slot +0.0068 / +0.0065 at T20, +0.0251 / +0.0247 at T10.'),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Summon: Magus Sisters',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Summon: Magus Sisters, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0143+-0.0044, T20 +0.0041+-0.0045. Fresh seeds 20000..34999: T10 +0.0130+-0.0043, T20 +0.0035+-0.0045. Over the blank in the slot -0.0013 / -0.0005 at T20, +0.0082 / +0.0061 at T10. PARTLY: the shield counter and the fight are not modelled (understates).'),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='The Weatherseed Treaty',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +The Weatherseed Treaty, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0256+-0.0044, T20 +0.0139+-0.0044. Fresh seeds 20000..34999: T10 +0.0253+-0.0044, T20 +0.0127+-0.0045. Over the blank in the slot +0.0085 / +0.0087 at T20, +0.0195 / +0.0185 at T10.'),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Burn, Burn, Tree and Fern',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Burn, Burn, Tree and Fern, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0100+-0.0043, T20 +0.0158+-0.0046. Fresh seeds 20000..34999: T10 +0.0130+-0.0043, T20 +0.0206+-0.0046. Over the blank in the slot +0.0104 / +0.0166 at T20, +0.0039 / +0.0061 at T10.'),
        source='results/dathonlist_edhrec_rydia_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Longshot, Rebel Bowman',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Longshot, Rebel Bowman, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.1119+-0.0057, T20 +0.0325+-0.0047. Fresh seeds 20000..34999: T10 +0.1085+-0.0056, T20 +0.0359+-0.0046. Over the blank in the slot +0.0271 / +0.0319 at T20, +0.1059 / +0.1017 at T10. At lorehold's priority 8 / threat 7.5 (the list's constant). At a first guess of 7.5 / 6.0 (results/dathonlist_edhrec_rydia_s*.txt): T20 +0.0355 / +0.0382, T10 +0.1219 / +0.1169 -- the pod's answer rate moves it a little, not the sign. Mechanism (600 games): 3.1 triggers a game, drain damage 47 -> 57, the pod answers it in 23% of the games it is cast (at threat 6.0). ON THE LIST WITH GEIST (§0z320, committed in O'aka's slot), from the pair run: the pair minus -O'aka +Geist alone, T20 +0.0279+-0.0044 / +0.0306+-0.0044, T10 +0.1050 / +0.1009 -- Longshot's worth on top of Geist, not re-run on the committed list. WITH -O'aka +Geist or +Composer as well (results/dathonlist_edhrec_pairs_s*.txt): -Rydia +Longshot, -O'aka +Geist T20 +0.0556+-0.0057 / +0.0560+-0.0056, T10 +0.1438 / +0.1413; -Rydia +Longshot, -O'aka +Composer T20 +0.0499 / +0.0517, T10 +0.1438 / +0.1400. The two cost reducers overlap: Geist's pair is -0.0047 / -0.0053 under the sum of its singles at T20, Composer's -0.0019 / -0.0037 (inside its bar)."),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Dryad of the Ilysian Grove',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Dryad of the Ilysian Grove, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0163+-0.0056, T20 +0.0057+-0.0056. Fresh seeds 20000..34999: T10 +0.0174+-0.0055, T20 +0.0087+-0.0056. Over the blank in the slot +0.0003 / +0.0047 at T20, +0.0103 / +0.0105 at T10. At rendmaw's priority 9 / threat 5.5 (the list's constant). At a first guess of 8.5 / 3.0 (results/dathonlist_edhrec_rydia_s*.txt): T20 +0.0121 / +0.0117 -- THREAT MATTERS for this card: half its row is how hard the pod aims at it."),
        source='results/dathonlist_edhrec_dryad_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Summon: Shiva',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Summon: Shiva, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0175+-0.0043, T20 +0.0105+-0.0043. Fresh seeds 20000..34999: T10 +0.0148+-0.0042, T20 +0.0077+-0.0044. Over the blank in the slot +0.0051 / +0.0037 at T20, +0.0114 / +0.0079 at T10.'),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Scroll of Isildur',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Scroll of Isildur, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0196+-0.0044, T20 +0.0111+-0.0045. Fresh seeds 20000..34999: T10 +0.0191+-0.0043, T20 +0.0095+-0.0046. Over the blank in the slot +0.0057 / +0.0055 at T20, +0.0135 / +0.0123 at T10. PARTLY: I's artifact is a route answer; the Ring's tempting is not modelled."),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='The Elder Dragon War',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +The Elder Dragon War, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0109+-0.0044, T20 +0.0133+-0.0046. Fresh seeds 20000..34999: T10 +0.0078+-0.0044, T20 +0.0129+-0.0046. Over the blank in the slot +0.0079 / +0.0089 at T20, +0.0049 / +0.0009 at T10. Read ahead by the pilot\'s rule (`elder_war_start` "auto"): I when it kills at least as many of the pod\'s bodies as of yours, else II; chapter I kills your own toughness-2 creatures (charged).'),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='The Flux',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +The Flux, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0094+-0.0044, T20 +0.0099+-0.0046. Fresh seeds 20000..34999: T10 +0.0088+-0.0043, T20 +0.0129+-0.0047. Over the blank in the slot +0.0045 / +0.0089 at T20, +0.0033 / +0.0019 at T10.'),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Summon: G.F. Ifrit',
        measured="2026-12-09",
        result=('REAL SWAP -Rydia, Summoner of Mist +Summon: G.F. Ifrit, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0232+-0.0044, T20 +0.0099+-0.0044. Fresh seeds 20000..34999: T10 +0.0244+-0.0043, T20 +0.0107+-0.0044. Over the blank in the slot +0.0045 / +0.0067 at T20, +0.0171 / +0.0175 at T10.'),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Summon: Esper Valigarmanda',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Summon: Esper Valigarmanda, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0213+-0.0043, T20 +0.0083+-0.0043. Fresh seeds 20000..34999: T10 +0.0228+-0.0043, T20 +0.0091+-0.0043. Over the blank in the slot +0.0029 / +0.0051 at T20, +0.0152 / +0.0159 at T10. PARTLY: the opponents' graveyards are not objects; your own instant or sorcery is exiled and recast."),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Rydia, Summoner of Mist', add='Summon: Brynhildr',
        measured="2026-12-09",
        result=("REAL SWAP -Rydia, Summoner of Mist +Summon: Brynhildr, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0312+-0.0045, T20 +0.0160+-0.0044. Fresh seeds 20000..34999: T10 +0.0286+-0.0044, T20 +0.0139+-0.0045. Over the blank in the slot +0.0106 / +0.0099 at T20, +0.0251 / +0.0217 at T10. PARTLY: II and III's haste is not modelled (understates)."),
        source='results/dathonlist_edhrec_sagas_s5000.txt',
        notes="§0z319: the most-played cards in every Dathon deck on EDHREC (results/dathon_edhrec_decks.md), head to head in the table's weakest slot."),
    Simulated(
        deck="dathonlist", remove='Bloodstained Mire', add='Rockfall Vale',
        measured="2026-12-09",
        result=('REAL SWAP -Bloodstained Mire +Rockfall Vale, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0021+-0.0038, T20 +0.0071+-0.0039. Fresh seeds 20000..34999: T10 -0.0010+-0.0037, T20 +0.0013+-0.0039. Over the blank in the slot +0.0174 / +0.0094 at T20, +0.0163 / +0.0111 at T10.'),
        source='results/dathonlist_edhrec_lands_s5000.txt',
        notes="§0z319: EDHREC's most-played lands not in the list, in the slot of the least-played land Dathon players run (Bloodstained Mire, 7%)."),
    Simulated(
        deck="dathonlist", remove='Bloodstained Mire', add='Dreamroot Cascade',
        measured="2026-12-09",
        result=('REAL SWAP -Bloodstained Mire +Dreamroot Cascade, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0007+-0.0038, T20 +0.0037+-0.0040. Fresh seeds 20000..34999: T10 -0.0026+-0.0037, T20 +0.0005+-0.0040. Over the blank in the slot +0.0139 / +0.0085 at T20, +0.0149 / +0.0095 at T10.'),
        source='results/dathonlist_edhrec_lands_s5000.txt',
        notes="§0z319: EDHREC's most-played lands not in the list, in the slot of the least-played land Dathon players run (Bloodstained Mire, 7%)."),
    Simulated(
        deck="dathonlist", remove='Bloodstained Mire', add='Stormcarved Coast',
        measured="2026-12-09",
        result=('REAL SWAP -Bloodstained Mire +Stormcarved Coast, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 -0.0017+-0.0038, T20 +0.0049+-0.0040. Fresh seeds 20000..34999: T10 -0.0019+-0.0037, T20 -0.0007+-0.0040. Over the blank in the slot +0.0151 / +0.0073 at T20, +0.0126 / +0.0101 at T10.'),
        source='results/dathonlist_edhrec_lands_s5000.txt',
        notes="§0z319: EDHREC's most-played lands not in the list, in the slot of the least-played land Dathon players run (Bloodstained Mire, 7%)."),
    Simulated(
        deck="dathonlist", remove='Bloodstained Mire', add='Yavimaya Coast',
        measured="2026-12-09",
        result=('REAL SWAP -Bloodstained Mire +Yavimaya Coast, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0013+-0.0040, T20 -0.0054+-0.0042. Fresh seeds 20000..34999: T10 -0.0001+-0.0040, T20 -0.0069+-0.0042. Over the blank in the slot +0.0049 / +0.0011 at T20, +0.0156 / +0.0120 at T10.'),
        source='results/dathonlist_edhrec_lands_s5000.txt',
        notes="§0z319: EDHREC's most-played lands not in the list, in the slot of the least-played land Dathon players run (Bloodstained Mire, 7%)."),
    Simulated(
        deck="dathonlist", remove='Bloodstained Mire', add='Shivan Reef',
        measured="2026-12-09",
        result=('REAL SWAP -Bloodstained Mire +Shivan Reef, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 -0.0034+-0.0040, T20 -0.0038+-0.0042. Fresh seeds 20000..34999: T10 -0.0031+-0.0038, T20 -0.0074+-0.0042. Over the blank in the slot +0.0065 / +0.0007 at T20, +0.0109 / +0.0090 at T10.'),
        source='results/dathonlist_edhrec_lands_s5000.txt',
        notes="§0z319: EDHREC's most-played lands not in the list, in the slot of the least-played land Dathon players run (Bloodstained Mire, 7%)."),
    Simulated(
        deck="dathonlist", remove='Bloodstained Mire', add='Karplusan Forest',
        measured="2026-12-09",
        result=('REAL SWAP -Bloodstained Mire +Karplusan Forest, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0009+-0.0040, T20 -0.0042+-0.0042. Fresh seeds 20000..34999: T10 -0.0003+-0.0040, T20 -0.0081+-0.0042. Over the blank in the slot +0.0061 / -0.0001 at T20, +0.0152 / +0.0118 at T10.'),
        source='results/dathonlist_edhrec_lands_s5000.txt',
        notes="§0z319: EDHREC's most-played lands not in the list, in the slot of the least-played land Dathon players run (Bloodstained Mire, 7%)."),
    Simulated(
        deck="dathonlist", remove="O'aka, Traveling Merchant", add='Composer of Spring',
        measured="2026-12-09",
        result=("REAL SWAP -O'aka, Traveling Merchant +Composer of Spring, N=15,000 paired, seeds 5000..19999, the list as committed after §0z317 (python 3.13.18): win T10 +0.0427+-0.0048, T20 +0.0193+-0.0045. Fresh seeds 20000..34999: T10 +0.0396+-0.0046, T20 +0.0196+-0.0044. WITH -Rydia +Longshot as well (results/dathonlist_edhrec_pairs_s*.txt): -Rydia +Longshot, -O'aka +Geist T20 +0.0556+-0.0057 / +0.0560+-0.0056, T10 +0.1438 / +0.1413; -Rydia +Longshot, -O'aka +Composer T20 +0.0499 / +0.0517, T10 +0.1438 / +0.1400. The two cost reducers overlap: Geist's pair is -0.0047 / -0.0053 under the sum of its singles at T20, Composer's -0.0019 / -0.0037 (inside its bar)."),
        source='results/dathonlist_edhrec_pairs_s5000.txt',
        notes="§0z319: the two swaps the EDHREC pass ranks first, together and apart."),
]


# Heaven Sent's proposal (§0z299, its verified oracle text and the engine
# work it needed) was committed in §0z302; the text is quoted in
# `edhmc/saga.py`'s chapter table.
PROPOSED: list[Proposal] = [
    Proposal(
        deck="dathonlist",
        card='Nesting Grounds',
        cost='',
        identity="",
        type_line='Land',
        oracle='{T}: Add {C}.\n{1}, {T}: Move a counter from target permanent you control onto a second target permanent. Activate only as a sorcery.',
        verified="2026-12-05",
        rationale="The owner, 2026-12-05: 'can you look up Cloud Key (choosing enchantment), nesting ground (moving counters from cheap sagas onto more expensive sagas), thought vessel, and elixir of immortality (to prevent decking) and rank them'. A colourless land that moves a lore counter from a cheap Saga onto a dear one, advancing its chapters; the cheap one repeats a chapter.",
        implement='MODELLED (§0z304): `SagaGame.nesting_step`, a lore counter from the cheapest Saga onto the dearest live one (122.5 is a removal and a put; 714.2b fires the chapter), as main phase 1 begins (`nesting_when`). Its other counters (+1/+1, age) are not moved. Pinned NG.',
        triage="LIVE",
        prepared="tests/test_dathonlist.py, 2026-12-05: CK, NG, EL, TV, each with its mutation exact (§0z304).",
    ),
    Proposal(
        deck="dathonlist",
        card='Elixir of Immortality',
        cost='{1}',
        identity="",
        type_line='Artifact',
        oracle="{2}, {T}: You gain 5 life. Shuffle this artifact and your graveyard into their owner's library.",
        verified="2026-12-05",
        rationale="The owner, 2026-12-05: 'can you look up Cloud Key (choosing enchantment), nesting ground (moving counters from cheap sagas onto more expensive sagas), thought vessel, and elixir of immortality (to prevent decking) and rank them'. Against decking, and 5 life; it shuffles the graveyard back.",
        implement='MODELLED (§0z304): `SagaGame.elixir_step` with the sinks, while the library is at most `elixir_library` (20) or life at most `elixir_life` (10). Pinned EL.',
        triage="LIVE",
        prepared="tests/test_dathonlist.py, 2026-12-05: CK, NG, EL, TV, each with its mutation exact (§0z304).",
    ),
    # THE CARD SCREEN'S LEADERS, 2026-12-26 (§0z387, §0z388). Oracle text from
    # api.scryfall.com the same day.
    Proposal(
        deck='dathonlist', card='Doubling Season', cost='{4}{G}',
        identity='G', type_line='Enchantment',
        oracle='If an effect would create one or more tokens under your control, it creates twice that many of those tokens instead.\nIf an effect would put one or more counters on a permanent you control, it puts twice that many of those counters on that permanent instead.',
        verified='2026-12-26',
        rationale="The owner asked (2026-12-26). Sagas enter with two lore counters, Dathon's {2} puts two, and every chapter's tokens and counters double.",
        implement="DONE 2026-12-26. `SagaGame.season`: `tokens`, `add_counters` and `sagas.effect_counters` (714.3a's entering counter, not 714.3c's turn-based one); `season_tokens`, `season_counters`.",
        triage='LIVE',
        prepared='tests/test_screen_leaders.py',
        rejected="MEASURED 2026-12-26 and PROMOTED: the real swap is a Simulated entry (§0z388). Closed rather than deleted so the verified oracle text stays where it was written.",
    ),
    Proposal(
        deck='dathonlist', card='Summon: Fat Chocobo', cost='{4}{G}',
        identity='G', type_line='Enchantment Creature — Saga Bird',
        oracle='(As this Saga enters and after your draw step, add a lore counter. Sacrifice after IV.)\nI — Wark — Create a 2/2 green Bird creature token with "Whenever a land you control enters, this token gets +1/+0 until end of turn."\nII, III, IV — Kerplunk — Creatures you control gain trample until end of turn.',
        verified='2026-12-26',
        rationale='A 4/4 with a growing Bird for five, kept by a counter remover. Cut in draft 3 as one of the weakest Sagas; the engine has changed a great deal since.',
        implement="DONE 2026-12-26. Implemented for the simulator's draft (`CHAPTERS`).",
        triage='LIVE',
        prepared='tests/test_screen_leaders.py',
        rejected="MEASURED 2026-12-26 and PROMOTED: the real swap is a Simulated entry (§0z388). Closed rather than deleted so the verified oracle text stays where it was written.",
    ),
    Proposal(
        deck='dathonlist', card='The Hunger Tide Rises', cost='{2}{G}',
        identity='G', type_line='Enchantment — Saga',
        oracle='(As this Saga enters and after your draw step, add a lore counter. Sacrifice after IV.)\nI, II, III — Create a 1/1 black and green Insect creature token.\nIV — Sacrifice any number of creatures. Search your library and/or graveyard for a creature card with mana value less than or equal to the number of creatures sacrificed this way and put it onto the battlefield. If you search your library this way, shuffle.',
        verified='2026-12-26',
        rationale='Three bodies and then a creature from the library into play, for three mana.',
        implement="DONE 2026-12-26. Implemented for the simulator's draft (`CHAPTERS`).",
        triage='LIVE',
        prepared='tests/test_screen_leaders.py',
        rejected="MEASURED 2026-12-26 and PROMOTED: the real swap is a Simulated entry (§0z388). Closed rather than deleted so the verified oracle text stays where it was written.",
    ),
    Proposal(
        deck='dathonlist', card='Flux Channeler', cost='{2}{U}',
        identity='U', type_line='Creature — Human Wizard',
        oracle='Whenever you cast a noncreature spell, proliferate. (Choose any number of permanents and/or players, then give each another counter of each kind already there.)',
        verified='2026-12-26',
        rationale='Every Saga cast moves every other Saga on. The owner cut it in draft 5 before the counter engine was finished.',
        implement="DONE 2026-12-26. Implemented for the simulator's draft (`SagaGame.on_cast`, `cast_proliferates`).",
        triage='LIVE',
        prepared='tests/test_screen_leaders.py',
        rejected="MEASURED 2026-12-26 and PROMOTED: the real swap is a Simulated entry (§0z388). Closed rather than deleted so the verified oracle text stays where it was written.",
    ),
]


# RAMP CANDIDATES for Mystic Remora's slot (§0z296), catalogued so a
# Change can name them.
CATALOG = (dathonlist_v1, {c.name: c for c in dathonlist_v1.RAMP_CANDIDATES
                           + (dathonlist_v1.HEAVEN_SENT,)
                           + dathonlist_v1.FOUR_CANDIDATES
                           + dathonlist_v1.EDHREC_SPELLS
                           + dathonlist_v1.EDHREC_LANDS
                           + dathonlist_v1.EDHREC_SAGAS
                           + dathonlist_v1.SCREEN_CANDIDATES})

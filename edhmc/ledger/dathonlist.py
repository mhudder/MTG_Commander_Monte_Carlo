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
]


# Exploration, the backup ramp card (§0z296), was committed in §0z302.
MEASURED: list[Candidate] = []


CHANGES: list[Change] = []


WITHDRAWN: list[Change] = []


SIMULATED: list[Simulated] = [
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
]


# RAMP CANDIDATES for Mystic Remora's slot (§0z296), catalogued so a
# Change can name them.
CATALOG = (dathonlist_v1, {c.name: c for c in dathonlist_v1.RAMP_CANDIDATES
                           + (dathonlist_v1.HEAVEN_SENT,)
                           + dathonlist_v1.FOUR_CANDIDATES})

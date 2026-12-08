"""dathonlist's ledger entries and swap-in catalog.

DATA ONLY. `edhmc/pending.py` gathers these lists from every deck's
module (in `edhmc/registry.py`'s order) and holds the logic and the
checks; `docs/LEDGER_STATES.md` defines the states. ORDER WITHIN A LIST IS
MEANINGFUL: `build_pending` applies CHANGES in this order, and the cache
fingerprint hashes it. Every entry here must name this deck; the package
refuses one that does not (`edhmc/ledger/__init__.py`).

The owner's Dathon list, draft 5 (§0z290), a DRAFT (`registry.DRAFT`):
the list IS the owner's choice, made in `results/dathon_list_draft5.md`,
not a staged change; nothing is staged against it until it has been
measured. The first head-to-heads against it: ramp for Mystic Remora's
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
        deck="dathonlist", remove="Sylvan Library", add='Cloud Key',
        measured="2026-12-05",
        result=("REAL SWAP -Sylvan Library +Cloud Key, N=15,000 paired, seeds "
                "5000..19999, the list as committed (§0z302) under §0z303's rules: win T10 +0.0280+-0.0046, T20 +0.0249+-0.0050. Fresh seeds 20000..34999: T10 +0.0291+-0.0045, T20 +0.0239+-0.0050. Over the blank +0.0151 / +0.0192 at T20; its {1} off enchantments alone +0.0234+-0.0045 (T10 +0.0373): the whole card. With -Year of Hell +Thought Vessel as well (§0z311, 2026-12-08): T10 +0.0221+-0.0056 / +0.0229+-0.0056, T20 +0.0509+-0.0062 / +0.0501+-0.0063 on the two blocks (results/dathonlist_pairs_s5000.txt)."),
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
        deck="dathonlist", remove='Year of Hell', add='Thought Vessel',
        measured="2026-12-08",
        result=("REAL SWAP -Year of Hell +Thought Vessel, N=15,000 paired, seeds "
                "5000..19999, the list as committed under §0z303's rules: win T10 -0.0045+-0.0045, T20 +0.0317+-0.0051. Fresh seeds 20000..34999: T10 -0.0038+-0.0045, T20 +0.0297+-0.0051. Over the blank +0.0241 / +0.0265 at T20; level with Cloud Key at T20 (-0.0034 / -0.0049 Key minus Vessel), behind it at T10. With -Sylvan Library +Cloud Key as well: see that entry (§0z311)."),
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
        measured="2026-12-08",
        result=("REAL SWAP -O'aka, Traveling Merchant +Elixir of Immortality, N=15,000 paired, seeds "
                "5000..19999, the list as committed under §0z303's rules: win T10 +0.0064+-0.0041, T20 +0.0090+-0.0047. Fresh seeds 20000..34999: T10 +0.0029+-0.0040, T20 +0.0108+-0.0047. Over the blank +0.0018 / +0.0081 at T20 (the first inside its bar)."),
        source='results/dathonlist_oak_slot_s5000.txt',
        notes="§0z310: the §0z304 candidates in the slots of the table's two other negative evaluated rows."),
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
]


# Heaven Sent's proposal (§0z299, its verified oracle text and the engine
# work it needed) was committed in §0z302; the text is quoted in
# `edhmc/saga.py`'s chapter table.
PROPOSED: list[Proposal] = [
    Proposal(
        deck="dathonlist",
        card='Cloud Key',
        cost='{3}',
        identity="",
        type_line='Artifact',
        oracle='As this artifact enters, choose artifact, creature, enchantment, instant, or sorcery.\nSpells you cast of the chosen type cost {1} less to cast.',
        verified="2026-12-05",
        rationale="The owner, 2026-12-05: 'can you look up Cloud Key (choosing enchantment), nesting ground (moving counters from cheap sagas onto more expensive sagas), thought vessel, and elixir of immortality (to prevent decking) and rank them'. Every enchantment {1} cheaper, Herald of the Pantheon's effect on an artifact; the list is short of mana, not cards (§0z300).",
        implement="MODELLED (§0z304): `SagaGame.cost_of` reads the chosen type, `cloud_key_type` ('Enchantment'). Pinned CK.",
        triage="LIVE",
        prepared="tests/test_dathonlist.py, 2026-12-05: CK, NG, EL, TV, each with its mutation exact (§0z304).",
    ),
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
        card='Thought Vessel',
        cost='{2}',
        identity="",
        type_line='Artifact',
        oracle='You have no maximum hand size.\n{T}: Add {C}.',
        verified="2026-12-05",
        rationale="The owner, 2026-12-05: 'can you look up Cloud Key (choosing enchantment), nesting ground (moving counters from cheap sagas onto more expensive sagas), thought vessel, and elixir of immortality (to prevent decking) and rank them'. A mana rock with no maximum hand size: the list discards ~6 cards a game at cleanup under §0z303's rules.",
        implement='MODELLED (§0z304): a {C} rock; no maximum hand size from the generated NO_MAX_HAND_SIZE. Pinned TV.',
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

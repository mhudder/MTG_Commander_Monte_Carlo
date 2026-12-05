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
PROPOSED: list[Proposal] = []


# RAMP CANDIDATES for Mystic Remora's slot (§0z296), catalogued so a
# Change can name them.
CATALOG = (dathonlist_v1, {c.name: c for c in dathonlist_v1.RAMP_CANDIDATES
                           + (dathonlist_v1.HEAVEN_SENT,)})

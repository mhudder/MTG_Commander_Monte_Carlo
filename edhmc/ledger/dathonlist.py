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
]


MEASURED: list[Candidate] = [
    Candidate(
        deck="dathonlist",
        card="Exploration",
        measured="2026-12-03",
        win_rate=(
            "In Mystic Remora's slot, N=15,000 paired: T10 +0.0346+-0.0042, "
            "T20 +0.0413+-0.0063 (seeds 5000..19999); T10 +0.0328+-0.0042, "
            "T20 +0.0364+-0.0064 (seeds 20000..34999). Against the list "
            "WITH Remora, so a swap number, not a row against today's list."
        ),
        signal="win",
        rationale=(
            "THE BACKUP RAMP CARD, at the owner's word, 2026-12-04: 'keep "
            "exploration as a backup though if another slot becomes open.' "
            "Second of four ramp cards for Remora's slot (§0z296), level with "
            "Llanowar Elves on the first block and 0.0071+-0.0064 behind it at "
            "T20 on the fresh one."
        ),
        evidence=("results/dathonlist_ramp.txt, "
                  "results/dathonlist_ramp_seed20000.txt"),
        limits=(
            "Measured beside Remora, not beside Elves: with Elves in the "
            "list the two ramp cards overlap (both buy early mana), so its "
            "next number may be smaller (§0z27). An enchantment: it triggers "
            "Dathon and the enchantresses, modelled."
        ),
        verdict=(
            "First call for the next open slot. Its swap needs its own "
            "head-to-head against the card that leaves, on today's list."
        ),
    ),
]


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
        deck="dathonlist", remove='Verduran Enchantress', add='Heaven Sent',
        measured="2026-12-04",
        result=("REAL SWAP -Verduran Enchantress +Heaven Sent, N=15,000 paired, seeds "
                "5000..19999, the lock and the ranked Witness: win T10 +0.0267+-0.0041, T20 +0.0145+-0.0054. Fresh seeds 20000..34999: T10 +0.0250+-0.0041, T20 +0.0172+-0.0055."),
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


PROPOSED: list[Proposal] = [
    Proposal(
        deck="dathonlist",
        card="Heaven Sent",
        cost="{U}{R}",
        identity="RU",
        type_line="Enchantment — Saga",
        oracle=(
            "(As this Saga enters and after your draw step, add a lore "
            "counter. Sacrifice after III.)\n"
            "I, II — Investigate.\n"
            "III — This Saga deals 1 damage to each opponent. Then if an "
            "opponent has 0 or less life, draw seven cards. Otherwise, exile "
            "this Saga and you may cast it this turn."
        ),
        verified="2026-12-04",
        rationale=(
            "The owner, 2026-12-04: 'Heaven Sent looks like an excellent card "
            "for this deck and worth investigating.' Two mana for a Saga that "
            "recasts itself every third turn: each recast is an enchantment "
            "cast (Dathon, the enchantresses, constellation), two Clues a "
            "cycle, and a point of damage to each opponent."
        ),
        implement=(
            "Engine work, none of it present: (1) Clue tokens -- an artifact "
            "token, '{2}, Sacrifice this artifact: Draw a card', cracked from "
            "spare mana in main phase 2 under the draw guards; (2) chapter "
            "III's 'exile this Saga and you may cast it this turn' -- a recast "
            "from exile in the same main phase, paying {U}{R}, which the lock "
            "(§0z297) cannot hold (the chapter moves its Saga: NO_COPY); "
            "(3) the conditional 'draw seven cards' when an opponent is at 0 "
            "or less -- seven MANDATORY draws in a list that already decks "
            "(§0z294), so its guard matters. Weaver copying III deals the "
            "damage twice and finds the Saga gone."
        ),
        prepared=(
            "tests/test_dathonlist.py, 2026-12-04: HS1 (a Clue, cracked), "
            "HS2 (III exiles, the main phase recasts), HS3 (III kills: seven "
            "cards, sacrificed); two mutations exact (§0z299)."
        ),
    ),
]


# RAMP CANDIDATES for Mystic Remora's slot (§0z296), catalogued so a
# Change can name them.
CATALOG = (dathonlist_v1, {c.name: c for c in dathonlist_v1.RAMP_CANDIDATES
                           + (dathonlist_v1.HEAVEN_SENT,)})

"""house's ledger entries and swap-in catalog.

DATA ONLY. `edhmc/pending.py` gathers these lists from every deck's
module (in `edhmc/registry.py`'s order) and holds the logic and the
checks; `docs/LEDGER_STATES.md` defines the states. ORDER WITHIN A LIST IS
MEANINGFUL: `build_pending` applies CHANGES in this order, and the cache
fingerprint hashes it. Every entry here must name this deck; the package
refuses one that does not (`edhmc/ledger/__init__.py`).

A DRAFT deck (`registry.DRAFT`, §0z325). The owner's five swaps of
2026-12-26 (§0z386) are committed; nothing is staged.
"""

from __future__ import annotations

from edhmc.decks import house_v1
from edhmc.ledger.records import Candidate, Change, Proposal, Simulated


_PACKAGE = (
    "REAL SWAP, all five pairs at once on the final engine, N=5,000 paired, "
    "seeds 210000..214999, python 3.13.18: win T20 0.3790 -> 0.4538, "
    "+0.0748 +-0.0105, dmg +9.32 +-0.69. The prototype said +0.0770 +-0.0132 "
    "(110000+) and +0.0693 +-0.0131 (90000+). "
    "results/combo_fixes_20261226.txt, results/house_candidates_20261226.txt")
_NOTES = ("§0z385, §0z386. Measured as one package of five, not card by card: "
          "the drains share their triggers. The list has no .xlsx: two legs.")
_REMOVAL = ("The pod's permanents are modelled (§0z344) and the row counts what "
            "the spell answers; what it cannot see is a target the pod's "
            "census lacks. The owner chose the cut.")

COMMITTED: list[Change] = [
    Change(
        deck="house", remove="Sword of Hours", add="Nadier's Nightblade",
        staged="2026-12-26",
        rationale="Every Treasure spent and token lost drains the table for 1.",
        evidence=_PACKAGE, notes=_NOTES,
        cut_unmeasured="The Sword is MODEL-BLIND here: nothing in this "
                       "engine equips it. The owner chose the cut."),
    Change(
        deck="house", remove="Academy Manufactor", add="Weftstalker Ardent",
        staged="2026-12-26",
        rationale="1 to each opponent for every Robot and every Treasure.",
        evidence=_PACKAGE, notes=_NOTES),
    Change(
        deck="house", remove="Losheel, Clockwork Scholar",
        add="Marionette Apprentice", staged="2026-12-26",
        rationale="Drains for every artifact and creature that dies, tokens "
                  "too; Servo included.",
        evidence=_PACKAGE, notes=_NOTES,
        cut_unmeasured="Losheel is PARTLY modelled (the damage prevention is "
                       "not). The owner chose the cut."),
    Change(
        deck="house", remove="Anguished Unmaking", add="Impact Tremors",
        staged="2026-12-26",
        rationale="1 to each opponent for every Robot, for two mana.",
        evidence=_PACKAGE, notes=_NOTES, cut_unmeasured=_REMOVAL),
    Change(
        deck="house", remove="Generous Gift", add="Ingenious Artillerist",
        staged="2026-12-26",
        rationale="1 to each opponent for every Treasure and every Robot.",
        evidence=_PACKAGE, notes=_NOTES, cut_unmeasured=_REMOVAL),
    # §0z390: the owner took sixteen of §0z388's eighteen.
    Change(
        deck='house', remove='Wyll, Blade of Frontiers', add='Adeline, Resplendent Cathar',
        staged="2026-12-26",
        rationale='A Human attacking each opponent, every turn.',
        evidence="IN CONTEXT, N=5,000 paired, seeds 700000.., python 3.13: the deck's whole package +0.0108 +-0.0051 (significant) at T10 and +0.0070 +-0.0057 (significant) at T20. results/screen_swaps_20261226.txt.",
        notes="COMMITTED 2026-12-26 BY THE OWNER (\"Yes, swap out all 16 cards\"; "
              "§0z390), in the cut card's own slot. First measured in §0z388"
              ", on the engine before the scan (§0z389)."),
]


MEASURED: list[Candidate] = []


CHANGES: list[Change] = []


WITHDRAWN: list[Change] = []


SIMULATED: list[Simulated] = [
]


PROPOSED: list[Proposal] = [
    # THE CARD SCREEN'S LEADERS, 2026-12-26 (§0z387, §0z388). Oracle text from
    # api.scryfall.com the same day.
    Proposal(
        deck='house', card='Adeline, Resplendent Cathar', cost='{1}{W}{W}',
        identity='W', type_line='Legendary Creature — Human Knight',
        oracle="Vigilance\nAdeline's power is equal to the number of creatures you control.\nWhenever you attack, for each opponent, create a 1/1 white Human creature token that's tapped and attacking that player or a planeswalker they control.",
        verified='2026-12-26',
        rationale="Three attacking 1/1s every combat, each a token for Mirkwood Bats, Impact Tremors and Nadier's Nightblade, and a body as big as the board.",
        implement="DONE 2026-12-26. `HouseGame.base_pt`, `attack_triggers`; `adeline_humans`. Which player each Human hits is the combat split's.",
        triage='LIVE',
        prepared='tests/test_screen_leaders.py',
        rejected="MEASURED 2026-12-26 and PROMOTED: the real swap is a Simulated entry (§0z388). Closed rather than deleted so the verified oracle text stays where it was written.",
    ),
]


CATALOG = (house_v1, {c.name: c for c in house_v1.SCREEN_CANDIDATES})

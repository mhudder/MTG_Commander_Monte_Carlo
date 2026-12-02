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
measured. Empty on purpose.
"""

from __future__ import annotations

from edhmc.decks import dathonlist_v1


COMMITTED: list[Change] = []


MEASURED: list[Candidate] = []


CHANGES: list[Change] = []


WITHDRAWN: list[Change] = []


SIMULATED: list[Simulated] = []


PROPOSED: list[Proposal] = []


CATALOG = (dathonlist_v1, {})

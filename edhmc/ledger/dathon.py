"""dathon's ledger entries and swap-in catalog.

DATA ONLY. `edhmc/pending.py` gathers these lists from every deck's
module (in `edhmc/registry.py`'s order) and holds the logic and the
checks; `docs/LEDGER_STATES.md` defines the states. ORDER WITHIN A LIST IS
MEANINGFUL: `build_pending` applies CHANGES in this order, and the cache
fingerprint hashes it. Every entry here must name this deck; the package
refuses one that does not (`edhmc/ledger/__init__.py`).

A DRAFT deck (`registry.DRAFT`, §0z287): nothing is staged against a list
the owner has not chosen. Empty on purpose.
"""

from __future__ import annotations

from edhmc.decks import dathon_v1


COMMITTED: list[Change] = []


MEASURED: list[Candidate] = []


CHANGES: list[Change] = []


WITHDRAWN: list[Change] = []


SIMULATED: list[Simulated] = []


PROPOSED: list[Proposal] = []


CATALOG = (dathon_v1, {})

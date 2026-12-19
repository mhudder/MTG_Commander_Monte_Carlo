"""ONE registry of the decks this project simulates (§0z32, M6).

`DECKS` maps a deck's short name to a `DeckSpec`: which engine simulates it,
its colour identity, the metric columns its ablation table prints, and the
engine files its cache fingerprint depends on. Everything that used to keep
its own per-deck dict -- `tools/ablation.py`'s SIMS and METRIC_SETS,
`tools/cache_manifest.py`'s PER_DECK, `tools/check_unchanged_decks.py`,
`tools/status.py`, `edhmc/pending.py`'s DECK_IDENTITY, the tests' ENGINES
maps -- reads this instead. Adding a seventh deck is one `DeckSpec` here
plus the things that are GENUINELY per-deck decisions and cannot be derived:
`ablation.py`'s SCRIPTED/PARTLY/KNOWN_BLIND classification (a claim about
the engine), `pending.py`'s candidate catalog, and a `validate.py` A/A case.

The deck MODULE is not named here: `edhmc.decks.discover_current_decks()`
finds the highest-numbered `<name>_v<N>.py`, and this registry is checked
against it at import -- a deck module with no spec, or a spec with no
module, raises. That is the §0q rule (a hand-maintained name set gets a
derivation check in the same file), applied to the registry itself.

Engine modules are imported lazily, on first use of `.sim`, so importing
this module costs nothing and creates no cycle: `pending.py` imports it for
the identities, and the engines never import `pending.py`.
"""
from __future__ import annotations

import importlib
import os
from dataclasses import dataclass


@dataclass(frozen=True)
class DeckSpec:
    name: str
    engine: str                 # module under edhmc/ whose simulate() runs it
    identity: frozenset         # colour identity, for check_proposals()
    metrics: tuple              # the ablation table's metric columns
    extra_files: tuple = ()     # engine files beyond edhmc/<engine>.py

    @property
    def engine_module(self):
        return importlib.import_module(f"edhmc.{self.engine}")

    @property
    def sim(self):
        return self.engine_module.simulate

    @property
    def module(self):
        """The current deck module (`edhmc.decks.<name>_v<N>`)."""
        from edhmc.decks import discover_current_decks
        return discover_current_decks()[self.name]

    def build(self):
        return self.module.build()

    @property
    def fingerprint_files(self) -> list[str]:
        """The per-deck half of the cache fingerprint: the engine file (every
        deck has its own since Stage 0.1 moved Rendmaw out of engine.py,
        which is SHARED), any extra engine files, and the
        deck module. Paths are repo-relative with forward slashes, exactly as
        `cache_manifest.PER_DECK` spelt them, so no fingerprint moved when
        the lists were derived instead of typed."""
        files = [f"edhmc/{self.engine}.py"]     # engine.py itself is SHARED
        files.extend(self.extra_files)
        rel = os.path.relpath(self.module.__file__, os.getcwd())
        files.append(rel.replace(os.sep, "/"))
        return files


DECKS: dict[str, DeckSpec] = {
    "rendmaw": DeckSpec(
        "rendmaw", "rendmaw", frozenset("BG"),
        ("damage", "cards_drawn", "tokens_made", "rendmaw_triggers", "won")),
    "lorehold": DeckSpec(
        "lorehold", "lorehold", frozenset("RW"),
        ("mv_cheated", "damage", "miracles_cast", "total_mv_cast", "won")),
    "karlov": DeckSpec(
        "karlov", "karlov", frozenset("BW"),
        ("damage", "lifegain_triggers", "final_life", "cards_drawn", "won")),
    # artifacts_made is this deck's mv_cheated: the proxy the engine is built
    # around. It is NOT the objective -- follow win rate where they disagree.
    "tivit": DeckSpec(
        "tivit", "tivit", frozenset("BUW"),
        ("damage", "artifacts_made", "tivit_triggers", "votes_cast", "won"),
        extra_files=("edhmc/voting.py",)),
    "shilgengar": DeckSpec(
        "shilgengar", "shilgengar", frozenset("BW"),
        ("damage", "blood_made", "creatures_sacrificed",
         "single_reanimations", "won")),
    "azusa": DeckSpec(
        "azusa", "azusa", frozenset("G"),
        ("damage", "landfall_triggers", "lands_played", "tokens_made", "won")),
    # lifegain_triggers, not life_gained: Trostani on a token copy of Soul of
    # Eternity DOUBLES your life, so the amount is exponential and its mean
    # is a handful of games. The count of events is bounded by the board.
    "trostani": DeckSpec(
        "trostani", "trostani", frozenset("GW"),
        ("damage", "tokens_made", "populates", "lifegain_triggers", "won")),
    # A DRAFT (§0z286): the identity is the default commander's, Narci's;
    # the 99 is green-white, legal under Sigurd and Garnet too.
    "saga": DeckSpec(
        "saga", "saga", frozenset("BGW"),
        ("damage", "chapters_resolved", "final_chapters", "cards_drawn",
         "won"),
        extra_files=("edhmc/sagas.py",)),
    # A DRAFT (§0z287), built slot for slot from saga_v1, whose module is
    # therefore in its fingerprint.
    "dathon": DeckSpec(
        "dathon", "saga", frozenset("GRU"),
        ("damage", "chapters_resolved", "final_chapters", "cards_drawn",
         "won"),
        extra_files=("edhmc/sagas.py", "edhmc/decks/saga_v1.py")),
    # A DRAFT (§0z290): THE OWNER'S Dathon list, draft 5 -- a real deck, not
    # the simulator's draft above. Its own name because a dathon_v2 would
    # shadow dathon_v1, whose Sagas the generators would then stop reading.
    # Its cards are defined in its own module; saga_v1's C/L helpers only.
    "dathonlist": DeckSpec(
        "dathonlist", "saga", frozenset("GRU"),
        ("damage", "chapters_resolved", "final_chapters", "cards_drawn",
         "won"),
        extra_files=("edhmc/sagas.py", "edhmc/decks/saga_v1.py")),
    # §0z325: the dice engine subclasses the Saga engine's game, so both
    # Saga files and the factories' module are in its fingerprint; the
    # fetchland check is dathonlist's function.
    "house": DeckSpec(
        "house", "house", frozenset("BRW"),
        ("damage", "dice_rolled", "robots_made", "treasures_made", "won"),
        extra_files=("edhmc/dice.py", "edhmc/saga.py", "edhmc/sagas.py",
                     "edhmc/decks/saga_v1.py",
                     "edhmc/decks/dathonlist_v1.py")),
}


# SUSPENDED decks are still simulated -- by the tests, by `validate`'s A/A
# control, by anything that asks for one by name -- but no REVIEW reaches
# them: `regen_tables.sh` and `check_unchanged_decks` leave them out unless
# asked, and a suspended deck's moved fingerprint reads SUSPENDED rather than
# SUSPECT, so `check_docs` does not demand a rebuild nobody wants. What that
# makes the checks blind to: a shared-code change that moves a suspended
# deck. Its table goes on describing the commit it was built at, and STATUS
# says so. Unsuspending is deleting the entry; the cache then reads SUSPECT
# if the code moved, and the usual evidence check applies.
SUSPENDED: dict[str, str] = {
    "trostani": ("the owner, 2026-10-08: out of every review and re-measure "
                 "for the near future. Table as rebuilt at bd9e7ae (§0z119)."),
}

# DRAFT decks (§0z286) are simulated, tested, audited and tagged like any
# other -- the generators walk every registered module -- but they are NOT
# AT THE OWNER'S TABLE yet. So they are out of every review (as SUSPENDED
# is), and out of the CENSUS of the pod: `tools.removal_census` reads
# `POD_DECKS`, because the pod's destroy shares, library and answer costs
# are a census of the owner's real decks (§0z87, §0z235), and a draft's list
# in it would move every other deck's pod. What that makes the census blind
# to: nothing at the table. Promoting a draft is deleting its entry, which
# moves every deck's pod and is a rebuild, said out loud.
DRAFT: dict[str, str] = {
    "saga": ("2026-12-01: a draft list for choosing among four Saga "
             "commanders (§0z286). Not the owner's list; no table."),
    "dathon": ("2026-12-01: the Dathon draft, for the same comparison "
               "(§0z287). Not the owner's list; no table."),
    "house": ("2026-12-15: the owner's Mr. House list, draft 1, on the new "
              "dice engine (§0z325). Out of the pod's census until the "
              "owner promotes it."),
    # dathonlist, the owner's Dathon list, was PROMOTED by the owner on
    # 2026-12-08 (§0z313): at the table, in the census, every deck's pod moved.
}

# THE REBUILD FREEZE (the owner, 2026-12-15): "no tables are to be rebuilt
# and no reminders about rebuilding are to be sent until the engine work is
# done. There is no point doing this in the middle of a large code base
# reconstruction." The engine work is docs/ENGINE_REFACTOR.md. While this is
# non-empty a moved, unchecked cache reads FROZEN rather than SUSPECT (so
# `check_docs` does not demand a rebuild), and `ablation.py`,
# `regen_tables.sh` and `rebuild_deck.sh` refuse to build a table. A
# bit-identical refactor stage still records `--verified`: that is evidence,
# not a rebuild. What the freeze makes the checks blind to: a stage that
# MOVED a deck's numbers -- its table describes `built_commit`, not HEAD,
# and the state's text says so. Lifting it is the owner's call, the last
# step of the refactor plan: empty this string, and every frozen cache reads
# SUSPECT again, for the one rebuild the plan ends with.
#
# LIFTED by the owner, 2026-12-19 (the refactor's Stage 4): empty. The
# mechanism stays for a future freeze; its test, tests/test_rebuild_freeze.py,
# was deleted with the freeze (it pinned the freeze ON), so while this is
# empty the FROZEN state and `refuse_if_frozen`'s refusal are untested --
# restore that test from git history (it is in 553563a) with the next freeze.
REBUILD_FREEZE: str = ""

# The override is for the OWNER's explicit ask only, never a session's own
# judgment: setting it is a rebuild the owner said not to run.
FREEZE_OVERRIDE_ENV = "EDHMC_OWNER_LIFTS_FREEZE"


def refuse_if_frozen(what: str) -> None:
    """Exit 3 if rebuilds are frozen. Called by every TABLE BUILDER --
    `python -m tools.ablation`, `regen_tables.sh`, `rebuild_deck.sh` -- and
    by nothing that only measures (`run_ab`, the diagnostics, the tests)."""
    import os
    import sys
    if REBUILD_FREEZE and os.environ.get(FREEZE_OVERRIDE_ENV) != "1":
        print(f"REFUSED: {what} builds a table, and {REBUILD_FREEZE} "
              f"Do not rebuild, and do not remind the owner that a rebuild "
              f"is owed (edhmc/registry.py, REBUILD_FREEZE).", file=sys.stderr)
        sys.exit(3)


# The decks a review covers, in registry order.
ACTIVE: tuple[str, ...] = tuple(d for d in DECKS
                                if d not in SUSPENDED and d not in DRAFT)

# The decks the pod's census reads: every deck at the owner's table.
POD_DECKS: tuple[str, ...] = tuple(d for d in DECKS if d not in DRAFT)


def check_suspended_are_decks() -> None:
    stray = sorted((set(SUSPENDED) | set(DRAFT)) - set(DECKS))
    if stray:
        raise ImportError(f"edhmc/registry.py: SUSPENDED or DRAFT names "
                          f"{stray}, which is not a deck in DECKS -- §0q.")


def check_registry_matches_disk() -> None:
    """Raise if the registry and the deck modules on disk disagree."""
    from edhmc.decks import discover_current_decks
    on_disk = set(discover_current_decks())
    here = set(DECKS)
    if on_disk != here:
        raise ImportError(
            f"edhmc/registry.py disagrees with edhmc/decks/: "
            f"modules with no DeckSpec {sorted(on_disk - here)}, "
            f"specs with no module {sorted(here - on_disk)}. "
            f"Add the DeckSpec (or delete the stale one) -- §0q.")


check_registry_matches_disk()
check_suspended_are_decks()


if __name__ == "__main__":
    # `python -m edhmc.registry --active` prints the decks a review covers, for
    # shell scripts: `regen_tables.sh` reads its default list from here.
    import sys
    if "--refuse-if-frozen" in sys.argv[1:]:
        refuse_if_frozen(sys.argv[-1] if len(sys.argv) > 2 else "this script")
        sys.exit(0)
    print(" ".join(ACTIVE if "--active" in sys.argv[1:] else DECKS))

---
name: session-close
description: Close out a working session on the EDH Monte Carlo repo — regenerate the derived docs, run the drift check, and decide what gets written down where. Use when finishing a piece of work, before the last commit of a session, or when the user says they are wrapping up, handing off, or stopping for the day.
---

# Closing a session

The point of this protocol is that **the next session should not have to
reconstruct anything.** Everything derivable is derived; everything else is
written down once, in the one place that owns it.

## 1. Regenerate the derived docs

They do not update themselves. The one time that was left to memory it produced
a generated file describing ten cache files that a commit had deleted.

```bash
python -m tools.knobs --write           # if you touched any cfg.get
python -m tools.tag_flying --write      # if you added a card to any deck module
                                        # (needs Scryfall; check_docs fails
                                        # until it is run -- §0z29)
python -m tools.keyword_census --write  # likewise (§0z393; the tests check it)
python -m tools.cache_manifest --write  # ONLY if the caches were regenerated
python -m tools.status --write          # always; cheap, fully derived; writes
                                        # STATUS.md, COMMANDS.md, RESULTS.md
```

**IF A REBUILD FREEZE IS SET** (`edhmc/registry.py`'s `REBUILD_FREEZE`
non-empty; empty since 2026-12-19, §0z336): a moved cache reads FROZEN and
is not a to-do. Do not rebuild, and **do not tell the owner a rebuild is
owed** in your summary, commit message, queue or handoff. A bit-identical
change still records `--verified`.

**If `check_docs` reports a SUSPECT cache, do not regenerate the tables.** A
SUSPECT cache means a shared file changed, so the fingerprint moved and nobody
has checked whether the NUMBERS moved. Those are different questions and the
second one is answerable in seconds:

```bash
git worktree add ../edhmc_at <built_commit>      # from docs/ABLATION_CACHES.md
python -m tools.check_unchanged_decks --out=new.json
(cd ../edhmc_at && python -m tools.check_unchanged_decks --out=old.json)
python -m tools.check_unchanged_decks --diff old.json new.json --old-at=<built_commit>
python -m tools.cache_manifest --verified <deck> "what you ran and what it showed"
python -m tools.cache_manifest --write
```

Bit-identical means the cache is still good. **Only a deck whose baseline
actually moved needs its table rebuilt, and only that deck** — a six-deck
regeneration is four hours and the last one moved 0 of 379 rows (§0z23).

`cache_manifest --write` records the STATE, never the built-at stamp — that is
written by `ablation.py` when the numbers are measured, so regenerating the
manifest cannot forge provenance. Run it when caches or their verifications
change.

## 2. Run the checks

```bash
python -m tools.check_docs     # must pass
python -m tests                # must pass; `python -m tests -k <name>` for one module
python -m tests --mutate       # must pass: every mutation set still exact (§0z141)
python -m edhmc.pending        # 100 cards / singleton-legal / commander distinct
python -m tools.validate       # +0.00 on every metric of every engine, if you touched an engine
```

`python -m tests` runs every pinned mechanism test in its own subprocess and
fails if any fails. It was added after a test that pinned The Great Henge
failed for three commits with nobody running it -- a test that is not run
does not exist. If you touched an engine, run it; if you touched a shared
hook, run it twice (§0z28).

`python -m tests --mutate` is the same runner over every module's mutation
mode. It sat in no gate for a month and never passed in that time (§0z141):
ten modules printed no closing tally, and three mutation stand-ins kept a
signature `opponents.chump` had outgrown, so every mutation in them raised.
A mutation stand-in is a copy of a function's signature -- when you change a
shared function's signature, this is the run that finds its copies.

`check_docs` verifies that every `§` cited from code resolves, that every
documented command exists, that each generated doc was actually regenerated,
and that every cache matches its recorded fingerprint. Run `--mutate`
occasionally to confirm the checks still can fail.

If a check fails for a reason you are deliberately accepting, **say so in the
commit message and in the relevant doc.** A known-failing check that nobody
explains becomes a check everybody ignores.

## 3. Decide where each thing you learned goes

This is the part that keeps `CLAUDE.md` small. One rule:

> **A measurement goes in `KNOWN_ISSUES.md` under a new `§`. Only its LESSON is
> promoted to `CLAUDE.md`, and a lesson has no date in it.**

| what you have | where it goes |
|---|---|
| a number, a CI, a before/after | `KNOWN_ISSUES.md`, new `§`, with the harness that produced it |
| a decision about a card swap | the deck's ledger file, `edhmc/ledger/<deck>.py` — `MEASURED`, `SIMULATED`, `CHANGES`, `COMMITTED` or `WITHDRAWN` |
| a rule that will still be true in a month | `CLAUDE.md`, **Standing findings**: the rule, one line of why, its `§`. No date and no number; the evidence stays under the `§` |
| a queued item opened or closed | `docs/QUEUE.md` under its number; a closed one moves verbatim to `docs/HISTORY.md` |
| the session's narrative, "we tried X and it failed because Y" | `docs/HISTORY.md` |
| which tables are current, what is staged, what can be run | **nowhere — it is derived.** `python -m tools.status --write` |
| a doc that is now superseded | `docs/archive/`, with a banner saying what replaced it |

**The docs a session reads whole have byte budgets** (`DOC_BUDGETS` in
`tools/check_docs.py`: `CLAUDE.md`, `docs/ARCHITECTURE.md`, the add-card
skill), and `check_docs` fails past them. `CLAUDE.md` grew back from 500 lines
to 984 the first time this rule was only advice. When one fails, condense:
move the evidence under its `§` (`python -m tools.issue <id>` reads one back)
and keep the rule. Raising a budget is the owner's call, not a way to pass.

**Never write into a doc something the repo already knows.** If you find
yourself typing a noise floor, a row count, a staged-swap list or a script
name into prose, stop: that is `docs/STATUS.md`'s job, and a hand-copy of it
will be wrong within two sessions. Three of the six noise floors `CLAUDE.md`
used to quote had already drifted a digit from the tables they described.

## 4. New section ids are permanent

A new finding takes the next free letter in the `0*` series of
`KNOWN_ISSUES.md`, gets an index row, and is **never renumbered** — 43 places
in the code cite these ids, and `check_docs` verifies every one still lands.
Add the index row in the same edit as the heading; `check_docs` enforces that
the two sets match, in both directions.
The row is a headline and its key number, **at most 250 characters**
(`check_docs` enforces it): the index is read whole, the section is not.

## 5. Commit

All legs of a deck change move in ONE commit: the deck module, the `.xlsx`,
and the ledger (`edhmc/ledger/<deck>.py`). Azusa and dathonlist have no `.xlsx` and move in two legs.

Write the commit message so the next session can tell, without running
anything, **what moved and what was checked.** Say which decks' numbers
changed and which were verified unchanged — "checked, not argued" is the
project's own standard, and `tools/check_unchanged_decks.py` is how it is met.

---
name: parallel-rebuild
description: Rebuild the ablation tables of several EDH Monte Carlo decks at once, one cloud session per deck (a slow deck over several), all at one commit, then merge and close them out. Use when the owner calls a table rebuild (the "batched rebuild"), when several decks' caches are SUSPECT because their baselines moved, or when asked to run decks in parallel.
---

# Rebuilding several decks in parallel

**FROZEN whenever `edhmc/registry.py`'s `REBUILD_FREEZE` is non-empty** (it
was for the engine refactor; empty since the owner lifted it, 2026-12-19,
§0z336): then do not start a rebuild and do not offer one, and
`rebuild_deck.sh` and `regen_tables.sh` refuse with exit 3.

**THIS IS THE PROTOCOL FOR A MULTI-DECK REBUILD** (§0z94). One machine has
four cores and each deck's ablation already uses all four, so running decks
side by side on it gains ~3%. Six SESSIONS are six machines: the wall time
becomes the slowest deck's instead of the sum. `./tools/regen_tables.sh` in
series is still correct, and is the fallback.

The numbers do not depend on which machine produced them -- the harness is
deterministic for one Python and numpy (shilgengar and azusa came back
byte-identical from the §0z60 rebuild) -- so a table from a leg session IS the
table a serial run would have printed. Three things keep that true, and each step below
exists for one of them: **one commit**, **one interpreter**, **no shared file
written by two legs**.

## 0. Before: everything that will be in the tables is committed

The rebuild measures a commit. Engine changes made after it are not in the
tables, so finish them first -- the owner's standing practice is "as many
engine changes as possible, then rebuild".

```bash
python -m tools.validate --full # +0.00 on every metric of every engine; it
                                # exits 1 on any difference. ~20 min: use -j
python -m tests                 # green, except a test that names the stale
                                # caches themselves (test_metrics_and_render C)
python -m tools.check_docs      # green except the SUSPECT caches
python -m edhmc.pending         # legal on every deck
git status                      # clean
git push origin <branch>        # the legs clone from the remote
```

**Which decks:** `python -m edhmc.registry --active`. A deck in the
registry's `SUSPENDED` is not launched unless the owner names it; its cache
reads SUSPENDED, so `check_docs` stays green without it, and step 4's
"every cache CURRENT" means every ACTIVE deck's.

Record `git rev-parse --short HEAD` -- that is THE commit -- and the PINS, the
exact package versions every leg must install:

```bash
python -c 'import numpy, scipy, openpyxl; print(f"numpy=={numpy.__version__} scipy=={scipy.__version__} openpyxl=={openpyxl.__version__}")'
python --version     # the legs' image must report the same
```

## 1. Launch the legs

**A SLOW DECK IS SPLIT OVER SEVERAL LEGS** (§0z376): `rebuild_deck.sh` takes a
fifth argument, `k/n`, and measures that share of the deck's cards. The shares
come from the games each card plays, so they take about as long as each other,
and joined they are the bytes one session would have written. Each leg pays
for the untouched games once (15,000 of them), so more than about four parts
of one deck buy little. `docs/STATUS.md`'s last rebuild gives the hours:
split until every leg is near the fastest whole deck. (Azusa in three was
1 h 41, 1 h 26 and 3 h 50 on 2026-12-29: cut her in five, §0z397.) The split on
2026-12-24: dathonlist 2, azusa 2, the others 1 (9 legs, the most Pro started
at once).

The plan's limits: no number of sessions is documented for Pro; all of them
draw on one 5-hour and one weekly allowance, and the machine itself is not
charged. A leg spends little, since it waits, and it needs no large model: pass
`model` "sonnet". Launch the longest legs first. **Nine legs run at
once; the tenth is refused** (§0z397): create_session says so in a note above an
ordinary-looking result. Archive that session and create the leg again when
another has finished. **Do not run it on the coordinator and end your turn**: the
container sleeps between turns and the run dies without a word.

`mcp__Claude_Code_Remote__create_session`, once per leg, with
`source_url` the repo, `source_revision` the branch, `outcome_branch` the
branch, and this prompt (fill the blanks; <pins> goes in quotes; <part> is
k/n for a split deck, else leave it out):

> Rebuild ONE deck's ablation table for the EDH Monte Carlo repo as one leg
> of a parallel rebuild. Do nothing else: no other edits, no docs, no gates.
> From the repo root start it DETACHED, once (it takes 1 to 3 hours, a tool's
> background limit is 2, and a second start begins again from nothing):
> `setsid nohup bash -c './tools/rebuild_deck.sh <deck> <commit> <branch>
> "<pins>" <part>; echo "EXIT $?"' > /tmp/rebuild.log 2>&1 < /dev/null &`
> then wait in the foreground, 28 minutes a call, until `^EXIT` is in
> /tmp/rebuild.log; do not end your turn before that.
> It installs the pinned packages, checks out <commit>, rebuilds only <deck>,
> commits that leg's own files and pushes them to <branch>, retrying on a
> race with the other legs.
> When it exits, report its last 20 lines of output and its exit code. If it
> fails, report the error and STOP -- do not fix, retry differently, or push
> anything by another route.

The legs need nothing from Scryfall. They DO need the package index: a fresh
container has no numpy, and the first parallel rebuild lost all six legs to
exactly that within a minute (§0z94). The environment's network level must let
pip through (the default package-manager list does).

## 2. Wait without polling hard

Each leg's session ends its turn when the script exits. Check them with
`mcp__Claude_Code_Remote__get_session` (status_bucket) and their pushed
commits with `git fetch && git log origin/<branch>`; schedule a check-in with
`send_later` rather than sleeping. A leg that FAILED is re-run alone -- in a
new session or locally with the same three arguments; the others are
unaffected, because no leg reads another's files.

## 3. Collect

```bash
git pull origin <branch>
git log --format='%s%n%b' <commit>..HEAD | grep -E '^Rebuild|^Interpreter'
```

**Every leg's `Interpreter:` line must match yours.** A leg on another
Python or numpy is re-run, not merged.

**AND "YOURS" CAN BE THE ONE THAT MOVED** (§0z119). The legs' image went
from Python 3.11.15 to 3.13.16 between two rebuilds while an older
coordinator container stayed on 3.11 -- and the two interpreters play about
one game in 15,000 differently (Python 3.12 made float `sum()`
compensated). When every leg agrees and only you differ, do not re-run
seven legs: coordinate on THEIR interpreter, with the same pins --

```bash
uv venv -p /usr/bin/python3.13 /tmp/py313
uv pip install -p /tmp/py313/bin/python "<pins>"
PYTHONPATH=. /tmp/py313/bin/python -m tools.repro_row <deck> "<card>"
```

-- and require IDENTICAL on a row or two before trusting it; then run step
4's gates under that interpreter. A patch-level difference (3.13.12 against
3.13.16) reproduced every row tried.

```bash
python -m tools.cache_manifest --merge-shards   # refuses a shard built on
                                                # any other code; joins a split
                                                # deck's parts, and prints the
                                                # command for its table: run it
python -m tools.cache_manifest --write
python -m tools.return_rank --write   # Eternal Witness's and Regrowth's ranks
                                      # are GENERATED from azusa's and the
                                      # Dathon list's caches (§0z277); a new
                                      # table makes test_return_rank E fail
python -m tools.status --write
```

## 4. Close out as one rebuild

```bash
python -m tools.validate
python -m tests                 # now fully green: the caches cover the decks
python -m tools.check_docs      # now fully green: every ACTIVE cache CURRENT
python -m edhmc.pending
```

Then, as for any rebuild:

* diff each new table against the one it replaced and write down what moved
  beyond its old bar, by deck, in a new `KNOWN_ISSUES.md` section;
* record each cache's provenance prose with
  `python -m tools.cache_manifest --note <deck> "..."`;
* record the WALL time of the slowest leg -- it replaces the serial figure;
* commit, push, and fast-forward `main` only if every gate is green;
* archive the leg sessions (`mcp__Claude_Code_Remote__archive_session`).

## What can go wrong, and the check that catches it

| failure | caught by |
|---|---|
| a leg measured a different commit | `rebuild_deck.sh` checks out <commit>; `--merge-shards` refuses a fingerprint that is not the live one |
| a leg ran a different interpreter | the `Interpreter:` line in its commit, step 3; the pins make it rare |
| a leg's container lacks the packages | `rebuild_deck.sh` installs them and proves the imports BEFORE the old cache is deleted |
| a leg failed silently | `rebuild_deck.sh` prints the end of the ablation log on failure |
| two legs wrote one file | `rebuild_deck.sh` refuses any change outside its deck's own three files; PROVENANCE.json is never written by a leg |
| the return ranking left on the old tables | `test_return_rank` E; it is in no fingerprint, so `check_docs` is blind to it (§0z279, §0z336) |
| a part missing, doubled or from another baseline | `--merge-shards` refuses the deck and writes nothing (§0z376) |
| a shard never merged | `check_docs`: an unmerged `provenance.<deck>.json` fails the cache check |
| a leg pushed a partial table | `regen_tables.sh` only installs a table once the run printed MODEL-EVALUATED, and `rebuild_deck.sh` deletes the old table first and refuses if none was made (§0z370). Still count the rows of each cache against the deck's nonland cards, and read its diff: one that moved nothing did not run |
| shared code had to be fixed while legs ran | merge the shards in a tree at the commit each leg measured, then `--verified` with the whole-output proof over the tables' 15,000 seeds, or rebuild (§0z370) |

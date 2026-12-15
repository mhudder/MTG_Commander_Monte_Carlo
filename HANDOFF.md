# Handoff

Orientation for a human picking this project up — what it is, how it works, and
how not to get burned by it. **It deliberately contains no current numbers.**

Where things live:

| | |
|---|---|
| **what is true right now** | `docs/STATUS.md` — GENERATED. Tables, noise floors, staged swaps, open findings. Regenerate with `python -m tools.status --write`, which also writes `docs/COMMANDS.md`, every runnable command discovered from disk, and `docs/RESULTS.md`, every `results/` file by what cites it. |
| **how it connects** | `docs/ARCHITECTURE.md` — the module map, the contract between `opponents.py` and an engine, and the pitfalls previous sessions hit. Checked by `check_docs`. |
| **the rules** | `CLAUDE.md` — every standing rule in a few lines, with the `§` that holds its evidence. Claude loads it into every session, so it is kept short (`check_docs` enforces a byte budget, as it does for `docs/ARCHITECTURE.md` and the add-card skill). Its longer pre-2026-10-10 form is `docs/archive/CLAUDE_2026-10-10.md`. |
| **what is queued** | `docs/QUEUE.md` — the open work items, under the numbers the issues cite them by. Closed items move to `docs/HISTORY.md`. |
| **a numbered finding** | `KNOWN_ISSUES.md` — `§0a` onward plus the older `1`–`8` series, with an index at the top. The ids are cited from code and are never renumbered; `docs/STATUS.md` prints the current last id. Read one section with `python -m tools.issue 0z36`, or search the index with `--find`. |
| **how we got here** | `docs/HISTORY.md` — every dated session note. **Search it; do not read it.** Several sections are marked VOID or SUPERSEDED, deliberately. |
| **the knobs** | `docs/KNOBS.md` — every one, GENERATED, with defaults and which have never been swept. |
| **adding a card** | `.claude/skills/add-card/SKILL.md` — the procedure, from Scryfall to a committed swap, with the check that catches each mistake. |
| **finishing a session** | `.claude/skills/session-close/SKILL.md` — regenerate the derived docs, check, and decide what is written down where. |

This file used to open with a dated status block. It was three days stale when
it was removed, which is why state now lives in one generated file instead of
being restated in three hand-written ones. That block is in `docs/HISTORY.md`.

## Start here, cold

```bash
pip install -r requirements.txt
python -m tools.status       # what state is the project in?
python -m tools.check_docs   # do the docs still describe the repo?
python -m edhmc.pending      # what is staged, and why
python -m tools.validate     # is any of this trustworthy? must print +0.00
python -m tests              # do the pinned mechanisms still hold?
```

## What this is

A Monte Carlo simulator for testing Commander (EDH) decklist changes: "is
card X better than card Y in this deck?", answered with a number and a
confidence interval. Seven decks, seven simulation engines, one shared opponent
model, one paired A/B statistics harness. Run from the repo root with
Python 3.10+, numpy, scipy (`pip install -r requirements.txt`).

The tree, since the 2026-09-09 reorganisation:

    edhmc/          the simulator (importable package)
    tools/          entry points        -> python -m tools.<name>
    diagnostics/    one-question harnesses
    tests/          mechanism tests
    results/        every table and output; results/caches/ holds the ablation caches
    spreadsheets/   the .xlsx system of record
    docs/           STATUS.md + KNOBS.md (both GENERATED), HISTORY.md, audits,
                    the cache manifest, COMP_RULES.md, and archive/

**Everything runs from the repo root with `-m`.** These scripts import
`edhmc.*`, so running `python tools/ablation.py` directly puts `tools/` on
`sys.path` instead of the root and the import fails.

```bash
python -m edhmc.pending            # what's staged for each deck (--card NAME for why)
python -m tools.validate                 # harness self-check — must print +0.00 everywhere
python -m tools.ablation karlov 6000 20  # rank every card in a deck
python -m tools.audit_cards              # every card's data checked against Scryfall
```

## The seven decks

| commander | archetype | file |
|---|---|---|
| Rendmaw, Creaking Nest | tokens / aggro | `edhmc/decks/rendmaw_v12.py` |
| Lorehold, the Historian | miracle / top-deck | `edhmc/decks/lorehold_v17.py` |
| Karlov of the Ghost Council | lifegain / drain | `edhmc/decks/karlov_v2.py` |
| Tivit, Seller of Secrets | votes / artifacts | `edhmc/decks/tivit_v1.py` |
| Shilgengar, Sire of Famine | Angels / aristocrats | `edhmc/decks/shilgengar_v1.py` |
| Azusa, Lost but Seeking | landfall / ramp / big creatures | `edhmc/decks/azusa_v1.py` (no `.xlsx`: the module is the record) |
| Trostani, Selesnya's Voice | tokens / populate / lifegain | `edhmc/decks/trostani_v1.py` |

Which tables are current, which caches need checking and which deck the owner
has suspended from review are state, so they are in `docs/STATUS.md`. This
table used to carry a "tuning status" column, and it went stale the same way
every hand-written status here has.

Each of the first four decks, Shilgengar and Trostani, is a `.xlsx` in `spreadsheets/`
(the human-readable system of
record for the card list) plus a matching `edhmc/decks/<name>_v<N>.py`
module (the hand-authored, Scryfall-verified costs the simulator actually
reads) plus its own simulation engine — `edhmc/rendmaw.py` (Rendmaw; `edhmc/engine.py` is the shared library),
`edhmc/lorehold.py`, `edhmc/karlov.py`, `edhmc/tivit.py`,
`edhmc/shilgengar.py`, `edhmc/azusa.py`, `edhmc/trostani.py`. Azusa was submitted as a plain table
rather than a spreadsheet, so its module is the only system of record until
someone builds a `.xlsx` for it. Every engine shares `edhmc/opponents.py`
(the three-opponent interaction model) and `edhmc/experiment.py` (the A/B
harness), and plugs into it the same way:
`run_ab(deck, commander, out_card, in_card, sim=<engine>.simulate)`.

**Why seven engines instead of one.** Each commander's payoff is structurally
different enough that a shared turn loop would be mostly `if deck == X`
branches. Rendmaw wins on the board; Lorehold wins by casting free spells off
the top of the library; Karlov by counting lifegain events; Tivit by voting;
Shilgengar by sacrificing creatures for Blood and periodically reanimating
its graveyard; Azusa by playing more lands than one a turn and having that
matter twice — once for the mana, once for every landfall trigger it sets
off; Trostani by copying tokens, each of which gains life equal to its
toughness — and Soul of Eternity's toughness is your life. Each engine is a few hundred lines built on the same primitives (`Card`,
`Permanent`, mana, the greedy casting policy).

## Is any of this trustworthy right now?

Run `python -m tools.validate`. It plays each deck against an exact copy of itself
under the same shuffle seed (common random numbers) and must print `+0.00` on
every metric for every engine. If it doesn't, something is leaking randomness
between the two branches of every A/B test in the project and nothing else
here can be trusted until that's fixed.

Run `python -m tools.audit_cards`. It checks every card's cost, power/toughness,
type line, and flying/indestructible against live Scryfall data. It should
print `0 ERR`. A handful of `WARN`/`NOTE` lines are known, deliberate
simplifications (documented inline where they're raised) — read them once,
don't chase them.

## What "staged" and "committed" mean here

**The states are defined in ONE place: `docs/LEDGER_STATES.md`.** This section
used to enumerate them and it rotted in the predicted shape — it opened "a card
swap goes through three states" and never mentioned `PROPOSED`, which landed
2026-09-16. `check_docs` now fails if that file omits a state the ledger
implements. Read it for the vocabulary; what follows is what is true of the two
ends of it, which is what a newcomer needs first.

**Staged** is recorded in the ledger's `CHANGES` list (each deck's entries are in
`edhmc/ledger/<deck>.py`; `edhmc/pending.py` gathers them and checks them). The deck module
does NOT yet reflect it; `python -m edhmc.pending` is the only trustworthy
statement of what's currently staged. A hand-written summary of it drifted
badly enough to be archived — `docs/archive/DECK_CHANGES.md` — which is why the
ledger is read by a command and never transcribed.

**Committed** is applied to all three legs at once: the deck module, the
`.xlsx`, and the ledger's `COMMITTED` list. A change is not considered done
until all three move together. Azusa, the Dathon list (`dathonlist`) and Mr. House
(`house`) have no `.xlsx`, so each is two legs and its module is the system of record.

**Measured does not become staged by being good.** It becomes staged by a
head-to-head against a specific cut, because everything in `MEASURED` shares
one baseline and a common baseline cannot rank two cards against each other
(`KNOWN_ISSUES.md` §0e).

The live counts are in `docs/STATUS.md`'s ledger table, derived from
`edhmc/pending.py`, and the evidence behind each entry is
`python -m edhmc.pending`. **They are deliberately not restated here.** The
sentence that used to sit in this spot said "as of 2026-09-12 there are five
staged, uncommitted swaps ... seven measured, undecided candidates", and warned
in its own final line that it was "exactly the kind that goes stale". It was:
by the time it was removed the ledger held four staged and thirteen measured,
because the Rendmaw swap had moved to `WITHDRAWN` and two more Azusa batches
had been measured.

A swap can also be **withdrawn** — staged, then unstaged, with the entry kept
rather than deleted, because the entry is where the evidence lives.
`docs/LEDGER_STATES.md` places it among the rest, and `edhmc/pending.py`
documents it.

The general lesson, which this project has paid for more than once: **a
re-verification is only as current as the engine it ran on.** That is why each
staged change carries a dated `reverified` entry.

## The one rule that matters more than any other

**Half of every deck is invisible to this model, and that's fine as long as
you know which half.** Opponents' boards are an abstract number, not real
permanents — so any removal spell, counterspell, or board wipe you play
scores as an inert body, because there's nothing concrete for it to remove.
That's not a bug and it's not a verdict on the card; every ablation table
splits its output into MODEL-EVALUATED (a low score means something) and
MODEL-BLIND (a low score means the model has no eyes there). Read the
MODEL-BLIND table as "not measured," never as a cut list.

The corollary: **win rate is the objective, damage and other proxies are
not.** They disagree more often than you'd expect (a card can raise the mana
you're casting each turn while win rate doesn't move at all). Where they
disagree, the project's own rule is to follow win rate.

## If you're adding another deck

1. Get the `.xlsx` into `spreadsheets/`.
2. Verify costs/P-T/keywords against Scryfall before writing anything —
   `tools/audit_cards.py`'s `fetch()` function shows the pattern. Don't
   hand-tag flying or indestructible from memory; both are
   Scryfall-keyword-generated (`python -m tools.tag_flying --write`) for the
   reason explained in that file's docstring — a partial tag list biases every
   comparison toward whichever cards you happened to remember.
3. Write `edhmc/decks/<name>_v1.py` (the `C()`/`L()` card-list pattern —
   copy an existing deck module) and `edhmc/<name>.py` (the engine — copy
   whichever existing engine is the closest structural match; `karlov.py` is
   the shortest full example).
4. `audit_cards.py` and `tag_flying.py` will find it automatically — see
   `edhmc/decks/__init__.py`, and `edhmc/registry.py` REFUSES TO IMPORT
   until the new deck has a `DeckSpec` there (engine, colour identity, table
   metrics, extra fingerprint files). That one entry feeds `ablation.py`'s
   `SIMS`/`METRIC_SETS`, `cache_manifest.py`'s fingerprints,
   `check_unchanged_decks`, `status.py` and the tests. What is still a
   hand-written decision: `tools/ablation.py`'s `SCRIPTED_BY_DECK`/
   `KNOWN_BLIND`/`PARTLY_MODELLED` classification, a ledger module
   `edhmc/ledger/<name>.py` with its `CATALOG`, and, in `tools/validate.py`, an A/A control block
   and a CRN audit case.
5. `python -m tools.validate` must come back `+0.00` before you trust a single
   number out of the new engine.

## Reading order

- **This file** — orientation and how not to get burned. No current numbers.
- **`docs/ARCHITECTURE.md`** — how the modules connect and where a card's
  behaviour can live. Read before changing code.
- **`docs/STATUS.md`** — what is true right now. GENERATED; read it, never edit
  it. If it disagrees with prose anywhere else, it wins.
- **`CLAUDE.md`** — the standing rules, each in a few lines with its `§`.
  Short, and you can read it in full. It carries no dated state, which is why
  it can be trusted without checking when it was last touched.
- **`docs/QUEUE.md`** — the open queued work.
- **`KNOWN_ISSUES.md`** — numbered findings, `§0a` onward plus the older
  `1`–`8` series, with a status index at the top. The ids are cited from the
  code, so they are never renumbered; `docs/STATUS.md` prints the current last
  id and `check_docs` the cite count. Read the index, then the handful of
  sections it points you at (`python -m tools.issue <id>` prints one); the
  file is thousands of lines and is not meant to be read through.
- **`docs/READING_TABLES.md`** — how to read an ablation table without drawing
  the three conclusions it invites you to draw wrongly. Short, and it has never
  needed updating, which is what a good doc looks like here.
- **`docs/KNOBS.md`** — every simulation knob, GENERATED, with its default.
- **`README.md`** — the landing page: what this is, the techniques in one
  paragraph each, what the model cannot see, and the start-here commands. The
  original methodology writeup, with its superseded September numbers, is
  `docs/archive/README_2026-09.md`.
- **`docs/HISTORY.md`** — the full dated narrative. Every correction, every
  bug, every "the model said X, it was wrong because Y." **Search it, don't
  read it**; several sections are explicitly marked VOID or SUPERSEDED.
- **`docs/archive/`** — superseded docs kept as provenance. Each says so on its
  first line. Nothing checks them against the repo.

## A pattern worth knowing before you trust any card's row

Four of the largest corrections in this project were not a card's TEXT being
wrong. They were a POLICY — a decision about how the deck is piloted — written
down as conservatism and never measured:

| policy | what it actually asserted | worth |
|---|---|---|
| Azusa's `land_step` ran once, before any spell resolved | every land enabler is dead on the turn it lands | 0.074 win rate |
| combat sent the whole swing at one player | going wider than one opponent's life is worthless | 0.063 win rate (azusa) |
| Shilgengar would only sacrifice 1/1 tokens | the commander's own ability does nothing | 0.034 win rate |
| Shilgengar's main phase spent every point of mana | an after-combat ability is never affordable | 0.008 win rate |

None of the four was visible in an ablation table, because in each case the
affected cards produced *plausible* numbers — a bit low, nothing to notice.
The tell is a card whose text says it should be central to the deck and whose
row says it is ordinary. When you see one, suspect the engine before the card,
and check the MECHANISM COUNTERS (`blood_made`, `landfall_triggers`,
`pw_activations`) rather than the win rate: a mechanism that fires zero times
is unmistakable where a win rate 0.03 too low is not. `CLAUDE.md` lists every
policy correction on record, each with its `§`.

## Measuring a piloting decision: fork it where it is made

A policy that fires on a few turns of a few games (a life floor, a reserve,
how many cards to buy) is too dilute to tune from whole-game runs alone. The
method from §0z160 onward measures the decision itself:

1. **Play each seed once on today's policy**, logging every turn the decision
   comes up, with what the pilot could see then (life, the chip damage on the
   table, the hand).
2. **Replay the same seed with the knob changed on that one turn only**
   (`turn_cfg` = (turn, {knob: value}), read through `engine.turn_knob`). The
   two games are identical up to that turn, so the difference is paired.
   Never deep-copy a game to fork it: the engines key state on `id()`, and a
   copy does not reproduce the original. A replay does, exactly.
3. **Check the fork can reproduce itself**: today's policy, replayed through
   the same switch, must match the baseline on every turn. Each diagnostic
   prints whether it did.
4. **Bin by what the pilot can see**, pick the best policy per bin on even
   seeds and report it on odd ones, so the pick does not grade itself.
5. **Confirm the leaders over whole games**, paired, both horizons, and at a
   larger N when the decision is rare.

`diagnostics/run_citadel_allin.py`, `run_necro_policy.py`,
`run_sylvan_policy.py` and `run_lorehold_miracles.py` are the worked
examples. Two things they found are worth knowing before you write the next
one: the knob written as a floor is often not the one that binds (look at
what stopped the decision first), and a policy can be right in one deck and
wrong in another for a reason the numbers explain -- a life floor that reads
the next swing wins in a deck that gains life back and loses in one that
does not.

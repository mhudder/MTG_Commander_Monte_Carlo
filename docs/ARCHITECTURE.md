# Architecture

How the pieces connect, what an engine is (the base class every engine
subclasses), and the structural facts that explain most of the project's
recurring bugs. **Durable by design: no counts, no dates, no
numbers** — those live in `docs/STATUS.md`, which is generated. What this file
claims about the tree is checked by `python -m tools.check_docs`: every
module under `edhmc/` and `tools/` must be named here, so a file cannot be
added without this map saying where it sits.

Read this before changing code: what else a change touches.

---

## The map

```
   tools/                 entry points, always `python -m tools.<name>` from the repo root
   ─ ablation.py          leave-one-out table for one deck; caches to results/caches/
   ─ replay.py            a card standing in for its blank: forks a game at their first difference (§0z377)
   ─ candidates.py        value-over-a-blank for ADDITIONS, batches keyed by name
   ─ validate.py          A/A control + CRN audit; must print +0.00 everywhere
   ─ check_unchanged_decks.py  did a shared-code change move a deck's baseline?
   ─ check_refactor.py    a refactor's proof: every key of every game, every deck (§0z328)
   ─ repro_row.py         recompute ONE cached ablation row, compare to the last bit
                          -- does this interpreter reproduce the tables? (§0z119)
   ─ check_docs.py        do the docs still describe the repo? (runs the generators)
   ─ status.py / knobs.py / cache_manifest.py / tag_flying.py   the four GENERATORS (--write);
                          status.py writes STATUS.md, COMMANDS.md, RESULTS.md
   ─ removal_census.py    the fifth: classifies every answer and wipe in every list
                          from Scryfall into decks/_removal.py (§0z87) and _pod_mana.py
   ─ pod_body_census.py    how a creature card is read, and two averages over the played
                          ones, into decks/_pod_bodies.py (§0z342)
   ─ pod_permanent_census.py   how an artifact, enchantment or planeswalker is read, and two
                          averages, into decks/_pod_permanents.py (§0z344)
   ─ pod_deck_census.py   900 commanders' average decks and what each card's text
                          does, into decks/_pod_decks.py (§0z348)
   ─ pod_combo_census.py  the combos EDHREC lists of those decks' cards, what each
                          tutor finds and which cards win, into
                          decks/_pod_combos.py (§0z374)
   ─ pod_deck_statics.py   its grammar: what a filter names, what a static ability does
                          (§0z360, §0z361)
   ─ pod_deck_tricks.py   the rest of it: pumps, copies, mana, protection (§0z363)
   ─ pod_deck_prices.py   what a card costs its player and asks first (§0z396)
   ─ pod_deck_fixes.py   the cards no rule fits, one by one (§0z396)
   ─ pod_deck_combats.py   its extra combats (§0z365)
   ─ pod_deck_razing.py   lands it destroys, permanents it makes you sacrifice (§0z366)
   ─ pod_deck_poison.py   infect, toxic, poison counters (§0z367)
   ─ pod_deck_gifts.py   what a removal spell gives its victim (§0z368)
   ─ keyword_census.py    the keywords each card prints, into decks/_keywords.py (§0z393)
   ─ return_rank.py       decks/_return_rank.py from a cache (§0z277)
   ─ audit_cards.py       every card against Scryfall
   ─ card_db.py           every legal card, offline: text, price, popularity (§0z389)
   ─ card_facts.py        published combos and official rulings beside it (§0z392)
   ─ check_games.py       whole games, stopped at states no legal game has (§0z389)
   ─ screen.py            hundreds of new cards a deck, their text read by machine
                          (screen_read.py, screen_counts.py) and played (screen_play.py, screen_mana.py)
   ─ tune.py              every card's casting priority moved in every game
   ─ card_known.py        is a card already in a list, catalog, batch, ledger or engine?
   ─ triage.py            can the engine SEE a card (tier 0), does its counter fire
                          (tier 2, --smoke)? A blind card must play IDENTICALLY to a
                          matched blank under CRN (§0z66)
   ─ deferrals.py         where a main phase holds a spell back (§0z165)
   ─ card_notes.py        what the engines do with each card: the notes a table prints.
                          Data, in no fingerprint (§0z376)
   ─ text_check.py        every line of every card: played WHERE, or why not; a
                          missing one stops the tables (§0z400)
   ─ job_report.py        how often each line ran in the games its card was in
   ─ tutor_policy.py      an older one-purpose tool
   ─ regen_tables.sh      every deck's table at the common N, in series
   ─ rebuild_deck.sh      ONE deck's table, one leg of a parallel rebuild
                          (.claude/skills/parallel-rebuild, §0z94)
   ─ issue.py             one KNOWN_ISSUES section by id, or --find over the index
   ─ where.py             one def's lines or source, a module's outline, or every
                          def naming a card -- from the syntax tree, per call
   ─ _generated.py        git ref, provenance mask, implements_mutate (tests, STATUS.md)
   ─ _threat_notes.py     GENERATED (run_threat_sweep list --write): §0z194's row notes

   diagnostics/           one-question harnesses: diag_* measure a MECHANISM, run_* measure a CHANGE
   tests/                 tests that pin a claimed mechanism; `python -m tests` runs them all

            │ every one of these asks the registry which engine and files a deck has
            ▼
   edhmc/registry.py      ONE DeckSpec per deck: engine, colour identity, table metrics,
                          fingerprint files. Checked against decks/ at import (§0z32).
            │ and builds a deck through
            ▼
   edhmc/pending.py       the LEDGER's logic and the deck builder
                          build_pending(deck) = decks.<module>.build() + the staged CHANGES
                          its states are docs/LEDGER_STATES.md
                          plus the checks that keep those lists honest (check_proposals, …)
   edhmc/ledger/          the ledger's DATA, gathered by pending.py: records.py (Change,
                          Candidate, Simulated, Proposal) and one module per deck --
                          rendmaw.py, lorehold.py, karlov.py, tivit.py, shilgengar.py,
                          azusa.py, trostani.py, saga.py, dathon.py,
                          dathonlist.py, house.py -- holding that deck's six lists and its
                          swap-in CATALOG. An entry filed under the wrong deck refuses
                          to import
            │
            ▼
   edhmc/experiment.py    the paired A/B harness: run_ab, analyse, report, DEFAULT_CFG,
                          POD_V1/V2/V3, repl_priority (the blank's priority — one place, on purpose)
            │  sim=<engine>.simulate(deck, commander, cfg, seed) -> dict of metrics
            ▼
   ┌──────────────────────────────── the engines ────────────────────────────────────┐
   │ engine.py    the SHARED primitives and BaseGame; rendmaw.py is Rendmaw's engine     │
   │ lorehold.py  miracles / top-of-library      karlov.py   lifegain triggers / drain    │
   │ tivit.py     votes / artifact tokens (+ voting.py)   shilgengar.py  Blood / reanimate │
   │ azusa.py     landfall / extra land drops / animated lands                            │
   │ trostani.py  tokens / populate / Trostani's lifegain off what enters                │
   │ saga.py      Sagas, four commanders, two DRAFT lists; CR 714's rules are sagas.py   │
   │ house.py     dice: Mr. House (DRAFT), a SagaGame subclass; CR 706 is dice.py        │
   │ deck_template.py  a NEW deck's engine is copied from here: a SagaGame subclass whose │
   │              stubs defer to it, tested to play as it does (Stage 3.3)               │
   └───────────────────────────────────────────────────────────────────────────────────┘
            │ each owns a <Name>Game(BaseGame): the base runs the turn, combat, mana and
            │   the game loop, and the engine fills their hooks ("The base class" below)
            │ and imports engine.py's shared functions: Card, Permanent, Board, ManaUnits,
            │   can_pay, spend, play_land, run_etb, choose_mode, engine_cfg, CRNStreams,
            │   crn_random/crn_randrange/crn_shuffle, make_rng, seal_rng
            ▼
   edhmc/keywords.py      every keyword of YOUR cards, once for all engines, off
                          decks/_keywords.py (§0z393); actions.py: investigate,
                          explore ...; effects.py: a token, a life, a draw, in
                          the engine's own way
   edhmc/attach.py        your Equipment, Auras and blinks, once for all (§0z400)
   edhmc/staples.py       cards two of your decks play, once (§0z402); a line
                          still apart has its reason in tools/text_apart.json
   edhmc/pod_decks.py     each opponent's real deck: library, hand, graveyard, what it
                          casts and what its cards' text does (§0z348-§0z350); called
                          by opponents.py a step at a time
   edhmc/pod_colours.py   what each of its mana can pay for (§0z354), and
                          protection on both sides (§0z355)
   edhmc/pod_events.py    "whenever": told of a cast, draw, land or creature by
                          the code that makes it, it triggers each time (§0z357),
                          and hears only what its text names (§0z361)
   edhmc/pod_statics.py   what its cards do just by being there: lords, cheaper
                          spells, extra lands, haste from Equipment (§0z360),
                          sizes that count, doubled damage (§0z363)
   edhmc/pod_tricks.py    its cards that work for a moment: rituals, free spells,
                          protection spells, pumps, outlets, extra turns (§0z363)
   edhmc/pod_prices.py    what its cards cost their own player and ask first:
                          life, sacrifices, conditions, X, cascade (§0z396)
   edhmc/pod_copies.py    clones, token copies, blinks, mass reanimation (§0z363)
   edhmc/pod_combats.py   its extra combat phases (§0z365)
   edhmc/pod_razing.py    lands destroyed, permanents sacrificed (§0z366)
   edhmc/pod_poison.py    infect, toxic, ten counters (§0z367)
   edhmc/pod_gifts.py     what its cards give their victim; channel lands (§0z368)
   edhmc/pod_wins.py      how it wins: combos, finishers, "you win the game", and
                          who stops it (§0z374); no kill turn is rolled
   edhmc/pod_yokes.py     your cards that change what a player may do: Lignify,
                          Hall of Gemstone, Angelic Arbiter, stun counters (§0z382)
   edhmc/timesifter.py    turns out of order: Timesifter's, and an extra turn of
                          yours made on an opponent's turn (§0z364)
   edhmc/pod_theft.py     what it takes control of, and how it comes back (§0z356)
   edhmc/pod_kills.py     a combat kill as that opponent's attack, with its own
                          creatures (§0z346); called from its combat step
   edhmc/stack.py         spells answering spells (§0z345): every counterspell,
                          yours and the pod's, goes through `resolves`
   edhmc/pod_permanents.py   the pod's artifacts, enchantments and planeswalkers (§0z344):
                          called by opponents.py a step at a time, reads it back
   edhmc/opponents.py     the shared pod: make_pod (every opponent roll PRE-ROLLED into a grid
                          so it cannot break CRN), removal / wipes / counterspells, threat and
                          targeting, blocking, combat_damage (one attack split across defenders),
                          incidental damage, your own wipes
                          — imports engine.py LAZILY (engine imports it first); talks to an
                          engine only through BaseGame's contract: its state and declared hooks

   edhmc/decks/           one module per commander, "<name>_v<N>.py", built by C()/L() factories.
                          discover_current_decks() picks the highest N per name — an old version
                          stays importable and is shadowed, never deleted.
   edhmc/decks/_evasion.py  GENERATED by tools.tag_flying from Scryfall keywords: FLYING,
                          INDESTRUCTIBLE, and the land/creature SUBTYPE sets (FOREST, HUMAN, …)
   edhmc/decks/_removal.py  GENERATED by tools.removal_census: every answer, wipe and counterspell
                          in our lists and the clause that says what it does (§0z87).
                          Both files are in every cache fingerprint and carry a SCANNED set
                          that check_docs compares with the current lists
   edhmc/decks/_pod_mana.py GENERATED likewise: your cards that hand an opponent mana (§0z235)
   edhmc/decks/_pod_bodies.py, _pod_permanents.py  GENERATED: four averages over played cards
                          (§0z342, §0z344); not our lists, so a deck change does not stale
                          them. The opponents' cards themselves are decks/_pod_decks.py
   edhmc/decks/_return_rank.py GENERATED likewise: azusa's rows, for returns (§0z277)
   edhmc/decks/_legality.py GENERATED by audit_cards: format legality (§0z283)

   results/               every table and harness output; results/caches/ holds the ablation
                          caches and PROVENANCE.json (built-at fingerprints, stamped by ablation.py)
   spreadsheets/          the .xlsx system of record for the decks that have one
   docs/                  STATUS / KNOBS / ABLATION_CACHES (generated), HISTORY, this file,
                          the oracle audits, the comprehensive rules, archive/
```

## One measurement, end to end

1. `build_pending("karlov")` builds the module's list and applies that deck's
   entries in `pending.CHANGES`, in order, then validates 99 cards, singleton,
   commander distinct.
2. `experiment.run_ab` (or `ablation.columns`, or `candidates.add_value`)
   makes deck B by swapping one slot IN PLACE — `_swap_many` keeps the library
   position, which is what lets common random numbers cancel the other cards.
3. For each seed, both decks go through the same `simulate`: `make_rng(seed)`
   shuffles and mulligans, `seal_rng` forbids any later use of that RNG, and
   every mid-game roll goes through `CRNStreams` (one addressed stream per
   named effect). The three opponents' decks are
   shuffled, and their rolls made, in `make_pod` from a separate stream
   seeded identically for both branches.
4. `engine.run_game` plays the game; `BaseGame.take_turn` runs the phases
   in one order (combat inside it is `BaseGame.combat`, every cost is paid
   by `BaseGame.pay`), each engine filling them through hooks and declaring
   where a decided game stops (`TURN_GATES`, §0z328); at the end of your turn
   `opponents.pod_phase` runs, ONCE for every engine (§0z30): each opponent
   takes its turn whole, in seat order (§0z179) -- upkeep, main 1
   (pieces, kill, removal), combat (its bodies, §0z204), main 2, end.
   `tests/test_mulligan_and_pod_order.py` fails if an engine calls the
   parts itself.
5. `simulate` returns the metrics dict; `analyse` bootstraps the paired
   difference per metric. `won` is the objective; everything else is a proxy.

## The base class: what an engine is

**`engine.BaseGame` is the contract** between an engine and everything
shared -- `opponents.py`, `engine.py`'s functions, `sagas.py`, `dice.py`.
It is written in the class, beside the code that reads it, not here:

    python -m tools.where --show BaseGame --in engine

Its docstring says what an engine must write, what the base runs, the state
shared code reads off a game, the pod's turn count (`opponents.pod_turn`, §0z86),
and the rules every site goes through. Each optional hook is declared on the
class, None, with its contract on its line. In outline:

- **An engine must write** `__init__` (its state and its `Metrics`),
  `turn_main1` / `turn_main2` (a main phase is the deck's own), and in its
  module `simulate` as one `return run_game(...)` plus one-line
  `take_turn` / `combat` shims. That is all: `HouseGame(SagaGame)` is a
  deck written as hooks on another engine's turn.
- **The base runs** the turn (CR 500-514: a hook per phase, `TURN_GATES`
  where a decided game stops, `TURN_STATE`, `EOT_STATE`), combat (CR
  506-511: a hook per step; the held-answer window, the hold-back, the tap,
  lifelink and the lethal stamp are defaults, so an engine that writes
  nothing gets them), mana (`available_mana` / `pay_from` / `pay` /
  `can_afford`: an engine adds sources by overriding the first two, and
  `land_mana_live` / `extra_mana` reach inside the shared pool), the
  casting pieces (`commander_cost`, `commander_countered`,
  `spell_countered`, the wipe gate `own_wipe_castable`), the selection
  inputs (`want_tier`, `lands_wanted`, `land_rank`, §0z139), and the game
  (`run_game`, `finish`, `opening_hand`).
- **Shared code calls a few methods directly**: `power_of` and
  `toughness_of` (every engine), `play_card_trigger`, and `make_tokens`,
  `lose_life`, `resolve_chapter`, `sacrifice`, which raise until an engine
  that reaches them defines them.
- **Shared code asks the optional hooks** with `getattr(g, name, None)`:
  the pod's turn (`pod_upkeep`, `pod_main`, ...), its events reported to you
  (`on_pod_cast`, `on_opponent_lost_life`, ...), your permanents as removal
  and combat touch them (`on_creature_death`, `exiled_instead_of_dying`,
  `before_wipe`, ...), what they can do (`*_granted`, `counts_as_creature`),
  and paying (`response_pay`: without it, no responses, silently).
- **The rules a site goes through** are functions, not hooks, each the one
  place its rule lives: `opponents.countered` for every cast,
  `damage_you` for damage to you, `opponents.life_loss` / `lost_life` for an
  opponent's life, `simultaneous` / `watching` for one removal event,
  `leave_undying` for a permanent that is exiled, bounced or tucked (not a
  death, §0z340), `life_check` / `one_event` for your own 0 life (the write
  to `your_life` asks it on your turn, §0z340), `pay_life` for life you PAY
  (119.4: it raises on life you do not have, §0z340),
  `drew_from_empty` / `draw_is_safe` for a draw, `crn_*` for a mid-game
  roll. A site that writes `your_life -=` or `o.life -=` itself is a rule
  with a hole in it (§0z4's shape).

**What keeps it.** `tests/test_shared_turn.py`: no engine writes its own
turn, combat or game loop, and none reaches `main_phase` or `combat` from
outside the phase hooks (one named exemption, for Stage 3.4).
`tests/test_hook_protocol.py`: every hook-shaped method is declared, every
declared hook is read, with `getattr`, and carries its contract line.
`tools/check_refactor.py`: a refactor changed no key of any game. **What
is still each engine's**: its main phase (the owner skipped a shared
casting loop, §0z328), what its cards do (`resolve`, ETBs, triggers), its
state. **Adding a deck**: copy `edhmc/deck_template.py`, whose docstring
is the procedure (the list, a `DeckSpec` (below), the ledger, the
classification, `validate.py`'s cases); `tests/test_engine_template.py`
proves the template plays as the Saga engine does, and that shared code
calls only what `BaseGame` declares.

**A rule that lives in a method drifts; a rule that lives in a function or
the base does not** (§0u, §0z30, §0z32). The mulligan
(`engine.london_mulligan`), the pod order (`opponents.pod_phase`), which card
a pilot wants next (`engine.want_order`, §0z139) and the turn itself were
copies that disagreed. Lorehold's miracle orders and trostani's tutors
predate the want order and keep their own rules.

The per-game metrics dict is an `engine.Metrics` (§0z31): it reads 0 for a
name nothing has written, and a key is in the output only once written.

## Two more structural facts

**Behaviour attaches BY NAME at least as often as by `script=`.** A card
with no `script` can still be fully implemented, dispatched by `g.has("…")`
or `card.name == "…"` inside an engine, `opponents.py`
(`GRANTS_INDESTRUCTIBLE`, `WIPE_*`), or `engine.py`'s own tables
(`DEVOTION_CONDITIONAL_CREATURES`, `PAIN_ON_COLOURED_TAP`, …). Before calling
a card unimplemented, **grep every engine for its name** (§0z25). And every
such name set is a claim that rots, so each carries a coverage check —
`check_scripted_coverage`, `check_wipe_coverage`, `check_land_enabler_coverage`,
`check_planeswalker_coverage`, `check_dynamic_pt_coverage`,
`check_dynamic_cost_coverage`, `check_alt_cost_coverage`, `check_proposals` —
and a new one needs its check in the same change (§0q).

**A deck is registered ONCE, in `edhmc/registry.py`** (§0z32). `DECKS[name]` is a
`DeckSpec` — engine, colour identity, the table's metric columns, extra
fingerprint files — and it is checked against `decks/` discovery at import,
so a module without a spec or a spec without a module refuses to import.
`ablation.py`'s `SIMS`/`METRIC_SETS`, `cache_manifest.py`'s `PER_DECK`,
`check_unchanged_decks.py`, `status.py`, `pending.py`'s `DECK_IDENTITY` and
the tests all derive from it. What is still hand-written per deck, because
it is a decision and not a fact: `ablation.py`'s classification sets,
each `edhmc/ledger/<deck>.py`'s `CATALOG`, and `validate.py`'s CRN audit case — and
`validate.py` now refuses to run with a deck missing from that list.
`HANDOFF.md` carries the checklist. A `DRAFT` deck (§0z286) is registered
and simulated, but out of every review and of the pod's census
(`POD_DECKS`), which stands for the owner's table.

## Where a card's behaviour can live

**Adding a card is a procedure:** `.claude/skills/add-card/SKILL.md`. A
card's rule lives in one of these places, and when a card "does nothing" in
a table, look in this order:

1. `decks/<deck>.py` -- is it in the list at all? (`build_pending` applies
   staged swaps; the module's list is not the measured list.)
2. `tools/ablation.py` -- `SCRIPTED`, `PARTLY_MODELLED` or `KNOWN_BLIND`?
   The category is a claim; the table prints the row under it.
3. **the engine's own code**: `script=` dispatch (`resolve`, `run_etb`,
   `upkeep`, `activations`), or BY NAME anywhere (fact below).
4. **a base hook the engine overrides**, when the rule belongs to a step
   of the turn: `turn_upkeep`, `turn_end`, `after_untap`; in combat
   `combat_begins`, `declare_attackers`, `end_of_combat`; a mana source in
   `available_mana` / `pay_from`, or `extra_mana` for one on a permanent.
5. **an optional hook the pod asks** (`BaseGame`'s declarations), when the
   rule answers the pod: a death, a target, a wipe, a pod spell, a keyword
   granted.
6. `engine.py`'s shared tables (`DEVOTION_CONDITIONAL_CREATURES`,
   `PAIN_ON_COLOURED_TAP`, …), then `opponents.py` (`GRANTS_INDESTRUCTIBLE`,
   `WIPE_*`, `PROTECTION`).
7. the mechanism counter in `g.m` -- a counter at zero is unmistakable where
   a low win rate is not. **Check `cards_drawn` against the sum of every draw
   counter**: a draw credited to the wrong counter looks like a correct
   implementation from the counter it was supposed to hit.

## Pitfalls, written down by the sessions that hit them

The traps specific to the code; the general ones are in `CLAUDE.md`.

- **`check_unchanged_decks` compares BASELINES.** A card that is not in the
  built list is invisible to it, so it can certify a cache while a candidate's
  implementation is broken. The card's own test answers that.
- **A draw off an empty library is a LOSS (§0z42), and whether a draw is a
  choice is the CARD's to say.** Every draw goes through `BaseGame.draw`,
  karlov's Archive override or lorehold's `draw_card`, and each calls
  `engine.drew_from_empty` -- except a draw ABUNDANCE replaces (azusa's
  override), which is not a draw and so cannot lose (its ruling). A new draw that the card text makes optional (a
  "may", an activation, a mode, a spell the pilot need not cast) must ask
  `engine.draw_is_safe` first -- or the pilot decks itself in the games it
  is winning, which is what the rule alone did to azusa and lorehold. A
  mandatory draw must NOT ask. Popping the library without drawing (exile,
  mill, reveal, "put it into your hand") is not a draw and does not lose.
- **Each of your turns ends in `engine.cleanup_step`** (discard to seven,
  §0z171), from `BaseGame.turn_cleanup`: an override must call it.
- **A mana unit that is POPPED rather than passed to `spend` is never
  tapped.** Rendmaw's Treasures (§0z64) are units whose owner, a
  `TreasureMana`, sacrifices the token when `spend` taps it; Skullclamp's
  loop popped its units, and a used Treasure stayed out until
  `tap_treasures`. A loop that pops units must tap their owners itself.
- **`chump`'s items carry a KEY now** (`(power, cost, key)`), and its optional
  `blocked` list collects the keys it blocked -- that is how
  `damage_through(..., unblocked=[])` reports which attackers got through,
  for commander damage (§0z65). A replacement `chump` (a mutation, a
  diagnostic) must keep both, or commander damage reads a different block
  than the damage total did.
- **A main-phase option carries no payment** (§0z149; azusa since
  §0z147). `choose_mode_cost` finds the card affordable and
  `engine.lazy_pay_of` builds the payment of the one picked, from the pool
  it was found affordable in -- so nothing may change that pool between the
  option loop and the cast. A reserve that read `len(payment)` reads
  `sum(cost.values())`, the same number.
- **`engine_cfg` copies the cfg** because engines `setdefault` their own
  knobs into it; construct games on a fresh `dict(DEFAULT_CFG, …)` and never
  share one dict across engines.
- **A land's rules come from its text, not its `L()` fields** (§0z115).
  `tools/tag_flying.py` classifies every land's Scryfall text into
  `_evasion.LAND_RULES` / `LAND_TYPES` (and raises on an enters-tapped clause
  it cannot read); `engine.land_enters_tapped`, `enter_land`,
  `after_land_enters`, `land_colours` and the pain tables read them. A land
  played anywhere other than `play_land` -- Bolas's Citadel, Verge Rangers --
  must go through `enter_land` and `after_land_enters`, or it skips its own
  rule. The `L(tapped=...)` field is now only the fallback with
  `land_etb_rules` off.
- **`can_pay` returns a `Payment`**, a list carrying the cost it pays, so
  `spend` can charge a painland for the pip it paid, and what a Signet put
  where (`made`, §0z403). An engine that hands `spend` its real half takes it
  with `pay.keep(want)`, never a slice, and charges the whole once
  (`charge_coloured_pain`). A pool is asked about a
  SPELL through `for_card(units, card)`: a Cavern's colours are for some.
- **A protection spell answers an EVENT, not a name** (§0z118).
  `opponents.try_protect(g, roll, event, victim)` reads `PROTECTION`: each
  card says which of "spot", "ae", "wipe" it answers and whether it blanks
  the event or grants indestructible for it (`event_indestructible`, read by
  `is_hardy`). A card added to an engine's `protection_cards` with no
  `PROTECTION` row answers nothing. Mother of Runes is not a shroud source
  but a {T} protection (`TAP_PROTECT`): `mother_protects` in `spot_removal`
  or `mother_attack` in an engine's combat, per `mother_use`, and the
  engines that run her keep her home with `holds_back`.
- **Your sweeper destroys what ITS text says** (§0z118). `resolve_own_wipe`
  and the wipe gate's "cost" both read `own_wipe_victims`, so a sweeper with a scope (`OWN_WIPE_SCOPE`) is
  priced as it resolves. A wrath that is an overload (`OVERLOAD_WIPES`, Damn)
  is cast at `wipe_mode_cost` in every main phase; any other cast path that
  can put one on the stack must ask `overload_only` first.
- **In rendmaw, a token's flying is the SUBTYPE's unless the maker says
  otherwise** (§0z125): `make_tokens` reads `FLYING_TOKENS` by subtype, and
  The Swarmweaver's Insects fly where Grist's do not, so it passes
  `flying=True`. A token that enters TAPPED AND ATTACKING (Ballistic
  Boulder, a myriad copy) is appended to `combat`'s `attackers` in
  `enters_attacking`, after the attack triggers -- it was never declared,
  so it triggers no "whenever ... attacks" of its own. And a card cast from
  the GRAVEYARD (Wickerfolk Indomitable) is a `main_phase` option tagged
  `"graveyard"`, whose additional costs are paid in
  `wickerfolk_additional_costs` instead of `g.hand.remove`.
- **A cast trigger fires on a COUNTERED spell** (§0z151): each engine's
  countered branch calls its cast triggers. A new "whenever you cast" goes
  where that branch reaches it, never only in `resolve`.
- **A Pathway enters as ONE face** (§0z151): `enter_land` asks
  `modal_land_face`; a land put in play another way must call it too.
- **In lorehold, a nonland permanent enters through `enters_battlefield`**
  (2026-10-09) -- a resolved permanent spell and a reanimated card (Profound
  Journey) alike, so its "when this enters" abilities fire either way. A new
  ETB goes there, and a new way onto the battlefield calls it; writing the
  ETB inline in `resolve_spell` again makes reanimation skip it (§0u).
  A card's OWN cost reduction is `self_reduction`, read by both `reduce_cost`
  and `miracle_reduction`, because a reduction applies to the miracle {2}
  too (601.2f).

# The engine refactor: one turn, one combat, one cast loop

**DONE 2026-12-19** (§0z336). What follows is the plan as it was carried
out, its rules (still the rules for a change to the shared turn) and its
log.

**Queue item 59. The owner, 2026-12-15**: "Since we're now up to many decks
at this point, it makes more sense to centralize everything for future
expansion." The plan below was proposed and accepted that day, and its
evidence is §0z328. **This file is the plan AND the progress log**: a session
that continues the work reads it top to bottom, picks up the first open box,
and appends to the log at the bottom when it stops.

## The rebuild freeze

**LIFTED by the owner, 2026-12-19 (Stage 4).** What it was: **no table is
rebuilt, and no session reminds the owner that a rebuild is owed, until
this plan is done** (the owner: "There is no point doing this in
the middle of a large code base reconstruction"). It is enforced, not just
written down: `edhmc/registry.py`'s `REBUILD_FREEZE` makes a moved,
unchecked cache read **FROZEN** (not SUSPECT, so `check_docs` passes it),
and `python -m tools.ablation`, `tools/regen_tables.sh` and
`tools/rebuild_deck.sh` refuse with exit 3 (`tests/test_rebuild_freeze.py`).
A queue item or skill that says "then rebuild" waits. Measuring is not
rebuilding: `run_ab`, the diagnostics and `check_refactor` are fine.

Lifting the freeze is the owner's call and the plan's last step (Stage 4).

## Why: the evidence (§0z328)

Every engine writes its own turn. The phases are the same nine times, each
with deck hooks spliced in by hand, and the copies drift:

- **§0z301**: the Saga engine was written after §0z182's late land drop and
  never took it: **+0.0217 win rate at T20**, an engine gap.
- **§0z184**: the turn of every engine, read against CR 500-514 by hand,
  found tivit never tapped its attackers, "until end of turn" outlasting
  the cleanup step, and end-step hooks skipped.
- **Trostani still lacks three shared rules**: the hold-back (§0z186), the
  held-answer window at the beginning of combat (§0z221), the late land drop
  (§0z182). Nothing records that as a decision.
- **Two "until end of turn" mechanisms**: `engine.EOT_EFFECTS` (a shared
  tuple naming azusa's and rendmaw's attributes) and saga's `end_turn()`.
- **`engine.py` was 72% Rendmaw's engine** (Stage 0.1 moved it out), and it
  is in every deck's fingerprint, so a Rendmaw edit made every cache SUSPECT.
- The **pod protocol** was 46 optional hooks read by `getattr`/`hasattr`,
  documented only in a table in `docs/ARCHITECTURE.md`; a misspelt hook
  never fires, silently.

What is copied, per engine, at the start (lines, summed over engines):
`main_phase` 8 engines / 936, `take_turn` 9 / 670, `combat` 9 / 648,
`resolve` 7 / 535, `upkeep` 7 / 368, `available_mana`/`pay*` ~550,
`simulate` 9 / 127. The precedent that works is `HouseGame(SagaGame)`:
52 KB that overrides hooks on another engine's turn, against 110-300 KB for
an engine that writes its own.

## The rules for every stage

1. **A stage is a refactor until every output key says otherwise.** Prove it
   with `tools/check_refactor.py`: every registered deck (drafts and
   suspended included), the staged list and the module's list, 1,000 games,
   T20 with the T10 snapshot, every key of every game hashed:

   ```bash
   git worktree add ../edhmc_base_<short> <ref>     # a NEW directory (§0z137)
   (cd ../edhmc_base_<short> && PYTHONPATH=. python $OLDPWD/tools/check_refactor.py \
       --out=$OLDPWD/old.json)
   python -m tools.check_refactor --out=new.json
   python -m tools.check_refactor --diff old.json new.json --old-at=<ref>
   ```

   `ALL IDENTICAL` is the pass. `check_unchanged_decks` is not enough here:
   it averages eight metrics over the active decks only.
2. **A shared rule an engine gains on the way is a behaviour change**, and
   goes behind a knob whose OLD value reproduces the old code
   (`check_refactor --cfg=knob=False` against the old tree: ALL IDENTICAL).
   The new value is measured with `diagnostics/run_knob_ab.py` at N=15,000,
   written up under its own `§`, and **flipped only by the owner**.
3. **Every commit**: `check_refactor` ALL IDENTICAL, and every test module
   that names the ported engine passes, plain and `--mutate`. **Before every
   push**: `python -m tools.validate` prints `+0.00` everywhere, and the
   whole `python -m tests` and `--mutate` pass. (The whole suite and its
   mutations take ~30 minutes; per commit they would gate eight ports for
   four hours, and the push is what leaves the session.)
4. **A bit-identical stage records its evidence on the caches**:
   `python -m tools.cache_manifest --verified <cache> "check_refactor at
   <ref>: ALL IDENTICAL, ..."` for each moved cache, then `--write`. A stage
   that moved numbers leaves its caches FROZEN.
5. **Port one engine per commit**, so a failure names its engine. Order:
   shilgengar, trostani, saga (house follows it), karlov, azusa, tivit,
   rendmaw, lorehold last (miracle windows and its float are a different
   turn shape).
6. **Hooks sit at the comprehensive rules' step boundaries** (CR 500-514),
   never mid-step. A skeleton with a hook for every line is no easier to
   read than nine copies. An engine keeps full freedom INSIDE a step.
7. **A patch reaches only the place a name is LOOKED UP** (§0z328). Moving
   code moves that place: a test that patched `engine.f` for an engine whose
   code now imports `f` by name patches nothing, and its mutation bites
   nothing. Rendmaw calls shared functions as `EN.f(...)` for this reason;
   a port to `BaseGame` methods changes lookups again (`g.f` on the class).
   `python -m tests --mutate` is the run that catches it -- run it on every
   stage, never only `python -m tests`.
8. **Append to the log below** when you stop: what moved, the evidence, what
   is next.

## The stages

### Stage 0: mechanical, zero behaviour

- [x] **0.1 Rendmaw out of `engine.py`** into `edhmc/rendmaw.py`. `engine.py`
  is the shared library only; the registry's `rendmaw` spec names the
  `rendmaw` engine, so `rendmaw.py` is in Rendmaw's fingerprint alone.
- [x] **0.2 One game loop**: `engine.run_game` replaces nine `simulate()`
  bodies. Tivit's round of extra turns and karlov's win stamp are its hooks;
  every engine's `turns` default is one constant.
- [x] **0.3 The hook protocol declared**: every optional hook shared code
  reads is a class attribute, None, on `engine.BaseGame`, read with
  `getattr(g, name, None)`. `tests/test_hook_protocol.py` fails on an
  engine method shaped like a hook (`on_*`, `pod_*`, `*_granted`) that is
  not declared (a misspelt hook), on a `hasattr` of a declared hook, and on
  a declared hook nothing reads.

### Stage 1: one turn

- [x] **1.1 `BaseGame.take_turn()`**, CR 500-514 once (§0z328):
  `play_your_turn` runs `turn_begin` (turn, `TURN_STATE`, `before_untap`,
  untap, `turn_land_drops`, `after_untap`) -> `turn_upkeep` -> `turn_draw`
  -> `turn_main1` -> `turn_combat` -> `turn_main2` -> `turn_end` -> the
  float metric (`floated_mana`) -> `after_float` -> `turn_cleanup` ->
  `after_cleanup`; `take_turn` is that, then `turn_pod`. "Until end of
  turn" state is each class's `EOT_STATE` (`engine.EOT_EFFECTS` is gone).
  **Where a decided game stops**: `TURN_GATES` names the phases after which
  it stops; a hook that must stop MID-phase returns True at that line. A
  gate is only exact where the old turn's check was the phase's last
  statement -- three phases were not (tivit's and karlov's end steps,
  azusa's main 2), and the 2,000-game proof found the first.
- [x] **1.2 Port the engines**, every one, each ALL IDENTICAL. Each
  module keeps a one-line `take_turn` shim for its callers (lorehold's
  `your_turn` too); `tests/test_shared_turn.py` fails if one grows a body,
  if a Game overrides `take_turn`, if a gate is misspelt, or if
  `OPP.pod_phase` is called outside a `turn_pod` hook or tivit's
  `pod_round`.
- [x] **1.3 What the ports expose**, measured (§0z328), each the owner's
  call:
  - trostani's three missing shared rules: `trostani_hold_back` (it
    brings §0z198's safe attackers too) FLIPPED ON by the owner;
    `trostani_held_window`, `trostani_late_land` OFF (nothing
    measurable). Numbers in §0z328.
  - the gate sets differ by engine (rendmaw and lorehold never stop a
    decided turn). Traced: 3 of 2,000 games per deck had a result
    OVERWRITTEN (rendmaw 2, karlov 1), all win -> loss inside one kill
    route, and all correct under CR 704.5a. Unifying the gates would move
    only counters after a decided game. Not a switch; written down.
  - left for Stage 2: unifying `TURN_GATES` to "stop at the end of any
    phase once decided" for every engine, a counters-only change, done when
    combat and the cast loop move and the gates move with them.

### Stage 2: one combat, one cast loop, one mana pool

- [x] **2.1 `BaseGame.combat()`**, CR 506-511 once (§0z328):
  `held_window_on` -> the held-answer window; `combat_begins` (True
  stops); `choose_attackers` (`attack_candidates`, then the hold-back and
  safe attackers); no attackers -> 0 and out; `declare_attackers` (the tap,
  the attack triggers; None stops); `combat_damage_step` (`hits_now`);
  `end_of_combat` (`record_combat`, lifelink, `stamp_combat_lethal`). The
  defaults are what every engine had to remember, so a new engine gets the
  held window, the hold-back, safe attackers and the hit capture by writing
  nothing. All nine ported, each ALL IDENTICAL at N=2,000;
  `test_shared_turn` F/G. **Differences kept exact, to measure later**:
  azusa taps its attackers AFTER combat damage and never captures hits;
  rendmaw records no `combat_damage` metric; the lethal-turn stamp is keyed
  three ways (result None / any / win).
- [x] **2.2 The cast loop.** DONE (§0z328): the shared PIECES --
  `commander_cost`, `commander_countered`, `spell_countered` (20 copies;
  three sites lacked the watched-card counters, fixed) -- and ONE wipe
  gate, `own_wipe_castable`, for every engine. **The loop skeleton is
  SKIPPED by the owner's decision** (2026-12-16: "Skip the casting loop
  skeleton"): with the pieces above out, what each main phase has left is
  its deck's own. Combat's three kept differences were evaluated instead
  (§0z329) and FIXED: azusa's late tap was a rules violation, now the
  shared tap with no switch; rendmaw's missing counter and the dead lethal
  stamp, counter fixes.
- [x] **2.3 Mana**: every engine on trostani's and saga's pattern,
  `shared_available_mana()` plus its own sources, paid through one
  `g.pay(cost)`. **DONE (§0z330-§0z332).** `BaseGame` has the four
  methods: `available_mana()` (the shared pool), `pay_from(cost, units,
  idx)` (spend what `can_pay` chose), `pay(cost)`, `can_afford(cost)`. An
  engine overrides `available_mana` to add its own sources (Treasures,
  floating mana, Apex of Power, Havengul Mystery) and `pay_from` for what
  spending them does; `pay` only to choose between pools (saga). The
  shared pool has two optional hooks, `land_mana_live(perm)` and
  `extra_mana(perm)` (azusa's Cauldron gate and doublers). Every engine is
  on it: shilgengar, trostani, karlov, azusa, rendmaw, lorehold ALL
  IDENTICAL; saga and house already were. What it moved, each the
  owner's call or a rules correction:
  - `mana_spent` was counted twice in four engines: FIXED (§0z330), that
    counter only.
  - tivit paid from its own pool: `tivit_shared_mana`, measured -0.0007
    +-0.0020 at T20 once its Treasures carry hand demand, FLIPPED ON by
    the owner (§0z331). Its old pool is still reachable with the switch
    off. The zero-demand Treasure in the other engines was queue item
    60: `treasure_demand`, measured and FLIPPED ON by the owner (§0z334).
  - azusa's three switches that restored a rules-incorrect pool
    (`land_creature_sick`, `fetch_phantom_mana`, its `land_only_if`):
    REMOVED by the owner (§0z332). The shared pool took 302.6 for lands
    from azusa, and that corrected rendmaw's Dryad Arbor, which tapped
    the turn it entered: -0.0028 +-0.0014 at T10, T20 noise (§0z332).
  - Left as each engine's own payer, now a thin layer over `g.pay` /
    `g.pay_from` (tests patch them by name): karlov's `pay_cost`,
    lorehold's `pay(g, cost, units)` for a priced pool, rendmaw's
    `pay_from(g, units, cost)` for its pop-what-you-spent activations.

### Stage 3: keep it centralised

- [x] **3.1** A structural test: no engine defines `take_turn`, `simulate`,
  `combat` or `main_phase` outside the base's hooks. **DONE**, in
  `tests/test_shared_turn.py`: A, B (`take_turn`) and F, G (`combat`) were
  there from Stages 1-2; H (every `simulate` is one `return
  run_game(...)`, no Game class defines it) and I/J are new. I reads each
  engine module's call graph BY NAME: `main_phase` is reached only from
  `turn_main1`/`turn_main2`, `combat` only from `turn_combat`, directly or
  through helpers only those hooks call (karlov's `citadel_main`,
  azusa's `land_step`, tivit's pile dig). **One path is outside them**:
  lorehold's `turn_pod` plays an extra turn as a bare main phase and
  combat under `extra_turn_full=False` (§0z153) -- a switch that restores
  a rules violation, so 3.4's. It is the test's one named exemption
  (`OFF_HOOK`), and J fails when the code and the exemption disagree.
- [x] **3.2** `docs/ARCHITECTURE.md` rewritten around the base class (the
  protocol table becomes the base's docstrings), and the add-card skill's
  "where a card's behaviour can live" with it. **DONE.** `BaseGame`'s
  docstring is the contract (what an engine must write, what the base runs,
  the state shared code reads, the pod's clock, the rules a site goes
  through), and each optional hook carries its contract on its declaration
  line; `known_win` and `combat_hits` are declared with the rest.
  `tests/test_hook_protocol.py` E fails on a hook without its line.
  ARCHITECTURE.md's protocol table and "structural fact 1" are one section,
  "The base class: what an engine is"; "Where a card's behaviour can live"
  and the add-card skill's section 4 name the base hooks (saga and house
  added to the skill's table, its stale names fixed).
- [x] **3.3** A new-deck template: the minimal subclass, as House is.
  **DONE.** `edhmc/deck_template.py`: `TemplateGame(SagaGame)`, every
  method a documented stub deferring to the Saga engine, its docstring the
  new-deck procedure (HANDOFF and ARCHITECTURE point at it).
  `tests/test_engine_template.py` proves it plays exactly as the Saga engine
  on four lists, obeys the shared turn, has no misspelt override, and that
  the contract is complete. That last case found shared code calling seven
  game methods `BaseGame` did not declare -- the Saga engine crashed on
  rendmaw's list because `run_etb` called `make_tokens` -- and they are
  declared now: `power_of`, `toughness_of` (required), `play_card_trigger`
  (default none), `make_tokens`, `lose_life`, `resolve_chapter`,
  `sacrifice` (raise, naming the caller, until an engine that reaches them
  defines them).
- [x] **3.4 No switch restores a rules violation** (the owner, §0z329).
  Audit `docs/KNOBS.md` for every switch whose other value is the old,
  rules-incorrect engine -- `eot_at_cleanup` (§0z187), `untapped_blockers`
  (§0z186) and the like -- and remove each as azusa's late tap was removed:
  the rules' behaviour always, the old one only in git history and its
  `§`, a test pinning the rule where one is cheap. Switches stay for
  deck-specific behaviour and for policies that may be tuned.
  **The Comprehensive Rules group is DONE (§0z335)**: 27 switches, each
  naming its rule, removed in four batches, every test that mutated one
  now mutating the rule; `engine.REMOVED_SWITCHES` and `run_game`'s
  refusal keep them out. Bit-identical but for one rules correction
  found on the way (lorehold's pod-round extra turns, measured, no
  switch). **The card-text group is DONE too** (the owner, 2026-12-19):
  91 switches that restored a misread card text, removed in eight
  batches by engine, each ALL IDENTICAL; six that are pilot policies
  stay. `test_removed_switches` C keeps every knob read literal, so a
  dictionary-keyed switch cannot hide from the scan again.

### Stage 4: lift the freeze (the owner's call)

**Called by the owner, 2026-12-19** ("next step is stage 4").

- [x] **4.1** Every stage's knobs decided by the owner: the flips
  (`trostani_hold_back`, `tivit_shared_mana`, `treasure_demand`), the
  removals (3.4), and `trostani_late_land`, `trostani_held_window` left
  OFF (nothing measurable, trostani SUSPENDED). None waits.
- [x] **4.2** `REBUILD_FREEZE` emptied (`tests/test_rebuild_freeze.py`
  deleted with it; the mechanism stays, untested while empty, and the
  registry's comment says where the test is to restore it). Every FROZEN
  cache reads SUSPECT: rendmaw, lorehold, karlov, tivit, shilgengar,
  azusa, dathonlist and house; trostani SUSPENDED.
- [x] **4.3** One `parallel-rebuild` of every deck with a cache: the seven
  active and house (a DRAFT, but tabled since 2026-12-16). **DONE
  (§0z336)**: eight legs at `0da151e`, 75 minutes wall, every interpreter
  matching; every active cache CURRENT. Nothing moved beyond its bars but
  karlov and the Dathon list, each by exactly the batch recorded before
  the refactor (§0z323; §0z320-§0z322). **The plan is done.**

## Log

**2026-12-15, Stage 0** (§0z328). `tools/check_refactor.py` written; the
freeze built and pinned (`tests/test_rebuild_freeze.py`); 0.1, 0.2 and 0.3
done. Evidence: `check_refactor` against `73a674d` ALL IDENTICAL at N=2,000
(22 deck/list pairs, every key of every game); `validate` +0.00 everywhere;
`tests` and `--mutate` pass but for `test_blind_labels`, which fails
identically at `73a674d` (Wyll's Reversal, a card-model question for the
owner). azusa and house recorded VERIFIED; six caches FROZEN (already
SUSPECT at `73a674d`); trostani SUSPENDED. Next: Stage 1.1, the turn
skeleton on `BaseGame`, then shilgengar's port (rule 5's order).

**2026-12-16, Stage 1** (§0z328). Wyll's Reversal relabelled (the owner).
The turn on `BaseGame`, every engine ported one commit each, `EOT_STATE`,
`tests/test_shared_turn.py`; trostani's switches measured; the overwritten
results traced. Evidence: `check_refactor` against a clean worktree at
`536bd01` ALL IDENTICAL at N=2,000 and N=5,000 (the 2,000 run caught a
gate that was not exact; 1,000 had not); `validate`, the whole suite and
`--mutate` before the push. The per-commit gate ran only the modules that
name an engine and missed a registry-wide test (`test_hand_size` H); it is
the whole plain suite since. Next: Stage 2.1, combat on `BaseGame`.

**2026-12-16, Stage 2 (part)** (§0z328). `trostani_hold_back` flipped ON
(the owner). 2.1 done: combat on `BaseGame`, all nine engines, each ALL
IDENTICAL at N=2,000 against `9964663`; `test_shared_turn` F/G. 2.2's
shared pieces and one wipe gate done; the loop skeleton is the owner's
call, recommended against (above). Next: the owner's answer on 2.2, then
2.3 (mana).

**2026-12-17** (§0z329). The owner skipped 2.2's skeleton and asked about
combat's three kept differences: measured and written up. `azusa_tap_on_declare`
added, OFF (ALL IDENTICAL to `4d3cb78`). Then the owner: azusa's tap
FIXED with NO switch (the shared tap, `tests/test_attackers_tap.py` keeps
it), rendmaw's `combat_damage` and the lethal stamp FIXED, the rules-
correcting switches noted as 3.4. The CLAUDE.md rule waits on the owner's
approval of the revised wording (§0z329). Next: 2.3 (mana).
The owner approved the rules rule's revised wording: it is a
non-negotiable checkpoint in CLAUDE.md (a rules correction gets no switch).

**2026-12-17, Stage 2.3 (part)** (§0z328). The mana methods on
`BaseGame`; shilgengar (`b3739b6`), trostani (`6e59009`) and karlov ported,
one commit each (karlov `9eb720d`). Evidence: `check_refactor` against a clean worktree at
`39664e5`, N=2,000, staged and module lists, every deck: ALL IDENTICAL
after each; the modules naming each engine pass, plain and `--mutate`.
Found on the way: the double-counted `mana_spent` and tivit's own pool
(both under 2.3 above, for the owner). Generated docs and the caches'
`--verified` evidence wait for the stage's close, as in 2.1 and 2.2.
Next: the owner on `mana_spent`; then azusa (first: is its pool
"shared + its own" bit-identically?), rendmaw, lorehold, and tivit
behind its knob.

**2026-12-18** (§0z330). The owner: fix the `mana_spent` double count
first. Done as one counters-only commit: `check_refactor` against
`43b731a`, N=2,000: only `mana_spent` moved, only in azusa, karlov,
lorehold and shilgengar (each about half); every other deck and key
identical. Next: azusa (first: is "shared + its own" bit-identical on
its lists?), rendmaw, lorehold, and tivit behind its knob.

**2026-12-18, later** (§0z331). Azusa's payments (`2d5f954`), rendmaw
(`6f7c5ee`) and lorehold (`86238a3`) on `pay`/`pay_from`, each ALL
IDENTICAL against `4b945d9` at N=2,000, their modules plain and
`--mutate`. Tivit's shared pool built behind `tivit_shared_mana` (OFF,
ALL IDENTICAL) and measured at N=15,000: -0.0007 +-0.0020 at T20, after
the first build lost -0.0083 to a Treasure that carried no hand demand
(queue item 60 for the other engines). Next: the owner on flipping
`tivit_shared_mana` and on azusa's three switches; then azusa's pool.

**2026-12-18, Stage 2.3 DONE** (§0z331, §0z332). The owner flipped
`tivit_shared_mana` ON (`dfc877b`: tivit moves, every other deck
identical, OFF reproduces the old engine) and removed azusa's three
rules-restoring switches. Azusa's pool is the shared one with two hooks
(`land_mana_live`, `extra_mana`): azusa ALL IDENTICAL against `dfc877b`;
rendmaw moved, entirely by 302.6 on its Dryad Arbor (the same run with
the rule at its old reach is ALL IDENTICAL). Next: Stage 3.1, the
structural test.

**2026-12-18, Stage 3.1 DONE.** `tests/test_shared_turn.py` gained H, I
and J (above); plain 10 of 10, `--mutate` 12 of 12, each new set written
before its run. The call graph found one turn written outside the base's
hooks, lorehold's `extra_turn_full=False` loop, named as the one
exemption for 3.4 to remove. Also today: the owner flipped
`treasure_demand` ON (§0z334, queue item 60 closed). Next: 3.2
(ARCHITECTURE.md around the base class), 3.3 (a new-deck template),
3.4 (the rules-restoring switches, `extra_turn_full` among them).

**2026-12-19, Stage 3.2 DONE.** The protocol table moved into
`engine.BaseGame` (docstring and hook lines); ARCHITECTURE.md and the
add-card skill rewritten around the base class. Zero behaviour:
`check_refactor --n=2000` against a clean `af029f6`, ALL IDENTICAL.
`test_hook_protocol` gained E (plain 5 of 5, `--mutate` 4 of 4, the new set
written before its run). Next: 3.3 (a new-deck template), 3.4 (the
rules-restoring switches).

**2026-12-19, Stage 3.3 DONE.** The template (above) and its test (plain 4
of 4, `--mutate` 5 of 5, every set written before its run). The contract
case found seven undeclared methods shared code calls; declared on
`BaseGame`, zero behaviour: `check_refactor --n=2000` against a clean
`af029f6`, ALL IDENTICAL. Next: 3.4 (the rules-restoring switches,
`extra_turn_full` first, since `test_shared_turn`'s one exemption names it).

**2026-12-19, Stage 3.4, the rules group.** The audit (§0z335): of ~200
switches that restore old behaviour, 27 break a numbered Comprehensive
Rule, 91 restore a misread card text, and the rest are policies and pod
versions (kept). The 27 are removed in four commits (`0ea1cbc`,
`a337917`, `c9b396a`, `b186f0b`); `engine.run_game` refuses a cfg that
sets one (`tests/test_removed_switches.py`). Each batch was checked
against a clean `af029f6`: (a), (b) and (d) ALL IDENTICAL; (c) moved
lorehold, because `extra_turn_full`'s loop also took the extra turns made
during the pod's round -- corrected in `5a3cf82` (a whole turn after the
round) and measured: +0.0004 ±0.0013 at T20, +0.0018 ±0.0014 at T10.
`test_shared_turn`'s one exemption is gone. Next: the owner on group T;
then Stage 4 (the owner's).

**2026-12-19, Stage 3.4, the card-text group (the owner: "Yes, go ahead
with card switch removal").** 91 switches, by engine: shilgengar (e1,
`e9d146a`), tivit (e2, `a3a3c27`), azusa (e3, `9028584`), lorehold (e4,
`82fa55b`), the shared engine (e5, `594ecd5`), karlov (e6, `758cab3`),
rendmaw (e7, `f9c84e7`), and opponents, dice and trostani (e8). Each
checked by `check_refactor --n=2000` against the one before: ALL
IDENTICAL, all eight. Every test that mutated one now writes the old rule
out as a stand-in, its set written before its run; six small seams were
added for that (§0z335). Six switches the audit filed as card text are
pilot policies and stay. `test_removed_switches` gained case C (every
knob read names its knob literally). Stage 3 is complete. Next: Stage 4,
the owner's.

**2026-12-19, Stage 4 (the owner: "next step is stage 4").** 4.1: no knob
waits on the owner. 4.2: `REBUILD_FREEZE` emptied, its test deleted, the
CLAUDE.md checkpoint removed; the eight frozen caches read SUSPECT, so
`check_docs` and `test_metrics_and_render` C fail on them until the
rebuild, as expected. Zero simulation code moved (the registry's string
is read only by the cache states and the table builders). Next: 4.3, the
parallel rebuild.

**2026-12-19, Stage 4.3 DONE; the plan is done** (§0z336). Eight legs at
`0da151e`, pins numpy 2.5.3 / scipy 1.18.1 / openpyxl 3.1.5, every one on
python 3.13.18; `--merge-shards` accepted all eight; 75 minutes wall.
Rendmaw, lorehold, tivit, shilgengar and azusa moved nothing beyond their
bars; house's table is byte-identical; karlov (+0.0404 at T20) and the
Dathon list (+0.0336) moved by exactly the baselines §0z323 and §0z322
recorded before the refactor began. No sign flip in any deck. Left as
queue item 61: removed switches still named in the tables' printed
notes. Item 59 closed.

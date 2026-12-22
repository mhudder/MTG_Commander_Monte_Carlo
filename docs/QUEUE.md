# Queued work

**Open items only**, kept by hand. Each item keeps the number it was given
when it was queued, because `KNOWN_ISSUES.md` and the add-card skill cite
those numbers ("item 18", "queued 0c"). **Never renumber.** When an item
closes, move it verbatim to `docs/HISTORY.md` under a dated "Queued items
closed" heading, as every closed item before it was.

This list moved out of `CLAUDE.md` on 2026-10-10. It changes every few
sessions and carries dated measurements, and `CLAUDE.md` is loaded into every
session and carries neither. What is *staged* is never here: `python -m
edhmc.pending` is the ledger, and `docs/STATUS.md` prints it.

What is closed and where it went:

- 19, 15, 1b/3, 9, 10, 13, 14, 14-old, 14b, 16, 16b, 17-old, 11, 12, 8,
  8-old, 17, 21, 2, 4, 8b, 0b-i, 23, 0c, 25, 26, 27, 20b, 24, 31, 35, 36, 38, 39, 40, 41, 42, 43, 37, 44, 46, 47, 48, 51, 53, 55, 59, 60 and 61 are closed, each in
  `docs/HISTORY.md` under "Queued items closed …".
- 20, 20-old, 20-old2, 22, 7 and 8c were answered or superseded, and are in
  `docs/HISTORY.md` under "Queued items answered or superseded, moved
  2026-10-10".

## Order of work

**ITEM 59, THE ENGINE REFACTOR, IS DONE** (the owner called it
2026-12-15; Stage 4's rebuild closed it 2026-12-19, §0z336).
`docs/ENGINE_REFACTOR.md` is the plan, its rules and its log. The rebuild
freeze is lifted (`registry.REBUILD_FREEZE` is empty). Every active cache
is SUSPECT and stale since §0z339 and §0z340: the owner is working on the
engine first (**item 62**) and calls the one rebuild after it.

**NEXT, IN THIS ORDER** (the owner, 2026-12-18): the review of the checks
and tests is DONE (§0z333: the gate parallelised, the CRN factor dropped);
**item 60** is CLOSED (§0z334: `treasure_demand` FLIPPED ON by the
owner); **Stage 3.1** of `docs/ENGINE_REFACTOR.md` is DONE (the
structural test; its one exemption, lorehold's `extra_turn_full=False`,
is Stage 3.4's); **Stage 3.2** is DONE (the contract is `engine.BaseGame`);
**Stage 3.3** is DONE (`edhmc/deck_template.py`); **Stage 3.4** is DONE
(§0z335: 27 rules switches and 91 card-text switches removed, the second
group on the owner's word; six pilot policies kept). Stage 3 is complete.
**Stage 4 DONE 2026-12-19** (§0z336): the freeze lifted, eight tables
rebuilt at `0da151e`, nothing moved by the refactor beyond its bars.
Item 59 is closed (`docs/HISTORY.md`). Next: **item 62**.

**Start here.** Set on 2026-11-15, when the owner asked for both reviews
(§0z192, §0z197) to be checked against the work since and the rest put in
priority order. It replaces "item 44 first" (the owner, 2026-11-12): item
44's batch is flipped, re-fitted and re-read (§0z204, §0z205), and only
its rebuild is left. **The order is a recommendation the owner asked to
have written down; each step that is the owner's to call says so.** The
items below this section are in the order they were queued, not this one.

1. **Item 47: the behaviour fixes that move a baseline, BEFORE the
   rebuild.** The only step with a deadline: after the rebuild each one
   costs its deck a second rebuild. **DONE 2026-11-15** for azusa
   (§0z210-§0z213), tivit (§0z214) and shilgengar (§0z215); what is left of
   item 47 is step 2's question.
2. **Item 47's owner decision: where Lightning Greaves sits in tivit.**
   Ask; do not choose. It moves tivit's baseline, so it is asked before
   step 3.
   **ASKED 2026-11-15 AND HELD BY THE OWNER ("hold off on that, write it
   to the known issues")**: written down as §0z216, nothing measured.
   **DECIDED BY THE OWNER LATER THE SAME DAY AND BUILT (§0z216)**: "greaves
   should be equipped to tivit only when the deck has no blink abilities in
   play or in hand" -- `greaves_blink_policy`, the default.
3. **Item 44's one rebuild** (`parallel-rebuild`). **HELD BY THE OWNER
   since 2026-11-14; CALLED BY THE OWNER 2026-11-15, AND DONE (§0z219)**:
   six tables on the flipped pod, every active cache CURRENT, `check_docs`
   green. Items 44 and 47 are closed, in `docs/HISTORY.md`. Until it runs the six
   caches are SUSPECT and `check_docs` fails on that one check, which is
   expected and is said in each commit. Never `--verified`.
4. **Item 48: re-measure what was decided on the old pod**, on the
   rebuilt tables. **DONE (§0z220)**; tivit's §0z44 priorities, a null now,
   KEPT by the owner 2026-11-16. Item 48 is closed.
5. **Item 45: decide A3, then A6 and A5.** A3 is the largest limit left.
   **DECIDED 2026-11-16 (§0z221)**: A3 first, then A5, then A6. **BUILT,
   MEASURED AND FLIPPED (§0z222)**, A6 reworked to hold only to gain; the
   pod re-fitted (`incidental_rate` 1.94); the rebuild follows.
6. **Card work that does not move a decision already made** (item 46's
   list, item 37's Memory Jar and Bloodbat Summoner): tivit's ward {3}
   first, since it guards the commander. **WARD DONE 2026-11-16 (§0z224)**,
   all three ward cards. Any time; after step 3 each
   staged card rebuilds its own deck (§0z27).
7. **Item 49: the small cleanups.**
7b. **Item 50: a real mana model for the pod** -- written down 2026-11-17;
   **STARTED BY THE OWNER 2026-11-20**, reviewed and decided (§0z234);
   item-44 scale. Item 52 is what it left for later. **FLIPPED (§0z243)
   AND REBUILT (§0z244, 2026-11-22)**; the staged swaps' re-measure is
   left.
8. **When the owner picks them back up**: item 28 (paused), item 29's
   leftovers, item 32. Item 34's deletes are the owner's, on github.com.
   Items 18 and 5 wait on trostani (SUSPENDED).

**Before starting any step**, run the gates and compare with the last
session's: `python -m tests` and `--mutate`, `python -m tools.validate`
(`+0.00` on every metric; `pip install -r requirements.txt` first, a fresh
cloud container has no scipy), `python -m edhmc.pending`, and
`python -m tools.check_docs` (the cache check alone failing, see step 3).

---

18. **BOTH HALVES ARE MEASURED; WHAT IS LEFT IS AN ADOPTION DECISION**
    (§0z43, §0z44). The ORDER half is a null: the one-card lookahead
    (`engine.lookahead_pick`, `cast_lookahead`, OFF) moves win rate inside
    its bar in all twelve cells. The NUMBERS half is swept
    (`diagnostics/run_priority_sweep.py`, four tiers, three disjoint seed
    blocks): the tables matter — flattening one costs up to 0.045 — and
    **four decks' numbers survive every ±2 move**, including §0z8's own
    Voice-over-Lurrus case. **Two do not.** Karlov wants Felidar Sovereign
    and Sorin, Solemn Visitor higher (joint +0.0099 / +0.0091); tivit ranked
    card draw above its token engines (joint +0.0225 / +0.0211, four moves).
    **BOTH ARE ADOPTED (2026-09-25), and the batched rebuild the owner
    deferred them to has RUN** (§0z60): all six tables at N=15,000, every
    cache CURRENT, `check_docs` green. The staged swaps the rebuild left on
    the old priorities have since been re-measured on the current engine,
    all eight inside their bars (§0z81). **Time Sieve's sign flip is
    EXPLAINED (§0z86)**: it was the horizon, which counted tivit's extra
    turns and not lorehold's. With the horizon in rounds, Sieve 9 → 11 is
    +0.0218 / +0.0151, significant at both -- an adoption decision for the
    owner, like the two above. **RE-MEASURED ON POD_V4 (§0z150,
    2026-10-22)**: +0.0225 ±0.0034 at T10 and **+0.0064 ±0.0034 at T20**,
    still significant at both and smaller at T20, as POD_V4's sooner kill
    made every slow engine. **ADOPTED 2026-10-22.** **Trostani, the seventh deck, is swept too
    (§0z110)**: five moves, every one raising a token or populate engine,
    joint +0.0129 / +0.0519 -- tivit's shape, **ADOPTED 2026-10-05**,
    except Bramble Sovereign, which loses at T10 given the other four
    (§0z111) and is back at 8.5. **Trostani's rebuild is deferred**, and
    is all that is left of this item.

5.  Remaining per-deck gaps are in the STATUS block of each
    `docs/ORACLE_AUDIT_*.md`. **§0z116's list is done** (§0z151, §0z153,
    2026-10-22) but for trostani's Sylvan Library, which waits with the
    deck (SUSPENDED). **Karlov's own "{W}{B}, Remove six +1/+1 counters:
    Exile target creature" is IMPLEMENTED** (§0z155, 2026-10-23) on the
    owner's policy: at the end of the pod's round, on {W}{B} the turn left
    untapped, at a creature route piece. What is left: trostani's open
    gaps, SUSPENDED with the deck -- all that remains of this item.

28. **PAUSED BY THE OWNER, 2026-10-31: the five Reality Fracture / Star
    Trek candidates** (§0z157, §0z159). Done: each implemented, pinned
    (`tests/test_star_trek_batch.py`), smoked, and measured as a candidate
    row at N=15,000, T10 and T20 -- a Candidate in each deck's MEASURED,
    its Proposal closed. **Nothing is staged and no list moved**; every
    cache is VERIFIED. Left, in order, when the owner picks it back up:
    - **A head-to-head against a named cut** for the four whose rows read
      `both`: Dr. Beverly Crusher (karlov; Swiftfoot Boots, which the owner
      kept on 2026-09-26 for shroud), Avacyn, Angel of Horror (shilgengar;
      Skullclamp or Dark Prophecy), Mr. Spock (tivit; Tamiyo's Journal) and
      Join the Collective (lorehold; Pinnacle Monk). The cuts are
      PROPOSALS, not decisions; the owner names them. One paired `run_ab`
      each, N=15,000, both horizons, in the shape of
      `diagnostics/run_karlov_conqueror.py`.
    - **Captain Pike (azusa): a package ablation first.** His T20 row is
      inside its bar because four cards already grant the top (Courser of
      Kruphix, Augur of Autumn, Oracle of Mul Daya, Ka-Zar), so
      `ablate([...])` the five grants together before any swap (§0z27).
    - **At staging**: Join the Collective goes into
      `opponents.WIPE_DESTROYS` with its clause (`test_wipe_coverage`
      requires it), and a staged deck's table is rebuilt (§0z27).
    - **Knobs each row carries**, to say out loud at the decision:
      `avacyn_feed`, `wipe_gate_refund`, and Spock's `spock_draw_safe`.
    - **Not done, and not part of this item**: the other cards §0z157's
      review read as promising (Bio-Asset Allocator, Traxos, Captain
      Janeway for rendmaw; Hexhaven Battalion, Currency Converter, Tomik for
      lorehold; Yoshimaru, Niv-Mizzet, Ob Nixilis for karlov; Constable
      Odo, Flickering Hound for tivit; Overlord of the Mistmoors, Khan for
      shilgengar; Benjamin Sisko, Omnath, Marwyn, Fblthp for azusa) are
      unrecorded ideas, not Proposals: none has verified text in a ledger.

29. **Bolas's Citadel, after §0z160 and §0z161.** The dig follows the
    card's text (§0z160); digging to 1 for the win measured worse at T20 at
    every policy tried. **The clock floor is ADOPTED** (§0z161, the owner,
    2026-11-01): the dig stops at the chip damage the pod can visibly deal
    next round + 1 (`citadel_floor_mode` "clock", `citadel_clock_pad` 1),
    +0.0018 / +0.0007 at T10 / T20 over floor 10, N=60,000. Left, in order:
    - **The karlov rebuild is DONE** (the owner, 2026-11-03; §0z169): 0 rows
      moved, the cache CURRENT, the Citadel swap +0.0121 / +0.0088 on the
      clock floor, all three staged swaps standing.
    - **Necropotence with Reliquary Tower is ADOPTED** (the owner,
      2026-11-04, §0z173): `necro_tower_target` 99, re-measured out of
      sample on the cleanup step, +0.0024 / +0.0011.
    - **The pad re-fork on the corrected crack-back is DONE** (§0z190): pad 1
      is still the top; 0-1.5 a plateau, 3 and 4 lose. Nothing changed.
    - **Hold Enlightened Tutor while the Citadel is out** (its skip fired 0
      times: the main phase casts it first), and use Ranger of Eos's and
      Land Tax's shuffles on a land on top. Two thirds of digs stop at one.

32. **The deferral protocol (the owner, 2026-11-02; §0z165).** A deferral is
    a bet: the pilot acts unless a measured payoff says wait. Done, read-only:
    the inventory (`python -m tools.deferrals`, 38 main-phase sites in seven
    engines, derived and classified, `--check` and `tests/test_deferrals.py`
    hold it) and the census (`diagnostics/run_deferral_census.py`: how often
    each site changes what is cast, and what became of the card held; every
    traced game identical to its untraced twin). Nothing moved. Left, in order:
    - **Lorehold's two holds are gone**: ADOPTED by the owner 2026-11-03
      with the float fix (item 31, closed; §0z168).
    - **Fork shilgengar's ultimate reserve on POD_V4** by §0z160's method
      (`shilgengar_ult_reserve` through `turn_knob`, a `turns`-replay
      diagnostic, bit-identity first). §0t confirmed 3 before pod v3; half the
      cards it holds are never cast.
    - **Extend the inventory to what it is blind to**: activated abilities a
      knob holds back (`altar_keep`, `karlov_exile_keep`, `gingerbrute_keep`,
      `zuran_keep`, `vault_hold`) and casts outside the main phases'
      option loops (`engine.altar_enable`, tutors). Derived, as the first part
      is, with its check.
    - **Then the CLAUDE.md lesson**, once a second deck's hold is measured:
      a deferral is a bet, and the default is to act.

34. **Archive, then delete, the five pre-restart branches (the owner,
    2026-11-06).** `main`'s history was restarted on 2026-10-09 (root
    `5bc742a`). These five branches predate that and have a different root
    (`35f58f4`), so they share no history with `main`. They were found
    because the owner suspected an agent had pulled one of them, and they are
    still there to be pulled. Every one is superseded: its `KNOWN_ISSUES.md`
    stops at §0z15 or earlier.

    | branch | tip | tag to create |
    |---|---|---|
    | `combat-split-and-bounded-damage` | `d158724` | `archive/combat-split-and-bounded-damage` |
    | `fix/engine-batch-0z9-0z15` | `fe9d4af` | `archive/fix/engine-batch-0z9-0z15` |
    | `perf/ablation-runtime-and-n15000` | `9a33cba` | `archive/perf/ablation-runtime-and-n15000` |
    | `pod-model-v3-and-candidate-evaluation` | `d6a40bd` | `archive/pod-model-v3-and-candidate-evaluation` |
    | `reverify-oracle-2026-09-05` | `a207dad` | `archive/reverify-oracle-2026-09-05` |

    The session that found them made the tags and could not push them: its
    git proxy allowed pushes to its own branch only (HTTP 403 from the
    proxy, not from GitHub). The owner has since widened the permissions,
    which reach new sessions. The owner has no machine of their own to run
    git on, so a session does this. **Order matters: a deleted branch whose
    tag never reached GitHub is gone.**
    - Check first that each tip in the table is still the branch's tip
      (`git rev-parse origin/<branch>`). If one moved, stop and ask the owner.
    - Create each tag as an annotated tag (`git tag -a archive/<branch>
      origin/<branch>`) and push them (`git push origin
      'refs/tags/archive/*:refs/tags/archive/*'`).
    - Confirm all five tags are on GitHub and point at the tips in the table
      (`git ls-remote --tags origin 'archive/*'`; read the `^{}` lines).
    - Only then delete the branches (`git push origin --delete <branch> ...`)
      and confirm with `git ls-remote --heads origin` that only `main` and
      the working branch are left.
    - Close this item to `docs/HISTORY.md`.

    If the push is refused again, the permissions still have not reached
    the session. Leave the branches and tell the owner.

    **Second attempt, 2026-11-06: the archive is done; the deletes are the
    owner's.** The five tips still matched the table. The tag push was
    refused by the session's git proxy (HTTP 403, `ERR push contains a ref
    outside refs/heads/*; only branch updates are permitted.`), so the owner
    chose to archive them as branches instead. Each is now on GitHub as
    `archive/<branch>` (for example `archive/fix/engine-batch-0z9-0z15`),
    checked with `git ls-remote --heads origin` to point at the tip in the
    table. The local annotated tags were not pushed and are not needed.
    Deleting the five originals was then refused too (`ERR branch deletion
    is not allowed.`), and the GitHub tools in a session have no branch
    delete. **What is left is the owner's, on github.com**: open the
    repository's Branches page and delete the five ORIGINAL names in the
    table, NOT the `archive/...` ones. After that, `git ls-remote --heads
    origin` should list `main`, the working branch and the five `archive/`
    branches only, and this item closes to `docs/HISTORY.md`. Agents can
    still pull an `archive/` branch, but the name says what it is.

45. **A3-A7 of §0z197: write down, then decide.** **A3, A6 AND A5 ARE
    WRITTEN DOWN AND DECIDED (§0z221, 2026-11-16)**: route-aware kills
    (A3), held answers (A6, after A3), the pod attacks walkers (A5). Built
    the item-44 way -- each behind a switch, OFF until measured, the
    defaults flipped together, the pod re-fitted, one rebuild. None is a bug to fix in
    passing; each is a model decision nobody wrote down or made. **A4 is
    BUILT, in item 44's batch (§0z200, `rival_combat`, OFF).** A3 (the kill ignores your life and blockers) and A6 (the pod acts only
    in its own main phase) bound every lifegain and every haste/ETB row.
    A5 (walkers never attacked) follows A2 naturally -- the pod's declared
    attack can name one. A7 has a concrete defect inside it: azusa's Chord
    of Calling (fixed X=4, no convoke) against trostani's convoke and X
    plan, the same card under two rules. After item 44. **Chord is in
    item 47's batch; A3, A6 and A5 are step 5 of the order of work.**
    **CHECKED 2026-11-22: ALL BUT A7's REMAINDER IS DONE.** A3, A5 and A6
    are on by default (§0z222), A4 too (§0z200, `rival_combat`), and
    Chord of Calling is one rule (§0z213). **Left: X spells still have a
    fixed X** -- Genesis Wave at 6 (azusa) and Torment of Hailfire at 6
    (tivit); §0z210 notes a pilot with the mana would cast the Wave
    bigger. A model decision for the owner, and it moves both decks'
    baselines (§0z197's status note).
    **THE OWNER, 2026-11-22: "each of these need at least a small logic
    build around them, since they mostly do different things."** So not one
    shared X rule: each fixed-X card gets its own X logic, behind its own
    switch, measured, then flipped. The cards, from the staged lists'
    `x_pips`: Genesis Wave (6) and Animist's Awakening (4), Green Sun's
    Zenith (3), Nylea's Intervention (3) in azusa; Torment of Hailfire (6)
    in tivit; Debt to the Deathless (3) in karlov; The Meathook Massacre
    (2) in rendmaw; Agadeem's Awakening (2) in shilgengar. Chord of
    Calling already plans its X (§0z213). Not started; queued behind item
    52 (the owner: "let's move on to item 52 instead").
    **BUILT AND MEASURED 2026-11-22 (§0z248)**, the owner: "Start the
    X-spell logic, item 45". Eight switches, all OFF: `genesis_wave_x`,
    `animist_x`, `nylea_x`, `gsz_x_plan` (azusa), `torment_x` (tivit),
    `debt_x` (karlov), and, by the owner's choice the same day, The
    Meathook Massacre's -X/-X ETB with its X (`meathook_x`, rendmaw) and
    Agadeem's Awakening's front face (`agadeem_x`, shilgengar -- it was
    cast as a blank). At T20, N=15,000: Genesis Wave +0.0062, Torment
    +0.0030 (a ceiling), Meathook +0.0061 (the cheaper cast, not the ETB),
    Debt +0.0021, Agadeem +0.0013, each significant; Animist's, Nylea's
    and Green Sun's inside their bars. **FLIPPED BY THE OWNER THE SAME
    DAY**: "flip genesis wave, torment, meathook and debt, but do not
    rebuild" -- those four ON (`experiment.PRE_ITEM45` restores them),
    Agadeem, Animist, Nylea and Green Sun's OFF. **REBUILT 2026-11-23
    (§0z250)**: the four decks' tables at `80cb14f`, the owner's call.
    **ALL EIGHT FLIPPED 2026-11-23** (the owner: "flip the switch on ALL X
    cards"; `experiment.PRE_ITEM45_REST` restores the last four, §0z248).
    **Left**: the fresh-seed re-measure (§0z170) of the eight, and azusa's,
    lorehold's and shilgengar's rebuild (azusa SUSPECT again with this
    flip; the other two since §0z246-§0z247).

49. **SMALL CLEANUPS (order of work, step 7)**, all from §0z205.
    **DONE 2026-11-17 (§0z225)** but for the last bullet, which waits on a
    proposal: the goaded Birds fight as bodies, and the nine knobs are
    confirmed dead at 12,000 games and marked in `tools/knobs.py`.
    - ~~`goad_block_share` is still a count share for rendmaw's goaded
      Birds~~ -- **DONE in §0z225** (`goad_body_blocks`, on by default; the
      count share is its OFF leg). Struck 2026-12-12, when a session read
      this bullet as open (§0z321).
    - Six knobs moved 0 games on both pods at N=300 (`block_rate`,
      `monarch_loss_scale`, `monarch_attack_floor`, `crown_loss_ends_chip`,
      `gingerbrute_keep`, `zuran_keep`) and three were retired by the flip
      (`blocker_toughness`, `pod_block_policy`, `pod_blocker_deaths`).
      300 games is not a proof (§0z126): confirm at 2,000+, then either
      delete the dead branch or mark the knob in `docs/KNOBS.md`'s source.
    - Azusa's `counter_target` is unreached by its list: re-measure when
      Bristly Bill or Dancing from Dark to Dawn is proposed, not before.

50. **A REAL MANA MODEL FOR THE POD (the owner, 2026-11-17; §0z224).** The
    pod has no mana. An `Opponent` is a life total, a creature count and its
    bodies, a kill route and counterspells left -- no lands, no pool, no
    hand. Its removal is a per-turn probability (`BRACKETS` `spot`, 0.10 to
    0.24) from its turn 3; its counterspells are scaled by `(pod turn - 2) /
    4`, a ramp; and ward is paid when its turn covers the removal's cost plus
    the ward (`opponents.ward_payable`, from the same one-land-a-turn
    reading, §0z224). Each is an assumption about mana standing in for mana.
    **What it would take**, each a judgement to say out loud:
    - Lands per opponent per turn, pre-rolled at `make_pod` (CRN, §0z17):
      a land drop most turns and ramp by bracket and archetype.
    - Mana SPENT, each turn, on what the pod already does: its bodies (they
      carry a mana value), its route pieces, its removal and wipes (costs
      from the census, `_removal`), and mana HELD open for instants -- the
      counterspells and A6's held answers would then read held mana, not a
      ramp or a roll.
    - Then ward, counterspells, held answers and removal itself gate on real
      spare mana: a pod that tapped out to develop cannot answer, and one
      that held up mana developed less.
    - **The cost**: the removal and counter rates are calibrated with no
      mana limit, so gating them by mana changes how much interaction the
      pod casts. The pod must be re-fitted (§0z195) and every table rebuilt
      -- item 44's scale. Build it the item-44 way: every rule behind a
      switch, OFF until measured, flipped together, one re-fit, one rebuild.
    Not started. The owner's to schedule.
    **STARTED AND WRITTEN DOWN 2026-11-20 (§0z234)**: reviewed against the
    comprehensive rules (the `.docx`), the six decisions made by the owner --
    a library generated from the decklists; rocks and land ramp only;
    development charged, not gated; route piece, removal, bodies, the rest
    held; the rates scaled back and the pod re-fitted; Ghostly Prison and
    Propaganda weighed against the damage they buy. What the owner left for
    later is item 52. **THE CENSUS IS DONE (§0z235, 2026-11-20)**:
    `edhmc/decks/_pod_mana.py`, generated -- 35 lands of 99, 4 rocks, 1 land
    ramp; wipes 4.5, A/E 3.0, counterspells 2.0 (thin). Read by no engine
    yet, so in no fingerprint: the change that first reads it adds it to
    `tools/cache_manifest`'s shared files. Your removal that ramps the pod
    (`POD_GIFTS`: Path to Exile, Assassin's Trophy, An Offer You Can't
    Refuse) is a cost to charge. **THE LIBRARY IS BUILT (§0z236,
    2026-11-20)**, `pod_mana` off: land drops pre-rolled per opponent from
    its own stream, the owner's mulligan rule, ramp first; read by nothing
    yet, every deck bit-identical on and off. **THE SPENDING IS BUILT
    (§0z237)**, charged not gated: about 61 mana a game, 11 of it beyond the
    pod's library, mostly bodies on turns 1-4. Next: the first gate that
    reads `mana_left`: **the attack taxes first (the owner, 2026-11-20)**,
    a kill that cannot pay for its lethal attackers deflected ("deflect is
    fine") -- **BUILT (§0z238)**, `pod_tax_mana` off; tivit a null at bar
    1.0, the bar deciding the sign. **THE ANSWERS ON YOUR TURN ARE BUILT
    (§0z239)**, `pod_answer_mana` off: counterspells, held answers and ward
    read the mana left untapped; four decks gain, azusa loses at T10 to
    counterspells that come earlier. **THE OWN-TURN REMOVAL GATE IS BUILT
    (§0z240)**, `pod_removal_mana` off: every deck gains +0.011 to +0.036 at
    T10 because the pod casts a third fewer wipes -- the double-counted
    mana decision 5 rescales. **YOUR REMOVAL THAT RAMPS THE POD IS BUILT
    (§0z241)**, `pod_gifts` off: tivit -0.0013 at T20, three more decks
    -0.0001 to -0.0006. **The interaction is measured (§0z242)** and the
    owner chose the rescale's target: TODAY'S counts (spot 3.0, A/E 1.1,
    wipes 0.34, counterspells 0.72 a game in pod turns 3-10). **FITTED**:
    `pod_rate_scale` spot 1.15, A/E 1.41, wipes 1.44, counterspells 1.05
    restores them (§0z242).
    **FLIPPED, RE-FITTED AND READ (§0z243, 2026-11-21)**: every switch on
    with the rescale; `incidental_rate` 1.80 (out of sample +0.0063 against
    the old pod); `attack_tax_deflect` and `ward_pay_share` stranded,
    marked. **Left: the rebuild, the owner's call** ("make sure you tell me
    before rebuilding"), then the staged swaps re-measured.
    **REBUILT (§0z244, 2026-11-22)**, the owner: "Yes, go ahead with the
    parallel rebuild" -- six tables at `120cc9a`, every active cache
    CURRENT, `check_docs` green; every baseline up +0.002 to +0.011, 37 of
    379 rows moved beyond their bars, no sign flips. **Left: the staged
    swaps re-measured** on the rebuilt tables, the owner's to call.
    The plan as it was written:
    every item-50 switch on together, decision 5's rescale to the
    documented interaction counts, the re-fit (§0z195), the stranded knobs
    (`run_knob_liveness`, §0z205), one rebuild (`parallel-rebuild`), the
    staged swaps re-measured.
    **THE STAGED SWAPS RE-MEASURED 2026-12-20 (§0z338)** on today's engine,
    all eleven: no sign changed; Bolas's Citadel's T20 inside its bar as
    before; Evolving Wilds alone inside its bars, the two fetches together
    significant. **EIGHT COMMITTED 2026-12-20 (§0z339)**, the owner: "do
    not rebuild yet". The commit moved the pod's mana census for every deck,
    so **eight caches are SUSPECT: the rebuild of every active deck is
    left**, the owner's to call. Lorehold's Caldera Pyremaw, Sunbird's
    Invocation and Immolating Gyre stay STAGED, the owner's to decide.

52. **AFTER ITEM 50: THE DECISIONS RECORDED TO REVISIT (the owner,
    2026-11-20; §0z234).** Each was left out of item 50's batch on purpose:
    - **Mana creatures** ("leave those for later but record that decision
      to revisit"): a pod body that taps for mana from its controller's next
      turn (302.6), dies to wipes and to your removal, and so ties the
      pod's mana to its board.
    - **Development gated by mana** ("also record this decision to
      revisit"): the full budget, where holding mana up delays bodies and
      route pieces, and so moves the kill turns -- a second re-fit.
    - **Rhystic Study, Smothering Tithe, Monologue Tax** ("low priority"):
      each pays or not from the pod's spare mana instead of a flat rate.
      **BUILT 2026-11-22 (§0z246)**, with Mind's Eye (the owner: "please
      add minds eye"), on the owner's payment rule -- an opponent pays only
      from what it has left over. Rhystic +0.0083, Monologue Tax -0.0141,
      Tithe -0.0033 (lorehold) / -0.0044 (shilgengar), Mind's Eye +0.0069
      at T20; four caches SUSPECT until the rebuild, the owner's call.
    - **Found and FIXED 2026-11-22 (§0z245)**, the owner: "fix the
      treasures, then push to main, do not rebuild": Tempting Contract and
      Master of Ceremonies hand the pod its Treasure. Tivit's cache is
      SUSPECT until the next rebuild.
    None starts before item 50 is flipped and rebuilt.
    **BOTH BUILT 2026-11-22 (§0z247)**, the owner: "go ahead with 1 and 2
    fixes, but do not rebuild". **Mana creatures are the default** (the
    owner: "mana creatures only"; -0.0032, no re-fit; `POD_PRE_ITEM52`
    restores). **Development gated by mana is built and OFF**: it weakens
    the pod +0.114 on the mean, the usual lever (`incidental_rate`)
    saturates short of it, and `threat_clock_shift` 4.985 (kills 2.7 rounds
    sooner) holds it unevenly. **Left, the owner's call**: that re-fit, or
    first a look at why the calibrated boards outrun the pod's mana.
    **THE GATE IS ON SINCE §0z266** (item 53), re-fitted by growth 0.91.

54. **KARLOV'S POD PAYOFFS READ FLAT RATES, NOT THE POD (the owner,
    2026-11-28: "queue the Suture Priest gap"; found reading the movers
    of item 53's rebuild at `6c9a661`).** `karlov.opponent_activity` / `seat_activity` fire
    `creature_entered(g, mine=False)` on `opp_creatures_per_turn` (0.7 a
    living opponent a round) and `_opponent_spell` on `opp_spells_per_turn`
    (1.2), both never swept. So `OPP_ETB_PAYOFFS` (Soul Warden, Soul's
    Attendant, Auriok Champion, Suture Priest's lose-1 clause, Authority of
    the Consuls) and the spell payoffs (Kambal, Consul of Allocation;
    Sunscorch Regent) never see the pod's real bodies (§0z200, cast under
    §0z266's gate) or its real casts (`opponents.pod_cast`, §0z246). The
    same pod under two rules (§0z30): under §0z266 karlov's pod spends +3.5
    mana a game more on bodies and none of those cards can tell. Suture
    Priest's row moved -0.0009 -> +0.0033 in that rebuild, and it is not
    traceable to its text.
    - **The fix**: drive `creature_entered(g, mine=False)` from the pod's
      body entries (each body as it is cast, the Orchard Spirit and
      Benevolent Offering paths unchanged) and `_opponent_spell` from
      `pod_cast`, behind a switch, OFF until measured; the flat knobs kept
      for the switch's OFF leg. Say the judgement: whether a pod token
      counts as an entering creature for the soul sisters (it does at a
      table).
    - **Before building**: grep the other engines for the same shape (a
      per-turn opponent rate where the pod now has an event): Pygmy Kavu
      reads the real bodies already; March of the World Ooze and Arasta
      read counterspells only (their own floors, said in their docstrings).
    - **Cost**: moves karlov's baseline -- a karlov rebuild, one deck. The
      owner's to schedule.
    **BUILT AND MEASURED 2026-11-29, OFF (§0z281)** (the owner: "I would
    like to work on item 54, a model update"). `karlov_pod_events`: the
    pod's bodies entering (`opponents.bodies_entered`) and its casts
    (`pod_cast`'s new engine hook), Kambal by the spell's type, "that
    player" for Kambal and Suture Priest. OFF bit-identical on all six
    active decks. ON minus OFF, N=15,000: +0.0013 ±0.0032 at T10, **+0.0057
    ±0.0040 at T20** -- more soul-sister life (the creature route pieces,
    and the pod's later timing), Kambal's drain about halved. **Left, the
    owner's**: flip it, then karlov's rebuild; and whether a creature route
    piece counts as entering (most of the creature side's change). The
    grep found the same shape in rendmaw (Arasta's `opp_instant_rate` roll
    -- the text above says "counterspells only"; it is both -- and March),
    in Land Tax's `opp_land_plateau` (karlov, lorehold) and lorehold's
    `opp_avg_power`: written down under §0z281, none changed.
    **FLIPPED BY THE OWNER 2026-11-29 (§0z281)**: "go ahead and flip but
    don't rebuild"; the creature route piece kept as entering ("yes").
    karlov's cache is SUSPECT until its rebuild -- the one thing left of
    this item, the owner's to schedule. Never `--verified`. The grep's
    finds are item 56.

56. **THE SAME FLAT-RATE SHAPE IN THREE MORE PLACES (the owner, 2026-11-29:
    "go ahead and queue these"; found by item 54's grep, §0z281).** Each
    reads a per-round constant where the pod now has an event or a
    property:
    - **rendmaw, Arasta of the Endless Web and March of the World Ooze.**
      - Arasta ("whenever an opponent casts an instant or sorcery spell")
        rolls `opp_instant_rate` (0.8) once a round in `upkeep`, and also
        hears counterspells (`opponent_cast_on_your_turn`).
      - March ("whenever an opponent casts a spell, if it's not their
        turn") hears counterspells only. Its docstring calls that a floor.
      - The fix: both read `opponents.pod_cast` through `on_pod_cast`. For
        Arasta, the instant and sorcery kinds; for March, every spell
        whose caster is not the seat whose turn it is (`own`, the
        Rhystic Study split). The roll goes. A counterspell already
        reaches `pod_cast` as kind "counter", so the
        `opponent_cast_on_your_turn` path must not count it a second time.
      - Before building, read which pod kinds are instants or sorceries
        off the census (`decks/_pod_mana.py`), not from memory.
    - **karlov and lorehold, Land Tax (and Polluted Bonds, a karlov
      candidate).** Both read `opp_land_plateau`: the best opponent's land
      count is the pod's turn, plateauing at 8. The pod has had real land
      drops since §0z236 (`land_drops`, `pod_mana_row`). Land Tax wants
      the most lands any opponent controls; Polluted Bonds wants each land
      entering, by player.
    - **lorehold, spell mastery's damage** (`opp_avg_power`, 2.5 a body):
      under `pod_bodies` the exiled bodies carry their own power.
    - **Protocol, as item 54**: each behind its own switch, OFF; OFF
      bit-identical on every active deck; an identity reach counter that
      counts only under the switch; a paired ON/OFF at N=15,000; then the
      owner's flip.
    - **Cost**: rendmaw's baseline (the March and Arasta half), lorehold's
      (Land Tax, spell mastery), karlov's (Land Tax). A rebuild for each
      deck flipped, the owner's to schedule -- karlov's can ride item 54's.
    **BUILT AND MEASURED 2026-11-30, ALL THREE OFF (§0z284)** (the owner:
    "Let's go ahead with item number 56 with 55 in mind for after"). OFF
    bit-identical on all six active decks, every output key of the staged
    lists at 2,000 seeds; each identity 0. ON minus OFF, N=15,000 paired, at
    T20: `rendmaw_pod_casts` **-0.0035 ±0.0017** (Arasta's flat roll was the
    overstatement; March cannot be reached -- the pod casts nothing on a
    rival's turn); `pod_land_counts` karlov **-0.0059 ±0.0026**, lorehold
    **-0.0119 ±0.0035** (Land Tax fires about half as often on the pod's
    real drops); `searing_light_bodies` **+0.0027 ±0.0023**. Arasta's share
    of the pod's answers that are instants or sorceries is generated
    (`_pod_mana.POD_SPELL_SHARE`). Polluted Bonds is built and pinned, not
    re-measured. **Left, the owner's**: flip each, or not, and the rebuilds
    a flip costs (rendmaw; lorehold; karlov's riding item 54's).

57. **THE SAGA DECK (the owner, 2026-12-01: "I'm looking at either Narci,
    Sigurd, Garnet, or Dathon. Please go ahead and begin the setup while I
    do some more research"; §0z286).** BUILT: the CR 714 rules once
    (`edhmc/sagas.py`), one engine for all four commanders
    (`edhmc/saga.py`), a DRAFT green-white list (`decks/saga_v1.py`) that
    the pod's census does not read (`registry.DRAFT`, `POD_DECKS`), and a
    paired commander comparison (`diagnostics/run_saga_commanders.py`).
    Left, in order:
    - **THE OWNER'S DATHON LIST, in progress (§0z288)** -- a real 100-card
      deck, not the simulator draft: `results/dathon_list_draft5.md` is
      current (drafts 1-4 kept); the owner's rules are quoted there and in
      §0z288 (Game Changers and fetchlands fine; Mana Drain, Fierce
      Guardianship, The One Ring, Jeska's Will HELD for cost; 37 lands).
      Next, in order:
      1. **The EDHREC pass: DONE 2026-12-02 (§0z289).** Dathon against
         seven other Saga commanders, by inclusion (EDHREC has no win
         rates); the owner took all twelve swaps, then cut Flux Channeler
         and Inexorable Tide for Power Conduit and The Aesir Escape
         Valhalla: draft 5 (§0z289).
      2. **The owner's review** of draft 5, and the drafts that follow.
      3. **Into the simulator: DONE 2026-12-02 (§0z290).** All 51 cards
         implemented or named as gaps; the list is
         `decks/dathonlist_v1.py` (its own registry name, a DRAFT: a
         `dathon_v2` would have shadowed `dathon_v1`), pinned by
         `tests/test_dathonlist.py`, and the fifth arm of
         `diagnostics/run_saga_commanders.py`. The pilot learned not to
         deck itself on a cast (`cast_draw_guard`), which moved the old
         arms too (§0z290).
      4. **The six gaps §0z290 named: DONE 2026-12-02 (§0z291)** --
         hexproof, earthbend, stuns, the edict, Year of Hell's cards for
         the opponents, channel. The ablation table: DONE (§0z292).
      6. **The sweeps and the packages: DONE 2026-12-03 (§0z293).** Five
         policy picks, +0.0568 +-0.0070 at T20 on a fresh block; the draw
         cards as packages.
      7. **The owner's call (§0z293)**: adopt the five picks
         (`remora_keep` 0, `weaver_copies` False, `counter_remove` "off"
         are Saga-engine knobs; `decking_reserve` 10 and
         `library_life_floor` 99 are shared, so they would be set for the
         Saga engine only), then rebuild the list's table under them; and
         whether the list keeps both draw packages. §0z294 measured HOW
         it runs out: a critical mass at three draw engines out, four of
         the five enchantress effects mandatory. §0z295 trialled the
         pacing pilot the owner preferred (`pace_until`, off): pacing the
         casts loses games; pacing only optional draws (22, `pace_casts`
         False) +0.0193 on fresh seeds -- the owner's call to adopt, and
         the decking pressure left is the list's mandatory engines.
      8. **Mystic Remora out for ramp: DONE 2026-12-03 (§0z296).** The
         owner asked for ramp in its slot and left the card to the
         measurement: four candidates head to head, Llanowar Elves
         committed (+0.0437 at T20, +0.0435 on fresh seeds), the table
         rebuilt. `remora_keep` now has no Remora in the list to read
         (§0z205: a knob the list no longer reaches); the pick
         `remora_keep` 0 from step 7 is moot for this list.
         **Exploration is the backup** (the owner, 2026-12-04: "keep
         exploration as a backup though if another slot becomes open"): a
         MEASURED Candidate in the ledger; the next open slot runs its
         head-to-head first.
      9. **Heaven Sent** (the owner, 2026-12-04: "looks like an excellent
         card for this deck and worth investigating"): PROPOSED in the
         ledger with its verified text. Engine work DONE 2026-12-04
         (§0z299): Clue tokens, III's damage, draw seven and
         exile-and-recast, pinned (HS1-HS3). MEASURED (§0z299): best for
         Enchantress's Presence (+0.026 at T20); with Exploration for
         Presence and Heaven Sent for Verduran Enchantress +0.046 / +0.054.
         HELD at the owner's word ("Hold any swaps for now"): SIMULATED in
         the ledger, the owner's call.
      11. **Eternal Witness DONE 2026-12-04 (§0z298)**: the list's best row,
         adopted. **The table rebuild is HELD** (the owner: "Don't
         rebuild"): the list's cache is SUSPECT until it is called for;
         regenerate `tools.return_rank --write` after it.
      12. **Why the draw engines rank negative (§0z300)**: mana binds, not
         cards (10.9 cards a game discarded at cleanup); each row is the
         last copy's worth. Recorded for the owner's card decisions.
      14. **Heaven Sent and Exploration: COMMITTED 2026-12-05 (§0z302)**
         for Verduran and Argothian Enchantress, the owner's pair
         (+0.0278 at T20; Presence's cut instead measured +0.0181 more,
         and the owner kept Presence for a pod the model cannot see). Step
         9's hold is closed.
      16. **Four candidates, ranked (§0z304), the owner's call**: in Sylvan
         Library's slot, Thought Vessel (+0.0259 at T20, fresh) and Cloud
         Key (+0.0239; the faster) are a set, then Elixir of Immortality
         (+0.0180) and Nesting Grounds (+0.0167, a 38th land: its counter
         move loses, -0.0061). SIMULATED in the ledger. The smarter
         Nesting rule, DONE 2026-12-06 (§0z305): from spare mana it all
         but never moves, off a Saga worth repeating it loses less
         (-0.0017, inside its bars); none beats the plain land, so the
         card is worth a land's +0.0199 there.
      17. **The same candidates in Year of Hell's and O'aka's slots
         (§0z310), the owner's call**: every one beats both cuts at T20 on
         two blocks. Year of Hell's slot is the larger (Thought Vessel
         +0.032, Cloud Key +0.028), and Year of Hell is worth +0.020 at T10
         (a horizon effect), which only Cloud Key keeps; O'aka's about
         half. SIMULATED in the ledger. Two swaps together: step 18.
      18. **The two swaps together (§0z311), the owner's call**: Sylvan
         Library and Year of Hell out, Cloud Key and Thought Vessel in,
         either way round +0.050 at T20 on two blocks (+0.02 at T10, where
         Cloud Key for Sylvan alone is +0.028). They nearly add: the second
         rock loses ~0.004. In the ledger on the four single entries.
         **COMMITTED 2026-12-08 (§0z312)**: Cloud Key for Sylvan Library,
         Thought Vessel for Year of Hell, the owner's pick. The list's table
         rebuild is left (its cache SUSPECT), then `tools.return_rank
         --write`.
      15. **The rules before the rebuild: ADOPTED 2026-12-05 (§0z303)**:
         `saga_late_land` and `cast_guard_chapter` default True,
         `decking_reserve` 10 for the Saga engine (+0.0357 at T20 on the
         list, every Saga deck up). NOT `library_life_floor` (the owner:
         "a sign the library is not a good fit in the deck"): Sylvan
         Library is a card decision now. Pacing stays off. **The rebuild
         waits** (the owner: "want to make other changes first"); then
         `tools.return_rank --write` after it.
      13. **The land drops (§0z301): ADOPTED 2026-12-05 (§0z303)**: the
         Saga engine never took §0z182's late land drop; `saga_late_land`
         (+0.0147 / +0.0217 at T20 on two blocks) is now on by default.
         Keeping a land at cleanup (`cleanup_keep_lands`) and Tower first
         (`tower_first`) measured inside their bars on top of it and stay
         off; the turn-1 Tower is what Tower first costs.
      19. **Before the rebuild (the owner, 2026-12-08)**: the list PROMOTED
         out of DRAFT (§0z313: in the census, its three held cards cast,
         every deck's pod moved, every table to rebuild); Dathon's sink
         swept and two misplays fixed (§0z314, ADOPTED); the reserve of 10
         re-checked (§0z315, kept); Weaver's spare rule lost (§0z316, step
         10 closed). **REBUILT 2026-12-08 (§0z317)**: every table at
         318705b, the Dathon list 0.5699 -> 0.6589 at T20;
         `tools.return_rank --write` done. Step 19 is closed.
      20. **Rydia's and O'aka's slots (§0z318), the owner's call**: Overgrowth
         the one candidate significant everywhere (+0.008 / +0.010 at T20
         for Rydia, +0.006 / +0.008 for O'aka; +0.011 to +0.016 at T10);
         Elixir level at T20, behind at T10; Wolfwillow Haven not evidence.
         Both cuts read about a blank. SIMULATED; two swaps together are
         unmeasured.
      21. **Every Dathon deck on EDHREC (§0z319), the owner's call**: 1,172
         decks read in full; 30 of their most-played cards built, 23 measured
         in Rydia's slot (lands in Bloodstained Mire's). **Longshot +0.034 at
         T20 / +0.11 at T10, Geist of Saint Thalia +0.026**; together, for
         Rydia and O'aka, +0.056 / +0.14 on two blocks. Composer of Spring
         +0.021; the Sagas +0.008 to +0.016; Entity Tracker below a blank;
         painlands lose. SIMULATED. Left: the owner's swaps; sweeping
         `composer_creature_mv` and `elder_war_start` if those cards are
         wanted; the other blank-level slots (Weaver, Pia, Setessan
         Champion); the shared Dryad colours (a suggested task).
      22. **Geist of Saint Thalia for O'aka: COMMITTED 2026-12-12 (§0z320)**,
         the owner's pick; Longshot for Rydia stays SIMULATED ("keep Longshot
         as planned for now": +0.028 / +0.031 at T20 on top of Geist). The
         list's table rebuild is left (its cache SUSPECT), then
         `tools.return_rank --write`.
      23. **The list's review: 23 bugs FIXED 2026-12-13 (§0z322)**, the
         owner's call ("fix the confirmed bugs"): Heroic Intervention was a
         blank; lands put onto the battlefield keep their own entry rule;
         Fenrir III, Kujata I and II, the legend rule, fetch landfalls, and
         more. The whole batch is +0.0225 at T10, inside its bars at T20.
         Left, OPEN:
         - why `fenrir_vs_bodies` and `flip_etb` read slightly negative, as
           faithful rules (a misplay elsewhere?);
         - the reviewers' unbuilt improvements, listed under §0z322: the
           sink's exemptions, Dathon's {2} on counters, Maximum Carnage I as
           goad, There and Back Again I, earthbent blockers, the Rift's
           overload, Arcane Denial's draws, counter wars, bounce against
           destroy, City of Death on Smaug, Song III's late entrants,
           Kiora III with no piece out, and `casts_declined_decking`;
         - the table rebuild, the owner's call.
      24. **The Karlov review: 22 bugs FIXED 2026-12-13 (§0z323)**, the
         owner's call. The largest: Karlov's +1/+1 counters were power only, a
         12/2 at ten counters (+0.03 at both horizons alone). The batch is
         +0.035 at T10 and +0.040 at T20. Shared paths moved rendmaw
         (Deluge), lorehold and tivit (Farewell) and shilgengar (Anguished
         Unmaking) by a few games in 2,000. Left, OPEN:
         - five tables to rebuild (karlov, rendmaw, lorehold, tivit,
           shilgengar), the owner's call, then karlov's three staged swaps
           re-measured on the new baseline;
         - the POLICY items: Aetherflux's floor, Austere Command's modes,
           `check_combo` declaring Blood + Bond with no starting lifegain;
         - the clauses the labels now name (Authority's and Blind
           Obedience's "enter tapped", Vito, Vizkopa, Dawn of Hope, the
           Boots' equip and haste, Jitte's -1/-1), Temple of Silence's scry,
           Opal Palace, Shizo, Cavern of Souls' colours;
         - karlov's `protection_cards=()`, latent.
      10. **CLOSED 2026-12-08 (§0z316)**: the spare rule lost to never
         copying. Weaver of Harmony, a smarter copy rule (OPEN, the owner,
         2026-12-04: "keep the smarter rule as an open item to fix
         later").** §0z297 adopted the lock and never copying: the {G}
         spent as the main phase begins cost more than the copies were
         worth, and choosing by the Saga's mana value moved nothing. The
         next rule to try: copy only when the {G} is spare (no spell the
         main phase would cast is lost to it), or by the chapter's own
         value. The bar: never copying, +0.0135 / +0.0143 at T20.
      5. **Next**: the owner's review of §0z290's comparison (it also
         reorders the four commanders: Garnet leads at T20 once nobody
         decks); the same guard on the commanders' own OPTIONAL triggers
         [§0z321: the guard on the commanders' triggers is DONE --
         `commander_trigger_guard`; Garnet decks in 0.53% of games, not 0.77%.]
         that force chapter draws -- Garnet's rewinds (2.7% of her games
         still deck), Sigurd's boast, Satsuki's tap; the knobs it
         rests on (`remora_keep`, `counter_remove`, `weaver_copies`); an
         ablation table of the list if the owner wants one (a DRAFT has
         none); Arcane Denial, Swan Song and Cyclonic Rift are held until
         the census reads the list (promotion), and Swan Song's counter
         kind needs a `COUNTER_RULES` entry then.
    - **The owner's choice and list.** It replaces the draft, not tunes
      it. Every Saga it holds that the draft does not needs its chapters in
      `saga.CHAPTERS` (the import check names each one missing), and the
      add-card skill's oracle check.
    - **Promoting it from DRAFT is the owner's call, and it costs every
      deck a rebuild**: deleting the `DRAFT` entry puts the list in the
      census (`_removal.py`, `_pod_mana.py`), which moves every deck's pod.
      Its own table, spreadsheet leg and `validate` case come with it.
    - **Dathon's list: BUILT 2026-12-01 (§0z287)** (the owner: "build a
      Dathon list so we can compare him too"): `decks/dathon_v1.py`, a
      second DRAFT, the green-white draft with its white cards swapped slot
      for slot. His comparison is deck against deck. Narci's black and
      Sigurd's red Sagas are still not in any draft, so both are undersold.
    - **Sweep the policies the comparison rests on**, each a knob in
      `docs/KNOBS.md`: `garnet_rewind` ("all": a pilot picks Saga by Saga),
      `sigurd_boast`, `dathon_sink`'s order, `read_ahead_start`,
      `commander_attacks`.
    - **Granted trample, first strike and double strike on ONE creature:
      DONE 2026-12-12 (§0z321)** -- `opponents.keyword_granted`, the Saga
      engine's hook; six Sagas SCRIPTED; the Dathon list +0.005 at T10,
      +0.001 at T20 on two blocks (its table to rebuild).
    - **Move tivit's `saga_step` onto `edhmc/sagas.py`: DONE 2026-12-12
      (§0z321)** -- `TIVIT_CHAPTERS` checked against the generated chapters
      at import; tivit identical on every output key over 2,000 seeds.

58. **THE MR. HOUSE DICE DECK (the owner, 2026-12-14; §0z324-§0z327).**
    Draft 1 is `results/house_list_draft1.md`; the owner took 37 lands and
    kept the held cards (2026-12-15). BUILT (§0z325): the CR 706 rules once
    (`edhmc/dice.py`), an engine that subclasses the Saga engine's game
    (`edhmc/house.py`), the list as a DRAFT deck (`decks/house_v1.py`, out of
    the pod's census), its ledger, A/A and CRN audit, `tests/test_house.py`.
    DONE: the first table and nine policy sweeps (§0z326, every policy
    held); Wyll's Reversal MODEL-BLIND, Jan Jansen's Treasures modelled and
    swept, the Jan-Manufactor-Xorn packages measured, the table rebuilt
    (§0z327, no row past its bar). Left, in order:
    - **The sink ORDER** (main phase 2's rollers and Mr. House; no knob yet).
    - **What the model leaves out**, each a line in `tools/ablation.py`'s
      PARTLY_MODELLED["house"]: Wand of Wonder's casts, the equipment,
      Losheel's prevention, Comet never attacked.
    - **Swaps for the owner's review**: the table's bottom (Academy
      Manufactor, Xorn, Brazen Dwarf, Jan Jansen inside their bars), each as
      a swap, not a row (§0e).
    - **Promotion** (deleting the DRAFT entry) puts its removal in the census
      and moves every deck's pod: the owner's call, and a rebuild.

62. **THE CORE ENGINE BEFORE THE NEXT REBUILD (the owner, 2026-12-21).** "i
    would like to work on the core engine itself before rebuilding, to avoid
    continuously rebuilding while making improvements." **No rebuild until
    the owner calls it.** The rules errors the review found are FIXED
    (§0z340). What it found NOT MODELLED is listed there, for the owner to
    pick from. **The first two are DONE** (§0z341, 2026-12-21): keywords on
    the pod's bodies and the pod's commanders, both on, `incidental_rate`
    re-fitted 1.80 -> 1.37. **Real creatures DONE** (§0z342, 2026-12-22):
    each of the pod's bodies is a played card at its own price.
    **Haste, flash, indestructible and ward DONE** (§0z343, 2026-12-22), and
    a fault of §0z342's with them: creatures the pod never paid for.
    **The pod's permanents as objects DONE** (§0z344, 2026-12-22).
    **RESUME HERE** (the owner, 2026-12-22: "proceed with the next two big
    changes (a proper stack and pod playing out kills as real combat)", no
    check-ins). Each is its own section, test, re-fit and commit:
    1. A STACK: DONE, §0z345.
    2. A COMBAT KILL AS A COMBAT: DONE, §0z346.
    3. The re-fit: DONE with it (§0z346 has the grade).
    **At the rebuild**, which the owner calls: `git apply
    results/ablation_reasons_0z344.patch` first (the tables print those lines).
    **The small gaps those left are CLOSED** (§0z347, 2026-12-22): Aura
    Shards, Haywire Mite and Venser's -2 at the pod's permanents, and the
    creature tokens your cards give the pod.
    **NEXT, CALLED BY THE OWNER 2026-12-22** ("yes, build all of those in
    that order, no rebuild yet"): the opponents play real decks. In this
    order, each its own section, test and commit, ONE re-fit at the end:
    A. **A real deck and hand for each opponent** (402, 121, 104.3c, 903.4):
       creatures, removal and wraths are cards of one 99-card library, in one
       commander's colours, drawn, held, cast, discarded; an empty library
       loses. Today creatures come from a pool that never runs out and
       removal is a rate per turn.
    B. **Their creatures' text**: 94% of played creatures (by deck count) have
       text the body ignores; 55% draw, remove, make tokens, drain, search,
       recur, pump or steal; 26% trigger on entering.
    C. **Their other permanents that do nothing**: 36% of them ("other").
    D. **No fixed first turns**: `first_attack_turn` 3, removal from pod turn
       3, `first_wipe_turn` 5 are no rule.
    E. **Small fixes**: you attack their planeswalkers (508.1b); damage stays
       marked for the turn (120.6) and their damage wraths read toughness;
       hexproof, shroud and protection on their creatures (2.3% of plays).
    Not in it, by the owner's yes: poison, extra combats, land destruction,
    countering abilities. You taking the first turn stays (§0z184 item 9).

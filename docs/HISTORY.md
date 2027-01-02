# Session history

Every dated session note, in the order they were written. Moved here verbatim
from `CLAUDE.md` on 2026-09-09, when that file was split into an operational
core and this archive; nothing below was reworded, and the two edits that were
made are marked inline as `[2026-09-09]`.

**This file is the PROVENANCE, not the current state.** Every number in it was
true when it was written and many have since been superseded — several sections
say so themselves, and the ones that do not are dated so you can check. For
what is true now, read `CLAUDE.md`. For a numbered finding, read
`KNOWN_ISSUES.md`, which is cross-referenced from here by section (`§0j`,
`§0r`, and so on) and whose ids are stable.

Read this file the way the project reads an ablation table: **the reasoning is
the durable part, the numbers are dated.** Sections marked VOID are kept for
exactly that reason — a table that was wrong is still evidence about how it
came to be wrong, and this project has twice recovered a real finding from one.

The order below is the order these were written in `CLAUDE.md`, deliberately
unchanged: many sections refer to each other as "the section below" or "above",
and reordering them into strict reverse chronology would have broken those
references silently. Where a reference pointed at something that stayed behind
in `CLAUDE.md`, it is marked.

---

## 2026-09-08: THE MANA RESERVE IS FREE UNTIL IT COSTS A SPELL

`KNOWN_ISSUES.md` §0t; `run_reserve_sweep.py` is the harness and
`reserve_sweep.txt` the output. Nothing changed default; both reserves are
confirmed, and one standing claim is now supported on the side it was missing.

Two engines hold mana back for a later ability, and both numbers had been set
to match a printed cost rather than measured. The question put to them was
whether a LOWER hold would do better — in particular whether it is worth
withholding mana for a play that gets answered before it can be made.

**THE WASTE IS REAL AND BIGGER THAN EXPECTED.** Lorehold holds mana on 3.73
turns a game, 7.45 mana in total, and **54% of it buys no miracle at all**. On
**0.87 turns a game the commander is dead before the windows open** — they
open after `opponents_act`, so removal takes them with it. That is 23% of the
turns it holds, and it is exactly the failure the question described.

**AND REMOVING IT GAINS NOTHING.** Dropping `miracle_reserve` to 0 is
−0.0003 ±0.0052 win rate. The mechanism is the whole answer:

    spells_cast    +0.08      <- the reserve was costing almost no spells
    mana_floated   -3.00      <- the released mana goes back into the FLOAT
    miracles_cast  -0.34      <- and the miracles it bought are real
    mv_cheated     -1.02

**The reserve was not costing the deck spells. It was parking mana the deck
could not spend anyway** — so there was nothing to win back, however wasteful
the holding looks. A reserve is free exactly while it is smaller than the
deck's spare mana, and the diagnostic for that is `spells_cast`, not the
waste counter.

**THREE IS WHERE IT STARTS COSTING SPELLS, AND THAT IS WHERE WIN RATE
BREAKS**: `spells_cast` −0.31, `stranded_mv` +2.58, win **−0.0055 ±0.0042**.
Note what the proxy does on the way there — **it casts MORE miracles (+0.063)
and LOSES games.** That is the sharpest proxy/objective disagreement this
project has produced, because here the proxy is the very quantity the knob
exists to serve. Follow win rate.

This SHARPENS the standing claim rather than overturning it. CLAUDE.md said
"raising `miracle_reserve` above 2 makes it worse — the default is right",
and that was evidence about raising it only. Lowering it is now measured too,
and it is flat: 2 is right, and it is right because it sits just under the
line where holding starts to cost a spell.

**A knob that is exactly right is not better than one that is roughly right.**
`miracle_reserve="need"` holds `miracle_need(g)` — 1 with Artist's Talent, 0
with Molecule Man — instead of a constant 2, and removes all 0.38 mana a game
of over-holding for **−0.0001 ±0.0014** win rate. A wash, so the default stays
2 and the option is documented rather than adopted. The interesting part is
why it is not free: being exact costs 0.01 miracles a game, because the
cost-reducer can be answered between your main phase and the window, and then
the need is 2 again and you held 1. **The same removal exposure that motivated
the question, one level down.**

**Shilgengar's reserve is correctly sized and for a checkable reason.**
Monotone below the ultimate's cost (0: −0.0056, 1: −0.0041, 2: −0.0023, all
significant) and flat above it (4: −0.0009 ±0.0012). Its target costs exactly
{3} or does not happen, where Lorehold's miracle can happen at several prices
or not at all — which is also why Shilgengar's is not exposed to removal at
all: `activations()` runs on your own turn between combat and a postcombat
main phase that is passed no reserve, so anything unspent is released the same
turn.

**One modelling gap this turned up and did not fix: Shilgengar's Treasures are
never spent as mana.** They accumulate for Revel in Riches' alternate win and
nothing else reads them. A real pilot holding four Treasures pays for the
ultimate out of them and reserves nothing — so the measured cost of that
reserve is an overestimate, and Pitiless Plunderer, Smothering Tithe and Black
Market Connections are all understated by whatever that is worth. Making
Treasures spendable changes every row in the deck and needs its own
regeneration, so it is filed rather than done.

**`shilgengar_ult_min_gain` is a local optimum, not one end of a slope.**
Raising it (2, 3, 5) was already known to be monotonically worse; the trend
said to check lowering it too. `run_mingain_sweep.py`: relaxing the "must be
a net gain" gate to 0 or −2 fires the ultimate MORE (+0.45 / +0.62 ults and
reanimated creatures a game) and is WORSE (**−0.0321 ±0.0044** / **−0.0327
±0.0044**). The default of 1 is a peak in both directions — a shuffle or a
small net loss costs more in tempo than the extra reanimation buys back.


---

## 2026-09-08 (later): THREE COPIES OF "THE MIRACLE DISCOUNT" HAD DRIFTED APART

`KNOWN_ISSUES.md` §0u; `run_miracle_reducer_fix.py` is the harness.
`ablation_lorehold.txt` regenerated; the previous table is void.

Asked, while investigating the mana reserve above, whether any other card
lowers the miracle cost the way Molecule Man and Artist's Talent already do.
Two more exist in this deck — **Ruby Medallion** ("Red spells you cast cost
{1} less") and **Longshot, Rebel Bowman** ("Noncreature spells you cast cost
{1} less") — and neither was consistently applied, because the discount was
computed independently in three places that had quietly drifted apart:
`miracle_value` (Molecule Man only), `miracle_need` (+ Artist's Talent), and
the real payment inside `miracle_window` (+ Ruby Medallion). **Longshot never
discounted a miracle at all**, even though every card this deck ever miracles
is an instant or sorcery — i.e. always noncreature, so his discount is not
conditional here. Ruby Medallion discounted the real payment but not either
gate that decides whether to attempt one, so `set_top` and Library of Leng
could both decline a miracle they could actually afford.

**Consolidated into one function, `miracle_reduction(g, card)`, everything
else now reads.** `set_top` and Library of Leng's redirect gate both had the
specific card in scope already (the latter needed reordering: the
affordability check used to run before the card it was checking against was
chosen) and now pass it through for the exact figure; the one card-blind
call site — the mana reserve above — keeps the same conservative worst-case
number that section already established.

**The mechanism moved; the objective did not, and both facts are legible.**

| metric, N=15,000, T20 | delta |
|---|---|
| `miracles_cast` | **+0.107 ±0.012** |
| `leng_to_top` | **+0.024 ±0.007** |
| `leng_miracled` | **+0.018 ±0.005** |
| win rate | −0.0012 ±0.0023, inside its bar |

Ruby Medallion and Longshot both have to be drawn, kept on the battlefield,
AND line up with a specific card's colour or type at the moment a miracle is
decided — rare enough in a 99-card deck that the aggregate win rate cannot
resolve it at this N, even though the mechanism counters that fire on every
relevant turn clearly can.

**A monkeypatched before/after comparison silently measured nothing, and
here is what that looks like.** The first cut of the harness patched the OLD
behaviour into the module in the parent process before creating a `Pool`.
Windows' `multiprocessing` has no fork — workers are spawned as fresh
interpreters that re-import `edhmc.lorehold` from scratch — so the patch
never reached them, and both legs silently ran the current code. The result
was an exact `+0.0000` on every single metric, not a small number: **when a
before/after diff comes back at literally zero on everything, the patch
did not apply — it is not evidence of "no effect."** Fixed by installing the
patch inside each worker's own `_init`.

**Checked for anywhere else this could apply first.** Grepped all six decks'
card lists for "costs {N} less" text: Karlov has one more (The Wind Crystal),
with a single call site in `karlov.reduce_cost` and no drift possible — no
miracle-equivalent mechanic exists there to duplicate the logic against.
Lorehold is the special case, because the decision/payment split its miracle
windows require is what created three consumers of one fact in the first
place.

**Zero of the regenerated ablation table's 64 rows moved by more than their
own old CI half-width, and zero already-significant rows flipped sign** —
including Ruby Medallion's own (win 0.0009 → 0.0007) and Longshot's own
(0.0205 → 0.0214), both comfortably inside their bars. Individual values did
shift a little; nothing shifted far enough to register. Leave-one-out
ablation measures a card's presence or absence, and both cards already
carried their existing discounts either way — what the fix changed is a
DECISION (which card to hold, whether a gate believes a miracle is
affordable), visible in the paired harness above (same seeds, only the fix
differs) well before it would register in a per-card table at this N.


---

## 2026-09-07 (later still): TWO COMMANDERS' OWN CARDS WERE NOT BEING PLAYED

Both decks' first tables, published earlier the same day, are **void**. Both
engines changed; `validate.py` is `+0.00` on all eighteen metrics across six
engines and `corr(A,B)` is unchanged at 0.9053.

The two started as separate queued items and turned out to be the same bug
twice: **a policy decision, written down as conservatism, that amounted to
asserting a card does nothing.** Neither was visible in an ablation table,
because in both cases the card's own row looked like an ordinary bad row.

### Shilgengar's ultimate fired ZERO times in 3,000 games — and it is worth 0.034

`KNOWN_ISSUES.md` §0r; `diag_shilgengar_ult.py` is the evidence.

The commander reads "sacrifice another creature: create a Blood token, or
Blood equal to its TOUGHNESS if it was an Angel", then "sacrifice six Blood:
return each creature card from your graveyard to the battlefield". The deck is
half Angels. `blood_made` averaged **0.10 a game**.

`aristocrats_step` would only ever sacrifice 1/1 Spirit tokens, and Spirit
tokens only exist once an Angel has already died — so the engine was starved
by construction. The docstring said this understated the ability. It did not
say it reduced it to zero, and nobody had measured which.

**THE FIX IS ARITHMETIC, NOT A PILOT'S JUDGEMENT, which is why it was safe to
automate.** The ultimate returns *the Angel you just sacrificed to pay for
it*, and `activations()` runs after combat, so the bodies fed to it have
already attacked. A nontoken sacrifice is a LOAN. So the line is taken only
when it completes the ultimate that same turn — and **real cards now sort
ahead of tokens as fodder, the exact reverse of the old policy**, because the
card comes back and the token does not.

| flip, 4,000 paired games, T20 | win rate |
|---|---|
| the fodder policy | +0.0267 ±0.0067 |
| **the mana reserve** — `main_phase` is greedy and `activations()` runs after it, so the {3} was never there | +0.0075 ±0.0048 |
| **both** | **+0.0343 ±0.0079** |

Deck win rate **0.208 → 0.242**; the ultimate now fires in **39.5% of games**.
The second row is worth reading twice: a fifth of the effect was not the
policy at all, it was that nothing in the engine ever held mana back for an
after-combat ability. That is a shape other engines may share.

**THE REGENERATED TABLE MOVES FOR REASONS YOU CAN READ OFF THE CARDS**, which
is the check that the fix is real rather than merely large: 10 of 64 rows
moved by more than their own old CI half-width, zero already-significant rows
flipped sign, and the movers are exactly the cards the mechanism touches.
**Righteous Valkyrie (+0.0086 → +0.0130, 2.0x its old bar) and Elesh Norn
(+0.0059 → +0.0083), because +2/+2 on an Angel is literally +2 Blood when you
sacrifice it.** Bishop of Wings (2.2x) and Requiem Angel, because they make
Spirit tokens off deaths that now happen. Blood Artist and Zulaport Cutthroat,
because their triggers now fire. Reya Dawnbringer went DOWN (+0.0074 →
+0.0045): she reanimates one creature a turn out of a graveyard the ultimate
now empties, and finality counters keep what it returned out of her pool.

**And the rows that did NOT move are a finding rather than an omission.** The
sac OUTLETS are still flat to negative — Viscera Seer −0.0005, Skullclamp
−0.0013, Vampiric Rites −0.0016, Cartel Aristocrat +0.0011. **The commander is
the only sacrifice outlet this deck needs**, so the redundant ones buy nothing.
That is now a statement about the cards, where the old table's version of it
was a statement about the policy — and it is the same conclusion read off a
table that can finally see the mechanism.

**FINALITY COUNTERS HAD TO BE MODELLED IN THE SAME CHANGE**, or the fix plays
a card the game does not print: the returned creatures come back "with a
finality counter", so the same Angel cannot be fed to a second ultimate. Two
versions of that check passed while proving nothing — the first because after
an ultimate the graveyard is empty so a second cast has nothing to return
either way, the second because it ran out of mana before it ran out of
finality. Both are written up in §0r, because "the check passed" was wrong
twice for reasons that had nothing to do with the mechanism.

### Azusa's land animation: implemented at last, and it is NOT the story

`KNOWN_ISSUES.md` §0s; `diag_azusa_animation.py` is the evidence.

Four effects, of which **one** was implemented as animation at all. Sylvan
Awakening was a turn-scoped flag whose lands attacked as fabricated 2/2s that
were never on the battlefield — so attacking with them tapped nothing and the
same lands still paid for the postcombat main phase. Rude Awakening was its
untap mode only: no animate mode, no entwine. Nissa, Worldwaker had no
abilities at all. And Nissa, Vastwood Seer never transformed, so her whole
back face was unreachable in a deck that hits seven lands on turn five.

| flip, 4,000 paired games, T20, cumulative | win rate |
|---|---|
| `land_animation` — a real continuous effect, and attacking taps it | +0.0003 ±0.0008 |
| `animated_lands_block` — Sylvan lasts until YOUR NEXT TURN, so they block | +0.0013 ±0.0011 |
| `rude_awakening_modes` — the animate mode and the entwine | −0.0008 ±0.0019 |
| **`planeswalker_abilities` — both Nissas** | **+0.0210 ±0.0068** |
| **all four** | **+0.0217 ±0.0071** |

**THE PILLAR IS REAL AND IT IS NEARLY A BLANK. THE TWO NISSAS ARE NOT.** All
three animation fixes together sit inside their own bars — and that is now a
RESULT rather than an absence, which is the entire point of doing the work.
The mechanism is legible: the animation is worth **9.24 marginal damage a
game** in a deck whose damage runs into the thousands, because Scute Swarm's
doubling dwarfs it. **This deck does not need more damage. The animation sells
it the one thing it already has most of.**

The Nissas sell it what it is short of, and this is the land-sequencing
finding arriving from a second direction: **+1.29 landfall triggers and +0.36
lands played a game.** The corrected table already said this deck is
CARD-limited rather than drop-limited; Nissa, Sage Animist's +1 is a card or a
free land every single turn, and that is why she scores where three land
animations do not.

**"Untested, not disproved" was the right thing to have written down.** It was
also worth 0.022 win rate to settle, and almost none of it came from the card
the note was about.

**WHAT THE REGENERATED TABLE DID, which is the check that the work was
targeted: 3 of 58 rows moved by more than their own old CI half-width, and
they are the three cards whose implementation changed.**

| card | old | new | vs its own old bar |
|---|---|---|---|
| Nissa, Vastwood Seer // Sage Animist | +0.0039 | **+0.0215** | 6.1x |
| Nissa, Worldwaker | −0.0001 (`FLIP`) | **+0.0061** (`win`) | 4.4x |
| Sylvan Awakening | +0.0021 | +0.0048 | 1.9x |

Zero sign flips among rows that were already significant, and Rude Awakening
(+0.0019 → +0.0046) did not move by more than its own bar. **Nissa, Vastwood
Seer is now a top-five card in the deck** — behind Scute Swarm (+0.0328),
Rampaging Baloths (+0.0309), Avenger of Zendikar (+0.0281) and Horn of Greed
(+0.0277) — where the previous table had her as an ordinary +0.0039. Both
Awakenings are now *significant* and *small*, which is the shape you want from
a mechanism that is real and does not matter much.

### Planeswalker loyalty exists now, and it is the third checked name set

`PLANESWALKERS` holds starting loyalty; `Permanent.counters` holds the current
value, so no field was added to a dataclass five other engines share.
`check_planeswalker_coverage()` raises at import if a Planeswalker in the deck
has no entry — the §0q rule applied in the same change, because a walker
missing from that table enters at zero loyalty and does nothing, silently,
which is the exact state both Nissas were in.

**Nissa, Worldwaker moved from `KNOWN_BLIND` to `SCRIPTED_AZUSA`** in the same
commit. Her old entry read "planeswalker activated abilities — nothing in this
project tracks loyalty". That stopped being true, and leaving it would have
printed an implemented card under MODEL-BLIND — §0q's first instance verbatim,
for the third time.

### One shared-code change, and the check that it moved nothing else

`opponents.combat_share` now counts blockers through `your_creatures(g)`,
which asks the engine `counts_as_creature` when it defines one. Animated lands
are blockers; the other five engines define no such hook and get the identical
expression they always had. **Deliberately NOT named `is_creature_now`**:
`karlov.is_creature_now(g, card)` is a module-level function with a different
signature, and a `getattr` hook sharing that name is a silent failure waiting
for whoever turns karlov's into a method.

**CHECKED, NOT ARGUED**, because this file records one occasion when the
argument was right about one change and wrong about another in the same
commit. `check_unchanged_decks.py` is that check, made repeatable: a git
worktree at the previous commit runs the same seeds through both versions of
all six decks and diffs every metric exactly.

    rendmaw, lorehold, karlov, tivit    BIT-IDENTICAL on all 8 metrics
    shilgengar, azusa                   moved -- their own engines changed

So only two of the six tables needed regenerating, and all six fingerprints
moved anyway because `opponents.py` is shared. That gap between "the
fingerprint moved" and "the numbers moved" is exactly what the tool is for.

---

## 2026-09-07: AZUSA WAS PLAYING ITS LANDS WRONG, and it was worth 0.074 win rate

Four separate defects in one place — `land_step` ran ONCE, before any spell
resolved, and chose lands with `max(options, key=mv)`. Every land has mana
value 0, so that key is constant, `max` returns the first option, and
`playable_lands` builds the hand first. Measured with `diag_azusa_lands.py`:

| | before | after |
|---|---|---|
| zone priority | hand-first ALWAYS | library → graveyard → hand |
| top-enabler resolved too late to matter | 32.5% | 10.4% |
| Lotus Cobra too late to see a drop | 51.1% | 35.0% |
| turns ending with a wasted drop | 12.8% (2.25/game) | 1.0% (0.17/game) |
| **land drops on the turn AZUSA resolves** | **1.08** | **3.10** |

**The commander's own case was the worst of them** and was not on anyone's
list: `land_drops_for_turn()` reads `commander_cast`, and land_step ran before
the commander was ever cast, so Azusa granted nothing on the turn she landed.

**Deck win rate 0.205 → 0.279 at T20** (0.038 → 0.074 at T10). That is a
bigger move than any single card in the table — the deck was losing more to
its own sequencing than to any card choice in it.

Four changes, in `edhmc/azusa.py`:

1. `choose_land()` replaces the mv sort. Library → graveyard → hand, and
   within a zone a fetch outranks a plain land (two landfall triggers, not
   one).
2. **The reroll line is modelled.** With top-of-library access live and the
   top card NOT a land, a FETCH IN THE GRAVEYARD outranks everything: cracking
   it searches and then SHUFFLES, re-rolling a dead top card into a fresh
   look, at no card cost because the fetch is already in the yard — plus two
   landfall triggers and a Titania trigger for one drop. It correctly declines
   when the top IS a land (take the free land instead). Fires ~1.15 times a
   game. Unit-tested on all four branches in `diag_azusa_lands.py`.
3. `main_phase(enablers_only=True)` runs before the drops and **again between
   them**, because a one-shot pre-land phase cannot cast a two-mana Lotus
   Cobra on turn two — the mana for it comes from the land drop itself. A
   second `land_step()` after combat mirrors `engine.py`'s two `play_land`
   calls.
4. `crack_fetch` shuffles, in rules order (search → battlefield → shuffle →
   landfall trigger).

**THE SHUFFLE NEARLY BROKE COMMON RANDOM NUMBERS, which would have been much
worse than the bug it fixes.** Across every engine in this project `self.rng`
is touched only for the opening shuffle and mulligans. A mid-game shuffle
drawing from it would give decks A and B different library orders the moment
they diverged and decorrelate every later draw — the exact failure
`opponents.py`'s design note is about. The seeds are therefore PRE-ROLLED from
a dedicated stream and indexed by shuffle count, so the Nth shuffle in both
branches applies the same index permutation, which is the property that makes
the opening shuffle CRN-safe. Verified: A/A control still exactly `+0.00`, and
on a real swap (Lotus Cobra vs a blank, n=4,000) CRN is still worth 6.5x on
damage, 9.8x on win rate and 24.7x on landfall triggers.

### And the corrected finding: this deck is LAND-SUPPLY limited, not drop limited

The reason Exploration is still worth nothing while Courser and Crucible are
worth a lot, traced rather than asserted:

    land drops GRANTED per turn   2.77
    land drops USED per turn      1.33   (48.1% utilisation)
    turns with an unused drop and NO land anywhere to play   57.9%

Azusa already grants more drops than the deck can feed. Put plainly: the deck
is allowed roughly three land drops a turn and draws **one card** a turn, so
the binding constraint is CARDS, not permission. A card that adds a FOURTH
drop does nothing on the 58% of turns where the third one is already going
begging — so Exploration (+0.0023, inside its bar) and Wayward Swordtooth
(+0.0030) are near-blanks.

Everything that scores well attacks the card constraint instead, and the
ranking falls straight out of that one idea:

- **more PLACES to find lands** — Courser +0.0177, Augur +0.0144, Oracle
  +0.0143, Excavator +0.0131, Crucible +0.0101. The graveyard and the top of
  the library are extra card sources that do not cost you a draw. This is why
  they roughly doubled the moment the sequencing let them be used.
- **turning drops back INTO cards** — Horn of Greed +0.0151 → **+0.0289**,
  now the #2 card in the deck. It draws a card per land played, which feeds
  the exact resource that ran out. Tireless Tracker (+0.0201) and Seer's
  Sundial (+0.0144) are the same effect at a slower rate.

A mono-green ramp deck with multiple drops a turn is card-limited almost by
construction, and this table is that fact measured.

**That is the deckbuilding statement to act on, and it is the opposite of the
obvious one for a deck whose commander reads "play two additional lands."**

---

## 2026-09-07: first ablation tables for shilgengar and azusa

> **BOTH TABLES IN THIS SECTION ARE VOID, superseded later the same day.**
> Shilgengar's engine never fired its commander's ability (KNOWN_ISSUES.md
> 0r) and Azusa's had one of its four land animations implemented and
> neither Nissa (0s). Both are regenerated. The section is kept because
> the REASONING in it is still how these tables should be read -- and
> because the paragraph below about the aristocrats package being starved
> by its own policy is the note that led to the fix.

Both at the common N=15,000 and horizons 10,20, so they are comparable
row-for-row with the other four. Baseline win rate at T20: **shilgengar
0.209, azusa 0.205** — below rendmaw (0.307), tivit (0.397) and karlov
(0.455), which is what "least tuned" looks like from the outside. Noise
floors ±0.0019 and ±0.0022.

**THE FIRST FULL-SIZE RUN FOUND A CRASH, NOT A FINDING.** `azusa.wave()`
(Genesis Wave) removed cards from the library one at a time while
`land_entered` could fire Seer's Sundial, which draws, which pops the library
out from under the loop — `ValueError: x not in list` after ~1.8M games had
already run for the other deck. The cards now all leave the library before
any ETB resolves, which is also what the card actually does. The same
interleaved shape existed in `shilgengar_ultimate` and was NOT reachable
(nothing between those removals touches the graveyard); it was hardened
anyway, and the claim that this was behaviour-neutral is backed by
regenerating the whole shilgengar table and diffing it **byte for byte**,
not by argument.

### shilgengar: the Angels carry it and the aristocrats package does not

| tier | cards |
|---|---|
| top, and a real gap below them | Archangel of Thune (**+0.0268**), Massacre Wurm (+0.0242), Lyra Dawnbringer (+0.0230) |
| next | Avacyn (+0.0101), Righteous Valkyrie (+0.0086), Requiem Angel (+0.0081) |
| tests NEGATIVE or flat | Vampiric Rites (−0.0019, significant), Skullclamp (−0.0011), Pitiless Plunderer (−0.0009), Viscera Seer (−0.0009), Blood Artist (−0.0008), Black Market Connections (**−0.0027**) |

The top three are 6x the noise floor clear of the fourth card, so that is a
meaningful SET (not an order). All three are lifegain/anthem Angels; none of
them sacrifices anything.

**DO NOT READ THE NEGATIVE ARISTOCRATS ROWS AS A CUT LIST.**
`aristocrats_step` only ever sacrifices worthless 1/1 Spirit tokens, never a
real card — a policy chosen deliberately and documented in
`edhmc/shilgengar.py` — and Spirit tokens only exist once an Angel has
already died. So the sac engine is starved by construction: `blood_made`
averages **0.13 a game** and **the commander's six-Blood mass-reanimation
ultimate fired ZERO times in 3,000 games.** The deck's namesake ability is
currently untested rather than tested-and-found-wanting. That is the first
thing to fix about this engine, and until it is fixed these rows are a fact
about the policy at least as much as about the cards.

> **FIXED later the same day, and this paragraph is why.** The policy now
> feeds real Angels to the ability whenever that completes the ultimate in the
> same turn, which is a loan rather than a cost because the ultimate returns
> the Angel it was paid with. Worth **+0.0343 win rate**, and the rows above
> are void -- see the section at the top of this file and KNOWN_ISSUES.md 0r.
> Note what the regenerated table did NOT do: the sac OUTLETS (Viscera Seer,
> Vampiric Rites, Cartel Aristocrat, Skullclamp) are still flat to negative,
> because the commander is the only outlet the deck needs. What moved is the
> death-trigger PAYOFFS and, best of all, the TOUGHNESS BUFFS -- Righteous
> Valkyrie 2.0x its own old error bar and Elesh Norn 1.1x, because +2/+2 on an
> Angel is literally +2 Blood when you sacrifice it. A ranking that moves for
> a reason you can read off the card is the check that the fix is real.

**Two proxy/objective disagreements, both the right way round.** Damn is
−1.17 damage at T10 and **+0.0061 win rate**; Wrath of God −1.14 and
+0.0043. A wrath costs you damage and wins you games. Smothering Tithe is
−0.59 damage and +0.0041 win. Follow win rate.

**A knob result, said out loud.** Revel in Riches sits in the MODEL-BLIND
table and is the only card there that is not near zero (+0.0063 ±0.0019).
Traced: its Treasure clause is unmodelled, but its ten-Treasure ALTERNATE WIN
is live and fires off Treasures other cards made. It resolves in 12.1% of
games and wins via that route in 0.83% of all games — and in **33 of 33** of
those wins Smothering Tithe was on the battlefield. `shilgengar.upkeep` hands
Tithe one Treasure per living opponent per turn on the assumption opponents
never pay the {2}. Make them pay sometimes and this line gets much worse.

### azusa: read the win-rate column and nothing else

**THE DAMAGE COLUMNS ARE UNUSABLE.** Scute Swarm's landfall doubling gives
this deck a far heavier damage tail than any other — CIs of ±278 against
point estimates of the same order — and **13 rows carry a FLIP signal that is
pure damage noise**, not a horizon effect. Same situation as tivit, one step
worse. Win rate is an order of magnitude tighter.

| tier | cards |
|---|---|
| the deck | Scute Swarm (**+0.0261**), Avenger of Zendikar (+0.0249), Rampaging Baloths (+0.0233) |
| next | Horn of Greed (+0.0151), Genesis Wave (+0.0137), Tireless Tracker (+0.0131), Ulamog (+0.0129), Courser of Kruphix (+0.0117) |
| unmeasured (`--`) | Perilous Forays (+0.0010), Yavimaya Elder (−0.0003) |

~~**THE PAYOFFS BEAT THE ENABLERS, AND IT IS NOT CLOSE.**~~
> **HALF RETRACTED 2026-09-07, later the same day — see the land-sequencing
> section below.** The claim was measured on an engine that spent its land
> drops before any spell resolved, which denied every enabler its first turn
> of value. On the corrected engine the ZONE enablers roughly double
> (Augur of Autumn +0.0065 → **+0.0144**, Oracle of Mul Daya +0.0077 →
> **+0.0143**, Ramunap Excavator +0.0074 → **+0.0131**, Crucible of Worlds
> +0.0060 → **+0.0101**, Courser of Kruphix +0.0117 → **+0.0177**) and the
> claim does not survive for them. It DOES survive, and gets sharper, for the
> drop-COUNT enablers: Exploration +0.0021 → **+0.0023 and still inside its
> own bar**, Wayward Swordtooth +0.0056 → **+0.0030**. The original framing
> was too coarse because it lumped the two kinds together.

**Damage and win rate point in opposite directions at the top**, and the
mechanism is game length: Avenger of Zendikar is −6.1 damage at T20 and
+0.0249 win; Rampaging Baloths −20.1 and +0.0233; Ulamog −194 and +0.0129.
They end games sooner, so less total damage accumulates. Follow win rate.

**"Land animation" is barely modelled and its rows say so.** Sylvan Awakening
+0.0017 and Rude Awakening +0.0019, both inside or at their bars. Only one of
the deck's three animation effects is implemented as animation at all
(`sylvan_awakening`); Rude Awakening is modelled as its untap mode and Nissa,
Worldwaker's abilities are not modelled. This pillar of the deck is untested,
not disproved.

**The blind table is the check that the classification is right** — every row
in it is at or near zero except the two noted above.

---

## State as of 2026-09-08 — SUPERSEDED, see `CLAUDE.md`

> **[2026-09-09] RETITLED.** This section was headed "Current state — READ THIS
> BEFORE TRUSTING ANY DOC" while it lived in `CLAUDE.md`. It is no longer the
> current state and a heading that says otherwise inside an archive is the
> exact failure this section's own closing paragraph describes. The live
> current state is in `CLAUDE.md`; everything below is kept as provenance for
> the numbers quoted around it.
>
> It also predates the combat split (`KNOWN_ISSUES.md` §0v, 2026-09-08), which
> regenerated all six ablation tables — so every table this section calls
> current has since been replaced.

Verified 2026-09-03 after the oracle-text audit; deck table updated 2026-09-07.

| deck | module | spreadsheet | status |
|---|---|---|---|
| Rendmaw, Creaking Nest | `rendmaw_v12.py` | v12 `.xlsx` | agrees |
| Lorehold, the Historian | `lorehold_v16.py` | v16 `.xlsx` | agrees |
| Karlov of the Ghost Council | `karlov_v2.py` | v2 `.xlsx` | agrees |
| Tivit, Seller of Secrets | `tivit_v1.py` | v1 `.xlsx` | agrees |
| Shilgengar, Sire of Famine | `shilgengar_v1.py` | v1 `.xlsx` | agrees |
| Azusa, Lost but Seeking | `azusa_v1.py` | none — submitted as a table | n/a |

**2026-09-07 (later the same day): a sixth deck — Azusa, Lost but Seeking.**
Submitted as a plain decklist table, not a spreadsheet — there is no `.xlsx`
for this one, so the module (`edhmc/decks/azusa_v1.py`) IS the system of
record until one exists. **The submitted list was 99 cards, not 100** —
counted programmatically before writing anything — and a 21st Forest was
added to reach the legal count; flagged in the module docstring in case a
different 100th card was intended. Two submitted mana values were wrong
against Scryfall and are corrected in the module: Avenger of Zendikar is
{5}{G}{G} (MV 7, not 8) and Lotus Cobra is {1}{G} (MV 2, not 3).

Landfall, extra land drops, and a fetch-land-as-two-landfall-triggers
mechanic are all real engine code in `edhmc/azusa.py` — the last one is worth
reading if you extend this deck, since it is the same class of "a doubled
trigger, modelled as one" correction this project's Blood Artist and Elas
il-Kor fixes were about. Scute Swarm's landfall-doubling is implemented
directly and can produce very large damage outliers (mean damage over a batch
run was in the hundreds, occasionally much higher) — checked against
`validate.py` and it is not a harness leak, just a genuinely swingy card in a
deck built to go wide fast. Two Planeswalkers (Nissa, Worldwaker and the
transformed back of Nissa, Vastwood Seer) have no activated abilities
modelled — nothing else in this project tracks loyalty, and this seemed like
the wrong card to be the first. `validate.py` is clean and `audit_cards.py` is
0 ERR across all six decks. Least tuned of the six; nothing is staged.

**2026-09-07: a fifth deck — Shilgengar, Sire of Famine.** Its spreadsheet had
been in the repo since 2026-09-03 with no engine; `edhmc/shilgengar.py` and
`edhmc/decks/shilgengar_v1.py` are new. This is the LEAST TUNED of the five —
a first-pass spreadsheet, not a list that has been through ablation — and its
own docstrings say so at every judgement call (a token-only sacrifice policy,
Elesh Norn's team-buff-only implementation, Avacyn's protection against
opponent-sourced `destroy()` only, Massacre Wurm's ETB approximated against an
opponent board that is a float, not real permanents). Six of the spreadsheet's
mana values were wrong against Scryfall and are corrected in the module, not
the sheet (see `shilgengar_v1.py`'s docstring). `validate.py` is clean
(`blood_made`, `creatures_sacrificed`, `damage`, all `+0.00`) and
`audit_cards.py` is 0 ERR across all five decks. Nothing is staged against it
yet — `python ablation.py shilgengar <n> <turns>` is the next step, same as it
was for the other four when they were new.

**Also fixed while adding it:** `validate.py` never had a Karlov A/A control
block — four decks existed but only three engines were checked. It now checks
all five.

**And a structural fix, in `edhmc/decks/__init__.py`:** `audit_cards.py` and
`tag_flying.py` used to name the four decks by hand in a dict, which is the
exact shape of bug this project has been bitten by twice before (a hand-
written registry that a later deck or card change forgets to update — see
"Hazard: adding a card to a deck is TWO edits" below). `discover_current_decks()`
walks `edhmc/decks/` for any `<name>_v<N>.py` exposing `build()` and resolves
each name to its highest version, so a sixth deck gets Scryfall-checked and
evasion-tagged automatically, with nothing to remember. `ablation.py`'s
`SCRIPTED_*`/`KNOWN_BLIND` sets, `validate.py`'s A/A legs, `pending.py`'s
per-deck candidate catalog, and `cache_manifest.py`'s fingerprints are
deliberately NOT auto-discovered — each needs a real decision a script cannot
make for itself.

**UPDATED 2026-09-06.** Karlov's three changes are COMMITTED on all three legs
— hence `karlov_v2.py` and the v2 `.xlsx`, reconciled card for card. **THREE
changes remain staged** and are held back deliberately for review, with the
ledger as their only leg: Rendmaw's Idol of Oblivion -> Cauldron of Essence,
Lorehold's Scroll Rack -> Sunbird's Invocation, and Lorehold's Penance ->
Caldera Pyremaw. `python -m edhmc.pending` is the check and is the only
trustworthy statement of what is staged; `DECK_CHANGES.md` is the summary.

(This paragraph said TWO until 2026-09-06 and named only the first pair. The
Caldera staging happened on 2026-09-05 and is written up 500 lines further down
this same file, which is exactly how a doc goes stale: the summary at the top and
the session note at the bottom were edited by different sessions.)

Note for the Karlov v2 spreadsheet: the Dashboard's 34 formulas were hard-bounded
to `Decklist!...87`, and the list is now 88 rows. openpyxl does not rewrite
formula ranges on insert, so every metric would have silently dropped the last
card. All 31 affected formulas were rebounded to row 150 — generous on purpose,
so the next deck change cannot break them either.

`validate.py` is clean: `+0.00` on **all nine across three engines**,
`corr(A,B) = 0.9053` as of 2026-09-06 (0.9069 before the Erebos work, 0.9045
before the low-stakes fixes, 0.8927 before evasion, 0.8929 on the retired pod
v1). CRN is worth ~10x the games.

**The correlation used to be 0.9109.** It fell because Rendmaw's commander now
hands every opponent a goaded Bird, which changes when games end. Nothing is
leaking — the A/A control is still exactly `+0.00`. CRN is worth ~9x rather
than ~11x.

### Every card has been checked against oracle text

2026-09-03: all 207 nonland cards across the three decks were checked against
Scryfall. **52 had a wrong cost, power, toughness, type line or name**, and
~22 had behaviour that did not match their text. See `ORACLE_AUDIT_KARLOV.md`,
`ORACLE_AUDIT_RENDMAW.md` and `ORACLE_AUDIT_LOREHOLD.md` — each carries a
STATUS block listing what is fixed and what is still open.

> **RE-VERIFIED 2026-09-05 with `audit_cards.py`: 0 data errors across 289 card
> slots / 269 distinct names.** None of the 52 have regressed. What remains is
> behavioural — see the 2026-09-05 re-verification section below.

Consequences worth carrying forward:

- **Every ablation table predating this is void.** `ablation_karlov.txt`,
  `ablation_rendmaw.txt` and `ablation_lorehold.txt` were all measured against
  the uncorrected engine. Regenerate before reading any of them.
  **All four tables are CURRENT as of 2026-09-06** — lorehold and tivit at the
  deck changes, rendmaw and karlov at the engine fixes, and all four re-measured
  at **N=15,000**. The tivit table is no longer the odd one out at N=2000; every
  deck is now on the same scale and comparable row-for-row. Each table prints
  its own N and its own measured noise floor in the header, so this paragraph is
  no longer the only place that fact lives.
  **REGENERATED A SECOND TIME on 2026-09-06** after the ablation BLANK was
  fixed (`KNOWN_ISSUES.md` §0j) and Ephemerate was fixed (§0k). Every table
  produced before that — including the N=15,000 set from earlier the same day —
  is void. The new caches carry a `_medblank` suffix; the old files keep their
  unsuffixed names and are kept as provenance only. **Do not resume onto one.**
  **REGENERATED A THIRD TIME on 2026-09-06, but only TWO of the four**, for the
  Erebos correction (§0l, rendmaw) and the extra-turn correction (§0m, tivit).
  `engine.py` is in every deck's fingerprint, so **all four fingerprints moved
  and only two decks' numbers did** — and that was CHECKED rather than argued: a
  git worktree at the previous commit ran all four baselines on the same seeds
  at both horizons, and karlov and lorehold came back **bit-identical** on every
  metric while rendmaw and tivit did not. Their caches and tables stand. This is
  the third time "this engine is independent" has had to be settled per change
  rather than once, and the first time the answer was yes for half the decks and
  no for the other half in the same commit.
- **Correcting Karlov made the deck look worse, not better** (win rate
  −0.0163 ±0.0139). The old numbers were inflated by phantom lifegain triggers
  and by Well of Lost Dreams / Dawn of Hope drawing cards for free.
- **A docstring claiming a correction is not evidence of one.** Both
  `lorehold_v15.py` ("where a card's real cost differs, the real cost is
  used") and `karlov_v1.py` ("the spreadsheet already corrected Damn and
  Fracture to MV 3") documented their own errors as deliberate. The first was
  wrong for 20 cards; the second was wrong in both directions.

### All five changes are committed

`pending.py` previously described the five 2026-09-02 changes as staged and
"not yet written to the .xlsx files", which was backwards — the spreadsheets
carried them and the modules did not. All five are now applied to the modules
(hence `lorehold_v16.py` and `rendmaw_v12.py`) and recorded in `COMMITTED`.

Rendmaw's Skullclamp → March of the World Ooze was **re-measured on the
corrected engine before committing**, since its original evidence predated the
oracle audit and both cards were touched by it: 6,000 paired games, damage
+3.02 [+2.57, +3.48] and win rate +0.0077 [+0.0053, +0.0101] at 10 turns;
+2.79 and +0.0018 (inside its bar) at 20. Sign and rank survive the horizon
range and the numbers land within a rounding error of the original. The
`Change` dataclass now has a `reverified` field carrying that.

Note that `validate.py`'s "real comparison" now runs in the other direction —
March is in the deck, so it swaps out to the cut `SKULLCLAMP` constant kept in
`rendmaw_v12.py`. The A/A control moved to March for the same reason.

Lost work from the 2026-09-03 session that still does not exist in any commit:

- `engine.choose_mode` and per-card `prefer`/`fallback` alternative-cost modes
- flying/reach evasion in `opponents.damage_through` — **still missing**, and
  now load-bearing, since Rendmaw's Birds and Karlov's fliers both depend on it
- Storm Herd's X reading the real life total (still `script="storm_herd"`)
- `COMMITTED_CHANGES.md`, `audit_cards.py`, `tag_flying.py`
- `KNOWN_ISSUES.md` items 1a and 1c

(The "five inert Karlov card implementations" are done: Radiant Fountain,
Pristine Talisman, Aetherflux Reservoir, Serra Ascendant and Cosmos Elixir all
work now.)

`README.md` is trustworthy on methodology, stale on file lists and every number
it quotes. `PROJECT_CONTEXT.md` and `PENDING_CHANGES.md` predate all of this
and still name `lorehold_v15.py`.

### Ablation tables are regenerated at two horizons

As of 2026-09-03 all three tables are run at `10,20` rather than a single
`20`. The pod's clock ends games around turn 12, so those two bracket it, and
a second horizon is what turns on the `FLIP` signal — a card whose sign does
not survive the range is flagged rather than ranked. Regenerate with:

```bash
./regen_tables.sh                      # all four decks at N=15000, ~23 min
python ablation.py karlov   15000 10,20   # or one deck at a time
python ablation.py rendmaw  15000 10,20
python ablation.py lorehold 15000 10,20
python ablation.py tivit    15000 10,20
```

**N is part of the identity of a table.** It is in the cache key, it is printed
in the table's header, and `regen_tables.sh` — which overwrites
`ablation_<deck>.txt` — carries it in one variable. Changing it in one place
and not the others silently replaces the committed tables with less precise
ones. See the N=15,000 section below for why that number.

`ABLATE_BUDGET` (seconds, default 240) caps one invocation; the run caches
after every card and resumes, so a small budget just means more invocations.
`ABLATE_PROCS` sets the worker count and defaults to every core.

### 2026-09-04: nineteen candidates measured, and a harness bug

`CANDIDATES_2026-09-04.md` has the full write-up (two batches, nineteen cards).
Three things from it matter beyond the cards themselves:

- **`candidates.py`'s blank did not match `ablation.py`'s blank**, so the two
  tables were not on the same scale — which is the only thing that makes
  "compare the candidate to your weakest card" a valid decision rule.
  `ablation.py` blanks to a single type line; `candidates.py` copied the whole
  one, which for Rendmaw cancels the commander trigger. Fixed. Any candidate
  number produced before 2026-09-04 is on the wrong scale for Rendmaw.
- **`Card.indestructible` now exists** and is priced by `cfg["destroy_share"]`
  (default 0.60, the assumed share of pod interaction that is literally
  "destroy"). It is the first thing in the model that distinguishes kinds of
  removal. No card in any committed list has it, so it is inert; it exists
  because Heliod cannot be evaluated without it.
- Six candidates needed new engine behaviour and the mechanism counters to
  trace it (`sunbird_casts`, `escape_casts`, `heliod_counters`,
  `cauldron_reanimations`, `tenacity_returns`, …). `validate.py` is still
  `+0.00` on all six with `corr = 0.8929`, so the three ablation tables above
  are still valid despite the engine edits.

**Five swaps are STAGED** in `pending.py` (module leg only — the `.xlsx` files
do NOT yet carry them, so `CHANGES` is no longer empty and the three legs no
longer agree):

| deck | out | in | win T10 | win T20 |
|---|---|---|---|---|
| karlov | Swamp | Starscape Cleric | +0.0353 | +0.0480 |
| karlov | Whispersilk Cloak | Enduring Tenacity | (measured as the 2-for-2 above) | |
| rendmaw | Ornithopter of Paradise | Cauldron of Essence | +0.0025 | +0.0158 |
| karlov | Lightning Greaves | Exemplar of Light | +0.0397 | +0.0617 |
| lorehold | Scroll Rack | Sunbird's Invocation | +0.0077 | +0.0215 |

The three Karlov rows were measured together as a 3-for-3. Each was screened against a blank and then re-measured as the REAL swap with
`run_swaps_0904.py`. The other eight candidates were rejected.

**`build_pending()` now returns different lists than `module.build()`.** Any
new ablation run picks the staged changes up; delete the caches first.

### The commander bug is now measured and gated

`opponents.resolve_own_wipe` removed your commander without returning it to the
command zone, so `commander_cast` stayed `True` and it was never recast — every
self-wipe in every deck is over-penalised by roughly 1 damage, and for Karlov's
Damn by most of its win-rate penalty. Now gated behind
`cfg["own_wipe_commander_returns"]`, **defaulting to the old wrong behaviour**
so the three ablation tables stay valid. Flipping the default is one line and
invalidates all three. Numbers in `CANDIDATES_2026-09-04.md`.

### 2026-09-04: LIFE DOES NOT DECIDE GAMES — read this before valuing any lifegain

> **[2026-09-09] REVERSED LATER THE SAME DAY, and the heading is kept as
> written.** Pod v3 (two sections down) made your life total load-bearing:
> the life-share of losses went from 0.00 in all three decks to 0.32 / 0.43 /
> 0.20, and `KNOWN_ISSUES.md` §6b records the reversal. The consequences
> listed below — lifelink buys nothing, Invincible Hymn is a blank — are
> **false under the current default pod**. The section stays because the
> measurement that produced it was correct and the `loss_route` metric it
> added is still how the question is answered.

A `loss_route` metric was added to `opponents.py`. Measured over 2,000-2,500
games per cell:

| deck | loss rate T10 / T20 | ground down on life | opponent's clock |
|---|---|---|---|
| rendmaw | 0.260 / 0.703 | 0.00 | **1.00** |
| lorehold | 0.196 / 0.782 | 0.00 | **1.00** |
| karlov | 0.228 / 0.602 | 0.00 | **1.00** |

**Every loss in all three decks at both horizons is an opponent's clock**, which
is threat-weighted and never reads your life total. This is BY DESIGN and not a
close race: disable the clocks and incidental damage kills you in 0.4%
(rendmaw) / 0.6% (lorehold) / 0.0% (karlov) of games by turn 20, and 2.9% by
turn 30. The opponents' board is a float capped at 7 chipping for
`creatures * 0.45 * your_share`; it was never calibrated to kill anyone, and the
clock is the abstraction standing in for "an opponent actually wins".

(Do not cite mean final life as evidence here — `resolve_clocks` sets
`your_life = 0` when it kills you, so the mean is an artifact of the clock, not
of the grind. An earlier version of this note made that mistake.)

Consequences:

- **Lifelink and lifegain buy nothing defensively.** They are worth something
  only where a card *reads* the life: Karlov's triggers, Serra Ascendant's 30,
  Felidar Sovereign's 40, Aetherflux's 50.
- **Any card whose job is a bigger life total is MODEL-BLIND.** Invincible Hymn
  measured as an exact blank for this reason.
- **Any card whose drawback is losing life gets that drawback for free.** Dark
  Confidant's number is a ceiling, and knowingly so.
- A `Card.lifelink` comment in `engine.py` claimed the opposite before this was
  measured. It has been corrected.

### POD_V2 - opt-in pod where life is load-bearing (2026-09-04)

`edhmc.experiment.POD_V2` = `{"combat_targeting": "open",
"incidental_rate": 1.0, "clock_shift": 2}`. Use as
`dict(DEFAULT_CFG, **POD_V2)`. **Defaulted OFF** - `validate.py` still prints
`+0.00` / `corr 0.8929`, and every existing number reproduces untouched.

Two changes, both in `opponents.py`:

1. **`combat_share()` replaces `your_share()` for COMBAT only.** The old code
   was backwards: combat damage was threat-weighted, so developing a board made
   you take *more* attacks. Creatures swing at whoever cannot block. Removal
   stays threat-weighted, which was always right.
2. **`clock_shift` delays the deus ex machina**, paying back the lethality that
   combat now supplies. Raising `incidental_rate` alone stacks a second kill
   mechanism instead of moving kills between them, and craters every win rate.

Fitted with `fit_pod.py` over a 25-point grid. Its mechanical best is (1.2, 4);
**that was NOT taken** because its target - a 0.65 life-share of losses - is a
number I invented. No survey data on EDH elimination causes exists that I could
find. Game length IS anchored: Command Zone, 100+ games, mean turn 10.29, 70%
between 8 and 12. Both v1 and v2 run ~12-13, a pre-existing gap.

Effect: life-share of losses goes 0.00/0.00/0.00 to 0.31/0.51/0.21
(rendmaw/lorehold/karlov) at near-identical win rates. **It now varies by
deck**, which is the point - Lorehold has 11 creatures and gets attacked.

All five staged swaps were re-measured under it and all five hold; see the
`reverified` fields. One downgrade: Rendmaw's Cauldron swap is now inside its
error bar at 10 turns and stands on the 20-turn result alone.

Payoff: **Invincible Hymn went from an exact blank (-0.0007 win) to +0.0097
+-0.0041.** Cards whose job is a life total are evaluable for the first time.

### POD v3 is the DEFAULT as of 2026-09-04 - every earlier table is void

`DEFAULT_CFG` now carries `combat_targeting="open"`, `incidental_rate=1.0`,
`clock_shift=2`, `archetypes=True`. `experiment.POD_V1` restores the old pod
exactly if you need to reproduce an earlier number.

`validate.py` is still `+0.00` on all six; `corr(A,B)` 0.8929 -> 0.8927, CRN
still worth ~9x. **All three ablation tables were regenerated against this pod
and every table dated before 2026-09-04 is void.**

Three changes, all in `opponents.py`:

1. **`combat_share()` replaces `your_share()` for COMBAT only.** The old code
   was backwards - combat damage was threat-weighted, so developing a board
   made you take *more* attacks. Creatures swing at whoever cannot block.
   Removal stays threat-weighted, which was always right.
2. **`clock_shift`** delays the deus ex machina, paying back the lethality that
   combat now supplies. Raising `incidental_rate` alone stacks a second kill
   mechanism instead of moving kills between them, and craters every win rate.
3. **`ARCHETYPES`** - aggro / midrange / control / combo, one per opponent.
   **Every multiplier is normalised to a weighted mean of exactly 1**, so the
   AVERAGE pod is unchanged by construction and archetypes add variance, not
   difficulty. That is the property that made this adoptable without a second
   recalibration. The raw numbers are judgement (no data on the EDH archetype
   mix was found); `cfg["archetype_weights"]` is the knob.

Effect: life-share of losses goes 0.00/0.00/0.00 to 0.32/0.43/0.20 at
near-identical win rates, and it is now CONDITIONAL - Karlov facing no aggro
decks has a 0.06 life-share, facing three it is 0.79.

**What this changed, and why it was worth doing:** the correct Rendmaw cut. The
Cauldron of Essence swap was staged against Ornithopter of Paradise and decayed
across pod versions (+0.0025 -> +0.0018 -> -0.0015 at ten turns) because
Ornithopter is a 0/2 BODY and Cauldron is not a creature - and blockers now
matter. Controlled test at 20 turns, same card in: cutting noncreature Idol of
Oblivion +0.0135, cutting the 0/2 Ornithopter +0.0088, cutting the 1/2 Dockside
Chef +0.0048. Monotonic. The staging was changed to cut Idol.

### Hazard: adding a card to a deck is TWO edits, not one

`ablation.py`'s `SCRIPTED_RENDMAW` / `SCRIPTED_LOREHOLD` / `SCRIPTED_KARLOV`
are hand-maintained NAME SETS, and membership is a claim that the engine
implements the card's text. They are what splits the output into
MODEL-EVALUATED and MODEL-BLIND. Nothing checks them against the engine.

2026-09-04: all five newly added cards (Starscape Cleric, Enduring Tenacity,
Exemplar of Light, Cauldron of Essence, Sunbird's Invocation) were implemented
in full and then printed under MODEL-BLIND, because the sets were never
updated. The numbers were right; the LABEL was wrong, and the label is the
part that tells you whether a low score means anything. Fixed — but only the
grouping was affected, so re-printing from the cache was enough and no games
were re-simulated.

**So: when you add a card to a deck, update the SCRIPTED set in the same
change.** The reverse also applies — Lightning Greaves and Whispersilk Cloak
were left in `SCRIPTED_KARLOV` after v2 cut them; harmless, but stale.

### The general form: A HAND-MAINTAINED NAME SET IS A CLAIM, AND CLAIMS ROT

This has now bitten three times, in three different files, with the same
shape every time — a list of card names written by hand, and a deck that
moved past it:

| set | what went wrong | when |
|---|---|---|
| `ablation.SCRIPTED_*` | five fully-implemented cards printed as MODEL-BLIND | 2026-09-04 |
| `tag_flying.py`'s deck list | two fliers measured as GROUND creatures | 2026-09-05 |
| `azusa.LAND_ENABLERS` | a landfall card would be deployed AFTER the land drops and score low for no stated reason | caught 2026-09-07 before it bit |

**The fix is not vigilance, it is derivation.** Where the engine itself
already names the cards, derive the set from the engine and check it:

- `ablation.check_scripted_coverage()` raises if a nonland card is in neither
  `SCRIPTED_*` nor `KNOWN_BLIND`.
- `edhmc/decks/__init__.py`'s `discover_current_decks()` removed the
  hand-written deck list from `audit_cards.py` and `tag_flying.py` entirely.
- `azusa.check_land_enabler_coverage()` (2026-09-07) scans the source of
  `land_entered`, `land_drops_for_turn`, `playable_lands` and `land_died` for
  `self.has("...")` / `self.count("...")` and raises at IMPORT if any name it
  finds is missing from `LAND_ENABLERS`. Those four methods ARE the
  definition of "land-relevant", so the set cannot drift from them. It
  currently derives 16 names with no unmatched leftovers, and it was verified
  to actually fail when a name is removed — a check that cannot fail is
  worse than no check, because it reads like assurance.

**When you add a hand-maintained name set, add the check in the same change,
and prove the check fails.** See `KNOWN_ISSUES.md` 0q.

### Evasion and three correctness fixes (2026-09-05)

`validate.py`: `+0.00` on all six, `corr(A,B)` improved 0.8927 -> 0.9045.
**All three ablation tables regenerated again; anything earlier is void.**

1. **FLYING is modelled** (queued item 1, now closed). `damage_through` splits
   attackers into fliers and ground; `flier_block_share` (0.30) is the fraction
   of an abstract board that can catch a flier, and Rendmaw's goaded Birds
   count in full because they demonstrably fly. `goad_block_share` no longer
   has to stand in for evasion.
   **The tags are GENERATED** — `tag_flying.py` reads Scryfall's `keywords`
   array and writes `edhmc/decks/_evasion.py`; the deck `C()` helpers set
   `flying=name in FLYING`, so a card cannot be added untagged. Do NOT match on
   oracle text: reach's reminder text contains the word "flying", and so does
   token-making text. That mistake tagged Longshot, Arasta, The Dawning Archaic
   and Rendmaw itself as fliers. Conditional fliers (Serra Ascendant, Voice of
   the Blessed, Dragon's Rage Channeler) are in `opponents.flying_of()`.
2. **Blood Artist was paid 3x its real drain.** It is "TARGET PLAYER loses 1",
   not "each opponent" — 1 damage and +1 life. The Meathook Massacre gains you
   NO life off your own creatures (that clause is for opponents' creatures).
   Cauldron of Essence was already right.
3. **The own-wipe commander bug is fixed and now default-on.** It was worse
   than first measured: `commander_cast` stayed True, so Lorehold's MIRACLE
   ENGINE kept running with the commander off the battlefield. Baseline
   `mv_cheated` fell 31.0 -> 22.6. `own_wipe_commander_returns=False` restores
   the old behaviour.
4. **`ablation.py` asserts its own classification.** `check_scripted_coverage()`
   raises if a nonland card is in neither `SCRIPTED_*` nor the new explicit
   `KNOWN_BLIND`, and warns on names a cut left behind. This is the guard
   against the labelling bug found earlier the same day.

Evasion reranks rather than uniformly buffing: Starscape Cleric +0.0108 ->
+0.0167 win (joint-best in Karlov), Rendmaw's Bitterblossom to +0.0205 because
its Faeries fly.

### The Library of Leng loop was broken, and two other cards were eating it

Found 2026-09-05 from a question about the deck's actual play pattern. Both
bugs were in `opponent_upkeep_windows`:

1. `set_top()` was called unconditionally right after Library of Leng put a
   card on top, appending ANOTHER card over it — 26% of placements buried. It
   now only fires when Leng placed nothing.
2. `discard_triggers()` resolved BEFORE the miracle window, and Monument to
   Endurance's "draw" mode pops the top of the library — exactly where Leng had
   just put the card. With Monument out, 78% of placements were buried and Leng
   miracles fell 1.98 -> 0.57 a game. Both triggers are yours, so you order
   them: Lorehold's draw resolves first, then Monument's. `discard_triggers()`
   now runs after the miracle window.

Result: burial 26% -> 0%, drawn 73% -> 98%, miracled 31% -> 43% at an average
7.35 MV cheated. Deck mv_cheated 22.6 -> 28.7. Monument to Endurance itself rose
to +2.14 damage / +0.0197 win — it had been competing with what it supports.

**PENANCE AND HIDDEN RETREAT DO NOT HAVE THE BURIAL BUG — they have a worse
one.** 99% of what `set_top` places is drawn, but only 26% can be paid for, so
three quarters of the time the draw step is spent re-drawing a card already in
hand. Penance is the worst card in the deck (-2.95 / -0.0100); adding Hidden
Retreat made the deck worse (win 0.203 -> 0.190). Raising `miracle_reserve`
above 2 makes it worse still — the default is right.

**THE STANDING FINDING: the top-setter package raises mv_cheated AND LOSES
GAMES.** Ablating Library of Leng + Penance + Sensei's Divining Top together is
win rate -0.0190 [-0.0276, -0.0104] with mv_cheated +1.43 [+0.76, +2.10]. This
deck's primary metric and its objective point in opposite directions for these
cards. Follow win rate. Library of Leng itself is the least guilty (mv_cheated
+1.56, win inside its bar) and is not proposed for a cut.

### Top-setter POLICY, not card text, was the problem (2026-09-05, later)

Three more bugs, all in the DECISION to put a card on top rather than in any
card's text. The pilot's objection was the right one: it should be rare to
place a card you cannot miracle, and when you cannot, the correct play is to
not do it and draw normally.

3. **`set_top` gated on the wrong mana pool.** It read the untapped BOARD, but
   the off-turn miracle pays from `float_mana`, which earlier windows have
   already spent. The board reading never drops, so windows 2 and 3 placed
   cards against mana that was gone. `set_top(g, pool=...)` now takes the pool
   that actually pays; `miracle_need(g)` is shared by decision and payment.
4. **Library of Leng had NO affordability gate.** It always redirected the best
   target to the top. The rummage discards either way, so: affordable -> bin
   the best, draw it back, miracle it; NOT affordable -> bin the WORST and draw
   fresh. Redirecting when you cannot pay gets the worst of both.
5. **The value gate skipped free setters.** `set_top_gate` applied only `if
   cost > 0`, and Penance / Hidden Retreat cost a CARD not mana. On your own
   turn nothing forces a discard, so an ungated placement spends the draw step
   re-drawing a card already in hand to cheat as little as one mana.

Library of Leng: miracled 43% -> **80%**, placements 5.34 -> 3.30 (it declines
the bad ones), deck mv_cheated 28.7 -> **31.1**, win 0.205 -> **0.219**.

6. **Galvanoth never saw what the top-setters set up.** It and Radiant
   Scrollwielder read `library[-1]` BEFORE `set_top` ran. The setters are all
   instant-speed, so they now resolve in the opponent's end step, before the
   upkeep triggers — and `set_top` knows Galvanoth casts FREE, so it needs 0
   mana rather than {2} and counts the card's FULL mana value.
   **This did not rescue Galvanoth**: it is cast in only 15.6% of games, on
   turn 9.8, for 0.51 free casts per game it resolves (0.08 overall). Wrong
   ordering AND too slow; only one was fixable.

STANDING RECOMMENDATION: cut Penance (well supported), but find a better
five-drop than Galvanoth. Note the swap got WEAKER after these fixes
(+0.0165 -> +0.0128) because they made Penance less bad.

### 2026-09-05 (later): re-verification — the DATA is clean, the LABELS are not

`validate.py`: `+0.00` on all six, `corr(A,B)` 0.8927 → 0.9045 → **0.9057**.
The three ablation tables are still valid; only Grist's own row moved.

**`audit_cards.py` exists again** (CLAUDE.md listed it as lost). It checks name,
cost, MV, P/T, card types, `is_land`, `tapped`, `produces` and `flying` for all
289 card slots plus every module-level candidate, against Scryfall. It reports
**0 errors**. Run it after any deck edit. The 52 data errors of 2026-09-03 are
fixed and have not regressed; the nine remaining notes are the single-cost
model's known limits, each printing its own reason.

**Card DATA is no longer where the bugs are. The remaining errors are all
CLAIMS ABOUT BEHAVIOUR that nothing checks** — a name in `SCRIPTED_*`, a
generated tag set, a script that reads the wrong zone. Full write-up in
`KNOWN_ISSUES.md` §0. The four that change what to do next:

1. **Grist was a creature on the battlefield.** "As long as Grist ISN'T ON THE
   BATTLEFIELD, it's a 1/1 Insect creature" — so it triggers Rendmaw when
   played and is a bare Planeswalker after. It was attacking, and under March of
   the World Ooze it was a **6/6 attacker**. FIXED via
   `engine.is_battlefield_creature()`, which is the same question `impending` already
   asks for Overlord. Cost: −0.32/−0.39 damage, **win rate unmoved at both
   horizons** (−0.0003, inside its bar). Default-on for that reason.
2. **`tag_flying.py` never tagged candidates.** It walked `build()` only, and
   `flying=name in FLYING` is evaluated at import — so Goldspan Dragon (4/4
   flying haste) and Caldera Pyremaw (3/3 flying) were both **measured as ground
   creatures**. FIXED; no deck card changed, so no table moved. Same shape as the
   2026-09-04 `SCRIPTED_*` bug: a generated set the deck moved past.
3. **Radiant Scrollwielder read the wrong ZONE.** Oracle: "exile an instant or
   sorcery card at random **from your graveyard**"; the engine read
   `library[-1]`. FIXED — and it tripled the card's firings without making it a
   better card, because every one of them is paid for in full. Its number is
   still a floor: "instant and sorcery spells you control have lifelink" is
   unmodelled.
4. **Three cards in `SCRIPTED_LOREHOLD` are not their text**: Apex of Power is
   `draw4` (no exile-and-cast, no "add ten mana of any one color"), Hit the
   Mother Lode is a flat 5 Treasures (no Discover 10), Borrowed Knowledge is
   `draw2` when it is a WHEEL. `check_scripted_coverage()` cannot catch this —
   it verifies every card is CLASSIFIED, not that the classification is TRUE.

### The "lower stakes" fixes — two of the three were not

I filed these as low-stakes. Measured as CFG flips, 6,000 paired games each
(`run_lowstakes.py`), **two of the three move win rate by about a point**:

| fix | deck | win T10 | win T20 |
|---|---|---|---|
| `attack_triggers` | rendmaw | +0.0033 [+0.0018, +0.0050] | **+0.0100 [+0.0067, +0.0135]** |
| `everywhere_enters_tapped` | rendmaw | −0.0008 [−0.0022, +0.0005] | +0.0002 [−0.0020, +0.0025] |
| `another_creature_clause` | karlov | −0.0103 [−0.0133, −0.0073] | **−0.0130 [−0.0178, −0.0085]** |

1. **Grave Titan and Overlord both read "enters OR ATTACKS"** and only the ETB
   half fired. `engine.attack_triggers()` runs in the declare-attackers step.
   +0.47 triggers a game, +0.55 tokens, +1.53 board power, +1.43 damage — and
   +0.048 *Rendmaw* triggers, because Overlord's extra land tokens are extra
   mana and that buys extra spells. **+0.0100 win rate is comparable to the
   staged Cauldron of Essence swap.**
2. **Overlord's Everywhere token entered untapped**; the oracle says tapped.
   This one IS as small as advertised — win rate flat at both horizons, with
   `mana_floated` −0.32 and `stranded_mv` +0.35. Exactly the right shape: the
   mechanism moves and the objective does not.
3. **Suture Priest, Daxos and Elas il-Kor triggered off their own arrival.**
   All three read "whenever ANOTHER creature you control enters";
   `creature_entered` took an `entering` argument and only Guide of Souls used
   it. That is **0.85 phantom lifegain triggers a game**, not the "one per card
   per game" I guessed, and in a deck where the trigger IS the payoff it
   compounds through Karlov's counters, Voice of the Blessed, Cliffhaven
   Vampire, Marauding Blight-Priest and Starscape Cleric.
   **This is the third time correcting Karlov has made it look worse** — the
   2026-09-03 audit was −0.0163, same cause: phantom lifegain triggers.

All three gated, all three default on. `validate.py` `+0.00` on all six,
`corr(A,B)` 0.9057 → 0.9069.

**`ablation_karlov.txt` is therefore void too**, which an earlier version of
`regen_tables.sh` denied in writing. That argument was correct about the Grist
change and wrong about this one — the lesson being that "this engine is
independent" is a claim to check per change, not once.

**And one that pod v3 promoted from harmless to live:** life-loss drawbacks are
still free. That was fine when 100% of losses were an opponent's clock. It is
not fine now that the life-share of losses is 0.32/0.43/0.20. **Bitterblossom
loses 1 life every upkeep and is Rendmaw's #5 card at +0.0205 win — its number
is a ceiling.** Same for Phyrexian Arena, Talisman of Conviction, Dark Confidant.

### The Penance slot: RESOLVED — Caldera Pyremaw, not Galvanoth

The standing recommendation was "cut Penance, but find a better five-drop than
Galvanoth." Two of the three contenders had been measured on a broken
implementation. Both were fixed and all three re-measured against the same cut
with the same seeds (`run_fivedrop.py`, 6,000 paired games each, pod v3):

| card | MV | win T10 | win T20 |
|---|---|---|---|
| **Caldera Pyremaw** | 5 | **+0.0035 [+0.0012, +0.0060]** | **+0.0202 [+0.0150, +0.0257]** |
| Galvanoth | 5 | +0.0020 [−0.0002, +0.0043] | +0.0128 [+0.0078, +0.0180] |
| Radiant Scrollwielder | 4 | +0.0015 [−0.0008, +0.0038] | +0.0125 [+0.0075, +0.0178] |

Caldera is the only one significant at **both** horizons. Three swaps against a
common baseline have overlapping CIs and cannot be ranked against each other,
so the decision rests on the **head to head**, where Penance is absent from both
branches: `-Galvanoth +Caldera Pyremaw` is **+0.0028 [+0.0012, +0.0047]** at ten
turns and **+0.0093 [+0.0057, +0.0133]** at twenty, significant at both.

**`pending.py` re-staged: `-Penance +Caldera Pyremaw`.** Galvanoth's own numbers
reproduced exactly on the new engine (+0.0020 / +0.0128, identical to the
previous staging), so the ranking is a fact about the cards and not about the
same day's engine changes.

**The proxy disagrees with the objective again.** Head to head, `mv_cheated`
goes DOWN 1.35 while win rate goes UP — Caldera cheats no mana at all, it just
deals damage. Same shape as the top-setter finding. Follow win rate.

**Why, mechanically** (`diag_fivedrop.py`, n=4,000, T20). All three arrive in
about the same share of games, so the difference is not castability — it is what
they do once they land:

| card | cast in | on turn | per game it resolves |
|---|---|---|---|
| Galvanoth | 13.9% | 9.6 | 0.68 free casts |
| Caldera Pyremaw | 13.8% | 9.6 | **14.5 pod damage** |
| Radiant Scrollwielder | 18.6% | **8.2** | 2.20 paid casts |

**Fixing Radiant Scrollwielder's zone tripled its firings and did not make it a
better card.** It is MV 4, so it lands a turn and a half earlier and in a third
more games — and it still only ties Galvanoth, because unlike Galvanoth it pays
full price for every cast: its `mv_cheated` gain is +0.61 against Galvanoth's
+1.34. Its number is still a floor (lifelink unmodelled), but it would have to
be worth six points of win rate to matter.

Note the three-way was measured on the v16 list, which still has Scroll Rack
rather than the staged Sunbird's Invocation. That is the same baseline Galvanoth
was measured on, so the comparison is sound — and **the two staged Lorehold
changes were measured together on 2026-09-06; they add.** See the 0b section
below.

Goldspan Dragon was passed at +0.0025 ±0.0045 and was understated by the same
flying bug; **re-measured 2026-09-06** — see the Goldspan section.

### 2026-09-05: a fourth deck — Tivit, Seller of Secrets

`validate.py` now prints `+0.00` on **nine** metrics across three engines. The
Tivit A/A control is clean on `artifacts_made`, `votes_cast` and `damage`.
Baseline over 500 games at T20: **win rate 0.360**, between Rendmaw (0.307) and
Karlov (0.455).

**The vote is the first thing in this project that asks an OPPONENT to decide.**
Everywhere else the opponent model is a clock, a blocker count and a removal
rate — it never chooses. `edhmc/voting.py` holds the mechanic and the
assumption. Read it before trusting any number about a vote card.

Four keywords, and a single "who won the vote" helper would be wrong for most:

| keyword | resolves as |
|---|---|
| will of the council | ONE outcome, most votes wins, ties usually **against** you |
| council's dilemma | PER-VOTE — every vote has its own effect, no winner |
| tempting offer | not a vote; opponents opt in and you match them |
| secret council | simultaneous, so vote control applies but information does not |

`cfg["opp_vote_policy"]` defaults to **`"adversarial"`** — every opponent votes
against you and they agree with each other. That is the pessimistic bound and a
**judgement call**, not a claim about real pods. Any card whose evaluation
swings on it must be reported with the knob said out loud, the same rule
`destroy_share` already carries. `"selfish"` and `"random"` are the
alternatives.

**Why pessimism is safe for the commander and brutal for the vote cards.**
Tivit's dilemma is "for each evidence vote, investigate; for each bribery vote,
create a Treasure" — **both halves make an artifact**. An adversarial pod
cannot reduce the count, only the mix. So the commander is untouched by the
assumption while will-of-the-council cards are hit hard: the baseline wins only
**0.25 of 1.98 councils a game**, because Tivit's own extra vote gives you 2
against 3, and you need BOTH Ballot Broker and Brago's Representative to reach
4 and win outright.

**That threshold is a leave-one-out trap.** Cut either extra-vote creature
alone and the other still ties, so both look weak individually and are worth
far more as a pair — the same shape as Karlov's three Exquisite Blood partners.
**Ablate them as a group.**

**The engine loop, and a claim the measurement corrected.** Deadeye Navigator
soulbound to Tivit is "{1}{U}: dilemma" — two mana in, one dilemma out. Your
votes buy Treasures, an adversarial pod's buy Clues, so the loop pays for
itself exactly when

    (your votes) × (token kinds per vote) > 2

I built the engine believing Academy Manufactor was the only way over that
line, and wrote it into the docstring. **It is not.** Measured directly from a
ten-Treasure pool with no lands (`test_tivit_combo.py`):

| board | votes × kinds | result |
|---|---|---|
| Tivit + Deadeye alone | 2 × 1 = 2 | 1 iteration, 10 → 10. **Exactly break even**, stops |
| + Academy Manufactor | 2 × 3 = 6 | runs to the cap, 10 → 130 |
| + Ballot Broker | **3 × 1 = 3** | **runs to the cap**, 10 → 50 |
| + Ballot Broker + Brago's | 4 × 1 = 4 | 10 → 90 |
| + Manufactor + Ballot Broker | 3 × 3 = 9 | 10 → 170 |

**A single extra-vote creature tips the loop on its own, with no Manufactor.**
So Ballot Broker and Brago's Representative are combo pieces, not just
vote-count cards — worth knowing before cutting either as "just a body", and
on top of the tie-breaking role that already made them a leave-one-out trap.
`test_tivit_combo.py` pins the whole table so the docstring cannot drift from
the behaviour again.

Unconditionally, ablating Academy Manufactor is **−0.0292 [−0.0372, −0.0212]**
win rate, −10.3 artifacts and −5.3 damage, all significant.

The pile then has to CONVERT, and `convert_the_pile()` checks in the order a
pilot would: Revel in Riches at ten Treasures, Mechanized Production at eight,
then the drains, then Time Sieve. `win_route` records HOW the deck won — over
500 games: combat 76, drain 70, mechanized 15, torment 10, revel 5, sieve 3.
Extra turns are real turns and still count against the horizon, so this deck
cannot buy turns the other three engines do not get.

**Classification: 39 SCRIPTED, 25 KNOWN_BLIND**, each with its reason. Half the
blind group is the project's oldest limitation — opponents' boards are a
blocker count, so no removal spell can be evaluated. The rest are blind
*despite* having engine code, which is the distinction this project has got
wrong twice: Expropriate's extra turns land but stealing a permanent needs
permanents to steal; Torment of Hailfire's X is fixed and opponents can only
pay in life, so it is a **ceiling**; Rhystic Study's tax is a social fact the
model cannot see.

**`audit_cards.py` earned its keep immediately**: it caught SIX untagged
fliers in the new list, Tivit itself among them. Regenerating `_evasion.py`
moved the deck's win rate 0.327 → 0.360. That is the "adding a card is TWO
edits" hazard, caught by a tool this time rather than by a later session. All
four decks are now 0 ERR over 377 card slots.

### Reading `ablation_tivit.txt` — two things before the rows

**UPDATED 2026-09-06: this table is now 15,000 paired games, not 2,000.** Point
1 still stands. Point 2 was a statement about N=2000 and has been settled by the
bigger sample — kept below, because how it was settled is the useful part.

1. **The damage column is barely measurable at T20.** Sol Ring was +8.32 ±8.15,
   Deadeye Navigator +7.50 ±7.90, Cyberdrive +8.76 ±7.82. The combo tail makes
   this deck's damage distribution far heavier than the other three, so the
   proxy that works elsewhere mostly does not work here. Win rate is tighter by
   an order of magnitude. "Follow win rate where they disagree" is usually a
   judgement call; **for this deck it is a statistical necessity.** More games
   narrow the bars but do not change the shape: at N=15,000 Sol Ring's damage is
   +3.52 ±2.08 against a win rate of +0.0299 ±0.0043, still an order of
   magnitude looser in relative terms.
2. **The noise floor was ~±0.015 win rate at N=2000, and the four signets
   proved it — twice.** They are functionally interchangeable two-mana rocks and
   they scored +0.0080, +0.0050, +0.0100 and +0.0200. Four cards doing one job
   spread over 0.015 IS the noise floor, and that was the argument for treating
   anything inside it as unranked.
   **At N=15,000 the same four score +0.0131, +0.0131, +0.0131 and +0.0120** —
   a spread of 0.0011 against a noise floor of ±0.0024, and all four now
   significant. The 0.015 spread was entirely sampling noise, exactly as
   claimed. This is the cleanest confirmation in the project that the
   "ignore anything inside its bars" rule is doing real work: four cards that
   looked like a 2.5x range of quality were always the same card.
   `run_tivit_groups.py` still measures the floor deliberately rather than
   leaving it as a coincidence.
   **Reproduced a third time on the 2026-09-06 extra-turn table**: the four
   signets score +0.0168, +0.0151, +0.0167 and +0.0161 — a spread of 0.0017
   against a ±0.0029 bar. The whole table shifted underneath them and the four
   stayed within noise of each other, which is the property you want from a
   noise-floor probe.

### The group ablations, which are the ones to act on

`tivit_groups.txt`, 3,000 paired games. **Sign convention: the figure is what
CUTTING the group costs you.**

**CURRENT TABLE, 2026-09-06 after the extra-turn fix (§0m).** The `was` column
is the figure before it, so the one group that actually moved is visible:

| group | cards | cut costs, win T20 | was | vs sum of the singles |
|---|---|---|---|---|
| **every drain** | 5 | **0.1233** [0.1103, 0.1370] | 0.1427 | — |
| token drains | 3 | 0.0850 [0.0740, 0.0963] | 0.0973 | roughly additive |
| blink package | 6 | 0.0700 [0.0580, 0.0823] | 0.0730 | most were `--` alone |
| **the four signets** | 4 | **0.0583** [0.0470, 0.0700] | 0.0500 | 0.0647, roughly additive — this group is the NOISE-FLOOR probe, not a deckbuilding question |
| **alternate wins** | 3 | **0.0520** [0.0420, 0.0617] | 0.0123 | **4.2x its old figure** |
| artifact drains | 2 | 0.0257 [0.0180, 0.0340] | 0.0327 | — |
| **extra votes** | 2 | **0.0213** [0.0133, 0.0293] | 0.0230 | 0.0119 — **~1.8× the sum** |

Only `alternate wins` moved by more than its own bar. The five drains all came
down 13-21%, which is arithmetic and not a finding: the deck's baseline win rate
rose 0.343 → 0.397, so any one card is a smaller share of it.

The table below this point is the pre-2026-09-06 version, kept because the
reasoning is what matters and one of its three findings is now retracted:

| group | cards | cut costs, win T20 | vs sum of the singles |
|---|---|---|---|
| **every drain** | 5 | **0.1413** [0.1277, 0.1553] | — |
| token drains | 3 | 0.0973 [0.0853, 0.1093] | 0.0835, roughly additive |
| **the four signets** | 4 | **0.0533** [0.0423, 0.0643] | 0.0430, roughly additive |
| blink package | 6 | 0.0570 [0.0453, 0.0687] | most were `--` alone |
| artifact drains | 2 | 0.0317 [0.0237, 0.0397] | — |
| **extra votes** | 2 | **0.0253** [0.0173, 0.0337] | 0.0115 — **2.2× the sum** |
| alternate wins | 3 | 0.0047 [−0.0040, 0.0133] | **inside its bar** |

Three findings worth carrying forward:

- **THE DECK WINS BY DRAINING, NOT BY ASSEMBLING AN ALTERNATE WIN.** All five
  drains together are worth 0.14 win rate. Revel in Riches + Mechanized
  Production + Time Sieve together are **inside their error bar at 20 turns**,
  and cutting them *raises* damage by +5.16 and costs 0.48 extra turns. They
  are three slots buying an outcome the deck reaches more reliably by other
  means. This is the first real deckbuilding question the deck has raised, and
  it wants a controlled test before anything is staged.
  **PARTLY RETRACTED 2026-09-06 (blank fix, `KNOWN_ISSUES.md` §0j).** Re-run at
  the same n=3,000 against a blank that is actually cast, the alternate-win
  package costs **0.0123 [0.0040, 0.0203] — significant**, not zero. The
  ordering survives (the drains are still ~12x bigger) but "three slots buying
  nothing" was an artifact of the old blank. Of the three, Mechanized Production
  is +0.0119 alone and Revel in Riches +0.0025; only Time Sieve is negative
  (−0.0025, no longer significant). ~~Cut Time Sieve, not the package.~~
  > **FULLY RETRACTED, LATER THE SAME DAY (extra-turn fix, §0m). DO NOT CUT TIME
  > SIEVE — it is joint-best in the deck.** The package costs **0.0520 [0.0420,
  > 0.0617]** to cut, 4.2x the blank-fixed figure and the only one of the seven
  > groups that moved materially; it goes from last to fourth, ahead of the
  > extra-vote pair. Time Sieve alone is **+0.0344 ±0.0034**, not −0.0025: an
  > extra turn was running the opponents' whole round at the end of it, and
  > Tivit + Time Sieve is a two-card infinite-turn combo the engine was
  > truncating to one step and then charging a pod round for. **Both retractions
  > pointed the same way and neither went far enough**, which is the argument for
  > taking "cutting this costs nothing" as a question about the engine first.
  > The drains are still the biggest group (0.1233), so only the PRIORITY
  > ordering of the original claim survives.
- **THE EXTRA-VOTE PAIR IS THE PREDICTED REDUNDANCY TRAP, CONFIRMED.** Ballot
  Broker and Brago's Representative are +0.0075 and +0.0040 alone — both inside
  the noise floor, both look cuttable — and **0.0253 together, 2.2× the sum**.
  **The N=15,000 table sharpens this rather than softening it (2026-09-06):**
  individually they are +0.0050 ±0.0025 and +0.0069 ±0.0025, so both are now
  *measurably positive* rather than lost in the noise — and their sum, 0.0119,
  is still only 47% of the pair's 0.0253. The trap was never an artifact of the
  small sample. Note what changed and what did not: the reason to distrust the
  single-card rows went from "you cannot see them" to "you can see them and they
  are still wrong", which is the stronger version of the same warning.
  The mechanism metrics say why: cutting the pair costs 0.95 Tivit triggers and
  0.98 combo iterations, because the third vote is what tips the Deadeye loop
  mana-positive (see `test_tivit_combo.py`) and the fourth is what wins a
  will-of-the-council vote outright. Never read either row alone.
- **The blink package is worth 0.057 and almost invisible card-by-card.** Six
  ways to re-trigger the commander, each covering for the others: cutting all
  six costs 3.12 Tivit triggers and 20.6 artifacts.

### Fixed hazard: ablation cache key

`ablation.py` used to key its cache on deck and horizons but **not on sample
size N**, so resuming a run at a different N silently merged two sample sizes
into one table. Fixed 2026-09-03 — the key now carries `_n{N}`, e.g.
`ablation_cache_karlov_10-20_n6000.json`.

**The caches are TRACKED as of 2026-09-05** (141 KB for all four, against
about six hours of simulation), so a clone can reproduce or extend the tables
without the run. Still delete them after any engine or deck change: the key
covers the parameters of the run, not the version of the code that produced it.

Tracking them removes the safety net that a fresh clone had no cache to go
stale, so `ABLATION_CACHES.md` records a SOURCE FINGERPRINT per deck — a hash
of the modules whose behaviour a cached number depends on. Re-run
`python cache_manifest.py` and compare before resuming; if it differs, delete.
`./regen_tables.sh` deletes by default, `--resume` does not.

### 2026-09-06: a full table takes two minutes, not ninety

Three changes, none of which touches a rule of the game. Every one is pure
scheduling — the same seeds feed the same engines in the same order.

| deck | was | now |
|---|---|---|
| karlov (63 cards, n=6000) | ~90 min | **2m10s** |
| rendmaw (64 cards, n=6000) | ~90 min | **2m01s** |
| lorehold (65 cards, n=6000) | ~90 min | **2m53s** |
| tivit (64 cards, n=2000) | — | **55s** |

1. **THE BASELINE WAS SIMULATED ONCE PER CARD AND IT DOES NOT DEPEND ON THE
   CARD.** `ablate()` measured `metric(real deck) - metric(deck with this slot
   blanked)` by re-running the untouched deck for all 65 cards. Exactly half of
   every run was recomputing one fixed number. It is now measured once per
   horizon and shared. Safe because `simulate` copies the deck it is handed and
   **nothing in edhmc mutates a Card** — checked by grep across every module,
   and the reason `blank_like` can hand the same objects to both branches.
2. **Cards are ablated in parallel.** Each card is a deterministic function of
   (deck, seed) with no shared state, so `imap_unordered` over 16 cores is a
   free ~12x. `ABLATE_PROCS=1` forces the old single-process path — use it when
   debugging; it is verified to produce the identical cache.
3. **`Game.has(name)` was 38% of runtime.** It was a linear scan over the
   battlefield, and almost every static ability in the project is written as
   `g.has("Some Card")` inside a loop — 475,000 calls in 400 Lorehold games.
   `engine.Board` is a `list` subclass carrying a name→count index, so `has`
   and `count` are dict lookups. This one speeds up EVERY entry point, not just
   ablation: 1.5x rendmaw, 1.5x lorehold, 1.4x karlov, 1.2x tivit per game.

**HOW IT WAS VERIFIED, because "it's only a refactor" is exactly the claim this
project has been burned by.** All four caches were deleted and re-derived from
empty on the new code. The result reproduces the committed tables **bit for
bit — 2,560 floating-point values, zero differences, and all four
`ablation_*.txt` byte-identical**. `validate.py` is `+0.00` on all nine with
`corr(A,B)` unchanged at 0.9069. The parallel, serial and
resumed-across-a-budget-cut paths all write byte-identical caches.

The fingerprints in `ABLATION_CACHES.md` MOVED, because `ablation.py` and three
engines changed. That is the check doing its job and not a stale cache: the
re-derivation above is why the caches were kept.

One deliberate behaviour change: **the cache is written in DECK ORDER rather
than completion order**, so the file does not depend on which worker finished
first or on whether the run was resumed. `run_tivit_groups.py` got the same
baseline fix (its A leg is the untouched deck for all seven groups); output is
byte-identical there too. `candidates.py` was left alone — its A leg is a blank
of the CANDIDATE's cost, so there is no shared baseline to hoist.

### 2026-09-06: all four tables re-measured at N=15,000

The speedup was spent on precision. 23 minutes for all four decks.
`./regen_tables.sh` now runs N=15000 and includes tivit.

**WHY 15,000 AND NOT MORE.** CI scales as 1/sqrt(N), so every halving of the
error bar costs FOUR TIMES the games — there is no way to buy out of that.
Measured over all 256 cards, the cards resolved per extra minute of runtime:
3.4 going 6000→10000, 2.0 going 10000→15000, then **0.8** going 15000→24000.
That collapse is the knee. The other half of the argument is the effect size
this project actually argues about: the contested calls (Cauldron +0.0025,
Caldera head-to-head +0.0028, Goldspan +0.0025 ±0.0045) all sit at 0.0025-0.003
win rate, and N=15,000 is the first sample size whose median bar — 0.0026
karlov, 0.0022 rendmaw, 0.0034 lorehold, 0.0024 tivit — is at that scale.
N=24,000 would halve the 6000-era bars outright, at 38 minutes a regeneration
rather than 23; that is the trade to revisit, not a settled question.

| deck | median win CI | unmeasured (`--`) | newly resolved |
|---|---|---|---|
| karlov | 0.0042 → **0.0026** | 8 → 7 | 2 |
| rendmaw | 0.0034 → **0.0022** | 9 → 3 | 7 |
| lorehold | 0.0054 → **0.0034** | 18 → 14 | 8 |
| tivit | 0.0062 → **0.0024** | 26 → 9 | 19 |

**THE CHECK THAT MATTERS: NO CARD THAT WAS ALREADY SIGNIFICANT ON WIN RATE
CHANGED SIGN, in any of the four decks.** Point estimates moved a median of
0.29 old half-widths (max 1.15). So the N=6000 tables were not reporting noise
as findings, and every conclusion in this file that rests on them survives —
each number quoted above was re-checked individually and none moved by more
than its old bar. The variance is also clean 1/sqrt(N) with no floor
underneath: predicted CI ratios 0.63/0.63/0.63/0.37, measured
0.64/0.64/0.63/0.39.

**What DID change is the top-of-table ORDER, and it was never real.** All four
decks reshuffled their top eight by win rate — and **not one** of the cards that
entered or left moved by more than its own old error bar. The rank-1 to rank-8
*gap* is 3-15x the noise floor, so the top eight is a meaningful SET; the order
within it never was. Read the top of these tables as a group, not a ranking.
That is the "do not rank inside the bars" rule catching a mistake that is very
easy to make from a sorted table.

**Nine cards are still `--` in tivit and fourteen in lorehold, and more games
will not fix most of them.** Four tivit cards have a CI of *exactly zero* — An
Offer You Can't Refuse, Path to Exile, Swords to Plowshares, Counterspell
produced bit-identical games to their blanks in all 15,000 pairs. That is not
noise, it is the model: opponents' boards are a blocker count, so a removal
spell has nothing to remove. **A card at exactly ±0.0000 is a MODEL-BLIND card
proved blind, not a card measured as bad** — and it is the sharpest statement of
that limitation the project has produced.

Both the N=6000/2000 caches and the new N=15000 ones are kept. The old ones are
the provenance for every number quoted above them in this file, and
`cache_manifest.py` now keys its notes by CACHE FILE rather than by deck so two
sample sizes for one deck each carry their own honest history — keying by deck
printed one note under two headings, which is the same "a label nothing checks
is just a claim" failure the `SCRIPTED_*` sets have produced twice.

### 2026-09-06: THE TIVIT + TIME SIEVE LOOP WAS NOT BEING PLAYED

Full write-up in `KNOWN_ISSUES.md` §0m; `diag_time_sieve.py` is the evidence.
The short version, because it is the largest single correction in the project:

**Tivit + Time Sieve is a two-card infinite-turn combo in a four-player game.**
Tivit's attack trigger is a council's dilemma; you get two votes and the pod
three; **both halves of the dilemma make an artifact**, so an adversarial pod can
change the mix and not the count. Five artifacts is exactly Time Sieve's cost,
and the Sieve untaps on the turn it just bought. The engine scored the card at
**−0.0025 ±0.0026** — slightly negative — because of three bugs:

1. Time Sieve activated up to ten times a turn; its cost is `{T}`, so once.
2. Extra turns generated during an extra turn were discarded, which truncated
   the chain to one step every time.
3. **Every extra turn ran the opponents' whole round at the end of it**, so each
   extra turn handed the pod a free extra round. `lorehold.take_turn` already
   had this right, so the two engines modelled one concept in opposite ways.

Deck win rate 0.343 → **0.397** (+0.0538 ±0.0062), almost all of it from #3.
**Time Sieve's own row: −0.0025 → +0.0344 ±0.0034**, joint-best in the deck with
Sol Ring. Expropriate went from a proved blank to +0.0127. On a forced board of
just Tivit + Time Sieve + six lands, the old engine took 10 extra turns, gave
the pod 16 rounds and **lost**; the new one gives the pod 2 rounds, chains 14
extra turns and **wins**.

`ablation_tivit.txt` and `tivit_groups.txt` are regenerated. **The standing
"the deck wins by draining, not by assembling an alternate win" finding is now
fully retracted**: cutting Revel + Mechanized + Sieve costs 0.0123 → **0.0520**.
The drains are still the biggest group at 0.1233, so the PRIORITY ordering
survives; the claim that the alternate-win slots buy nothing does not. **Do not
cut Time Sieve.**

### 2026-09-06: Erebos, Bleak-Hearted — three errors, and the fourth correction that cost win rate

`KNOWN_ISSUES.md` §0l, closing queued work item 8. It was a creature regardless
of devotion to black (0.38 creature-turns a game against the 0.05 it is entitled
to), **it had been given Dockside Chef's activated ability instead of its own
death trigger**, and it was never tagged indestructible. Measured at N=15,000:
the body is −0.0047 win at T20, the trigger +0.0023, the indestructibility
+0.0007, **all three together −0.0018 ±0.0024**. All default on.

`ablation_rendmaw.txt` is regenerated, and the check that matters is that **zero
of 64 cards moved by more than their own old CI half-width** — the baseline
shifts, the ranking does not. **Erebos itself went from +0.0054 ±0.0025 (`both`)
to +0.0033 ±0.0026 with NEGATIVE damage at ten turns (`FLIP`), which makes it a
cut candidate it was not before.** It was scoring on a body it is not allowed to
have.

Two things generalise beyond the card:

- **`engine.devotion(g, color)` and `DEVOTION_CONDITIONAL_CREATURES`** answer
  creature-ness conditioned on BOARD STATE, which the `impending` sentinel could
  not: devotion moves as permanents enter and die, so the question is re-asked at
  every call site instead of stamped at ETB. `karlov.is_creature_now` still does
  the white twin for Heliod and is still deliberately a separate function.
- **`indestructible` IS NOW A GENERATED TAG.** Setting it on one card by hand is
  the partial-tag bias this file warns about, and doing so turned up two more
  indestructible cards in the Rendmaw list — both LANDS (Darkmoss Bridge,
  Darksteel Citadel). `tag_flying.py` emits `INDESTRUCTIBLE` over all card types,
  every `C()` and `L()` derives from it, and `audit_cards.py` now checks the
  field. **0 ERR across 377 card slots.** §0n.

### 2026-09-06: item 0b — the two staged Lorehold changes ADD

`KNOWN_ISSUES.md` §0p; `run_lorehold_pair.py` is the harness and
`lorehold_pair.txt` the output. **This clears the stated blocker on writing
either change to the `.xlsx`.**

The doubt was mechanical, not statistical: two additions to the same top-heavy
curve, and **both cuts are top-setters** (Penance and Scroll Rack are both in
`lorehold.TOP_SETTERS`). A difference of two differences needs its own design, so
this is a **2×2 factorial with all four legs shuffled on the same seed**, which
makes the interaction a paired quantity. N=30,000 per cell — twice the tables,
because an interaction carries roughly twice a main effect's variance.

| win rate | T10 | T20 |
|---|---|---|
| Caldera alone | +0.0028 ±0.0011 | +0.0194 ±0.0024 |
| Sunbird's alone | +0.0019 ±0.0012 | +0.0146 ±0.0028 |
| **both** | **+0.0047 ±0.0016** | **+0.0362 ±0.0035** |
| **interaction** | **+0.0000 ±0.0008** | **+0.0022 ±0.0020** |
| Caldera GIVEN Sunbird's | +0.0028 | **+0.0216 ±0.0026** |
| Sunbird's GIVEN Caldera | +0.0019 | **+0.0168 ±0.0029** |

Zero interaction at T10, slightly super-additive at T20 — the opposite of the
worry. **Both predicted costs are real and both are outweighed**, and that is the
part to carry forward rather than the headline: `stranded_mv` compounds (+0.60
±0.18 beyond additive) and the two cards genuinely compete for miracles
(`miracles_cast` −0.018 ±0.008). The mechanism was right; the magnitude was not.

**One staged number reproduced and one did not.** Caldera: +0.0202 → +0.0194
±0.0024. Sunbird's: +0.0215 → **+0.0146 ±0.0028**, and +0.0077 → +0.0019 at T10
with disjoint bars. **The obvious explanation was tested and is wrong** — both
cuts are top-setters and the 2026-09-05 policy fixes made top-setters better, so
the cut should have got dearer, but Scroll Rack still ablates to −0.0093 ±0.0032
against the −0.0100 it was worth on 2026-09-04. The cut is as cheap as it ever
was; the decay is in Sunbird's own contribution and **is not attributed. Do not
invent a mechanism for it.**

And a smaller correction with a general lesson: the ledger justified Sunbird's
with "fires 3.6 times a game for an average free spell of MV 3.8". That was a
**conditional number printed as an unconditional one**. The card is MV 6 and
resolves in **13.0% of games**; conditional on resolving it is 6.06 triggers and
4.00 free casts at MV 3.77, so the old figure was right as a conditional and
read as though 3.6 free spells arrived every game. Unconditionally it is 0.52.
`sunbird_triggers` now exists next to `sunbird_casts` — 34% of firings find
nothing — and `pending.py` says which number is which.

### 2026-09-06: Goldspan Dragon re-measured — closes queued work item 0c

It was passed on 2026-09-04 at +0.0025 ±0.0045, and that number was wrong twice
over: it was measured as a GROUND creature (the candidate flying gap, §0c) and
against the dead blank (§0j). Re-measured at **N=15,000** — the old ±0.0045 could
never have resolved an effect of 0.0025 — with `run_goldspan.py`:

| horizon | win rate | damage | P(deploy) |
|---|---|---|---|
| T10 | **+0.0018 ±0.0010** | +0.94 ±0.16 | 0.088 |
| T14 | **+0.0051 ±0.0022** | +1.31 ±0.31 | 0.137 |
| T20 | **+0.0057 ±0.0027** | +1.30 ±0.39 | 0.154 |

**Significant at all three horizons, where it used to be inside its bar** — the
point estimate at T14 doubled. It is a real card, not the pass it was recorded as.

Against the current Lorehold table its +0.0057 exceeds the two worst
model-evaluated cards in the list (Blasphemous Act −0.0053, Lightning Greaves
−0.0045), which on paper is an ~0.011 swap. **That is not a staging.** Three
swaps against a common baseline have overlapping CIs and cannot be ranked
against each other — the rule that decided the Penance slot — so this needs a
HEAD-TO-HEAD before anything moves, and Blasphemous Act is a sweeper whose value
is entangled with `should_cast_own_wipe`.

**A confound was checked and ruled out.** Goldspan and Caldera Pyremaw are the
same cost, the same threat and the same slot, differing by one hand-set knob:
priority 8 against 8.5. Re-run at a matched 8.5, Goldspan is +0.0020 / +0.0050 /
+0.0055 — unchanged — and P(deploy) moves 0.137 → 0.139. The knob is not the
story.

**And one number was thrown away.** Caldera Pyremaw was run as a control and the
row was meaningless: it is ALREADY in the staged Lorehold list, so the harness
built a 101-card singleton-illegal deck with two copies and measured the
duplicate. `candidates.py` now refuses. §0o.

---


---

## State as of 2026-09-13 — SUPERSEDED, see `docs/STATUS.md`

**Moved here verbatim from `CLAUDE.md`'s "Current state" section on
2026-09-15, unedited.** That section was 351 lines — a third of the file — and
it was hand-written: 58 date stamps and 82 point estimates describing which
tables were current, what each noise floor was, and what was staged. Keeping it
accurate was the largest single per-session cost in the project, and three of
the six noise floors it quoted had already drifted a digit from the tables they
described, while its staged-swap list still showed five where the ledger had
four (the Rendmaw swap moved to `WITHDRAWN` on 2026-09-13 and this section was
never updated).

It is replaced by `docs/STATUS.md`, which is GENERATED from the artefacts
themselves — table headers, cache fingerprints, the `edhmc/pending` ledger, the
`KNOWN_ISSUES.md` index, the modules on disk — by `python -m tools.status
--write`. Nothing in that file is remembered, so nothing in it can go stale
without the thing it describes having moved.

**Everything below was true when it was written.** It is kept because the
reasoning is the durable part: which regeneration moved which rows, why
Shilgengar coming back byte-identical was the load-bearing check, and what each
mover was attributable to. For a number, read the tables in `results/`.

> # ALL SIX ABLATION TABLES ARE CURRENT, as of 2026-09-13.
>
> Regenerated from EMPTY caches against §0z17–§0z20 after `validate` came back
> `+0.00` on all 18 metrics with every engine's RNG sealed, and all twelve
> tests and eleven mutation checks passed. **25 of 378 rows moved beyond their
> own old bar and NO already-significant row flipped sign.**
>
> | deck | beyond own old bar | flips | what moved it |
> |---|---|---|---|
> | azusa | **11 of 58** | 0 | §0z18 — Ashaya's clause, and the landfall it adds |
> | lorehold | **9 of 65** | 0 | §0z19 — the graveyard became a resource |
> | rendmaw | **5 of 63** | 0 | §0z19's three artifact cards, §0z20's two |
> | karlov | 0 of 64 | 0 | §0z17 only; every row inside its bar |
> | tivit | 0 of 64 | 0 | §0z17 only; every row inside its bar |
> | shilgengar | 0 of 64 | 0 | **byte-identical, 64 of 64** |
>
> **Every mover is attributable, and the coherent stories are the check.**
> Azusa's movers are Ashaya (+0.0019 → **+0.0130**), Titania (−0.0013 →
> +0.0047, its creature-deaths-are-land-deaths half) and seven landfall/mana
> cards measured against a baseline that now makes far more landfall.
> Lorehold's are the three §0z19 cards plus **every rummage spell and every
> big spell** — Faithless Looting +0.0055, Thrill of Possibility +0.0050, Rise
> of the Eldrazi +0.0036, Hit the Mother Lode +0.0052 — which is exactly what
> should happen when Invoke Calamity and Volcanic Vision turn the graveyard
> into a resource that fillers stock and big spells cash.
>
> **Shilgengar being byte-identical is the load-bearing check**, not a
> curiosity: it has no mid-game draws and none of the fixed code, so it proves
> the rebuild is bit-reproducible across cache deletion and that §0z17–§0z20
> did not leak into a deck they had no business touching. Noise floors are
> unchanged to within a digit on all six.
>
> **TWO ROWS ARE WORTH ACTING ON:**
>
> 1. **ASHNOD'S ALTAR IS NOW A REAL CUT CANDIDATE, and this one is not a
>    trap.** −0.0012 ±0.0012, signal `both`, in MODEL-EVALUATED — its
>    win-rate CI excludes zero for the first time. It got there by being
>    IMPLEMENTED (§0z20), not by being neglected, which is the opposite of the
>    Bane of Progress and Ashaya situations that cost this project two
>    withdrawn swaps. `altar_keep` was swept 6 → 0 and is not load-bearing, so
>    the sign is not a policy artefact. Note it sits INSIDE the deck's ±0.0019
>    noise floor, so it is "measurably not helping" rather than "measurably
>    bad" — a cut needs a head-to-head against a specific replacement (§0c).
> 2. **Ashaya is a real mid-table card at last**: +0.0130 ±0.0032, 26th of 58
>    by win rate, up from +0.0019 ±0.0019 — a row that was explicitly not
>    evidence about the card. It independently reproduces the §0z18 on/off
>    measurement of +0.0140 ±0.0077, which is the cross-check that matters:
>    two different experiments, one ablating the card and one flipping the
>    clause, agreeing to within a third of a bar. **Any azusa decision taken
>    against the old table's bottom half should be re-read**, and note the
>    table is sorted by DAMAGE, not win rate.

**2026-09-13 — SIX MORE AZUSA CANDIDATES MEASURED, and the batch found a rule
the engine was breaking (§0z21).** N=15,000, T20, in the SAME Sylvan Library
slot as the §0z4 batch, so all thirteen candidate rows are on one scale.
`results/candidates_azusa_batch4_T20.txt`.

| card | win rate T20 | signal | would rank |
|---|---|---|---|
| Traveling Chocobo | **+0.0291 ±0.0040** | both | 8th of 44 |
| Nissa, Resurgent Animist | **+0.0285 ±0.0041** | both | 8th of 44 |
| Awaken the Woods | +0.0188 ±0.0029 | both | 14th |
| Expedition Map | +0.0133 ±0.0033 | both | 25th |
| Zuran Orb | +0.0124 ±0.0025 | both | 26th |
| Archdruid's Charm | +0.0082 ±0.0035 | both | 37th |

**All six clear the cut bar** (Yavimaya Elder +0.0023, Wayward Swordtooth
+0.0038, Titania +0.0050), and **the top two are a SET, not a ranking** —
0.0006 apart against ±0.0040 bars, both inside Greenwarden's and Tireless
Tracker's. Nothing is staged: that needs a head-to-head against a named cut
(§0c). Three of the six are FLOORS for stated reasons — Archdruid's Charm and
Zuran Orb have MODEL-BLIND halves, Expedition Map can only fetch modelled
lands — and **Archdruid's Charm's number rests on a mode policy that both
sweeps say is the wrong one**; re-measure `archdruid_mode` before staging it.

**AND THE AZUSA TABLE WAS REGENERATED, because implementing Awaken the Woods'
land-creature tokens exposed 302.6 being broken for a card already in the
deck.** `available_mana` never read `sick` for a land, so **Dryad Arbor tapped
for {G} on the turn it was played for the life of the project**. Closing it
costs the deck **−0.0045 ±0.0022 at T10** and −0.0020 ±0.0030 at T20, 6.5% of
games differ — and **0 of 58 ablation rows moved beyond their own old bar, with
no sign flipped**, so the deck's own win rate moved and not one card's ranking
did. `land_creature_sick=False` reproduces every earlier azusa number. The
other five decks are bit-identical against a HEAD worktree.

Verified 2026-09-13. `validate.py` is `+0.00` on all 18 metrics across 6
engines; `corr(A,B) = 0.9108`, CRN worth ~11x the games. **All thirteen test
suites and all twelve mutation checks exit zero** (re-run in full 2026-09-13;
the counts this line used to carry, "eight tests and seven mutation checks",
were stale in both halves). `python -m edhmc.pending` reports
100 cards / singleton-legal / commander distinct on every deck that has a
staged change (azusa, lorehold, rendmaw — the other three have nothing staged,
so no legality block is printed for them).

| deck | module | spreadsheet | engine | status |
|---|---|---|---|---|
| Rendmaw, Creaking Nest | `rendmaw_v12.py` | v12 | `engine.py` | mature; 1 staged change |
| Lorehold, the Historian | `lorehold_v16.py` | v16 | `lorehold.py` | mature; 2 staged changes |
| Karlov of the Ghost Council | `karlov_v2.py` | v2 | `karlov.py` | mature; nothing staged |
| Tivit, Seller of Secrets | `tivit_v1.py` | v1 | `tivit.py` | mature; nothing staged |
| Shilgengar, Sire of Famine | `shilgengar_v1.py` | v1 | `shilgengar.py` | ablated; nothing staged |
| Azusa, Lost but Seeking | `azusa_v1.py` | **none** | `azusa.py` | **4 changes COMMITTED 2026-09-10; 1 staged** |

**2026-09-12 — THE FOURTEEN-FIX BATCH (§0z9–§0z15).** Found by reviewing the
shared primitives rather than by a diagnostic, which is why they cluster in
`opponents.py` and `engine.py` rather than in one deck. Grouped by what an
agent needs to know:

| § | defect | decks it moves |
|---|---|---|
| 0z9 | "each opponent loses N" dealt up to **3N** once the pod thinned | rendmaw, lorehold |
| 0z10 | your own wipe ignored indestructible; the pod's did not | shilgengar, rendmaw |
| 0z11 | wraths read the TYPE LINE, so a Planeswalker Grist died to them | rendmaw |
| 0z12 | tivit cast board wipes that **did nothing**, and waited to do it | tivit |
| 0z13 | §0i closed — Talisman of Conviction charged | lorehold |
| 0z14 | §0f closed — Borrowed Knowledge, Apex of Power, Hit the Mother Lode | lorehold |
| 0z15 | four checks that could not fail; one proposed fix that was a regression | none |

**THE ONE WIN-RATE-POSITIVE RESULT IS §0z14** (+0.0080, p=0.029 on lorehold).
Everything else moved MECHANISM COUNTERS decisively and left win rate inside
its bars — the §0u/§0z6 shape, five more times. That is the expected outcome
of correctness work and is not a reason to doubt it.

**New knobs, all defaulting to the corrected behaviour:**
`pod_damage_full_pod`, `own_wipe_indestructible`,
`pod_reads_battlefield_creatures`, `tivit_sweepers`, `everywhere_is_token`,
`talisman_coloured_tap`, `borrowed_knowledge_discard`, `apex_ten_mana`,
`mother_lode_discover`.

**Classification churn, because a label is a claim (§0q):** five tivit
sweepers left `KNOWN_BLIND` (three to `SCRIPTED_TIVIT`, two to a new
`PARTLY_MODELLED["tivit"]`); Apex of Power and Hit the Mother Lode left
`PARTLY_MODELLED` for `SCRIPTED_LOREHOLD`; five scripted LANDS were classified
for the first time; Rogue's Passage is newly `KNOWN_BLIND`.

**Then §0z16 changed the shape of the category itself.** Reading the
regeneration turned up the same card under two contradictory labels in two
decks — Farewell was `SCRIPTED` in tivit and `KNOWN_BLIND` in lorehold and
karlov, through the identical shared `resolve_own_wipe` path — because
`check_scripted_coverage` takes ONE DECK and every deck was internally
consistent. **A symmetric wipe is now DERIVED into `PARTLY_MODELLED` from its
`wipe` tag** (`ablation.symmetric_wipes`), which is §0q's rule applied to the
category rather than to a name set. 17 instances across five decks; `onesided`
wipes stay `KNOWN_BLIND` (no faithful half) and Sadistic Shell Game stays
`SCRIPTED` (not a wipe — one kill per player, which the `creatures` float can
carry). **0 of 378 rows changed a number and 16 changed category**, re-rendered
from the existing caches and compared field by field.

So `PARTLY_MODELLED` is now Ashaya + Bane of Progress (azusa), Borrowed
Knowledge (lorehold), Magister of Worth (tivit), **plus every symmetric wipe in
every deck, derived rather than listed** — Promise of Loyalty among them.

---

**2026-09-10, FOUR QUEUED ITEMS CLOSED AND FOUR TABLES REGENERATED.** Items
14/14b (the PARTLY MODELLED category), 16 (token copies re-trigger ETBs), 13
(Shilgengar's Treasures are mana) and 10/§0i (life-loss drawbacks are charged).
`rendmaw`, `karlov`, `shilgengar` and `azusa` were regenerated from empty
caches; **`lorehold` and `tivit` are BIT-IDENTICAL on all 8 metrics** against a
worktree at the previous commit, which is what says the other four needed it.
Each change is behind a knob defaulting to the corrected behaviour
(`copy_etb`, `copy_legend_rule`, `springheart_hosts`, `treasures_as_mana`,
`treasure_hoard`, `charge_life_costs`). Full detail in §0z4–§0z7. What each
regeneration actually moved:

| deck | why | rows beyond their own old bar |
|---|---|---|
| azusa | item 16 | **0 of 58** (Springheart itself +0.0123 → +0.0136) |
| karlov | §0i | **0 of 63** (Phyrexian Arena +0.0171 → +0.0149) |
| rendmaw | §0i | **1 of 64** — Bitterblossom +0.0187 → **+0.0120** |
| shilgengar | item 13 | **1 of 64** — Revel in Riches +0.0081 → **+0.0025** |

No already-significant row flipped sign in any of the four.

**2026-09-11: ALL SIX TABLES REGENERATED for the colour-payment fix (§0z8).**
`can_pay` proved a colour-correct payment and `spend` used only its COUNT, so
**board order decided which land was tapped** — the same position with the
lands played in a different order gave a different answer. `available_mana` now
carries each unit's owner and `spend` taps what was actually assigned. This
touches the three primitives all six engines share, so there is no unchanged
deck to check against and all six caches were rebuilt.

**Across all 377 rows, TEN moved beyond their own old bar and NONE flipped
sign.** The clearest is the one the mechanism predicts: **Sol Ring +0.0077 →
+0.0121 in lorehold**, two colourless units off one tap being exactly what a
correct assignment spends on generic while the lands cover the pips. Win rate
across the six lists is a wash — this shipped as correctness, not as a
win-rate play — and the attempt to find where it *should* pay (greedy,
colour-starved builds) **failed to confirm the hypothesis**; see §0z8, which
also records the three wrong guesses and the one-turn bisect that explained
the only real regression.

**All six ablation tables are CURRENT** at N=15,000, horizons 10,20, in
`results/`. Every one of them now dates from **2026-09-11 and the colour fix**
— the third regeneration in two days, after the combat split (`f28ed1e`) and
the 2026-09-10 queued-item work. Azusa's list itself also changed on 2026-09-10
when four swaps were committed (the pre-swap table is kept as
`results/ablation_azusa_VOID_pre_2026-09-10_swaps.txt`). Measured noise floors,
re-read from the 2026-09-11 tables: rendmaw ±0.0018, shilgengar ±0.0020,
karlov ±0.0025, tivit ±0.0025, azusa ±0.0030, lorehold ±0.0032.

**AZUSA: FOUR CHANGES ARE COMMITTED (2026-09-10).** This deck has no `.xlsx`,
so it is a TWO-LEG change — `edhmc/decks/azusa_v1.py` and the ledger — and both
moved together. The whole land-animation pillar is gone, which §0s had already
measured as nearly a blank and §0y measured from the replacement side.

| out | in | this swap, T20 |
|---|---|---|
| Sylvan Awakening | Ancient Greenwarden | +0.0277 ±0.0043 |
| Rude Awakening | Greensleeves, Maro-Sorcerer | +0.0121 ±0.0036 |
| Nissa, Worldwaker | Springheart Nantuko | +0.0118 ±0.0035 |
| Forest | Scene of the Crime | +0.0096 ±0.0038 |

The first three together measured **+0.0421 ±0.0058** at T20 (§0y); the fourth
was picked over three rival sacrifice-lands (§0z3). Deck win rate goes roughly
**30.9% → 38%** at T20, which would make it the strongest of the six — treat
that cross-deck claim as indicative until `compare_decks` is re-run.

**The regenerated table confirms the change from the inside.** Ancient
Greenwarden lands at **+0.0380 ±0.0043, the #2 card in the deck** behind Scute
Swarm (+0.0534); Greensleeves, Springheart and the staged Ka-Zar all sit at
+0.0123–0.0125. Two rows moved in ways worth knowing: **Bane of Progress went
−0.0041 → −0.0013 ±0.0022 and is now signal `--`**, so the §0z2 trap is less
inviting than it was (the engine still models only its cost — see queued item
14); and Ashaya moved +0.0011 → +0.0019 ±0.0019, still a card whose main
clause is unimplemented. Noise floor ±0.0029.

**2026-09-10, SEVEN MORE AZUSA CANDIDATES MEASURED — nothing staged from them
yet (§0z4).** N=15,000, T20, in the Sylvan Library slot, so they are on the
same scale as the table. `results/candidates_azusa_batch3_T20.txt`.

| card | win rate T20 | signal |
|---|---|---|
| The Great Henge | +0.0217 ±0.0034 | both |
| Nissa, Who Shakes the World | +0.0215 ±0.0036 | both |
| Return of the Wildspeaker | +0.0197 ±0.0033 | both |
| Sapling Nursery | +0.0170 ±0.0034 | both |
| Finale of Devastation | +0.0073 ±0.0025 | both |
| War Room | +0.0052 ±0.0031 | both |
| Castle Garenbrig | −0.0029 ±0.0032 | `--` |

**The top four are a SET and not a ranking** — all four inside each other's
bars, all against a common baseline (§0c). They rank around Oracle of Mul Daya
and Harmonize in the deck's own table, and all four clear the realistic cut
bar, which is Titania (+0.0015), Yavimaya Elder (+0.0027) or Life from the Loam
(+0.0045) — **NOT** Bane of Progress or Ashaya, which are the §0z/§0z2 traps.

**THE STANDING FINDING REPRODUCED: every card that attacks the CARD constraint
passed and the one pure MANA card failed.** Castle Garenbrig is the only row
inside its bar, and its `mana_spent` goes DOWN. Two caveats carried in §0z4:
Return of the Wildspeaker's +0.0197 is a CEILING (it asks for 30 cards and
gets 7.8, and nothing in this project loses to decking), and Sapling Nursery
makes the deck's own Scute Swarm engine measurably worse (−11.55 tokens a
resolution) while still scoring well.

**Five swaps are STAGED and uncommitted**, ledger leg only — run
`python -m edhmc.pending` for the evidence behind each:

| deck | out | in | staged | standing 2026-09-12 |
|---|---|---|---|---|
| lorehold | Penance | Caldera Pyremaw | 2026-09-05 | **strengthened** — its row rose +0.0089 → +0.0114 ±0.0026 |
| lorehold | Scroll Rack | Sunbird's Invocation | 2026-09-04 | unmoved |
| rendmaw | Idol of Oblivion | Cauldron of Essence | 2026-09-04 | **DO NOT COMMIT ON THE RECORDED FIGURE — see below** |
| azusa | Perilous Forays | Ka-Zar of the Savage Land | 2026-09-10 | unmoved |
| karlov | Swamp | Bolas's Citadel | 2026-09-12 | new — **+0.0163 [+0.0097, +0.0230]** at T20 |

**BOLAS'S CITADEL (karlov, 2026-09-12).** Modelled in `karlov.citadel_step` /
`citadel_land_step` and measured as the real swap at N=6,000
(`python -m diagnostics.run_citadel`). **The deck was never missing it** — it
is in neither the v1 nor the v2 spreadsheet, both of which are exactly 100
cards whose difference is precisely the three committed v2 swaps. Three things
this measurement settled, in the order they matter:

* **The piloting order was worth more than any mechanical detail.** A land on
  top that you cannot play STOPS THE DIG, and in a 35-land list that is every
  third card. Spending the land drop on the TOP land instead of the hand's
  takes the swap from +0.0113 to +0.0163 at T20 and lands off the top from
  0.054 to 0.134 a game. The win-rate intervals overlap, so read that half as
  directional; the mechanism does not.
* **The life knob is NOT load-bearing.** `citadel_life_floor` from 10 to 1 —
  tenfold — moves win rate inside its own bar. What limits the card is the
  14.4% resolution rate of a six-drop with triple black, and the land on top.
* **Its number is a CEILING** for queued item 17's reason: this is the card
  that empties a library, and nothing here loses to decking.

**THE RENDMAW SWAP LOST MOST OF ITS EVIDENCE TO §0z9.** Re-measured 2026-09-12
at the original N=6,000 and the original seeds, so the engine is the only thing
that changed: **+0.0000 [−0.0010, +0.0010] at T10** — dead zero, no longer
significant, against +0.0027 before — and **+0.0055 [+0.0015, +0.0095] at T20**,
still significant but roughly a THIRD of the recorded +0.0152 and outside that
interval entirely. Cauldron's death trigger is one of the six copies of the
inflated drain (`engine.on_creature_death`), and its ablation row moved with it,
+0.0159 → +0.0082. **It is not refuted** — still positive at T20 against a
±0.0018 floor — **but it is worth nothing at the horizon where games actually
end (~T12), and the decision is not re-affirmed.** The ledger carries the full
figures. Note the ledger's own `notes` had said "Cauldron's 3.0 is the one of
the two that is correct": true of the NUMERATOR, while the bug was in the
DIVISOR.

The azusa one is **held back deliberately** while the other four azusa swaps
were committed. Its evidence is +0.0141 ±0.0034 at T20 (§0z2, §0z3), and note
that its earlier +0.0153 was measured with Ka-Zar wrongly in
`DYNAMIC_PT_LANDS` — as a `*/*` 16/16 rather than a 3/2. The figures are
restated; the decision survived.

**All three were RE-VERIFIED on the post-combat-split engine on 2026-09-09
and all three hold** (`KNOWN_ISSUES.md` §0w). Each was re-run at its original
N and original seeds, so the only thing that could move a number was the
engine. Every figure landed inside its own previous bar:

| win rate, T20 | before | after |
|---|---|---|
| rendmaw, Idol → Cauldron | +0.0135 [+0.0088, +0.0182] | **+0.0152 [+0.0107, +0.0198]** |
| lorehold, Caldera given Sunbird's | +0.0216 ±0.0026 | **+0.0214 ±0.0026** |
| lorehold, Sunbird's given Caldera | +0.0168 ±0.0029 | **+0.0186 ±0.0029** |

Both Lorehold cut targets are still significantly worse than a blank (Scroll
Rack −0.0107 ±0.0032, Penance −0.0079 ±0.0032), so both cuts are as cheap as
they ever were. **THE TWO LOREHOLD SWAPS ARE BLOCKED ONLY BY THE ORDINARY
THREE-LEG DISCIPLINE** — module, `.xlsx`, ledger, one commit. **THE RENDMAW ONE
IS NOT**: the 2026-09-09 re-verification quoted above was itself measured on
the pre-§0z9 engine, and the 2026-09-12 re-measurement above is the one that
counts. Each carries a `reverified` entry in the ledger; rendmaw's now carries
two, and they disagree.

**2026-09-08: the combat split (`KNOWN_ISSUES.md` §0v).** The largest recent
engine change and the reason every table was regenerated. Every engine's
combat sent the whole swing at ONE player, so a board dealing 933,017 damage
was worth exactly as much as one dealing 41 — a deck built to go arbitrarily
wide was capped at one kill a turn when it needs three.
`opponents.combat_damage` now splits the attack across defenders, and the
damage metric is BOUNDED at what could have mattered (azusa's baseline
6826.04 → 52.70). A second bug fell out of it: `damage_through` picked its
blocker count over ALL opponents including dead ones, so from the first
elimination onward every deck attacked into no blockers while applying the
result to a different player. Worth +0.0625 ±0.0064 win rate on azusa for the
split alone. Full detail in §0v and `results/combat_split.txt`.

**Doc trust, stated plainly.** `HANDOFF.md` is the human-facing orientation
and carries the one-page summary of what the 2026-09-12 batch changed and what
is left; read it first if you are new. `README.md` is trustworthy on
methodology and stale on file lists and every number it quotes. `docs/PROJECT_CONTEXT.md` and
`docs/PENDING_CHANGES.md` predate almost all of this and still name
`lorehold_v15.py` — kept as provenance, not as guidance.
`docs/DECK_CHANGES.md` is a hand-written summary that drifts;
`python -m edhmc.pending` is the only trustworthy statement of what is staged.

---


---

## Queued items closed before 2026-09-15 — moved from `CLAUDE.md`

**Moved here verbatim on 2026-09-15**, following the precedent the queued-work
section set for itself ("Items closed before 2026-09-07 have been moved to
`docs/HISTORY.md` with their evidence"). Every entry below is DONE, WITHDRAWN
or superseded; each names the `§` in `KNOWN_ISSUES.md` that carries its
evidence, and those ids are stable. `CLAUDE.md`'s queued-work section now
carries the OPEN items only.

The `-old` entries are kept for the same reason they were kept before: the
original reasoning is evidence about how a wrong conclusion was reached, and
this project has twice recovered a real finding from one.

19. ~~CRN IS LEAKING, AND `validate.py` CANNOT SEE IT.~~ **DONE
    2026-09-13 — §0z17, and it bought no precision.** All eleven mid-game
    `g.rng` draws in five files now go through `engine.CRNStreams`, which
    addresses each effect's own stream by occurrence instead of consuming one
    shared sequence in order. `crn_streams=False` reproduces the old numbers
    BIT-IDENTICALLY on all six engines, verified against a worktree at HEAD.
    The replacement check asserts a structural invariant the A/A control could
    not express — after the opening hand, `g.rng` is never touched again — and
    `tests/test_crn_streams.py --mutate` proves it catches every reachable
    reintroduction (exactly 5 of 6; the sixth is a dead call site).
    **THE RESULT NOBODY PREDICTED: the pairing did not improve.** corr on the
    worst-affected swap went 0.8979 → 0.9017 on damage and 0.7952 → 0.7901 on
    win rate, both inside the noise at N=1,500. The leak was real; its cost
    was not what the divergence rate implied. §0z17 carries the table.
    **FIVE ENGINES' NUMBERS MOVE and all six tables need regenerating**;
    shilgengar is bit-identical because it has no mid-game draws.

15. ~~Azusa's REMAINING combos are invisible.~~ **ASHAYA DONE 2026-09-13
    (§0z18) — +0.0140 ±0.0077 win rate, the second win-rate-positive
    correctness result in the project.** "Nontoken creatures you control are
    Forest lands" is implemented: the {G} mana ability (305.7), summoning
    sickness (302.6), Titania reading creature deaths as land deaths, the
    Forest count Sapling Nursery and Nissa read, and — the big one — **a
    nontoken creature ENTERING fires landfall**, 6.65 times per resolution,
    which is what drives tokens_made +62.8 through Scute Swarm.
    **`docs/COMP_RULES.md` said the opposite** ("it must not fire landfall")
    and is corrected in place; implementing the note as written would have
    shipped the card understated. Ashaya is back in `SCRIPTED_AZUSA`.
    **STILL OPEN: Quirion Ranger's activated ability**, which stays
    `KNOWN_BLIND` — and its stated reason ("no modelled payoff") is now stale
    in the other direction.

1b/3. ~~One cost per card; Ashnod's Altar's unspendable mana.~~ **BOTH DONE
    2026-09-13 (§0z20).** Alternative costs now carry a PREFERENCE, so a
    dearer-and-better mode (Mizzix's overload) can be expressed at all, and
    all six engines read them through `engine.choose_mode` where one did
    before. The Altar's mana is offered during the main phase when nothing
    else is castable — and **fixing it did not rescue the card**: its row
    moved −0.0030 → −0.0023, still inside its bar. Both §3 cards were also in
    `KNOWN_BLIND` while being implemented, Deathreap Ritual entirely so.

9.  ~~Three cards in `SCRIPTED_LOREHOLD` are not implemented as their
    text.~~ **DONE 2026-09-12 (§0z14).** All three implemented; Apex and
    Mother Lode moved to `SCRIPTED_LOREHOLD`, Borrowed Knowledge stays
    `PARTLY_MODELLED` because its mode 1 counts an opponent's HAND and the
    pod has none (§4). Worth **+0.0080 win rate, p=0.029** — the only
    win-rate-positive result in the batch. **§0f told the next reader to
    reuse the `wheel` script, which would have overstated the card.**

10. ~~Life-loss drawbacks are free.~~ **DONE 2026-09-10 for the two that were
    live, and Bitterblossom mattered.** Charging it costs rendmaw
    **−0.0049 [−0.0061, −0.0038], p=1.2e-16**; Phyrexian Arena costs karlov
    −0.0015, p=1e-04. Both significant, both tables regenerated. §0i predicted
    the +0.0205 was a ceiling and it was, by about a quarter. The mechanism is
    WHERE rendmaw's life sits: it ends on a mean of 3.01 life, so the 3.32 it
    pays in the games Bitterblossom resolves in is most of its margin.
    **Phyrexian Arena was ALREADY charged in `shilgengar.py` and not in
    `karlov.py`** — the same card, two engines, two behaviours: the §0u drift
    shape for the fourth time. STILL FREE and cannot easily not be: Talisman
    of Conviction's 1 damage per COLOURED tap, because `spend()` does not
    record which colour a source produced. §0z7.

---

Everything dated before 2026-09-09 is in **`docs/HISTORY.md`**. Search it
rather than reading it — the reasoning is the durable part, the numbers are
dated, and several sections are explicitly marked VOID.

13. ~~Shilgengar's Treasures are never spent as mana.~~ **DONE 2026-09-10.**
    `ShilgengarGame.pay()` spends them at every payment site, real mana first,
    and `ult_reserve()` returns 0 when the Treasures alone cover the ultimate.
    **Every mechanism counter moves and the objective cannot resolve it**
    (N=15,000, §0z6): treasures_spent +1.45, ultimates +9.4%, blood +9.1%,
    damage +1.69 at p≈1e-96 — and win rate +0.0021 [−0.0007, +0.0049],
    p=0.15, INSIDE ITS BAR. The §0u shape. It ships because a Treasure is
    mana, not because the win rate asked for it. Table regenerated.
    **WATCH SMOTHERING TITHE**: its "one Treasure per opponent per round, no
    roll" approximation was written when a Treasure was inert and is now three
    real mana a turn. Load-bearing where it used to be harmless.

14. ~~THREE CARDS SIT UNDER A FALSE LABEL.~~ **DONE 2026-09-10 — the third
    category exists.** `ablation.PARTLY_MODELLED` prints its own table, headed
    "a HIGH score is evidence; a LOW score is NOT", and each row carries the
    specific missing clause beneath it. Five cards moved into it: Ashaya and
    Bane of Progress (azusa), Apex of Power, Hit the Mother Lode and Borrowed
    Knowledge (lorehold). `check_scripted_coverage()` now enforces that a card
    is in EXACTLY ONE of the three categories and that every PARTLY_MODELLED
    entry states its reason. **No number moved and that was demonstrated, not
    argued**: both tables were re-rendered from their existing caches and
    diffed — 58/58 azusa rows and 65/65 lorehold rows identical to the digit.
    §0z4. The IMPLEMENTATIONS are still missing; that is items 14b/15 and §0f.

14-old. **The original entry, kept for its reasoning.**
    Ashaya (§0z), Bane of Progress (§0z2) and §0f's three Lorehold cards are
    all half-implemented but printed under MODEL-EVALUATED, where "a low score
    is evidence about the card". **Bane is the dangerous one**: the engine
    models its board wipe hitting only YOUR OWN permanents, because opponents
    own none (§4), so its −0.0041 is a one-sided wipe with the sided-ness
    removed — and it is the only significantly negative row in the azusa
    table, which makes it look like the obvious cut. Two swaps have now been
    withdrawn or refused on this. **The project needs a third category, PARTLY
    MODELLED, where a low score means nothing and a high score means
    something.** Until it exists, check the implementation before cutting
    anything on a low row.

14b. ~~ASHAYA specifically.~~ **LABEL DONE 2026-09-10 with item 14; the
    IMPLEMENTATION is still missing and is item 15.** Only the `*/*` clause
    exists; "nontoken creatures you control are Forest lands" — the half that
    combos with Quirion Ranger — does not. A cut of Ashaya was measured and
    **withdrawn** on that basis. It is now in `PARTLY_MODELLED` rather than
    `SCRIPTED_AZUSA`, so its row prints under a heading that matches what it
    is and names the missing clause. §0z.

16. ~~A token copy does not re-trigger the host's ETB.~~ **DONE 2026-09-10 —
    AND IT WAS WORTH NOTHING.** The dispatch is now `AzusaGame.etb()` and the
    copy path calls it. **The fix itself measured +0.0001, p=0.16** (N=15,000,
    §0z5): Springheart makes 1.07 copies a game and the old host ranking
    almost always picked Scute Swarm, Lotus Cobra or Tireless Provisioner —
    **none of which has an ETB**. The prediction that this was "the largest
    remaining understatement of Springheart" was wrong, and the reason is
    worth keeping: **the hand-written `SPRINGHEART_HOSTS` ranking had encoded
    the engine's limitation as a judgement about cards**, excluding exactly
    the four ETB creatures the item named. Re-ranking it is where the value
    was (+0.0023, p=4.8e-05). A second bug fell out: a token copy of a
    LEGENDARY host was kept on the battlefield when the legend rule kills it,
    and `count()`-based payoffs doubled off it.

16b. **THE GENERAL LESSON, which outlives the item.** A policy calibrated
    against a bug does not fix itself when the bug does. Whenever an engine
    gap is closed, **re-read the hand-written policies that were written while
    it was open** — host rankings, priority orders, reserve sizes, the
    `SPRINGHEART_HOSTS`/`SCRIPTED_*`/`LAND_ENABLERS` family. §0z5.

17-old. **The original entry.** `draw()` stops at an empty library in every engine; no loss is
    recorded and no penalty applied. Harmless for eleven months because the
    biggest single draw in any list was three — and Return of the Wildspeaker
    asks for **30.0 cards a resolution and receives 7.8** off a
    Craterhoof-pumped board, so its measured +0.0197 is a CEILING with the
    tail unpriced. Applies to any future draw-X card and to Genesis Wave's
    bigger cousins. An engine-wide rule, so not changed inside a candidate
    evaluation. §0z4.

11. ~~Re-verify the three staged swaps on the post-combat-split engine.~~
    **DONE 2026-09-09 — ALL THREE HOLD.** Re-run at original N and original
    seeds; every figure inside its own previous bar. See Current state and
    `KNOWN_ISSUES.md` §0w. **The three are now committable**, subject only to
    the three-leg discipline. Note what this did NOT settle: item 0b-i below
    is still open.

12. ~~Three `run_*` harnesses are dead code.~~ **DONE 2026-09-09** —
    `run_swap.py`, `run_lorehold_swap.py` and `run_lorehold_swap2.py` deleted.
    They raised `KeyError` on import because the cards they named (Skullclamp,
    Triumph of Saint Katherine, Monologue Tax) were committed out of their
    decks on 2026-08-31, and they were superseded by `run_swaps_0904.py` and
    `run_fivedrop.py`. `rendmaw_v12.SKULLCLAMP` is KEPT — `validate.py`'s real
    comparison swaps against it — and its comment no longer claims otherwise.

8.  ~~Erebos is now a cut candidate.~~ **WITHDRAWN 2026-09-12 — §0z10 MOVED IT
    THE OTHER WAY.** Its row is now **+0.0027 ±0.0022 against a ±0.0018 noise
    floor, signal `both`**, in MODEL-EVALUATED. The mechanism is named rather
    than guessed: Erebos is rendmaw's ONLY indestructible creature and Culling
    Ritual is its destroy-wipe (§0z10's own table of the two affected decks),
    so your own sweeper used to kill it and now does not. Culling Ritual moved
    `win` → `both` in the same regeneration, which is the same fix seen from
    the other side. **It may still be the weakest card in the list; it does
    not need to go, and nothing should be staged against it on this row.**
    Note the figure has moved twice and in both directions — +0.0033 when this
    entry was written, +0.0011 on the 2026-09-11 colour-fix table, +0.0027
    now — so the useful reading is the SIGN and the noise floor, not the
    point estimate. Damage is negative at BOTH horizons (−0.17) while win rate
    is positive: the standing proxy-versus-objective split, and the rule is
    follow win rate.

8-old. **The original entry, kept for its reasoning.** "Erebos is now a cut
    candidate, which it was not before — +0.0033 ±0.0026 against a ±0.0019
    noise floor, with negative damage at ten turns. Its death trigger is the
    half that works; the body almost never legally exists (0.05 creature-turns
    a game). §0l." The body observation still stands and is why the damage
    number is negative; what changed is that the engine stopped destroying it.


---

## Queued items closed 2026-09-22 — moved from `CLAUDE.md`

Moved verbatim, each with a closing note, under the same precedent as the
section above.

17. ~~NOTHING IN THIS PROJECT LOSES TO DECKING~~ **CLOSED 2026-09-22 — §0z42.** — and it keeps getting more
    live, not less. §0z14: Apex of Power now EXILES seven a resolution and
    Discover 10 digs until it hits. **2026-09-12, and this one is the sharp
    case: BOLAS'S CITADEL IS STAGED INTO KARLOV.** Its whole function is to
    strip the library from the top, `draw()` stops at empty, no loss is
    recorded — and at a real table emptying your library is precisely how
    this card kills you. None of them can lose the game here, so every one of
    their numbers is a CEILING, and the Citadel's +0.0163 is the first staged
    swap that depends on the gap. **Closing item 17 is now a prerequisite for
    trusting a committed Citadel, not a tidy-up.**
    **CLOSING NOTE.** A draw from an empty library loses now
    (`engine.drew_from_empty`), and the pilot declines optional draws that
    would deck it (`engine.draw_is_safe`) -- without that, the rule alone
    cost azusa 0.022 at T20 in the games it was winning. **The Citadel was
    not the card that needed it:** karlov's staged list, Citadel in, is
    identical game for game at N=15,000 with and without the rule. Only azusa
    (−0.0012 at T20, after the guard at its swept reserve of 5) and lorehold
    (−0.0021) moved, and both tables were rebuilt.


21. **CLOSED 2026-09-22 — STAGED, AND THE RANKING DID NOT SURVIVE THE DAY (§0z41).** ~~AZUSA'S HEAD-TO-HEAD IS DONE AND THE TWO CARDS ARE MEASURED EQUAL —
    THE DECISION IS THE OWNER'S** (§0z35, 2026-09-20). Against the cut the
    owner named, Yavimaya Elder (+0.0023 ±0.0023, inside its own bar,
    MODEL-EVALUATED), both swaps land in the same place: Traveling Chocobo
    +0.0265 ±0.0042 and Nissa, Resurgent Animist +0.0266 ±0.0043 at T20. And
    run 3 is the one §0c says a common baseline cannot give — **Chocobo →
    Nissa in that one slot, paired on the same seeds, is +0.0001 [−0.0039,
    +0.0041]**, a point estimate at a fortieth of its bar. They buy different
    things in equal amounts (Nissa +0.27 landfall and −6.5 stranded mana;
    Chocobo +0.57 cards and +9.0 life) and the deck can take only one. **Both
    are ready to stage and NEITHER IS STAGED, because the reason is compute
    rather than doubt**: staging rewrites `build_pending("azusa")`, which is
    the third row of the cache table in the standing findings — the one nothing but a rebuild can
    clear — so staging the wrong one of two equal cards costs a second
    rebuild. One question to the owner, one rebuild. The other eleven
    `MEASURED` azusa rows still need their own cuts named.
    **ANSWERED 2026-09-21: THE TIE WAS §0z37 AND THE CHOCOBO WINS.** The
    +0.0001 [−0.0039, +0.0041] that made these two equal was an artefact of
    floating landfall mana never being consumed — **Nissa's ritual half WAS
    that defect**. On the fixed engine, same N and seeds: the Chocobo swap is
    **+0.0213 ±0.0029 / +0.0257 ±0.0042**, Nissa's is **+0.0157 / +0.0201**,
    and the direct paired comparison in that one slot is **−0.0056 ±0.0029 at
    T10 and −0.0056 ±0.0040 at T20 — significant at BOTH horizons, same sign,
    same size**. Nissa lost ~0.0065 to the fix; the Chocobo lost ~0.0009.
    **There is no question left to put to the owner: Traveling Chocobo is the
    card for the Yavimaya slot.** The lesson is the one worth keeping — two
    cards measured EQUAL by a harness that was paying one of them twice, and
    no amount of extra sample size would have separated them.
    **CLOSING NOTE.** Staged 2026-09-22 on the owner's instruction:
    `-Yavimaya Elder +Traveling Chocobo`. The same day, §0z41 found Horn of
    Greed was being TRIPLED by Greenwarden and the Chocobo, and on the fixed
    engine the Chocobo → Nissa comparison is −0.0017 / −0.0027, inside the
    bar at both horizons. The two are equal again; the Chocobo swap alone is
    +0.0222 ±0.0041 at T20 and still significant. The "no question left to put
    to the owner" above was true of the engine it ran on and is not true now:
    the choice between the two is a preference, and it has been made.


---

## Queued items closed 2026-09-25 — moved from `CLAUDE.md`

Moved verbatim, each with a closing note, under the same precedent as the
sections above.

2.  ~~**Artist's Talent's three Class levels**~~ **CLOSED 2026-09-25 — §0z48.** All three levels, bought by a stated policy; level 3 alone is +0.0031 ±0.0010. — Level 2 is granted free and
    instantly; Levels 1 and 3 do not exist.

4.  ~~**March of the World Ooze's Elephant trigger is unmodelled**~~ **CLOSED 2026-09-25 — §0z47**, on counterspells, the one opponent spell the model puts on your turn; still a floor., so its
    committed numbers are a floor. `KNOWN_ISSUES.md` item 1a.

8b. **CLOSED 2026-09-25 (§0z46): Voice of the Blessed is indestructible at
    ten counters**, in `opponents.indestructible_of()` beside `flying_of()`,
    and still kept out of the generated `INDESTRUCTIBLE` set (§0n). It saves
    Voice 0.016 times a game. Karlov's baseline moves with it; that deck is
    already stale pending the batched rebuild.

0b-i. ~~**Sunbird's one-off decay is still unattributed — but it has stopped.**~~ **CLOSED 2026-09-25 — §0z59**: no single cause; measured at all 22 commits since 2026-09-09, the net −0.0034 ±0.0035 is inside its bar.
    +0.0215 (2026-09-04) → +0.0146 ±0.0028 (2026-09-06) → +0.0152 ±0.0028
    (2026-09-09), against Caldera which reproduced every time. Two engines in
    a row now put it near +0.015, so the drop was a step and not a trend,
    which narrows the cause without naming it. The obvious mechanism has been
    ruled out twice: Scroll Rack still ablates to −0.0107 ±0.0032, so the CUT
    never got more expensive. Worth finding, and **worth NOT guessing at.**
    §0p, §0w. **AND IT MAY NOT HAVE STOPPED** (2026-09-25, §0z48): the same
    factorial at HEAD 6a0e786 puts Sunbird's alone at +0.0109 ±0.0029 —
    before §0z48, which then moved it only to +0.0102. About one bar below
    the 2026-09-09 figure, unpaired, so marginal; the given-Caldera number
    the staging rests on is still +0.0150 ±0.0031.

## Queued items closed 2026-09-29 — moved from `CLAUDE.md`

Moved verbatim under the same precedent as the sections above. Item 23
closed with §0z78 (the relabelling) and §0z79 (the ledger states); §0z80
fixed the funnel count it introduced.

23. **BUILT, ALL OF IT.** Tiers 0 and 2 (§0z66): `python -m tools.triage`,
    a verdict flag on `Proposal`, a gate in the `add-card` skill. The 33
    `KNOWN_BLIND` cards its back-test found the engine acting on are
    relabelled, card by card, with the missing clause named (§0z78), and
    `tests/test_blind_labels.py` fails the next time a label rots. PREPARED
    and the SIMULATED/STAGED split are in the ledger (§0z79) -- which moved
    23 head-to-heads, the owner's open decisions among them, out of MEASURED.
    **The original entry follows.**
    **SCREENING A CARD AND CHOOSING ITS VICTIM ARE DIFFERENT JOBS, AND ONLY ONE
    OF THEM IS EXPENSIVE** (owner's proposal, 2026-09-21). **`docs/TRIAGE.md` is
    the design and `docs/LEDGER_STATES.md` is its naming half**; nothing is
    implemented. The vocabulary matters because the intended workload is 50+
    proposals at a time, most of them discarded before any head-to-head, and
    the states a card DIES in are the ones this repo keeps losing to chat. The measured costs say the intuition
    that "screening is expensive" is wrong in an instructive way: a candidate row
    is ~152 CPU-seconds, a real swap is one `run_ab`, and the largest single
    measurement spend of that session was **2.6 CPU-hours ranking cards that had
    already been measured**. What actually costs a session is MAKING A CARD
    BEHAVE LIKE ITS TEXT — so a screen that runs after implementation saves
    nothing, and the economy is to screen ON PAPER FIRST and escalate N only for
    survivors. Five tiers: paper (legal / already known / **can the engine SEE
    it**), hook (does its text land on a hook that exists), smoke (implemented,
    does its own counter fire, at N≈1000), value (the candidate row at N=15,000),
    decision (the head-to-head). **Tier 0 is the biggest saver and two thirds of
    it already exists** (`check_proposals`, `tools/card_known.py`); what is
    missing is a visibility VERDICT with teeth, which the `add-card` skill
    currently asks for as a review that cannot stop a card. **Tier 2 does not
    exist and is nearly free**: a count has far lower variance than a win-rate
    difference, which is why Sai's 0.155 Thopters a game was decidable at N=1000.
    **Two things must NOT be economised** — the head-to-head (two withdrawn swaps
    without it, and §0z36 found a staged cut wrong by +0.0147) and the
    mutation-pinned test (§0z28's +0.0481 was really +0.0279). **And the screen
    itself needs a test**: back-test it over every card this repo has already
    measured, and it FAILS if it calls BLIND anything whose row was significant.
    Triage predicts MEASURABILITY, not value.

## Queued items closed 2026-10-05 — moved from `CLAUDE.md`

Moved verbatim under the same precedent as the sections above. Item 0c
closed when the owner WITHDREW the staging (§0z105): §0z104 asked the wipe
gate at every optional cast site, and −Blasphemous Act +Goldspan fell from
+0.0134 to +0.0015 ±0.0042 at T20, inside its bar. Blasphemous Act stays.

0c. **STAGED BY THE OWNER, 2026-09-26 (§0z69)**: −Blasphemous Act +Goldspan,
    +0.0137 ±0.0046 at T20 on the final engine. The original entry follows.
    **Goldspan Dragon's head-to-heads are MEASURED; staging is the owner's
    call** (§0z53). It loses Caldera's slot (−0.0108 ±0.0027 at T20) and beats
    both named cuts: **−Blasphemous Act +Goldspan +0.0162 ±0.0044**,
    significant at both horizons, and −Lightning Greaves +0.0084 ±0.0034 at
    T20 only. The Act is a partly-modelled symmetric wipe whose BENEFIT is an
    estimate, so that swap cuts a card the model half-sees. Re-measured on
    the current engine (§0z63, after §0z62): −Act +Goldspan +0.0135 /
    +0.0165, still significant at both horizons.

---

## HANDOFF.md's status block, as of 2026-09-12 — SUPERSEDED, see `docs/STATUS.md`

**Moved here verbatim from `HANDOFF.md` on 2026-09-15.** It opened that file
with "read this before anything else" and was three days stale relative to
`CLAUDE.md` when it was moved: it described the 2026-09-12 fourteen-fix batch
as the current frontier, listed the Rendmaw swap as awaiting a decision when
the ledger had already moved it to `WITHDRAWN`, and told the reader all six
tables still needed regenerating after they had been.

`HANDOFF.md` is orientation for a human arriving cold; it now points at
`docs/STATUS.md` for state rather than carrying a copy of it. The reasoning
below — what each of the fourteen defects was, and why the resulting win-rate
drops are accuracy rather than decks getting worse — is the durable part.

**Fourteen engine defects were fixed, and all six tables have now been
regenerated against them.** Everything in `results/` describes the current
engine. The simulator is healthy: `python -m tools.validate` is `+0.00` on all
18 metrics, all 8 test suites pass, and all 7 mutation checks pass.

What the regeneration showed, over all 378 rows: **19 moved beyond their own
old error bar and one already-significant row flipped sign** (Magister of
Worth, into the category where a low score explicitly is not evidence).
Lorehold moved most (11 of 65), which is what you'd expect of the deck whose
drain was the most inflated; **Karlov and Azusa came back byte-identical**,
confirming they touch none of the fixed code — and incidentally proving the
rebuild is bit-reproducible. Every single mover traces to a named defect.

**One thing came out of it that changes a decision.** The staged Rendmaw swap
(−Idol of Oblivion +Cauldron of Essence) lost most of its evidence: re-measured
at the original sample and seeds it is **worth nothing at ten turns** (+0.0000,
against +0.0027 before) and about a third of its recorded value at twenty
(+0.0055 against +0.0152). Cauldron's drain was one of the six effects inflated
by up to 3x. It isn't refuted, but don't commit it on the number in the ledger's
older entry.

### What was wrong, and what it cost

Every fix is behind its own on/off switch, so any of them can be reverted and
re-measured independently. Full detail is `KNOWN_ISSUES.md` §0z9–§0z15.

| what was broken | why it mattered |
|---|---|
| "Each opponent loses 1 life" dealt up to **3 life each** once players were eliminated | Drain effects were inflated exactly in the endgame, where they decide games |
| Your own board wipe killed your **indestructible** creatures; the opponents' wipes respected them | Avacyn, Angel of Hope protects your whole board — and your own Wrath ignored her |
| Board wipes killed things that **aren't creatures** — a Planeswalker, a not-yet-a-creature | Three cards in the Rendmaw deck were dying to wraths they should dodge |
| Tivit's five board wipes **did nothing at all**, and the AI held them until it was losing to cast them | Worse than a blank card: a blank doesn't wait for the worst moment |
| Three Lorehold cards were stand-ins, not the real card | Apex of Power's "add ten mana" — the entire point of the card — didn't exist |
| Talisman of Conviction's damage-to-you was free | Lorehold ends games on ~1.7 life, so small life costs matter more there than anywhere |
| Four internal safety checks **couldn't detect the thing they were checking for** | One had been silently broken since cards were cut two days earlier |

### The effect on the simulation

Measured over 6,000 paired games per deck, engine-before vs engine-after:

| deck | win rate | notes |
|---|---|---|
| **Lorehold** | **−1.8 points** (0.176 → 0.158) | The big one. Its drain cards were the most inflated |
| Tivit | +0.7 points | Its five dead board wipes started working |
| Rendmaw | −0.2 points | Not statistically distinguishable from zero |
| Shilgengar | +0.1 points | Damage up slightly; win rate unmoved |
| **Karlov, Azusa** | **no change at all** | Identical to the digit — they touch none of the fixed code |

**Read this as accuracy, not as decks getting better or worse.** Only one fix
raised a win rate for a reason anyone wanted (the three Lorehold cards, worth
+0.8 points on their own). The rest removed effects the simulator was
crediting that the real cards don't have. Lorehold's drop is the single
clearest result: it had been winning partly on drain damage that was up to
three times too large.

### What still needs doing

1. ~~Regenerate the tables.~~ **DONE 2026-09-12**, all six, from empty caches.
2. ~~**The common-random-numbers leak.**~~ **FIXED 2026-09-13**
   (`KNOWN_ISSUES.md` §0z17). All eleven mid-game draws across five files now
   use per-effect addressed streams, and a new check asserts the invariant the
   old self-check structurally could not: after the opening hand, the game RNG
   is never touched again.

   **Correct the claim this entry used to make.** It said the leak "makes them
   noisier than the error bars claim". Measured before and after on the two
   swaps that motivated it, the pairing did not improve — the correlation moved
   by less than the noise, and downward on one of them. "15% of games diverged"
   is not "15% of the pairing was lost", because the dominant shared randomness
   is the opening shuffle and that was never broken. The defect was real and
   worth closing; its cost was smaller than this file implied.

   The consequence is a regeneration, not a correction: five engines' numbers
   move (Shilgengar's do not — it has no mid-game draws), so **all six tables
   need rebuilding.**
3. **Commit the staged card swaps — three of them, not four.** The two Lorehold
   swaps and the Azusa one are waiting only on the three-leg discipline below;
   Caldera Pyremaw's own row got *stronger* in the regeneration. The Rendmaw
   one needs a decision first, for the reason above.
4. **Re-read the queued items written before the batch.** Two have already
   turned out to be stale in opposite directions: item 8 called Erebos a cut
   candidate, and §0z10 moved it the other way (withdrawn 2026-09-12); §0z16
   found a card carrying contradictory labels in two decks. Closing an engine
   gap silently invalidates notes written while it was open, and nothing
   re-reads them.

**2026-09-13 also closed three long-open modelling gaps**, all measured, all
behind knobs, all with mutation-tested checks: the common-random-numbers leak
(§0z17, no precision gained — see the entry), **Ashaya's second clause**
(§0z18, **+0.0140** win rate on Azusa) and **§7's six recursion cards**
(§0z19, **+0.0220** on Lorehold, +0.0040 on Rendmaw), plus **§3 and §1b**
(§0z20 — the Altar's mana is spendable at last, and alternative costs finally
distinguish "cheaper and worse" from "dearer and better"; neither moved a win
rate). Five decks' numbers have moved and **all six tables need regenerating.**

Seven numbered issues were closed in the day: §0z17–§0z20 covering queued
item 19, item 15, §7, §3 and §1b.

**ALL SIX TABLES WERE THEN REGENERATED** from empty caches at N=15,000
(2026-09-13). 25 of 378 rows moved beyond their own old error bar and **no
already-significant row flipped sign**. Shilgengar came back byte-identical on
all 64 rows, which is the check that the work did not leak into a deck it had
no business touching. The one row worth acting on is **Ashnod's Altar**, now
−0.0012 ±0.0012 and significantly negative for the first time — and it got
there by being implemented, not neglected, which is the opposite of the two
traps that have cost this project withdrawn swaps.

There is also a standing limitation, not a bug: the opponents are an abstract
threat level rather than real cards, so roughly a third of every deck (removal
spells, counterspells) can't be evaluated at all — 117 of 379 nonland cards,
counted 2026-09-13. That is `KNOWN_ISSUES.md` §4 and it would be a rewrite,
not a fix.

---

## 2026-09-24: queued item 18's second half — the priority numbers, swept

`KNOWN_ISSUES.md` §0z44; `diagnostics/run_priority_sweep.py` is the harness.

The naive sweep priced at ~40 CPU-hours, so it ran as triage instead: size
the lever (FLAT and REVERSED tables), screen every nonland card ±2 at
N=5,000, confirm the 74 survivors at N=15,000 on seeds the screen never saw,
and measure the confirmed moves together on a third block. About three hours
of wall clock on four cores, most of it the screen. The A leg was shared
across arms, and the tool proved that sound three ways before a row was read
(a NOOP that watches every card changes zero games; `--mutate` makes it fire;
one arm reproduces `run_ab` exactly).

The first screen crashed on "Vault 11: Voter's Dilemma", whose name contains
the colon the arm labels were split on. Its four jobs were reported as FAILED
rather than read as zero, and the rerun resumed from the per-arm cache.

What came back: the tables matter everywhere except rendmaw at T20, four
decks' numbers survive every move tried, and karlov and tivit do not — tivit
by the widest margin, because its numbers put card draw ahead of the token
engines that actually win its games. Nothing was adopted; see §0z44 for why
that is the owner's decision.

---

## 2026-10-01: the seventh deck, Trostani, Selesnya's Voice

`KNOWN_ISSUES.md` §0z96; `docs/ORACLE_AUDIT_TROSTANI.md` is the card-by-card
sort.

The owner sent a one-column spreadsheet and asked for as much of each card's
text as could be modelled. The deck went in as a new engine because none of
the six shared its payoff: a tokens-and-copies deck whose commander turns
every creature entering into life, with Soul of Eternity making that an
exponent. The mechanism test was written before any measurement and caught
a real bug on its first run: a fetchland on an empty board took a Forest
over Temple Garden.

The first table had Luminarch Ascension inside its bar, along with
Caretaker's Talent and Growing Ranks. Their counters split them. The two
token payoffs fired rarely because the list makes few seed tokens, which is
the deck and not a defect. Luminarch fired almost never because the engine
read the pod's averaged chip damage as a life loss on every turn. Fixing
that was worth two points of win rate.

Adding the deck also moved the removal census, which is defined as every
list at the table. Four decks moved by one game in 3,000, were rebuilt, and
no row moved beyond its bar.


## Queued items answered or superseded, moved 2026-10-10 — moved from `CLAUDE.md`

Moved verbatim under the same precedent as the sections above, when
`CLAUDE.md` was condensed to its rules and the open queue moved to
`docs/QUEUE.md`. Items 22, 7 and 8c had been marked ANSWERED in place; item 20
and its two older entries were superseded by the ledger (`python -m
edhmc.pending`), which carries every one of those cards in its current state.
The section's own preamble is kept first, as it stood.

## Queued work

**Open items only.** Sixteen closed items — 19, 15, 1b/3, 9, 10, 13, 14,
14-old, 14b, 16, 16b, 17-old, 11, 12, 8, 8-old — moved to `docs/HISTORY.md` on
2026-09-15 with their evidence intact, following the precedent this section set
for itself when items closed before 2026-09-07 were moved there. Each names the
`§` that carries its measurement, and those ids are stable.

**Item 17 is closed** (§0z42: decking loses, and the pilot knows it) and
moved to `docs/HISTORY.md`; so is item 21, whose card is now committed; and so
are items 2 (Artist's Talent, §0z48), 4 (March's Elephant, §0z47), 8b
(Voice of the Blessed, §0z46) and 0b-i (Sunbird's decay, §0z59), closed
2026-09-25, and item 23 (triage and the ledger states, §0z78, §0z79),
closed 2026-09-29, and item 0c (Goldspan Dragon: staged, then WITHDRAWN
by the owner once §0z104 put it inside its bar at T20, §0z105), closed
2026-10-05. **Item 18
is half answered**: the ordering half is built and measured as a null
(§0z43), which leaves the `priority` numbers as the whole of it.


20. **ALL THIRTEEN LIVE PROPOSALS ARE NOW MEASURED** (§0z25, §0z26), across
    five decks and four engines. The two largest: **Bloodthirsty Conqueror
    +0.0328 ±0.0033** (karlov, a second Exquisite Blood on a body) and
    **Guardian Project +0.0279 ±0.0036** (azusa — CORRECTED in §0z28 from the
    +0.0481 first reported, which was measured with the card drawing twice;
    it is now inside the bars of Chocobo and Nissa, a member of the top set). Four rows are FLOORS with the missing clause
    named, and two are blanks explained by mechanism rather than by win rate —
    Sai makes 0.155 Thopters a game in a deck producing 51 artifacts, because
    it reads artifact SPELLS and tivit makes artifact TOKENS. **NOTHING IS
    STAGED:** §0c, every one of these shares a victim slot with its batch and
    needs a head-to-head against a named cut. Run `python -m edhmc.pending`.
    (Pitiless Plunderer, abandoned mid-implementation here for want of
    Treasures-as-mana in rendmaw (§0z26), was built with them and measured
    in §0z64.)

20-old2. **The previous entry.**
    **TWELVE PROPOSED CARDS ARE WAITING FOR A `candidates.py` BATCH.**
    THREE ARE DONE (§0z25, azusa batch 5, 2026-09-16): **Guardian Project
    +0.0481 ±0.0042** — reported then as the largest candidate number ever
    measured for that deck "with its upper bound checked"; **the bound read
    the wrong counter and the number is +0.0279 ±0.0036 (§0z28)** — Zendikar's Roil
    +0.0133 ±0.0029, and Splendid Reclamation −0.0013 ±0.0022, a blank whose
    proposal rationale was **backwards** (the deck's Loam/Excavator/Crucible
    package drains the graveyard it wanted to read). **TWO MORE ARE DEAD:**
    Heliod, Sun-Crowned and Underworld Breach were ALREADY MEASURED in the
    `karlov1` and `lorehold1` batches, both inside their bars — proposing them
    was a miss, and the fix is one grep. **Before proposing a card, grep
    `tools/candidates.py` as well as the deck list.** The remaining ten are in
    `PROPOSED`; run `python -m edhmc.pending`.

20-old. **The original entry, kept for its framing.**
    **FIFTEEN PROPOSED CARDS ARE WAITING FOR A `candidates.py` BATCH**
    (2026-09-16). Three per deck across karlov, rendmaw, lorehold, tivit and
    azusa, each with oracle text fetched from Scryfall and pasted verbatim
    into `edhmc/pending.py`'s new `PROPOSED` list. Run
    `python -m edhmc.pending` to read them with their rationale and their
    implementation cost. **Nothing is measured** — a Proposal has verified
    card text and an argument, and that is all. The next step for each is a
    batch entry in `tools/candidates.py` against the victim slot that deck
    already uses, then `python -m tools.candidates <batch> --n=15000`.
    Measurement is cheap (~152 CPU-seconds a card); making each card behave
    like its text is the real cost, and `implement` estimates it per card.
    **Two proposals are already REJECTED and kept**: Felidar Retreat and
    Omnath, Locus of Rage were written into MONO-GREEN azusa from memory and
    are off-colour. `check_proposals()` catches that now, and all four of its
    branches were proved to fire.

22. **ANSWERED: ONE OF KARLOV'S THREE NEGATIVE ROWS WAS THE §0j ARTEFACT, AND
    SWIFTFOOT BOOTS IS THE CUT** (§0z35, 2026-09-20). Decomposed against
    blanks that match the real card on progressively more of what `blank_like`
    drops: **Blood Artist's whole negative row is the two constants** — text
    alone it is +0.0024 ±0.0011, significantly POSITIVE, and it is not a cut
    candidate. **Mother of Runes (−0.0053 ±0.0021) and Swiftfoot Boots
    (−0.0044 ±0.0020) survive every arm**, so two of three are real. Their
    bars overlap and §0c forbids ranking two leave-one-out rows against each
    other, so the tie-break is mechanism and it is one-sided: cutting the
    Boots leaves both modelled channels standing, while cutting Mother of
    Runes closes `try_protect()` outright — `protection_cards` is a
    one-element tuple holding her alone — and takes the staged list's
    `shroud_sources` to one. **The Boots are the named cut for karlov's next
    add**, and §0z36 attached it the same day: `−Swiftfoot Boots
    +Bloodthirsty Conqueror` is +0.0401 ±0.0037 at T20 where the live staging
    is +0.0254, and `−Swiftfoot Boots +Alhammarret's Archive` is +0.0168
    ±0.0030 (larger than its own candidate row, because the cut is worth less
    than a blank). **The owner kept the Boots (2026-09-26, item 20b)**: the
    Conqueror stays staged over Soulmender, and the Boots remain the named
    cut for Alhammarret's Archive should that hold ever lift.


7.  **ANSWERED (§0z87)**: indestructible is priced per kind of answer from
    a census of the lists (`tools.removal_census`; spot 0.45, wipe 0.52 at
    six decks, 0.46 / 0.56 since the seventh, §0z96 -- below the old flat
    0.60). The knob moves no deck by 0.001, and
    indestructibility is worth at most 0.008 on any card in the lists.

8c. **ANSWERED (§0z71)**: Time Sieve may make up a shortfall from REAL
    artifacts of mana value 2 or less, only while Tivit is on the battlefield
    (`sieve_real_fuel="combo"`, the owner's two conditions). The original
    entry follows. **Time Sieve eats only TOKEN artifacts**, never Sol Ring,
    the signets or the artifact lands, all of which are legal fuel.
    Conservative and defensible, but a modelling choice. Extra turns also
    count against the horizon, which is now the only bound on the loop. §0m.

## 2026-10-11: what a session pays to start, measured from its transcripts

A review of the twenty session transcripts on disk. A session starts at 63-86K
tokens; `CLAUDE.md` is about 5K of that, and the rest is the harness. Nearly
every session then read `HANDOFF.md`, `docs/STATUS.md` and
`docs/ARCHITECTURE.md` whole (about 13K more), and the cost after that was
command output: the longest session ran 6,259 tool calls and twenty compactions.
Three changes, none to the simulation:

- `python -m edhmc.pending` printed `summary()`, 19 KB, on every run; its
  default is now `check_view()`, 1.9 KB: every check, every legality line and
  every staged cut, with the other states as counts. `--summary` is the old
  default. `tests/test_pending_summary.py` pins both sizes and that the default
  keeps every legality line and staged swap.
- `docs/STATUS.md`'s list of orphaned `results/` files and the spreadsheet
  table moved to a generated `docs/RESULTS.md` (10.2 KB to 7.9 KB); the
  citation counts are unchanged and `check_docs` checks the new file is current.
- `CLAUDE.md`'s table says a session need not read `HANDOFF.md`, and that
  `ARCHITECTURE.md` is read before changing code, not to orient.

## 2026-10-11 (later): `tools.where`, the engine modules one def at a time

The same transcripts showed the engine modules read in guessed `sed -n` ranges:
430 reads of `engine.py` and 360 of `azusa.py` and `lorehold.py` in one session,
about 2.5M characters. `python -m tools.where` answers from the syntax tree on
every call, so there is no generated index to go stale: a module's outline
(14 KB for `engine.py`'s 200 KB), every def of a name, one def's source with
the `Read offset=/limit=` that reads the same lines, and `--card NAME`, every
def around a line naming a card (§0z25). `tests/test_where.py` checks the
ranges against the source text, not the tree: every def line indexed, every
range starting on its first decorator and ending on its last body line.

## 2026-10-31 to 2026-11-02: piloting decisions, forked one turn at a time (§0z160-§0z164)

The owner asked first about Bolas's Citadel ("at what life value ... is it
worth it to win the game outright, even by going to 1 life"), then for the
same analysis on Necropotence, Sylvan Library, and lorehold's miracles with
Sensei's Top. Five sections, one method.

- **§0z160**: the Citadel's dig rebuilt to its text -- both main phases, the
  pod's turn, X = 0 (CR 107.3b; Debt to the Deathless had been draining 18 for
  7 life), Top / Necropotence / Konrad / Enlightened Tutor past the top. The
  staged swap moved from inside its bars to significant at both horizons, and
  digging to 1 for the win lost at every policy tried. Karlov's table rebuilt.
- **§0z161**: a floor that reads the pod's clock (`opponents.clock_floor`,
  next round's visible chip + 1) beat every fixed floor; ADOPTED by the owner
  as the Citadel's default, the karlov rebuild DEFERRED (queue item 29).
- **§0z162**: Necropotence's floor hardly binds; the lever is the hand
  target, and with Reliquary Tower out buying past seven wins. A decking
  guard on the buy, and an engine-wide gap: no maximum hand size anywhere
  (queue item 30). The Tower change HELD by the owner (item 29).
- **§0z163**: Sylvan Library's floor of 20 is already right, and every clock
  floor loses -- azusa gains almost no life, so life paid stays gone. A
  prediction written before the run (a clock reading the rest of the game
  lands level with 20) held at T20. Nothing adopted.
- **§0z164**: lorehold's Top is played right; holding miracle mana and
  holding spells for miracles both lose (§0t with its full sign). HELD by
  the owner (queue item 31). A latent `miracle_need` gap fixed on the way.

**How**: `engine.turn_knob` / `turn_cfg` sets a knob on one turn only, so a
seed replayed with it is identical up to that turn -- a paired fork of the
decision where it is made. A deep copy of a game does NOT reproduce it (the
engines key state on `id()`; 57 of 200 diverged), so every fork is a replay.
Each diagnostic (`run_citadel_allin`, `run_necro_policy`, `run_sylvan_policy`,
`run_lorehold_miracles`) checks that today's policy replayed reproduces the
baseline on every turn, picks "best by bin" on even seeds and reports it on
odd ones, and confirms leaders over whole games at N=60,000. Every default
was proved bit-identical on every staged list before anything was measured.
CLAUDE.md gained one lesson: a life floor is a margin over what the pod
takes before the life comes back, and the knob written as a floor is often
not what binds.

## 2026-11-02: the deferral protocol, read-only first (§0z165)

Reading §0z164's miracle hold back, the owner: "this is VERY optimistic and
not representative of a real player ... this type of thinking should be the
exception rather than the norm." The session proposed a protocol -- a
deferral is a bet, the default is to act, and a hold earns its place by a
measured payoff -- and the owner asked for its read-only first step.

- `tools/deferrals.py` derives every main-phase veto and reserve from the
  source and classifies each; `--check` and `tests/test_deferrals.py` (six
  mutations) hold it. Its first test run found the scanner tracing Proft's
  counter line instead of its `continue`.
- `diagnostics/run_deferral_census.py` counts, per site, how often the hold
  changed what was cast and what became of the card, through `sys.settrace`,
  with every traced game compared to its untraced twin. Two attribution
  faults were found on the way and fixed before the numbers were written:
  a card credited to the first of two vetoes (now "shadowed" and "joint"),
  and a Library of Leng card read as discarded when it was drawn back.
- What it found: lorehold's miracle hold keeps the deck's top end and about
  half of what it keeps dies in hand; lorehold's main-phase wipe gate is
  redundant with `pilot_may_cast`; shilgengar's ultimate reserve is the one
  hold outside lorehold worth forking. Queue item 32 holds the rest.

## 2026-11-03: lorehold's rummage and float, then the miracle policy adopted (§0z166-§0z168)

The owner asked whether, with no reserve, lorehold would hold miracle mana
only by accident, and how often its rummage cycles low-power cards. Reading
the off-turn float found it counted every Treasure twice and kept Apex
mana past its step (§0z166). The rummage turned out to pitch the deck's
non-miracle engines first -- but forked one round at a time (§0z167) no
other rule won at both horizons, because the permanents it pitches feed
Restoration Seminar and Profound Journey. The same session found that
`docs/KNOBS.md` had never listed a knob read through `turn_knob` (27 since
§0z161) and fixed the scanner. The owner then adopted no reserve, never
hold and the float fix, and kept the rummage: one rebuild of lorehold's
table on python 3.13.16, five rows beyond their bars, and the four staged
swaps re-measured, all standing (§0z168).

## 2026-11-03: karlov's deferred rebuild (§0z169)

The owner released queue item 29's rebuild, held since the clock floor was
adopted (§0z161). On python 3.13.16 it moved no row beyond its bar, which is
what a +0.0007 whole-game change should do to a leave-one-out table, and it
turned `check_docs` green for the first time since 2026-11-01. The three
staged karlov swaps were re-measured and stand; the Citadel's, on the clock
floor, did not shrink.

## 2026-11-04: the review, then the cleanup step (§0z170-§0z174)

The owner asked for a review of the recent changes. Re-measured on seeds
nobody had chosen with (§0z170), every adopted policy of §0z160-§0z168 held,
lorehold's at half its recorded T20 size -- the winner of a field graded by the
seeds that picked it. The review's largest open bias was queue item 30, and
the owner called it: "please model the discard step". The cleanup step went
into every engine (§0z171); its first run crashed on an aliasing defect in its
own removal (two equal Forests), and its first shift had two decks WINNING more
under forced discard -- which a rule that only removes cards cannot do. The
every-key diff named `karoo_bounces`, and behind it a land drop that played a
karoo onto an empty battlefield turn after turn (§0z172): a full point for
rendmaw, the session's largest number, from a defect nothing had looked at.
With it fixed, the rule costs about 0.004 in the decks it moves. Necropotence's
Tower target was adopted out of sample and Sylvan Library's floor kept
(§0z173); the six tables rebuilt in 29 minutes wall and moved no row beyond
its bar (§0z174).

## 2026-11-08: the turn's phases against the rules, then the tapped blocker (§0z182-§0z186)

The owner asked to continue the phase work of §0z176-§0z179. Four engines
took their land drop before main phase 1 only; a drop in either main phase
(§0z182) was worth +0.006 to tivit, which draws most after its land step, and
less elsewhere. Azusa's floating mana now pays for its Clues and Eye of
Ugin before it empties (§0z183): right, and inside its bars, the 0.001 that
§0z177 guessed. Then the owner asked for a review of every player's turn
against CR 500-514 (§0z184): the step order was sound, and ten things were
not. Three small ones were fixed at once (§0z185) -- the pod's end steps on
its first two turns, rendmaw's "each upkeep" cards at the opponents'
upkeeps (+0.004), and lorehold's cross-turn artifacts, whose fix LOST
0.002 because the old float had counted their mana twice. The largest was
that a creature which tapped to attack still blocked on the pod's turns:
fixed (§0z186), it costs every deck 0.04 to 0.10 at T20, a hold-back pilot
wins back up to 0.005, and `incidental_rate` 0.78 puts the mean T20 win
rate back where it was, out of sample to 0.004 -- rendmaw paying most for
attacking wide. By the owner's instruction nothing was rebuilt: all six
tables wait for one batch rebuild once the engine work is done (item 35).

## 2026-11-14 to 2026-11-15: item 46 -- the cheap half, three oracle re-audits, the labels (§0z206-§0z209)

The owner: "I would like to work on item 46", then the audits one deck at
a time, each followed by "fix the labels". Nothing was measured and no
game moved: every change was a label, a comment, a check or a document,
proved by `check_unchanged_decks` (bit-identical on all six decks at 400
and 2,000 seeds), by tivit's bytecode, and by re-rendering every table
from its cache with every numeric row unchanged.

**The cheap half** (§0z206): Woe Strider to PARTLY. §0z197 D's stale
statements, and twice as many again that item 44's flip had made false --
"your creatures never block" was written in a dozen places. Deathtouch is
read in full since the flip, so Bloodthirsty Conqueror and South Wind
Avatar became SCRIPTED. `audit_cards` checks the hand-typed `haste` and
`lifelink` (`tests/test_audit_keywords.py`, three mutations, exact sets);
the one disagreement was Lorehold, the Historian's haste, now tagged.

**The audits** (`docs/ORACLE_AUDIT_TIVIT.md`, `_SHILGENGAR.md`,
`_AZUSA.md`). §0z116 had read every engine against its text on 2026-10-07,
and only four cards had arrived since, all right. What the audits found
was the engine moving around unchanged lists: reasons written for the
count pod, a death hook left a no-op, a docstring listing six callers of a
function two of them called. The largest, open: Genesis Wave and Animist's
Awakening digging the whole library instead of its top (azusa); Lightning
Greaves' shroud beside five targeted blinks, and Tempting Contract's extra
Treasure (tivit); Requiem Angel counting Spirits (shilgengar); tutored
creatures firing no ETB (azusa). **The labels**: tivit's eleven SCRIPTED
cards and shilgengar's thirteen moved to PARTLY, Revel in Riches to
SCRIPTED; the shared wipe and route-answer reasons, rewritten, re-rendered
all seven tables, trostani's included because `test_metrics_and_render`
holds every table to its cache. Azusa's labels, and every behaviour fix,
are the owner's to call -- before the rebuild is cheapest.

## 2026-11-12 to 2026-11-14: item 44 -- combat made real, flipped, re-fitted, re-read (§0z197-§0z205)

The owner's order of work after §0z197's review of turns and combat: your
attackers die to blockers and you block, built step by step behind
switches that each restored the old rule exactly, with **no table rebuilt
until the batch was done**. Each step was OFF-identical, tested with its
mutation mode and measured on/off per deck:

- **A1** (§0z198): your attackers can die; the pilot's `safe_attackers`
  reads the blocks first, and pays on all six decks.
- **A2** (§0z199): the pod's combat step is real bodies attacking at a
  bridged rate; you block by the same evaluated rule.
- **A4** (§0z200): rivals lose life to each other -- the batch's pod came
  out WEAKER than the old one, the re-fit's job.
- The lifelink pilot (§0z201) was a null; the pod's hold-back (§0z202)
  worth at most 0.002; the pilot's read of the pod's bodies (§0z203) a
  little at T20 on two decks.

**The flip** (§0z204, 2026-11-14) moved the four switches into
`POD_DEFAULTS`; `experiment.POD_PRE_COMBAT` plays the old pod exactly.
**The re-fit**: `incidental_rate` 0.78 -> 1.45, chosen over the kill
timing because it lands on the target out of sample and holds the game
length too. The mean T20 held (0.470 -> 0.468); T10, not fitted, fell
0.229 -> 0.213; the decks spread (shilgengar +0.052 to karlov -0.043);
the CRN gain fell from ~15x to ~7x. `test_model_floors` failed on the
flip alone -- the weak pod showing -- and passed once re-fitted.

**The policy re-read** (§0z205) changed no default. A new liveness census
(`diagnostics/run_knob_liveness.py`) found three knobs the flip retired.
The split plan's blocker count, re-read to match the resolution, LOST
0.0020: the coherent read over-insures against blocks the pod declines,
so the formula's count stays. Every pilot policy's incumbent won its
sweep; azusa's `counter_target` turned out unreached by its list.

**The rebuild is held by the owner** (2026-11-14). Until it runs, the six
caches are SUSPECT for a real reason and `check_docs` fails on them; the
tables still describe the pre-flip pod at `63d20e7`.

## 2026-11-11: a review of the core, changing nothing (§0z192)

The owner asked for a review of the core -- the engines that decide a
pilot's actions and a card's evaluation -- with nothing changed, then for it
to be written down with tasks for the next session. The measuring machinery
held: `validate` at `+0.00`, the RNG sealed, a do-nothing list losing 92 to
96% of its games, and a real list drawing about its fair third of the pod's
attention when a clock fires. What the review sized is the frame the rows
are read in: two thirds to seven eighths of losses are the pod's clock, a
third to two thirds of wins had a rival's clock remove an opponent, and
scaling every hand-typed `threat` by half is worth +0.07 to +0.10 win rate,
more than any card in any table, while one card's number mostly sits inside
its bar. Smaller: the cast rule is one line written seven times with a ramp
bonus only rendmaw reads, the pod is fitted to its own past so the decks
win 0.31 to 0.62 at a table of four, and the tables sort by the proxy.
`diagnostics/diag_core_review.py` prints every number; queue items 39-43
are what it leaves, behind item 35's rebuild.

## 2026-11-11: the core review's queue items 39-43 (§0z193-§0z195)

The owner: "work on the queued items, 39 to 43". In the order the review
left them:

- **39** (§0z194): every hand-typed `threat` moved ±3, alone. 96 of 524
  moves confirmed on fresh seeds; 25 rows move past their own bar, and every
  commander's number is the largest lever in its deck. `threat` turned out
  to steer the pod's removal as well as its aim, so a higher number can win
  more. The owner chose the notes under the rows; tivit's four wait for item
  35. Closed.
- **40**: not started -- the owner's call, and it rides item 35's rebuild.
- **41** (§0z195): at a 0.29 baseline instead of 0.47 no row flips and
  every row shrinks to ~0.4. The rule is the owner's.
- **42** (§0z193): one `engine.cast_rank`, bit-identical on 28,000 games;
  the ramp bonus is a null out of sample. One default is the owner's.
- **43**: `tests/test_model_floors.py`. Closed.

`tools.validate` +0.00 on all seven engines after the cast-rule change.
A container restart killed item 41's first run; it was re-run whole. The
other session's §0z175 re-check (`965cb74`, docs only) was merged in.

## Queued items closed 2026-11-30 — moved from `docs/QUEUE.md`

**Item 55, closed by §0z285** (the owner, 2026-11-30: "Let's go ahead with item number 56 with 55 in mind for after"): `Board.__contains__` asks identity first, the same answer by construction; every active deck BIT-IDENTICAL and the staged lists identical on every output key at 2,000 seeds, so every VERIFIED cache stays VERIFIED. Azusa 57.3 -> 35.8 ms a game on this machine (-38%); the other engines unchanged.

55. **AZUSA'S BOARD CHECK, IDENTITY FIRST (the owner, 2026-11-28: "queue
    the fix as item 55"; §0z279).** Azusa plays about 6x slower than at
    `80cb14f` (28 -> 178 ms a game), most of it since §0z260's utility land
    step: `pm not in self.board`, inside a loop over the board, goes
    through `engine.Board.__contains__` -> `_find`, which compares each
    same-named entry with the dataclass `==`. The fix: check `q is perm`
    over the list first and fall back to the current rule only when no
    entry is the object itself. Tried in this session as a monkeypatch: the
    same games, 120 of 120. It is a change to `engine.py`, which is in
    every deck's fingerprint, so it costs `check_unchanged_decks` against
    the commit before it, AND the staged lists played at 2,000+ seeds
    (`build_pending`, §0z126) -- BIT-IDENTICAL is the pass condition, and
    then every cache is VERIFIED, not rebuilt. Re-time azusa's games after
    it, and grep the other engines for the same `not in self.board` /
    `in g.board` pattern inside a loop. Until it lands, azusa's rebuild leg
    does not fit the cloud's 2-hour cap (§0z280: a killed leg is not
    resumed by `rebuild_deck.sh`).

## Queued items closed 2026-11-28 — moved from `docs/QUEUE.md`

**Item 53, closed by its rebuild** (the owner, 2026-11-28: "go ahead and
rebuild the tables"): six tables at `6c9a661` on §0z266's pod, every
active cache CURRENT, no significant row changed sign, and
`tools.return_rank --write` run after it (§0z279). Azusa's leg could not
finish under `regen_tables.sh`'s 30-minute budget and was finished in the
coordinating session; the wall time was 10 h 57 min, 22 minutes without
it. What the rebuild left for the owner is in §0z279.

53. **BEFORE THE NEXT REBUILD: TWO DECISIONS THAT MOVE EVERY DECK (the
    owner, 2026-11-25).** "decisions before the rebuild: fix the removal
    census pattern, and turn on Item 52. Make a note of these decisions but
    we will make other fixes before rebuilding." Both are DECIDED and NOT
    STARTED; the owner's other fixes (§0z257 on) come first, then these,
    then one rebuild of every active deck -- each moves all of them, so
    doing either after the rebuild would cost a second one.
    - **DONE 2026-11-26 (§0z263)**, the owner: "go ahead with the
      removal census pattern fix". One card newly read (Angel of
      Serenity), the spot share 0.46 -> 0.451, rendmaw's baseline moved.
      **The census pattern** (§0z255): `tools/removal_census.py`'s spot
      exile rule reads "(another )?target" and misses "other target" --
      Angel of Serenity, read by hand since (`shilgengar.SERENITY_REACH`).
      Fixing it regenerates `decks/_removal.py`, so `DESTROY_SHARE_SPOT`
      moves for every deck. First list every card the fixed rule newly
      reads (not checked yet); delete `SERENITY_REACH` and its hook once
      the census reads the card (`check_serenity_reach` raises until then)
      and give Serenity an `ETB_RETURN_KNOBS` switch instead.
    - **Item 52's development gated by mana** (`pod_develop_gated`, §0z247):
      ON. Still open inside it, the owner's to choose: the re-fit -- alone
      it weakens the pod +0.114 on the mean, `incidental_rate` saturates
      short of it, and `threat_clock_shift` 4.985 holds it unevenly -- or
      first the look at why the calibrated boards outrun the pod's mana.
      Ask before building the re-fit.
      **LOOKED INTO FIRST, 2026-11-26 (§0z264)**, the owner: "look into why
      the pod's boards outrun their mana first". The gate's +0.118 is
      turn-1-3 costs (0.018; `pod_body_mv_cap`, built OFF, removes it),
      the answer reserve before bodies (0.037), pieces (0.008), and 0.054
      of real overcommitment. Open, the owner's: take the cap; keep or
      drop the reserve before bodies; then re-fit what is left (+0.054 to
      +0.100), by growth or by kill timing.
      **CAP TAKEN, GROWTH MEASURED (§0z265)**, the owner: "take the cost
      cap and measure the growth re-fit". The cap is the default (it moves
      today's mean by nothing). Growth alone saturates at about +0.03 over
      today (0.7 -> 2.0: +0.109 -> +0.032) but moves the decks evenly.
      Open: the second lever for the last ~0.036 -- a small kill-timing
      shift on top of growth 1.6, or dropping the reserve -- then one
      fresh-seed re-measure (§0z170) before the rebuild.
      **DONE 2026-11-26 (§0z266)**, the owner: "Drop the reserve before
      bodies then push to main". The gate is ON, no reserve before bodies
      (`pod_gate_reserve` False), `pod_growth_rate` 0.91 (the crossing,
      0.911); on fresh seeds +0.0083 against the old pod, every deck
      inside its bar. `experiment.POD_PRE_0Z266` restores the pod before.
    - **Left in this item: the rebuild of every active deck**, the
      owner's call. Both decisions are in; all six caches are SUSPECT.
      After it, `python -m tools.return_rank --write`: azusa's returns
      read its table's rows (§0z277), and `test_return_rank` E fails
      until they are the new ones.

## Queued items closed 2026-11-22 — moved from `docs/QUEUE.md`

**Item 37, closed by the owner the same day** ("I agree with item 37 and
leaving the seat as is"): every finding done (§0z184's status note), and
finding 9 -- you always take the first turn -- KEPT as the model's choice:
paired comparisons share the seat, so it moves absolute win rates and no
decision.

37. **The smaller turn-structure findings of §0z184 (6-9; 3-5 are fixed,
    §0z185; 2 and 10, §0z187)**, none of
    them urgent. In the order a session would take them:
    ~~Memory Jar and Bloodbat Summoner (8)~~ DONE 2026-11-17 (§0z228, §0z229); ~~shilgengar's `activations` inside
    main 2 and Black Market Connections at the first main phase (7)~~ DONE
    2026-11-15 (§0z215), a null; first
    and double strike, with Sunhome (6), which waits on attackers that can
    die to blockers and so moved into item 44 (§0z197); the seat you take (9), which is a model decision to
    write down, not a bug. **Shilgengar's timing pair (7) is in item 47's
    batch**, since it moves the baseline.
    **CHECKED 2026-11-22: NOTHING IS LEFT** (§0z184's status note): 6 is
    built (§0z198, first and double strike), 7 and 8 are done, and 9 is
    written down in §0z184 as the model's choice. Ready to close to
    `docs/HISTORY.md` when the owner agrees.

Checked item by item against the sections that closed it (the owner,
2026-11-22: "double check each"): its card work is done -- ward
(§0z224), cycling (§0z226), Woe Strider (§0z227), Memory Jar (§0z228),
§0z206's five floors (§0z230-§0z232) -- and its behaviour findings went to
item 47, closed 2026-11-15. What the three audits still hold (missing
clauses under PARTLY labels, Tier 4's piloting choices, azusa's utility
lands, Kambal) is in §0z207-§0z209, marked PARTLY RESOLVED, and in no
queue item.

46. **C-E of §0z197: the cheap ones, no rebuild. THE CHEAP HALF IS DONE
    (§0z206, 2026-11-14)**: Woe Strider is PARTLY_MODELLED; D's stale
    statements are corrected, with the ones the flip added ("your creatures
    never block"), and Bloodthirsty Conqueror and South Wind Avatar are
    SCRIPTED; `audit_cards` checks `haste` and `lifelink`, proved to fail
    (`tests/test_audit_keywords.py`). Every deck bit-identical at 2,000
    seeds. **THE THREE ORACLE AUDITS ARE DONE (2026-11-15)**: tivit §0z207,
    shilgengar §0z208, azusa §0z209 (`docs/ORACLE_AUDIT_*.md`); tivit's and
    shilgengar's labels are fixed. **Left, the owner's to choose from**:
    the audits' behaviour findings (each moves its deck's baseline, so
    before the rebuild is cheapest) -- tivit's Greaves-and-blinks, Tempting
    Contract, Grudge Keeper; shilgengar's Requiem Angel and landfall rule;
    azusa's Genesis Wave, Animist's Awakening and tutored ETBs first --
    azusa's labels; and card work for
    the add-card skill: ward (DONE, §0z224), cycling (DONE, §0z226), Woe Strider's sacrifice and escape (DONE, §0z227),
    Memory Jar (C and item 37; DONE, §0z228), and §0z206's five new floors (DONE, §0z230-§0z232) (the Vault's
    deathtouch, an animated land's reach and indestructible, Nissa's
    emblem, a token's reach, The Swarmweaver's delirium deathtouch). Any
    time; none waits on item 44.
    **The behaviour findings are collected, in order, in item 47**
    (2026-11-15), with azusa's labels; the card work stays here.

## Queued items closed 2026-11-20 — moved from `docs/QUEUE.md`

Closed 2026-11-20: the death step is "lethal", adopted by the owner with Woe
Strider's outlet turned on under it, and rendmaw rebuilt at `bc70579` on
python 3.13.18 (§0z233): no row beyond the wider bar, no sign flip,
`tools.repro_row` IDENTICAL. Moved verbatim:

51. **THE ALTAR'S DEATH STEP AFTER THE FLIP (§0z227).** `engine.activations`
    feeds Ashnod's Altar two tokens a turn beyond `altar_keep` (6) while Blood
    Artist or The Meathook Massacre is out, for the drains. The rule was
    written when your creatures never blocked; since §0z219 a token is a
    blocker on the pod's turns. Woe Strider's free outlet, run under the same
    rule, measured -0.0003 +-0.0003 at T20 and lower final life, so it is
    off by default. **Measure the Altar's step on and off** (it has no switch
    yet: add one, the old rule the default until measured) and, if it costs,
    look for the pilot's rule -- sacrifice only a token that is not needed to
    block, or only for a lethal drain. Rendmaw only; a rebuild if the
    default changes.
    **BUILT AND MEASURED 2026-11-20 (§0z233)**: `altar_death_step`, four
    arms. On fresh seeds at N=60,000, `"lethal"` (sacrifice only when the
    drains finish an opponent) beats the old rule by +0.0003 / +0.0006 and
    beats `"none"` and `"safe"`. **ADOPTED BY THE OWNER 2026-11-20**, with
    Woe Strider's outlet turned on under it; rendmaw's rebuild follows, and
    is all that is left of this item.

## Queued items closed 2026-11-16 — moved from `docs/QUEUE.md`

Closed 2026-11-16: every decision of the old pod re-measured on the new (§0z220); tivit's §0z44 priorities, a null now, kept by the owner ("keep tivit's priorities").

48. **AFTER THE REBUILD: what was decided on the old pod (order of work,
    step 4).** **DONE 2026-11-15 (§0z220), but for one owner decision**: all
    eleven staged swaps stand at both horizons; Time Sieve 11 stands;
    karlov's §0z44 pair is significant at T10 only; tivit's §0z44 joint
    (Tempting Contract 8.5, Mirkwood Bats 10, Rhystic Study 7.5) is a null
    on fresh seeds -- keep or revert is the owner's. The tables are
    readable (§0z219). Every decision below was measured before item 44's flip
    (§0z204), on a pod where attacking was free and nobody blocked.
    - The eleven staged swaps (`python -m edhmc.pending`): one paired
      `run_ab` each on the new default, N=15,000, both horizons, as §0z81
      did after the last engine change of this size. A swap inside its
      bar goes to the owner as that, not as a withdrawal.
    - The adopted priority moves of item 18 (karlov, tivit, Time Sieve):
      swept on the formula pod (§0z205 says so). Re-run
      `diagnostics/run_priority_sweep.py` on fresh seeds (§0z170).
    - Read the rebuilt tables for the cards item 44 made live (its "text
      it makes live" list): a row that did not move is the tell of a
      mechanism that does not fire (check the counters first).
    - The noise floors: the CRN factor fell from ~15x to ~7x at the flip
      (§0z204), so expect wider bars at the same N. If the floors are too
      wide to read, that is a finding for the owner, not a reason to
      change N in one place.

## Queued items closed 2026-11-15 — moved from `docs/QUEUE.md`

Closed 2026-11-15: item 47's batch done (§0z210-§0z216), and item 44's one rebuild run on the owner's call (§0z219). §0z217 and §0z218 (Tivit and Deadeye as a combo, the Clue dig) were added to the batch the same day, before tivit's leg.

44. **A1 AND A2 OF §0z197, FIRST (the owner, 2026-11-12): your attackers
    can die to blockers, and you block.**

    **STATUS 2026-11-14, LATER: THE POLICY RE-READ IS DONE (§0z205); ONLY
    THE REBUILD IS LEFT.** No default changed: every pilot policy's
    incumbent wins on the new pod (`hold_back_pad` 10, `your_chump_floor`
    10, `pilot_life_value` 0, `attack_safety` and `hold_back` on, rendmaw's
    Doll nest); the flip retired `blocker_toughness`, `pod_block_policy`
    and `pod_blocker_deaths`; the split plan keeps the formula's blocker
    count (`split_blockers`). Azusa's `counter_target` is unreached by its
    list -- re-measure when Bristly Bill or Dancing from Dark to Dawn is
    proposed. **Next: the one rebuild (`parallel-rebuild`) -- HELD BY
    THE OWNER, 2026-11-14 ("lets hold on the rebuild for now").** Until it
    runs the six caches stay SUSPECT and `check_docs` fails on them.

    **STATUS 2026-11-14: FLIPPED AND RE-FITTED (§0z204).** A1, A2, A4 and
    the pod's hold-back are the default (`opponents.POD_DEFAULTS`;
    `experiment.POD_PRE_COMBAT` restores the old pod exactly), and
    `incidental_rate` is re-fitted 0.78 -> 1.45 (crossing 1.453; out of
    sample mean T20 0.4616 against 0.4612, game length held). At N=15,000
    the mean T20 is 0.4702 -> 0.4680; T10, not fitted, 0.229 -> 0.213. The
    CRN factor fell (~15x -> ~7x; paired SE +10%). **All six caches are
    SUSPECT for a real reason -- never `--verified`.** Left, in order:
    (1) re-read the policies written while the gap was open (§0z5; the list
    is in §0z204) and re-sweep `pilot_life_value`; (2) the one rebuild, the
    owner's call.

    **STATUS 2026-11-13: A1, A2 AND A4 BUILT, ALL OFF** (A4: §0z200,
    `rival_combat` -- rivals lose life to each other; it came out of item
    45 into this batch, the owner's call). A1 (§0z198):
    `attacker_deaths`, evaluated blocks, first and double strike, the
    pilot's `safe_attackers`. A2 (§0z199): `you_block`, the pod's combat
    step a combat of bodies (the rate a bridge to the formula), the pod's
    read of your blocks (`pod_safe_attack`), your blocks by the same rule,
    tapped attackers that do not block, the crown an event. OFF proved
    identical both times and the caches VERIFIED; ON measured per deck,
    alone and together. **What is left before the defaults flip**, each the
    owner's to call: the flip, the re-fit (§0z195) and one rebuild -- the
    pre-flip list is DONE (`predicted_chip` reads the bodies under A2,
    §0z203). The
    lifelink pilot was MEASURED and is a null (§0z201, `pilot_life_value`
    stays 0; re-sweep after the flip). The pod's hold-back is BUILT
    (§0z202, `pod_hold_back`, OFF), worth at most 0.002 to you, and
    recommended for the flip at pad 10.

    **TEST EACH CHANGE; DO NOT REBUILD THE TABLES DURING IT** -- not one
    deck, not at the end of a step. "There is no point when there is so
    much to do." The tables stay as built at `63d20e7` until the batch is
    done and the owner calls a single rebuild. The protocol:

    - Every rule lands behind a cfg switch that restores the old rule
      exactly (every fix since §0z42 has), and **lands default OFF**. Off
      is bit-identical by construction, so each deck's moved fingerprint is
      cleared the usual way -- `check_unchanged_decks` against a worktree
      at the cache's `built_commit`, then `cache_manifest --verified` -- and
      `check_docs` stays green.
    - Each step is TESTED, not tabled: a pinned mechanism test with its
      mutation mode (written before it is run, §0z11), `python -m tests`
      and `--mutate`, `tools.validate` +0.00, and a paired on/off run per
      deck (N 6,000 or more, both horizons) reporting win rate, the baseline,
      every output key that moved (§0z32) and the new mechanism counters
      (attackers lost, blocks made, blockers lost, kills by block).
    - The defaults flip TOGETHER at the end of the batch. Then the pod is
      re-fitted once (the fit rule, §0z195; `incidental_rate` as in
      §0z186), the policies written while the gap was open are re-read
      (§0z5), and the owner calls one rebuild (`parallel-rebuild`).
    - If a default is flipped mid-batch anyway, the caches it moves are
      SUSPECT for a real reason: **never clear them with `--verified`**;
      `check_docs` fails on them and each commit says so.

    **THE OWNER'S DECISIONS (2026-11-13)**, asked on 2026-11-12:

    1. *The pod's block rule*: each defender **evaluates the situation**
       rather than following one fixed rule -- chump, trade or decline.
    2. *Your block rule*: the same. "Utility creatures do not block
       normally unless under large pressure."
    3. *Which bodies attack, and how well the pod plays*: **the opponents
       play as close to optimally as possible.**
    4. *A roll or an expectation*: left to the session ("your call"). The
       recommendation, adopted unless the owner overrides it: **the attack
       becomes discrete by construction** -- real bodies attack, real
       blocks, real damage -- rather than a lognormal spread laid over the
       formula (§0z170's test device). Every new random draw is CRN-addressed
       (§0z17), the old formula stays behind the switch, and the PILOT keeps
       reading an expectation of the pod's next swing, never the swing
       itself (§0z170: "a pilot who knows the next swing to the point is
       not a pilot"). The cost to check: a wider noise floor, read off
       `tools.validate`'s CRN factor before and after.

    **What "optimal" means here, so it can be built and tested.** A
    one-decision evaluation by each player, from the information that
    player has -- the visible boards, life totals, commander damage and
    each creature's value -- and never from hidden or pre-rolled state
    (your hand and library, the kill turns, the CRN streams). Not a game
    tree: azusa's boards reach thousands of creatures, so every decision
    stays greedy or closed-form, O(n log n) at worst. A defender blocks
    first to survive (lethal, commander damage included) at the least
    value lost; otherwise only where the block is free (the blocker
    lives) or a trade it wins on value; a utility creature blocks only
    under pressure. An attacker is sent where it is not blocked at a loss
    and its absence does not open its owner to a lethal crack-back. Any
    tuned piece of either policy is re-measured on fresh seeds before its
    size is quoted (§0z170).

    **What the decisions require, each a new judgement to say out loud**:
    the bodies need a POWER (they carry toughness, mana value and colour
    today, `PodBody`) and a ROLE or value (utility vs combat), and so
    distributions nobody has data for. Your side needs the same value per
    creature (an engine, a mana creature, the commander). **Your pilot is
    upgraded in the same work**: an optimal pod against a pilot that
    attacks by a fixed rule measures the pilot's errors, not the cards
    (§0z184's hold-back lesson, §0v). Expect the mean win rate to fall
    and the pod to be re-fitted (§0z195: a stronger pod shrank every row
    to ~0.4 and flipped none). And A4 sits inside A2: once the pod
    declares attacks, an attack at a rival either takes that rival's life
    (A4 resolved) or goes nowhere as today -- decide it there, not later.

    **Knobs re-derived or retired by it**: `block_share`,
    `flier_block_share`, `blocker_toughness`, `goad_block_share`,
    `incidental_rate`, `combat_share`'s `1/(1+blockers)`, `hold_back` and
    `hold_back_pad` (§0z186, §0z191), `attack_tax_deflect`.

    **Text it makes live, to be pinned as it does**: first and double strike
    (Lyra Dawnbringer, Sunhome -- §0z184 finding 6, which item 37 hands
    here), an attacker's toughness and indestructibility, protection
    (Auriok Champion, Greensleeves), reach (Arasta of the Endless Web,
    Rendmaw, Ancient Greenwarden, Longshot, The Dawning Archaic),
    deathtouch and lifelink on a block, Bloodghast's "can't block",
    Sakura-Tribe Elder's chump-then-sacrifice, Ghostly Prison and
    Propaganda as taxes on declared attackers, Mother of Runes' protection
    on a blocker.

47. **THE PRE-REBUILD BEHAVIOUR BATCH (order of work, step 1).** The
    findings of the three oracle re-audits (§0z207, §0z208, §0z209) and of
    §0z184 and §0z197 where the engine plays a card AGAINST its text and
    the fix moves the deck's baseline. Collected from items 46, 37 and 45
    so that one session can take them; those items keep the rest. The
    numbers in brackets are each audit file's own
    (`docs/ORACLE_AUDIT_<DECK>.md`), which has the code site and the text.
    **Nothing here is measured**: a size below is the audit's reading of
    the text, not a win rate.

    In this order (largest reading of the text first, per deck):

    - **azusa**: ~~Genesis Wave tutors the three biggest permanents in the
      whole library where the text reveals the top X (1)~~ **DONE
      2026-11-15 (§0z210)**: -0.0034 / -0.0039 at T10 / T20, the old
      rule's tutor for the mana-value-6 creatures; the mill costs nothing
      measurable. ~~Animist's
      Awakening takes the first four lands anywhere where the text
      averages 1.7 from the top four (2)~~ **DONE 2026-11-15 (§0z211)**:
      -0.0059 / -0.0051, 1.3 lands a cast where the old rule took 4;
      ~~a tutored or Waved creature fires no ETB -- `AzusaGame.etb` is
      called by `resolve` and Springheart's copy only (3)~~ **DONE
      2026-11-15 (§0z212)**: +0.0017 / +0.0042; ~~Chord of Calling at a
      fixed X=4 with no convoke, against trostani's `convoke_pool` and
      `x_plan` for the same card (8, §0z197 A7)~~ **DONE 2026-11-15
      (§0z213)**: one shared rule, +0.0087 / +0.0049; ranking by size
      instead of priority is a null. ~~Then azusa's four labels (6-9)~~
      **DONE 2026-11-15**: items 6, 7, 9 to PARTLY, Tier 3's reasons
      corrected, the table re-rendered. **Azusa's part of this batch is
      done.**
    - **tivit**: **DONE 2026-11-15 (§0z214)** -- items 2-6 and 8 below,
      each behind its own switch, plus Nadier's Nightblade's life (found
      re-reading the text); together -0.0063 / -0.0026. Was: Tempting
      Contract makes `1 + takers` Treasures where the
      card gives `takers` (2); Grudge Keeper puts all its damage on one
      opponent where each voter loses 2 (3); `on_creature_death` is a
      no-op, so Nadier's Nightblade, Disciple of the Vault and Marionette
      Master never hear a creature die -- and creatures die in combat
      since item 44 (8); `convert_the_pile` and Custodi Squire (4-6).
    - **shilgengar**: **DONE 2026-11-15 (§0z215)** -- the five below, each
      behind its own switch; every one a null on this list. Was: Requiem Angel tests the token's name, so Bloodghast
      and Kokusho, both Spirits, each make a Spirit
      (1; `_evasion.CREATURE_SUBTYPES` has the answer); the two landfall
      rules in `land_step` (2); combat lifelink read after the counters
      land (3); and item 37's timing pair -- Black Market Connections at
      the first main phase, `activations` inside main 2.
    - **DONE 2026-11-15 (§0z216), the owner's policy**: tivit's Lightning Greaves (1). Shroud
      protects Tivit while five targeted blinks still target it. Whether
      Greaves stays on Tivit (and the blinks lose their best target) or
      comes off is a piloting policy; measure both and bring the numbers.

    **How each fix lands** -- the form every fix since §0z42 has taken:

    - Read the oracle text from Scryfall again; the audit is dated.
    - A cfg switch that restores the old rule exactly, and the new rule
      the default: the caches are already SUSPECT for a real reason, so
      there is nothing to keep bit-identical for. Prove the switch OFF
      plays the commit before it, every output key hashed (§0z32).
    - A pinned mechanism test with its mutation mode, the expected set
      written before the run (§0z11); `python -m tests` and `--mutate`.
    - `tools.validate` at `+0.00`, before and after.
    - A paired on/off run on the one deck, N 6,000 or more, T10 and T20:
      win rate with its bar, every output key that moved, and the
      mechanism counter that should move (§0z172). A fix that makes a new
      outcome possible gets the naive pilot measured too (§0z42).
    - A new `§` in `KNOWN_ISSUES.md` per deck with the numbers; the
      audit file's STATUS block updated; `tools.knobs --write`.
    - **No table is rebuilt** (item 44's protocol still holds), and no
      cache is cleared with `--verified`.

    Blind to (§0z15): rendmaw, lorehold and karlov were last audited on
    2026-09-03, before POD_V4 and item 44. Tivit's list had not changed
    either and its audit found 29 items. Re-auditing those three before
    the rebuild is the owner's call; it is not in this batch.

## Queued items closed 2026-11-11 — moved from `docs/QUEUE.md`

Item 35 closed the same day: the owner, "go ahead and rebuild". Six legs at
`63d20e7`, wall time 18.5 min, every gate green (§0z196). Moved verbatim:

35. **Rebuild tivit's table for the withdrawn Anointed Procession,
    lorehold's, karlov's and shilgengar's for §0z182, azusa's for §0z183
    and rendmaw's for §0z185 (the
    owner, 2026-11-08: "do not rebuild tivit, save it as a to do"; §0z181).**
    -Plains +Anointed Procession is WITHDRAWN (`edhmc/ledger/tivit.py`), so
    `build_pending("tivit")` plays Plains again and the table at `b7f3788`
    describes a list that is no longer the baseline. Until this runs:
    - tivit's cache reads **SUSPECT** and `check_docs` fails on that one
      check. It is a STAGING-induced SUSPECT, so it is never cleared with
      `--verified` (CLAUDE.md, Caches): only a rebuild clears it.
    - `python -m tests` fails one case for the same reason,
      `test_metrics_and_render` C for tivit (its committed table no longer
      re-renders from the cache against the current list), in plain and
      `--mutate` mode. Every other module passes.
    - tivit's rows are measured with Anointed Procession in the deck and
      Plains out; read them as such, and do not quote Anointed Procession's
      row as a candidate value for the list as it stands.
    - **§0z182 (2026-11-08) widens it to FOUR decks**: the land drop in
      either main phase moved lorehold's, karlov's, tivit's and shilgengar's
      games, so their caches read SUSPECT (an ENGINE-induced SUSPECT whose
      games differ: `--verified` cannot clear it either). Rendmaw's and
      azusa's are VERIFIED. `check_docs` fails on the four until the
      rebuild; `test_metrics_and_render` C still fails on tivit only, since
      the other three tables still re-render from their caches. Rebuild all
      four at once, by the parallel-rebuild skill (one leg per deck), at the
      commit that carries §0z182.
    - **§0z183 (2026-11-08) adds azusa**: its floating sink moved azusa's
      games (inside its bars), so azusa's cache is SUSPECT too. FIVE decks:
      lorehold, karlov, tivit, shilgengar, azusa. Rendmaw's alone is
      VERIFIED.
    - **§0z185 (2026-11-08) adds rendmaw**: its seat upkeeps moved its
      games. ALL SIX active decks are now SUSPECT; this is a full parallel
      rebuild.
    - **§0z187 and §0z188 (2026-11-08)** moved rendmaw's and azusa's games
      again (until end of turn at cleanup, the main-2 land drop, Beastmaster
      Ascension's static); nothing else. Still the same six-deck rebuild.
    - **§0z189 (2026-11-08)** moved karlov's (the Citadel's floor read with the
      coming attack tapped); nothing else.
    - **§0z191 (2026-11-09)**: `hold_back_pad` 10, ADOPTED by the owner, moved
      every active deck's games. "Do not rebuild any decks yet": the same
      six-deck batch.
    - **§0z194 (2026-11-11)**: the THREAT-SENSITIVE notes are rendered in five
      tables; tivit's four (Time Sieve, Tempting Contract, Master of
      Ceremonies, Teleportation Circle) appear when its table is rebuilt.
      `tools/ablation.py` moved, so every fingerprint did; nothing else.
    - **§0z193 (2026-11-11)**: the cast rule's ramp bonus set to 0 everywhere
      (the owner) moved rendmaw's games; nothing else.
    - **Item 40 (closed, 2026-11-11)**: six tables (trostani's included) are sorted by win rate;
      tivit's is re-sorted when it is rebuilt.
    - **Item 41's half is BUILT** (§0z195): a rebuilt cache keeps the
      baseline under `(baseline)`, its table prints it, STATUS shows it.
    - **WAIT FOR THE OWNER'S CALL** (the owner, 2026-11-08): no rebuild after
      any single engine fix, item 36 included. One batch rebuild of every
      active table once all the engine work is done; until then the six
      SUSPECT caches and `check_docs`' one failing check are expected.
    - **To run it**: `DECKS=tivit ./tools/regen_tables.sh` on python 3.13 with
      the tables' pins (`numpy==2.4.6 scipy==1.18.1 openpyxl==3.1.5`), or one
      leg of `.claude/skills/parallel-rebuild`; then diff against the table it
      replaces, `cache_manifest --write`, `status --write`, `check_docs`
      green, and close this item to `docs/HISTORY.md`. Batch it with the next
      rebuild if one is coming.

Item 40 closed the same day: the owner, "yes, sort by winrate"; six
tables re-rendered (trostani's included), only the order and two header
lines moved (§0z192).
Moved verbatim:

40. **Sort each table by win rate, the objective (§0z192, finding 5).**
    `tools/ablation.py`'s `render_table` orders every section by damage at
    T20, so karlov's largest win-rate row prints last in its section and a
    reader takes the proxy's order for a ranking. Sort by the last
    horizon's `won`, keep the damage columns, and say in the header that
    the order is not a ranking inside the noise floor (§0e).
    - It is a RENDERING change: no game moves. Re-render every table from
      its cache and diff -- only row order may change -- and
      `tests/test_metrics_and_render.py` case C is that check.
    - `tools/ablation.py` is in every cache fingerprint, so every cache
      reads SUSPECT after it (they do today, item 35). Do it in the same
      batch as item 35's rebuild, not before; the owner's call whether the
      order changes at all.

Items 41 and 42 closed the same day on the owner's word: "keep the fit
rule for item 41, and set the ramp bonus for each deck the same (0)"
(§0z195, §0z193). Item 41's cheap half moved to item 35. Moved verbatim:

41. **What is the pod calibrated to? MEASURED (§0z195, 2026-11-11); the
    rule is the owner's.** At `threat_clock_shift` 7.5 the mean T20 win
    rate falls from 0.47 to 0.29: 0 of 71 rows flip, every staged swap stays
    positive (azusa's Ka-Zar and Evolving Wilds fall inside their bars),
    order inside a deck holds (Spearman 0.76-0.97), and rows shrink to a
    median 0.39 of their size. Sol Ring shrinks most, UNEXPLAINED.
    - **The owner decides**: keep the fit rule and write down that sizes and
      absolute win rates are not comparable across decks or calibrations
      (no rebuild; the recommendation), or a fixed target (a parallel
      rebuild, and ~4x the games to hold today's resolution).
    - Cheap and separate, riding item 35's rebuild: print each deck's
      baseline win rate in `docs/STATUS.md` (`ablation.py` must keep the
      baseline in its cache first).

42. **One cast rule: BUILT (§0z193, 2026-11-11); one default is the
    owner's.** Every main phase ranks through `engine.cast_rank`,
    bit-identical on 28,000 games. The `ramp` bonus (`ramp_rank_bonus`;
    rendmaw 3, the rest 0, as before) is a null out of sample in all three
    decks carrying the tag: rendmaw without it +0.0011 ±0.0033, tivit with it
    +0.0018 ±0.0027 at T20. Left: keep the per-deck defaults (nothing moves),
    or set rendmaw to 0 for one rule everywhere (rendmaw's games move,
    inside its bar: item 35's batch).

Item 39 closed the same day: measured (§0z194), and the owner chose the
first proposal, "add the notes under the 25 rows"; the notes are rendered
in five tables and tivit's four wait for item 35's rebuild. Moved verbatim:

39. **Which rows rest on their `threat`: MEASURED (§0z194, 2026-11-11);
    what is left is the owner's.** 96 of 524 single-card ±3 moves confirmed
    on fresh seeds; **25 rows move past their own table bar**, three could
    change sign (karlov's Dawn of Hope and Well of Lost Dreams, shilgengar's
    Black Market Connections), and every commander's -3 is worth +0.012 to
    +0.030. `threat` also picks which permanent the pod's removal hits, so a
    higher number can WIN more (a lightning rod). The list is
    `python -m diagnostics.run_threat_sweep list`.
    - **The owner decides**: (1) a note under each of the 25 rows, as PARTLY
      rows carry theirs (a rendering change; rides item 35's rebuild with
      item 40) -- the recommendation; or (2) a derived rule for `threat`,
      which must serve both the share and the removal target and moves
      every baseline (a parallel rebuild; after item 41 is decided).
    - **Never adopt a threat because it scored better**: `threat` is how the
      table sees a card, not the pilot's choice.

Item 43 closed the day it was queued: `tests/test_model_floors.py` pins the
floors §0z192 found holding (4 cases, every active deck; plain 4 of 4,
`--mutate` 2 of 2 with both expected sets written before the run and right
on the first). Moved verbatim:

43. **Pin the floors §0z192 found holding.** Two facts that would be loud
    if a pod change broke them and that nothing checks today:
    a do-nothing list (every nonland a blank sorcery) wins under 0.06 and
    loses over 0.90 at T20 in every active deck; and a real list's mean
    `your_share` when a clock fires with three opponents alive sits in
    0.25 to 0.40. `diagnostics/diag_core_review.py anatomy` computes both.
    - A new `tests/test_model_floors.py` at a few hundred seeds a deck,
      bands wide enough for that N, with a `--mutate` mode whose expected
      failures are written BEFORE it is run (§0z11): `threat_of` returning
      0, and the clock aimed at you always, should each break exactly the
      case that names it.
    - Small; any session. It is the review's sanity check made permanent.

## Queued items closed 2026-11-09 — moved from `docs/QUEUE.md`

Item 38 closed the day after it was queued: the owner adopted pad 10 for
every deck ("Adopt pad 10 for every deck ... Do not rebuild any decks
yet"), §0z191. Moved verbatim:

38. **`hold_back_pad`: an adoption decision for the owner (§0z191).** Swept
    on six decks and the pick re-measured on fresh seeds (40000..54999): pad
    10 is +0.0010 ±0.0007 at T20 and -0.0005 ±0.0004 at T10 against today's
    0, a horizon trade carried by rendmaw (+0.0036) and azusa (+0.0022), with
    tivit paying at T10. Leave it, adopt 10 for every deck, or measure a
    per-deck pad (rendmaw and azusa at 10) on its own out-of-sample block
    first. Any adoption moves every active deck's games: item 35's rebuild.

## Queued items closed 2026-11-08 — moved from `docs/QUEUE.md`

Item 36 closed the same day it was queued: the rule, vigilance, tivit's
taps and the hold-back pilot (§0z186), and the calibration adopted by the
owner ("adopt 0.78"), held out of sample. Moved verbatim:

36. **Your tapped creatures block on the pod's turns (§0z184, finding 1; the
    owner, 2026-11-08). DONE but for one decision (§0z186).** The rule
    (`untapped_blockers`), vigilance from Scryfall (`_evasion.VIGILANCE`),
    tivit's attackers tapping and the hold-back pilot (`hold_back`
    "lethal", adopted) are in; every deck loses 0.041-0.105 at T20 to the
    rule and the pilot wins back up to 0.005. **Left, the owner's: the
    calibration.** `diagnostics/fit_pod_knob.py` puts the mean T20 win rate
    back at the old pod's with `incidental_rate` 0.776 (0.8 also restores
    the mean game length, 10.42 against 10.43); the default stays 1.0 until
    the owner adopts it or names another target.
    - **DO NOT REBUILD AFTER THIS ITEM** (the owner, 2026-11-08): "will do a
      batch rebuild once all the engine work is done". The tables stay
      SUSPECT until then; item 35 is that batch.

## Queued items closed 2026-12-20 — moved from `docs/QUEUE.md`

Closed by §0z337: the five notes reworded to cite their `§` alone (house
shares shilgengar's Teferi's Protection string, so six notes, three
tables), every table re-rendered from its cache, only those lines moved,
every active cache recorded VERIFIED, no rebuild. The check the item asked
for is `tests/test_removed_switches.py` case D.

61. **THE ABLATION TABLES' NOTES NAME REMOVED SWITCHES (§0z336).** Card
    notes in `tools/ablation.py` cite a switch Stage 3.4 removed (§0z335)
    in backticks, as if it were a knob: `nylea_any_land` (azusa),
    `despair_etb_returns`, `ruins_etb_returns`, `serenity_etb_returns`
    (shilgengar), `teferi_full` (shilgengar, house). Reword each to cite
    its `§` alone. `ablation.py` is in every fingerprint: re-render every
    table from its cache, diff (only those lines may move), and record each
    cache `--verified` with that evidence; no rebuild (§0z27). A check that
    no printed note names an `engine.REMOVED_SWITCHES` entry would keep it
    closed.

## Queued items closed 2026-12-19 — moved from `docs/QUEUE.md`

Closed by §0z336: the engine refactor's Stage 4, the rebuild freeze lifted
and one parallel rebuild of every deck with a cache, eight tables at
`0da151e`. The plan and its log stay in `docs/ENGINE_REFACTOR.md`.

59. **THE ENGINE REFACTOR (the owner, 2026-12-15; §0z328).** "Since we're
    now up to many decks at this point, it makes more sense to centralize
    everything for future expansion." One turn, one combat, one cast loop
    and one mana pool on `engine.BaseGame`, every engine a set of hooks on
    them, as `HouseGame(SagaGame)` already is. **The plan, its rules, its
    stages and its log are `docs/ENGINE_REFACTOR.md`**; continue from its
    first open box. With it, the owner's **REBUILD FREEZE**: "no tables are
    to be rebuilt and no reminders about rebuilding are to be sent until the
    engine work is done" (`edhmc/registry.py`'s `REBUILD_FREEZE`; LIFTED
    by the owner 2026-12-19, Stage 4, and its test deleted with it). Stage 0 DONE 2026-12-15, Stage 1 (one
    turn for every engine) DONE 2026-12-16 (§0z328). `trostani_hold_back`
    FLIPPED ON by the owner (+0.12 at T20, nearly all of it §0z198's safe
    attackers); `trostani_late_land` and `trostani_held_window` stay off
    (nothing measurable). Stage 2.1 (combat) DONE, 2.2's shared pieces
    DONE; 2.2's loop skeleton SKIPPED (the owner). §0z329 FIXED: azusa
    taps on declaration with NO switch, rendmaw's combat_damage, the lethal
    stamp. **Noted (the owner)**: remove the switches that restore a rules
    violation (ENGINE_REFACTOR 3.4). The rules rule is in CLAUDE.md (the
    owner approved it). Stage 2.3 (mana) DONE 2026-12-18 (§0z330-§0z332):
    `tivit_shared_mana` FLIPPED ON, azusa's three rules-restoring
    switches REMOVED (the owner). Stage 3 DONE 2026-12-19 (§0z333-§0z335):
    the structural test, the contract in `BaseGame`, the new-deck
    template, and every switch that restored a rules violation or a
    misread card text removed. Stage 4 called by the owner 2026-12-19:
    the freeze lifted; the parallel rebuild is the last box.

## Queued items closed 2026-12-18 — moved from `docs/QUEUE.md`

Closed by §0z334: `treasure_demand` (a Treasure's unit carries the hand's
demand, one shared rule with tivit's) measured on shilgengar, rendmaw,
lorehold and azusa on two seed blocks, and FLIPPED ON by the owner
("yes, turn on the switch").

60. **A TREASURE APPENDED TO A POOL CARRIES NO HAND DEMAND (§0z331).**
    **MEASURED 2026-12-18 (§0z334): `treasure_demand`, OFF; shilgengar and
    lorehold gain at T20 on two seed blocks, rendmaw and azusa do not move.
    The owner flips.** The text below is the item as queued.
    `ManaUnits.FOREIGN = (9, 0, 0)`: an appended unit's demand is 0, and
    `can_pay`'s surplus rule subtracts demand from supply, so a land whose
    colour the hand wants is kept and the any-colour Treasure is spent
    first. In tivit's shared pool it cost -0.0083 ±0.0035 at T20 until the
    Treasure carried an any-colour source's demand (then -0.0007 ±0.0020).
    The same append is in shilgengar (`available_mana`), rendmaw
    (`rendmaw_mana`'s `TreasureMana`), lorehold (`mana_units`: Treasures
    and Apex) and azusa (`TreasureMana` in `bonus_mana`). Measure each
    with the Treasure weighted as tivit's is, behind a switch; the owner
    flips. A shared helper that appends a weighted unit would make it one
    rule (`ManaUnits` has no game to read demand from).

## Queued items closed 2026-11-05 — moved from `docs/QUEUE.md`

Closed by §0z175: a token copy now has its own Card in azusa's Springheart
and trostani's `copy_token`; the zone census reads 0 in every deck, and no
game measured changed.

33. **A card on the battlefield AND in the graveyard at once (§0z171's zone
    census).** At a pod round, the same Card object sits in `g.board` (as
    `p.card`) and in `g.graveyard`: azusa 13 games in 1,000, trostani 1-2
    (and once battlefield + hand), the other five decks 0, with or without
    the cleanup step. Many token permanents sharing ONE token Card is by
    design and not this. Likely the shape §0z171 fixed in its own code:
    moving a CHOSEN card with `engine.remove_card` (first EQUAL card, not that
    object) -- `engine.remove_exact` is the identity version. Find the sites,
    fix, prove the census reads 0, measure the shift (§0z30). Trostani is
    SUSPENDED: fix shared code it needs, do not re-measure it.

## Queued items closed 2026-11-04 — moved from `docs/QUEUE.md`

Closed by §0z171 (the cleanup step in every engine), measured per deck at
N=15,000, and §0z174's rebuild.

30. **Maximum hand size is unmodelled in every engine** (CR 402.2, 514.1;
    found in §0z162). Nothing discards to seven at cleanup, so every draw
    engine and every "draw more" policy is flattered: 7.9% of karlov's end
    steps without Reliquary Tower hold more than seven, 3.5 over on average.
    A shared cleanup step in each engine's turn (which cards to discard is a
    pilot's choice: the want order's worst), Reliquary Tower and its kin
    lifting it, Necropotence's exile clause live. Measure the shift per deck
    at the tables' N before deciding (§0z30: its size is not guessable); it
    moves every baseline, so it is a batched rebuild.

## Queued items closed 2026-11-03 — moved from `docs/QUEUE.md`

Closed by the owner, 2026-11-03: "adopt the reserve, hold and float fix; keep the rummage." `miracle_reserve` 0, `hold_min_value` 99 and `float_board_only` are lorehold's defaults; `rummage_pick` stays "miracle"; the table rebuilt and the staged swaps re-measured (§0z168).

31. **Lorehold's miracle policy (§0z164), an owner call, HELD by the owner
    2026-11-02** ("hold the decision for now"). Nothing is adopted and
    lorehold's cache is VERIFIED; adopting is what moves it. Measured at
    N=60,000: hold NO miracle mana (`miracle_reserve` 0) and NEVER decline a
    hardcast to wait for a miracle (`hold_min_value` 99) -- together +0.0166
    ±0.0028 / +0.0109 ±0.0032 at T10 / T20; each alone significant at both.
    Sensei's Top is already played right. Adopting moves lorehold's baseline:
    rebuild its table with it (`DECKS=lorehold ./tools/regen_tables.sh` on
    Python 3.13.16 / numpy 2.4.6), and re-measure lorehold's four staged
    swaps (`diagnostics/run_restage.py`), several of which are miracle cards.
    **What the holds buy, counted (§0z165)**: of the cards `hold_for_miracle`
    keeps, about half are still in hand when the game ends and a fifth are
    miracled; the reserve's keep Furygale Flocking and Approach of the
    Second Sun first.
    **Two more for the same batch (§0z166)**, both moving lorehold's
    baseline: the off-turn float counts every Treasure twice and carries
    Apex / Explosive Welcome mana past CR 106.4 (an engine defect; §0z164's
    change survives its fix, +0.0163 / +0.0108); and the rummage discards by
    miracle value, so it pitches non-miracle engines first -- discarding by
    cast priority is +0.0155 ±0.0043 at T10, level at T20, N=30,000.
    **Forked (§0z167)**: no rule wins at both horizons -- the permanents the
    rummage pitches feed Restoration Seminar and Profound Journey -- and
    under §0z164's no-hold policy priority and guard LOSE at T20 (-0.0058,
    -0.0043, N=60,000). Keep the default unless the owner wants the T10
    trade; `rummage_pick` "mv" is the only rule never negative (+0.0032 /
    +0.0054 at T10, level at T20).

## Queued items closed 2026-10-15 — moved from `docs/QUEUE.md`

Closed by the POD_V4 parallel rebuild at `ca89b23` (§0z140): six legs, 58
minutes wall, every active cache CURRENT.

25. **REBUILD THE SIX ACTIVE TABLES** (queued 2026-10-13). §0z133 made
    eliminated opponents stop acting, as the default, and moved every deck
    at T20 (karlov +0.022, azusa +0.021, rendmaw +0.019, shilgengar +0.014,
    tivit +0.004, lorehold -0.005). The owner chose "default now, rebuild
    later": until the rebuild the six caches read SUSPECT, `check_docs`
    fails on that one check, and every table describes the old pod. Use the
    parallel-rebuild skill. Never clear them with `--verified`: the numbers
    moved. If POD_V4 is adopted first, one rebuild covers both. **POD_V4 WAS
    ADOPTED 2026-10-15 (§0z140)** and this rebuild is running on it.

Closed by re-measuring every staged swap on POD_V4 (§0z142, §0z143) and the
owner's decision on the one that fell inside its bar.

26. **RE-MEASURE THE STAGED SWAPS ON POD_V4** (queued 2026-10-15, §0z140).
    Every SIMULATED and STAGED number in the ledger was measured on the pod
    before POD_V4 became the default. Answers rose 0.006-0.021 at T20 and
    slow engines fell 0.003-0.016, so a swap with an answer or a slow engine
    on either side may have moved by more than its bar. Re-measure each
    staged swap in context, N=15,000 paired, record the recheck in its
    ledger entry, and unstage any that no longer holds.
    **ALL TWELVE MEASURED (2026-10-15)**: lorehold's four (§0z142) and the
    other eight (§0z143); `diagnostics/run_restage.py --pod=pre_v4` measures
    each swap's move across the adoption at one commit. Eleven stand
    (Bolas's Citadel at T20 only). **LEFT: THE OWNER'S CALL ON tivit
    -Plains +Anointed Procession**, inside its bar at T20 (+0.0007 ±0.0049,
    +0.0087 at T10). Unstaging it moves tivit's baseline and needs a rebuild
    of its table.
    **CLOSED 2026-10-15**: the owner kept Anointed Procession ("keep
    Anointed Procession for now").

## Queued items closed 2026-10-22 — moved from `docs/QUEUE.md`

Closed by §0z147, §0z148 and §0z149: azusa's pricing, the ablation skip's
blockers in four decks, and the cost of a game in every active engine. Every
change bit-identical, every game and every ablation row checked.

27. **RUNTIME: AZUSA'S COST PER GAME, AND LOREHOLD'S SKIP BLOCKERS** (queued
    2026-10-18, §0z145, §0z146). **AZUSA'S PRICING DONE (§0z147)**: it
    prices only the card it casts; a game 22% faster, its table 1.46x.
    What is left of azusa is below as it was profiled before that, and in
    §0z147 as it stands after; the same lazy pricing would serve every
    engine's `main_phase`. **LOREHOLD'S BLOCKERS DONE (§0z148)**, with
    karlov's, shilgengar's and tivit's: unskippable pairs 68% -> 47%, 40% ->
    24%, 39% -> 21%, 50% -> 42%; ablations 1.36x, 1.46x, 1.97x and 1.17x
    faster, every row identical. What is left in every deck is mostly cards
    in hand, a floor (trostani's library scans wait while it is SUSPENDED).
    **THE COST OF A GAME DONE (§0z149)**: every active engine's main phase
    prices only the card it casts (`engine.lazy_pay_of`), `Board` finds a
    permanent by name before `==`, `is_creature_now` no longer imports per
    call; games 7-21% faster, ablations 1.06x-1.24x, every game and row
    bit-identical. **What is left**:
    azusa's landfall (Springheart's payment, Scute's boards), which is the
    model's cost; trostani's library scans and main phase, while SUSPENDED;
    and `_can_pay` sorting every unit to take one or two (a few percent, in
    the solver every deck shares). The owner's call whether that closes it.
    What follows is the item as it was profiled before §0z147. The
    ablation skip now plays a third of azusa's games, so azusa -- the
    slowest table, and the parallel rebuild's wall time -- gains next from
    a cheaper GAME (about 12 ms
    against about 7 for the other decks). A cProfile of 300 games (profiler
    shares, inflated for small calls): `main_phase` runs about four times a
    turn and is half the game; inside it `available_mana` (azusa's own,
    with `hand_colour_demand`) is rebuilt about 2.7 times per call and
    `choose_mode`/`can_pay` asks every card in hand on every pass
    (`_can_pay` about 20%, `available_mana` about 15%); `land_entered` ->
    `_landfall_payoffs` is about 11%, a cascade of some thirty
    `self.count(name)` lookups and `make_tokens` calls per landfall, most
    with a count of 0; the snapshot's `copy.deepcopy` of the metrics dict
    about 2%. Every change is bit-identical or it is not this item.
    **CLOSED 2026-10-22** by the owner ("close item 27"), with what is left
    as §0z149 states it: azusa's landfall (Springheart's payment, Scute's
    boards) is the model's cost; trostani's scans and main phase wait while
    it is SUSPENDED; `_can_pay`'s sort-to-take-one was not taken.

Closed by the owner, 2026-10-22, on a review of the queue that found nothing
left to build in either: 20b's decisions are all made (Soulmender stays the
cut; the Archive and Parallel Lives are held), and item 24's model is the
default pod since §0z140, with the 18 cards still blind each proved
identical to its blank.

20b. **TWO ARE NOW STAGED, ON HEAD-TO-HEAD EVIDENCE** (2026-09-16).
    `-Soulmender +Bloodthirsty Conqueror` (karlov, **+0.0257 ±0.0028 at T10
    and +0.0247 ±0.0035 at T20**) and `-Plains +Anointed Procession` (tivit,
    **+0.0113 ±0.0026 / +0.0145 ±0.0040**), both significant at BOTH horizons.
    **The real swap is SMALLER than the candidate row in both cases** — the
    candidate number is value over a blank in a freed slot, the swap also pays
    for what it cut, and §0e says the swap is the number a decision rests on.
    Tivit's numbers were re-measured on the post-§0z30 baseline (§0z33:
    +0.0133 / +0.0157, up inside their bars; the staging stands). Tivit's
    cut is a basic Plains (36 lands → 35) because that deck has no
    weak nonland row; **a land cut is the kind of change this harness
    flatters**, so read it with that in mind. **And karlov's cut is
    MODEL-BLIND** (§0z31's cut check, 2026-09-17): Soulmender's tap ability
    is not modelled, so the head-to-head is a ceiling and the staging rests
    on the `cut_unmeasured` judgement written into the Change. **AND THAT
    JUDGEMENT IS NOW MEASURED AND WRONG** (§0z36, 2026-09-20): the same card
    against the MODEL-EVALUATED cut item 22 established is **+0.0401 ±0.0037
    at T20 against +0.0254**, and the gap between the two cuts is +0.0125
    ±0.0049 measured directly. **THE OWNER DECIDED (2026-09-26): SOULMENDER
    STAYS THE CUT.** The Boots remain in the list because in an
    interaction-heavy pod the shroud does real work -- work this model
    cannot fully see, since the pod's removal is a roll against an abstract
    board (§4). That is a judgement about the owner's table outranking a
    +0.0075 ±0.0047 T20 edge that is inside its bar at T10, and it is
    recorded on the Change. **SOULMENDER IS MODELLED SINCE §0z129** and the
    swap was re-measured with its tap live: +0.0471 / +0.0421 at T10 / T20,
    the cut MODEL-EVALUATED now. Two more are explicitly HELD:
    Alhammarret's Archive on the owner's playtest experience — which the
    model's own counter corroborates, 0.40 extra draws a game — and Parallel
    Lives as too expensive for what it does.

24. **WHAT WOULD LET THE MODEL SEE ITS BLIND CARDS** (queued 2026-10-13, at
    the owner's request after a look at simulating Riku of Many Paths). The
    75 cards in the seven `KNOWN_BLIND` sets in `tools/ablation.py`, sorted
    by what each is missing (one session's reading of each card's note --
    a judgement, not derived):

    | missing | cards | e.g. |
    |---|---|---|
    | opponent permanents worth removing | 36 | Swords, Path, Beast Within, Vindicate, Krosan Grip |
    | nothing: YOUR side's text, unimplemented | 19 | Sun Titan, Bloodghast, Jitte, Sylvan Library, Top |
    | the pod's spells, hands and draws | 10 | Counterspell, Dovin's Veto, Rhystic Study, Mind's Eye |
    | the pod's creatures as bodies that die | 5 | Massacre Wurm, Pygmy Kavu, Deathreap Ritual |
    | a response window | 3 | Greater Good, Perch Protection, Sejiri Shelter |
    | attack taxes (the clocks are not combats) | 2 | Ghostly Prison, Propaganda |

    **The root is that an opponent's win is a ROLL** (`make_pod`'s
    `kill_turn`, fired by `opponents.resolve_clocks`), so nothing you do to a
    board can delay it. Giving the pod permanents to target does nothing
    unless removing one moves the clock. The changes, in the order proposed:

    - **0. Implement the own-side cards.** No model change; each moves only
      its own deck. Sun Titan works in shilgengar and trostani and is blind
      in karlov; Midnight Reaper works in shilgengar and is blind in rendmaw
      (§0u's shape). Bloodghast, Phyrexian Reclamation, Umezawa's Jitte,
      Soulmender, Restoration Seminar and Improvisation Capstone had no code
      anywhere. **FIRST PASS DONE (§0z129)**: those nine, plus Quirion
      Ranger and the two Lorehold Lessons. **FINISHED (§0z135)**: Storm
      Cauldron (azusa) and Angel of Suffering (shilgengar, +0.032 at T20)
      built, PARTLY_MODELLED; Sun Titan and Midnight Reaper one rule each;
      Hall of Gemstone stays blind (its half is the pod's mana). On the way:
      azusa's fetchlands made 1.3 phantom mana a game. The selection cards
      are change 4.
    - **1. The pod's creatures as bodies** -- **BUILT, OFF (§0z130);
      ITS GAPS CLOSED (§0z132)**: chump blockers die, the pod blocks only
      when it matters (`pod_chump_floor`), deathtouch is read, Deathreap
      Ritual and Pygmy Kavu read the bodies. Before that:
      `pod_bodies`, bit-identical off; switching it on is a POD_V4 call for
      the owner, with every table rebuilt. Originally: a pre-rolled power/toughness list
      per opponent instead of `Opponent.creatures`. Unlocks -X/-X and damage
      wipes (Gyre's `gyre_full_x` knob goes away), deathtouch in blocking,
      and "whenever a creature an opponent controls dies". Homogeneous bodies
      should reproduce today's numbers, so `check_unchanged_decks` can prove
      the refactor before anything moves.
    - **2. Opponent threats as objects that carry the clock** -- **BUILT,
      OFF (§0z131)**: `pod_threats`, bit-identical off; 27 answers derived
      from the census clause, held until something they hit is out. ON
      lifts every deck +0.038 to +0.082 at T20, all of it fewer clock
      losses, and `threat_rebuild_max` (1 / 3 / 5) moves that by a third
      either way: a judgement with no data, said with every result.
      **THE KILL TIMING IS RE-FITTED (§0z132)**, at the owner's request:
      `threat_clock_shift` 1.9 holds the mean T20 win rate with bodies and
      threats both on, and every deck's answers are then worth +0.04 to
      +0.11. That pod is `experiment.POD_V4`, a candidate: adopting it is
      the owner's call, with a rebuild of every table, `KNOWN_BLIND`
      re-read and `tools.triage` taught `ANSWERS`. Its shift is 2.3 since §0z138 (2.05 from §0z137, 2.0 from §0z133).
      **SETTLED (§0z136, §0z137; the owner, 2026-10-14): answers on a
      re-armed clock.** A clock that eliminates another opponent re-armed
      with its pieces all still out, and 18-29% of every deck's piece
      removals went there and bought about half as much. `rearm_rule`
      "reland" rebuilds the route (+0.005 to +0.008 at T20 in four decks;
      lorehold and azusa inside their bars, unexplained) and is in POD_V4
      with the shift re-fitted to 2.05; "prefer_unfired" was refuted.
      **THE OWNER, 2026-10-14: no rebuild until every POD_V4 change is
      in** -- one rebuild for POD_V4 and item 25. **THE LAST FOUR ARE IN
      (§0z138)**, all under `pod_threats`: Damn's single-target mode
      (+0.007 to +0.010 at T20), the voting answers (tivit +0.007; Vault 11
      costs at T10 under the adversarial vote), the attack taxes (tivit
      +0.047, bound to `attack_tax_deflect`, no data), the wipe gate
      reading routes (lorehold +0.004). Shift re-fitted to 2.3. At the
      rebuild, re-label the Prisons, Council's Judgment, Vault 11 and
      Damn in `tools/ablation.py`. Originally: each kill
      route is pre-rolled pieces (type, landing turn) and a route kind
      (combat, combo, drain); removing a piece pushes `kill_turn` back by a
      pre-rolled rebuild delay; the route kind decides which answers work
      (wipes and Propaganda against combat, a counterspell against a combo).
      About half the blind list. **The rebuild delay is a number nobody has
      data for**: it ships as a swept knob, said out loud with every result
      it moves.
    - **3. Holding mana up through the pod's turn** -- **BUILT, OFF
      (§0z134)**: `pod_responses`, bit-identical off, and part of POD_V4.
      Counterspells, protection and instant answers cast on the pod's turn
      from real held mana; tivit's counters are cards now (+0.029 at T20);
      holding mana back ("hold") loses in every deck. No deck runs a flash
      creature. Originally: a response window in
      `pod_phase` and an end-step cast for whatever was held. Counterspells
      (with 2), protection in response (`try_protect` is the seed), flash.
      It charges a counterspell its real cost: tempo.
    - **4. A shared "which card do I want next"** for selection and tutors
      (Sylvan Library, Sensei's Divining Top, Abundance, Enlightened Tutor,
      Gamble, Sylvan Scrying, Crop Rotation). Your side only. **BUILT
      (§0z139)**: `engine.want_key` (an engine's tier, a land while short,
      castable next turn, then priority) and its primitives; all seven live
      (Sylvan Library and Abundance SCRIPTED, five PARTLY_MODELLED). The
      owner, 2026-10-14: blind cards only; Top {1} once a turn, and
      lorehold's Top costs {1} too. Karlov, lorehold and azusa moved; all
      three are in the POD_V4 rebuild already. Measured: karlov's
      Enlightened Tutor +0.024 ±0.009 at T20 (the combo half on top),
      Sylvan Library +0.011, the rest a few tenths or nothing.

    Not proposed: opponent hands and graveyards (Rhystic Study is a social
    knob however it is built). **Changes 1-3 touch `opponents.py`, which is
    in every fingerprint**: each goes in behind a knob that reproduces the
    current pod bit-for-bit, and is switched on as a POD_V4
    (`experiment.py`) with one parallel rebuild of every table. **ADOPTED
    2026-10-15 (§0z140)**: POD_V4 is the default pod (`opponents.POD_DEFAULTS`);
    `experiment.POD_PRE_V4` is the old one.

---

## 2026-12-04 to 2026-12-06: THE DATHON LIST'S DRAW ENGINES, ITS LAND DROPS, AND THE RULES BEFORE ITS REBUILD

`KNOWN_ISSUES.md` §0z301-§0z306; queue item 57, steps 13-16. The owner came
to write tests for the list's draw engines and asked first how the deck
discards; the answer led somewhere else.

**The discard question found an engine gap.** Cleanup ranks a land the
pilot is not short of below every spell, so the owner's hunches were to
keep a land and always play Reliquary Tower. Measured, neither moved win
rate -- but the mechanism counters behind them showed that on one turn a
game the land drop was missed with a land IN HAND: the Saga engine, written
after §0z182 gave four engines a late land drop, never took it, and this
list draws its cards in main phase 1, after the land step (§0z301). The
lesson went to `CLAUDE.md` ("an engine written after a shared fix never got
it").

**Then the rules, re-measured on top of the fix.** Three picks from §0z293
and §0z295 had been measured before four engine changes. On top of the late
drop, a reserve of ten and a cast guard that counts a Saga's chapter I held
on fresh seeds, never paying for Sylvan Library held too, and pacing fell
to nothing (§0z303). The owner adopted three and declined the life floor,
reading it as a card question: "a sign the library is not a good fit". The
chapter-I gap was found reading the guard's code against the activations'
-- the same rule written two ways (§0u).

**The swap the owner chose over the measured one.** Heaven Sent and
Exploration went in for Verduran and Argothian Enchantress; cutting
Enchantress's Presence instead measured 0.018 better, and the owner kept
Presence for a pod the model cannot see (toughness reduction and wipes),
said in the ledger (§0z302).

**Four candidates, and a rule that did not pay.** Thought Vessel and Cloud
Key lead in Sylvan Library's slot, Elixir and Nesting Grounds follow
(§0z304). Each was measured against itself with its clause off before its
number was believed (§0z66): Cloud Key's {1} is the whole card, Thought
Vessel's hand size almost none of it -- mana binds, not cards, again
(§0z300). Nesting Grounds' counter move lost under the owner's rule and
under both smarter ones; from spare mana it all but never moved, because
this list has none (§0z305).

**Left for the owner**: the list's rebuild (held for more changes), the
Sylvan Library slot (four ranked candidates, SIMULATED), Weaver's smarter
copy rule. Single rows meanwhile: `diagnostics/run_dathonlist_rows`
(§0z306, Wildsear).

## 2026-12-07 to 2026-12-09: THE DATHON LIST'S LAST SWAPS, ITS PROMOTION, ITS SINK, AND THE REBUILD

`KNOWN_ISSUES.md` §0z310-§0z318; queue item 57, steps 17-20. The owner
asked whether the list was good and what else to change, and each answer
was measured before it was offered.

**Two cuts the table pointed at, and the pair that replaced them.**
Year of Hell and O'aka were the next rows below a blank after Sylvan
Library. The three §0z304 candidates beat both in their slots (§0z310);
Year of Hell turned out to be a horizon effect -- worth +0.020 at T10, a
cost at T20 -- which the table, printing T20 only, had hidden. Run
together, Cloud Key and Thought Vessel for Sylvan Library and Year of Hell
were +0.050 either way round, the second rock losing ~0.004 to the first
(§0z311), and the owner committed one (§0z312).

**Promotion, and the cards it woke up.** The owner promoted the list out of
DRAFT (§0z313). Its three held cards -- Arcane Denial, Swan Song, Cyclonic
Rift -- had been dead in hand since §0z290 because the pod's census could
not read a draft; in the census they are cast, worth +0.033 to the list,
and every other deck's pod moved by under 0.008. The census raised on two
shapes it had never read (a land Aura's mana, a Saga's mana chapter),
which is what it is for (§0q); Swan Song needed its own counter kind.

**The commander's own ability, switched off, won.** Sweeping Dathon's {2}
sink before the rebuild, never using it beat using it (§0z314). The rule
from §0z172 -- an option taken away cannot help unless it hides a misplay --
sent it to the output keys: the sink spent the mana the newly live
counterspells needed, and pushed Sagas, creature Sagas among them, into the
last chapter that sacrifices them. Both fixed and adopted, +0.009 / +0.015;
the fixed sink only ties never using it, which is left open. The reserve of
ten held (§0z315); Weaver's spare copy rule lost (§0z316).

**The rebuild** of all seven active tables took 1 h 49 min in parallel, the
Dathon leg the slowest at 109 minutes; the list went 0.570 -> 0.659 at T20
with no sign flip anywhere (§0z317). The interpreter was coordinated on the
legs' (3.13), and the one baseline that did not reproduce afterwards was
traced to the return ranking regenerated after the table (§0z318).

**Left for the owner**: Rydia's and O'aka's slots (§0z318: Overgrowth the
one significant candidate; both cuts read about a blank), the two-swap run
if both are wanted, and a spreadsheet for the list if one is wanted (it is
two legs, like azusa).

## 2026-12-09: EVERY DATHON DECK ON EDHREC, AND THE CARDS THEY PLAY

`KNOWN_ISSUES.md` §0z319; queue item 57, step 21. The owner asked for the
EDHREC pass again, read from Dathon's own decks rather than his commander
page. EDHREC serves each deck's full list (`api/deckpreview`), so the scan
read all 1,172 in twenty minutes and counted inclusion over every deck and
over the quarter nearest the owner's list
(`diagnostics/run_edhrec_dathon_decks.py`).

**Thirty cards built, twenty-three measured.** The most-played cards the
engine could see went in as rules in the Saga engine, each inert unless its
card is out, which `check_unchanged_decks` confirmed at 2,000 seeds a deck.
Two surprises came out of reading existing code before writing new: the
shared mana pool reads Dryad of the Ilysian Grove as rendmaw's colours
(left for a separate task), and constellation's draw was three hand-kept
name lists, now one tuple.

**Longshot is the finding.** Dathon's own Saga trigger on every noncreature
spell: +0.034 at T20 and +0.11 at T10 in the weakest slot, the largest
single swap measured on the list; with Geist of Saint Thalia for O'aka as
well, +0.056 / +0.14. Its size was checked against its mechanism before it
was believed, and its threat set to lorehold's before it was quoted. The
lands, every draw engine and the commander's cost reducer read nothing.

**Left for the owner**: the Longshot and Geist swaps (SIMULATED), the
pilot rules the new cards rest on (first guesses), and the other weak slots.

**Committed, 2026-12-12 (§0z320)**: Geist of Saint Thalia for O'aka, the
owner's pick of the pair; Longshot stays planned. Every other deck
bit-identical; the list's table waits for a rebuild.

## 2026-12-12: TWO RULES READ TWO WAYS, AND THE SAGA ENGINE'S LEFTOVERS

`KNOWN_ISSUES.md` §0z321; queue items 49 and 57. Asked to work the engine
items first, the session took the two-rule fixes, then item 57's three
engine bullets. Dryad of the Ilysian Grove's "every basic land type" is one
rule now, read as the comprehensive rules read it: worth nothing to
rendmaw, which is the point -- a correct rule that moves no number is still
the rule. The goaded Birds' fix turned out to be §0z225's, done a month
ago; the queue said otherwise and the recommendation trusted the queue.
Tivit's Sagas run on the shared CR 714 rules, identical on every output
key. A keyword granted to one creature reaches the pod's combat, and six
Sagas stop printing PARTLY. Garnet stops rewinding herself into an empty
library. Rendmaw's and the Dathon list's tables wait for a rebuild.

## 2026-12-12 to 2026-12-13: THE DATHON LIST'S REVIEW, AND TWENTY-THREE FIXES

`KNOWN_ISSUES.md` §0z322; queue item 57, step 23. Asked for a review
before any rebuild, three reviewers read the list's hundred cards against
their text and the code. An identity sweep had already found the plainest
bug: Heroic Intervention played seed for seed like a blank, because the
Saga engine had switched off the shared protection response. That card
alone is worth more than half a point. Most of the rest were rules read too
generously:
- lands came onto the battlefield untapped and free;
- proliferate grew every Saga past the draw guard;
- the Bastion spent the counterspell's mana;
- the legend rule cancelled a token instead of killing one.

Correcting them took options away and the list still won more at T10.
Two faithful corrections, Fenrir's comparison and a back face entering,
cost a little, and that cost is left open as a misplay to find. The
list's table waits for the owner's rebuild.

## 2026-12-13: THE KARLOV REVIEW, AND A COMMANDER WHO WAS A 12/2

`KNOWN_ISSUES.md` §0z323; queue item 57, step 24. The same review as the
Dathon list's, at the owner's request, with two reviewers, not three.
- **No card played as a blank.** The largest bug was in the commander:
  his +1/+1 counters counted for power and not for toughness, so the deck
  attacked and blocked with a 12/2 for three months of tables. Correcting
  it was worth three points of win rate on its own.
- **The rest were rules read too narrowly or too broadly.** A walker that
  could not act on the turn it arrived; Exemplar's draw once a round; a
  mill that spent the commander's exile mana. On the shared side: Farewell
  treated as a death; Kalitas's Zombies dying in the wrath that made
  them; Toxic Deluge paying more life than the pilot had.
- **Each fix was committed as it landed.** Halfway through, the owner's
  usage window closed, and the work resumed from those checkpoints.

Five tables wait for the owner's rebuild.

## 2026-12-14 to 2026-12-15: MR. HOUSE, A DICE DECK, FROM A LIST TO A TABLE

`KNOWN_ISSUES.md` §0z324-§0z327; queue item 58. The owner asked for a
Mr. House, President and CEO list with a heavy focus on die rolls, built
the way the Dathon list was.
- **The list** came from EDHREC (Mr. House's page and three die-roll
  commanders') and every Mardu card on Scryfall that rolls a die. The owner
  took 37 lands and kept the expensive cards held back.
- **The engine** is two files: the rules of a roll once (`dice.py`, CR
  706), and the cards on top of the Saga engine's game (`house.py`, a
  subclass), so the turn, the mana and the combat pilot were reused, not
  rewritten. The first runs found a real combo the simulator could not
  survive -- Delina copying Mondrak asked for 2**70 Treasures -- and a
  creature generated as a permanent flier because Scryfall lists the
  keywords it gains on a roll.
- **The first table** was built by one cloud session in 21 minutes while
  nine piloting choices were swept here. Every choice the engine had made
  held; spending Treasures on Mr. House's dice was worth five points.
- **The owner's questions** moved Wyll's Reversal to model-blind, explained
  Brazen Dwarf (it counts roll events, not dice), and got Jan Jansen's
  Treasure ability modelled. The Jan-Manufactor-Xorn synergy is real per
  activation and invisible in a table: the three were out together once in
  605 activations.

The deck is a DRAFT; promoting it moves every deck's pod and is the owner's
call.


## 2026-12-15: THE ENGINE REFACTOR BEGINS, AND THE REBUILDS STOP

`KNOWN_ISSUES.md` §0z328; queue item 59; `docs/ENGINE_REFACTOR.md`. With
eleven decks on nine engines, the owner asked whether the phases and
mechanics every engine shares could be centralised for the decks still to
come.
- **The review** counted what each engine writes for itself: its own turn,
  combat, main phase, upkeep and mana, nine times over, with the deck's
  rules spliced in by hand. The copies drift, and the drift has cost real
  numbers before (§0z301's late land drop, two points of win rate) and
  still does (trostani misses three shared rules). Mr. House's engine,
  built as hooks on the Saga engine's turn, showed the shape that works.
- **The plan** puts one turn, one combat, one cast loop and one mana pool
  on the base class and makes every engine a set of hooks, one engine per
  commit, each proved identical game for game, with every shared rule an
  engine gains on the way behind a knob for the owner to decide.
- **The owner froze rebuilds** until it is done: a table rebuilt halfway
  through would be rebuilt again. The freeze is enforced, not only written:
  the table builders refuse, and a moved cache reads FROZEN.
- **Stage 0 landed the same day**: Rendmaw's engine moved out of the shared
  file (so a Rendmaw change no longer touches every deck's cache), the nine
  game loops became one, and the hooks the pod asks of an engine are
  declared in the code. A new tool plays every deck's every game before and
  after and compares every number: nothing moved.

## 2026-12-16: ONE TURN FOR EVERY ENGINE

`KNOWN_ISSUES.md` §0z328 (Stage 1); queue item 59; `docs/ENGINE_REFACTOR.md`.
The owner relabelled Wyll's Reversal partly modelled and said to go ahead
with Stage 1.
- **The turn moved onto the base class.** Every engine had written CR
  500-514's order itself; now the base runs the phases and each engine fills
  them in. All eight engine modules were ported one at a time, and each was
  proved to play every game of every deck exactly as before. The proof at
  1,000 games passed every port; the proof at 2,000 found one tivit game in
  which the new turn stopped a few steps early after a win, because a phase
  had been treated as a unit where the old code stopped on a line. Three
  such phases were fixed, and 5,000 games now agree.
- **What the move exposed.** Trostani had never been given the rule that
  stops creatures attacking into blockers that kill them, which every other
  engine got in November: switching it on is worth about twelve points of
  win rate at twenty turns, measured twice. It is off until the owner
  decides. Two other shared rules trostani lacked are worth nothing
  measurable. A handful of games that looked like wins turned into losses
  were traced and are correct: the player hit zero life before their death
  triggers could resolve.

## 2026-12-16: COMBAT ONCE, AND TROSTANI'S SAFE ATTACKERS ON

`KNOWN_ISSUES.md` §0z328 (Stage 2); queue item 59. The owner turned on the
rule that stops trostani's creatures attacking into blockers that kill them
and said to go ahead with Stage 2.
- **Combat moved onto the base class**, every engine, each proved identical
  game for game. Its defaults are the rules every engine had to remember
  for itself, so the next engine written gets them without writing them --
  the twelve points trostani lost by missing three of them is the reason.
- **The cast loop's common lines became shared helpers**, which turned up
  three places that never counted a countered card for the card being
  tested, and one wipe rule that five engines asked in its older form.
- **The rest of the cast loop was stopped at a decision**: what is left in
  each deck's main phase is that deck's own logic, and wrapping it in a
  shared loop would cost much and share little. The owner decides.

## 2026-12-21: THE TURN READ AGAINST THE RULES, AND SEVEN RULES FIXED

`KNOWN_ISSUES.md` §0z340; queue item 62. The owner chose to improve the
engine before any rebuild and asked for the turn to be compared with the
Comprehensive Rules.
- **Fixed**: your first mulligan is free, as the pod's was; a creature the
  pod exiles or bounces no longer dies; reaching 0 life on your own turn
  loses at once; the pod can aim at a token and sweep your Treasures; the
  monarch's card and the pod's end-step answers come before your cleanup.
- **What the life rule exposed**: the pilots were killing themselves, mostly
  by tapping Ancient Tomb at 2 life, and the old engine let them live.
  They no longer do.
- **The owner's correction**: not paying life you do not have is a rule
  (119.4), not a pilot's habit. Every life payment goes through one function
  now, which refuses an illegal one; War Room had had no check at all.
- **Left for the owner to choose**: what the rules have and the model does
  not. The pod's commanders and its creatures' keywords are recommended
  first. No table was rebuilt.

## 2026-12-21: THE POD'S CREATURES GET KEYWORDS, ITS PLAYERS COMMANDERS

`KNOWN_ISSUES.md` §0z341; queue item 62. The owner asked for both, in one
go, before any rebuild.
- **Both come from the cards people play**: a census of the 2,000 most-played
  Commander creatures and 500 commanders, not from guesses. The pod's
  creatures trample, strike first, gain life and so on as often as those do,
  and each opponent casts a commander, recasts it for more, and can win with
  21 damage from it.
- **It made the pod stronger**, about four points of win rate, half from
  each. The attack rate was lowered so the average stays where it was. What
  is left is which decks mind: rendmaw loses two points, tivit gains three.
- **The 21-damage rule itself almost never decides a game.** The extra
  creature does.
- **An old double strike error went with it**: two hits on one blocker were
  never added together. Only the Saga draft could notice.
- **What the census showed besides**: the pod's creatures are the right size
  but cost too little mana, and too many of them stop a flier. Left for the
  owner. No table was rebuilt.

## 2026-12-22: THE POD'S CREATURES BECOME REAL CARDS

`KNOWN_ISSUES.md` §0z342; queue item 62. The owner asked for the pod's
creatures to come from real card data, and for a review of keywords.
- **Each creature an opponent casts is now a real card**, chosen as often as
  Commander decks play it, at its real mana cost. EDHREC's deck counts were
  needed: counting every card once made the pod too expensive.
- **The old pod had been cheating on mana.** It could land a 6/6 on turn 2.
  At real prices it was eleven points weaker, so its attack rate, its appetite
  for creatures and its kill timing were raised until it was as strong as
  before and beat you in the same two proportions. No deck gained or lost
  beyond noise.
- **Keywords**: the owner's own creatures have every popular one. The pod's
  lack haste, flash, indestructible and ward. Recommended, left to the owner.
- **A test band was widened**, with the cause measured first: earlier kills
  find the rivals with smaller boards, so more of them point at you.

## 2026-12-22: FOUR MORE KEYWORDS FOR THE POD, AND A FAULT OF THE MORNING'S

`KNOWN_ISSUES.md` §0z343; queue item 62. The owner said yes to haste, flash,
indestructible and ward on the pod's creatures.
- **All four are in, and small**, as expected: together half a point of win
  rate. Haste attacks the turn it is cast, flash waits for your turn and may
  ambush your attack, your wraths leave the indestructible, and your removal pays
  a ward or aims elsewhere.
- **The real find was a fault in the last change.** When an opponent owed a
  creature from an earlier turn, its next one came down free, whatever it cost.
  That was worth almost four points to the pod. It showed because the new code,
  switched off, did not replay one game exactly.
- **With it fixed the pod had to be made as strong as it was**: its creatures
  now attack whenever it is safe, and its kills start half a turn earlier. The
  average is back; you lose a little less often to combat and a little more to
  kills than before.
- **A claim was corrected**: flash does not attack a turn sooner. No table was
  rebuilt.

## 2026-12-22: THE POD'S OTHER PERMANENTS BECOME OBJECTS

`KNOWN_ISSUES.md` §0z344; queue item 62.
- **Each opponent now runs real artifacts, enchantments and planeswalkers**,
  drawn from what Commander decks play, cast from its own mana, doing one thing
  each, and gone when something destroys them. Its mana rocks are among them.
- **They cost you a point and a half of win rate, and cost the pod more**, in
  creatures it no longer casts; it was re-fitted by letting it pick from four
  creature cards instead of three.
- **Your cards that name such permanents now work**: the big sweepers, Bane of
  Progress, Farewell's other modes, Strip Mine. Torment of Hailfire got weaker,
  as it should: opponents can pay.
- No table was rebuilt.

## 2026-12-22 -- a stack (§0z345)

The second of item 62's three big changes. Every counterspell, yours and the
pod's, goes through one function that lets the next player answer it, and a
creature that is lost anyway can be sacrificed first. The wars are rare and
move nothing; the sacrifice is worth +0.014 to Shilgengar and +0.003 to azusa.
`KNOWN_ISSUES.md` §0z345; queue item 62.

## 2026-12-22 -- a combat kill is a combat (§0z346)

The last of item 62's three big changes. An opponent that wins by attacking now
does it with the creatures it has, in its combat step, and holds the finisher
when nobody would die. It turned up creatures that cost mana, could be answered
and never attacked. `kill_pump` 9 and `threat_clock_shift` 4.3 are the re-fit for
all three changes. `KNOWN_ISSUES.md` §0z346; queue item 62.

## 2026-12-22 -- the small gaps (§0z347)

What item 62's three big changes left open. The pod gets the creature your Beast
Within, Generous Gift, Terastodon or Swan Song gives it, and six more cards'
tokens; Aura Shards, Haywire Mite and Venser's -2 now hit the pod's things. Three
cards had been giving the pod free real creatures instead of 1/1s.
`KNOWN_ISSUES.md` §0z347; queue item 62.

## 2026-12-22 -- the pod plays real decks (§0z348 to §0z352)

Item 62's last list, five changes and one re-fit. Each opponent is a commander
EDHREC knows and the 99 cards of its average deck: it draws them, holds them,
pays for them and runs out of them. Its creatures and permanents do what their
text says, it has no fixed first turn to attack or wrath, you can attack its
planeswalkers, and damage stays marked for the turn. The largest effect is the
creatures' text. `threat_clock_shift` went from 4.3 to 3.5, since the pod now
beats you with cards and needs its kill clock less. No table was rebuilt.
`KNOWN_ISSUES.md` §§0z348-0z352; queue item 62.

## 2026-12-22 -- the pod's colours, thefts and triggers (§0z353 to §0z357)

"look into Azusa's drop and fix those gaps, no rebuild yet". Azusa's drop shrank
on fresh seeds and is mostly what every deck pays: the pod's counterspells are real
cards now. The fault behind it was that only you were ever countered. The four
gaps: the pod needs the colours its cards cost, protection from something works
on both sides, 35 cards steal, and nine kinds of "whenever" trigger every time
instead of once a turn, your spells and draws included. `threat_clock_shift`
went from 3.5 to 4.1. No table was rebuilt. `KNOWN_ISSUES.md` §§0z353-0z357; queue item 62.

## 2026-12-22 -- one threat scale, the pod's idle cards, a rolled seat (§0z358 to §0z362)

"yes, do the threat scale and items 1-3, randomise the seat". Every list's threat
scores are on one scale now, with room to differ; Dathon's had been too low and
flattered it by 0.06. Your cards hear the pod's real spells and lands (item 56,
on), and the table compares your board with a rival's real one, which makes you
the target more often. The pod's lords, cost reducers, haste givers and doublers
work, its triggers hear what they name, and a misread Bolas's Citadel stopped
draining 10 a turn for free. Who goes first is rolled; it is worth 0.12.
`threat_clock_shift` went from 4.1 to 0.7, and the mean held on fresh seeds
(+0.0001 +-0.0041) while decks moved up to 0.035 against each other. No table was
rebuilt. `KNOWN_ISSUES.md` §§0z358-0z362; queue items 56 and 62.

## 2026-12-23 -- the rest of what the pod's cards do (§0z363)

"Continue with the rest of the engine work in your previous message to me". What
§0z360 and §0z361 listed as not modelled is modelled: rituals, free spells,
protection spells, overruns, extra turns, sacrifice outlets, clones and copies,
sizes that count, mulligans by colour. `threat_clock_shift` went from 0.7 to -3.2;
the scripted kill ends 7% of games, from 21%. The mean held on fresh seeds
(+0.0067 +-0.0039). Azusa's gain of the round before was traced to no single
card. No table was rebuilt. `KNOWN_ISSUES.md` §0z363; queue item 62.

## Queued items closed 2026-12-22: item 56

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
    re-measured. **ON since 2026-12-22 (§0z359, the owner: "yes, do the
    threat scale and items 1-3"). DONE**; its rebuild is item 62's.

## Queued items closed 2026-12-23: item 62

Moved verbatim from `docs/QUEUE.md`. The last word is §0z370.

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
    **The pod plays real decks: DONE 2026-12-22** (the owner: "yes, build all
    of those in that order, no rebuild yet"), one re-fit for all five:
    A. a real deck and hand for each opponent (§0z348);
    B. its creatures' text (§0z349); C. its other permanents' (§0z350);
    D. no fixed first turns (§0z351);
    E. its planeswalkers attacked, damage marked, hexproof (§0z352).
    Left out by the owner's yes: poison, extra combats, land destruction,
    countering abilities. (Your seat is rolled since §0z362.)
    **The four gaps those left: DONE 2026-12-22** (the owner: "look into
    Azusa's drop and fix those gaps, no rebuild yet"), one re-fit: coloured
    mana (§0z354), protection (§0z355), stealing (§0z356), every "whenever"
    each time (§0z357). Azusa's drop was mostly the whole table's counterspells, and
    rivals now counter each other too (§0z353).
    **What is next is the owner's**: the one rebuild, or more engine work.
    **The last round: DONE 2026-12-22** (the owner: "yes, do the threat scale
    and items 1-3, randomise the seat"), one re-fit: one threat scale
    (§0z358), item 56 and rivals judged by their boards (§0z359), static
    abilities (§0z360), triggers by their text (§0z361), a rolled seat
    (§0z362). Every table is older than all of it.
    **The rest of the pod's cards: DONE 2026-12-23** (the owner: "Continue with
    the rest of the engine work"), §0z363: protection spells, overruns, copies,
    rituals, outlets, extra turns, one re-fit.
    **THE PLAN THE OWNER CALLED, 2026-12-23** ("adding in the extra combats, land
    destruction and poison before proceeding with items 1-3, followed by a
    rebuild of all 7 tables and a remeasure of Loreholds swaps after that ...
    please consider checkpoints if a usage limit is reached"). **RESUME AT THE
    FIRST STEP NOT MARKED DONE.** Each is committed and pushed by itself:
    - S1. DONE, §0z365. Extra combats, the pod's (none is in your lists).
    - S2. DONE, §0z366. Land destruction, both ways. Land LOCKS left out.
    - S3. DONE, §0z367. Poison.
    - S4. MERGED INTO S8: S1-S3 alone wanted -4.4 (0.5370 against the 0.5368 of
      `73e7caa`, seeds 120000..121199); S7 moved it again, so one fit does both.
    - (S7 is taken BEFORE S5: a policy tuned before an engine change is tuned again.)
    - S5. DONE, §0z369: no default changes. The pilot's policies re-read against the new pod: knob liveness, then
      the live ones swept; a better value is adopted on fresh seeds and listed
      for the owner. No deck list changes.
    - S6. DONE, §0z369: none found. A hunt for stuck and extreme games, tens of thousands a deck, a time
      limit on each.
    - S7. DONE, §0z368. The small gaps: Perch Protection's extra turn (`turns_owed`), the
      pod's protection spells in combat and against a counterspell, your enter
      triggers on what a pod's Living Death returns, the audits' clauses; what
      the pod's removal gives its victim (Beast Within's Beast, Path's land,
      Swords' life); Boseiju and Otawara from its hand.
    - S8. DONE, -1.3 (§0z368); S5 moved nothing.
    - S9. DONE, §0z370. The rebuild of all seven active tables, the parallel-rebuild skill,
      after `git apply results/ablation_reasons_0z344.patch` (applied). LAUNCHED
      2026-12-23 06:55 UTC at `49a9868`, seven sessions tagged `rebuild-49a9868`;
      expect 40 minutes (rendmaw) to 2 hours (azusa). Then the skill's step 3 on,
      and re-render trostani's and house's tables, whose notes the patch rewords.
    - S10. DONE: all three stand, `results/restage_20261223.txt`; Timesifter is not
      recommended (§0z364). Lorehold's three staged swaps and Timesifter (§0z364) re-measured.

## 2026-12-23: the free mulligan and the stale notes (items 63's rule and 64, §0z371, §0z372)

The owner asked for the engine to be looked over again before Lorehold's table was
rebuilt for the tutor rule. One gap had a size: every deck kept any two-land seven,
though the first mulligan is free. "go ahead with the two fixes you highlighted": that
rule, and the notes under the tables, a third of which blamed limits the pod lost in
item 62; seven cards got their missing clauses on the way. The pod was re-fitted, and
its kill turns now carry no correction. The rebuild waits for the owner (item 63).

## 2026-12-23: Immolating Gyre committed, the seven tables rebuilt (item 63, §0z373)

The owner: "Commit immolating gyre for boros charm, but not the others. Then go ahead
with the rebuild". Seven legs at `ce283ae`, 4h10 for the slowest, none failed. Caldera
Pyremaw and Sunbird's Invocation stay staged, and are in lorehold's table. The queue
item, as it stood:

63. **REBUILD THE SEVEN TABLES (§0z372, 2026-12-23).** The free mulligan, seven
    cards' clauses and the re-fit moved every deck, so all seven caches are SUSPECT
    and only a rebuild clears them (§0z27). The parallel-rebuild skill; the last one
    took five hours, the slowest deck's. **The owner's call.** Item 64 is closed.

## 2026-12-24: opponents win with the cards they hold; Seer's Sundial (item 65, §0z374, §0z375)

The owner: "go ahead with the opponent win turn calculation, even if it is a large
project", and why Seer's Sundial ranks so low in azusa. No kill turn is rolled any more:
combos EDHREC publishes, X spells and "you win the game", from each opponent's own
deck, paid for and answerable. The decks win 6 points less. Sundial's draws are worth a
lot and its {2} costs more; the pilot now pays only from spare mana. Rebuild: item 66.
The queue item, as it stood:

65. **THE KILL CLOCK FROM THE CARDS (§0z371).** An opponent's kill turn is rolled and
    fitted; its deck, hand and mana are real since §0z348. Building the kill from them
    would retire `threat_clock_shift` and `threat_rebuild_max`. **CALLED BY THE OWNER
    2026-12-24** ("go ahead with the opponent win turn calculation, even if it is a
    large project"; and, while computing, why Seer's Sundial ranks so low). Its steps, all DONE:
    - K0. DONE. With the clock never due the seven decks win 0.514 against 0.511
      (N=400 a deck): real boards already do the killing, and the clock renames it.
    - K1. The combo census: EDHREC's published combos of the 300 commanders, matched to
      the exact decks (`tools.pod_combo_census`).
    - K2. The opponent assembles and plays them: its tutors by what they can find, the
      pieces kept, the mana paid; your answers and everyone's counterspells apply.
    - K3. The cards that win by themselves: X drains and burn, "you win the game".
    - K4. The rolled clock and its routes off (`pod_card_kills`); what read them reads
      the board: your removal, the gates, the table's threat.
    - K5. When the pod wins now, by bracket; tests with mutations; the write-up. No
      rebuild without the owner.
    - K6. Seer's Sundial (azusa -0.0069 +-0.0035): it pays {2} at every land, before
      the turn's spells are cast. Suspected, not measured.

## 2026-12-24: the seven tables rebuilt (item 66, §0z376, §0z377, §0z378)

The owner: "yes, go ahead and start the rebuild. Can you simultaneously work on the replay
shortcut, the extra game skipping and the older creature model?" The first nine legs all
stopped on the skip's own audit, which found a fault of §0z374's (§0z377). The next nine,
at `9c24651`, took 2h05 against 4h10 before. The queue item, as it stood:

66. **REBUILD THE SEVEN TABLES (§0z374, 2026-12-24).** Opponents win with their own
    cards and azusa pays Seer's Sundial from spare mana, so every deck moved, by 0 to 11
    points, and all seven caches are SUSPECT: only a rebuild clears them (§0z27). The
    parallel-rebuild skill, dathonlist and azusa split over several sessions (§0z376);
    the notes under the tables are already the new pod's. The last took 4h10, one session
    a deck. **The owner's call.** The staged swaps
    (lorehold's two) are worth a fresh reading after it.

## 2026-12-24: two gaps in the pod's answers (item 67, §0z380)

The owner: "go ahead with the fix for the two gaps, but dont rebuild". Each turned out to be
wider than its queue line: the same rule was missing on the opponents' side of the table.
Rebuild: item 68. The queue item, as it stood:

67. **TWO GAPS IN WHAT THE POD'S ANSWERS DO (§0z379).** Both move games, so each is
    measured and then waits for a rebuild.
    - **A wrath that takes artifacts spares the tokens you keep as a COUNT** --
      Treasures, Clues, Blood, Food (rendmaw, lorehold, tivit, azusa) -- since §0z348.
      The old code swept them: `git show 9c24651:edhmc/opponents.py`
      (`sweep_counted_tokens`), tivit's `sweep_tokens`, azusa's `sweep_artifact_tokens`.
    - **Whether a ward can be paid is asked at an average spell's cost** (3 mana,
      `_removal.SPOT_SPELL_MV`, `opponents.ward_payable`), not at the cost of the card in
      its hand: a one-mana answer is held back when it could have paid.

## 2026-12-25: the owner's items 1-6 (§0z382)

The owner, after an engine review: "Go ahead with items 1-6, and just to confirm the top full
text reads draw a card and put Sensei's Divining Top on top of it's owners library." Opponents
vote for themselves; Top draws and is the next card drawn; six cards that did nothing work;
Deathreap's invented deaths and Swords' missing life are fixed. Lorehold gains 4 points, all
from Call Forth the Tempest. Not approved and not built: a target rule for the pod's attacks
by threat. The rebuild is still item 68, the owner's call.

## 2026-12-26: the seven tables rebuilt (item 68, §0z384)

The owner, after the review of the pod's attacks: "Yes, add both changes but my pod is fairly
aggressive towards the winner. Let's try 60/40 for now and see where things go." Nine legs at
`4c92f57`, the slowest 64 minutes. The queue item, as it stood:

68. **REBUILD THE SEVEN TABLES (§0z380, 2026-12-24).** The two gaps of item 67 are fixed
    and move games in every deck, so all seven caches are SUSPECT and only a rebuild clears
    them (§0z27). The parallel-rebuild skill; the last took 2h05 (§0z378). **The owner's
    call** ("dont rebuild"): engine changes that come first ride along. **§0z382 did**
    (2026-12-25), and so do tivit's staged swap (§0z381) and the pod's aim (§0z383).
    **CALLED BY THE OWNER 2026-12-26**, after that review.

## 2026-12-26: three tables rebuilt after the combo fixes (§0z386)

The owner: "Yes, make the swaps, fix both combos and rebuild the tables". Four legs at `236e761`
(house, azusa in two, shilgengar), the slowest 97 minutes; the other five decks' caches verified
over 2,500 whole games each. What moved is under §0z386. All 21 doc checks pass again.

## 2026-12-26: the engine scan, and queue item 71 (§0z389)

The owner: "Go ahead with the engine scan you proposed first. If you can do the database (number 3)
at the same time that would be great." Item 71 closed with it, as it stood:

71. **SHILGENGAR'S ULTIMATE DOES NOT TELL RIGHTEOUS VALKYRIE OF A RETURNED CLERIC (2026-12-26).** It calls
    `angel_entered` for Angels only, and the Valkyrie's text says "Angel or Cleric" (Speaker of the
    Heavens). Read in the code, not measured. It moves the baseline: do it with the next rebuild.

## 2026-12-26: sixteen swaps, and queue item 70 (§0z390)

The owner answered §0z388: no Doubling Season or Lumra ("I do not" own them), and "Yes, swap out all
16 cards". Measured again on the corrected engine, all seven packages still help, and they are
committed on every leg. Item 70 closed with it. Not built, from the screen's leaders: Valkyrie
Harbinger, Vein Ripper, Multani, Agate Instigator.

## 2026-12-27: the eight tables rebuilt (item 72, §0z394)

One leg a deck at `229453e`, launched 07:09 UTC; karlov's was in at 07:43, dathonlist's at 08:54,
azusa's at 12:44. Every baseline up, no sign flip. The queue item, as it stood:

72. **ALL EIGHT TABLES ARE OWED A REBUILD (§0z389, §0z390, 2026-12-26).** The engine scan and sixteen
    swaps moved every baseline. One rebuild, after the retuning (item 73), by the parallel-rebuild skill: **the owner's call.** Until then `check_docs` says
    SUSPECT for all eight and the rows are the old engine's.

## 2026-12-29: the pod's cards and azusa's slow games, queue items 74 and 75 (§0z396)

Done on the owner's yes, before one rebuild of all eight tables. As queued:

74. **THE POD'S CARDS, READ AGAINST THEIR TEXT (2026-12-27): the owner's call.** 720 cards read, roughly
    180 wrong; the list is `docs/POD_CARD_AUDIT_2026-12-27.md`. By cause: **what a card costs its
    caster is free** (its life, a sacrifice, a discard, cumulative upkeep: about two cards in every
    rival deck); **a trigger no rule reads fires every turn** (`when_of`'s "turn"); **a limit dropped**
    (Sun Titan, Culling Ritual, a tribe's own wipe); **a body of printed toughness 0 is never cast**
    (71 cards, Kalonian Hydra); Toxic Deluge is never cast; a tutor "on top" goes to the hand; and
    about forty bombs that do nothing. It changes how strong the pod is, so its win rate is measured before
    and after, and every table is owed a rebuild after it.

75. **AZUSA'S SLOW GAMES (§0z394, 2026-12-27).** About one game in a hundred takes over 5 seconds and
    one in a thousand over a minute (seeds 5489, 6175 at 20 turns), and they made its table's leg
    5 h 35 min. **The cause, profiled (seed 6436)**: a board of some 18,000 creatures, and
    `keywords.attacked` asks `on_board`, a walk of the whole board, once per attacker: half the
    game's time. The rest is `available_mana` and `land_entered` walking the same board. Ask once,
    by identity, with the next change to `edhmc/` (it moves every fingerprint, and must be proved
    bit-identical). Until then azusa's leg is split in three.

## 2026-12-31: six swaps from the wide search (§0z401)

The owner: "yes, go ahead and test those five cards, leaving the rebuild on hold", then "yes, make all
six swaps, still no rebuild". True Conviction, Essence Warden (azusa and rendmaw), Splinter's
Technique, Return to the Light Realms and Scour for Scrap are in, on every leg. The tables wait.

## 2027-01-02: shared cards, and mana as the cards say it (§0z402-§0z404)

The owner: "start with the shared card lines and precise mana modeling. I will be away for some time, so
model as accurately as you can and save questions for me after the fact if needed". A card two decks play is
one rule now (`edhmc/staples.py`); Signets, filter lands, Cavern of Souls, Plaza of Heroes, Exotic Orchard,
Fellwar Stone, Opal Palace and Archway of Innovation make what their text says, and mana a source made
and a cost did not take floats to the end of the phase. The payment solver could refuse {W}{U} to a {W/U}
and a {W/B} land; it trades now. Junji's crash (item 73) is closed. No rebuild.

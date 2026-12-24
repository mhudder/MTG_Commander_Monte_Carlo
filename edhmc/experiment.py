"""
edhmc.experiment — paired A/B testing of single-card swaps.

The whole difficulty of this problem is signal-to-noise. One card is 1% of a
Commander deck, and game-to-game variance is enormous. Two techniques do the
heavy lifting:

1. COMMON RANDOM NUMBERS. Deck A and deck B are built as the *same list* with
   one slot differing, then shuffled with the *same* RNG seed. The 98 shared
   cards therefore land in identical library positions in both games, and the
   swapped card occupies the same slot. Almost all shuffle variance cancels in
   the difference. This typically cuts the standard error by 5-15x versus
   independent sampling — worth roughly 25-200x the number of trials.

2. PAIRED INFERENCE. We analyse D_i = metric(B_i) - metric(A_i), never the two
   means separately, and report a bootstrap CI on mean(D).
"""

from __future__ import annotations

import os
import statistics
from dataclasses import dataclass

import numpy as np

from edhmc.rendmaw import simulate     # the default sim: rendmaw

# See repl_priority(). "median" (the default since 2026-09-06) casts an
# ablation blank at the deck's own median nonland priority; "dead" restores the
# 0.5 that every table before that date was measured with.
BLANK_PRIORITY = os.environ.get("BLANK_PRIORITY", "median")


def repl_priority(deck):
    """What priority a REPLACEMENT-LEVEL card is cast at.

    Lives here rather than in `ablation.py` because `candidates.py` and
    `run_tivit_groups.py` build the same blank and MUST stay on the same scale
    — and, until 2026-09-17, importing `ablation.py` was not an option, since
    it read `sys.argv` at import time. It no longer does; this stays here
    because the scale is a property of the harness, not of one tool.

    The blank used to be built at 0.5, and that was a bug rather than a choice.
    `main_phase` is greedy on priority, so 0.5 means "cast only when nothing
    else in hand is affordable" — a DEAD card, not a replacement-level one.
    Every real nonland card in the four lists sits between 1.0 and 10.0, so 0.5
    was below the minimum of every deck: the ablation was not comparing the card
    to a mediocre card, it was comparing it to playing 99 cards, and charging
    the difference in tempo to the card.

    The median of the deck's own nonland priorities is this project's existing
    notion of "a typical card in this list" (5.0 rendmaw / lorehold, 6.5 tivit,
    7.0 karlov). It is derived from the deck rather than invented, which is why
    it is preferred to a constant.

    NOT changed at the same time, deliberately:

      threat  the blank leaves `threat` at 0.0, which `opponents.threat_of()`
              derives as `power*0.8` or `mv*0.5`. That LOOKS like the same
              class of bug and is not: 13-35 of each deck's ~64 nonland cards
              also carry threat 0.0 and derive it by the identical rule, so the
              blank is treated exactly as an unremarkable real card is. A scary
              card genuinely does draw more removal and more clocks in this
              model, and charging it for that is the right question.
      body    a creature blank is a 1/1 at every mana value, which is thin at
              the top of the curve. Fixing it means inventing a vanilla P/T
              curve, so it is left alone and said out loud instead.

    See KNOWN_ISSUES.md 0j. `BLANK_PRIORITY=dead` restores the old value.
    """
    if BLANK_PRIORITY == "dead":
        return 0.5
    return float(np.median([c.priority for c in deck if not c.is_land]))

DEFAULT_CFG = {
    "turns": 10,
    "pod_life": 120,            # three opponents at 40
    "opponents": True,          # False -> old pure-goldfish mode
    "pod_brackets": (2, 3, 4),  # mixed pod
    "derived_blocking": True,   # False -> fall back to flat block_rate
    "block_rate": 0.30,         # only used when derived_blocking is False
    "block_share": 0.60,
    "first_wipe_turn": 5,

    # --- pod model v3, made the default 2026-09-04 ------------------------
    # Combat now kills. Before this, 100% of losses in all three decks were an
    # opponent's clock and your life total was inert, which made lifegain,
    # lifelink and any life cost unevaluable. See CANDIDATES_2026-09-04.md.
    # `POD_V1` below restores the previous pod exactly.
    "combat_targeting": "open",   # creatures hit whoever cannot block
    # 0.78 since §0z186 (the owner, 2026-11-08): once a tapped creature stopped
    # blocking (`untapped_blockers`), this is the rate at which the mean T20
    # win rate over the active decks is the old pod's (`fit_pod_knob`, the
    # §0z140 rule). It was 1.0 from pod v2 (2026-09-04) and 0.45 before.
    # `monarch_loss_scale` defaults to it. `incidental_rate=1.0` is the old.
    # 1.45 since §0z204 (2026-11-14): item 44's combat (A1, A2, A4, the
    # pod's hold-back) made the pod weaker, and under A2 this rate is the
    # bridge that sets how often a body attacks (`pod_attack_rate`), at you
    # and at rivals. Fitted by the same rule, crossing 1.453 on seeds
    # 5000..7999; out of sample (20000..22999) mean T20 0.4616 against the
    # old pod's 0.4612, 10.49 turns against 10.48. `POD_PRE_COMBAT` restores
    # 0.78 with the switches.
    # 1.94 since §0z222 (2026-11-16): item 45 (A3 route-aware kills, A5 the
    # pod attacks walkers, A6 held answers) made the pod weaker -- a kill you
    # survive is a round bought. Fitted by the same rule against the old pod:
    # crossing 1.940 on seeds 5000..7999; out of sample (20000..22999) mean
    # T20 0.4597 against the old pod's 0.4630, 10.27 turns against 10.47
    # (`threat_clock_shift`'s 2.92 missed by +0.0145). `POD_PRE_ITEM45`
    # restores 1.45 with the switches.
    # 1.80 since §0z243 (2026-11-21): item 50 (the pod's mana) made the pod
    # STRONGER at the same rate -- the rescale restores its total casts, and
    # the gates cut early ones, mostly at rivals, so more land on you
    # later. Fitted by the same rule against the old pod: crossing 1.800 on
    # seeds 5000..7999; out of sample (20000..22999) mean T20 0.4687 against
    # the old pod's 0.4624 (+0.0063, the edge of that mean's noise), 10.26
    # turns against 10.16. `POD_PRE_ITEM50` restores 1.94 with the switches.
    # 1.37 since §0z341 (2026-12-21): item 62 (the pod's creatures have
    # keywords, its players commanders) made the pod stronger, -0.041 on the
    # mean T20. Fitted by the same rule: crossing 1.373 on seeds 5000..7499;
    # out of sample (20000..24999) mean T20 0.5401 against the old pod's
    # 0.5368, 10.45 turns against 10.16. `POD_PRE_ITEM62` restores 1.80 with
    # the switches.
    # 2.3 since §0z342 (2026-12-22): the pod's creatures are real cards at
    # real prices, so its boards come later. Fitted with `pod_growth_rate`
    # 1.6 and `threat_clock_shift` 3.5, all three to the old pod's mean T20
    # AND its split of your losses between combat and the kills; this rate
    # alone cannot reach it, being capped at every body attacking.
    # `POD_PRE_0Z342` restores the three with the switch.
    # 4.0 since §0z343 (2026-12-22): the pod cast bodies it never paid for;
    # with that fixed its boards are smaller, so this and `threat_clock_shift`
    # 4.0 hold the mean T20 and most of the split. At 4.0 nearly every body
    # that could attack does, unless the pod holds it back
    # (`pod_hold_back`). `POD_PRE_0Z343` restores both.
    "incidental_rate": 4.0,
    # The creature cards an opponent picks its next cast from, 3 until §0z344
    # (2026-12-22): mana it spent on creatures now buys its other permanents
    # too, and 4 holds the mean T20 and the split of your losses.
    # `POD_PRE_0Z344` restores 3 with the switch.
    "pod_body_hand": 4,
    "clock_shift": 2,             # the deus ex machina arrives later
    "archetypes": True,           # aggro / midrange / control / combo pods

    "hold_up_rate": 0.60,       # P(you held up Heroic Intervention)
    "counter_threshold": 4.0,
    "set_top_gate": 4.0,       # min mana saved before paying to set the top
    "starting_life": 40,
    "clock_rearm": 4,          # turns before a fired opponent clock re-arms

    "opp_instant_rate": 0.8,
    "on_the_draw": True,

    # --- combat is declared at the POD, not at one player (2026-09-08) -----
    # `opponents.damage_single` used to take the entire swing to one opponent.
    # Measured on azusa: 491 swings of 120+ damage -- the pod's whole combined
    # life -- and every one killed EXACTLY ONE player while a mean of 1.82 were
    # still alive; the biggest single hit was 933,017 damage and killed one.
    # A board dealing 933,017 was worth the same as one dealing 41.
    # `opponents.combat_damage` splits the attack, assigning each defender
    # enough that the swing still kills if they remove its biggest attacker.
    # False restores the old behaviour exactly and is how any table published
    # before 2026-09-08 is reproduced.
    "combat_split": True,
    # Only read when combat_split is False: "weakest" is the old (incoherent)
    # blocker source, "target" counts the blockers of the player being hit.
    "combat_defender": "weakest",
}

# ---------------------------------------------------------------------------
# Pod v2 — combat that actually kills (2026-09-04)
# ---------------------------------------------------------------------------
# No longer opt-in: DEFAULT_CFG carried these values (and POD_V3's
# archetypes) from 2026-09-04, so `dict(DEFAULT_CFG, **POD_V2)` changed
# nothing -- until §0z186 set `incidental_rate` 0.78, which POD_V2 does not
# carry: it stays 1.0, the value its date's numbers were measured at. To
# reproduce a number from before 2026-09-04, use POD_V1 below.
#
#   combat_targeting="open"  creatures swing at the player who cannot block,
#                            not at the scariest board (see opponents.combat_share)
#   incidental_rate=1.0      up from 0.45
#   clock_shift=2            the deus ex machina arrives two turns later, paying
#                            back the lethality that combat now supplies
#
# Chosen to PRESERVE the existing calibration, not to hit a life-share target.
# Fitted over a 25-point grid by `fit_pod.py`; that script's mechanical best is
# (1.2, 4), which reaches a 0.65 life-share but costs Rendmaw and Lorehold
# ~25% of their win rate. The 0.65 target was invented — no published data on
# EDH elimination causes was found — so it is not worth re-baselining the whole
# project against. Game length IS anchored: the Command Zone's 100+ game sample
# puts the average game at turn 10.29 with 70% between 8 and 12.
#
#   metric              baseline (v1)          POD_V2
#   win r/l/k           0.295/0.220/0.428      0.290/0.188/0.454
#   turns r/l/k         12.1/13.5/11.7         12.9/13.3/12.6
#   life-share of losses  0.00/0.00/0.00       0.31/0.51/0.21
#
# Note the life-share now VARIES BY DECK, which is the whole point: Lorehold
# runs 11 creatures and gets attacked, Karlov is creature-dense and gains life
# and does not. The old model could not express that difference at all.
POD_V2 = {
    "combat_targeting": "open",
    "incidental_rate": 1.0,
    "clock_shift": 2,
}

# POD_V3 = POD_V2 plus per-opponent archetypes. The archetype multipliers are
# normalised to a weighted mean of 1, so this adds VARIANCE between pods, not
# average difficulty — see opponents.ARCHETYPES.
POD_V3 = dict(POD_V2, archetypes=True)

# POD_V4 -- THE DEFAULT POD SINCE §0z140 (the owner, 2026-10-15). Its values
# live in `opponents.POD_DEFAULTS`, read in one place; this dict is a copy of
# that one, so `dict(DEFAULT_CFG, **POD_V4)` changes nothing now, and
# `POD_PRE_V4` below reproduces every number from before §0z140. The history
# (§0z130, §0z131, §0z132, §0z134): item 24's changes 1-3: the pod's creatures as bodies that die (and block only
# when it matters), its kills as routes your answers can delay, and your
# instants cast on its turn from the mana you held -- with the kill
# timing re-fitted so the mean T20 win rate over the active decks equals this
# pod's (`diagnostics/fit_threat_clock.py`, the owner's target, 2026-10-13):
# 1.89 rounds earlier on the pod as §0z132 found it, 1.97 once §0z133 stopped
# eliminated opponents acting -- 2.0, 2.05 with "reland" and 2.3 with §0z138 below. Adopted with one parallel
# rebuild of every active table (§0z140).
# A RE-ARMED CLOCK'S ROUTE IS REBUILT (§0z136, §0z137, the owner, 2026-10-14):
# under "keep" its pieces stayed out, and a fifth to a quarter of your answers
# landed there and bought half as much. "reland" lifts four decks +0.005 to
# +0.008 at T20, and the fit under it is 2.05 (keep's was 1.94).
# ITEM 24'S LAST FOUR ANSWERS (§0z138) -- Damn's single-target mode, the
# voting answers, the attack taxes, the wipe gate reading routes -- are read
# under `pod_threats` and so are in this pod by default; they raise the mean
# T20 win rate, and the fit with them is 2.31 -- 2.3 here.
# Change 3 (§0z134), instants cast on the pod's turn from held mana, moves the
# six-deck mean about +0.005 at T20, inside the fit's own noise, so the shift
# was not re-fitted for it.
from edhmc.opponents import POD_DEFAULTS as _POD_DEFAULTS   # noqa: E402
POD_V4 = dict(_POD_DEFAULTS)

# The pod before §0z204: item 44's combat OFF -- your attackers never die,
# you never block, the pod's attack at you is the formula (`chip_amount`),
# rivals never lose life to each other, the pod keeps nothing home. Every
# table built before §0z204 (the six at 63d20e7, trostani's at bd9e7ae) is
# this pod's, and `dict(DEFAULT_CFG, **POD_PRE_COMBAT)` plays it exactly,
# the re-fit's rate included (§0z204).
POD_PRE_COMBAT = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "attacker_deaths": False,
    "you_block": False,
    "rival_combat": False,
    "pod_hold_back": False,
    "incidental_rate": 0.78,
}

# The pod before §0z222: item 45 OFF -- a clock that picks you ends the game
# at any life and board (A3), your walkers are never attacked (A5), and the
# pod's removal is cast in its own main phase only (A6). Every table built
# before §0z222 (the six of §0z219) is this pod's, and
# `dict(DEFAULT_CFG, **POD_PRE_ITEM45)` plays it exactly, the old rate
# included.
POD_PRE_ITEM45 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "route_kills": False,
    "pod_attacks_walkers": False,
    "held_answers": False,
    "incidental_rate": 1.45,
}

# The pod before §0z243: item 50 OFF -- the pod has no mana: its removal,
# wipes and counterspells are rolled at rates that stood for the card and
# the mana together, a ward is paid from the pod's turn number, Ghostly
# Prison and Propaganda turn away a share of attackers, and your removal
# hands it nothing. Every table built before §0z243 is this pod's, and
# `dict(DEFAULT_CFG, **POD_PRE_ITEM50)` plays it exactly, the old rate
# included.
POD_PRE_ITEM50 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "pod_mana": False,
    "pod_answer_mana": False,
    "pod_tax_mana": False,
    "pod_removal_mana": False,
    "pod_gifts": False,
    "pod_rate_scale": None,
    "incidental_rate": 1.94,
}

# The pod before item 52's mana creatures (§0z247, the owner, 2026-11-22):
# `dict(DEFAULT_CFG, **POD_PRE_ITEM52)` plays the pod of `376c121`.
POD_PRE_ITEM52 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "pod_mana_creatures": False,
}

# The pod before §0z264's cost cap (the owner, 2026-11-26: "take the cost
# cap"): an arriving body charged its rolled mana value, 1..4, whatever the
# opponent's sources.
POD_PRE_0Z264 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "pod_body_mv_cap": False,
}

# The pod before §0z266 (the owner, 2026-11-26: "drop the reserve before
# bodies"): development charged, never gated, at today's growth rate. With
# the cost cap it is the 0.4871 pod item 52's re-fit holds.
POD_PRE_0Z266 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "pod_develop_gated": False,
    "pod_gate_reserve": True,
    "pod_growth_rate": 0.7,
}

# The pod before item 62 (§0z341, the owner, 2026-12-21): its creatures had no
# keyword but flying, and no opponent had a commander.
POD_PRE_ITEM62 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "combat_kills": False,
    "pod_stack": False,
    "pod_permanents": False,
    "pod_body_hand": 3,
    "pod_more_keywords": False,
    "pod_real_bodies": False,
    "pod_keywords": False,
    "pod_commanders": False,
    "incidental_rate": 1.80,
    "pod_growth_rate": 0.91,
    "threat_clock_shift": 2.3,
}

# The pod before §0z342 (the owner, 2026-12-22): its creatures' sizes, costs and
# flight rolled from spreads nobody had data for, only their keywords real.
POD_PRE_0Z342 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "combat_kills": False,
    "pod_stack": False,
    "pod_permanents": False,
    "pod_body_hand": 3,
    "pod_more_keywords": False,
    "pod_real_bodies": False,
    "incidental_rate": 1.37,
    "pod_growth_rate": 0.91,
    "threat_clock_shift": 2.3,
}

# The pod before §0z343 (the owner, 2026-12-22): its creatures had no haste,
# flash, indestructible or ward. NOT the pod §0z342 measured: that one also got
# bodies it never paid for (`charge_growth`, a bug, no switch).
POD_PRE_0Z343 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "combat_kills": False,
    "pod_stack": False,
    "pod_permanents": False,
    "pod_body_hand": 3,
    "pod_more_keywords": False,
    "incidental_rate": 2.3,
    "threat_clock_shift": 3.5,
}

# The pod before §0z344 (the owner, 2026-12-22): its artifacts, enchantments
# and planeswalkers were a count of rocks and the pieces of its kill.
POD_PRE_0Z344 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "combat_kills": False,
    "pod_stack": False,
    "pod_permanents": False,
    "pod_body_hand": 3,
    "threat_clock_shift": 4.0,
}

# The pod before §0z345 (the owner, 2026-12-22): every answer resolved, no
# counterspell was ever answered, and nothing was sacrificed in response.
POD_PRE_0Z345 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "combat_kills": False,
    "pod_stack": False,
    "threat_clock_shift": 4.0,
}

# The pod before §0z346 (the owner, 2026-12-22): a combat kill was 40 power
# from nowhere in a main phase.
POD_PRE_0Z346 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "combat_kills": False,
    "threat_clock_shift": 4.0,
}

# The pod before §0z348-§0z352 (the owner, 2026-12-22): its creatures came from
# a pool that never ran out, its removal was a rate a turn, and nothing it
# played but a keyword, a rock or an engine's role did anything.
POD_PRE_0Z348 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "threat_clock_shift": 4.3,
}

# The pod before §0z363: no rituals, free spells, protection, overruns, extra
# turns, outlets, copies, nor sizes that count, and land counts alone decide a
# mulligan. What the census reads has no switch.
POD_PRE_0Z363 = {
    "pod_card_kills": False,
    "pod_extra_combats": False,
    "pod_destroys_lands": False,
    "pod_poison": False,
    "pod_gives": False,
    "pod_saves_in_combat": False,
    "pod_mana_text": False,
    "pod_free_spells": False,
    "pod_protects": False,
    "pod_overruns": False,
    "pod_alpha_strikes": False,
    "pod_extra_turns": False,
    "pod_sac_outlets": False,
    "pod_copies": False,
    "pod_more_statics": False,
    "pod_colour_mulligans": False,
    "threat_clock_shift": 0.7,
}

# The pod before §0z374: a turn rolled before the game says when an opponent
# wins, by the pieces of a route.
POD_PRE_0Z374 = {
    "pod_card_kills": False,
}

# The pod before §0z365-§0z368: one combat a turn, and no gifts.
POD_PRE_0Z365 = {
    "pod_card_kills": False,
    "pod_extra_combats": False,
    "pod_destroys_lands": False,
    "pod_poison": False,
    "pod_gives": False,
    "pod_saves_in_combat": False,
    "threat_clock_shift": -3.2,
}

# The pod before queue item 62's last round (§0z358-§0z362): you go first, a
# rival is as scary as the clock says, the flat rates of item 56, and cards
# whose static abilities do nothing. The lists' threat scores and what the
# census reads of a trigger have no switch.
POD_PRE_0Z358 = {
    **POD_PRE_0Z363,
    "your_seat": 0,
    "pod_threat_from_board": False,
    "pod_static_text": False,
    "pod_land_counts": False,
    "rendmaw_pod_casts": False,
    "searing_light_bodies": False,
    "threat_clock_shift": 4.1,
}

# The pod before §0z353-§0z357 (the owner, 2026-12-22): any mana paid for any
# card, only you were countered, and "whenever" was once a turn. Protection,
# theft and the card data have no switch, being card text.
POD_PRE_0Z353 = {
    **POD_PRE_0Z358,
    "pod_rivals_counter": False,
    "pod_coloured_mana": False,
    "pod_event_triggers": False,
    "threat_clock_shift": 3.5,
}

# The X spells before item 45's flip (§0z248, the owner, 2026-11-22: "flip
# genesis wave, torment, meathook and debt"): `dict(DEFAULT_CFG,
# **PRE_ITEM45)` plays each at its old fixed X, Meathook with no ETB and
# Agadeem's front face the blank it was. The last four (`animist_x`,
# `nylea_x`, `gsz_x_plan`, `agadeem_x`) were flipped 2026-11-23 ("flip the
# switch on ALL X cards"); `PRE_ITEM45_REST` restores only those.
PRE_ITEM45_REST = {
    "animist_x": False,
    "nylea_x": False,
    "gsz_x_plan": False,
    "agadeem_x": False,
}
PRE_ITEM45 = {
    "genesis_wave_x": False,
    "torment_x": False,
    "meathook_x": False,
    "debt_x": False,
    **PRE_ITEM45_REST,
}

# The pod before §0z140: no bodies, no routes, no responses. Every table and
# every number in KNOWN_ISSUES dated before 2026-10-15 is this pod's.
POD_PRE_V4 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "pod_bodies": False,
    "pod_threats": False,
    "rearm_rule": "keep",
    "threat_clock_shift": 0.0,
    "pod_responses": False,
}

# The pod as it stood before 2026-09-04, kept so any earlier number in the
# project can be reproduced exactly.
POD_V1 = {
    "combat_targeting": "threat",
    "incidental_rate": 0.45,
    "clock_shift": 0,
    "archetypes": False,
}

# `opponents_killed` IS ANY-CAUSE, not "kills your board caused" — it counts
# opponents eliminated by each other's clocks too. The kills your attack
# actually made are `m["combat_kills"]`, which is a separate counter as of
# 2026-09-11; before that both were written to this name and this one won.
# See `opponents.combat_damage`.
METRICS = ("won", "damage", "cards_drawn", "rendmaw_triggers", "tokens_made",
           "opponents_killed", "turns_played", "final_board_power",
           "removal_eaten", "wipes_suffered", "countered")


@dataclass
class ABResult:
    metric: str
    mean_a: float
    mean_b: float
    mean_diff: float
    ci_low: float
    ci_high: float
    p_value: float
    n: int

    @property
    def significant(self) -> bool:
        return self.ci_low > 0 or self.ci_high < 0

    def line(self, name_a, name_b) -> str:
        star = "  *" if self.significant else "   "
        pct = (self.mean_diff / self.mean_a * 100) if self.mean_a else 0.0
        return (f"{self.metric:<20} {self.mean_a:>9.2f} {self.mean_b:>9.2f} "
                f"{self.mean_diff:>+9.2f} {pct:>+7.1f}%  "
                f"[{self.ci_low:>+7.2f}, {self.ci_high:>+7.2f}] "
                f"p={self.p_value:<7.4g}{star}")


def _swap_many(deck, out_names, in_cards):
    """Replace n cards with n others, preserving list positions.

    Position matters: keeping the swapped slots in place is what lets common
    random numbers cancel the shuffle variance of the other 97 cards.
    """
    assert len(out_names) == len(in_cards), "swap must be n-for-n"
    new = list(deck)
    for out_name, in_card in zip(out_names, in_cards):
        for i, c in enumerate(new):
            if c.name == out_name:
                new[i] = in_card
                break
        else:
            raise KeyError(f"{out_name} not in deck")
    return new


def run_ab(deck, commander, out_card, in_card, n=20000, cfg=None,
           base_seed=1234, turns=None, sim=None):
    """Simulate n paired games. Deck A keeps `out_card`; deck B plays `in_card`.

    `out_card` / `in_card` may each be a single value or a matched list, for
    multi-card swaps. `sim` selects the engine (defaults to the Rendmaw one).
    """
    sim = sim or simulate
    cfg = dict(DEFAULT_CFG, **(cfg or {}))
    if turns:
        cfg["turns"] = turns
    outs = [out_card] if isinstance(out_card, str) else list(out_card)
    ins = [in_card] if not isinstance(in_card, (list, tuple)) else list(in_card)
    cfg["watch"] = frozenset(outs) | {c.name for c in ins}
    deck_a = list(deck)
    deck_b = _swap_many(deck, outs, ins)

    rows_a, rows_b = [], []
    for i in range(n):
        seed = base_seed + i                      # <- common random numbers
        rows_a.append(sim(deck_a, commander, cfg, seed))
        rows_b.append(sim(deck_b, commander, cfg, seed))
    return rows_a, rows_b, cfg


def analyse(rows_a, rows_b, metrics=METRICS, boots=4000, rng_seed=7):
    rng = np.random.default_rng(rng_seed)
    out = []
    n = len(rows_a)
    for m in metrics:
        a = np.array([r[m] for r in rows_a], dtype=float)
        b = np.array([r[m] for r in rows_b], dtype=float)
        d = b - a
        idx = rng.integers(0, n, size=(boots, n))
        boot_means = d[idx].mean(axis=1)
        lo, hi = np.percentile(boot_means, [2.5, 97.5])
        se = d.std(ddof=1) / np.sqrt(n)
        t = d.mean() / se if se > 0 else 0.0
        from scipy import stats as st
        p = 2 * st.t.sf(abs(t), df=n - 1)
        out.append(ABResult(m, a.mean(), b.mean(), d.mean(), lo, hi, p, n))
    return out


def report(rows_a, rows_b, name_a, name_b, cfg, results):
    w = 100
    print("=" * w)
    print(f"A = {name_a}   vs   B = {name_b}")
    print(f"n = {len(rows_a):,} paired games (common random numbers) | "
          f"{cfg['turns']} turns | block_rate={cfg['block_rate']}")
    print("=" * w)
    print(f"{'metric':<20} {'A':>9} {'B':>9} {'B-A':>9} {'rel':>8}  "
          f"{'95% CI of diff':>19} {'':<10}")
    print("-" * w)
    for r in results:
        print(r.line(name_a, name_b))
    print("-" * w)
    print("* = 95% CI excludes zero")


def analyse_conditional(rows_a, rows_b, metrics=METRICS, **kw):
    """Restrict to the paired games where at least one side drew the test card.

    A single card is drawn in only ~17% of ten-turn games. The unconditional
    mean is the number that matters for deckbuilding EV, but it hides how big
    the effect is *when the card shows up*. Both are worth reading.
    """
    keep = [i for i in range(len(rows_a))
            if rows_a[i]["cast_test_card"] or rows_b[i]["cast_test_card"]]
    return keep, analyse([rows_a[i] for i in keep], [rows_b[i] for i in keep],
                         metrics=metrics, **kw)

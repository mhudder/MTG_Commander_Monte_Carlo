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
              card genuinely does draw more removal and more attacks in this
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

    # Creatures hit whoever cannot block (`opponents.combat_share`).
    "combat_targeting": "open",
    # The rate that sets how often a creature of the pod's attacks
    # (`pod_attack_rate`), re-fitted each time the pod changed so the mean T20
    # win rate held (§0z140's rule; §0z186, §0z204, §0z222, §0z243, §0z341 to
    # §0z343). At 4.0 nearly every body that could attack does, unless the pod
    # holds it back (`pod_hold_back`). `monarch_loss_scale` defaults to it.
    "incidental_rate": 4.0,
    # The creature cards an opponent with no real deck picks its next cast from
    # (§0z344).
    "pod_body_hand": 4,
    "archetypes": True,           # aggro / midrange / control / combo pods

    "hold_up_rate": 0.60,       # P(you held up Heroic Intervention)
    "counter_threshold": 4.0,
    "set_top_gate": 4.0,       # min mana saved before paying to set the top
    "starting_life": 40,

    "opp_instant_rate": 0.8,
    "on_the_draw": True,

}

# ---------------------------------------------------------------------------
# Older pods, for the tests that need one simpler than the default
# ---------------------------------------------------------------------------
# `opponents.POD_DEFAULTS` is the default pod, read in one place; this copy of
# it says so out loud, and changes nothing. The dicts below it switch parts
# off. NONE PLAYS A POD AN OLD TABLE WAS MEASURED ON: the rolled kill turn and
# the round ordered by kind are gone from the code (§0z376), so an old number
# is reproduced at its own commit.
from edhmc.opponents import POD_DEFAULTS as _POD_DEFAULTS   # noqa: E402
POD_V4 = dict(_POD_DEFAULTS)

# Item 44's combat off (§0z204): your attackers never die, you never block,
# the pod's attack at you is a formula (`chip_amount`).
POD_PRE_COMBAT = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "attacker_deaths": False,
    "you_block": False,
    "rival_combat": False,
    "pod_hold_back": False,
    "incidental_rate": 0.78,
}

# Item 50 off (§0z243): the pod has no mana, and its answers are flat rates.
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

# Its real decks off (§0z348): creatures from a pool, removal at a rate.
POD_PRE_0Z348 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
}

# No bodies, no answers aimed at the pod, no responses (§0z140).
POD_PRE_V4 = {
    "pod_real_decks": False,
    "attack_pod_walkers": False,
    "pod_bodies": False,
    "pod_threats": False,
    "pod_responses": False,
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

# `opponents_killed` IS ANY-CAUSE, not "kills your board caused" — it counts
# opponents eliminated by each other too. The kills your attack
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

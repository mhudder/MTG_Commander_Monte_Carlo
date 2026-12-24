#!/usr/bin/env python3
"""Harness validation: the A/A control on every engine, and the CRN audit.

    python -m tools.validate          # one engine per CPU
    python -m tools.validate -j 1     # everything in this process, in order
    python -m tools.validate --full   # ten times the A/A games: before a rebuild

AN A/A CONTROL FAILS THE RUN (§0z376). Every key of the two legs' output is
compared game by game, and one difference anywhere exits 1. Until then the
control only PRINTED three metrics' means: a leak was caught if somebody read
the screen, and one in any other counter was not shown at all. The whole
output says more per game than three means, so the everyday run plays a tenth
of the games. What that costs: a leak that shows in one game in 1,000 is
found by 300 games a quarter of the time, by --full's 3,000 nineteen times in
twenty.

PARALLEL BY ENGINE, NEVER BY LEG (§0z333). Each engine's A/A control and
each deck's CRN audit is one task in a process pool. Inside a task nothing
changed: `run_ab` plays leg A and leg B of each seed one after the other in
ONE process, which is what an A/A exists to check -- state one game leaves
behind (a module global, a mutated Card shared by both lists) that changes
the next. The tasks are independent, so running them side by side changes
only the wall time. The output is printed in the same order as ever.

The CRN variance-reduction factor that used to close this run is gone
(the owner, 2026-12-18, §0z333): 16,000 rendmaw games that asserted nothing.
Its last reading is under §0z333.
"""
import os
import sys
from multiprocessing import Pool

# One A/A control per engine: (title, deck module, card swapped for itself,
# n, turns or None for the default, engine module or None for rendmaw's,
# metrics). The card is the decision a script cannot make.
AA_CASES = [
    ("A/A control — identical decks under common random numbers.\n"
     "Any nonzero difference here means the harness is leaking randomness.",
     "rendmaw_v12", "March of the World Ooze", 5000, None, None,
     ("damage", "cards_drawn", "tokens_made")),
    # Verge Rangers until 2026-10-10, when v17 committed it out
    # (-Verge Rangers +Furygale Flocking). An A/A needs only a card in the list.
    ("\n\nLorehold engine — A/A control",
     "lorehold_v17", "Hexing Squelcher", 3000, 14, "lorehold",
     ("mv_cheated", "miracles_cast", "damage")),
    ("\nTivit engine — A/A control",
     "tivit_v1", "Academy Manufactor", 3000, 14, "tivit",
     ("artifacts_made", "votes_cast", "damage")),
    ("\nKarlov engine — A/A control",
     "karlov_v2", "Blood Artist", 3000, 14, "karlov",
     ("lifegain_triggers", "life_gained", "damage")),
    ("\nShilgengar engine — A/A control",
     "shilgengar_v1", "Blood Artist", 3000, 14, "shilgengar",
     ("blood_made", "creatures_sacrificed", "damage")),
    ("\nAzusa engine — A/A control",
     "azusa_v1", "Lotus Cobra", 3000, 14, "azusa",
     ("landfall_triggers", "lands_played", "damage")),
    ("\nTrostani engine — A/A control",
     "trostani_v1", "Bramble Sovereign", 3000, 14, "trostani",
     ("tokens_made", "populates", "damage")),
    ("\nSaga engine (a DRAFT, §0z286) — A/A control",
     "saga_v1", "Summon: Magus Sisters", 3000, 14, "saga",
     ("chapters_resolved", "final_chapters", "damage")),
    ("\nSaga engine, the Dathon draft (§0z287) — A/A control",
     "dathon_v1", "Inexorable Tide", 3000, 14, "saga",
     ("chapters_resolved", "cards_drawn", "damage")),
    ("\nSaga engine, the owner's Dathon list (§0z290) — A/A control",
     "dathonlist_v1", "Wildsear, Scouring Maw", 3000, 14, "saga",
     ("chapters_resolved", "cards_drawn", "damage")),
    ("\nDice engine, the Mr. House list (§0z325) — A/A control",
     "house_v1", "Brazen Dwarf", 3000, 14, "house",
     ("dice_rolled", "robots_made", "damage")),
]

# ---------------------------------------------------------------------------
# THE CRN AUDIT — the check the A/A control structurally cannot perform
# ---------------------------------------------------------------------------
# Every control above swaps a card for ITSELF. The two branches therefore never
# diverge, take the same draws in the same order by construction, and print
# +0.00 whether or not the engine leaks. Eleven mid-game leaks in five files
# passed that check for months (§0z17 / queued item 19), and one of them —
# Sunbird's Invocation — took 1,100 mid-game draws in the branch that had it
# against 132 in the branch that did not, decorrelating 15.3% of seeds.
#
# So this runs REAL swaps, where the branches genuinely differ, and asserts the
# structural invariant instead of a difference: once the opening hand is
# decided, the game RNG is never touched again. Everything mid-game goes
# through engine.CRNStreams, which is addressed by effect and occurrence rather
# than consumed in order, so one branch doing more of something cannot shift
# what the other branch reads. Nonzero below IS the bug.
#
# The swap is a REPLACEMENT-LEVEL BLANK, exactly as `ablation.py` builds one,
# for two reasons: it is a real divergence (the branches play different games),
# and it needs no per-deck candidate catalog, so every engine is covered by the
# same three lines and a new engine cannot be quietly left out of the audit —
# which is how §0z16's per-deck blind spot happened.
#
# THE LISTS ARE `build_pending`'s, NOT THE MODULES' — and getting this wrong
# once already cost the audit its whole point. The first version built each
# deck from its module, which is the COMMITTED list, and on that list
# lorehold's `sunbird()` never executes: Sunbird's Invocation is STAGED, not
# committed. So the audit ran clean over the single worst leak in the project
# — the 1,100-draw one this section exists to prevent — and a mutation putting
# that leak back was not detected, because the code was never reached.
# `ablation.py` and `candidates.py` both measure `build_pending`, so that is
# the list an audit of their randomness has to range over. §0z15's rule: a
# check that skips a category is blind exactly where the bug is.
#
# One hand-picked real swap per deck -- the card is the decision a script
# cannot make; the engine comes from the registry (§0z32), and a deck with no
# case here is reported rather than silently skipped (§0z15).
CRN_CASES = {
    "rendmaw": "March of the World Ooze",
    "lorehold": "Hexing Squelcher",     # Verge Rangers until v17
    "tivit": "Academy Manufactor",
    "karlov": "Blood Artist",
    "shilgengar": "Blood Artist",
    "azusa": "Lotus Cobra",
    "trostani": "Bramble Sovereign",
    # Its chapters roll a random mode (`crn_randrange`, §0z17): the
    # addressed randomness this audit is for.
    "saga": "Summon: Magus Sisters",
    # The Dathon draft (§0z287): the same engine, its own paths --
    # floating mana, copies, proliferate on a cast.
    "dathon": "Summon: Magus Sisters",
    # The owner's Dathon list (§0z290): Wildsear's cascade shuffles the
    # exiled cards to the bottom (`crn_shuffle`), as Pia's search does.
    "dathonlist": "Wildsear, Scouring Maw",
    # The Mr. House list (§0z325): Barbarian Class's extra dice come from
    # their own addressed stream (`dice.throw`), every other die too.
    "house": "Barbarian Class",
}


def differing(ra, rb) -> list:
    """[(game number, the keys that differ)] of two legs, on their WHOLE
    output. By `repr`, so a NaN equals itself and 1 is not 1.0."""
    out = []
    for i, (a, b) in enumerate(zip(ra, rb)):
        keys = sorted(k for k in {*a, *b}
                      if repr(a.get(k)) != repr(b.get(k)) or (k in a) != (k in b))
        if keys:
            out.append((i, keys))
    return out


def aa_control(i: int, full: bool = False) -> tuple[bool, str]:
    """One engine's A/A control, both legs in THIS process; (identical, its
    printed lines)."""
    import importlib
    from edhmc.experiment import run_ab, analyse
    title, deck_mod, card, n, turns, engine, metrics = AA_CASES[i]
    deck, cmd = importlib.import_module(f"edhmc.decks.{deck_mod}").build()
    sim = importlib.import_module(f"edhmc.{engine}").simulate if engine else None
    same = [c for c in deck if c.name == card][0]
    n = n if full else n // 10
    ra, rb, _ = run_ab(deck, cmd, card, same, n=n,
                       cfg={"turns": turns} if turns else None, sim=sim)
    lines = [title] + ["   " + r.line("A", "A")
                       for r in analyse(ra, rb, metrics=metrics)]
    bad = differing(ra, rb)
    lines.append(f"   the whole output: {n - len(bad)} of {n} games identical"
                 + ("" if not bad else
                    f"   *** NOT IDENTICAL *** first at game {bad[0][0]}: "
                    f"{', '.join(map(str, bad[0][1][:6]))}"))
    return not bad, "\n".join(lines)


def crn_audit(name: str) -> tuple[bool, str]:
    """One deck's CRN audit over a real swap; (sealed, its printed lines)."""
    from edhmc.engine import Card
    from edhmc.experiment import run_ab, repl_priority
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS as REGISTRY
    d, c = build_pending(name)
    blank = Card(name="__crn_blank__", types=frozenset({"Creature"}),
                 cost={"gen": 3}, power=1, toughness=1,
                 priority=repl_priority(d))
    ra_, rb_, _ = run_ab(d, c, CRN_CASES[name], blank, n=300,
                         cfg={"turns": 20, "crn_audit": True},
                         sim=REGISTRY[name].sim)
    leaked_a = sum(r.get("rng_after_opening", 0) for r in ra_)
    leaked_b = sum(r.get("rng_after_opening", 0) for r in rb_)
    mid_a = sum(r.get("crn_draws", 0) for r in ra_)
    mid_b = sum(r.get("crn_draws", 0) for r in rb_)
    ok = (leaked_a == 0 and leaked_b == 0)
    return ok, (f"  {name:<10} game-RNG draws after opening hand: "
                f"A={leaked_a} B={leaked_b}   {'OK' if ok else '*** LEAKING ***'}\n"
                f"  {'':<10} addressed mid-game draws (may differ — that is the "
                f"decks differing, not a leak): A={mid_a} B={mid_b}")


def missing_cases() -> list:
    """The registry's decks with no CRN audit case."""
    from edhmc.registry import DECKS as REGISTRY
    return sorted(set(REGISTRY) - set(CRN_CASES))


def main() -> int:
    # Everything below was module-level until 2026-09-17 (L2 of that day's
    # review): importing this file RAN the whole validation. It is a
    # function now; `python -m tools.validate` behaves exactly as before.
    missing = missing_cases()
    if missing:
        raise SystemExit(f"validate.py has no CRN audit case for {missing}; "
                         f"add one -- a deck the audit skips is unaudited.")

    args = sys.argv[1:]
    jobs = os.cpu_count() or 1
    if "-j" in args:
        jobs = max(1, int(args[args.index("-j") + 1]))
    full = "--full" in args

    if jobs == 1:
        aa = (aa_control(i, full) for i in range(len(AA_CASES)))
        audit = (crn_audit(name) for name in CRN_CASES)
        pool = None
    else:
        pool = Pool(min(jobs, len(AA_CASES) + len(CRN_CASES)))
        # Everything is submitted at once, so the short audits fill the tail
        # of the long A/A controls; results are read back in order.
        aa_f = [pool.apply_async(aa_control, (i, full))
                for i in range(len(AA_CASES))]
        audit_f = [pool.apply_async(crn_audit, (n,)) for n in CRN_CASES]
        aa = (f.get() for f in aa_f)
        audit = (f.get() for f in audit_f)
    try:
        moved = 0
        for ok, block in aa:
            moved += not ok
            print(block, flush=True)

        print("\n" + "=" * 78)
        print("CRN audit — real swaps, asserting the game RNG is sealed after the "
              "opening hand")
        print("=" * 78)
        failures = 0
        for ok, block in audit:
            failures += not ok
            print(block, flush=True)
    finally:
        if pool is not None:
            pool.close()
            pool.join()

    if moved:
        print(f"\nA/A CONTROL FAILED on {moved} engine(s): a deck against "
              f"itself played differently, so state one game leaves behind "
              f"reaches the next, and every paired result is suspect.",
              file=sys.stderr)
        if not failures:
            return 1
    if failures:
        raise SystemExit(
            "\nCRN AUDIT FAILED. A branch drew from the game RNG after its opening "
            "hand, so the two branches of every A/B test can consume different "
            "numbers from the same sequence and the pairing breaks from there on. "
            "Route the draw through engine.crn_random / crn_randrange / "
            "crn_shuffle. See KNOWN_ISSUES.md §0z17.")
    print("  -> sealed on every engine tested, and every A/A game identical.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

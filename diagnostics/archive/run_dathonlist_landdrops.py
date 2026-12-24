#!/usr/bin/env python3
"""The owner's Dathon list's land drops, read off the games (§0z301).

    python -m diagnostics.run_dathonlist_landdrops [--n=2000] [--out=PATH]

The owner, 2026-12-04: "I believe the deck should always keep at least 1
land in hand for next turn ... it should always play tower". Two hunches
about the pilot, as counters: (1) cleanup throws away the hand's last land
and the next turn's drop is missed; (2) Reliquary Tower is in hand but
another land is played, and the hand then goes over seven. Every turn of
your own, at cleanup (`engine._discard_to_hand_size`, wrapped) and at the
land step (`SagaGame.land_step`, wrapped), under the default pilot and each
of §0z301's three knobs. Seeds 5000.., T20. A missed drop is a turn whose
cleanup begins with a land drop unused; it is ATTRIBUTED to a land drawn
after the land step (in hand at cleanup, none at the land step), to the
last cleanup having discarded every land in hand, or to no land kept or
drawn. Counters are a mechanism, not the objective: win rate is
`run_dathonlist_lands`.
"""
import sys
from collections import Counter
from multiprocessing import Pool
import numpy as np

TOWER = "Reliquary Tower"


def _job(args):
    lo, hi, extra = args
    import edhmc.engine as EN
    import edhmc.saga as SA
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    deck, cmd = build_pending("dathonlist")
    t = Counter()
    real_disc, real_step = EN._discard_to_hand_size, SA.SagaGame.land_step

    def land_step(g, every_drop=True):
        if not every_drop:
            return real_step(g, every_drop)
        tower_in = any(c.name == TOWER for c in g.hand) and not g.has(TOWER)
        before = {id(p) for p in g.board}
        lands_in = sum(c.is_land for c in g.hand)
        g.__dict__.setdefault("_ld", {"prev_land_disc": False})["step_land"] = lands_in
        real_step(g, every_drop)
        played = [p.card.name for p in g.board if id(p) not in before
                  and p.card.is_land]
        t["land_steps"] += 1
        t["land_steps_with_land"] += lands_in > 0
        if tower_in:
            t["tower_in_hand_at_step"] += 1
            if TOWER in played:
                t["tower_played"] += 1
                if not any(p.card.is_land for p in g.board
                           if id(p) in before):
                    t["tower_played_as_first_land"] += 1
            elif played:
                t["tower_passed_for_other"] += 1
                if not any(p.card.is_land for p in g.board
                           if id(p) in before):
                    t["tower_passed_as_first_land"] += 1
                t["other_was_" + ("C" if played[0] == "Karn's Bastion"
                                  else "coloured")] += 1
            else:
                t["tower_not_played_no_drop"] += 1

    def discard(g, pick=None, after=None):
        st = g.__dict__.setdefault("_ld", {"prev_land_disc": False})
        missed = g.land_drops - g.land_drops_used
        lands_hand = sum(c.is_land for c in g.hand)
        lib_lands = sum(c.is_land for c in g.library)
        t["your_turns"] += 1
        if missed > 0:
            t["missed_drops"] += missed
            t["missed_turns"] += 1
            if lands_hand:
                t["missed_with_land_in_hand"] += 1
                if not st.get("step_land"):
                    t["missed_land_drawn_after_land_step"] += 1
                    if st["prev_land_disc"]:
                        t["  ...and_a_land_discarded_last_cleanup"] += 1
            if st["prev_land_disc"]:
                t["missed_after_land_discarded"] += 1
            elif st.get("prev_hand_had_land") is False:
                t["missed_no_land_kept_or_drawn"] += 1
            if not lib_lands:
                t["missed_library_out_of_lands"] += 1
        tower_hand = any(c.name == TOWER for c in g.hand) and not g.has(TOWER)
        before = list(g.hand)
        n = real_disc(g, pick, after)
        gone = [c for c in before if not any(c is k for k in g.hand)]
        land_gone = sum(c.is_land for c in gone)
        st["prev_land_disc"] = land_gone > 0 and not any(
            c.is_land for c in g.hand)
        st["prev_hand_had_land"] = any(c.is_land for c in g.hand)
        if n:
            t["discard_turns"] += 1
            t["discarded"] += n
            if land_gone and not any(c.is_land for c in g.hand):
                t["cleanups_discarding_every_land"] += 1
            if tower_hand:
                t["discards_with_tower_in_hand"] += n
                t["discard_turns_tower_in_hand"] += 1
            if any(c.name == TOWER for c in gone):
                t["tower_discarded"] += 1
        return n
    EN._discard_to_hand_size, SA.SagaGame.land_step = discard, land_step
    wins = 0
    for s in range(lo, hi):
        r = SA.simulate(deck, cmd, dict(DEFAULT_CFG, turns=20,
                                        watch=frozenset(), **extra), s)
        wins += r["won"]
    t["games"] = hi - lo
    t["wins"] = wins
    return t


ARMS = [{}, {"saga_late_land": True}, {"cleanup_keep_lands": 1},
        {"tower_first": True},
        {"saga_late_land": True, "cleanup_keep_lands": 1, "tower_first": True}]


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 2000))
    b = np.linspace(5000, 5000 + n, 9).astype(int)
    lines = [f"The owner's Dathon list's land drops (§0z301), {n} games, seeds "
             f"5000..{5000 + n - 1}, T20; per game"]
    with Pool(4) as p:
        for extra in ARMS:
            parts = p.map(_job, [(lo, hi, extra)
                                 for lo, hi in zip(b[:-1], b[1:])])
            t = sum(parts, Counter())
            g = t["games"]
            lines += ["", f"cfg {extra or 'default'}: won {t['wins'] / g:.3f}"]
            lines += [f"  {k:38s} {t[k] / g:7.3f}" for k in sorted(t)
                      if k not in ("games", "wins")]
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

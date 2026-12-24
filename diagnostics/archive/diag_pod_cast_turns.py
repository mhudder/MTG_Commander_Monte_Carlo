#!/usr/bin/env python3
"""Whose turn the pod casts its spells on -- what March of the World Ooze
("if it's not their turn") can hear under `rendmaw_pod_casts` (queue item
56, §0z284).

    python -m diagnostics.diag_pod_cast_turns [N] [--out=PATH]

Plays rendmaw's staged list (`build_pending`), seeds 5000.., T20, with
`rendmaw_pod_casts` ON, and counts every `opponents.pod_cast` per game: by
kind (`POD_SPELL_KINDS`), and by whether it fell on its caster's OWN turn,
on another opponent's turn (a rival seat), or outside the seat round (your
turn, and the held answers at the round's close). The second column counts
only the casts made while March was on the battlefield, which are the ones
it hears.

Written because March's Elephants did not move when the switch went on: the
pod casts nearly everything on its own turn, so the off-turn events are the
counterspells the flat hook already gave it. Counting is a spy on
`engine.pod_cast_heard`, which the switch calls for every pod spell; the
spy changes nothing it reads.
"""
import sys
from collections import Counter
from multiprocessing import Pool


def _play(seeds):
    import edhmc.engine as EN
    import edhmc.rendmaw as RM
    import edhmc.opponents as OPP
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    every, heard = Counter(), Counter()
    real = RM.pod_cast_heard

    def spy(g, o, what):
        if RM.rendmaw_pod_casts_on(g):
            seat = g.pod_seat
            where = ("own" if OPP.on_own_turn(g, o) else
                     "rival" if seat is not None else "outside")
            every[(what, where)] += 1
            if g.has("March of the World Ooze"):
                heard[(what, where)] += 1
        return real(g, o, what)

    RM.pod_cast_heard = spy
    deck, cmd = build_pending("rendmaw")
    sim = DECKS["rendmaw"].sim
    cfg = dict(DEFAULT_CFG, turns=20, rendmaw_pod_casts=True)
    for s in seeds:
        sim(deck, cmd, dict(cfg), s)
    return every, heard


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    n = int(args[0]) if args else 3000
    out = next((a.split("=", 1)[1] for a in sys.argv[1:]
                if a.startswith("--out=")), None)
    chunks = [range(s, min(s + 250, 5000 + n)) for s in range(5000, 5000 + n, 250)]
    every, heard = Counter(), Counter()
    with Pool(4) as p:
        for e, h in p.imap_unordered(_play, chunks):
            every += e
            heard += h
    lines = [f"Pod casts by kind and whose turn, rendmaw staged list, "
             f"rendmaw_pod_casts ON, N={n}, seeds 5000.., T20 (per game)",
             f"{'kind':<8} {'where':<8} {'every':>8} {'March out':>10}"]
    for key in sorted(every):
        lines.append(f"{key[0]:<8} {key[1]:<8} {every[key] / n:>8.3f} "
                     f"{heard[key] / n:>10.4f}")
    off_every = sum(v for k, v in every.items() if k[1] != "own") / n
    off_heard = sum(v for k, v in heard.items() if k[1] != "own") / n
    lines.append(f"off the caster's turn: {off_every:.3f} a game; "
                 f"with March out: {off_heard:.4f}")
    text = "\n".join(lines)
    print(text)
    if out:
        open(out, "w").write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

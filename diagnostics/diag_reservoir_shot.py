#!/usr/bin/env python3
"""Does karlov's pilot fire Aetherflux Reservoir into its own death (§0z381)?

    python -m diagnostics.diag_reservoir_shot            # N=15,000, ~10 min
    python -m diagnostics.diag_reservoir_shot 500        # a quick look

"Pay 50 life: This artifact deals 50 damage to any target." The engine pays it
the moment you have 51 (`karlov.aetherflux_fire`), whoever is left. KEEP holds
the shot unless it kills the last opponent or leaves KEEP life.

The finalists of `python -m tools.swap_search karlov` on that run's confirm
seeds, played both ways: a swap that cuts the Reservoir is paid for whatever
the pilot throws away with it. KEEP=20 was picked on other seeds (2600000 on),
so its own row here is out of sample.

It patches the engine inside its workers and changes nothing in the repo. A
game where no shot was held is one game, not two; where one was, both are
played. The "as it is" columns must be the search's CONFIRM rows.
"""
import sys
from multiprocessing import Pool

import numpy as np

from edhmc import karlov, opponents, pending
from edhmc.experiment import DEFAULT_CFG
from tools import swap_search as S

DECK, KEEP = "karlov", 20
SWAPS = [S.Swap("Aetherflux Reservoir", "Selenia, the Cursed Heart"),
         S.Swap("Necropotence", "Guide of Souls"),
         S.Swap("Necropotence", "Dr. Beverly Crusher"),
         S.Swap("Aetherflux Reservoir", "Polluted Bonds")]
_FIRE = karlov.aetherflux_fire
_STATE = {}


def _held(g):
    """`aetherflux_fire`, but not into a position that loses the game."""
    if (_STATE["hold"] and g.has("Aetherflux Reservoir") and g.your_life >= 51
            and g.result is None and len(opponents.living(g)) > 1
            and g.your_life - 50 < KEEP):
        _STATE["held"] = True
        return
    _FIRE(g)


def _init():
    karlov.aetherflux_fire = _held
    deck, commander = pending.build_pending(DECK)
    adds = S.defined_cards(DECK)
    _STATE.update(commander=commander, lists=[deck] + [
        S.swapped(deck, adds, s) for s in SWAPS])


def _row(deck, seed, hold):
    _STATE.update(hold=hold, held=False)
    cfg = dict(DEFAULT_CFG, turns=20, watch=frozenset(), snapshot_rounds=(10,))
    try:
        out = S.DECKS[DECK].sim(deck, _STATE["commander"], cfg, seed)
    except Exception as err:
        raise RuntimeError(f"seed {seed}: {err!r}") from err
    return S.won(out), _STATE["held"]


def _seed(seed):
    """[as it is, held] for each list."""
    rows = []
    for deck in _STATE["lists"]:
        new, held = _row(deck, seed, True)
        rows.append([_row(deck, seed, False)[0] if held else new, new])
    return rows


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 15_000
    first = S.block("confirm")
    with Pool(initializer=_init) as pool:
        got = np.array(pool.map(_seed, range(first, first + n), 25))
    if len(got) != n:
        raise RuntimeError(f"{len(got)} of {n} seeds came back (§0z370)")
    print(f"karlov, N={n:,}, seeds {first}..{first + n - 1}. The Reservoir's "
          f"shot as it is, and held unless it wins or leaves {KEEP} life.")
    base = got[:, 0]
    for k, h in enumerate(S.HORIZONS):
        print(f"\nT{h}: the list wins {base[:, 0, k].mean():.4f} as it is, "
              f"{base[:, 1, k].mean():.4f} with the shot held: "
              f"{S.cell(base[:, 1, k] - base[:, 0, k])}")
        print(f"  {'':<50} {'as it is':<20} with the shot held, in both lists")
        for i, s in enumerate(SWAPS, 1):
            was, now = (got[:, i, j, k] - base[:, j, k] for j in (0, 1))
            print(f"  {str(s):<50} {S.cell(was):<20} {S.cell(now)}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Every pilot policy the pod's behaviour bears on, screened against its
default, and every game timed (item 62, S5 and S6).

    python -m diagnostics.run_policy_screen N SEED0 OUT.json [--decks=a,b]
           [--only=knob,knob] [--minutes=M] [--jobs=J]
    python -m diagnostics.run_policy_screen --report OUT.json [--z=2]

For each deck, N paired games (T20, the staged list) with every knob at its
default and with ONE at another value (`SHARED`, `OWN`). OUT.json is written
after each block of `CHUNK` seeds, and a rerun does only the blocks that are
missing, so it can be stopped at any time. `--minutes` stops it cleanly.

A game over `LIMIT` seconds is abandoned, printed with its seed and left out of
the comparison: a hang is a bug to find (§0z37), not a slow run.

IT IS A SCREEN. Of some 230 arms ten pass |z| 2 by luck, so nothing is
adopted from it: rerun the survivors with `--only` on seeds nobody chose with
(§0z170), and quote that number.
"""
import json
import os
import signal
import sys
import time
from multiprocessing import Pool

sys.path.insert(0, os.getcwd())

CHUNK, LIMIT = 100, 60
SHARED = {
    "hold_back": ["none"], "hold_back_pad": [5.0, 20.0],
    "your_chump_floor": [10, 20], "wipe_threshold": [1.0, 2.0],
    "wipe_gate_measure": ["power"], "counter_war_bar": [4.0, 8.0],
    "response_threat": [2.0, 6.0], "response_reserve": ["hold"],
    "commander_aim": ["focus"], "split_blockers": ["untapped"],
    "answer_permanents": ["all"], "shock_life_floor": [5, 25],
    "pilot_life_value": [0.05], "mdfc_land_floor": [4, 6],
    # Play styles (§0z391): the opening hand, ramp first, when land is enough.
    "mulligan_lands": [(3, 5), (2, 4), (3, 4)], "ramp_rank_bonus": [3.0],
    "free_mulligan_two_lands": [True],
    "want_land_target": [5, 9], "scry_land_bottom": [4, 7]}
# Only what the engine reads with today's list (a read count, 200 games).
OWN = {
    "rendmaw": {"altar_keep": [3, 9], "altar_death_step": ["two", "none"],
                "vault_hold": ["doubler"], "mite_policy": ["engines"],
                "doll_policy": ["attack"], "sac_outlets_timing": ["main"],
                "erebos_life_floor": [5, 20], "locthwain_life_floor": [8],
                "vault_min_treasures": [2, 8]},
    "lorehold": {"miracle_reserve": [1, 2], "land_floor": [6],
                 "lorehold_top_spin": ["value", "own"],
                 "gamble_min_hand": [1, 4], "capstone_min_library": [25],
                 "mother_use": ["attack"]},
    "karlov": {"necro_life_floor": [5, 20], "necro_floor_mode": ["clock"],
               "necro_hand_target": [9], "karlov_exile_keep": [2],
               "citadel_clock_pad": [0.5, 2.0], "vault_min_power": [5],
               "citadel_floor_mode": ["fixed"], "mother_use": ["attack"],
               "reclamation_life_floor": [5]},
    "tivit": {"havengul_at": ["upkeep"], "mother_use": ["attack"]},
    "shilgengar": {"shilgengar_ult_min_gain": [3], "shilgengar_ult_reserve":
                   [0, 6], "shilgengar_sac_policy": ["tokens"],
                   "locthwain_life_floor": [8], "bmc_floor": [10],
                   "bmc_forced": ["draw"],
                   "teferi_wipe_min": [1, 4], "vault_min_power": [5],
                   "mother_use": ["attack"]},
    "azusa": {"library_life_floor": [10, 30], "library_floor_mode": ["clock"],
              "moloid_mill_floor": [20], "mother_use": ["attack"],
              "greater_good_response_min": [2, 6], "tutor_floor": [5, 7, 8]},
    "house": {"deck_max_hand": [1, 4], "house_treasure_dice": [False],
              "jan_mode": ["constructs"], "jan_robots": [False],
              "facebreaker_keep": [2, 6], "bmc_floor": [10, 30], "x_cap": [4, 12]},
    "dathonlist": {"decking_reserve": [5, 15], "dathon_when": ["main2"],
                   "dathon_skip": ["none"], "counter_remove": ["rewind"],
                   "nesting_when": ["main2"], "channel_min_lands": [4, 7],
                   "discard_rule": ["legacy"], "mother_use": ["attack"]}}


class Slow(Exception):
    pass


def _bell(*_a):
    raise Slow


def arms(deck, only=()):
    for knobs in (SHARED, OWN.get(deck, {})):
        for k, values in knobs.items():
            if not only or k in only:
                for v in values:
                    yield k, v


def _job(args):
    deck, knob, value, lo, n = args
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    lst, cmd = build_pending(deck)
    cfg = dict(DEFAULT_CFG, turns=20, watch=frozenset())
    if knob:
        cfg[knob] = value
    signal.signal(signal.SIGALRM, _bell)
    out = []
    for s in range(lo, lo + n):
        signal.alarm(LIMIT)
        try:
            out.append(int(DECKS[deck].sim(lst, cmd, dict(cfg), s)["won"]
                           or 0))
        except Slow:
            out.append(None)
            print(f"SLOW {deck} {knob}={value} seed {s}", flush=True)
        except Exception as err:                 # a crash is a finding too
            out.append(None)
            print(f"CRASH {deck} {knob}={value} seed {s} {err!r}", flush=True)
        finally:
            signal.alarm(0)
    return deck, f"{knob}={value}" if knob else "", lo, out


def report(got, z_min=2.0):
    rows = []
    pooled = {}
    for deck in got:
        base = got[deck].get("", {})
        for arm, blocks in got[deck].items():
            d = [a - b for lo in blocks if arm and lo in base
                 for a, b in zip(blocks[lo], base[lo])
                 if a is not None and b is not None]
            if len(d) < 2:
                continue
            pooled.setdefault(arm, []).extend(d)
            rows.append((deck, arm) + _stat(d))
    pooled = {a: d for a, d in pooled.items()
              if sum(a in got[k] for k in got) > 1}
    rows += [("ALL", a) + _stat(d) for a, d in pooled.items()]
    print(f"{len(rows)} comparisons; |z| >= {z_min}:")
    for deck, arm, m, se, n in sorted(
            rows, key=lambda r: -abs(r[2] / r[3] if r[3] else 0)):
        z = m / se if se else 0.0
        if abs(z) >= z_min:
            print(f"  {deck:<11} {arm:<34} {m:+.4f} se {se:.4f} z {z:+.1f} "
                  f"N={n}")
    live = {a for _d, a, _m, se, _n in rows if se}
    dead = sorted({a for _d, a, _m, _se, _n in rows} - live)
    print("moved no result in any deck:", ", ".join(dead) or "none")
    return rows


def _stat(d):
    m = sum(d) / len(d)
    return m, (sum((x - m) ** 2 for x in d)) ** .5 / len(d), len(d)


def main(argv):
    opt = {a.split("=")[0]: a.split("=", 1)[-1] for a in argv
           if a.startswith("--")}
    args = [a for a in argv if not a.startswith("--")]
    if "--report" in opt:
        with open(args[0]) as f:
            report(json.load(f), float(opt.get("--z", 2)))
        return 0
    from edhmc.registry import ACTIVE
    n, seed0, path = int(args[0]), int(args[1]), args[2]
    decks = (opt["--decks"].split(",") if "--decks" in opt
             else [*ACTIVE, "house"])
    only = tuple(opt.get("--only", "").split(",")) if "--only" in opt else ()
    got = {}
    if os.path.exists(path):
        with open(path) as f:
            got = json.load(f)
    jobs = [(d, k, v, lo, min(CHUNK, seed0 + n - lo))
            for lo in range(seed0, seed0 + n, CHUNK) for d in decks
            for k, v in [("", None), *arms(d, only)]
            if str(lo) not in got.get(d, {}).get(
                f"{k}={v}" if k else "", {})]
    end = time.time() + 60 * float(opt.get("--minutes", 1e6))
    print(f"{len(jobs)} blocks to play", flush=True)
    with Pool(int(opt.get("--jobs", os.cpu_count()))) as pool:
        for k, (deck, arm, lo, out) in enumerate(
                pool.imap_unordered(_job, jobs), 1):
            got.setdefault(deck, {}).setdefault(arm, {})[str(lo)] = out
            if k % 40 == 0 or k == len(jobs) or time.time() > end:
                with open(path + ".part", "w") as f:
                    json.dump(got, f)
                os.replace(path + ".part", path)
            if time.time() > end:
                print(f"stopped at {k} of {len(jobs)}; rerun to go on")
                pool.terminate()
                return 0
    report(got)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""Timesifter in lorehold: the real swaps (§0z364).

    python -m diagnostics.run_lorehold_timesifter "Pinnacle Monk" --n 15000
    ... "Cut A" "Cut B" --n 3000 --seed0 130000 [--set KNOB=VALUE] [--was BACK=OUT]

Paired on common seeds against the staged list (`build_pending`), at T10 and T20
(ROUNDS: a round Timesifter fills with extra turns is still one),
with what Timesifter did in the games it triggered in. `--was` puts a card of the
catalogue or an older list back in place of another, in BOTH legs. A cut written
NEW=OUT is a control: that card in the slot, not Timesifter (§0e).
"""
import argparse
import dataclasses
import json
from multiprocessing import Pool

from edhmc.decks.lorehold_v17 import TIMESIFTER
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS

KEYS = ("timesifter_triggers", "timesifter_yours", "timesifter_theirs",
        "timesifter_bids", "timesifter_spins", "timesifter_capped",
        "test_card_answered", "miracles_cast")
ARMS, CMD, CFG = {}, None, {}


def legs(cuts, was, threat, priority):
    global CMD
    from edhmc.decks import lorehold_v17
    from edhmc.decks.lorehold_v17 import build as committed
    base, CMD = build_pending("lorehold")
    every = {c.name: c for c in vars(lorehold_v17).values()
             if hasattr(c, "cost")}
    every |= {c.name: c for c in committed()[0]}
    for pair in was:
        back, out = pair.split("=")
        base = [every[back] if c.name == out else c for c in base]
    card = dataclasses.replace(TIMESIFTER, threat=threat, priority=priority)
    ARMS["base"] = base
    for cut in cuts:
        if "=" in cut:                       # a control: another card there
            new, out = cut.split("=")
            ARMS[cut] = [every[new] if c.name == out else c for c in base]
            continue
        assert any(c.name == cut for c in base), cut
        ARMS[cut] = [card if c.name == cut else c for c in base]


def one(s):
    out = {}
    for name, deck in ARMS.items():
        r = DECKS["lorehold"].sim(list(deck), CMD, dict(CFG), s)
        out[name] = (r["at_rounds"][10]["result"] == "win",
                     r["result"] == "win",
                     *(r.get(k, 0) or 0 for k in KEYS))
    return out


def mean_se(xs):
    n = len(xs)
    m = sum(xs) / n
    return m, 1.96 * (sum((x - m) ** 2 for x in xs) / n / n) ** .5


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cuts", nargs="+")
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--seed0", type=int, default=130000)
    ap.add_argument("--threat", type=float, default=TIMESIFTER.threat)
    ap.add_argument("--priority", type=float, default=TIMESIFTER.priority)
    ap.add_argument("--set", action="append", default=[])
    ap.add_argument("--was", action="append", default=[])
    ap.add_argument("-j", type=int, default=4)
    a = ap.parse_args()
    CFG.update(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
               watch=frozenset({TIMESIFTER.name}))
    CFG.update({k: json.loads(v) for k, v in (s.split("=") for s in a.set)})
    legs(a.cuts, a.was, a.threat, a.priority)
    with Pool(a.j) as pool:
        rows = pool.map(one, range(a.seed0, a.seed0 + a.n), 50)
    print(f"lorehold, N={a.n} paired, seeds {a.seed0}.., threat {a.threat}, "
          f"priority {a.priority} {a.set or ''} {a.was or ''}")
    b = [r["base"] for r in rows]
    print(f"  the list as staged wins {mean_se([x[1] for x in b])[0]:.4f} at T20")
    for cut in a.cuts:
        d = [r[cut] for r in rows]
        t10 = mean_se([y[0] - x[0] for x, y in zip(b, d)])
        t20 = mean_se([y[1] - x[1] for x, y in zip(b, d)])
        on = [(x, y) for x, y in zip(b, d) if y[2]]
        m = max(1, len(on))
        name = (cut + " +Timesifter" if "=" not in cut else
                "{1} +{0}".format(*cut.split("=")))
        print(f"  -{name}: T10 {t10[0]:+.4f} +-{t10[1]:.4f}  "
              f"T20 {t20[0]:+.4f} +-{t20[1]:.4f}")
        print(f"      triggered in {len(on) / a.n:.3f} of games; there: won "
              f"{sum(x[1] for x, _y in on) / m:.3f} -> "
              f"{sum(y[1] for _x, y in on) / m:.3f}; " + ", ".join(
                  f"{k} {sum(y[2 + i] for _x, y in on) / m:.2f}"
                  for i, k in enumerate(KEYS)))


if __name__ == "__main__":
    main()

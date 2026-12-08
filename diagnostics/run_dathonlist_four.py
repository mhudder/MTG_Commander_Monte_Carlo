#!/usr/bin/env python3
"""Four candidates for the owner's Dathon list, ranked in one slot (§0z304).

    python -m diagnostics.run_dathonlist_four [--n=15000] [--seed0=5000]
                                              [--slot=CARD] [--split]
                                              [--cards="A;B;C"] [--out=PATH]

`--cards` runs only those candidates (from `FOUR_CANDIDATES`) in the slot,
with the list and the blank, and no Nesting Grounds arms (§0z310).

The owner, 2026-12-05: "can you look up Cloud Key (choosing enchantment),
nesting ground (moving counters from cheap sagas onto more expensive
sagas), thought vessel, and elixir of immortality (to prevent decking) and
rank them". A ranking is a head-to-head (§0e): every card in the SAME slot
of the list as committed (§0z302, §0z303's rules), on the same seeds, so
any two arms' difference is paired. The slot is Sylvan Library's (the
owner: "the library is not a good fit in the deck"), with the list's own
card and the table's blank (median priority, `ablation.blank_like`) as
arms, so each candidate reads as a swap AND as a card over a blank (§0z36).
Nesting Grounds is a land, so in a spell's slot it is also a 38th land;
its second arm puts it in Karn's Bastion's slot, a colourless utility land
for another. T20, with T10 read off the same games.

`--split` asks where each card's number comes from (§0z66: a significant
row is not evidence the engine sees the card): each card in the slot
against ITSELF with the clause the owner named switched off, on the same
seeds -- Elixir never activated (`elixir_library` 0, `elixir_life` 0),
Nesting Grounds a {C} land (`nesting_when` "off"), Thought Vessel without
"no maximum hand size" (out of `NO_MAX_HAND_SIZE` in the worker), Cloud Key
naming a type the list never casts (`cloud_key_type` "Instant").
"""
import sys
from multiprocessing import Pool

import numpy as np

CHUNKS = 16


def _arms(slot, cards=None):
    if cards:                                   # --cards: these, in the slot
        return ([("(the list)", None, None), ("(blank)", slot, "(blank)")]
                + [(c, slot, c) for c in cards])
    return [("(the list)", None, None), ("(blank)", slot, "(blank)"),
            ("Cloud Key", slot, "Cloud Key"),
            ("Nesting Grounds", slot, "Nesting Grounds"),
            ("Thought Vessel", slot, "Thought Vessel"),
            ("Elixir of Immortality", slot, "Elixir of Immortality"),
            ("Nesting Grounds for Karn's Bastion", "Karn's Bastion",
             "Nesting Grounds")]


SPLIT = [
    ("Elixir of Immortality", {}, False),
    ("Elixir of Immortality", {"elixir_library": 0, "elixir_life": 0}, False),
    ("Nesting Grounds", {}, False),
    ("Nesting Grounds", {"nesting_when": "off"}, False),
    ("Thought Vessel", {}, False),
    ("Thought Vessel", {}, True),
    ("Cloud Key", {}, False),
    ("Cloud Key", {"cloud_key_type": "Instant"}, False),
]


def _split_label(add, cfg, no_vessel):
    off = (" (clause off)" if cfg or no_vessel else "")
    return add + off


def _job(args):
    label, slot, add, lo, hi = args[:5]
    extra, no_vessel = (args[5], args[6]) if len(args) > 5 else ({}, False)
    if no_vessel:
        import edhmc.engine as EN
        EN.NO_MAX_HAND_SIZE.discard("Thought Vessel")
    from edhmc.decks import dathonlist_v1 as DL
    from edhmc.experiment import DEFAULT_CFG, repl_priority
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    from tools.ablation import blank_like
    deck, cmd = build_pending("dathonlist")
    deck = DL.before_pair(list(deck))   # the list up to §0z311 (§0z312)
    if slot is not None:
        i = next(i for i, c in enumerate(deck) if c.name == slot)
        deck[i] = (blank_like(deck[i], repl_priority(deck)) if add == "(blank)"
                   else next(c for c in DL.FOUR_CANDIDATES if c.name == add))
    sim = DECKS["dathonlist"].sim
    out = np.zeros((hi - lo, 2))
    for k, s in enumerate(range(lo, hi)):
        r = sim(deck, cmd, dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
                                watch=frozenset(), **extra), s)
        out[k] = (float(r["at_rounds"][10]["won"]), float(r["won"]))
    return label, lo, out


def _diff(a, b, n):
    bits = []
    for j, h in ((0, "T10"), (1, "T20")):
        d = a[:, j] - b[:, j]
        hw = 1.96 * d.std(ddof=1) / np.sqrt(n)
        star = "*" if hw > 0 and abs(d.mean()) > hw else " "
        bits.append(f"{h} {d.mean():+.4f} +-{hw:.4f}{star}")
    return "   ".join(bits)


def _split(slot, n, seed0, bounds, opts):
    jobs = [(_split_label(add, cfg, nv), slot, add, int(lo), int(hi), cfg, nv)
            for add, cfg, nv in SPLIT
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4, maxtasksperchild=1) as pool:   # the Vessel patch per worker
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    lines = [f"Where each candidate's number comes from (§0z304, §0z66): the "
             f"card in {slot}'s slot minus the same card with the owner's "
             f"clause off, paired, N={n}, seeds {seed0}..{seed0 + n - 1}"]
    for add, cfg, nv in SPLIT[::2]:
        on, off = add, _split_label(add, {"x": 1}, False)
        lines.append(f"   {add:24s} {_diff(cols[on], cols[off], n)}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    n = int(opts.get("--n", 15000))
    seed0 = int(opts.get("--seed0", 5000))
    slot = opts.get("--slot", "Sylvan Library")
    cards = [c for c in opts.get("--cards", "").split(";") if c]
    arms = _arms(slot, cards)
    bounds = np.linspace(seed0, seed0 + n, CHUNKS + 1).astype(int)
    if "--split" in sys.argv:
        return _split(slot, n, seed0, bounds, opts)
    jobs = [(label, s, add, int(lo), int(hi)) for label, s, add in arms
            for lo, hi in zip(bounds[:-1], bounds[1:])]
    parts = {}
    with Pool(4) as pool:
        for label, lo, rows in pool.imap_unordered(_job, jobs):
            parts.setdefault(label, []).append((lo, rows))
    cols = {k: np.concatenate([r for _lo, r in sorted(v, key=lambda x: x[0])])
            for k, v in parts.items()}
    base, blank = cols["(the list)"], cols["(blank)"]
    four = ([a for a, _s, _c in arms[2:]] if cards
            else [a for a, _s, _c in arms[2:6]])
    lines = [f"Candidates for the owner's Dathon list (§0z304), each in "
             f"{slot}'s slot, paired, N={n}, seeds {seed0}..{seed0 + n - 1}, "
             f"T10 off the same games (* = outside its 95% bar)",
             f"   the list: won T10 {base[:, 0].mean():.4f}, "
             f"T20 {base[:, 1].mean():.4f}", "",
             f"the swap (-{slot} +card), minus the list:"]
    for label, _s, _c in arms[1:]:
        lines.append(f"   {label:36s} {_diff(cols[label], base, n)}")
    lines += ["", "the card over the blank in the slot:"]
    for label in four:
        lines.append(f"   {label:36s} {_diff(cols[label], blank, n)}")
    lines += ["", "card against card, row minus column, the same seeds:"]
    for i, a in enumerate(four):
        for b in four[i + 1:]:
            lines.append(f"   {a} vs {b}: {_diff(cols[a], cols[b], n)}")
    text = "\n".join(lines)
    print(text)
    if opts.get("--out"):
        with open(opts["--out"], "w", encoding="utf-8") as fh:
            fh.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

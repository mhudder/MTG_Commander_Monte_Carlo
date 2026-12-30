#!/usr/bin/env python3
"""The card screen's eighteen leaders as real swaps, each against a named cut,
and a package a deck (§0z388; the owner, 2026-12-26).

    python -m diagnostics.run_screen_leaders 15000 OUTDIR [--decks=a,b]
    python -m diagnostics.run_screen_leaders --report OUTDIR [--out=PATH]
    ... --final      the sixteen the owner took (§0z390), on fresh seeds: each
                     deck's package, and the package with one swap undone

The cuts are in no list since those sixteen were committed: run it again from
the commit before (d0e60fb).

BASE is `build_pending(deck)`; an ARM is that list with each card in its cut's
exact position. Every single-card arm of a deck uses the SAME cut, so arm minus
arm is the head-to-head for one slot (§0e). Seeds 400000.., fresh: the screen
that picked these cards (§0z387) played others, so its pick does not grade
itself (§0z170). T20, with T10 read off the same game.

A chunk is saved as it finishes and skipped if it is there, so a run cut short
resumes; OUTDIR is one engine's. Every job has a timeout (§0z37).
"""
import json
import os
import sys
from multiprocessing import Pool

import numpy as np

# deck -> {arm: ([cuts], [adds], cfg)}. "base" is added to each. The cuts are
# the owner's (2026-12-26: "All the rest are good"; Abundance stays) and, for a
# package's further slots, the table's weakest rows.
DESTINY, INVENTION, LINVALA = ("Angel of Destiny", "Angel of Invention",
                               "Linvala, the Preserver")
BOUNTY, LUMRA = "Primeval Bounty", "Lumra, Bellow of the Woods"
SEASON, CHOCOBO = "Doubling Season", "Summon: Fat Chocobo"
TIDE, FLUX = "The Hunger Tide Rises", "Flux Channeler"
ALELA, TEYSA, INVESTIGATOR = ("Alela, Artful Provocateur",
                              "Teysa, Opulent Oligarch",
                              "Ethereal Investigator")
CALAMITY, IMPULSIVITY, DEVOTION = ("Dance with Calamity", "Impulsivity",
                                   "Increasing Devotion")
ARCHER, LIEGE = "Poison-Tip Archer", "Creakwood Liege"
ADELINE = "Adeline, Resplendent Cathar"


def singles(cut, *cards):
    return {c: ([cut], [c], {}) for c in cards}


ARMS = {
    "shilgengar": {
        **singles("Dark Prophecy", DESTINY, INVENTION, LINVALA),
        "all three": (["Dark Prophecy", "Cartel Aristocrat", "Bloodghast"],
                      [DESTINY, INVENTION, LINVALA], {}),
        "Destiny, destiny_aim off": (["Dark Prophecy"], [DESTINY],
                                     {"destiny_aim": False}),
        "Invention, two counters": (["Dark Prophecy"], [INVENTION],
                                    {"invention_servos": False})},
    "azusa": {
        **singles("Storm Cauldron", BOUNTY, LUMRA),
        "both": (["Storm Cauldron", "Seer's Sundial"], [BOUNTY, LUMRA], {})},
    "dathonlist": {
        **singles("Enchantress's Presence", SEASON, CHOCOBO, TIDE, FLUX),
        "all four": (["Enchantress's Presence", "Rydia, Summoner of Mist",
                      "Pia, Aether Ascetic", "Eidolon of Blossoms"],
                     [SEASON, CHOCOBO, FLUX, TIDE], {})},
    "tivit": {
        **singles("Lightning Greaves", ALELA, TEYSA, INVESTIGATOR),
        "all three": (["Lightning Greaves", "Split Decision",
                       "Disciple of the Vault"],
                      [ALELA, TEYSA, INVESTIGATOR], {})},
    "lorehold": {
        **singles("Artist's Talent", CALAMITY, IMPULSIVITY, DEVOTION),
        "all three": (["Artist's Talent", "Mother of Runes",
                       "Dragon's Rage Channeler"],
                      [CALAMITY, IMPULSIVITY, DEVOTION], {})},
    "rendmaw": {
        **singles("Erebos, Bleak-Hearted", ARCHER, LIEGE),
        "both": (["Erebos, Bleak-Hearted", "Dryad of the Ilysian Grove"],
                 [ARCHER, LIEGE], {})},
    "house": singles("Wyll, Blade of Frontiers", ADELINE),
}
# Each card's own counters: a swap whose counter never moves is an engine
# blank, not a result.
OWN = ("destiny_gains", "destiny_kills", "invention_servos", "linvala_gains",
       "linvala_angels", "bounty_beasts", "bounty_counters", "bounty_life",
       "lumra_milled", "lumra_lands", "season_tokens", "season_counters",
       "cast_proliferates", "alela_faeries", "teysa_clues", "teysa_spirits",
       "investigator_clues", "investigator_spirits", "calamity_exiled",
       "calamity_casts", "calamity_busts", "impulsivity_casts",
       "devotion_humans", "archer_drains", "archer_pod_drains", "liege_worms",
       "adeline_humans")
COLS = ("won10", "won", "damage", "cast_test_card") + OWN
CHUNK, SEED0, TIMEOUT = 625, 400000, 1800
FINAL = {
    "shilgengar": {"Dark Prophecy": DESTINY, "Cartel Aristocrat": INVENTION,
                   "Bloodghast": LINVALA},
    "dathonlist": {"Enchantress's Presence": CHOCOBO,
                   "Rydia, Summoner of Mist": FLUX, "Pia, Aether Ascetic": TIDE},
    "lorehold": {"Artist's Talent": CALAMITY, "Mother of Runes": IMPULSIVITY,
                 "Dragon's Rage Channeler": DEVOTION},
    "tivit": {"Lightning Greaves": INVESTIGATOR, "Split Decision": TEYSA,
              "Disciple of the Vault": ALELA},
    "rendmaw": {"Erebos, Bleak-Hearted": LIEGE,
                "Dryad of the Ilysian Grove": ARCHER},
    "azusa": {"Storm Cauldron": BOUNTY},
    "house": {"Wyll, Blade of Frontiers": ADELINE},
}


def final_arms(swaps):
    out = {"package": (list(swaps), list(swaps.values()), {})}
    for cut in swaps if len(swaps) > 1 else ():
        rest = {c: a for c, a in swaps.items() if c != cut}
        out[f"undo {swaps[cut]}"] = (list(rest), list(rest.values()), {})
    return out


if "--final" in sys.argv:
    sys.argv.remove("--final")
    ARMS, SEED0 = {d: final_arms(s) for d, s in FINAL.items()}, 700000


def arms(deck):
    return {"base": ([], [], {}), **ARMS[deck]}


def path_of(outdir, deck, arm, lo):
    slug = "".join(c if c.isalnum() else "-" for c in arm)
    return os.path.join(outdir, f"{deck}_{slug}_{lo}.npy")


def job(task):
    outdir, deck, arm, lo, hi = task
    path = path_of(outdir, deck, arm, lo)
    if os.path.exists(path):
        return
    from edhmc.experiment import DEFAULT_CFG, _swap_many
    from edhmc.ledger import catalogs
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    cuts, adds, extra = arms(deck)[arm]
    cards, cmd = build_pending(deck)
    catalog = catalogs()[deck][1]
    if cuts:
        cards = _swap_many(cards, list(cuts), [catalog[a] for a in adds])
    cfg = dict(DEFAULT_CFG, turns=20, snapshot_rounds=(10,),
               watch=frozenset(adds), **extra)
    rows = []
    for s in range(lo, hi):
        r = DECKS[deck].sim(list(cards), cmd, cfg, s)
        rows.append([float(r["at_rounds"][10]["won"])]
                    + [float(r.get(k, 0)) for k in COLS[1:]])
    np.save(path + ".tmp.npy", np.array(rows))
    os.replace(path + ".tmp.npy", path)


def load(outdir, deck, arm):
    out, lo = [], SEED0
    while os.path.exists(path_of(outdir, deck, arm, lo)):
        out.append(np.load(path_of(outdir, deck, arm, lo)))
        lo += CHUNK
    return np.concatenate(out) if out else None


def cell(d):
    half = 1.96 * d.std(ddof=1) / np.sqrt(len(d))
    return f"{d.mean():+.4f} +-{half:.4f}{'*' if abs(d.mean()) > half else ' '}"


def report(outdir):
    col = {k: i for i, k in enumerate(COLS)}
    out = [f"The card screen's leaders as real swaps. Seeds {SEED0}.., paired, "
           "base = build_pending, T20 with T10 read off it.",
           f"Python {sys.version.split()[0]}. * = the 95% CI excludes zero."]
    for deck in ARMS:
        x = {a: load(outdir, deck, a) for a in arms(deck)}
        if any(v is None for v in x.values()):
            continue
        n = {len(v) for v in x.values()}
        assert len(n) == 1, f"{deck}: arms of different lengths: {n}"
        b = x["base"]

        def line(label, a, c):
            d = x[a] - x[c]
            return (f"  {label:<42} T10 {cell(d[:, 0])}  T20 {cell(d[:, 1])}  "
                    f"dmg {cell(d[:, 2])}")
        out += ["", f"== {deck}  N={n.pop():,}  base win rate T10 "
                f"{b[:, 0].mean():.4f}, T20 {b[:, 1].mean():.4f}"]
        one = [a for a, (c, _d, e) in ARMS[deck].items()
               if len(c) == 1 and not e]
        for a, (cuts, adds, _e) in ARMS[deck].items():
            out.append(line(a, a, "base") if not a.startswith("undo ") else
                       line("  the swap for " + a[5:], "package", a))
            out.append(f"      -{' -'.join(cuts)}")
        if len(one) > 1 and SEED0 == 400000:
            out.append("  head to head, one slot (positive: the first)")
            out += [line(f"{a.split(',')[0]} - {c.split(',')[0]}", a, c)
                    for i, a in enumerate(one) for c in one[i + 1:]]
        for a in ARMS[deck]:
            own = "  ".join(f"{k} {x[a][:, col[k]].mean():.3f}" for k in OWN
                            if x[a][:, col[k]].any())
            out.append(f"  {a:<26} cast in {x[a][:, 3].mean():.3f}  {own}")
    return "\n".join(out) + "\n"


def main():
    if sys.argv[1] == "--report":
        text = report(sys.argv[2])
        print(text, end="")
        for a in sys.argv[3:]:
            if a.startswith("--out="):
                open(a[6:], "w", encoding="utf-8").write(text)
        return
    n, outdir = int(sys.argv[1]), sys.argv[2]
    decks = next((a[8:].split(",") for a in sys.argv[3:]
                  if a.startswith("--decks=")), list(ARMS))
    os.makedirs(outdir, exist_ok=True)
    json.dump({"python": sys.version.split()[0], "n": n},
              open(os.path.join(outdir, "run.json"), "w"))
    tasks = [(outdir, d, a, lo, min(lo + CHUNK, SEED0 + n))
             for lo in range(SEED0, SEED0 + n, CHUNK)
             for d in decks for a in arms(d)]
    with Pool(4) as p:
        jobs = [(t, p.apply_async(job, (t,))) for t in tasks]
        lost = 0
        for t, j in jobs:
            try:
                j.get(timeout=TIMEOUT)
            except Exception as e:                # said, counted, not hidden
                lost += 1
                print(f"LOST {t[1:]}: {type(e).__name__} {e}", flush=True)
    if lost:
        sys.exit(f"{lost} chunk(s) lost; fix and run again to fill them")
    print(report(outdir), end="")


if __name__ == "__main__":
    main()

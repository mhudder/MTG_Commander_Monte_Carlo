#!/usr/bin/env python3
"""Every Dathon deck on EDHREC, card by card, against the owner's list (§0z319).

    python -m diagnostics.run_edhrec_dathon_decks [--fetch] [--out=PATH]
                                                  [--sleep=0.5]

§0z289's pass read Dathon's COMMANDER PAGE, which lists only its top ~50
cards per type, beside seven other Saga commanders. This one reads Dathon's
own decks: EDHREC's deck table for the commander
(`json.edhrec.com/pages/decks/dathon-his-heart-open.json`, one row per deck
with its price, bracket and tags) and every deck's full list
(`edhrec.com/api/deckpreview/<urlhash>`). So a card's inclusion is counted
over every Dathon deck, not read off a top-50 list, and no other
commander's players are in it. The commander page and its theme and budget
pages are read too, for EDHREC's synergy score and the subsets it names.

`--fetch` downloads them, politely (one request per `--sleep` seconds,
resumable: decks already in the snapshot are not fetched again), and writes
a compact SNAPSHOT, `results/edhrec_dathon_decks.json`; without it the
script reads the snapshot, so the report reproduces offline and does not
move when EDHREC does.

WHAT THIS IS NOT. Inclusion is what people play, not what wins: EDHREC has
no win rates. A deck's list is whatever its owner last saved on the site
that EDHREC crawled (Moxfield, Archidekt), so a deck half-built or a
maybeboard counted as main is in the pool as it is. Nothing simulated reads
EDHREC; a card found here is a CANDIDATE for the add-card skill, no more.
"""
import json
import os
import sys
import time
import urllib.request

SNAPSHOT = "results/edhrec_dathon_decks.json"
SLUG = "dathon-his-heart-open"
SUBPAGES = ("", "/enchantress", "/sagas", "/burn", "/budget", "/expensive")
HELD = {"Mana Drain", "Fierce Guardianship", "The One Ring", "Jeska's Will"}
BASICS = {"Forest", "Island", "Mountain", "Plains", "Swamp", "Wastes",
          "Snow-Covered Forest", "Snow-Covered Island",
          "Snow-Covered Mountain"}
UA = {"User-Agent": "EDHMC/1.0", "Accept": "application/json"}


def _get(url):
    req = urllib.request.Request(url, headers=UA)
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:                               # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(2 ** attempt)


def _page(path):
    """A commander page's cardviews: name -> (num_decks, potential, synergy)."""
    d = _get(f"https://json.edhrec.com/pages/commanders/{path}.json")
    cards = {}
    for cl in d["container"]["json_dict"]["cardlists"]:
        for cv in cl["cardviews"]:
            if "potential_decks" in cv:
                cards[cv["name"]] = [cv["num_decks"], cv["potential_decks"],
                                     round(cv.get("synergy", 0.0), 4)]
    return cards


def _save(snap):
    tmp = SNAPSHOT + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, separators=(",", ":"), sort_keys=True)
    os.replace(tmp, SNAPSHOT)


def fetch(sleep):
    snap = (json.load(open(SNAPSHOT)) if os.path.exists(SNAPSHOT)
            else {"names": [], "decks": {}})
    snap["fetched"] = time.strftime("%Y-%m-%d")
    snap["pages"] = {}
    for sub in SUBPAGES:
        snap["pages"][sub or "/"] = _page(SLUG + sub)
        time.sleep(sleep)
    table = _get(f"https://json.edhrec.com/pages/decks/{SLUG}.json")["table"]
    snap["table_size"] = len(table)
    index = {n: i for i, n in enumerate(snap["names"])}
    todo = [r for r in table if r["urlhash"] not in snap["decks"]]
    print(f"{len(table)} decks in EDHREC's table; {len(todo)} to fetch",
          flush=True)
    for k, row in enumerate(todo):
        h = row["urlhash"]
        try:
            d = _get(f"https://edhrec.com/api/deckpreview/{h}")
        except Exception as e:                          # noqa: BLE001
            print(f"  {h}: {e}", flush=True)
            continue
        cards = []
        for group in d["deck"]["cards"].values():
            for name, qty in group:
                if name not in index:
                    index[name] = len(snap["names"])
                    snap["names"].append(name)
                cards.append([index[name], qty])
        snap["decks"][h] = {"date": row.get("savedate"),
                            "price": row.get("price"),
                            "bracket": row.get("bracket"),
                            "tags": row.get("tags") or [],
                            "cards": cards}
        if k % 50 == 49:
            _save(snap)
            print(f"  {k + 1}/{len(todo)}", flush=True)
        time.sleep(sleep)
    _save(snap)
    return snap


def _decks(snap):
    """Each deck as {name: qty} with its metadata; a deck with no Dathon
    in it, or under 90 cards, is dropped (a stub or a half-built list)."""
    names = snap["names"]
    out = {}
    for h, d in snap["decks"].items():
        cards = {}
        for i, q in d["cards"]:
            cards[names[i]] = cards.get(names[i], 0) + q
        if sum(cards.values()) < 90:
            continue
        out[h] = dict(d, cards=cards)
    return out


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if "=" in a}
    snap = (fetch(float(opts.get("--sleep", 0.5))) if "--fetch" in sys.argv
            else json.load(open(SNAPSHOT)))
    out_path = opts.get("--out", "results/dathon_edhrec_decks.md")
    from edhmc.pending import build_pending
    deck, cmd = build_pending("dathonlist")
    ours = {c.name for c in deck} | {cmd.name}
    decks = _decks(snap)
    n_all = len(decks)

    # The subsets. BRACKET 3-5: the decks whose owner declared bracket 3 or
    # higher (most declare none; a price cut was tried and rejected: the top
    # sixth by price is the decks holding original dual lands, not the
    # decks built to win). NEAREST: the quarter of decks sharing the most
    # nonland cards with the owner's list -- the players building what the
    # owner builds.
    tuned = {h for h, d in decks.items() if (d["bracket"] or 0) >= 3}
    ours_spells = {n for n in ours
                   if not any(c.name == n and c.is_land for c in deck)}
    overlap = {h: len(ours_spells & set(d["cards"])) for h, d in decks.items()}
    cut = sorted(overlap.values())[int(n_all * 3 / 4)] if n_all else 0
    near = {h for h, v in overlap.items() if v >= cut}
    sagas_heavy = {h for h, d in decks.items() if "Sagas" in d["tags"]}

    def inc(name, pool):
        return (sum(1 for h in pool if name in decks[h]["cards"]) / len(pool)
                if pool else 0.0)

    every = set(decks)
    pool = {n for d in decks.values() for n in d["cards"]} - BASICS
    page = snap["pages"]["/"]
    rows = {n: {"all": inc(n, every), "tuned": inc(n, tuned),
                "near": inc(n, near), "sagas": inc(n, sagas_heavy),
                "syn": (page.get(n) or [None, None, None])[2]}
            for n in pool}

    def pct(x):
        return f"{100 * x:.0f}%"

    def syn(n):
        s = rows[n]["syn"]
        return "--" if s is None else f"{100 * s:+.0f}%"

    head = ("| card | all | bracket 3-5 | nearest | Sagas-tagged | synergy |\n"
            "|---|---|---|---|---|---|")

    def line(n):
        r = rows[n]
        return (f"| {n} | {pct(r['all'])} | {pct(r['tuned'])} | "
                f"{pct(r['near'])} | {pct(r['sagas'])} | {syn(n)} |")

    L = ["# Dathon: every EDHREC deck against the owner's list (§0z319)", "",
         f"EDHREC snapshot {snap['fetched']} (`{SNAPSHOT}`; "
         f"`python -m diagnostics.run_edhrec_dathon_decks`). "
         f"{n_all:,} Dathon decks read in full, of {snap['table_size']:,} in "
         f"EDHREC's table (stubs under 90 cards dropped). **Popularity, not "
         f"win rate.**", "",
         f"Columns are the share of decks in each pool that run the card: "
         f"**all** {n_all:,}; **bracket 3-5** {len(tuned):,} (declared by "
         f"the deck's owner; most declare none, so a small pool); **nearest** {len(near):,} "
         f"(the quarter sharing the most nonland cards with the owner's list, "
         f"{cut}+ of {len(ours_spells)}); **Sagas-tagged** "
         f"{len(sagas_heavy):,}. **synergy** is EDHREC's (inclusion here "
         f"minus in every deck that could run it), from the commander page, "
         f"`--` where the page does not list the card.", ""]

    miss = sorted(pool - ours - HELD,
                  key=lambda n: (rows[n]["near"] + rows[n]["all"]),
                  reverse=True)
    L += ["## Not in the owner's list", "",
          "Ranked by nearest + all. Top 80.", "", head]
    L += [line(n) for n in miss[:80]]
    L += ["", "## The owner's list, least played first", "", head]
    L += [line(n) for n in sorted(ours - BASICS - {cmd.name},
                                  key=lambda n: (rows.get(n, {}).get("all", 0),
                                                 n))
          if n in rows]
    absent = sorted(ours - BASICS - {cmd.name} - set(rows))
    if absent:
        L += ["", "In no deck read: " + ", ".join(absent) + "."]
    held = [n for n in sorted(HELD) if n in rows]
    if held:
        L += ["", "## Held for cost (the owner's rule)", "", head]
        L += [line(n) for n in held]
    text = "\n".join(L) + "\n"
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

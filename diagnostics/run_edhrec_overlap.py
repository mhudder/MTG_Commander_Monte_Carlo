#!/usr/bin/env python3
"""EDHREC inclusion for the owner's Dathon list, against other Saga decks (§0z289).

    python -m diagnostics.run_edhrec_overlap [--fetch] [--list=PATH]
                                             [--out=PATH]

Queue item 57's EDHREC pass. For each source -- Dathon's commander page, seven
other Saga commanders' pages and EDHREC's Sagas theme page -- a card's
INCLUSION is `num_decks / potential_decks`: the share of that source's decks
that could play it (its colour identity fits) and do. Cards outside Dathon's
identity (green-blue-red) are dropped, by Scryfall's colour identity.

`--fetch` downloads the pages (json.edhrec.com) and Scryfall's identities and
writes a compact SNAPSHOT, `results/edhrec_snapshot.json`; without it the
script reads the snapshot, so the table reproduces offline and does not move
when EDHREC does. EDHREC is the second external host this repo contacts, and
only here: nothing simulated reads it.

WHAT THIS IS NOT. Inclusion is what people play, not what wins: EDHREC has
no win rates. A commander page lists only its top ~50 cards per type, so a
card missing from a source is "not in its top lists", not "0%". Dathon has
~1,000 decks and is weeks old; the other commanders' players had years and
other colours, so a card common to them is evidence about Sagas, not about
Dathon. And the newest cards are under-counted everywhere (§0z288).
"""
import json
import re
import sys
import time
import urllib.request

SNAPSHOT = "results/edhrec_snapshot.json"
DATHON = "dathon-his-heart-open"
OTHERS = ("narci-fable-singer", "sigurd-jarl-of-ravensthorpe",
          "garnet-princess-of-alexandria", "tom-bombadil",
          "satsuki-the-living-lore", "rydia-summoner-of-mist",
          "terra-magical-adept")
THEME = "tags/sagas"
IDENTITY = set("GUR")
HELD = {"Mana Drain", "Fierce Guardianship", "The One Ring", "Jeska's Will"}
UA = {"User-Agent": "EDHMC/1.0", "Accept": "application/json"}


def _get(url, body=None):
    req = urllib.request.Request(url, headers=dict(
        UA, **({"Content-Type": "application/json"} if body else {})),
        data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _page(slug):
    path = slug if slug.startswith("tags/") else f"commanders/{slug}"
    d = _get(f"https://json.edhrec.com/pages/{path}.json")
    cards, decks = {}, 0
    for cl in d["container"]["json_dict"]["cardlists"]:
        if cl.get("tag") in ("newcommanders", "topcommanders"):
            continue
        for cv in cl["cardviews"]:
            if "potential_decks" not in cv:
                continue
            decks = max(decks, cv["potential_decks"])
            cards[cv["name"]] = {"num": cv["num_decks"],
                                 "pot": cv["potential_decks"],
                                 "syn": round(cv.get("synergy", 0.0), 4),
                                 "type": cl.get("tag")}
    return {"decks": decks, "cards": cards}


def _identities(names):
    out, names = {}, sorted(names)
    for i in range(0, len(names), 75):
        ids = [{"name": n.split(" // ")[0]} for n in names[i:i + 75]]
        d = _get("https://api.scryfall.com/cards/collection",
                 {"identifiers": ids})
        for c in d["data"]:
            ci = "".join(c["color_identity"])
            out[c["name"]] = ci
            out[c["name"].split(" // ")[0]] = ci
        for nf in d.get("not_found", []):
            out[nf["name"]] = None
        time.sleep(0.1)
    return out


def fetch():
    snap = {"fetched": time.strftime("%Y-%m-%d"), "sources": {}}
    for slug in (DATHON,) + OTHERS + (THEME,):
        snap["sources"][slug] = _page(slug)
        time.sleep(0.5)
    names = {n for s in snap["sources"].values() for n in s["cards"]}
    snap["identity"] = _identities(names)
    with open(SNAPSHOT, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=0, sort_keys=True)
    return snap


def read_list(path):
    """Card names from a draft's card sections, basics expanded by count.

    The card sections start at the first `## Sagas` heading; the tables above
    it (changes, the land-count goldfish) name cards that are not in the list.
    """
    names, on = [], False
    for line in open(path, encoding="utf-8"):
        on = on or line.startswith("## Sagas")
        m = on and re.match(r"\| ([^|]+?) \|", line)
        if not m or line.startswith("|---") or m.group(1) in ("card", "lands"):
            continue
        n = m.group(1).strip()
        if re.fullmatch(r"\d+", n):            # the land-count table
            continue
        k = re.fullmatch(r"(\d+) (Forest|Island|Mountain)", n)
        names += [k.group(2)] * int(k.group(1)) if k else [n]
    return names


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if "=" in a}
    snap = fetch() if "--fetch" in sys.argv else json.load(open(SNAPSHOT))
    lst = read_list(opts.get("--list", "results/dathon_list_draft4.md"))
    out_path = opts.get("--out", "results/dathon_edhrec_overlap.md")
    basics = {"Forest", "Island", "Mountain"}
    assert len(lst) == 99, f"{len(lst)} cards read from the list, not 99"
    ours = set(lst) - basics
    src, ident = snap["sources"], snap["identity"]

    def fits(n):
        ci = ident.get(n, ident.get(n.split(" // ")[0]))
        return ci is not None and set(ci) <= IDENTITY

    def inc(slug, n):
        c = src[slug]["cards"].get(n)
        return c["num"] / c["pot"] if c else None

    pool = {n for s in src.values() for n in s["cards"]
            if fits(n) and n not in basics}
    rows = {}
    for n in pool:
        d = inc(DATHON, n)
        o = [inc(s, n) for s in OTHERS]
        seen = [x for x in o if x is not None]
        rows[n] = {"dathon": d, "others_n": len(seen),
                   "others_mean": sum(seen) / len(OTHERS),  # missing = 0
                   "theme": inc(THEME, n),
                   "syn": (src[DATHON]["cards"].get(n) or {}).get("syn")}

    def pct(x):
        return "--" if x is None else f"{100 * x:.0f}%"

    def score(n):
        r = rows[n]
        return (r["dathon"] or 0) + r["others_mean"]

    decks = {s: src[s]["decks"] for s in src}
    L = [f"# Dathon: EDHREC inclusion against draft 4 (§0z289)", "",
         f"EDHREC snapshot {snap['fetched']} "
         f"(`{SNAPSHOT}`; `python -m diagnostics.run_edhrec_overlap`). "
         f"Inclusion = the share of a source's decks that could play the "
         f"card and do. **Popularity, not win rate**; `--` = not in that "
         f"source's top lists, not 0%.", "",
         "Decks per source: " + ", ".join(
             f"{s.split('/')[-1]} {decks[s]:,}" for s in src) + ".", "",
         "\"Others\" = the mean over the seven other Saga commanders "
         "(a card absent from one counts 0 there); \"in\" = how many of "
         "the seven list it. Only cards inside green-blue-red.", ""]

    miss = sorted((n for n in pool - ours - HELD), key=score, reverse=True)
    L += ["## Popular and NOT in draft 4", "",
          "Ranked by Dathon inclusion + Others. Top 40.", "",
          "| card | Dathon | synergy | Others | in | Sagas theme |",
          "|---|---|---|---|---|---|"]
    for n in miss[:40]:
        r = rows[n]
        syn = "--" if r["syn"] is None else f"{100 * r['syn']:+.0f}%"
        L.append(f"| {n} | {pct(r['dathon'])} | {syn} | "
                 f"{pct(r['others_mean'])} | {r['others_n']}/{len(OTHERS)} | "
                 f"{pct(r['theme'])} |")

    L += ["", "## Draft 4, card by card", "",
          "Ordered by Dathon inclusion, lowest first: the top of this table "
          "is where draft 4 departs from what Dathon players play.", "",
          "| card | Dathon | synergy | Others | in | Sagas theme |",
          "|---|---|---|---|---|---|"]
    def d_of(n):
        return rows[n]["dathon"] if n in rows and rows[n]["dathon"] is not None else -1
    for n in sorted(ours, key=lambda n: (d_of(n), n)):
        r = rows.get(n)
        if r is None:
            L.append(f"| {n} | -- | -- | -- | 0/{len(OTHERS)} | -- |")
            continue
        syn = "--" if r["syn"] is None else f"{100 * r['syn']:+.0f}%"
        L.append(f"| {n} | {pct(r['dathon'])} | {syn} | "
                 f"{pct(r['others_mean'])} | {r['others_n']}/{len(OTHERS)} | "
                 f"{pct(r['theme'])} |")
    held = [n for n in sorted(HELD) if n in rows]
    if held:
        L += ["", "## Held for cost (the owner's rule)", "",
              "| card | Dathon | Others |", "|---|---|---|"]
        L += [f"| {n} | {pct(rows[n]['dathon'])} | "
              f"{pct(rows[n]['others_mean'])} |" for n in held]
    in_d = sum(1 for n in ours if d_of(n) >= 0)
    L += ["", f"{in_d} of draft 4's {len(ours)} nonbasic cards are in "
              f"Dathon's EDHREC top lists."]
    text = "\n".join(L) + "\n"
    with open(out_path, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(text)
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

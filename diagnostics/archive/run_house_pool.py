#!/usr/bin/env python3
"""The candidate pool for a Mr. House, President and CEO list (§0z324).

    python -m diagnostics.run_house_pool [--fetch]

The Dathon list's method (§0z288, §0z289) on a new commander: EDHREC
inclusion on Mr. House's page and on the other die-roll commanders' pages
(Vrondiss, Farideh, Wyll), against every Commander-legal card in Mr.
House's identity (white-black-red) whose text rolls a die, from Scryfall --
the second list because EDHREC's rank under-counts new cards (§0z288).

`--fetch` downloads and writes `results/house_edhrec_snapshot.json`;
without it the script reads the snapshot, so the table reproduces offline.
EDHREC has no dice theme page (`tags/dice` and its spellings 403).

WHAT THIS IS NOT. Inclusion is what people play, not what wins (§0z289).
A commander page lists its top ~50 cards per type, so `--` is "not in its
top lists", not 0%. Nothing simulated reads this.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request

SNAPSHOT = "results/house_edhrec_snapshot.json"
OUT = "results/house_edhrec_pool.md"
HOUSE = "mr-house-president-and-ceo"
OTHERS = ("vrondiss-rage-of-ancients", "farideh-devils-chosen",
          "wyll-blade-of-frontiers")
IDENTITY = set("RWB")
DICE_Q = ('legal:commander id<=rwb o:roll '
          '(o:die or o:dice or o:d4 or o:d6 or o:d8 or o:d10 or o:d12 '
          'or o:d20)')
# Scryfall's o:die also matches "dies"; a card ROLLS only if its text says so
ROLLS = re.compile(r"\broll\w*\b[^.]{0,60}\b(d\d+|dice|die)\b|"
                   r"\b(d\d+|dice|die)\b[^.]{0,30}\broll", re.I)
UA = {"User-Agent": "EDHMC/1.0", "Accept": "application/json"}


def _get(url, body=None):
    req = urllib.request.Request(url, headers=dict(
        UA, **({"Content-Type": "application/json"} if body else {})),
        data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def _page(slug):
    d = _get(f"https://json.edhrec.com/pages/commanders/{slug}.json")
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
                                 "list": cl.get("tag")}
    return {"decks": decks, "cards": cards}


def _slim(c):
    face = c.get("card_faces", [c])[0]
    text = c.get("oracle_text") or " // ".join(
        f.get("oracle_text", "") for f in c.get("card_faces", []))
    return {"ci": "".join(c["color_identity"]),
            "mv": c.get("cmc", 0), "type": c.get("type_line") or
            face.get("type_line", ""), "rank": c.get("edhrec_rank"),
            "gc": c.get("game_changer", False),
            "legal": c["legalities"]["commander"], "text": text}


def _dice():
    url = ("https://api.scryfall.com/cards/search?order=edhrec&q="
           + urllib.parse.quote(DICE_Q))
    out = {}
    while url:
        d = _get(url)
        for c in d["data"]:
            out[c["name"]] = _slim(c)
        url = d.get("next_page")
        time.sleep(0.1)
    return out


def _cards(names):
    out, names = {}, sorted(names)
    for i in range(0, len(names), 75):
        ids = [{"name": n.split(" // ")[0]} for n in names[i:i + 75]]
        d = _get("https://api.scryfall.com/cards/collection",
                 {"identifiers": ids})
        for c in d["data"]:
            out[c["name"]] = _slim(c)
            out[c["name"].split(" // ")[0]] = out[c["name"]]
        time.sleep(0.1)
    return out


def fetch():
    snap = {"fetched": time.strftime("%Y-%m-%d"), "sources": {}}
    for slug in (HOUSE,) + OTHERS:
        snap["sources"][slug] = _page(slug)
        time.sleep(0.5)
    snap["dice"] = _dice()
    names = {n for s in snap["sources"].values() for n in s["cards"]}
    snap["cards"] = _cards(names - set(snap["dice"]))
    snap["cards"].update(snap["dice"])
    with open(SNAPSHOT, "w", encoding="utf-8") as fh:
        json.dump(snap, fh, indent=0, sort_keys=True)
    return snap


def main():
    snap = fetch() if "--fetch" in sys.argv else json.load(
        open(SNAPSHOT, encoding="utf-8"))
    src, cards = snap["sources"], snap["cards"]
    dice = {n for n, c in cards.items() if ROLLS.search(c["text"])}

    def inc(slug, n):
        c = src[slug]["cards"].get(n)
        return c["num"] / c["pot"] if c else None

    def pct(x):
        return "--" if x is None else f"{100 * x:.0f}%"

    def fits(n):
        c = cards.get(n)
        return c is not None and set(c["ci"]) <= IDENTITY \
            and c["legal"] == "legal"

    pool = {n for s in src.values() for n in s["cards"]} | set(dice)
    pool = {n for n in pool if fits(n) and n != "Mr. House, President and CEO"
            and "Basic" not in cards[n]["type"]}

    def row(n):
        c = cards[n]
        h = src[HOUSE]["cards"].get(n)
        syn = "--" if h is None else f"{100 * h['syn']:+.0f}%"
        o = [inc(s, n) for s in OTHERS]
        return (f"| {n} | {c['mv']:g} | {c['type'].split(' — ')[0]} | "
                f"{pct(inc(HOUSE, n))} | "
                f"{syn} | "
                f"{' / '.join(pct(x) for x in o)} | "
                f"{'yes' if n in dice else ''} | {c['rank'] or '--'} |"
                f"{' GC' if c['gc'] else ''}")

    head = ["| card | mv | type | House | synergy | Vrondiss / Farideh "
            "/ Wyll | rolls | EDHREC rank |", "|---|---|---|---|---|---|---|---|"]
    decks = {s: src[s]["decks"] for s in src}
    L = ["# Mr. House: the candidate pool (§0z324)", "",
         f"Snapshot {snap['fetched']} (`{SNAPSHOT}`; "
         "`python -m diagnostics.run_house_pool`). Inclusion = the share of "
         "a commander's decks that could play the card and do. **Popularity, "
         "not win rate**; `--` = not in that page's top lists. Only cards "
         "inside white-black-red, Commander-legal. GC = Game Changer.", "",
         "Decks: " + ", ".join(f"{s} {decks[s]:,}" for s in src) + ".", "",
         "## On Mr. House's page, by inclusion", ""] + head
    on_house = sorted((n for n in pool if n in src[HOUSE]["cards"]),
                      key=lambda n: -inc(HOUSE, n))
    L += [row(n) for n in on_house]
    L += ["", "## Cards that roll a die, NOT on Mr. House's page", "",
          "Scryfall: `" + DICE_Q + "`, by EDHREC rank.", ""] + head
    L += [row(n) for n in sorted(
        (n for n in pool if n in dice and n not in src[HOUSE]["cards"]),
        key=lambda n: cards[n]["rank"] or 10 ** 6)]
    text = "\n".join(L) + "\n"
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {OUT}: {len(on_house)} on House's page, "
          f"{sum(1 for n in pool if n in dice)} that roll")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Published combos and official rulings, offline beside `tools.card_db`.

    python -m tools.card_facts --combos karlov             # in the list now
    python -m tools.card_facts --combos karlov --missing 1 --max 5
    python -m tools.card_facts --with "Exquisite Blood" --deck karlov
    python -m tools.card_facts --rulings "Doubling Season"
    python -m tools.card_facts --stats
    python -m tools.card_facts --fetch-combos              # ~15 minutes
    python -m tools.card_facts --fetch-rulings [N]         # ~25; goes on

COMBOS (`results/card_combos.jsonl.gz`): every combo EDHREC lists under each of
the 32 colour identities, with the decks that play it and what it gives. For a
deck, the ones its list holds whole, or all but `--missing` of, the missing
cards priced from `card_db` and castable in its colours.

RULINGS (`results/card_rulings.jsonl.gz`): Scryfall's copy of Wizards' rulings,
for every card this repo names and then by EDHREC rank to N (8,000) cards.
`python -m tools.card_db CARD` prints them too.

WHAT IT IS NOT. A combo here is a name list: what must be where, the mana, and
the conditions that are no named card (counted in `also`) are on its EDHREC
page (printed), and whether an ENGINE plays it is a question
for the engine (§0z389's scan, `tools.where --card`). EDHREC names one face of
a card of two, and may mean the back. A card with no rulings has an empty row;
one never asked about has none, and says so.
"""
import argparse
import functools
import gzip
import json
import os
import time

from tools import card_db as DB

COMBOS = "results/card_combos.jsonl.gz"
RULINGS = "results/card_rulings.jsonl.gz"
PAGES = "https://json.edhrec.com/pages/"
IDENTITIES = {
    "colorless": "", "mono-white": "W", "mono-blue": "U", "mono-black": "B",
    "mono-red": "R", "mono-green": "G", "azorius": "WU", "dimir": "UB",
    "rakdos": "BR", "gruul": "RG", "selesnya": "GW", "orzhov": "WB",
    "izzet": "UR", "golgari": "BG", "boros": "RW", "simic": "GU",
    "esper": "WUB", "grixis": "UBR", "jund": "BRG", "naya": "RGW",
    "bant": "GWU", "abzan": "WBG", "jeskai": "URW", "sultai": "BGU",
    "mardu": "RWB", "temur": "GUR", "yore-tiller": "WUBR",
    "glint-eye": "UBRG", "dune-brood": "BRGW", "ink-treader": "RGWU",
    "witch-maw": "GWUB", "five-color": "WUBRG"}


def _write(path, head, rows):
    raw = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":")) for r in [head, *rows])
    with open(path + ".tmp", "wb") as f, gzip.GzipFile(
            fileobj=f, mode="wb", mtime=0, filename="") as z:
        z.write(raw.encode())
    os.replace(path + ".tmp", path)


@functools.lru_cache(maxsize=4)
def _read(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.loads(f.readline()), [json.loads(ln) for ln in f]


def combo_of(entry, ci) -> dict:
    c = entry["combo"]
    return {"cards": [v["name"] for v in entry["cardviews"]], "ci": ci,
            "decks": c["count"], "gives": c["results"], "href": entry["href"],
            "also": c.get("nonCardPrerequisiteCount") or 0}


def fetch_combos(path=COMBOS) -> dict:
    rows, count, gone = {}, {}, []
    for slug, ci in IDENTITIES.items():
        page, n = f"combos/{slug}.json", 0
        while page:
            d = DB._get(PAGES + page)
            j = d.get("container", {}).get("json_dict", d)  # page 1, the rest
            for entry in j["cardlists"]:
                if entry.get("combo"):
                    rows[entry["href"]] = combo_of(entry, ci)
                    n += 1
            page = j.get("more")
        count[slug] = n
        if not n:
            gone.append(slug)
        print(f"  {slug}: {n:,}", flush=True)
    if gone:
        raise SystemExit(f"no combos under {gone}: the page has moved")
    head = {"edhrec": time.strftime("%Y-%m-%d"), "combos": len(rows),
            "identities": count}
    _write(path, head, sorted(rows.values(),
                              key=lambda r: (-r["decks"], r["href"])))
    return head


def wanted(cards, n) -> list:
    """Every card this repo or its pod names, then the best known, `n` in
    all."""
    from edhmc.decks import _pod_decks
    from tools.card_known import index
    known = {p for name in {*index()[0],
                             *(c[0] for c in _pod_decks.CARDS)}
             for p in (name, name.split(" // ")[0])}
    return sorted(cards, key=lambda c: (
        not ({c, c.split(" // ")[0]} & known),
        cards[c]["rank"] or 10 ** 9, c))[:n]


def fetch_rulings(n=8000, path=RULINGS) -> dict:
    """The cards not yet asked about; saved as it goes, so it can be stopped."""
    have = {r["name"]: r for r in _read(path)[1]} if os.path.exists(path) else {}
    cards = DB.load()
    todo = [c for c in wanted(cards, n) if c not in have]
    print(f"{len(todo):,} cards to ask about", flush=True)
    uris = {}
    if todo:
        for c in DB._search(DB.LEGAL):
            uris[DB.row_of(c)["name"]] = c["rulings_uri"]

    def save():
        head = {"scryfall": time.strftime("%Y-%m-%d"), "cards": len(have),
                "rulings": sum(len(r["rulings"]) for r in have.values())}
        _write(path, head, [have[k] for k in sorted(have)])
        return head
    for k, name in enumerate(todo, 1):
        if name in uris:
            d = DB._get(uris[name], wait=0.12)
            have[name] = {"name": name, "rulings": [
                [r["published_at"], r["comment"]]
                for r in (d or {"data": []})["data"]
                if r["source"] == "wotc"]}
        if k % 500 == 0:
            save()
            print(f"  {k:,}", flush=True)
    return save()


def rulings(name):
    """[[date, text]] for `name`, or None if nobody has asked Scryfall."""
    if not os.path.exists(RULINGS):
        return None
    full = (DB.find(name) or {"name": name})["name"]
    return next((r["rulings"] for r in _read(RULINGS)[1]
                 if r["name"] == full), None)


def combos(have, ci=None, missing=0, rows=None) -> list:
    """[(row, the cards not in `have`)], all but `missing` of them there and
    the whole inside `ci`, most played first; the same cards once."""
    out, met = [], set()
    for r in _read(COMBOS)[1] if rows is None else rows:
        if ci is not None and not set(r["ci"]) <= set(ci):
            continue
        gone = [c for c in r["cards"] if c not in have]
        if len(gone) == missing and frozenset(r["cards"]) not in met:
            met.add(frozenset(r["cards"]))
            out.append((r, gone))
    return out


def show(r, gone) -> str:
    need = ", ".join(f"{c} (${row['usd']:.2f})" if (row := DB.find(c))
                     and row["usd"] is not None else c for c in gone)
    more = r.get("also")
    return (f"{r['decks']:>7,}  {' + '.join(r['cards'])}"
            + (f"  (and {more} more condition{'s' * (more > 1)}: see the page)"
               if more else "") + "\n"
            f"{'':9}{'; '.join(r['gives'][:4])}"
            + (f"\n{'':9}NEEDS {need}" if gone else "")
            + f"\n{'':9}edhrec.com{r['href']}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--combos", metavar="DECK")
    p.add_argument("--missing", type=int, default=0)
    p.add_argument("--max", type=float, help="dollars, for the missing cards")
    p.add_argument("--with", dest="card")
    p.add_argument("--deck", help="with --with: inside this deck's colours")
    p.add_argument("--rulings", metavar="CARD")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--stats", action="store_true")
    p.add_argument("--fetch-combos", action="store_true")
    p.add_argument("--fetch-rulings", type=int, nargs="?", const=8000)
    a = p.parse_args(argv)
    if a.fetch_combos:
        print(fetch_combos())
    elif a.fetch_rulings:
        print(fetch_rulings(a.fetch_rulings))
    elif a.stats:
        print(_read(COMBOS)[0], _read(RULINGS)[0], sep="\n")
    elif a.rulings:
        got = rulings(a.rulings)
        if got is None:
            print(f"{a.rulings}: never asked about (`--fetch-rulings`)")
            return 1
        print("\n".join(f"{d}  {t}" for d, t in got) or "no rulings")
    elif a.combos or a.card:
        deck = a.combos or a.deck
        got = combos(DB.in_list(deck) if a.combos else set(),
                     DB.identity(deck) if deck else None, a.missing) \
            if a.combos else [
                (r, []) for r in _read(COMBOS)[1] if a.card in r["cards"]
                and (not deck or set(r["ci"]) <= DB.identity(deck))]
        if a.max is not None:
            got = [(r, g) for r, g in got if all(
                (row := DB.find(c)) and row["usd"] is not None
                and row["usd"] <= a.max for c in g)]
        for r, gone in got[:a.limit]:
            print(show(r, gone))
        print(f"{len(got):,} combos" + (f", {a.limit} shown"
                                        if len(got) > a.limit else ""))
    else:
        p.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

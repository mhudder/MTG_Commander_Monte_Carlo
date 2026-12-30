#!/usr/bin/env python3
"""Every Commander-legal card, offline: text, price, rank, tags, popularity.

    python -m tools.card_db "Primeval Bounty"             # one card, whole
    python -m tools.card_db --deck azusa --text landfall --max 5
    python -m tools.card_db --deck karlov --tag lifegain --type creature --mv 1-3
    python -m tools.card_db --stats
    python -m tools.card_db --fetch                       # refresh, ~15 minutes
    python -m tools.card_db --fetch-themes                # then these, ~2

A SEARCH over a committed SNAPSHOT (`results/card_db.jsonl.gz`), so finding
candidates needs no network and every session reads the same cards. Only
`--fetch` contacts a site: Scryfall's search API (each card once, its CHEAPEST
paper printing in US dollars, and its community function tags) and EDHREC's
page of each deck's commander, and of its themes. The first line of the file is
its dates. A card's page prints its rulings too (`tools.card_facts`, which also
has the published combos).

FILTERS, all of which must hold: `--deck D` (castable by that deck's commander,
and not in its list; adds how many of the commander's EDHREC decks play it),
`--text REGEX` (rules text, any case; repeat for more than one), `--type WORD`,
`--tag TAG` (Scryfall's function tags in `TAGS`), `--mv N` or `A-B`,
`--max DOLLARS`, `--new` (nothing in this repo has named it: no list, catalog
or ledger), `--no-gc` (not on the Game Changers list), `--sort rank|usd|mv|pop`,
`--limit N`. `--names` prints names alone, for `tools.card_known`.

WHAT IT IS NOT. The oracle text a Proposal quotes is still fetched on the day
(the add-card skill): this is a snapshot with a date on it. A tag is a
community's reading, and a price is one day's.

From code: `load()` is {name: row}, `for_deck(deck)` the rows it could play.
"""
import argparse
import functools
import gzip
import json
import os
import re
import sys
import time

PATH = "results/card_db.jsonl.gz"
API = "https://api.scryfall.com/cards/search?"
EDHREC = "https://json.edhrec.com/pages/commanders/"
HEAD = {"User-Agent": "EDHMC/1.0", "Accept": "application/json"}
WAIT = 0.6                                      # seconds between requests
LEGAL = "legal:commander game:paper"
# Scryfall's community tags (`otag:`), the ones a deck is built out of.
TAGS = ("ramp", "mana-rock", "mana-dork", "extra-land", "landfall", "tutor",
        "draw", "card-advantage", "impulse", "removal", "sweeper", "edict",
        "counterspell", "recursion", "reanimate", "sacrifice-outlet",
        "death-trigger", "lifegain", "lifegain-matters", "drain-life", "burn",
        "repeatable-token-generator", "token-doubler", "anthem", "counters-matter",
        "counter-doubler", "blink", "copy", "extra-turn", "extra-combat",
        "repeatable-treasures", "repeatable-clues", "cost-reducer",
        "protects-creature", "protects-permanent", "hate", "tax", "evasion", "untapper",
        "affinity-for-artifacts", "typal", "win-condition", "wheel", "mill")


def _get(url, wait=WAIT):
    import urllib.error
    import urllib.request
    for k in range(6):
        try:
            time.sleep(wait)
            with urllib.request.urlopen(
                    urllib.request.Request(url, headers=HEAD), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None                              # nothing matches
            if e.code not in (429, 500, 502, 503, 504) or k == 5:
                raise
            time.sleep(20 * (k + 1))
        except (urllib.error.URLError, TimeoutError):
            if k == 5:
                raise
            time.sleep(5 * (k + 1))


def _search(q):
    """Every card of a Scryfall search, page by page."""
    from urllib.parse import urlencode
    url = API + urlencode({"q": q, "order": "name", "unique": "cards"})
    while url:
        d = _get(url)
        if d is None:
            return
        yield from d["data"]
        url = d.get("next_page") if d.get("has_more") else None


def row_of(c) -> dict:
    """One Scryfall card object as a row; a card of two faces joins them."""
    faces = c.get("card_faces") or [c]
    if c.get("layout") == "reversible_card":        # one card, printed twice
        c = {**c, **faces[0]}
        faces = [c]

    def both(k):
        return " // ".join(f.get(k) or "" for f in faces) if k not in c \
            else c[k] or ""
    usd = [float(v) for k, v in (c.get("prices") or {}).items()
           if k.startswith("usd") and v]
    r = {"name": c["name"], "cost": both("mana_cost"), "mv": c["cmc"],
         "type": c.get("type_line") or both("type_line"),
         "text": both("oracle_text"), "ci": "".join(c["color_identity"]),
         "kw": c.get("keywords", []), "rank": c.get("edhrec_rank"),
         "usd": min(usd) if usd else None, "id": c.get("oracle_id")
         or faces[0].get("oracle_id"), "released": c.get("released_at")}
    for k in ("power", "toughness", "loyalty", "defense"):
        v = c.get(k) or faces[0].get(k)
        if v is not None:
            r[k] = v
    if len(faces) > 1 and faces[1].get("power") is not None:
        r["back"] = [faces[1]["power"], faces[1]["toughness"]]
    if c.get("produced_mana"):
        r["makes"] = "".join(c["produced_mana"])
    if c.get("game_changer"):
        r["gc"] = True
    return r


def _slug(name) -> str:
    s = name.split(" // ")[0].lower().replace("'", "").replace("\u2019", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def commanders() -> dict:
    """{deck: its commander}, every deck whose list is real."""
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS, DRAFT
    return {d: build_pending(d)[1] for d in DECKS
            if d not in DRAFT or d == "house"}


def tag_cards(cards, tags, counts) -> None:
    for t in tags:
        n = 0
        for c in _search(f"{LEGAL} otag:{t}"):
            if c["name"] in cards:
                cards[c["name"]].setdefault("tags", []).append(t)
                n += 1
        counts[t] = n
        print(f"  tag {t}: {n:,}", flush=True)
    if not all(counts.values()):       # a slug Scryfall does not have
        raise SystemExit(f"no card has {[t for t in counts if not counts[t]]}")


def fetch_tags(tags, path=PATH) -> dict:
    """These tags again, or for the first time, on the snapshot there is; a
    tag no longer in `TAGS` goes."""
    h, cards = _read(path)
    for r in cards.values():
        had = [t for t in r.pop("tags", ()) if t in TAGS and t not in tags]
        if had:
            r["tags"] = had
    counts = {t: n for t, n in h["tags"].items()
              if t in TAGS and t not in tags}
    tag_cards(cards, tags, counts)
    h["tags"] = counts
    write(h, cards, path)
    return h


def fetch_backs(path=PATH) -> int:
    """The size of a card's other face, for a snapshot from before it was
    kept: every card of two faces, some 1,000."""
    h, cards = _read(path)
    n = 0
    for c in _search(f"{LEGAL} is:dfc prefer:usd-low"):
        r = row_of(c)
        if "back" in r and r["name"] in cards:
            cards[r["name"]]["back"] = r["back"]
            n += 1
    if n < 200:
        raise SystemExit(f"only {n} cards with a creature on the back")
    write(h, cards, path)
    return n


def _front(cards) -> dict:
    return {n.split(" // ")[0]: n for n in cards}


def theme_rows(pages, cards, front) -> dict:
    """{card: [theme, decks, of, synergy]} over a commander's theme pages,
    `[(slug, page)]`: each card in the theme that plays it at the highest
    rate."""
    best = {}
    for slug, page in pages:
        for part in page["container"]["json_dict"]["cardlists"]:
            for v in part["cardviews"]:
                n, of = v.get("num_decks"), v.get("potential_decks")
                name = v["name"] if v["name"] in cards else front.get(v["name"])
                if name and n and of and (name not in best or n / of
                                          > best[name][1] / best[name][2]):
                    best[name] = [slug, n, of, round(v.get("synergy") or 0, 3)]
    return best


def fetch_themes(top=12, path=PATH) -> dict:
    """EDHREC's pages of each commander's `top` themes, for the cards its own
    page leaves out (it lists some 280): `theme` {deck: [slug, n, of, syn]}."""
    h, cards = _read(path)
    front, counts = _front(cards), {}
    for r in cards.values():
        r.pop("theme", None)
    for d, cmd in commanders().items():
        slug = _slug(cmd.name)
        links = (_get(EDHREC + slug + ".json") or {}).get(
            "panels", {}).get("taglinks") or []
        links = [x["slug"] for x in links[:top] if x["count"] >= 30]
        pages = [(t, p) for t in links
                 if (p := _get(f"{EDHREC}{slug}/{t}.json")) is not None]
        n = 0
        for name, row in theme_rows(pages, cards, front).items():
            if d not in cards[name].get("pop", {}):
                cards[name].setdefault("theme", {})[d] = row
                n += 1
        counts[d] = [len(pages), n]
        print(f"  {d}: {len(pages)} themes, {n} more cards", flush=True)
    if not all(n for _p, n in counts.values()):
        raise SystemExit(f"a commander with no theme card: {counts}")
    h["themes"] = {"edhrec": time.strftime("%Y-%m-%d"), "decks": counts}
    write(h, cards, path)
    return h["themes"]


def played(r, deck) -> tuple:
    """How a deck's own players rate a card, best first: on its commander's
    page by synergy, then on a theme's page by synergy, then by rank."""
    pop = (r.get("pop") or {}).get(deck)
    theme = (r.get("theme") or {}).get(deck)
    return (0 if pop else 1 if theme else 2,
            -(pop[2] if pop else theme[3] if theme else 0),
            r["rank"] or 10 ** 9)


def fetch(path=PATH) -> dict:
    day = time.strftime("%Y-%m-%d")
    cards = {}
    for c in _search(f"{LEGAL} prefer:usd-low"):
        r = row_of(c)
        cards[r["name"]] = r
        if len(cards) % 5000 == 0:
            print(f"  {len(cards):,} cards", flush=True)
    counts = {}
    tag_cards(cards, TAGS, counts)
    decks = {}
    for d, cmd in commanders().items():
        x = _get(EDHREC + _slug(cmd.name) + ".json")
        if x is None:
            print(f"  EDHREC has no page for {cmd.name}")
            continue
        n = 0
        for part in x["container"]["json_dict"]["cardlists"]:
            for v in part["cardviews"]:
                full = next((k for k in (v["name"],) if k in cards), None) or \
                    next((k for k in cards
                          if k.split(" // ")[0] == v["name"]), None)
                if full and v.get("potential_decks"):
                    cards[full].setdefault("pop", {})[d] = [
                        v["num_decks"], v["potential_decks"],
                        round(v.get("synergy") or 0, 3)]
                    n += 1
        decks[d] = n
    head = {"scryfall": day, "edhrec": day, "cards": len(cards),
            "tags": counts, "commanders": decks}
    write(head, cards, path)
    return head


def write(head, cards, path=PATH) -> None:
    raw = "\n".join(json.dumps(r, ensure_ascii=False, sort_keys=True,
                               separators=(",", ":"))
                    for r in [head] + [cards[k] for k in sorted(cards)])
    with open(path + ".tmp", "wb") as f, gzip.GzipFile(
            fileobj=f, mode="wb", mtime=0, filename="") as z:
        z.write(raw.encode())
    os.replace(path + ".tmp", path)


@functools.lru_cache(maxsize=2)
def _read(path):
    with gzip.open(path, "rt", encoding="utf-8") as f:
        head = json.loads(f.readline())
        return head, {r["name"]: r for r in map(json.loads, f)}


def load(path=PATH) -> dict:
    return _read(path)[1]


def head(path=PATH) -> dict:
    return _read(path)[0]


def find(name, cards=None):
    """The row of `name`: whole, or a face of it, any case."""
    cards = cards or load()
    if name in cards:
        return cards[name]
    low = name.lower()
    return next((r for n, r in cards.items() if n.lower() == low
                 or low in (p.lower() for p in n.split(" // "))), None)


def identity(deck) -> set:
    return set(find(commanders()[deck].name)["ci"])


def in_list(deck) -> set:
    """The names in `deck`'s staged list, faces apart."""
    from edhmc.pending import build_pending
    cards, cmd = build_pending(deck)
    return {p for c in [*cards, cmd] for p in (c.name, *c.name.split(" // "))}


def for_deck(deck, cards=None) -> list:
    """The rows `deck` could add: in its colours, not in its list."""
    ci, have = identity(deck), in_list(deck)
    return [r for n, r in (cards or load()).items() if set(r["ci"]) <= ci
            and n not in have and n.split(" // ")[0] not in have]


def keep(r, a) -> bool:
    lo, hi = (a.mv.split("-") + a.mv.split("-"))[:2] if a.mv else (0, 99)
    return (all(re.search(t, r["text"], re.I) for t in a.text)
            and (not a.type or a.type.lower() in r["type"].lower())
            and all(t in r.get("tags", ()) for t in a.tag)
            and float(lo) <= r["mv"] <= float(hi)
            and (a.max is None or r["usd"] is not None and r["usd"] <= a.max)
            and not (a.no_gc and r.get("gc")))


def order(a):
    late = 10 ** 9
    return {"rank": lambda r: r["rank"] or late,
            "usd": lambda r: r["usd"] if r["usd"] is not None else late,
            "mv": lambda r: (r["mv"], r["rank"] or late),
            "pop": lambda r: (-(r.get("pop", {}).get(a.deck, [0])[0]),
                              r["rank"] or late)}[a.sort]


def show(r) -> str:
    size = f"  {r['power']}/{r['toughness']}" if "power" in r else ""
    usd = f"${r['usd']:.2f}" if r["usd"] is not None else "no price"
    out = [f"{r['name']}  {r['cost']}  {r['type']}{size}",
           f"  {usd}, rank {r['rank']}, identity {r['ci'] or 'none'}"
           + (", GAME CHANGER" if r.get("gc") else ""),
           "  tags: " + (", ".join(r.get("tags", ())) or "none")]
    for d, (n, of, syn) in sorted(r.get("pop", {}).items()):
        out.append(f"  in {n:,} of {of:,} {d} decks on EDHREC "
                   f"({n / of:.0%}, synergy {syn:+.0%})")
    for d, (slug, n, of, syn) in sorted(r.get("theme", {}).items()):
        out.append(f"  in {n:,} of {of:,} {d} decks of the theme {slug} "
                   f"({n / of:.0%}, synergy {syn:+.0%})")
    out += ["  " + ln for ln in r["text"].split("\n")]
    from tools.card_facts import rulings
    from tools.screen import screened
    for d, key, row, day in screened(r["name"]):
        out.append(f"  screened in {d} ({row['n']} games{', fresh' * (key == 'second')}"
                   f"{', ' + day if day else ''}): T20 {row['win']:+.4f} "
                   f"+-{row['bar']:.4f}")
    got = rulings(r["name"])
    return "\n".join(out + ([f"  ruling {d}: {t}" for d, t in got] if got
                            is not None else ["  rulings: never fetched"]))


def line(r, deck) -> str:
    usd = f"{r['usd']:.2f}" if r["usd"] is not None else "-"
    n = r.get("pop", {}).get(deck)
    pop = f"{n[0] / n[1]:4.0%}" if n else "    "
    text = " ".join(r["text"].split())
    return (f"{r['name'][:34]:<34} {r['cost'][:14]:<14} {usd:>7} "
            f"{r['rank'] or '-':>6} {pop}  {text[:110]}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("names", nargs="*")
    p.add_argument("--fetch", action="store_true")
    p.add_argument("--fetch-themes", action="store_true")
    p.add_argument("--fetch-backs", action="store_true")
    p.add_argument("--stats", action="store_true")
    p.add_argument("--names", dest="bare", action="store_true")
    p.add_argument("--deck")
    p.add_argument("--text", action="append", default=[])
    p.add_argument("--tag", action="append", default=[], choices=TAGS)
    p.add_argument("--type")
    p.add_argument("--mv")
    p.add_argument("--max", type=float)
    p.add_argument("--new", action="store_true")
    p.add_argument("--no-gc", action="store_true")
    p.add_argument("--sort", default="rank",
                   choices=("rank", "usd", "mv", "pop"))
    p.add_argument("--limit", type=int, default=40)
    a = p.parse_args(argv)
    if a.fetch:
        print(json.dumps(fetch_tags(a.tag) if a.tag else fetch()))
        return 0
    if a.fetch_themes:
        print(json.dumps(fetch_themes()))
        return 0
    if a.fetch_backs:
        print(fetch_backs(), "cards with a creature on the back")
        return 0
    if a.stats:
        h = head()
        print(f"{h['cards']:,} cards; Scryfall {h['scryfall']}, EDHREC "
              f"{h['edhrec']}")
        print("tags: " + ", ".join(f"{k} {v:,}" for k, v in h["tags"].items()))
        print("commander pages: " + ", ".join(
            f"{k} {v}" for k, v in h["commanders"].items()))
        print("theme pages, and the cards they add: " + ", ".join(
            f"{k} {p}, {n}" for k, (p, n) in
            h.get("themes", {}).get("decks", {}).items()))
        return 0
    if a.names:
        bad = 0
        for n in a.names:
            r = find(n)
            bad += r is None
            print(show(r) if r else f"{n}: not in the snapshot")
        return 1 if bad else 0
    rows = [r for r in (for_deck(a.deck) if a.deck else load().values())
            if keep(r, a)]
    if a.new:
        from tools.card_known import index
        old = index()[0]
        rows = [r for r in rows if r["name"] not in old
                and r["name"].split(" // ")[0] not in old]
    rows.sort(key=order(a))
    for r in rows[:a.limit]:
        print(r["name"] if a.bare else line(r, a.deck))
    if not a.bare:
        print(f"{min(len(rows), a.limit)} of {len(rows):,}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

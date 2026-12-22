#!/usr/bin/env python3
"""What creatures do Commander decks play, and what commanders lead them?

    python -m tools.pod_body_census            # print the census
    python -m tools.pod_body_census --write    # regenerate edhmc/decks/_pod_bodies.py
    python -m tools.pod_body_census --fetch    # refresh the EDHREC deck counts

The pod is three unknown decks (queue item 62), so its creatures and its
commanders are drawn from what Commander players play: every card's text and
numbers from Scryfall, how many decks play it from EDHREC (a committed
SNAPSHOT, `results/edhrec_pod_census.json`: only `--fetch` contacts the
site). Not this project's own lists, which `removal_census` reads: those are
one owner's decks and lean on their own themes, and the pod is somebody else.

  BODIES     the `TOP_REAL` most-played creatures, each weighted by the number
             of decks that play it, so a draw is a creature slot of a random
             deck. Counting each card once made the pod's creatures half a
             mana too dear: the most-played are the cheap ones (§0z342).
  COMMANDERS_PLAYED   the 500 commanders that led most decks in the past two
             years, weighted by those decks.
  BODY_KEYWORDS, COMMANDERS   §0z341's pod, whose sizes were rolled and whose
             commanders were ranked by the card's play, each counted once.

READ THE CARD'S OWN KEYWORD LINES (`tag_flying.own_keyword`), not Scryfall's
`keywords` array: the array names a keyword the card only grants, or gains
until end of turn (§0z325).

WHAT IS AN APPROXIMATION, SAID: the counts are EDHREC's (decks people post
online); creatures past the cut are not drawn; a card with a * or no printed
power, or toughness 0 (X, or counters it enters with), is left out.
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from collections import Counter

from tools.tag_flying import own_keyword

OUT = "edhmc/decks/_pod_bodies.py"
HEADERS = {"User-Agent": "EDHMC/1.0", "Accept": "application/json"}
TOP_CREATURES = 2000
TOP_COMMANDERS = 500
TOP_REAL = 4000
SNAPSHOT = "results/edhrec_pod_census.json"
EDHREC = "https://json.edhrec.com/pages/"
# The keywords §0z341 reads. Not collected here or in `MORE_KEYWORDS`:
# hexproof, shroud and protection (nothing of yours is stopped by them yet),
# defender (a utility body already stays home).
KEYWORDS = ("trample", "menace", "deathtouch", "first strike",
            "double strike", "lifelink", "vigilance")
BUCKETS = ((0, 1), (2, 2), (3, 4), (5, 99))      # power, inclusive


# THE FOUR KEYWORDS OF §0z343, in `BODIES` and `COMMANDERS_PLAYED` alone:
# §0z341's tables above stay the pod they were measured as.
MORE_KEYWORDS = ("haste", "flash", "indestructible")
WARD = re.compile(r"(?mi)^(?:[^\n\"]*, )?ward(?: (?=\{)|\u2014)([^\n]*)$")


def ward_cost(card):
    """The card's OWN ward (702.21a) as (generic mana, life, another cost),
    or None. A ward line starts with the keyword or lists it after others; a
    grant is a sentence. "Waterbend {N}" is N mana (its taps are left out).
    A cost that is neither mana nor life (a discard, a sacrifice, a blight)
    sets the third fact, which a reader must treat as unpaid."""
    if "Ward" not in card.get("keywords", []):
        return None
    m = WARD.search(REMINDER.sub("", card.get("oracle_text") or ""))
    if m is None:
        return None                       # it grants ward and has none
    mana = life = 0
    other = False
    for part in m.group(1).strip().rstrip(".").split(", "):
        n = re.fullmatch(r"(?:Waterbend )?\{(\d+)\}", part)
        pay = re.fullmatch(r"Pay (\d+) life", part)
        if n:
            mana += int(n.group(1))
        elif pay:
            life += int(pay.group(1))
        else:
            other = True
    return (mana, life, other)


def more(card) -> tuple:
    """(the keywords of `MORE_KEYWORDS` it has, its ward)."""
    one = dict(front(card), card_faces=None)
    return (tuple(k for k in MORE_KEYWORDS if own_keyword(one, k)),
            ward_cost(one))


def search(query, n):
    out = []
    url = "https://api.scryfall.com/cards/search?" + urllib.parse.urlencode(
        {"q": query, "order": "edhrec", "unique": "cards"})
    while url and len(out) < n:
        with urllib.request.urlopen(
                urllib.request.Request(url, headers=HEADERS)) as r:
            page = json.load(r)
        out += page["data"]
        url = page.get("next_page")
        time.sleep(0.12)
    return out[:n]


def _get(url, body=None):
    req = urllib.request.Request(
        url, headers=dict(HEADERS, **({"Content-Type": "application/json"}
                                      if body else {})),
        data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def edhrec_list(page, n) -> dict:
    """{name: decks} down one of EDHREC's ranked lists, 100 a page."""
    out = {}
    while page and len(out) < n:
        d = _get(EDHREC + page)
        block = (d if "cardviews" in d
                 else d["container"]["json_dict"]["cardlists"][0])
        out.update((c["name"], c["num_decks"]) for c in block["cardviews"])
        page = block.get("more")
        time.sleep(0.3)
    return dict(list(out.items())[:n])


def fetch() -> None:
    snap = {"fetched": time.strftime("%Y-%m-%d"),
            "creatures": edhrec_list("top/creatures.json", TOP_REAL),
            "commanders": edhrec_list("commanders/year.json",
                                      TOP_COMMANDERS)}
    with open(SNAPSHOT, "w") as f:
        json.dump(snap, f, indent=0)
    print(f"wrote {SNAPSHOT}: {len(snap['creatures'])} creatures, "
          f"{len(snap['commanders'])} commanders")


def by_name(names) -> list:
    """Scryfall's cards for `names`, 75 a request; a partner pair is no card
    and is left out."""
    names, out = list(names), []
    for i in range(0, len(names), 75):
        ids = [{"name": n.split(" // ")[0]} for n in names[i:i + 75]]
        out += _get("https://api.scryfall.com/cards/collection",
                    {"identifiers": ids})["data"]
        time.sleep(0.12)
    return out


def played(cards, decks) -> list:
    """(decks, row) for each card that reads and whose decks are known."""
    known = {n.split(" // ")[0]: k for n, k in decks.items()}
    out = []
    for c in cards:
        row, k = read(c), known.get(c["name"].split(" // ")[0])
        if row and k and row[2] > 0:
            kws, ward = more(c)
            out.append((k, row[:6] + (row[6] + kws,) + row[7:] + (ward,)))
    return out


def front(card):
    """The face that is cast as a creature: the card, or its first face."""
    faces = card.get("card_faces")
    if faces and card.get("power") is None:
        return dict(faces[0], keywords=card.get("keywords", []))
    return card


REMINDER = re.compile(r"\([^)]*\)")
TAP_ABILITY = re.compile(r"\{T\}[^:\n\"]*:")
TAP_FOR_MANA = re.compile(r"\{T\}[^:\n\"]*: Add")


def read(card):
    """(mv, power, toughness, flying, reach, black, keywords, taps for mana,
    stays home), or None.

    STAYS HOME is this tool's reading of what the pod calls a utility
    creature -- it does not attack, and blocks only at lethal: it has a {T}
    ability of its own, or defender, or power 1 or less. A judgement about a
    card's text and numbers, where `pod_utility_share` was one about nothing."""
    f = front(card)
    p, t = f.get("power"), f.get("toughness")
    if not (re.fullmatch(r"\d+", p or "") and re.fullmatch(r"\d+", t or "")):
        return None
    if "Creature" not in f.get("type_line", ""):
        return None
    one = dict(f, card_faces=None)
    kws = tuple(k for k in KEYWORDS if own_keyword(one, k))
    text = REMINDER.sub("", f.get("oracle_text") or "")
    colors = f.get("colors") or card.get("colors") or []
    return (int(card["cmc"]), int(p), int(t), own_keyword(one, "flying"),
            own_keyword(one, "reach"), "B" in colors, kws,
            bool(TAP_FOR_MANA.search(text)),
            bool(int(p) <= 1 or TAP_ABILITY.search(text)
                 or own_keyword(one, "defender")))


def bucket(power):
    return next(i for i, (lo, hi) in enumerate(BUCKETS) if lo <= power <= hi)


def census():
    raw = search("t:creature legal:commander -is:digital", TOP_CREATURES)
    creatures = [r for r in map(read, raw) if r]
    with open(SNAPSHOT) as f:
        snap = json.load(f)
    real = played(by_name(snap["creatures"]), snap["creatures"])
    leaders = played(by_name(snap["commanders"]), snap["commanders"])
    raw_c = search("is:commander legal:commander t:creature", TOP_COMMANDERS)
    commanders = [r for r in map(read, raw_c) if r]
    table = {}
    for mv, p, t, fly, reach, black, kws, _mana, _home in creatures:
        table.setdefault((fly or reach, bucket(p)), Counter())[kws] += 1
    evasive = [r for r in creatures if r[3] or r[4]]
    only = sum(1 for r in evasive if not r[3]) / len(evasive)
    return creatures, commanders, table, only, real, leaders


def before_more(row) -> tuple:
    """`row` as §0z342 read it: without `MORE_KEYWORDS` and ward."""
    return (row[:6] + (tuple(k for k in row[6] if k not in MORE_KEYWORDS),)
            + row[7:9])


def pooled(rows) -> list:
    """[(decks, row)], the cards that read alike added together. In
    §0z342's order, the cards it could not tell apart side by side, so a
    draw from this list with §0z343's facts left out is the draw it made."""
    out, old = Counter(), Counter()
    for n, row in rows:
        out[row] += n
        old[before_more(row)] += n
    return [(n, row) for n, row in sorted(
        ((n, row) for row, n in out.items()),
        key=lambda x: (old[before_more(x[1])], before_more(x[1]),
                       x[0], repr(x[1])))]


def render(creatures, commanders, table, only, real, leaders) -> str:
    n = len(creatures)
    share = {k: sum(k in r[6] for r in creatures) / n for k in KEYWORDS}
    lines = [
        '"""GENERATED by `python -m tools.pod_body_census --write`. '
        'Do not hand-edit.',
        "",
        "The pod's creatures' keywords and its commanders (queue item 62,",
        "§0z341), read from Scryfall: the most-played Commander creatures and",
        "commanders in EDHREC order. The tool's docstring says what is",
        "approximate. Read by `opponents.roll_body_pools`.",
        '"""',
        "",
        f"CREATURES_READ = {n}      # of the {TOP_CREATURES} most played",
        f"COMMANDERS_READ = {len(commanders)}      # of the "
        f"{TOP_COMMANDERS} most played",
        "",
        "# Share of the creatures read that carry each, for the reader:",
        *(f"#   {k:14s} {share[k]:.3f}" for k in KEYWORDS),
        "",
        "# Power, inclusive: a body's row in `BODY_KEYWORDS`.",
        f"POWER_BUCKETS = {BUCKETS!r}",
        "",
        "# Of the creatures that can block a flier, the share that only reach.",
        f"REACH_ONLY_SHARE = {only:.4f}",
        "",
        "# (can it block a flier, power bucket) -> [(keywords, how many)].",
        "BODY_KEYWORDS = {",
    ]
    for key in sorted(table):
        lines.append(f"    {key!r}: [")
        for kws, k in sorted(table[key].items(), key=lambda x: (-x[1], x[0])):
            lines.append(f"        ({kws!r}, {k}),")
        lines.append("    ],")
    lines += ["}", "",
              "# (decks that play it, (mana value, power, toughness, flies, "
              "reaches, black,",
              "# keywords, taps for mana, stays home, ward)): the pod's "
              "creatures, whole.",
              "# Ward is (mana, life, whether it asks for anything else) or "
              "None.", "BODIES = ["]
    lines += [f"    {r!r}," for r in pooled(real)]
    lines += ["]", "",
              "# (decks it leads, the same ten facts): the pod's commanders.",
              "COMMANDERS_PLAYED = ["]
    lines += [f"    {r!r}," for r in pooled(leaders)]
    lines += ["]", "", "# §0z341's commanders, the first seven facts.",
              "COMMANDERS = ["]
    lines += [f"    {c!r}," for c in sorted(c[:7] for c in commanders)]
    lines += ["]", ""]
    return "\n".join(lines)


def main() -> int:
    if "--fetch" in sys.argv:
        fetch()
    found = census()
    text = render(*found)
    if "--write" in sys.argv:
        with open(OUT, "w") as f:
            f.write(text)
        print(f"wrote {OUT}")
    for name, rows in (("creatures", found[4]), ("commanders", found[5])):
        total = sum(n for n, _r in rows)

        def mean(fact):
            return sum(n * fact(r) for n, r in rows) / total
        print(f"{name}: {len(rows)} read, weighted by decks")
        for what, fact in (
                ("mana value", lambda r: r[0]), ("power", lambda r: r[1]),
                ("toughness", lambda r: r[2]), ("flies", lambda r: r[3]),
                ("blocks fliers", lambda r: r[3] or r[4]),
                ("black", lambda r: r[5]),
                ("taps for mana", lambda r: r[7]),
                ("stays home", lambda r: r[8]),
                *((k, lambda r, k=k: k in r[6])
                  for k in KEYWORDS + MORE_KEYWORDS),
                ("ward", lambda r: r[9] is not None)):
            print(f"  {what:14s} {mean(fact):.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

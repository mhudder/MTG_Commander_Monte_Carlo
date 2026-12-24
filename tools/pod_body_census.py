#!/usr/bin/env python3
"""How much creature does a Commander deck's creature slot buy?

    python -m tools.pod_body_census            # print the census
    python -m tools.pod_body_census --write    # regenerate edhmc/decks/_pod_bodies.py
    python -m tools.pod_body_census --fetch    # refresh the EDHREC deck counts

Two averages over the `TOP_REAL` most-played creatures, each weighted by the
number of decks that play it (§0z342): the power a creature slot attacks
with, and the power a mana buys. Every card's text and numbers are Scryfall's,
its decks EDHREC's (a committed SNAPSHOT, `results/edhrec_pod_census.json`:
only `--fetch` contacts the site). The opponents' creatures themselves are
the cards of their real decks (`tools.pod_deck_census`), which reads each one
with this file's `read`, `more` and `front`.

READ THE CARD'S OWN KEYWORD LINES (`tag_flying.own_keyword`), not Scryfall's
`keywords` array: the array names a keyword the card only grants, or gains
until end of turn (§0z325).

WHAT IS AN APPROXIMATION, SAID: the counts are EDHREC's (decks people post
online); creatures past the cut are not read; a card with a * or no printed
power, or toughness 0 (X, or counters it enters with), is left out.
"""
import json
import re
import sys
import time
import urllib.request

from tools.tag_flying import own_keyword

OUT = "edhmc/decks/_pod_bodies.py"
HEADERS = {"User-Agent": "EDHMC/1.0", "Accept": "application/json"}
TOP_COMMANDERS = 500
TOP_REAL = 4000
SNAPSHOT = "results/edhrec_pod_census.json"
EDHREC = "https://json.edhrec.com/pages/"
# The keywords §0z341 reads. Not collected here or in `MORE_KEYWORDS`:
# hexproof, shroud and protection (nothing of yours is stopped by them yet),
# defender (a utility body already stays home).
KEYWORDS = ("trample", "menace", "deathtouch", "first strike",
            "double strike", "lifelink", "vigilance")

# With ward, §0z343's four.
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


def census() -> list:
    with open(SNAPSHOT) as f:
        snap = json.load(f)
    return played(by_name(snap["creatures"]), snap["creatures"])


def numbers(rows) -> tuple:
    """(the power a creature slot attacks with, 0 for one that stays home;
    the power a mana buys), over [(decks, row)]."""
    return (sum(n * r[1] for n, r in rows if not r[8])
            / sum(n for n, _r in rows),
            sum(n * r[1] for n, r in rows) / sum(n * r[0] for n, r in rows))


def render(rows) -> str:
    swing, power = numbers(rows)
    return '''"""GENERATED by `python -m tools.pod_body_census --write`. Do not hand-edit.

Two averages over the creatures Commander decks play, weighted by the decks
that play each (§0z342).
"""

# The power a creature slot attacks with, 0 for a creature that stays home.
# Read by `opponents`, for creatures an opponent has yet to cast.
MEAN_SWING = %r

# The power a mana buys as a creature. Read by `pod_permanents.worth`.
POWER_PER_MANA = %r
''' % (swing, power)


def main() -> int:
    if "--fetch" in sys.argv:
        fetch()
    rows = census()
    if "--write" in sys.argv:
        with open(OUT, "w") as f:
            f.write(render(rows))
        print(f"wrote {OUT}")
    swing, power = numbers(rows)
    print(f"{len(rows)} creatures read: a slot swings for {swing:.3f}, "
          f"a mana buys {power:.3f} power")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""What artifacts, enchantments and planeswalkers do Commander decks play?

    python -m tools.pod_permanent_census            # print the census
    python -m tools.pod_permanent_census --write    # edhmc/decks/_pod_permanents.py
    python -m tools.pod_permanent_census --fetch    # refresh the EDHREC deck counts

The pod's permanents that are no creature (queue item 62, §0z344), from what
Commander players play, as `pod_body_census` does its creatures: the text from
Scryfall, the decks from EDHREC (a committed SNAPSHOT,
`results/edhrec_pod_permanents.json`; only `--fetch` contacts the site).

A row is one card: (decks that play it, (types, mana value, role, a, b,
indestructible)). `types` is letters: A artifact, E enchantment, P
planeswalker. DECKS_COUNTED is every deck EDHREC counts, so decks /
DECKS_COUNTED is the chance that a random deck has the card.

THE ROLE IS READ OFF THE CARD'S TEXT, the first rule below that fits, and is
what the pod gets from it each turn. A card no rule fits is "other": it costs
its mana, can be destroyed, and does nothing for the pod -- a FLOOR.

  mana      a repeatable {T}: Add, or an Aura that makes a land give more:
            a = net mana a turn (`removal_census.classify_ramp`)
  spent     only sacrifices itself for an effect, or is a Saga: cast and gone
  tax       your creatures cannot attack its controller unless you pay a each
  walker    a = its loyalty
  anthem    its creatures get +a/+b
  equip     one creature gets +a/+b; the cost to equip is in `EQUIP_COST`
  aura      the same, and it is lost with the creature
  treasure  makes a Treasure on a repeating trigger (a = 2 when the trigger
            is each opponent's draw)
  draw      draws a card on a repeating trigger, or for {T}
  drain     you lose a life on a repeating trigger
  tokens    makes an a/b creature on a repeating trigger
"""
import json
import re
import sys
import time
from collections import defaultdict

from tools.pod_body_census import EDHREC, REMINDER, _get, by_name
from tools.removal_census import classify_ramp
from tools.tag_flying import own_keyword

OUT = "edhmc/decks/_pod_permanents.py"
SNAPSHOT = "results/edhrec_pod_permanents.json"
KINDS = {"artifacts": 1800, "enchantments": 1800, "planeswalkers": 300}
LANDS = 1200
BASICS = ("Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes")
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
         "five": 5, "that many": 1, "x": 1}
REPEATS = r"(?:whenever|at the beginning of)[^\n]*"


def fetch() -> None:
    snap, total = {"fetched": time.strftime("%Y-%m-%d")}, 0
    for kind, n in dict(KINDS, lands=LANDS).items():
        page, out = f"top/{kind}.json", {}
        while page and len(out) < 2 * n:
            d = _get(EDHREC + page)
            block = (d if "cardviews" in d
                     else d["container"]["json_dict"]["cardlists"][0])
            for c in block["cardviews"]:
                out[c["name"]] = c["num_decks"]
                total = max(total, c.get("potential_decks", 0))
            page = block.get("more")
            time.sleep(0.2)
        # The list is ranked by recent play: cut on the count itself.
        top = sorted(out.items(), key=lambda x: (-x[1], x[0]))[:n]
        snap[kind] = dict(top)
        print(f"{kind}: {len(top)} of {len(out)}")
    snap["decks"] = total
    with open(SNAPSHOT, "w") as f:
        json.dump(snap, f, indent=0)
    print(f"wrote {SNAPSHOT}: {total} decks")


def front(card) -> dict:
    """The face that is cast from hand: the card, or its first face."""
    faces = card.get("card_faces")
    return dict(card, **faces[0], card_faces=None) if faces else card


def _pump(text):
    m = re.search(r"get[s]? \+(\d+|x)/\+(\d+|x)", text)
    return tuple(1 if v == "x" else int(v) for v in m.groups()) if m else None


def read(card):
    """The row's second half, or None when it is not one of these."""
    f = front(card)
    line = f.get("type_line") or ""
    if "Creature" in line or "Land" in line:
        return None
    types = "".join(k for k, w in (("A", "Artifact"), ("E", "Enchantment"),
                                   ("P", "Planeswalker")) if w in line)
    if not types:
        return None
    raw = f.get("oracle_text") or ""
    text = REMINDER.sub("", raw).lower()
    mv, hardy = int(card["cmc"]), own_keyword(f, "indestructible")

    def row(role, a=0, b=0):
        return (types, mv, role, a, b, hardy)
    if "P" in types:
        n = str(f.get("loyalty") or "")
        return row("walker", int(n) if n.isdigit() else 3)
    if "Saga" in line:
        return row("spent")
    m = re.search(r"can't attack you[^.\n]* unless[^.\n]*pays? \{(\d+|x)\}",
                  text)
    if m:
        return row("tax", 2 if m.group(1) == "x" else int(m.group(1)))
    if "Aura" in line and re.search(r"enchant (land|forest|island|swamp|"
                                    r"mountain|plains)", text):
        return row("mana", 1) if re.search(r"\badds?\b", text) else row("other")
    try:
        ramp = classify_ramp(card["name"], line, raw, float(mv))
    except (ValueError, SystemExit):
        ramp = None
    if ramp and ramp[0] == "rock" and ramp[2] > 0:
        # "doesn't untap during your untap step": the mana comes once and is
        # then bought back (Mana Vault, Basalt Monolith): 1 a turn.
        slow = "doesn't untap during your untap step" in text
        return row("mana", 1 if slow else int(ramp[2]))
    rest = [l for l in text.split("\n") if l.strip()
            and not re.search(r"sacrifice this[^:\n]*:|^when(ever)? [^,]* enters|"
                              r"enters tapped|^flash$", l)]
    if not rest and re.search(r"sacrifice this[^:\n]*:", text):
        return row("spent")
    pump = _pump(text)
    if pump and re.search(r"creatures you control[^.\n]* get \+", text):
        return row("anthem", *pump)
    if "Equipment" in line:
        return row("equip", *(pump or (0, 0)))
    if "Aura" in line and "enchant creature" in text:
        return row("aura", *pump) if pump else row("other")
    if re.search(REPEATS + r"create (a|two|three|x|that many) (tapped )?"
                 r"treasure", text):
        return row("treasure",
                   2 if "whenever an opponent draws" in text else 1)
    if (re.search(REPEATS + r"(you|that player|each player)?( may)? ?draws? "
                  r"(a|two|three|an additional|that many|x) ", text)
            or re.search(r"\{t\}(?![^\n:]*sacrifice)[^\n:]*:[^\n]*draw", text)
            or re.search(r"at the beginning of your[^\n]*choose one or more"
                         r"[\s\S]*draw a card", text)):
        return row("draw", 1)
    m = re.search(REPEATS + r"(?:each opponent|target opponent|an opponent|"
                  r"that player) loses (\d+|x|that much) life", text) \
        or re.search(REPEATS + r"deals? (\d+|x|that much) damage to (?:each "
                     r"opponent|any target|that player|target opponent)", text)
    if m:
        return row("drain", int(m.group(1)) if m.group(1).isdigit() else 1)
    m = re.search(REPEATS + r"creates? [^\n]*?(\d+)/(\d+)[^\n]*creature "
                  r"token", text)
    if m:
        return row("tokens", int(m.group(1)), int(m.group(2)))
    return row("other")


def equip_cost(card) -> int:
    """The mana of its plain equip ability, at most: 0 when it has none."""
    text = REMINDER.sub("", front(card).get("oracle_text") or "")
    m = re.search(r"(?m)^Equip(?:\u2014)? ?((?:\{[^}]+\})+)", text)
    if not m:
        return 0
    return sum(int(s) if s.isdigit() else 1
               for s in re.findall(r"\{([^}]+)\}", m.group(1)))


def census() -> dict:
    with open(SNAPSHOT) as f:
        snap = json.load(f)
    rows, named, equips = defaultdict(int), {}, [0, 0]
    seen = set()
    for kind in KINDS:
        known = {n.split(" // ")[0]: k for n, k in snap[kind].items()}
        for card in by_name(snap[kind]):
            name = card["name"].split(" // ")[0]
            if name in seen or name not in known:
                continue
            if card.get("legalities", {}).get("commander") != "legal":
                continue
            row = read(card)
            if row is None:
                continue
            seen.add(name)
            rows[row] += known[name]
            named[name] = (known[name], row)
            if row[2] == "equip" and row[3]:
                equips[0] += known[name] * equip_cost(card)
                equips[1] += known[name]
    nonbasic = sum(k for n, k in snap["lands"].items()
                   if n not in BASICS and not n.startswith("Snow-Covered"))
    return {"rows": rows, "named": named, "decks": snap["decks"],
            "equip": round(equips[0] / equips[1]),
            "nonbasic": nonbasic / snap["decks"], "fetched": snap["fetched"]}


def render(c) -> str:
    d = c["decks"]
    lines = [
        '"""GENERATED by `python -m tools.pod_permanent_census --write`. '
        "Do not hand-edit.", "",
        "The pod's artifacts, enchantments and planeswalkers (queue item 62,",
        "§0z344): what Commander decks play and how often. The tool's",
        "docstring says what a row and a role are. Read by",
        '`edhmc.pod_permanents`."""', "",
        f"# every deck EDHREC counts, {c['fetched']}",
        f"DECKS_COUNTED = {d}", "",
        "# the usual cost to equip, weighted by decks",
        f"EQUIP_COST = {c['equip']}", "",
        "# nonbasic lands in a random deck",
        f"NONBASIC_LANDS = {c['nonbasic']:.1f}", "",
        "# (decks, (types, mana value, role, a, b, indestructible)); cards "
        "that read",
        "# alike are added together, so a row may be more than one card.",
        "PERMANENTS = ["]
    lines += [f"    {(n, row)!r}," for row, n in
              sorted(c["rows"].items(), key=lambda x: (-x[1], x[0]))]
    return "\n".join(lines + ["]", ""])


def main() -> int:
    if "--fetch" in sys.argv:
        fetch()
    c = census()
    if "--write" in sys.argv:
        with open(OUT, "w") as f:
            f.write(render(c))
        print(f"wrote {OUT}")
    by = defaultdict(list)
    for name, (n, row) in c["named"].items():
        by[row[2]].append((n, name, row))
    print(f"{len(c['named'])} cards, {len(c['rows'])} rows; equip "
          f"{c['equip']}; nonbasic lands {c['nonbasic']:.1f}")
    for role, l in sorted(by.items(), key=lambda x: -sum(y[0] for y in x[1])):
        l.sort(reverse=True)
        t = sum(n for n, _, _ in l)
        print(f"{role:9s}{t / c['decks']:.2f} a deck, mv "
              f"{sum(n * r[1] for n, _, r in l) / t:.2f}: "
              + ", ".join(f"{name} {r[3]}/{r[4]}" for _, name, r in l[:12]))
    return 0


if __name__ == "__main__":
    sys.exit(main())

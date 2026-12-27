#!/usr/bin/env python3
"""The keywords a card PRINTS, with their numbers and costs (§0z393).

    python -m tools.keyword_census --write        # decks/_keywords.py
    python -m tools.keyword_census --check        # is it what it would write
    python -m tools.keyword_census "Clown Car" "Impulsivity"
    python -m tools.keyword_census --count        # how much of the game it reads

`edhmc.keywords` plays them. The text is the card database's (`tools.card_db`,
Scryfall's), so the file is written offline. `specs(row)` is the reading, and
`tools.screen_read` uses the same one for a card in no list, so a keyword that
works there works in a deck.

ONLY A KEYWORD THE CARD HAS. "Creatures you control have exalted" is not one:
a flag must be a whole piece of a line of keywords, and a number or a cost must
follow the keyword at the start of its line. A quoted ability is dropped first.
"""
import re
import sys

from edhmc.keywords import PLAYED
from tools import card_db as DB

OUT = "edhmc/decks/_keywords.py"
X = 3                                        # an X in a cost, as the screen's
REMINDER = re.compile(r"\([^()]*\)")
COST = r"((?:\{[^}]+\})+)"
WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4,
         "five": 5, "six": 6, "seven": 7, "eight": 8}

# "crew 3": a number after the word.
NUMBERS = ("crew", "saddle", "modular", "graft", "fabricate", "afterlife",
           "annihilator", "bushido", "toxic", "poisonous", "vanishing",
           "fading", "bloodthirst", "devour", "tribute", "renown", "mobilize",
           "firebending", "backup", "casualty", "afflict", "soulshift",
           "absorb", "amplify", "dredge")
# "evoke {1}{U}": a cost after the word.
COSTS = ("kicker", "multikicker", "evoke", "dash", "blitz", "warp", "morph",
         "megamorph", "disguise", "unearth", "encore", "embalm", "eternalize",
         "flashback", "buyback", "offspring", "squad", "echo", "madness",
         "foretell", "plot", "scavenge", "outlast", "ninjutsu", "sneak",
         "emerge", "spectacle", "surge", "freerunning", "transmute",
         "replicate", "harmonize", "mayhem", "web-slinging", "level up",
         "cumulative upkeep", "miracle", "commander ninjutsu",
         "bestow", "prowl", "mutate")
# "reinforce 2-{1}{G}": a number, then a cost.
BOTH = ("suspend", "impending", "reinforce", "awaken")
FLAGS = ("exalted", "prowess", "battle cry", "melee", "myriad", "mentor",
         "training", "dethrone", "evolve", "extort", "persist", "undying",
         "riot", "unleash", "convoke", "improvise", "delve", "undaunted",
         "cascade", "storm", "exploit", "living weapon", "for mirrodin!",
         "job select", "infect", "wither", "fear", "intimidate", "shadow",
         "horsemanship", "skulk", "decayed", "split second", "enlist",
         "flanking", "ravenous", "sunburst", "demonstrate", "conspire",
         "rebound", "retrace", "jump-start", "bargain", "flash", "station",
         "start your engines!", "ascend", "forestwalk", "islandwalk",
         "swampwalk", "mountainwalk", "plainswalk", "defender", "haste",
         "living metal", "gravestorm", "cipher", "umbra armor")
AFFINITY = {"artifacts": "Artifact", "enchantments": "Enchantment",
            "creatures": "Creature", "lands": "Land", "plains": "kin:Plains",
            "islands": "kin:Island", "swamps": "kin:Swamp",
            "mountains": "kin:Mountain", "forests": "kin:Forest",
            "tokens": "token", "equipment": "kin:Equipment"}


def cost(text) -> dict:
    """{pips} of a printed cost: a hybrid is its first colour, X is `X`."""
    out = {}
    for s in re.findall(r"\{([^}]+)\}", text.upper()):
        if s == "X":
            out["gen"] = out.get("gen", 0) + X
        elif s.isdigit():
            if int(s):
                out["gen"] = out.get("gen", 0) + int(s)
        else:
            c = next((k for k in s if k in "WUBRGC"), None)
            if c:
                out[c] = out.get(c, 0) + 1
    return out


def _dash(line):
    return re.sub(r" *[\u2014\u2013] *", " - ", line)


def face_specs(text, kw) -> dict:
    """{keyword: its number, cost or count} of one face's text."""
    out, has = {}, {k.lower() for k in kw}
    text = REMINDER.sub("", text)
    text = re.sub(r'"[^"]*"', '""', text)
    lines = [_dash(l).strip().rstrip(".") for l in text.split("\n")]
    for line in lines:
        low = line.lower()
        pieces = [p.strip() for p in re.split(r"[,;] ", low)]
        if all(len(p.split()) <= 6 and not p.startswith(("when", "at the"))
               for p in pieces):
            for p in pieces:
                if p in FLAGS:
                    out[p] = out.get(p, 0) + 1
        for k in NUMBERS:
            for p in pieces:
                m = re.match(rf"{k} (\d+)$", p)
                if m:
                    out[k] = out.get(k, 0) + int(m[1])
        for k in BOTH:
            m = re.match(rf"{k} (\d+) ?- ?{COST}$", low)
            if m:
                out[k] = (int(m[1]), cost(m[2]))
        for k in COSTS:
            m = re.match(rf"{re.escape(k)}(?: ?-)? ?{COST}"
                         rf"(?: and/or {COST})?$", low)
            if m:
                out[k] = cost(m[1])
        m = re.match(rf"emerge from artifact {COST}$", low)
        if m:
            out["emerge"] = cost(m[1])
        m = re.match(rf"escape ?- ?{COST}, exile (\w+) other cards", low)
        if m and m[2] in WORDS:
            out["escape"] = (cost(m[1]), WORDS[m[2]])
        m = re.search(r"if (?:~|this \w+|it) was kicked, it enters with (\w+) "
                      r"(?:additional )?\+1/\+1 counter", low)
        if m and m[1] in WORDS:
            out["kicked counters"] = WORDS[m[1]]
        m = re.match(r"affinity for ([\w -]+)$", low)
        if m:
            word = m[1]
            out["affinity"] = AFFINITY.get(
                word, "kin:" + re.sub(r"ves$", "f", word).rstrip("s").title())
        m = re.match(rf"prototype {COST} - (\d+)/(\d+)$", low)
        if m:
            out["prototype"] = (cost(m[1]), int(m[2]), int(m[3]))
        for k in ("monstrosity", "adapt"):
            m = re.match(rf"{COST}: {k} (\d+)", low)
            if m:
                out[k] = (int(m[2]), cost(m[1]))
        m = re.match(rf"renew - {COST}, exile this card from your graveyard: "
                     r"put (\w+) \+1/\+1 counters? on", low)
        if m and m[2] in WORDS:
            out["renew"] = (WORDS[m[2]], cost(m[1]))
        m = re.match(r"champion an? ([\w ]+)$", low)
        if m:
            out["champion"] = AFFINITY.get(m[1] + "s",
                                           "kin:" + m[1].split(" or ")[0]
                                           .title())
        m = re.match(rf"bloodrush - {COST}, discard this card: target attack"
                     r"ing creature gets \+(\d+)/\+(\d+)", low)
        if m:
            out["bloodrush"] = (cost(m[1]), int(m[2]), int(m[3]))
        m = re.match(rf"{COST}: regenerate (?:~|this creature)$", low)
        if m:
            out["regenerate"] = cost(m[1])
    if "level up" in out:
        out["levels"] = _levels(lines)
    if "station" in out:
        m = [re.match(r"(\d+)\+ \| (.*)", l) for l in lines]
        at = [(int(a[1]), a[2].lower()) for a in m if a]
        out["station"] = max((n for n, _t in at), default=0)
        if any("flying" in t for _n, t in at):
            out["station flies"] = 1
    # A name nobody plays yet is not written: a tag nothing reads (§0z12).
    return {k: v for k, v in out.items()
            if k in PLAYED and (k in ("levels", "station flies", "affinity",
                                      "kicked counters")
                                or not has or _said(k, has))}


def _said(k, has) -> bool:
    """Scryfall says so too -- the second reader of the same line."""
    return any(k == h or h.startswith(k) or k.startswith(h) for h in has)


def _levels(lines) -> tuple:
    """((level, power, toughness, keywords), ...) of a leveler."""
    out, at = [], None
    for l in lines:
        m = re.match(r"LEVEL (\d+)", l)
        if m:
            at = int(m[1])
            continue
        m = re.match(r"(\d+)/(\d+)$", l)
        if m and at is not None:
            out.append((at, int(m[1]), int(m[2])))
    return tuple(out)


def specs(row) -> dict:
    """{face name: {keyword: value}} of a database row, faces with none left
    out."""
    out = {}
    names, texts = row["name"].split(" // "), row["text"].split(" // ")
    if len(texts) != len(names):
        texts = [row["text"]] + [""] * (len(names) - 1)
    for name, text in zip(names, texts):
        got = face_specs(text, row["kw"])
        if got:
            out[name] = got
    return out


def census() -> tuple:
    """({name: specs}, {front name: back name}) of every card in a list or a
    ledger's catalog."""
    from tools.card_known import index
    cards, backs = {}, {}
    for name in sorted(index()[0]):
        row = DB.find(name)
        if row is None:
            continue
        got = specs(row)
        names = row["name"].split(" // ")
        cards.update(got)
        if got and len(names) > 1:
            backs[names[0]] = names[1]
            if names[0] in got:              # the engines' names for it
                cards[row["name"]] = got[names[0]]
    return cards, backs


def render(cards, backs) -> str:
    out = ['"""GENERATED by tools/keyword_census.py -- do not edit by hand.',
           "", "Every keyword `edhmc.keywords` plays, on every card named in "
           "a list or a", "ledger: {card: {keyword: number, cost or count}}. "
           "Regenerate with", "`python -m tools.keyword_census --write` after "
           "adding a card.", '"""', "", "KEYWORDS = {"]
    out += [f"    {n!r}: {dict(sorted(s.items()))!r}," for n, s in
            sorted(cards.items())]
    out += ["}", "", "# The front face's name -> the back's, where either "
            "has one.", "BACKS = {"]
    out += [f"    {a!r}: {b!r}," for a, b in sorted(backs.items())]
    return "\n".join(out + ["}", ""])


def main() -> int:
    args = sys.argv[1:]
    if "--count" in args:
        from collections import Counter
        n = Counter(k for r in DB.load().values()
                    for s in specs(r).values() for k in s)
        said = Counter(k.lower() for r in DB.load().values() for k in r["kw"])
        for k, v in n.most_common():
            print(f"{k:22s} {v:5d} read, {said.get(k, 0):5d} named")
        print(len(n), "keywords")
        return 0
    if "--write" in args or "--check" in args:
        text = render(*census())
        if "--write" in args:
            with open(OUT, "w") as f:
                f.write(text)
            print(f"wrote {OUT}")
            return 0
        with open(OUT) as f:
            same = f.read() == text
        print(f"{OUT} is", "current" if same else "STALE: --write it")
        return 0 if same else 1
    for name in args:
        print(name, specs(DB.find(name)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

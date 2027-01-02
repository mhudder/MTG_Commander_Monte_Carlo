#!/usr/bin/env python3
"""Is every line of every card's text played? One mark a line (§0z400).

    python -m tools.text_check                  # every active deck: counts, faults
    python -m tools.text_check --deck azusa --list      # its marks, card by card
    python -m tools.text_check --card "Skullclamp"      # one card, in every deck
    python -m tools.text_check --todo azusa     # the lines nobody has marked

A card's text (`tools.card_db`'s snapshot) is cut into sentences, reminder text
aside, and every one must be ONE of:

  proved     by this file, from data: a keyword line, "{T}: Add {G}.", "enters
             tapped". Never written down; `auto` holds the rules.
  played     by a LINE OF CODE that runs when the text does something:
             [text, "played", "karlov.wear_step", "g.m[\\"equips_worn\\"] += 1"].
             The def must exist and the snippet be on exactly one line of it, so
             a rewrite that loses the rule fails here.
  data       by a field of the Card: [text, "data", "lifegain", "4.0"]
  part of    another line of the same card, played with it: [text, "part of",
             "<start of that line>"]
  left out   on purpose, with the reason: [text, "left out", KIND, "why"].
             KIND is one of `KINDS`.
  missing    [text, "missing", "what is not played"]: a FAULT.

A line with no mark, a mark whose text the card no longer has and a mark that
does not resolve are faults too. `faults(deck)` is what `check_docs` and
`tests.test_text_check` hold at none, and `refuse(deck, names)` stops
`tools.ablation` and `tools.candidates` measuring a card that has one: text
nobody wrote was a quarter of what §0z399 found, most of it on cards that were
then cut for doing nothing.

The marks are `tools/text_marks/<deck>.json`, one line each, by hand. WHAT THIS
CANNOT SEE: whether the line plays the text RIGHT. `tools.job_report` runs the
games and says which of these lines never ran, or ran without the card.
"""
import argparse
import ast
import functools
import json
import os
import re
import sys

HERE = os.path.join("tools", "text_marks")
KINDS = {
    "never": "it cannot come up in these games",
    "pod": "it needs more of an opponent than the pod model has",
    "choice": "the pilot may, and never would",
    "small": "it comes up, and is worth next to nothing",
    "gap": "it would matter and is not modelled: the row is a floor",
}
MARKS = ("played", "data", "part of", "left out", "missing")


# ---- the text ----------------------------------------------------------------

def lines_of(text) -> list:
    """The sentences of a card's text, reminder text and " // " aside."""
    text = re.sub(r"\([^()]*\)", "", text or "").replace(" // ", "\n")
    text = re.sub(r"^// ", "", text, flags=re.M)
    out = []
    for p in re.split(r"(?<=[.!])\s+|(?<=[.!][\"'”])\s+|\n+", text):
        p = p.strip()
        if p and p not in out:                 # a line printed twice is one
            out.append(p)
    return out


@functools.lru_cache(None)
def card_rows():
    from tools import card_db as DB
    return DB.load()


def row(name):
    from tools import card_db as DB
    return DB.find(name, card_rows())


# ---- proved from data --------------------------------------------------------

def _sets():
    from edhmc.decks import _evasion as EV
    return {"flying": EV.FLYING, "menace": EV.MENACE, "trample": EV.TRAMPLE,
            "deathtouch": EV.DEATHTOUCH, "indestructible": EV.INDESTRUCTIBLE,
            "defender": EV.DEFENDER, "hexproof": EV.HEXPROOF,
            "vigilance": EV.VIGILANCE, "first strike": EV.FIRST_STRIKE,
            "double strike": EV.DOUBLE_STRIKE, "reach": EV.REACH}


FIELDS = ("flying", "indestructible", "haste", "lifelink")
NUMBER = {"one": 1, "two": 2, "three": 3}


def _in(name, names) -> bool:
    return name in names or name.split(" // ")[0] in names \
        or any(name in n.split(" // ") for n in names)


def _keyword(word, card, deck):
    """Does the data give `card` this keyword? None if it is not one."""
    from edhmc import keywords as KW
    from edhmc.decks import _evasion as EV
    from edhmc.decks._keywords import KEYWORDS
    w = word.lower().strip(" .")
    if w in FIELDS and getattr(card, w):
        return True
    sets = _sets()
    if w in sets:
        return _in(card.name, sets[w])
    if w in FIELDS:
        return False
    if w == "shroud":
        return None
    if w.startswith("ward"):
        return _in(card.name, EV.WARD) or None
    if w.startswith("cycling") or re.match(r"\w+cycling \{", w):
        return _in(card.name, EV.CYCLING)
    if w.startswith("protection from"):
        return _in(card.name, EV.PROTECTION_FROM) or None
    if w.startswith("flashback"):
        return _in(card.name, EV.FLASHBACK) or _in(card.name, KEYWORDS) or None
    if w == "rebound":
        return _in(card.name, EV.REBOUND) or _in(card.name, KEYWORDS)
    head = re.split(r"[ —]*(?:\{|\d|—)", w)[0].strip()
    if head in KW.PLAYED:
        mine = {**KEYWORDS.get(card.name, {}),
                **KEYWORDS.get(card.name.split(" // ")[0], {})}
        return head in mine or None
    return None


def _mana(text, card, deck):
    m = re.fullmatch(r"\{T\}: Add (.+)\.", text)
    if not m:
        return None
    what = m.group(1)
    any_ = re.fullmatch(r"(one|two|three) mana of any color"
                        r"(?: in your commander's color identity)?", what)
    if any_:
        n, colours = NUMBER[any_.group(1)], None
    elif re.fullmatch(r"[{}WUBRGC/, or]+", what):
        opts = re.split(r",? or |, ", what)
        pips = [re.findall(r"\{(\w)\}", o) for o in opts]
        n = max(map(len, pips))
        colours = {c for p in pips for c in p}
    else:
        return None
    if card.is_land:
        if n > 1:
            return None                       # a second mana is somebody's code
        if colours is None:                   # every colour the deck has
            from edhmc.registry import DECKS
            return DECKS[deck].identity <= card.produces
        if colours == {"C"} and "C" not in card.produces:
            # it pays what any colour pays, unless something costs {C}
            return None if _colourless_cost(deck) else bool(card.produces)
        return colours <= card.produces or _face(colours, card)
    if card.mana_ability is None:
        return None
    have, cols = card.mana_ability
    if colours == {"C"} and have == n and not _colourless_cost(deck):
        return True
    if have != n:
        return None
    return len(cols) >= 2 if colours is None else bool(colours & cols)


@functools.lru_cache(None)
def _colourless_cost(deck) -> bool:
    return any("C" in c.cost for c in deck_cards(deck).values())


def _face(colours, card) -> bool:
    return bool(card.land_face) and colours <= set(card.land_face[0])


def auto(text, card, deck):
    """The proof of `text` from data; False where the data is wrong; None
    where it is somebody's to mark."""
    from edhmc.decks import _evasion as EV
    name, rules = card.name, EV.LAND_RULES
    if not card.is_land or not re.match(r"Whenever|When", text):
        words = [w for w in re.split(r"[,;] ", text)]
        got = [_keyword(w, card, deck) for w in words]
        if got and all(got):
            return "keyword data"
        if any(g is False for g in got) and all(g is not None for g in got):
            # a back face's keyword is its engine's to give
            return None if " // " in row(name)["text"] else False
    mana = _mana(text, card, deck)
    if mana is not None:
        return "mana data" if mana else False
    if re.fullmatch(r"This \w+ enters tapped\.", text):
        r = next((v for k, v in rules.items() if _in(name, {k})), {})
        if card.tapped or r.get("etb", ("",))[0] == "tapped" \
                or (card.land_face and card.land_face[1]):
            return "enters-tapped data"
        return None if not card.is_land else False
    if card.is_land and re.match(r"(This land enters tapped unless|As this land "
                                 r"enters, you may pay|If you don't, )", text):
        r = next((v for k, v in rules.items() if _in(name, {k})), {})
        if "etb" in r and r["etb"][0] != "tapped":
            return "land rule data"
        return None
    if text == "This spell can't be countered.":
        return "uncounterable data" if _in(name, EV.UNCOUNTERABLE) else False
    if text == "You have no maximum hand size.":
        return "hand-size data" if _in(name, EV.NO_MAX_HAND_SIZE) else False
    return None


# ---- the code ----------------------------------------------------------------

@functools.lru_cache(None)
def defs_of(module) -> dict:
    """{qualname: (first line, last line)} of `edhmc/<module>.py`."""
    path = os.path.join("edhmc", *module.split(".")) + ".py"
    out = {}

    def walk(node, prefix):
        for n in ast.iter_child_nodes(node):
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                q = f"{prefix}{n.name}"
                out[q] = (n.lineno, n.end_lineno)
                walk(n, q + ".")
            else:
                walk(n, prefix)
    walk(ast.parse(open(path).read()), "")
    return out


@functools.lru_cache(None)
def source(module) -> list:
    return open(os.path.join("edhmc", *module.split(".")) + ".py").read().split("\n")


def _flat(s) -> str:
    return re.sub(r"\s+", " ", s).strip()


def locate(where, snippet):
    """(path, line) of a played mark; raises LookupError saying what is wrong."""
    module, _, qual = where.partition(".")
    if not os.path.exists(os.path.join("edhmc", module + ".py")):
        raise LookupError(f"no module edhmc/{module}.py")
    if qual not in defs_of(module):
        raise LookupError(f"no def {qual} in {module}")
    lo, hi = defs_of(module)[qual]
    want = _flat(snippet)
    if len(want) < 6:
        raise LookupError(f"the snippet {snippet!r} is too short to mean a line")
    hits = [i for i in range(lo, hi + 1)
            if want in _flat(source(module)[i - 1].split("  # ")[0])]
    if len(hits) != 1:
        raise LookupError(f"{where}: {len(hits)} lines hold {snippet!r}")
    if source(module)[hits[0] - 1].strip().startswith("#"):
        raise LookupError(f"{where}: {snippet!r} is a comment")
    return os.path.join("edhmc", module + ".py"), hits[0]


# ---- the marks ---------------------------------------------------------------

def path_of(deck) -> str:
    return os.path.join(HERE, deck + ".json")


def load(deck) -> dict:
    """{card: [[text, mark, ...], ...]}, {} for a deck nobody has marked."""
    p = path_of(deck)
    return json.load(open(p)) if os.path.exists(p) else {}


def save(deck, marks) -> None:
    """One mark a line, cards in order: a diff reads as cards."""
    out = []
    for name in sorted(marks):
        body = ",\n".join("  " + json.dumps(m, ensure_ascii=False)
                          for m in marks[name])
        out.append(f" {json.dumps(name, ensure_ascii=False)}: [\n{body}]")
    with open(path_of(deck), "w") as f:
        f.write("{\n" + ",\n".join(out) + "\n}\n")


@functools.lru_cache(None)
def deck_cards(deck) -> dict:
    """{name: Card}: the staged list, its commander, and what the ledger could
    put in it that somebody has marked."""
    from edhmc.pending import build_pending
    cards, cmd = build_pending(deck)
    return {c.name: c for c in [*cards, cmd]}


def fault_of(mark, card, texts):
    """What is wrong with one mark, or None."""
    if len(mark) < 3 or mark[1] not in MARKS:
        return f"not a mark: {mark!r}"
    text, kind, *rest = mark
    if text not in texts:
        return f"the card has no line {text!r}"
    if kind == "missing":
        return f"MISSING {text!r}: {rest[0]}"
    if kind == "left out":
        if rest[0] not in KINDS:
            return f"{text!r}: left out for {rest[0]!r}, not one of {list(KINDS)}"
        if len(rest) < 2 or len(rest[1]) < 15:
            return f"{text!r}: left out and does not say why"
    elif kind == "part of":
        if not any(t.startswith(rest[0]) and t != text for t in texts):
            return f"{text!r}: part of no line that starts {rest[0]!r}"
    elif kind == "data":
        if len(rest) < 2 or not hasattr(card, rest[0]):
            return f"{text!r}: Card has no field {rest[0]!r}"
        if repr(getattr(card, rest[0])) != rest[1]:
            return (f"{text!r}: {rest[0]} is {getattr(card, rest[0])!r}, "
                    f"not {rest[1]}")
    elif kind == "played":
        if len(rest) < 2:
            return f"{text!r}: played by which line of {rest[0]}?"
        try:
            locate(rest[0], rest[1])
        except LookupError as e:
            return f"{text!r}: {e}"
    return None


def card_faults(card, marks, deck) -> list:
    r = row(card.name)
    if r is None:
        return ["not in tools.card_db's snapshot: `--fetch` it"]
    texts = lines_of(r["text"])
    mine = {m[0]: m for m in marks}
    out = []
    if len(mine) != len(marks):
        out.append("one line is marked twice")
    for m in marks:
        f = fault_of(m, card, texts)
        if f:
            out.append(f)
    heads = {m[0]: m for m in marks if m[1] == "part of"}
    for t in texts:
        if t in mine:
            continue
        a = auto(t, card, deck)
        if a is False:
            out.append(f"the data does not give it {t!r}")
        elif a is None:
            out.append(f"UNMARKED {t!r}")
    for t, m in heads.items():                 # not a circle of "part of"s
        host = next((x for x in texts if x.startswith(m[2]) and x != t), None)
        if host in heads:
            out.append(f"{t!r}: part of {host!r}, itself part of another")
    return out


def faults(deck, names=None) -> dict:
    """{card: [what is wrong]} for the staged list, or for `names` of it."""
    marks, out = load(deck), {}
    for name, card in deck_cards(deck).items():
        if names is not None and name not in names:
            continue
        f = card_faults(card, marks.get(name, []), deck)
        if f:
            out[name] = f
    return out


# ---- one card, two decks -------------------------------------------------------

APART = os.path.join("tools", "text_apart.json")


def decks_marked() -> list:
    from tools.check_games import active
    return [d for d in active() if os.path.exists(path_of(d))]


def apart(marks=None) -> dict:
    """{(card, line): {deck: how}}: a card line two decks both play that is not
    the same def in both, or is played in one and left out of the other. Code
    written twice is two rules sooner or later (§0z402: 52 such lines, a third
    of them already different)."""
    marks = marks or {d: load(d) for d in decks_marked()}
    seen = {}
    for deck, cards in marks.items():
        mine = deck_cards(deck)
        for name, lines in cards.items():
            if name not in mine:
                continue
            for text, kind, *rest in lines:
                if kind in ("played", "left out"):
                    seen.setdefault((name, text), {})[deck] = (
                        rest[0] if kind == "played" else "left out")
    return {k: v for k, v in sorted(seen.items()) if len(set(v.values())) > 1}


def apart_faults(marks=None, reasons=None) -> list:
    """Every line of `apart` has its reason in `APART` ({card: {line: why}}),
    and every reason a line that still is."""
    found = apart(marks)
    if reasons is None:
        reasons = json.load(open(APART))
    said = {(c, t): w for c, lines in reasons.items() for t, w in lines.items()}
    out = [f"{c}: {t!r} is {v} and nothing says why (share it, or give the "
           f"reason in {APART})" for (c, t), v in found.items()
           if len(said.get((c, t), "")) < 15]
    out += [f"{c}: {t!r} has a reason in {APART} and is one rule now"
            for c, t in sorted(said) if (c, t) not in found]
    return out


def refuse(deck, cards=()) -> None:
    """Stop before measuring a card whose text is not covered: `cards` (what is
    to be measured, `Card`s) against `deck`'s marks."""
    marks = load(deck)
    if not marks:                              # a deck out of the scope: say so
        print(f"  NOTE: {deck} has no text marks (tools.text_check)",
              file=sys.stderr)
        return
    bad = {c.name: f for c in cards
           if (f := card_faults(c, marks.get(c.name, []), deck))}
    if bad:
        raise SystemExit(
            f"\n{len(bad)} card(s) of {deck} have text no rule plays and nobody "
            f"left out on purpose (§0z400):\n"
            + "".join(f"    {n}: {x}\n" for n, f in bad.items() for x in f)
            + f"Mark each line in {path_of(deck)}; `python -m tools.text_check "
              f"--help` has the forms.")


# ---- the reader's side -------------------------------------------------------

def names_it(name, deck) -> list:
    """The defs a deck's engine and the shared files name the card in."""
    from tools import where as WH
    from tools.triage import engine_files
    mine = {str(p) for p in engine_files(deck)}
    out = []
    for (path, q), at in sorted(WH.card_hits(name.split(" // ")[0]).items()):
        if path in mine:
            out.append(f"{os.path.basename(path)[:-3]}.{q}  lines "
                       + ", ".join(map(str, at)))
    return out


def todo(deck, names=None) -> None:
    from tools import card_notes as CN
    partly = CN.PARTLY_MODELLED.get(deck, {})
    blind = CN.KNOWN_BLIND.get(deck, {})
    marks = load(deck)
    for name, card in sorted(deck_cards(deck).items()):
        if names and name not in names:
            continue
        have = {m[0] for m in marks.get(name, [])}
        left = [t for t in lines_of(row(name)["text"])
                if t not in have and not auto(t, card, deck)]
        if not left:
            continue
        r = row(name)
        print(f"\n### {name}  {r['cost']}  {r['type']}"
              + (f"  {r['power']}/{r['toughness']}" if r.get("power") else ""))
        for t in left:
            print(f"  - {t}")
        extra = {f: getattr(card, f) for f in
                 ("script", "mana_ability", "treasures", "pod_damage", "discards",
                  "land_face", "lifegain", "drain", "tokens", "tags", "alt_costs",
                  "x_pips") if getattr(card, f)}
        if extra:
            print(f"  card: {extra}")
        for note, kind in ((partly, "PARTLY"), (blind, "BLIND")):
            if name in note:
                why = note[name] if isinstance(note, dict) else ""
                print(f"  {kind} on record: {str(why)[:400]}")
        for w in names_it(name, deck):
            print(f"  named in {w}")


def counts(deck) -> dict:
    marks, out = load(deck), dict.fromkeys(("proved", *MARKS, "unmarked"), 0)
    for name, card in deck_cards(deck).items():
        mine = {m[0]: m[1] for m in marks.get(name, [])}
        for t in lines_of(row(name)["text"]):
            out[mine.get(t) or ("proved" if auto(t, card, deck)
                                else "unmarked")] += 1
    return out


def show(deck, name) -> None:
    card = deck_cards(deck)[name]
    mine = {m[0]: m for m in load(deck).get(name, [])}
    print(f"\n{name}  ({deck})")
    for t in lines_of(row(name)["text"]):
        m = mine.get(t)
        got = f"{m[1]}: {' | '.join(m[2:])}" if m else (
            auto(t, card, deck) or "UNMARKED")
        print(f"  {t}\n      {got}")


def main(argv=None) -> int:
    from tools.check_games import active
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--deck")
    ap.add_argument("--card")
    ap.add_argument("--todo")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--quiet", action="store_true", help="counts only")
    a = ap.parse_args(argv)
    if a.todo:
        todo(a.todo, {a.card} if a.card else None)
        return 0
    decks = [a.deck] if a.deck else active()
    if a.card or a.list:
        for d in decks:
            for n in sorted(deck_cards(d)):
                if not a.card or n == a.card:
                    show(d, n)
        return 0
    bad = 0
    for d in decks:
        f, c = faults(d), counts(d)
        bad += sum(map(len, f.values()))
        print(f"{d:<11}" + "  ".join(f"{k} {v}" for k, v in c.items() if v))
        if not a.quiet:
            for n, xs in sorted(f.items()):
                for x in xs:
                    print(f"    {n}: {x}")
    print(f"{bad} fault(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""The offline card database (`tools.card_db`): what a row says and which rows
a question gets (§0z389). Reads the committed snapshot; no network.

    python -m tests.test_card_db
    python -m tests.test_card_db --mutate   # 5 mutations, exact sets

CASES
  A  the snapshot: a date, the count it says, every tag in `TAGS` on a card,
     every active deck's commander page
  B  a row: two faces joined, one card printed on both sides read once, the
     cheapest dollar price, no price
  C  a deck's rows are in its commander's colours and not in its list, by
     whole name or front face
  D  the filters: price, mana value, tag, type, text, Game Changers
  E  a card is found by either face, in any case
  F  every card of every list is in the snapshot, but basics' copies

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a card of two faces is its first            -> B
  a deck is every colour                      -> C
  a deck's list is empty                      -> C
  every row is kept                           -> D
  only whole names                            -> E, F (F was added after the
    run: a list may name a card by one face, Darkbore Pathway)
"""
import argparse
import sys

import tools.card_db as DB
from edhmc.pending import build_pending
from edhmc.registry import ACTIVE

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
BASE = {"color_identity": ["B"], "cmc": 2.0, "keywords": [], "type_line": "X",
        "prices": {"usd": "2.50", "usd_foil": "0.75", "eur": "0.01"}}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def ask(**kw):
    a = dict(text=[], tag=[], type=None, mv=None, max=None, no_gc=False)
    return argparse.Namespace(**{**a, **kw})


def run_cases():
    PASS.clear()
    FAIL.clear()
    cards, h = DB.load(), DB.head()

    on = {t for r in cards.values() for t in r.get("tags", ())}
    check("A the snapshot", (len(cards) == h["cards"] > 30000,
                             set(DB.TAGS) ^ on, set(DB.TAGS) ^ set(h["tags"]),
                             [d for d in ACTIVE if not h["commanders"].get(d)],
                             len(h["scryfall"])), (True, set(), set(), [], 10))

    side = [{"mana_cost": "{B}", "oracle_text": "one", "power": "2",
             "toughness": "1"}, {"mana_cost": "", "oracle_text": "two"}]
    two = DB.row_of({**BASE, "name": "A // B", "card_faces": side})
    same = {k: v for k, v in BASE.items() if k not in ("cmc", "type_line")}
    rev = DB.row_of({**same, "name": "C // C", "layout": "reversible_card",
                     "card_faces": [{"name": "C", "cmc": 3.0, "type_line": "Y",
                                     "mana_cost": "{3}",
                                     "oracle_text": "three"}] * 2})
    none = DB.row_of({**BASE, "name": "D", "mana_cost": "", "oracle_text": "",
                      "prices": {"usd": None}})
    check("B a row", [(two["text"], two["cost"], two["power"], two["usd"]),
                      (rev["name"], rev["mv"], rev["text"]), none["usd"]],
          [("one // two", "{B} // ", "2", 0.75), ("C", 3.0, "three"), None])

    got = []
    for d in ("azusa", "shilgengar"):
        rows, cmd = DB.for_deck(d), DB.find(DB.commanders()[d].name)
        mine = {c.name.split(" // ")[0] for c in build_pending(d)[0]}
        got.append((sorted(set("".join(r["ci"] for r in rows))),
                    len(rows) > 5000,
                    [r["name"] for r in rows
                     if r["name"].split(" // ")[0] in mine]))
        assert cmd
    check("C a deck's rows", got, [(["G"], True, []), (["B", "W"], True, [])])

    ring, cobra = DB.find("The One Ring"), DB.find("Lotus Cobra")
    got = [(DB.keep(ring, a), DB.keep(cobra, a)) for a in (
        ask(max=30.0), ask(mv="2"), ask(mv="3-5"), ask(tag=["landfall"]),
        ask(type="creature"), ask(text=["burden counter"]), ask(no_gc=True))]
    check("D the filters", got, [
        (False, True), (False, True), (True, False), (False, True),
        (False, True), (True, False), (False, True)])

    want = "Voldaren Bloodcaster // Bloodbat Summoner"
    check("E found by a face", [(DB.find(n) or {}).get("name") for n in (
        "bloodbat summoner", "Voldaren Bloodcaster", "No Such Card")],
        [want, want, None])

    lost = sorted({c.name for d in ACTIVE for c in build_pending(d)[0]
                   if DB.find(c.name) is None})
    check("F every list is in it", lost, [])
    return set(FAIL)


def main():
    if not MUTATE:
        print("the card database (§0z389)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    row_of = DB.row_of
    muts = {
        "a card of two faces is its first": ({"B"}, "row_of", lambda c: row_of(
            {**c, **(c.get("card_faces") or [{}])[0], "card_faces": None})),
        "a deck is every colour": ({"C"}, "identity", lambda d: set("WUBRG")),
        "a deck's list is empty": ({"C"}, "in_list", lambda d: set()),
        "every row is kept": ({"D"}, "keep", lambda r, a: True),
        "only whole names": ({"E", "F"}, "find", lambda n, cards=None:
                             DB.load().get(n)),
    }
    bad = 0
    for label, (want, name, fake) in muts.items():
        print(f"-- {label}")
        real = getattr(DB, name)
        setattr(DB, name, fake)
        try:
            broke = run_cases()
        finally:
            setattr(DB, name, real)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

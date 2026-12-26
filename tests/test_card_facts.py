#!/usr/bin/env python3
"""Combos, rulings and theme popularity beside the card database (§0z392).
Reads the committed snapshots; no network.

    python -m tests.test_card_facts
    python -m tests.test_card_facts --mutate

CASES
  A  the snapshots: a date, the counts they say, every colour identity, a
     combo for every active deck's colours
  B  a deck's combos: whole in the list; one card away, with the card named;
     never one outside its colours
  C  a combo's row is its page's: cards, decks, what it gives
  D  rulings: a card's, none for a card that has none, None for one never
     asked about
  E  every card of every staged list has been asked about its rulings
  F  a card on two theme pages keeps the theme that plays it more; one
     printed with two faces is found by its front
  G  `played`: the commander's own page before a theme's, before rank alone
  H  the combos the repo's engines know (§0z389's scan) are in the snapshot:
     Exquisite Blood with Sanguine Bond is in karlov's list

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  every colour is inside every deck           -> B
  a combo with nothing in the list counts     -> B, H
  a theme's rate is not compared              -> F
  a theme counts as the commander's page      -> G
"""
import sys

from edhmc.pending import build_pending
from edhmc.registry import ACTIVE
from tools import card_db as DB
from tools import card_facts as CF

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def view(name, n, of, syn=0.1):
    return {"name": name, "num_decks": n, "potential_decks": of,
            "synergy": syn}


def page(*views):
    return {"container": {"json_dict": {"cardlists": [{"cardviews": views}]}}}


def run_cases():
    PASS.clear()
    FAIL.clear()
    (ch, rows), (rh, ruled) = CF._read(CF.COMBOS), CF._read(CF.RULINGS)
    check("A the snapshots", (
        ch["combos"] == len(rows) > 20000, len(ch["identities"]),
        rh["cards"] == len(ruled) > 5000,
        rh["rulings"] == sum(len(r["rulings"]) for r in ruled),
        [d for d in ACTIVE if not any(
            set(r["ci"]) <= DB.identity(d) for r in rows)]),
        (True, 32, True, True, []))

    toy = [{"cards": c, "ci": ci, "decks": 9, "gives": [], "href": "/x"}
           for c, ci in ((["One", "Two"], "W"), (["One", "Six"], "WB"),
                         (["One", "Two", "Red"], "RW"), (["Six", "Ten"], ""))]
    toy.append(dict(toy[0], href="/again"))            # the same cards twice
    have = {"One", "Two"}
    check("B whole, and one card away, inside the colours", (
        [r["cards"] for r, _g in CF.combos(have, "WB", 0, toy)],
        [(r["cards"], g) for r, g in CF.combos(have, "WB", 1, toy)]),
        ([["One", "Two"]], [(["One", "Six"], ["Six"])]))

    entry = {"href": "/combos/x/1-2", "cardviews": [{"name": "One"},
                                                    {"name": "Two"}],
             "combo": {"count": 7, "results": ["Infinite mana"],
                       "nonCardPrerequisiteCount": 1}}
    check("C a combo's row", CF.combo_of(entry, "W"), {
        "cards": ["One", "Two"], "ci": "W", "decks": 7,
        "gives": ["Infinite mana"], "href": "/combos/x/1-2", "also": 1})

    ds = CF.rulings("Doubling Season")
    check("D rulings, none, and never asked", (
        any("planeswalker" in t.lower() for _d, t in ds),
        CF.rulings("Forest") is not None, CF.rulings("No Such Card")),
        (True, True, None))

    asked = {p for r in ruled for p in (r["name"], *r["name"].split(" // "))}
    check("E every card of every list was asked about",
          sorted({c.name for d in ACTIVE for c in [*build_pending(d)[0],
                                                   build_pending(d)[1]]
                  if c.name not in asked}), [])

    cards = {"One": {}, "Two // Back": {}}
    got = DB.theme_rows([("a", page(view("One", 5, 100), view("Two", 1, 10))),
                         ("b", page(view("One", 9, 30)))],
                        cards, DB._front(cards))
    check("F the theme that plays it more; a front face", got,
          {"One": ["b", 9, 30, 0.1], "Two // Back": ["a", 1, 10, 0.1]})

    r = [{"rank": 9, "pop": {"x": [1, 9, 0.02]}},
         {"rank": 5, "theme": {"x": ["t", 5, 9, 0.6]}}, {"rank": 1},
         {"rank": None}]
    check("G the commander's page, a theme's, rank, none",
          sorted(range(4), key=lambda i: DB.played(r[i], "x")), [0, 1, 2, 3])

    check("H Exquisite Blood with Sanguine Bond, in karlov's list",
          any({"Exquisite Blood", "Sanguine Bond"} == set(row["cards"])
              for row, _g in CF.combos(DB.in_list("karlov"),
                                       DB.identity("karlov"))), True)
    return set(FAIL)


def main():
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    combos, themes, played = CF.combos, DB.theme_rows, DB.played

    def first_theme(pages, cards, front):
        out = {}
        for p in pages:
            for k, v in themes([p], cards, front).items():
                out.setdefault(k, v)
        return out
    muts = [
        ("every colour is inside every deck", {"B"}, lambda: setattr(
            CF, "combos", lambda have, ci=None, missing=0, rows=None:
            combos(have, None, missing, rows))),
        ("a combo with nothing in the list counts", {"B", "H"},
         lambda: setattr(CF, "combos", lambda have, ci=None, missing=0,
                         rows=None: combos(set(), ci, missing + 1, rows))),
        ("a theme's rate is not compared", {"F"},
         lambda: setattr(DB, "theme_rows", first_theme)),
        ("a theme counts as the commander's page", {"G"},
         lambda: setattr(DB, "played", lambda r, d: played(
             {**r, "pop": {d: r["theme"][d][1:]}} if r.get("theme") else r,
             d))),
    ]
    bad = 0
    for label, want, patch in muts:
        patch()
        try:
            got = run_cases()
        finally:
            CF.combos, DB.theme_rows, DB.played = combos, themes, played
        ok = got == want
        bad += not ok
        print(f"{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""§0z400: every line of every card's text is played, or left out on purpose.

    python -m tests.test_text_check
    python -m tests.test_text_check --mutate   # 9 mutations, exact sets

CASES
  <deck>   no fault in `tools/text_marks/<deck>.json`: each line of the staged
           list proved, marked, and each mark resolving to a line of code
  T1       a line nobody marked is a fault
  T2       "missing" is a fault
  T3       a played mark whose line of code is gone, and one that holds two
           lines, are faults
  T4       a mark for text the card does not have is a fault
  T5       data that contradicts the text ("Flying" on a card with none) is one
  T6       "left out" needs one of the kinds and a reason
  T7       "part of" needs another line, not itself part of one
  T8       `refuse` stops a measurement of a card with a fault, and lets a
           covered one through
  T9       reminder text is not a line; two sentences are two
  T10      no card line two decks play is played by two pieces of code, but
           for those `tools/text_apart.json` gives a reason (§0z402)
  T11      two decks' code for one line, and no reason: a fault; with one: none
  T12      a reason for a line that is one rule now is a fault; so is one of
           three words

MUTATIONS, WRITTEN BEFORE THE RUN
  an unmarked line passes          -> T1
  "missing" passes                 -> T2, T8
  any snippet resolves             -> T3
  text is not compared             -> T4
  the data is not read             -> T5
  any reason will do               -> T6
  two decks' code is not compared  -> T10 (its reasons are stale), T11
  a stale reason passes            -> T12
  a reason is never asked for      -> T11, T12
"""
import sys

from tools import text_check as TC
from tools.check_games import active

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


DECK = "azusa"
HORN = "Horn of Greed"
LINE = "Whenever a player plays a land, that player draws a card."


def faults(mark, name=HORN, card=None):
    card = card or TC.deck_cards(DECK)[name]
    return TC.card_faults(card, [mark] if mark else [], DECK)


def rules():
    good = next(m for m in TC.load(DECK)[HORN] if m[0] == LINE)
    check("T1 an unmarked line", [f[:8] for f in faults(None)], ["UNMARKED"])
    check("T2 missing is a fault",
          [f[:7] for f in faults([LINE, "missing", "nobody wrote it"])], ["MISSING"])
    gone = faults([LINE, "played", good[2], "no such code here"])
    twice = faults([LINE, "played", "engine.BaseGame", "return None"])
    check("T3 a snippet on no line, or on many", (len(gone), len(twice)), (1, 1))
    check("T4 text the card has not got",
          any("has no line" in f for f in faults(["Draw nine cards.", "missing", "x"])),
          True)
    snake = TC.deck_cards(DECK)["Scute Swarm"]
    texts = ["Flying"]
    real = TC.lines_of
    TC.lines_of = lambda t: texts
    try:
        said = TC.card_faults(snake, [], DECK)
    finally:
        TC.lines_of = real
    check("T5 the data says it does not fly", len(said), 1)
    check("T6 left out: a kind, and a reason",
          (len(faults([LINE, "left out", "boring", "it does not come up at all"])),
           len(faults([LINE, "left out", "small", "meh"])),
           len(faults([LINE, "left out", "small", "one card in a long game"]))),
          (1, 1, 0))
    check("T7 part of itself", len(faults([LINE, "part of", "Whenever a player"])), 1)

    def stopped(marks):
        load = TC.load
        TC.load = lambda d: {HORN: marks}
        try:
            TC.refuse(DECK, [TC.deck_cards(DECK)[HORN]])
        except SystemExit:
            return True
        finally:
            TC.load = load
        return False
    check("T8 refuse", (stopped([[LINE, "missing", "nobody wrote it"]]), stopped([good])),
          (True, False))
    check("T9 sentences", TC.lines_of("Flying (It flies.)\nDraw a card. Then discard one."),
          ["Flying", "Draw a card.", "Then discard one."])


def shared():
    found = TC.apart_faults()
    for f in found:
        print(f"        {f}")
    check("T10 a line two decks play is one rule, or has its reason",
          len(found), 0)
    line = "Whenever you gain life, put a +1/+1 counter on each creature you control."
    thune = "Archangel of Thune"
    marks = {"karlov": {thune: [[line, "played", "karlov.a", "x"]]},
             "shilgengar": {thune: [[line, "played", "shilgengar.b", "x"]]}}
    why = {thune: {line: "each engine keeps its counters its own way"}}
    check("T11 two rules for one line",
          (len(TC.apart_faults(marks, {})), len(TC.apart_faults(marks, why))),
          (1, 0))
    one = {**marks, "shilgengar": marks["karlov"]}
    check("T12 a stale reason, and a short one",
          (len(TC.apart_faults(one, why)),
           len(TC.apart_faults(marks, {thune: {line: "they differ"}}))), (1, 1))


def decks():
    for d in active():
        bad = TC.faults(d)
        for n, fs in bad.items():
            print(f"        {n}: {fs}")
        check(f"{d} every line covered", sum(map(len, bad.values())), 0)


def _drop(word):
    real = TC.card_faults
    return lambda *a: [f for f in real(*a) if word not in f]


def _patched(name, fn):
    real = getattr(TC, name)
    setattr(TC, name, fn)
    return lambda: setattr(TC, name, real)


def mutations():
    real_fault, real_auto = TC.fault_of, TC.auto

    def no_missing(m, *a):
        return None if m[1] == "missing" and a[1] and m[0] in a[1] else real_fault(m, *a)

    def any_text(m, card, texts):
        return real_fault(m, card, [*texts, m[0]])

    def any_reason(m, *a):
        return None if m[1] == "left out" else real_fault(m, *a)
    real_apart = TC.apart_faults

    def no_stale(*a):
        return [f for f in real_apart(*a) if "is one rule now" not in f]

    def no_reason(*a):
        return [f for f in real_apart(*a) if "nothing says why" not in f]
    return {
        "two decks' code is not compared": ({"T10", "T11"}, "apart",
                                            lambda marks=None: {}),
        "a stale reason passes": ({"T12"}, "apart_faults", no_stale),
        "a reason is never asked for": ({"T11", "T12"}, "apart_faults", no_reason),
        "an unmarked line passes": ({"T1"}, "card_faults", _drop("UNMARKED")),
        "missing passes": ({"T2", "T8"}, "fault_of", no_missing),
        "any snippet resolves": ({"T3"}, "locate", lambda w, s: ("", 1)),
        "text is not compared": ({"T4"}, "fault_of", any_text),
        "the data is not read": ({"T5"}, "auto",
                                 lambda *a: "said so" if real_auto(*a) is False
                                 else real_auto(*a)),
        "any reason will do": ({"T6"}, "fault_of", any_reason),
    }


def main() -> int:
    if not MUTATE:
        rules()
        shared()
        decks()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    bad, all_ = 0, mutations()
    for label, (want, name, fn) in all_.items():
        PASS.clear(), FAIL.clear()
        undo = _patched(name, fn)
        try:
            rules()
            shared()
        finally:
            undo()
        ok = set(FAIL) == want
        bad += not ok
        print(f"[{'ok' if ok else 'FAIL'}] {label}: broke {sorted(set(FAIL))}, "
              f"want {sorted(want)}\n")
    print(f"{len(all_) - bad} of {len(all_)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""A switch that restored a rules violation is gone, and cannot come back
quietly (the engine refactor's Stage 3.4, §0z335).

    python -m tests.test_removed_switches
    python -m tests.test_removed_switches --mutate   # 4 mutations, exact sets

CLAUDE.md: a rules correction gets no switch -- the old behaviour lives only
in git history and its measurement, so it cannot come back by accident.
`engine.REMOVED_SWITCHES` names each removed one and where its numbers are.

CASES
  A  `engine.run_game` REFUSES a cfg that sets any removed switch, naming
     it: a removed key would otherwise be ignored, and an old diagnostic's
     "rule off" arm would measure the rule twice and report no difference
  B  no engine reads a removed switch: none is a knob in `tools.knobs`'s
     scan of every `cfg.get` (a removed switch read again is the old
     behaviour back)
  C  every knob read in `edhmc/` names its knob LITERALLY -- `cfg.get`,
     `turn_knob` and `pod_knob` -- outside those two helpers' own bodies.
     B is blind to a read keyed through a dict (`cfg.get(KNOBS[name])`):
     five switches hid that way from the first audit (§0z335), and the
     scan cannot see a knob it cannot name. Added with the card-text
     batches, its mutation written before its run.
  D  no note a table prints names a removed switch (queue item 61,
     §0z336): six notes cited one in backticks after Stage 3.4, as if it
     were still a knob to sweep. Read from every deck's PARTLY_MODELLED and
     BLIND_BUT_LIVE, and from every committed `results/ablation_*.txt`
     (which also holds the derived notes: the symmetric wipes' and the
     threat notes). A name counts when it is in backticks, or bare when it
     holds an underscore and is not an attribute (`opponents.x` is a
     function, not the switch). BLIND TO a bare removed name with no
     underscore (`trample`, `rebound` are words in prose), and to a derived
     note of a deck with no committed table.

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  `run_game` no longer refuses a removed switch   -> A
  an engine reads `decking_loss` again            -> B
  a module reads `cfg.get(KNOBS[card.name], True)` -> C
  a PARTLY_MODELLED note cites `teferi_full` again -> D

UNMUTATED (§0z15): none. What this cannot see: a game built without
`run_game` (a test that constructs a Game by hand) is not refused -- the
cfg key is simply never read, which B holds.
"""
import ast
import glob
import pathlib
import re
import sys

import edhmc.engine as EN
import tools.knobs as K
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def refused(name) -> bool:
    deck, cmd = build_pending("rendmaw")
    cfg = dict(DEFAULT_CFG, turns=2, **{name: False})
    try:
        DECKS["rendmaw"].sim(deck, cmd, cfg, 1)
    except ValueError as exc:
        return name in str(exc)
    return False


HELPERS = {"turn_knob": 1, "pod_knob": 1}      # name -> the knob's argument
HELPER_BODIES = {("engine.py", "turn_knob"), ("opponents.py", "pod_knob")}


def dynamic_reads(sources) -> list:
    """Every knob read whose name is not a string literal, as
    "file:line", outside the helpers' own bodies. `sources` is
    [(file name, source text)]."""
    out = []
    for fname, text in sources:
        tree = ast.parse(text)
        skip = set()
        for fn in ast.walk(tree):
            if (isinstance(fn, ast.FunctionDef)
                    and (fname, fn.name) in HELPER_BODIES):
                skip |= {id(n) for n in ast.walk(fn)}
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or id(node) in skip:
                continue
            f = node.func
            name = getattr(f, "attr", None) or getattr(f, "id", None)
            if (name == "get" and isinstance(f, ast.Attribute)
                    and (getattr(f.value, "attr", None) == "cfg"
                         or getattr(f.value, "id", None) == "cfg")):
                at = 0
            elif name in HELPERS:
                at = HELPERS[name]
            else:
                continue
            if len(node.args) <= at:
                continue
            arg = node.args[at]
            if not (isinstance(arg, ast.Constant) and isinstance(arg.value,
                                                                 str)):
                out.append(f"{fname}:{node.lineno}")
    return out


def switch_names_in(text) -> list:
    """The removed switches `text` names, by case D's rule."""
    return sorted(n for n in EN.REMOVED_SWITCHES
                  if f"`{n}`" in text
                  or ("_" in n and re.search(
                      r"(?<![\w.])" + re.escape(n) + r"(?!\w)", text)))


def printed_notes():
    """[(where, text)] for every note a table prints or can print."""
    import tools.ablation as AB
    out = []
    for label, notes in (("PARTLY_MODELLED", AB.PARTLY_MODELLED),
                         ("BLIND_BUT_LIVE", AB.BLIND_BUT_LIVE)):
        for deck, rows in notes.items():
            out += [(f"{label}[{deck}][{card}]", text)
                    for card, text in rows.items()]
    for path in sorted(glob.glob("results/ablation_*.txt")):
        with open(path, encoding="utf-8") as fh:
            out.append((path, fh.read()))
    return out


def edhmc_sources():
    root = pathlib.Path(EN.__file__).parent
    return [(p.name, p.read_text()) for p in sorted(root.rglob("*.py"))]


def run_cases(scan=None, sources=None, notes=None):
    PASS.clear()
    FAIL.clear()
    check("A run_game refuses every removed switch, by name",
          sorted(n for n in EN.REMOVED_SWITCHES if not refused(n)), [])
    reads = set((scan or K.scan)())
    check("B no engine reads a removed switch",
          sorted(reads & set(EN.REMOVED_SWITCHES)), [])
    check("C every knob read names its knob literally",
          dynamic_reads(sources or edhmc_sources()), [])
    check("D no printed note names a removed switch",
          [(where, hit) for where, text in (notes or printed_notes())
           for hit in switch_names_in(text)], [])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Removed switches (Stage 3.4)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    real = EN.refuse_removed
    real_scan = K.scan

    def reads_decking():
        out = dict(real_scan())
        out["decking_loss"] = []
        return out

    keyed = edhmc_sources() + [("planted.py", (
        "def f(g, card):\n"
        "    return g.cfg.get(KNOBS[card.name], True)\n"))]
    muts = [("run_game no longer refuses a removed switch", {"A"},
             ("guard", lambda cfg: None)),
            ("an engine reads decking_loss again", {"B"},
             ("scan", reads_decking)),
            ("a module reads cfg.get(KNOBS[card.name], True)", {"C"},
             ("sources", keyed)),
            ("a PARTLY_MODELLED note cites `teferi_full` again", {"D"},
             ("notes", printed_notes() + [(
                 "PARTLY_MODELLED[planted][Teferi's Protection]",
                 "MODELLED (§0z262, `teferi_full`): its whole round.")]))]
    bad = 0
    for label, want, (kind, fn) in muts:
        print(f"-- {label}")
        if kind == "guard":
            EN.refuse_removed = fn
        try:
            broke = run_cases(scan=fn if kind == "scan" else None,
                              sources=fn if kind == "sources" else None,
                              notes=fn if kind == "notes" else None)
        finally:
            EN.refuse_removed = real
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""The optional hooks between shared code and an engine are DECLARED, and only those.

    python -m tests.test_hook_protocol
    python -m tests.test_hook_protocol --mutate   # 4 mutations, exact sets

Stage 0.3 of the engine refactor (docs/ENGINE_REFACTOR.md, §0z328). Shared
code -- opponents.py, engine.py, sagas.py, dice.py -- asks an engine for
behaviour it may not have, with `getattr(g, name, None)`. Those names are
declared on `engine.BaseGame`, each None. Before that the protocol lived only
in a table in docs/ARCHITECTURE.md, and a method an engine misspelt
(`on_pod_casts`) was a rule that never fired, with nothing to say so.

CASES
  A  every declared hook is None on BaseGame (so a read's default holds)
  B  no shared or engine code asks `hasattr` of a declared hook -- it is
     always true now -- and every `getattr` of one defaults to None or False
  C  every engine method SHAPED like a hook (`on_*`, `pod_*`, `*_granted`)
     is declared, or is one of ENGINE_INTERNAL, which says why it is not
  D  every declared hook is read somewhere in edhmc/ (§0z12: a declared hook
     nothing reads is a loaded gun)
  E  every declared hook's declaration carries its CONTRACT on its line: a
     comment saying what it is asked, past its signature (Stage 3.2 moved
     docs/ARCHITECTURE.md's protocol table there; a bare `= None` is a hook
     nobody can write)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  an engine grows a misspelt hook (`on_pod_casts`)          -> C
  `on_targeted` dropped from the declared set               -> C
     (lorehold and house define it. Not A: BaseGame's attribute stays.
     Not D: D is asked of the declared set, which no longer holds it.)
  a shared module asks `hasattr(g, "on_pod_cast")`          -> B
  (Stage 3.2, written before its run:)
  `on_targeted`'s declaration loses its comment              -> E

UNMUTATED (§0z15): A reads BaseGame itself; D reads the source tree. E
asks that a line exist and say something past `(args):`; whether it says
the RIGHT thing is a reader's to judge.
"""
import ast
import os
import re
import sys

import edhmc.engine as EN
from edhmc.registry import DECKS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []

# Methods shaped like hooks that are NOT protocol hooks: each is called by
# its own engine directly, by name, never probed by shared code.
ENGINE_INTERNAL = {
    "on_board": "saga: its own 'is this on the battlefield' helper",
    "on_cast": "saga, trostani: each engine's own cast-trigger dispatch",
}

HOOK_SHAPE = ("on_", "pod_")


def declared():
    """The declared hooks: BaseGame's class attributes that are None and are
    not dunder or monarch-like state. Read off the class, not typed."""
    return {k for k, v in vars(EN.BaseGame).items()
            if v is None and not k.startswith("_")}


def engine_classes():
    import importlib
    seen, out = set(), []
    for spec in DECKS.values():
        mod = importlib.import_module(f"edhmc.{spec.engine}")
        for v in vars(mod).values():
            if (isinstance(v, type) and issubclass(v, EN.BaseGame)
                    and v is not EN.BaseGame and v not in seen):
                seen.add(v)
                out.append(v)
    return out


def sources():
    out = {}
    for f in sorted(os.listdir("edhmc")):
        if f.endswith(".py"):
            out[f"edhmc/{f}"] = open(os.path.join("edhmc", f)).read()
    return out


def probes(srcs, names):
    """(path, line, call, default) for every getattr/hasattr of a name."""
    hits = []
    for path, src in srcs.items():
        for x in ast.walk(ast.parse(src)):
            if (isinstance(x, ast.Call) and isinstance(x.func, ast.Name)
                    and x.func.id in ("getattr", "hasattr")
                    and len(x.args) >= 2
                    and isinstance(x.args[1], ast.Constant)
                    and x.args[1].value in names):
                d = (ast.get_source_segment(src, x.args[2])
                     if len(x.args) > 2 else None)
                hits.append((path, x.lineno, x.func.id, x.args[1].value, d))
    return hits


def contracts(srcs, decl):
    """{hook: its declaration's comment, signature stripped} for every
    declared hook assigned in BaseGame's body in edhmc/engine.py."""
    src = srcs["edhmc/engine.py"]
    lines = src.splitlines()
    cls = next(n for n in ast.parse(src).body
               if isinstance(n, ast.ClassDef) and n.name == "BaseGame")
    out = {}
    for n in cls.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 \
                and isinstance(n.targets[0], ast.Name) \
                and n.targets[0].id in decl:
            line = lines[n.lineno - 1]
            note = line.split("#", 1)[1] if "#" in line else ""
            out[n.targets[0].id] = re.sub(r"^\s*\([^)]*\)\s*:?\s*", "",
                                          note).strip()
    return out


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def run_cases(decl=None, srcs=None, classes=None):
    PASS.clear()
    FAIL.clear()
    decl = declared() if decl is None else decl
    srcs = sources() if srcs is None else srcs
    classes = engine_classes() if classes is None else classes

    check("A every declared hook is None on BaseGame",
          sorted(h for h in decl if getattr(EN.BaseGame, h, 0) is not None),
          [])

    bad = [f"{p}:{ln} {fn}({n!r}, {d})" for p, ln, fn, n, d
           in probes(srcs, decl)
           if fn == "hasattr" or d not in ("None", "False")]
    check("B every read of a declared hook is getattr(..., None)", bad, [])

    stray = sorted(f"{c.__module__}.{c.__name__}.{m}" for c in classes
                   for m in vars(c)
                   if (m.startswith(HOOK_SHAPE) or m.endswith("_granted"))
                   and m not in decl and m not in ENGINE_INTERNAL)
    check("C every hook-shaped engine method is declared", stray, [])

    read = {n for _p, _l, _f, n, _d in probes(srcs, decl)}
    check("D every declared hook is read somewhere",
          sorted(decl - read), [])

    notes = contracts(srcs, decl)
    check("E every declared hook carries its contract on its line",
          sorted(h for h in decl if len(notes.get(h, "")) < 10), [])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The declared hook protocol (§0z328)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")

    class Misspelt(EN.BaseGame):
        def on_pod_casts(self, o, what, piece):
            pass

    muts = [
        ("an engine grows a misspelt hook", {"C"},
         dict(classes=engine_classes() + [Misspelt])),
        ("on_targeted dropped from the declaration", {"C"},
         dict(decl=declared() - {"on_targeted"})),
        ("a shared module asks hasattr of a declared hook", {"B"},
         dict(srcs=dict(sources(), **{
             "edhmc/_mutant.py": 'def f(g):\n    return hasattr(g, '
                                 '"on_pod_cast")\n'}))),
        ("on_targeted's declaration loses its comment", {"E"},
         dict(srcs=dict(sources(), **{"edhmc/engine.py": "\n".join(
             (ln.split("#", 1)[0] if ln.lstrip().startswith("on_targeted =")
              else ln)
             for ln in sources()["edhmc/engine.py"].splitlines())}))),
    ]
    bad = 0
    for label, want, kw in muts:
        print(f"-- {label}")
        broke = run_cases(**kw)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""The new-deck template plays, and the contract it fills is complete
(the engine refactor's Stage 3.3, §0z328).

    python -m tests.test_engine_template
    python -m tests.test_engine_template --mutate   # 5 mutations, exact sets

`edhmc/deck_template.py` is what a new deck's engine is copied from:
`TemplateGame(SagaGame)`, every method a documented stub that defers to the
Saga engine. A template nothing runs rots (§0q, §0z28), so this runs it.

CASES
  A  the template as written plays EXACTLY as the Saga engine: every output
     key of every game, T20, 40 seeds each, on the saga, Dathon-list and
     Mr. House staged lists and on karlov's (a list with no Sagas: the
     template plays any list, its cards as the Saga engine sees them)
  B  the template obeys the shared turn: `test_shared_turn`'s cases A-J
     hold with it added (no turn, combat or game loop of its own)
  C  every method the template defines overrides one a base class has --
     a stub whose name is misspelt is a rule that never runs, silently
  D  THE CONTRACT IS COMPLETE: every `g.name(...)` call in a shared module
     (engine.py, opponents.py, sagas.py, dice.py, voting.py), in a function
     whose first argument is the game `g`, names something `BaseGame` has.
     The Saga engine crashed on rendmaw's list because `run_etb` called
     `make_tokens`, which `BaseGame` did not declare; seven such methods
     are declared now

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the template's `resolve` stub drops its `super()` call     -> A
  the template grows a misspelt stub (`end_stepp`)            -> C
  the template overrides `take_turn`                          -> B
  a shared module calls an undeclared `g.make_tokenz(...)`    -> D
  `make_tokens` is not counted as declared on BaseGame        -> D

UNMUTATED (§0z15): none. What this cannot see: a call through a variable
other than `g` (`self.x(` in a shared class, `game.x(`), or an attribute
READ rather than called; B and the protocol test cover hooks.
"""
import ast
import inspect
import sys

import edhmc.deck_template as T
import edhmc.engine as EN
import edhmc.saga as SA
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import test_shared_turn as ST

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
LISTS = ("saga", "dathonlist", "house", "karlov")
SEEDS = range(5000, 5040)
SHARED = ("edhmc/engine.py", "edhmc/opponents.py", "edhmc/sagas.py",
          "edhmc/dice.py", "edhmc/voting.py")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def plays_as_saga(sim) -> list:
    """The (list, seed) pairs where `sim` differs from the Saga engine."""
    bad = []
    for name in LISTS:
        deck, cmd = build_pending(name)
        for s in SEEDS:
            cfg = dict(DEFAULT_CFG, turns=20)
            if sim(deck, cmd, dict(cfg), s) != SA.simulate(deck, cmd,
                                                            dict(cfg), s):
                bad.append((name, s))
    return bad


def misspelt(cls) -> list:
    """Methods `cls` defines that no base class has (__init__ aside)."""
    bases = cls.__mro__[1:]
    return sorted(n for n, v in vars(cls).items()
                  if callable(v) and not n.startswith("__")
                  and not any(n in vars(b) for b in bases))


def undeclared(srcs, base_names) -> list:
    """`module:function -> name` for each `g.name(` no BaseGame attribute
    answers, in functions whose first argument is `g`."""
    out = []
    for path, src in srcs.items():
        for fn in ast.walk(ast.parse(src)):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            args = fn.args.args
            if not args or args[0].arg != "g":
                continue
            for x in ast.walk(fn):
                if (isinstance(x, ast.Call)
                        and isinstance(x.func, ast.Attribute)
                        and isinstance(x.func.value, ast.Name)
                        and x.func.value.id == "g"
                        and x.func.attr not in base_names):
                    out.append(f"{path}:{fn.name} -> {x.func.attr}")
    return sorted(set(out))


def run_cases(sim=None, cls=None, srcs=None, base_names=None):
    PASS.clear()
    FAIL.clear()
    sim = sim or T.simulate
    cls = cls or T.TemplateGame
    srcs = srcs or {p: open(p).read() for p in SHARED}
    base_names = set(dir(EN.BaseGame)) if base_names is None else base_names

    check("A the template plays exactly as the Saga engine "
          f"({len(LISTS)} lists x {len(SEEDS)} seeds, every key)",
          plays_as_saga(sim), [])

    eng = {m.__name__: inspect.getsource(m) for m, _ in ST.engines()}
    eng["edhmc.deck_template"] = inspect.getsource(T)
    broke = ST.run_cases(sources=eng, extra_classes=[cls])
    check("B the shared turn holds with the template added",
          sorted(broke), [])

    check("C every template method overrides a base class's",
          misspelt(cls), [])

    check("D every g.name( call in shared code names a BaseGame attribute",
          undeclared(srcs, base_names), [])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The new-deck template (Stage 3.3)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")

    class Silent(T.TemplateGame):
        def resolve(self, card):
            return None

    def silent_sim(deck, commander, cfg, seed):
        return EN.run_game(lambda: Silent(deck, commander, cfg, seed),
                           T.take_turn, cfg, SA.outputs)

    class Typo(T.TemplateGame):
        def end_stepp(self):
            return super().end_step()

    class OwnTurn(T.TemplateGame):
        def take_turn(self, extra=False):
            return super().take_turn(extra)

    shared = {p: open(p).read() for p in SHARED}
    muts = [
        ("the template's resolve stub drops its super() call", {"A"},
         dict(sim=silent_sim)),
        ("the template grows a misspelt stub (end_stepp)", {"C"},
         dict(cls=Typo)),
        ("the template overrides take_turn", {"B"},
         dict(cls=OwnTurn)),
        ("a shared module calls an undeclared g.make_tokenz(...)", {"D"},
         dict(srcs=dict(shared, **{"edhmc/_mutant.py":
                                   "def f(g):\n    g.make_tokenz(1)\n"}))),
        ("make_tokens is not counted as declared on BaseGame", {"D"},
         dict(base_names=set(dir(EN.BaseGame)) - {"make_tokens"})),
    ]
    bad = 0
    for label, want, kw in muts:
        print(f"-- {label}")
        broke = run_cases(**kw)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

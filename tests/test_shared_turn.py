#!/usr/bin/env python3
"""Every engine's turn is BaseGame's turn: the order is written once.

    python -m tests.test_shared_turn
    python -m tests.test_shared_turn --mutate   # 12 mutations, exact sets

Stage 1 of the engine refactor (docs/ENGINE_REFACTOR.md, §0z328). Nine
`take_turn` functions each wrote CR 500-514's order, and the copies drifted
(§0z301: a late land drop one engine never took). Now `engine.BaseGame`
runs the phases and an engine fills them through hooks. This test is what
keeps it that way: a new engine, or an old one edited, that writes its own
turn again fails here.

CASES
  A  no engine's Game class overrides `take_turn` or `play_your_turn`
  B  every engine module's module-level `take_turn` (and lorehold's
     `your_turn`) is a SHIM: its body only calls the game's method
  C  every engine's Game class fills both main phases (`turn_main1`,
     `turn_main2` are not the base's, which raise)
  D  every TURN_GATES names a real gate: a phase, "begin", "float" or
     "cleanup" -- a misspelt gate is a stop that never happens
  E  in the engine modules, `OPP.pod_phase` is called only from a
     `turn_pod` hook, tivit's `pod_round` (its extra-turn round, §0z176) and
     engine.py's own default -- the pod's round has one place per engine
  F  no engine's Game class overrides `combat` (Stage 2.1: CR 506-511 is
     BaseGame's; an engine fills its hooks)
  G  every engine module's module-level `combat` is a shim
  H  Stage 3.1: every engine module's `simulate` is one `return
     run_game(...)` (the one game loop, Stage 0.2), and no Game class
     defines `simulate` or `run_game`
  I  Stage 3.1: in every engine module's call graph, `main_phase` is
     reached only from `turn_main1` / `turn_main2` and `combat` only from
     `turn_combat` -- directly, or through helpers those hooks alone call
     (karlov's `citadel_main`, azusa's `land_step`, tivit's pile dig) --
     save the exemptions in `OFF_HOOK`
  J  every `OFF_HOOK` exemption is still a path the graph finds: one the
     code no longer has is stale (§0q) and fails

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a module's take_turn grows a body again                    -> B
  karlov's gates name "main_1"                               -> D
  a Game class overrides take_turn                           -> A
  a module calls OPP.pod_phase from a plain function         -> E
  a Game class overrides combat                              -> F
  a module's combat grows a body again                       -> G
  (Stage 3.1, written before its run:)
  a module's simulate grows a body                           -> H
  a Game class defines simulate                              -> H
  a module calls main_phase from a plain function            -> I
  a module calls combat from a turn_end hook                 -> I
  a turn_pod hook plays a main phase and combat              -> I
  (was "OFF_HOOK forgets lorehold's turn_pod" until Stage 3.4 removed
  the path it exempted; this is that path, put back in a mutant module)
  OFF_HOOK names a path the code does not have               -> J

UNMUTATED (§0z15): C reads the classes, which no mutation touches. What
this cannot see: WHERE inside a phase an engine puts a step -- that is the
engine's, by design -- nor whether a hook calls the right shared rule
(check_refactor proves a port changed nothing; this test does not). I's
call graph is BY NAME, within one module: a call through a variable, a
`getattr`, or another module's function is not an edge, and two functions
of one name are one node. A cycle that never reaches a root is not
reported. It reads the engine modules `engines()` lists, not engine.py,
whose `turn_combat` is the root itself.
"""
import ast
import importlib
import inspect
import sys

import edhmc.engine as EN
from edhmc.registry import DECKS

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
GATES = set(EN.BaseGame.TURN_PHASES) | {"begin", "float", "cleanup"}
POD_CALLERS = {"turn_pod", "pod_round"}

# Case I: the base's hooks a phase's body may be reached from.
ROOTS = {"main_phase": {"turn_main1", "turn_main2"},
         "combat": {"turn_combat"}}
# The paths I allows anyway: (module, called name, outermost caller). Each
# is a turn written outside the base's, and each says why it is still here.
# EMPTY since Stage 3.4 (§0z335): its one entry was lorehold's turn_pod,
# which played an extra turn as a bare main phase and combat under
# `extra_turn_full=False` (§0z153) -- removed with the switch, and J failed
# until this entry went too, as it was written to.
OFF_HOOK: set = set()


def engines():
    """(module, Game class) for every registered engine, once each."""
    seen, out = set(), []
    for spec in DECKS.values():
        mod = importlib.import_module(f"edhmc.{spec.engine}")
        if mod in seen:
            continue
        seen.add(mod)
        cls = [v for v in vars(mod).values() if isinstance(v, type)
               and issubclass(v, EN.BaseGame) and v.__module__ == mod.__name__]
        out.append((mod, cls[0]))
    return out


def is_shim(fn: ast.FunctionDef, attrs=("take_turn", "play_your_turn")) -> bool:
    body = [b for b in fn.body if not (isinstance(b, ast.Expr)
                                       and isinstance(b.value, ast.Constant))]
    if not body or len(body) > 2:
        return False
    first = body[0]
    call = first.value if isinstance(first, ast.Expr) else None
    ok = (isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute)
          and call.func.attr in attrs)
    if len(body) == 2:          # lorehold's your_turn: the call, then `return`
        ok = ok and isinstance(body[1], ast.Return)
    return ok


def call_graph(src: str) -> dict:
    """{called name: {(caller's qualified name, caller's bare name)}}, every
    call in the module by NAME (`f(...)`, `x.f(...)`) to the function or
    method that contains it."""
    calls: dict = {}

    def walk(node, stack):
        for ch in ast.iter_child_nodes(node):
            if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef,
                               ast.ClassDef)):
                walk(ch, stack + [ch])
                continue
            if isinstance(ch, ast.Call):
                f = ch.func
                name = (f.attr if isinstance(f, ast.Attribute)
                        else f.id if isinstance(f, ast.Name) else None)
                fns = [x for x in stack if not isinstance(x, ast.ClassDef)]
                if name and fns:
                    calls.setdefault(name, set()).add(
                        (".".join(x.name for x in stack), fns[-1].name))
            walk(ch, stack)

    walk(ast.parse(src), [])
    return calls


def off_hook(calls: dict, target: str, roots: set) -> set:
    """The outermost callers from which `target` is reached WITHOUT passing
    through a root: each a function nothing in the module calls."""
    found: set = set()

    def up(name, seen):
        for qual, bare in calls.get(name, ()):
            if bare in roots or bare in seen or bare == target:
                continue
            if bare in calls:
                up(bare, seen | {bare})
            else:
                found.add(qual)

    up(target, {target})
    return found


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def run_cases(sources=None, extra_classes=(), off_hook_ok=None):
    PASS.clear()
    FAIL.clear()
    eng = engines()
    srcs = sources or {m.__name__: inspect.getsource(m) for m, _ in eng}
    classes = [c for _, c in eng] + list(extra_classes)

    check("A no Game class overrides take_turn or play_your_turn",
          sorted(f"{c.__name__}.{n}" for c in classes
                 for n in ("take_turn", "play_your_turn") if n in vars(c)), [])

    bad = []
    for name, src in srcs.items():
        for n in ast.parse(src).body:
            if (isinstance(n, ast.FunctionDef)
                    and n.name in ("take_turn", "your_turn")
                    and not is_shim(n)):
                bad.append(f"{name}.{n.name}")
    check("B every module take_turn is a shim", sorted(bad), [])

    check("C every Game class fills both main phases",
          sorted(c.__name__ for c in classes
                 if c.turn_main1 is EN.BaseGame.turn_main1
                 or c.turn_main2 is EN.BaseGame.turn_main2), [])

    check("D every TURN_GATES names a real gate",
          sorted(f"{c.__name__}:{g}" for c in classes
                 for g in c.TURN_GATES if g not in GATES), [])

    stray = []

    def visit(node, where, name):
        """Record a pod_phase call outside every POD_CALLERS function."""
        for child in ast.iter_child_nodes(node):
            inner = where
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                inner = child.name
            if (isinstance(child, ast.Call)
                    and isinstance(child.func, ast.Attribute)
                    and child.func.attr == "pod_phase"
                    and where not in POD_CALLERS):
                stray.append(f"{name}.{where}")
            if not (isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and child.name in POD_CALLERS):
                visit(child, inner, name)

    for name, src in srcs.items():
        visit(ast.parse(src), "<module>", name)
    check("E pod_phase is called only from turn_pod / pod_round",
          sorted(set(stray)), [])

    check("F no Game class overrides combat",
          sorted(c.__name__ for c in classes if "combat" in vars(c)), [])

    bad = []
    for name, src in srcs.items():
        for n in ast.parse(src).body:
            if (isinstance(n, ast.FunctionDef) and n.name == "combat"
                    and not is_shim(n, ("combat",))):
                bad.append(f"{name}.combat")
    check("G every module combat is a shim", sorted(bad), [])

    bad = sorted(f"{c.__name__}.{n}" for c in classes
                 for n in ("simulate", "run_game") if n in vars(c))
    for name, src in srcs.items():
        for n in ast.parse(src).body:
            if isinstance(n, ast.FunctionDef) and n.name == "simulate":
                body = [b for b in n.body
                        if not (isinstance(b, ast.Expr)
                                and isinstance(b.value, ast.Constant))]
                call = (body[0].value if len(body) == 1
                        and isinstance(body[0], ast.Return) else None)
                f = call.func if isinstance(call, ast.Call) else None
                if not ((isinstance(f, ast.Name) and f.id == "run_game")
                        or (isinstance(f, ast.Attribute)
                            and f.attr == "run_game")):
                    bad.append(f"{name}.simulate")
    check("H every simulate is one return run_game(...)", sorted(bad), [])

    allowed = OFF_HOOK if off_hook_ok is None else off_hook_ok
    found = set()
    for name, src in srcs.items():
        calls = call_graph(src)
        for target, roots in ROOTS.items():
            for qual in off_hook(calls, target, roots):
                found.add((name, target, qual))
    check("I main_phase / combat reached only from the base's hooks",
          sorted(found - allowed), [])
    check("J every OFF_HOOK exemption is still in the code",
          sorted(allowed - found), [])
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("Every engine's turn is BaseGame's (§0z328)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    base = {m.__name__: inspect.getsource(m) for m, _ in engines()}
    karlov = [c for m, c in engines() if m.__name__ == "edhmc.karlov"][0]

    class Rogue(EN.BaseGame):
        def take_turn(self, extra=False):
            pass

        def turn_main1(self):
            pass

        def turn_main2(self):
            pass

    class Runner(EN.BaseGame):
        def simulate(self):
            pass

        def turn_main1(self):
            pass

        def turn_main2(self):
            pass

    class Brawler(EN.BaseGame):
        def combat(self):
            pass

        def turn_main1(self):
            pass

        def turn_main2(self):
            pass

    muts = [
        ("a module's take_turn grows a body again", {"B"},
         lambda: run_cases(sources=dict(base, **{"mutant": (
             "def take_turn(g):\n    g.turn += 1\n    g.take_turn()\n")}))),
        ("karlov's gates name main_1", {"D"}, None),
        ("a Game class overrides take_turn", {"A"},
         lambda: run_cases(extra_classes=[Rogue])),
        ("a module calls OPP.pod_phase from a plain function", {"E"},
         lambda: run_cases(sources=dict(base, **{"mutant": (
             "def round(g):\n    OPP.pod_phase(g)\n")}))),
        ("a Game class overrides combat", {"F"},
         lambda: run_cases(extra_classes=[Brawler])),
        ("a module's combat grows a body again", {"G"},
         lambda: run_cases(sources=dict(base, **{"mutant": (
             "def combat(g):\n    g.m['x'] += 1\n    g.combat()\n")}))),
        ("a module's simulate grows a body", {"H"},
         lambda: run_cases(sources=dict(base, **{"mutant": (
             "def simulate(deck, commander, cfg, seed):\n"
             "    cfg = dict(cfg)\n"
             "    return run_game(lambda: None, None, cfg)\n")}))),
        ("a Game class defines simulate", {"H"},
         lambda: run_cases(extra_classes=[Runner])),
        ("a module calls main_phase from a plain function", {"I"},
         lambda: run_cases(sources=dict(base, **{"mutant": (
             "def bonus_turn(g):\n    main_phase(g)\n")}))),
        ("a module calls combat from a turn_end hook", {"I"},
         lambda: run_cases(sources=dict(base, **{"mutant": (
             "class X:\n    def turn_end(self):\n        combat(self)\n")}))),
        ("a turn_pod hook plays a main phase and combat", {"I"},
         lambda: run_cases(sources=dict(base, **{"mutant": (
             "class X:\n    def turn_pod(self):\n"
             "        main_phase(self)\n        combat(self)\n")}))),
        ("OFF_HOOK names a path the code does not have", {"J"},
         lambda: run_cases(off_hook_ok=OFF_HOOK | {
             ("edhmc.karlov", "combat", "KarlovGame.turn_end")})),
    ]
    bad = 0
    for label, want, fn in muts:
        print(f"-- {label}")
        if fn is None:
            saved = karlov.TURN_GATES
            karlov.TURN_GATES = frozenset(saved | {"main_1"})
            try:
                broke = run_cases()
            finally:
                karlov.TURN_GATES = saved
        else:
            broke = fn()
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

"""A game does not know what was played before it in the same process (§0z377).

`pod_wins.of_deck` remembered a deck's combos under its commander, its size
and its first and last card. Two decks of the census can share all four, so a
game could be dealt another deck's combos, if that deck had come up earlier:
2 or 3 of 150 games late in a run of 900 played differently from the same games
in a young process. Every A/A control passed, because both of its legs play a
seed one after the other, in the same company.

  A  play some games, look at every module-level value of `edhmc` and at the
     lists, play others: nothing has changed. A table filled at first use is
     filled whole; a memory that grows as games are played is a finding,
     whatever its key. (`lru_cache` is not looked into: its key is every
     argument, and the four in `edhmc` take strings, numbers and tuples.)
  B  two decks of the census with the same commander, size, first and last
     card, asked for one after the other: each gets its own combos.

    python -m tests.test_no_carryover [--mutate]

MUTATION EXPECTATIONS, written before running:
  "remembered by the ends of the deck"  A (the memory grows) and B
  "a list the next game adds to"  A
"""
import sys
import types

from edhmc import pod_decks as PD, pod_wins as W
from edhmc.decks import _pod_decks as DATA
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS

PASS, FAIL = [], []
WARM, MORE = 60, 60
LISTS = ("lorehold", "tivit")
SKIP = (types.ModuleType, types.FunctionType, type,
        types.BuiltinFunctionType)


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def state(roots) -> dict:
    """{where: what} of everything the modules of `edhmc` and `roots` hold."""
    out, seen = {}, set()

    def walk(x, path):
        if x is None or isinstance(x, (int, float, str, bytes)):
            out[path] = repr(x)
            return
        if id(x) in seen or isinstance(x, SKIP):
            return
        seen.add(id(x))
        if isinstance(x, dict):
            out[path, "len"] = len(x)
            for i, v in enumerate(x.values()):
                walk(v, (path, i))
        elif isinstance(x, (list, tuple)):
            out[path, "len"] = len(x)
            for i, v in enumerate(x):
                walk(v, (path, i))
        elif isinstance(x, (set, frozenset)):
            out[path, "len"] = len(x)
        else:
            names = {*getattr(x, "__dict__", ())} | {
                s for t in type(x).__mro__
                for s in ([t.__dict__["__slots__"]]
                          if isinstance(t.__dict__.get("__slots__"), str)
                          else t.__dict__.get("__slots__", ()))}
            for k in sorted(names):
                if hasattr(x, k):
                    walk(getattr(x, k), (path, k))
    for name, mod in sorted(sys.modules.items()):
        if name.startswith("edhmc"):
            for k, v in sorted(vars(mod).items()):
                # What `begin_game` holds is the last game's, by design.
                if not k.startswith("__") and k != "_HELD":
                    walk(v, (name, k))
    walk(roots, "the lists")
    return out


def top(path) -> str:
    while isinstance(path[0], tuple):
        path = path[0]
    return ".".join(map(str, path)) if path[0] != "the lists" else "the lists"


def run_cases():
    PASS.clear()
    FAIL.clear()
    lists = {d: build_pending(d) for d in LISTS}

    def play(lo, hi):
        for d, (cards, cmd) in lists.items():
            for s in range(lo, hi):
                DECKS[d].sim(cards, cmd, dict(DEFAULT_CFG, turns=20), 5000 + s)
    play(0, WARM)
    was = state(lists)
    play(WARM, WARM + MORE)
    now = state(lists)
    check(f"A {MORE} more games change nothing",
          sorted({top(p) for p in {**was, **now}
                  if was.get(p) != now.get(p)}), [])

    table, by = PD.cards(), {}
    for b in DATA.DECKS:
        for d in DATA.DECKS[b]:
            by.setdefault((d[1], len(d[2]), d[2][0], d[2][-1]), []).append(d)
    pairs = [ds for ds in by.values() if len(ds) > 1]
    wrong = differ = 0
    for ds in pairs:
        sets = []
        for d in ds:
            cards, head = [table[k] for k in d[2]], table[d[1]]
            have = {id(c) for c in cards} | {id(head)}
            want = {id(c) for c in W.load()
                    if all(id(x) in have for x, _z in c.where)
                    and all(w != "head" or n[0] == head.name
                            for w, *n in c.needs)}
            wrong += {id(c) for c in W.of_deck(head, cards)[0]} != want
            sets.append(want)
        differ += any(s != sets[0] for s in sets)
    print(f"        {len(pairs)} sets of decks alike at the ends, "
          f"{differ} of them with different combos")
    check("B each deck its own combos", (wrong, differ > 0), (0, True))
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return sorted(set(FAIL))


def mutate():
    real, deal = W.of_deck, W.deal

    def remembered(head, cards):
        key = (id(head), len(cards), id(cards[0]), id(cards[-1]))
        if key not in W._ENDS:
            W._ENDS[key] = real(head, cards)
        return W._ENDS[key]

    def noted(o, cards):
        deal(o, cards)
        W._ENDS[None] = W._ENDS.get(None, 0) + 1
    good = 0
    for name, want, what, new in (
            ("remembered by the ends of the deck", "AB", "of_deck",
             remembered),
            ("a list the next game adds to", "A", "deal", noted)):
        print(f"\n-- {name}")
        W._ENDS, old = {}, getattr(W, what)
        setattr(W, what, new)
        try:
            got = run_cases()
        finally:
            setattr(W, what, old)
            del W._ENDS
        ok = got == list(want)
        good += ok
        print(f"   broke {got}  expected {list(want)}  "
              f"{'OK' if ok else 'WRONG'}")
    print(f"\n{good} passed, {2 - good} failed (2 mutations, exact sets)")
    return 0 if good == 2 else 1


if __name__ == "__main__":
    raise SystemExit(mutate() if "--mutate" in sys.argv
                     else bool(run_cases()))

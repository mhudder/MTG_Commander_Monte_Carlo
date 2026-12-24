#!/usr/bin/env python3
"""The ablation plays only what a blank changes (§0z145, §0z377).

    python -m tests.test_ablation_skip
    python -m tests.test_ablation_skip --mutate   # 12 mutations, exact sets

The untouched game is played once with every ablated card watched by stand-ins
(`tools.replay`). A card the game never tells from its blank has the untouched
game's row; for one it does, the process forks at that point and the child
plays the blanked game on. That is a speed change ONLY if every row is the one
playing both decks whole gives -- so this checks identity, not closeness.

CASES
  A  watching is passive: on rendmaw, lorehold, azusa and tivit (8 seeds) the
     untouched rows, noted or branched, are `columns_all`'s, and noting and
     branching touch the same cards
  B  `ablation_stream`'s rows are `ablate`'s, which plays every game whole, for
     every card of karlov (5 seeds) and of tivit (3), branched and not; some
     games are not played, so the case is not vacuous
  C  the hook: a field with the same value on the blank is no touch, nor a
     property; a flag that differs, `__dict__` and a write are; the hook is
     gone after the game, and after one that raised
  D  stand-ins, question by question (`QUESTIONS`): one the card and its blank
     answer alike does not touch, and gives the card's answer; one they answer
     differently touches, and in a branch the child gets the BLANK's answer
  E  the audit catches a lie: a watch that touches nothing, with every game
     audited, raises instead of returning; and so does one that branches into
     the wrong row
  F  a stand-in used where it cannot be (`"".join`) and a branched game that
     raises both fall back to whole play: the row is right and `fell` counts it
  G  `engine.remove_card` is `list.remove`: over 300 shuffled lists holding
     value-EQUAL copies (two basic Forests, two equal nonlands), removing
     each card in turn leaves the same objects in the same order, and a card
     not in the list raises ValueError (§0z146)
  H  `engine.want_max` is `max(cards, key=want_key)`, the same OBJECT, on
     2,000 random pools of lands and spells with tied tiers, bands,
     priorities and mana values, lands short and not (§0z148)
  I  `want_max` reads no `priority` outside the best band: with lands short
     a land is taken and no spell's priority is read; with two castable
     spells and an uncastable one, the castable two are read and the
     uncastable one is not (§0z148)
  J  a game that raises stops the run and names its seed, a `StopIteration`
     too, which a pool's iterator would take for its end (§0z370)
  K  `engine.best_where` is `pick` over the cards that are `ok`, the same
     OBJECT or None, on 500 random pools with ties; and asks `ok` of no card
     ranked below the one it returns
  L  no engine asks `is None` of a card's `script`, `name`, `types`, `tags`,
     `priority` or `threat`: an identity is the one question
     a stand-in cannot see. The scan finds a planted one

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a question never touches                         -> B, D, F
  a name the hook does not know is neutral         -> C
  a write does not touch                           -> C
  a branched question is answered as the card      -> B, D, F
  the audit never audits                           -> E
  a failed branch is taken for its row             -> F
  `remove_card` removes the first card with the same is_land and cost -> G
  `want_max` keeps the LAST of the tied cards      -> H
  `want_max` reads every card's tail (the plain max over `want_key`) -> I
  a game's own error is passed on as it is         -> J
  `best_where` asks every card                     -> K
  the scan looks at `script` only                  -> L

The first stand-in for "a write does not touch" DELETED the hook, so a
branched child failed to delete it and D broke too: a crash, not the defect.
It puts the plain `__setattr__` in its place now.

UNMUTATED (§0z15): A is the neighbour -- watching must change no game. The
module-level blindness `tools/replay.py` writes down (a cache that outlives
its game) is what the audit games of a real run are for.
"""
import ast
import contextlib
import glob
import sys

import edhmc.engine as EN
import tools.ablation as AB
import tools.replay as RP
from edhmc.pending import build_pending

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
# {deck: seeds} for A and B; a mutation shows on fewer.
A_SEEDS = 2 if MUTATE else 8
B_SEEDS = {"karlov": 3} if MUTATE else {"karlov": 5, "tivit": 3}
DECKS = ("rendmaw", "lorehold", "azusa", "tivit")
LISTS = {d: build_pending(d) for d in DECKS + ("karlov",)}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def nonlands(deck):
    return [c.name for c in deck if not c.is_land]


def probe():
    c = EN.Card(name="Probe", types=frozenset({"Artifact", "Creature"}),
                cost={"G": 1, "gen": 2}, power=4, toughness=3, priority=6.0,
                threat=7.0, tags=frozenset({"x", "deathtouch"}), script="boom",
                flying=True)
    return c, AB.blank_like(c, 3.0)


# (a question, does the blank answer it as the card does?)
QUESTIONS = [
    (lambda c: c.name == "Elk", True), (lambda c: c.name == "Probe", False),
    (lambda c: "Probe" != c.name, False), (lambda c: "Elk" != c.name, True),
    (lambda c: c.name in {"Elk", "Bear"}, True),
    (lambda c: c.name in {"Elk", "Probe"}, False),
    (lambda c: c.name in ("Elk", "Probe"), False),
    (lambda c: {"Elk": 1}.get(c.name, 0), True),
    (lambda c: {"Probe": 1}.get(c.name, 0), False),
    (lambda c: f"cast {c.name}", False), (lambda c: "x" + c.name, False),
    (lambda c: c.name.startswith("Pro"), False),
    (lambda c: c.script == "zap", True), (lambda c: c.script == "boom", False),
    (lambda c: bool(c.script), False),
    (lambda c: {"zap": 3}.get(c.script, 0), True),
    (lambda c: "Creature" in c.types, True),
    (lambda c: "Artifact" in c.types, False),
    (lambda c: bool(c.types & {"Creature", "Land"}), True),
    (lambda c: bool({"Creature", "Land"} & c.types), True),
    (lambda c: bool({"Artifact"} & c.types), False),
    (lambda c: sorted(c.types | {"Artifact"}), True),
    (lambda c: len(c.types), False), (lambda c: "y" in c.tags, True),
    (lambda c: "x" in c.tags, False), (lambda c: sorted(c.tags), False),
    (lambda c: c.tags.isdisjoint({"y"}), True),
    (lambda c: c.is_creature, True), (lambda c: c.is_permanent, True),
    (lambda c: c.multitype, False), (lambda c: c.flying, False),
    (lambda c: c.mv, True), (lambda c: c.cost.get("G"), True),
    (lambda c: c.priority > 9, True), (lambda c: 2.0 <= c.priority, True),
    (lambda c: c.priority >= 5, False), (lambda c: 5 > c.priority, False),
    (lambda c: c.priority + 1 > 9, True), (lambda c: 1 + c.power > 4, False),
    (lambda c: max(c.power, 9), True), (lambda c: float(c.threat), False),
    (lambda c: float(c.power - c.power), True),
    (lambda c: c.power // 4 == 1, False), (lambda c: round(c.power * 0.0), True),
    (lambda c: (c.priority, c.mv) < (9.0, 1), True),
    (lambda c: (c.priority, c.mv) < (5.0, 1), False),
    (lambda c: ["G"] * c.power, False), (lambda c: ["G"] * (c.power * 0), True),
    (lambda c: {"y"} - c.types == {"y"}, True),
    (lambda c: c.toughness > 0, True), (lambda c: abs(-c.toughness) > 1, False),
]


class Lies(RP.Watch):
    """Touches nothing; or, with `rows`, says these cards' rows are those."""
    rows = {}

    def game(self, play):
        return play(), dict(self.rows)


def is_asked(src):
    """Lines of `src` that ask an identity of a card's field, straight or
    through a name bound to it in the same function."""
    out = []
    for fn in [n for n in ast.walk(ast.parse(src))
               if isinstance(n, ast.FunctionDef)]:
        held = {t.id for n in ast.walk(fn) if isinstance(n, ast.Assign)
                and isinstance(n.value, ast.Attribute)
                and n.value.attr in IS_FIELDS
                for t in n.targets if isinstance(t, ast.Name)}
        for n in ast.walk(fn):
            if (isinstance(n, ast.Compare)
                    and any(isinstance(o, (ast.Is, ast.IsNot)) for o in n.ops)
                    and any((isinstance(x, ast.Attribute)
                             and x.attr in IS_FIELDS)
                            or (isinstance(x, ast.Name) and x.id in held)
                            for x in [n.left, *n.comparators])):
                out.append(n.lineno)
    return out


IS_FIELDS = {"script", "name", "types", "tags", "priority", "threat"}


def run_cases():
    PASS.clear()
    FAIL.clear()

    passive = same_cards = True
    for d in DECKS[:1] if MUTATE else DECKS:
        cards, cmd = LISTS[d]
        run = AB.Run(d, A_SEEDS, (10, 20), audit=0)
        names = nonlands(cards)
        pairs = [(c, AB.blanked(run, cards, c.name)[i])
                 for i, c in enumerate(cards) if not c.is_land]
        whole = AB.columns_all(run, cards, cmd, 0, run.n)
        want = [[[whole[t][m][i] for m in run.metrics] for t in run.horizons]
                for i in range(run.n)]
        noted, few = [[RP.Watch(some).game(
            lambda: AB.game_row(run, cards, cmd, 5000 + i))
            for i in range(run.n)] for some in (pairs, pairs[:6])]
        branched = [RP.Branch(pairs[:6]).game(
            lambda: AB.game_row(run, cards, cmd, 5000 + i))
            for i in range(run.n)]
        passive &= ([b for b, _ in noted] == want
                    and [b for b, _ in branched] == want)
        same_cards &= [set(t) for _, t in few] == [set(t) for _, t in branched]
        assert len(names) == len(pairs)
    check("A watching changes no game, and noting touches what branching does",
          (passive, same_cards), (True, True))

    same = some = True
    for d, n in B_SEEDS.items():
        cards, cmd = LISTS[d]
        for branch in (True, False):
            run = AB.Run(d, n, (10, 20), branch=branch, audit=0)
            got = dict(x for x in AB.ablation_stream(run, nonlands(cards), 1)
                       if x)
            base = AB.columns_all(run, cards, cmd, 0, n)
            want = {k: AB.ablate(run, cards, cmd, k, base)
                    for k in nonlands(cards)}
            same &= {k: got.get(k) for k in want} == want
        some &= any(all(v == (0.0, 0.0) for v in row["20"].values())
                    for row in want.values())
    check("B the stream's rows are whole play's, and some games are not played",
          (same, some), (True, True))

    c, b = probe()
    w = RP.Watch([(c, b)])

    def touches(ask):
        return bool(w.game(lambda: ask(c))[1])
    asked = [touches(lambda c: c.toughness < 99 and c.cost and c.is_creature),
             touches(lambda c: c.mv), touches(lambda c: c.flying),
             touches(lambda c: c.__dict__),
             touches(lambda c: setattr(c, "tapped", False))]
    gone = "__getattribute__" not in vars(EN.Card)
    try:
        w.game(lambda: [].pop())
    except IndexError:
        pass
    check("C the hook: equal fields, properties, flags, __dict__, writes",
          (asked, gone, "__getattribute__" in vars(EN.Card)
           or "__setattr__" in vars(EN.Card)),
          ([False, False, True, True, True], True, False))

    wrong = []
    for k, (ask, alike) in enumerate(QUESTIONS):
        c, b = probe()
        real, blank = ask(c), ask(b)
        noted = RP.Watch([(c, b)]).game(lambda: ask(c))
        branched = RP.Branch([(c, b)]).game(lambda: ask(c))
        want = {} if alike else {0: blank}
        if ((real == blank) != alike or noted != (real, dict.fromkeys(want))
                or branched != (real, want)):
            wrong.append(k)
    check(f"D {len(QUESTIONS)} questions, each touched only if answered "
          f"differently, the branch answered by the blank", wrong, [])

    cards, cmd = LISTS["karlov"]
    run = AB.Run("karlov", 4, (10, 20), audit=0)
    names = nonlands(cards)[:20]
    truth = [{n: AB.game_row(run, AB.blanked(run, cards, n) if n else cards,
                             cmd, 5000 + i) for n in [None] + names}
             for i in range(2)]
    seed, hit = next((i, n) for i, rows in enumerate(truth)
                     for n, row in rows.items() if row != rows[None])
    want = {n: row for n, row in truth[seed].items() if n}
    AB._worker_init(AB.Run("karlov", 4, (10, 20), audit=1), names)
    caught = []
    for rows in ({}, {names.index(hit): truth[seed][None]}):
        AB._W["watch"] = lies = Lies([])
        lies.rows = rows
        try:
            AB.play_seed(seed)
            caught.append(False)
        except RuntimeError as err:
            caught.append("UNSOUND" in str(err))
    check("E the audit catches a watch that lies, and a wrong row", caught,
          [True, True])

    AB._worker_init(run, names)

    class Breaks(Lies):
        def game(self, play):
            "".join([1])
    AB._W["watch"] = Breaks([])
    base, out, fell = AB.play_seed(seed)
    joined = (base == truth[seed][None], out == want, fell)
    c, b = probe()                       # the card's power is 4, the blank's 1
    died = RP.Branch([(c, b)]).game(lambda: 1 / (c.power - 1))[1]
    AB._W["watch"] = lies = Lies([])
    lies.rows = {names.index(hit): died.get(0)}
    _, out, fell = AB.play_seed(seed)
    check("F what a stand-in cannot be, and a branch that raises, are played "
          "whole", (joined, isinstance(died.get(0), str), out, fell),
          ((True, True, 1), True, {hit: want[hit]}, 1))
    import random as _random
    rng = _random.Random(146)

    def protos():
        f = dict(name="Forest", types=frozenset({"Land"}), is_land=True,
                 produces=frozenset("G"))
        b = dict(name="Bear", types=frozenset({"Creature"}), cost={"G": 2},
                 power=2, toughness=2)
        return [EN.Card(**f), EN.Card(**f), EN.Card(**b), EN.Card(**b),
                EN.Card(name="Elk", types=frozenset({"Creature"}),
                        cost={"G": 2}, power=3, toughness=3),
                EN.Card(name="Rite", types=frozenset({"Sorcery"}),
                        cost={"G": 2}),
                EN.Card(name="Plains", types=frozenset({"Land"}),
                        is_land=True, produces=frozenset("W"))]

    same = True
    for _ in range(300):
        cards = protos()
        rng.shuffle(cards)
        for target in list(cards):
            a, b = list(cards), list(cards)
            a.remove(target)
            EN.remove_card(b, target)
            same &= [id(c) for c in a] == [id(c) for c in b]
    try:
        EN.remove_card(protos()[:2], protos()[4])
        raised = False
    except ValueError:
        raised = True
    check("G remove_card is list.remove, duplicates included", (same, raised),
          (True, True))

    class Pilot:
        """The three hooks `want_key` asks, nothing else."""
        board, hand, cfg = [], [], {}

        def __init__(self, tiers=None, ranks=None, short=None):
            self.tiers, self.ranks, self.short = tiers or {}, ranks or {}, short

        def want_tier(self, c):
            return self.tiers.get(id(c), 0)

        def lands_wanted(self, n):
            return self.short

        def land_rank(self, c):
            return self.ranks.get(id(c), 0.0)

    def spell(name, mv, priority):
        return EN.Card(name=name, types=frozenset({"Sorcery"}),
                       cost={"gen": mv}, priority=priority)

    def land(name):
        return EN.Card(name=name, types=frozenset({"Land"}), is_land=True,
                       produces=frozenset("G"))

    rng = _random.Random(148)
    same = True
    for _ in range(2000):
        pool = [land(f"L{k}") if rng.random() < 0.3
                else spell(f"S{k}", rng.randrange(0, 5),
                           rng.choice((1.0, 2.0, 2.0, 3.0)))
                for k in range(rng.randrange(1, 11))]
        g = Pilot({id(c): 1 for c in pool if rng.random() < 0.15},
                  {id(c): rng.choice((0.0, 0.5, 1.0)) for c in pool},
                  rng.random() < 0.5)
        lands, mana = rng.randrange(0, 3), rng.randrange(0, 5)
        want = max(pool, key=lambda c: EN.want_key(g, c, lands, mana))
        same &= EN.want_max(g, pool, lands, mana) is want
    check("H want_max is max over want_key, the same card", same, True)

    forest, bear, elk, big = (land("Forest"), spell("Bear", 2, 3.0),
                              spell("Elk", 2, 2.0), spell("Big", 7, 9.0))
    read = []
    real_get = object.__getattribute__

    def noting(self, name):
        if name == "priority":
            read.append(real_get(self, "name"))
        return real_get(self, name)
    EN.Card.__getattribute__ = noting
    try:
        took_land = EN.want_max(Pilot(short=True), [bear, forest, big],
                                0, 3) is forest
        short_reads = sorted(set(read))
        read.clear()
        took_bear = EN.want_max(Pilot(short=False), [big, elk, forest, bear],
                                1, 3) is bear
        band_reads = sorted(set(read))
    finally:
        del EN.Card.__getattribute__
    check("I want_max reads priority only inside the best band",
          (took_land, short_reads, took_bear, band_reads),
          (True, [], True, ["Bear", "Elk"]))

    class Broken:
        deck = "broken"

        @staticmethod
        def sim(*_a):
            return next(iter(()))
    try:
        AB._game(Broken, [], None, {}, 5007)
        got = "nothing raised"
    except StopIteration:
        got = "StopIteration"
    except RuntimeError as err:
        got = str(err)
    check("J an error names its seed", got,
          "broken, seed 5007: StopIteration()")

    rng = _random.Random(377)
    same = lazy = True
    for _ in range(500):
        pool = [spell(f"S{k}", 1, rng.choice((1.0, 2.0, 3.0)))
                for k in range(rng.randrange(0, 9))]
        good = {id(c) for c in pool if rng.random() < 0.4}
        asked = []

        def pick(cs):
            return max(cs, key=lambda c: c.priority)

        def ok(c):
            asked.append(c)
            return id(c) in good
        got = EN.best_where(pool, pick, ok)
        fit = [c for c in pool if id(c) in good]
        same &= got is (pick(fit) if fit else None)
        lazy &= got is None or all(c.priority >= got.priority for c in asked)
    check("K best_where is pick over the fit cards, asking none below it",
          (same, lazy), (True, True))

    found = {f: is_asked(open(f, encoding="utf-8").read())
             for f in sorted(glob.glob("edhmc/*.py"))}
    planted = ("def f(c):\n    s = c.tags\n    if s is None:\n"
               "        return c.priority is not None\n")
    check("L no engine asks an identity of a card's field",
          ({f: n for f, n in found.items() if n}, is_asked(planted)),
          ({}, [3, 4]))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The ablation plays only what a blank changes (§0z377)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    def first_same_cost(cards, card):
        for i, c in enumerate(cards):
            if c is card or (c.is_land == card.is_land
                             and c.cost == card.cost):
                del cards[i]
                return
        raise ValueError("not in list")

    def last_tied(g, cards, lands, mana):
        bands = [EN.want_band(g, c, lands, mana) for c in cards]
        tied = [c for c, b in zip(cards, bands) if b == max(bands)]
        best = max(EN.want_within(g, c) for c in tied)
        return [c for c in tied if EN.want_within(g, c) == best][-1]

    def plain_max(g, cards, lands, mana):
        return max(cards, key=lambda c: EN.want_key(g, c, lands, mana))

    real_hooked, real_touch = RP.Watch.hooked, RP.StandIn.answer

    @contextlib.contextmanager
    def no_writes(self):
        with real_hooked(self):
            EN.Card.__setattr__ = object.__setattr__
            yield

    def as_the_card(self, r, b):
        real_touch(self, r, r if type(b) is RP.Raised else b)
        return r

    muts = {
        "a question never touches":
            ({"B", "D", "F"}, RP.StandIn, "answer", lambda self, r, b: r),
        "a name the hook does not know is neutral":
            ({"C"}, RP, "KNOWN", RP.KNOWN | {"__dict__"}),
        "a write does not touch":
            ({"C"}, RP.Watch, "hooked", no_writes),
        "a branched question is answered as the card":
            ({"B", "D", "F"}, RP.StandIn, "answer", as_the_card),
        "the audit never audits":
            ({"E"}, AB, "_audited", lambda run, name, i: False),
        "a failed branch is taken for its row":
            ({"F"}, AB, "isinstance", lambda x, kind: False),
        "`remove_card` removes the first card with the same is_land and cost":
            ({"G"}, EN, "remove_card", first_same_cost),
        "`want_max` keeps the last of the tied cards":
            ({"H"}, EN, "want_max", last_tied),
        "`want_max` reads every card's tail":
            ({"I"}, EN, "want_max", plain_max),
        "a game's own error is passed on as it is":
            ({"J"}, AB, "_game", lambda run, d, c, cfg, s: run.sim(d, c, cfg, s)),
        "`best_where` asks every card":
            ({"K"}, EN, "best_where", lambda cards, pick, ok:
             (lambda fit: pick(fit) if fit else None)(
                 [c for c in cards if ok(c)])),
        "the scan looks at `script` only":
            ({"L"}, sys.modules[__name__], "IS_FIELDS", {"script"}),
    }
    bad = 0
    for label, (want, owner, name, value) in muts.items():
        print(f"-- {label}")
        orig = getattr(owner, name, None)
        setattr(owner, name, value)
        try:
            broke = run_cases()
        finally:
            if orig is None:
                delattr(owner, name)
            else:
                setattr(owner, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

"""Play a game once and learn, for every card, whether its blank changes it.

An ablation row is `metric(deck) - metric(deck with this card blanked)`, game
by game on the same seeds. The two games are one game until something the
engine asks is answered differently by the card and by its blank. This module
finds that point.

STAND-INS. While a game is watched, a field on which a card and its blank
differ is not handed to the engine as a value but as a stand-in that holds
both. A stand-in answers a question (`==`, `<`, `in`, `&`, truth, length) as
the card does, and first works out the blank's answer: when the two agree the
engine has learnt nothing that tells the card from its blank, and the game
goes on. Only when they differ is the card TOUCHED. So `card.name in
SOME_SET` touches a card only if the set holds it, and a sort by `priority`
only if the blank would sort elsewhere.

A stand-in is no `str`, `float` or `frozenset`, on purpose: C code that would
read the value past these methods (`"".join`, `set.update`) raises instead of
reading it.

WHEN A CARD IS TOUCHED, one of two things happens.
  `watch`   notes it: that card's blanked game has to be played.
  `branch`  forks the process there and then. The child is the blanked game
            from that point on -- its stand-ins now answer as the blank -- and
            sends its row back; the parent goes on as the untouched game. The
            shared start of the two games is played once. Needs `os.fork`.

WHAT IT IS BLIND TO, written down (§0z15): `card.script is None` asked of a
stand-in (an identity is no question it can see; `tests/test_ablation_skip`
greps for one); and state that outlives its game, such as a module cache keyed
by `id(card)` and filled in one game and read in the next. The audit games of
`tools.ablation` are the guard: a share of the games not played, and of those
branched, is played whole and must match.
"""
from __future__ import annotations

import operator
import os
import pickle
from contextlib import contextmanager
from dataclasses import fields

from edhmc.engine import Card

FIELDS = tuple(f.name for f in fields(Card))
PROPS = tuple(k for k, v in vars(Card).items() if isinstance(v, property))
# Asked of the class, not of the card: a method reads fields through the hook.
NEUTRAL = frozenset({k for k, v in vars(Card).items()
                     if k not in FIELDS and callable(v)} | {"__class__"})
KNOWN = NEUTRAL | set(FIELDS) | set(PROPS)

_ga = object.__getattribute__
_sa = object.__setattr__


class Slot:
    """One ablated card in one game."""
    __slots__ = ("card", "blank", "game", "open", "blanked", "name")

    def __init__(self, card, blank, game):
        self.card, self.blank, self.game = card, blank, game
        self.open = True           # not touched yet
        self.blanked = False       # this process plays the blanked game
        self.name = None

    def touch(self):
        if self.open:
            self.game.touched(self)


class StandIn:
    __slots__ = ("s", "r", "b")

    def __init__(self, s, r, b):
        self.s, self.r, self.b = s, r, b

    def now(self):
        """The value itself: touches."""
        self.s.touch()
        return self.b if self.s.blanked else self.r

    def answer(self, r, b):
        """The answer to a question the card answers `r` and its blank `b`."""
        s = self.s
        if s.open:
            if r is b or (type(r) is type(b) and r == b):
                return r
            s.touch()
        if not s.blanked:
            return r
        if type(b) is Raised:
            raise b.err
        return b

    def __reduce__(self):
        return (_same, (self.now(),))


def _same(x):
    return x


class Raised:
    """The blank's answer when asking it raises: the card's game must not."""
    __slots__ = ("err",)

    def __init__(self, err):
        self.err = err


def _blank(op, *args):
    try:
        return op(*args)
    except Exception as err:
        return Raised(err)


def _other(self, o):
    """The other operand as (what the card's game holds, what the blank's
    does). One of another card's is that card's question too, asked apart."""
    if isinstance(o, StandIn) and type(o) in _KINDS:
        if o.s is self.s:
            return o.r, o.b
        return None
    return o, o


def _compare(op):
    def f(self, o):
        two = _other(self, o)
        if two is not None:
            return self.answer(op(self.r, two[0]), _blank(op, self.b, two[1]))
        # Two cards: blanking either one, the other as it is now.
        mine = self.b if self.s.blanked else self.r
        its = o.b if o.s.blanked else o.r
        got = op(mine, its)
        if self.s.open:
            got = self.answer(got, _blank(op, self.b, its))
            if self.s.blanked:
                return got
        if o.s.open:
            got = o.answer(got, _blank(op, mine, o.b))
        return got
    return f


def _arith(op, wrap, back=False):
    def f(self, o):
        two = _other(self, o)
        if two is None:
            o = o.now()
            two = o, o
        r, b = ((op(two[0], self.r), _blank(op, two[1], self.b)) if back else
                (op(self.r, two[0]), _blank(op, self.b, two[1])))
        if (self.s.open and type(r) is type(b) and type(r) in wrap.HOLDS
                and r != b):
            return wrap(self.s, r, b)           # still both; a list is asked
        return self.answer(r, b)
    return f


def _ask(fn):
    def f(self):
        return self.answer(fn(self.r), _blank(fn, self.b))
    return f


class Number(StandIn):
    __slots__ = ()
    HOLDS = frozenset({int, float})
    __class__ = property(lambda self: type(self.r))
    __bool__ = _ask(bool)
    __int__ = _ask(int)
    __index__ = _ask(operator.index)
    __float__ = _ask(float)
    __repr__ = _ask(repr)
    __str__ = _ask(str)

    def __hash__(self):
        return hash(self.now())

    def __round__(self, *n):
        return self.answer(round(self.r, *n), _blank(round, self.b, *n))

    def __format__(self, spec):
        return self.answer(format(self.r, spec), _blank(format, self.b, spec))


for _n, _o in (("add", operator.add), ("sub", operator.sub),
               ("mul", operator.mul), ("truediv", operator.truediv),
               ("floordiv", operator.floordiv), ("mod", operator.mod)):
    setattr(Number, f"__{_n}__", _arith(_o, Number))
    setattr(Number, f"__r{_n}__", _arith(_o, Number, back=True))
for _n, _o in (("neg", operator.neg), ("abs", abs)):
    setattr(Number, f"__{_n}__",
            lambda self, _o=_o: Number(self.s, _o(self.r), _o(self.b))
            if self.s.open else _o(self.now()))


class Words(StandIn):
    """A `frozenset`: `types` or `tags`."""
    __slots__ = ()
    HOLDS = frozenset({frozenset})
    __class__ = property(lambda self: frozenset)
    __bool__ = _ask(bool)
    __len__ = _ask(len)
    __repr__ = _ask(repr)

    def __iter__(self):
        return iter(self.now())

    def __hash__(self):
        return hash(self.now())

    def __contains__(self, x):
        return self.answer(x in self.r, x in self.b)


for _n, _o in (("and", operator.and_), ("or", operator.or_),
               ("sub", operator.sub), ("xor", operator.xor)):
    setattr(Words, f"__{_n}__", _arith(_o, Words))
    setattr(Words, f"__r{_n}__", _arith(_o, Words, back=True))
for _n in ("isdisjoint", "issubset", "issuperset"):
    setattr(Words, _n, _compare(getattr(frozenset, _n)))


class Text(StandIn):
    """A `str`, or None for a blank's `script`."""
    __slots__ = ()
    __class__ = property(lambda self: str)
    __bool__ = _ask(bool)
    __repr__ = _ask(repr)
    __str__ = _ask(str)

    def __hash__(self):
        # The card's, in the blanked game too, so a dict filled before the
        # branch is still found after it. A lookup that finds the card's name
        # goes on to `==`, which is the question; one that does not is a miss
        # for "(blank)" as well.
        return hash(self.r)

    def __len__(self):
        return len(self.now())

    def __iter__(self):
        return iter(self.now())

    def __contains__(self, x):
        return x in self.now()

    def __format__(self, spec):
        return format(self.now(), spec)

    def __add__(self, o):
        return self.now() + o

    def __radd__(self, o):
        return o + self.now()

    def __getitem__(self, k):
        return self.now()[k]

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return getattr(self.now(), name)


for _c in (Number, Words, Text):
    for _n in ("eq", "ne", "lt", "le", "gt", "ge"):
        setattr(_c, f"__{_n}__", _compare(getattr(operator, _n)))
_KINDS = frozenset({Number, Words, Text})


def _kind(r, b):
    """The stand-in for a field the card has at `r` and its blank at `b`, or
    None: reading the field touches."""
    if isinstance(r, bool) or isinstance(b, bool):
        return None
    if isinstance(r, (int, float)) and isinstance(b, (int, float)):
        return Number
    if isinstance(r, frozenset) and isinstance(b, frozenset):
        return Words
    if isinstance(r, str):
        return Text
    return None


def spec_of(card, blank) -> list:
    """[(field, stand-in class or None, the card's value, the blank's)] for
    every field and property on which the two differ."""
    out = []
    for name in FIELDS + PROPS:
        r, b = getattr(card, name), getattr(blank, name)
        if r != b:
            out.append((name, _kind(r, b), r, b))
    return out


class Watch:
    """`pairs`: [(card, blank)] of a deck; `game(play)` runs `play()` with
    those cards watched."""

    def __init__(self, pairs):
        self.pairs = [(c, b, spec_of(c, b)) for c, b in pairs]

    def begin(self):
        self.table = table = {}
        self.slots = []
        for card, blank, spec in self.pairs:
            s = Slot(card, blank, self)
            mine = {}
            for name, kind, r, b in spec:
                mine[name] = None if kind is None else kind(s, r, b)
            s.name = mine.get("name")
            table[id(card)] = (s, mine)
            self.slots.append(s)

    @contextmanager
    def hooked(self):
        table = self.table

        def getattribute(self, name):
            got = table.get(id(self))
            if got is None:
                return _ga(self, name)
            v = got[1].get(name, table)
            if v is table:                      # the blank has the same
                if name not in KNOWN:
                    got[0].touch()
                return _ga(self, name)
            if v is None:
                got[0].touch()
                return _ga(self, name)
            return v

        def setattr_(self, name, value):
            got = table.get(id(self))
            if got is not None:
                got[0].touch()
            _sa(self, name, value)

        Card.__getattribute__ = getattribute
        Card.__setattr__ = setattr_
        try:
            yield
        finally:
            unhook()

    def touched(self, slot):
        slot.open = False
        self.table.pop(id(slot.card), None)

    def game(self, play):
        """(what `play()` returns, {index of a touched card: None})."""
        self.begin()
        with self.hooked():
            out = play()
        return out, {i: None for i, s in enumerate(self.slots) if not s.open}


def unhook():
    if "__getattribute__" in vars(Card):
        del Card.__getattribute__
        del Card.__setattr__


class Branch(Watch):
    """`game(play)`: (the untouched game's row, {index of a touched card: its
    blanked game's row}), each blanked game played from where the card was
    first touched, in a forked child."""

    def touched(self, slot):
        super().touched(slot)
        r, w = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r)
            self.pipe = w
            slot.blanked = True
            unhook()
            for s in self.slots:                # the others are themselves
                s.open = False
            for name in FIELDS:
                _sa(slot.card, name, getattr(slot.blank, name))
            if slot.name is not None:           # its hash stays the card's
                _sa(slot.card, "name", slot.name)
            return
        os.close(w)
        with os.fdopen(r, "rb") as f:
            got = f.read()
        os.waitpid(pid, 0)
        if not got:
            raise RuntimeError(f"the branched game without "
                               f"{_ga(slot.card, 'name')!r} died")
        self.rows[id(slot)] = pickle.loads(got)

    def game(self, play):
        self.rows, self.pipe = {}, None
        self.begin()
        err = None
        try:
            with self.hooked():
                out = play()
        except BaseException as e:              # noqa: B036 -- a child must
            err = e                             # never run on as its parent
            if self.pipe is None:
                raise
        if self.pipe is not None:
            try:
                with os.fdopen(self.pipe, "wb") as f:
                    f.write(pickle.dumps(repr(err) if err else out))
            finally:
                os._exit(0)
        return out, {i: self.rows[id(s)] for i, s in enumerate(self.slots)
                     if id(s) in self.rows}

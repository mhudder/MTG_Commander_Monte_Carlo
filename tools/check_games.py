#!/usr/bin/env python3
"""Play whole games and stop at every state the rules make impossible (§0z389).

    python -m tools.check_games 2000                  # every active deck
    python -m tools.check_games 2000 azusa --seed0=N -j 4
    python -m tools.check_games 2000 --gone           # where your cards went
    python -m tools.check_games 400 --mix=15          # cards in no list

A test holds a mechanism somebody thought of. This holds what must be true of
ANY game, whoever wrote the card: it plays each deck's staged list
(`build_pending`) and looks after every phase of your turn and every
opponent's turn. One line a finding: the deck, the rule, the card or number,
how many games, and a seed to replay.

YOUR SIDE
  two zones   a card object in two of library, hand, graveyard, battlefield,
              or twice in one (400.1; tokens may share a token's Card)
  stranger    a card in hand, library or graveyard that is not one of the 99,
              or your commander's (111.8, a token there is no more; 903.9)
  toughness   a creature with toughness 0 or less after the phase's state-based check
              (704.5f)
  legend      two legendary permanents of one name (704.5j)
  land drops  more lands played than there were drops (305.2)
  hand        more than seven cards after your cleanup, with nothing that
              lifts the limit (514.1)
  bad number  a count, a life total or a pool that is negative, infinite or
              not a number
  still in    0 life or less and the game goes on (704.5a)

AN OPPONENT'S
  its cards   more of a nonland card than its deck was dealt (400.7)
  its board   the count and the bodies disagree
  its life    alive at 0 life, 10 poison or 21 from your commander (704.5)
  its body    toughness 0 or less

THE GAME
  runaway     a game that takes longer than `--slow` seconds of processor time
              (40; a Scute Swarm turn leaves 20,000 tokens, and 12 seconds)
  crash       a game that raises

--mix=K (§0z393) puts K cards of the whole database in place of as many nonland
cards, other ones each game and none that a list has, their keywords played by
`edhmc.keywords` and one of them by its whole text (`tools.screen_read`): the
rules every deck shares, on cards nobody wrote them for. It ends with how often
each keyword did something, so a silent one shows.

WHAT IT CANNOT SEE. A rule that was never written breaks nothing here: an
effect that does too little is a legal game. Nor does it check mana: what was
tapped is not kept. `--gone` prints the cards that left every zone, by where
they were last seen: exile is mostly not kept as a zone, so it is a list to
READ, against each card's text, and not a verdict.
"""
import argparse
import math
import signal
import sys
import time
import traceback
from collections import Counter, defaultdict
from multiprocessing import Pool

SEED0, CHUNK = 700000, 50
ZONES = ("library", "hand", "graveyard")
NO_LIMIT = frozenset({"Reliquary Tower", "Thought Vessel", "Decanter of "
                      "Endless Water", "Spellbook", "Library of Leng",
                      "Venser's Journal", "Kruphix, God of Horizons"})


class Slow(Exception):
    pass


# ---------------------------------------------------------------------------
# The rules. Each yields (rule, what); each is a function so a test can take
# one away.
# ---------------------------------------------------------------------------
def two_zones(g, mine):
    seen = {}
    for z in ZONES:
        for c in getattr(g, z):
            if id(c) in seen:
                yield "two zones", f"{c.name}: {seen[id(c)]} + {z}"
            seen[id(c)] = z
    for p in g.board:
        c = p.card.front or p.card
        if id(c) in seen:
            yield "two zones", f"{c.name}: {seen[id(c)]} + battlefield"
        if not p.is_token:
            seen[id(c)] = "battlefield"


def stranger(g, mine):
    for z in ZONES:
        for c in getattr(g, z):
            if id(c) not in mine:
                yield "stranger", f"{c.name} in {z}"


def toughness(g, mine):
    from edhmc import opponents as OPP
    for p in g.board:
        if OPP.is_creature_now(g, p) and g.toughness_of(p) <= 0:
            yield "toughness", p.card.name


def legend(g, mine):
    from edhmc.decks._evasion import LEGENDARY
    n = Counter(p.card.name for p in g.board if p.card.name in LEGENDARY
                and not (p.is_token and "legendary" not in p.card.tags))
    for name, k in n.items():
        if k > 1:
            yield "legend", name


def numbers(g, mine):
    from edhmc.decks._keywords import KEYWORDS
    bad = [("your_life", g.your_life, -math.inf)]
    for k in ("treasures", "blood", "energy", "karlov_counters", "float_mana",
              "commander_tax", "land_drops", "land_drops_used", "extra_turns",
              "tapped_treasures", "treasures_tapped", "jitte_counters"):
        if isinstance(getattr(g, k, None), (int, float)):
            bad.append((k, getattr(g, k), 0))
    if isinstance(getattr(g, "tokens", None), dict):
        bad += [(f"tokens {k}", v, 0) for k, v in g.tokens.items()]
    for o in g.opponents:
        bad += [("an opponent's " + k, getattr(o, k), 0) for k in (
            "creatures", "mana_left", "treasures", "goaded_birds",
            "cmdr_damage", "poison")]
        bad += [("an opponent's life", o.life, -math.inf),
                ("an opponent's lands", o.deck.lands, 0)]
    bad += [(f"counter {k}", v, 0) for k, v in g.m.items()
            if isinstance(v, (int, float)) and k not in SIGNED]
    for p in g.board:
        if p.counters < 0 and p.card.name not in SHRINKS \
                and "persist" not in KEYWORDS.get(p.card.name, ()):
            bad.append((f"counters on {p.card.name}", p.counters, 0))
    for k, v, low in bad:
        if v != v or v in (math.inf, -math.inf) or v < low - 1e-9:
            yield "bad number", f"{k} {v if v != v else round(v, 2)}"


# A margin between two combats, not a count (azusa's `animated_damage`); and
# persist's -1/-1 counter, kept as a negative one.
SIGNED = frozenset({"animated_damage"})
SHRINKS = frozenset({"Twilight Shepherd"})


def still_in(g, mine):
    if g.result is None and g.your_life <= 0 and not g.life_hold:
        yield "still in", "you"


def its_cards(g, mine):
    for o in g.opponents:
        if not o.alive or id(o) not in W.theirs:
            continue
        had, n = W.theirs[id(o)], owned(o)
        for name in n:
            if n[name] > had[name]:
                yield "its cards", f"{name} x{n[name]}, dealt {had[name]}"


def owned(o) -> Counter:
    """An opponent's own nonland cards wherever they are, by name."""
    from edhmc.pod_decks import Card
    d = o.deck
    out = [getattr(c, "card", c) for c in (*d.library, *d.hand, *d.graveyard)]
    out += [b.card for b in o.bodies] + [p.card for p in o.perms]
    return Counter(c.name for c in out if isinstance(c, Card)
                   and not c.taken and c.kind != "land")


def its_board(g, mine):
    from edhmc import opponents as OPP
    for o in g.opponents:
        if not o.alive:
            continue
        if int(o.creatures) < len(o.bodies):
            yield "its board", "more bodies than its count"
        for b in o.bodies:
            if b.toughness <= 0:
                yield "its body", b.card.name if b.card else "a token"
        if g.result is None and (o.life <= 0 or o.poison >= 10
                                 or o.cmdr_damage >= 21):
            yield "its life", (f"life {o.life:.0f}, poison {o.poison}, "
                               f"commander {o.cmdr_damage:.0f}")


RULES = [two_zones, stranger, toughness, legend, numbers, still_in, its_cards,
         its_board]


def drops(g, most):
    """`most`: the drops you had at the turn's best (Azusa may die attacking
    after the lands she allowed, an Exploration in the phase it came in)."""
    if g.land_drops_used > most:
        yield "land drops", f"{g.land_drops_used} of {most}"


def hand_size(g):
    if len(g.hand) > 7 and not any(p.card.name in NO_LIMIT for p in g.board):
        yield "hand", f"{len(g.hand)} after cleanup"


# ---------------------------------------------------------------------------
# One game, looked at
# ---------------------------------------------------------------------------
class Watch:
    def __init__(self):
        self.found = {}                       # (rule, what) -> (seed, where)
        self.gone = Counter()
        self.mine = self.last = None
        self.phase, self.drops = "", 0
        self.theirs = {}
        self.seed = None

    def begin(self, seed):
        self.seed, self.mine, self.last = seed, None, {}

    def dealt(self, g):
        """Before the first draw: which cards there are."""
        self.mine = {id(c): c.name for c in (*g.library, *g.hand)}
        self.last = {k: "library" for k in self.mine}
        self.mine[id(g.commander)] = g.commander.name
        self.last[id(g.commander)] = "gone"
        self.theirs = {}
        for o in g.opponents:
            self.theirs[id(o)] = owned(o)
            if o.deck.head is not None:
                self.theirs[id(o)][o.deck.head.name] += 1

    def add(self, rows, where):
        for rule, what in rows:
            self.found.setdefault((rule, what), (self.seed, where))

    def look(self, g, where):
        if self.mine is None:
            return
        for rule in RULES:
            self.add(rule(g, self.mine), f"turn {g.turn}, {where}")
        self.track(g, where)

    def track(self, g, where):
        """Where each of the 99 is, and which are nowhere any more."""
        now = {}
        for z in ZONES:
            for c in getattr(g, z):
                now[id(c)] = z
        for p in g.board:
            now[id(p.card.front or p.card)] = "battlefield"
        for k, z in self.last.items():
            if k not in now and z != "gone":
                self.gone[(self.mine[k], z, where.split(" of ")[0])] += 1
        self.last = {k: now.get(k, "gone") for k in self.mine}


W = Watch()


def install():
    """Wrap the shared turn: every phase of every engine, and each seat."""
    from edhmc import engine as EN
    from edhmc import opponents as OPP
    real_play = EN.BaseGame.play_your_turn
    real_hand = EN.BaseGame.opening_hand
    real_round = OPP.pod_phase
    done = set()

    def wrap(cls):
        if cls in done:
            return
        done.add(cls)
        for phase in EN.BaseGame.TURN_PHASES:
            name = "turn_" + phase
            real = getattr(cls, name)

            def step(self, real=real, phase=phase):
                W.phase = phase
                return real(self)
            setattr(cls, name, step)
        count = getattr(cls, "land_drops_for_turn", None)
        if count is not None:
            def allowed(self, *a, **k):
                n = count(self, *a, **k)
                W.drops = max(W.drops, n)
                return n
            cls.land_drops_for_turn = allowed

    def opening_hand(self, *a, **k):
        W.dealt(self)
        return real_hand(self, *a, **k)

    def play(self, *a, **k):
        wrap(type(self))
        W.drops = 0
        out = real_play(self, *a, **k)
        if self.result is None:
            W.add(drops(self, max(W.drops, self.land_drops)),
                  f"turn {self.turn}")
            W.add(hand_size(self), f"turn {self.turn}")
        return out

    def pod_round(g, *a, **k):
        out = real_round(g, *a, **k)
        W.look(g, "the pod's round")
        return out
    real_sba = OPP.state_based

    def settled(g):
        """Once the phase's state-based actions are done."""
        real_sba(g)
        if getattr(g, "pod_seat", None) is None and not g.in_pod_phase:
            W.drops = max(W.drops, g.land_drops)
            W.look(g, W.phase)
    OPP.state_based = settled
    EN.BaseGame.play_your_turn = play
    EN.BaseGame.opening_hand = opening_hand
    OPP.pod_phase = pod_round
    # an engine with a hand of its own calls the base's by name
    for cls in subclasses(EN.BaseGame):
        if "opening_hand" in vars(cls):
            own = vars(cls)["opening_hand"]

            def mulligan(self, *a, own=own, **k):
                W.dealt(self)
                return own(self, *a, **k)
            cls.opening_hand = mulligan


def subclasses(cls):
    for c in cls.__subclasses__():
        yield c
        yield from subclasses(c)


_D = {}


def _init(slow, cfg, mix=0):
    from edhmc.registry import DECKS                               # noqa: F401
    install()
    _D.update(slow=slow, cfg=cfg, mix=mix, fired=Counter())

    def late(*a):
        raise Slow()
    signal.signal(signal.SIGVTALRM, late)


def mixed(deck, cards, seed, k):
    """`cards` with `k` nonland ones swapped for cards of the database, the
    first of them played by its handlers (`screen_play.Cur`)."""
    import random
    from tools import card_db as DB
    from tools import screen_play as P
    from tools import screen_read as R
    if deck not in _D.setdefault("pool", {}):
        P.install(deck)
        rows = [r for r in DB.for_deck(deck) if not {
            "Land", "Planeswalker", "Battle", "Conspiracy"} & set(
                r["type"].split(" // ")[0].split("\u2014")[0].split())]
        kw = [r for r in rows if any(R.KC.specs(r).values())]
        _D["pool"][deck] = rows, kw
    rows, kw = _D["pool"][deck]
    rng = random.Random(f"{deck} {seed}")
    want = [rng.choice(kw if j % 2 else rows)["name"] for j in range(k)]
    out, at = list(cards), [i for i, c in enumerate(cards) if not c.is_land]
    prios = [c.priority for c in cards if not c.is_land]
    P.Cur.card = None
    for name, i in zip(dict.fromkeys(want), rng.sample(at, k)):
        p = R.read(name)
        out[i] = p.card(rng.choice(prios))
        if P.Cur.card is None:
            P.Cur.card, P.Cur.on = out[i], p.handlers()
            P.Cur.name, P.Cur.fires = name, 0
    return out


def play_seeds(job):
    """{(rule, what): [games, seed, where]} and the vanished, of a chunk."""
    from edhmc.experiment import DEFAULT_CFG
    from edhmc.pending import build_pending
    from edhmc.registry import DECKS
    deck, lo, hi = job
    cards, cmd = build_pending(deck)
    cfg = dict(DEFAULT_CFG, turns=20, **_D["cfg"])
    out, gone, longest = {}, Counter(), 0.0
    _D["fired"] = Counter()
    for s in range(lo, hi):
        W.begin(s)
        W.found, W.gone = {}, Counter()
        t = time.perf_counter()
        signal.setitimer(signal.ITIMER_VIRTUAL, _D["slow"])
        try:
            r = DECKS[deck].sim(mixed(deck, cards, s, _D["mix"])
                                if _D["mix"] else list(cards), cmd, cfg, s)
            _D["fired"].update({k: v for k, v in r.items()
                                if k.startswith("kw_") and v})
        except Slow:
            W.found[("runaway", f"past {_D['slow']} seconds")] = (s, "")
        except Exception as e:                                # noqa: BLE001
            at = traceback.extract_tb(e.__traceback__)[-1]
            W.found[("crash", f"{type(e).__name__} {e} at "
                     f"{at.filename.split('/')[-1]}:{at.lineno}")] = (s, "")
        finally:
            signal.setitimer(signal.ITIMER_VIRTUAL, 0)
        longest = max(longest, time.perf_counter() - t)
        for k, (seed, where) in W.found.items():
            row = out.setdefault(k, [0, seed, where])
            row[0] += 1
        gone.update(W.gone)
    return deck, out, gone, longest, _D["fired"]


def run(n, decks, seed0=SEED0, jobs=4, slow=40.0, cfg=None, mix=0):
    tasks = [(d, lo, min(lo + CHUNK, seed0 + n))
             for lo in range(seed0, seed0 + n, CHUNK) for d in decks]
    found, gone, longest = defaultdict(dict), defaultdict(Counter), {}
    done, fired = 0, Counter()
    with Pool(jobs, _init, (slow, cfg or {}, mix)) as p:
        for d, out, left, t, kw in p.imap_unordered(play_seeds, tasks):
            done += 1
            for k, (m, seed, where) in out.items():
                row = found[d].setdefault(k, [0, seed, where])
                row[0] += m
                if seed < row[1]:
                    row[1:] = [seed, where]
            gone[d].update(left)
            longest[d] = max(longest.get(d, 0), t)
            fired.update(kw)
    if done != len(tasks):
        raise SystemExit(f"{len(tasks) - done} chunks never came back")
    longest["fired"] = fired
    return found, gone, longest


def active() -> list:
    from edhmc.registry import DECKS, DRAFT, SUSPENDED
    return [d for d in DECKS if d not in SUSPENDED
            and (d not in DRAFT or d == "house")]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("n", type=int)
    p.add_argument("decks", nargs="*")
    p.add_argument("--seed0", type=int, default=SEED0)
    p.add_argument("--slow", type=float, default=40.0)
    p.add_argument("--gone", action="store_true")
    p.add_argument("--mix", type=int, default=0)
    p.add_argument("-j", type=int, default=4)
    a = p.parse_args(argv)
    decks = a.decks or active()
    found, gone, longest = run(a.n, decks, a.seed0, a.j, a.slow, mix=a.mix)
    total = 0
    print(f"{a.n:,} games a deck, seeds {a.seed0}.., T20")
    for d in decks:
        rows = sorted(found[d].items(), key=lambda kv: (kv[0][0], -kv[1][0]))
        total += len(rows)
        print(f"\n{d}: {len(rows) or 'no'} finding(s); longest game "
              f"{longest[d]:.1f}s")
        for (rule, what), (m, seed, where) in rows:
            print(f"  {rule:<11} {what:<60} {m:>6} games  seed {seed} {where}")
        if a.gone:
            for (name, z, where), m in gone[d].most_common():
                print(f"  gone  {name:<40} from {z:<12} in {where:<16} {m}")
    if a.mix:
        print("\nwhat the keywords did: " + ", ".join(
            f"{k[3:]} {v:.0f}" for k, v in longest["fired"].most_common()))
    print(f"\n{total} finding(s)")
    return 1 if total else 0


if __name__ == "__main__":
    sys.exit(main())

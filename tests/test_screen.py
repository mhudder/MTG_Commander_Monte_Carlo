#!/usr/bin/env python3
"""The automatic card screen (§0z389): `tools.screen`, `screen_read` and
`screen_play`.

    python -m tests.test_screen
    python -m tests.test_screen --mutate   # 8 mutations, exact sets

  A  with no candidate the wrapped engine plays the unwrapped game, every
     output key, in all eight decks
  B  a card's text is played when it says: Beast Whisperer draws for a creature
     spell and not for a sorcery; Primeval Bounty's landfall gains 3
  C  a lord counts others, not itself; Loxodon Warhammer is on one creature
  D  a line nothing plays is listed as unread, and nothing hangs on it
  H  Angelic Accord's Angel at 4 life gained, none at 3
  E  Smothering Tithe hears an opponent's draw, and not one it paid for
  F  only a seed that shows the slot early is played, and the row is scaled
     by their share
  G  a pool: legal in the deck, not in it, under the price
  K  the slot each deck lends (`CUT`) is a card of its list as staged

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets: beside each one below.

It wraps the engines' classes for the life of this process, which is why it
must stay a module of its own (`tests/__main__` runs each in its own).
"""
import sys

import edhmc.engine as EN
import edhmc.pod_events as PE
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.registry import DECKS
from tests import _pod as P
from tools import screen as SC
from tools import screen_play as SP
from tools import screen_read as SR

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = dict(DEFAULT_CFG, turns=20)
LIST = {d: build_pending(d) for d in SC.CUT}
SEEDS = range(500, 503)


def played(sim, deck):
    cards, cmd = LIST[deck]
    return [sorted((k, repr(v)) for k, v in sim(
        list(cards), cmd, dict(CFG), s).items()) for s in SEEDS]


BARE = {d: played(DECKS[d].sim, d) for d in SC.CUT}        # before `install`
ENGINE = {d: SP.install(d) for d in SC.CUT}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(deck, name, *others):
    """Turn 3, quiet opponents, `name` read from its text on your board."""
    cards, cmd = LIST[deck]
    g = P.quiet(ENGINE[deck][1](list(cards), cmd, dict(CFG), 7))
    g.board, g.hand, g.graveyard, g.turn = EN.Board(), [], [], 3
    p = SR.read(name)
    SP.Cur.card = p.card(5.0)
    SP.Cur.on, SP.Cur.name, SP.Cur.fires = p.handlers(), name, 0
    for c in (SP.Cur.card, *others):
        g.board.append(EN.Permanent(card=c, sick=False))
    SP.flush(g)
    return g


def body(name, power=2):
    return EN.Card(name=name, types=frozenset({"Creature"}), power=power,
                   toughness=2, cost={"gen": 2})


def run_cases():
    PASS.clear()
    FAIL.clear()
    SP.Cur.card = None
    check("A with no candidate every game is the engine's own",
          [d for d in SC.CUT
           if played(ENGINE[d][0].simulate, d) != BARE[d]], [])

    g = game("azusa", "Beast Whisperer")
    SP.call(g, "cast", body("Bear"))
    one = len(g.hand)
    SP.call(g, "cast", EN.Card(name="Rite", types=frozenset({"Sorcery"})))
    b = game("azusa", "Primeval Bounty")
    life = b.your_life
    b.board.append(EN.Permanent(card=next(
        c for c in LIST["azusa"][0] if c.name == "Forest")))
    SP.flush(b)
    check("B a draw for a creature spell alone; landfall gains 3",
          (one, len(g.hand), b.your_life - life), (1, 1, 3))

    g = game("karlov", "Benalish Marshal", body("Bear"), body("Cub", 1))
    team = [g.power_of(p) for p in g.board], g.toughness_of(g.board[0])
    w = game("karlov", "Loxodon Warhammer", body("Bear"), body("Cub", 1))
    SP.S(w)["host"] = w.board[1]
    check("C others get +1/+1, not itself; the Warhammer's +3/+0 on one",
          (*team, [w.power_of(p) for p in w.board[1:]]), ([3, 3, 2], 3, [5, 1]))

    def accord(n):
        g = game("karlov", "Angelic Accord")
        SP.note_gain(g, n)
        SP.call(g, "end")
        return sum(p.is_token for p in g.board)
    check("H Angelic Accord: at 4 life gained, not at 3",
          (accord(4), accord(3)), (1, 0))

    p = SR.read("Panharmonicon")
    check("D what is not played is listed",
          (p.share, len(p.unread), bool(p.on)), (0.0, 1, False))

    def tithe(mana):
        g = game("karlov", "Smothering Tithe")
        o = g.opponents[0]
        o.mana_left = mana
        was = g.treasures
        PE.tell(g, "draw", o)
        return g.treasures - was
    check("E Smothering Tithe: a Treasure unpaid, none paid",
          (tithe(0), tithe(9)), (1, 0))

    SP.Cur.card = None
    arms = dict(SC.W)
    peeked = EN.BaseGame.opening_hand
    SC.init("karlov", [])
    seen = [s for s in range(4000, 4200) if SC.seen_early(s)]
    cards, cmd = LIST["karlov"]
    slot = next(c for c in cards if c.name == SC.CUT["karlov"])
    deep = []
    for s in range(4000, 4200):
        g = ENGINE["karlov"][1](list(cards), cmd, dict(CFG), s)
        peeked(g)
        top = g.hand + g.library[7 - SC.DEPTH["karlov"]:]
        deep += [s] if any(c.name == slot.name for c in top) else []
    EN.BaseGame.opening_hand = peeked
    del EN.BaseGame._peeked
    SC.W.clear()
    SC.W.update(arms)
    r = SC.tally([[1, 10, 0], [0, 0, 2], [0, 10, 0], [1, 0, 2]], 0.2)
    check("F the seeds are those that show the slot early; rows are scaled",
          (seen == deep, 20 < len(seen) < 60, r["win"], r["dmg"]),
          (True, True, 0.1, 1.0))

    mine = {c.name for c in LIST["karlov"][0]}
    rows = SC.pool("karlov", 40, 5.0, True)
    check("G a pool of forty, none in the deck, none over $5, half read",
          (len(rows), [p.name for p in rows if p.name in mine
                       or p.row["usd"] > 5 or p.share < 0.5
                       or not set(p.row["ci"]) <= set("WB")]), (40, []))
    check("K every deck's slot is in its list",
          [d for d, c in SC.CUT.items()
           if c not in {x.name for x in LIST[d][0]}], [])
    SP.Cur.card = None
    return set(FAIL)


MUTATIONS = {
    "every seed is played": (SC, "seen_early", lambda s: True, {"F"}),
    "a row is not scaled": (SC, "tally", lambda rows, share, real=SC.tally:
                            real(rows, 1.0), {"F"}),
    "a filter lets everything by": (
        SR, "filter_fn", lambda f: (lambda g, c, perm=None: True, None),
        {"B"}),
    "nobody pays a tax": (PE, "pays", lambda g, o, tax: False, {"E"}),
    "an opponent is not heard": (SR, "POD", {}, {"E"}),
    # (H was in this set before its first run: an ability of a STEP does not
    # go through `hang`.)
    "no event is hung": (SR, "hang", lambda *a: False, {"B", "E"}),
    "a slot the owner has cut": (SC, "CUT", {
        **SC.CUT, "azusa": "Storm Cauldron"}, {"K"}),
    "an if is always true": (SR, "condition", lambda w: lambda g: True, {"H"}),
}


def main() -> int:
    if not MUTATE:
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    good = 0
    for label, (obj, attr, value, want) in MUTATIONS.items():
        real = getattr(obj, attr)
        setattr(obj, attr, value)
        try:
            broke = run_cases()
        finally:
            setattr(obj, attr, real)
        ok = broke == want
        good += ok
        print(f"   {label}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    n = len(MUTATIONS)
    print(f"{good} passed, {n - good} failed ({n} mutations, exact sets)")
    return 0 if good == n else 1


if __name__ == "__main__":
    sys.exit(main())

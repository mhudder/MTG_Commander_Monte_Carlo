#!/usr/bin/env python3
"""The automatic card screen (§0z389): `tools.screen`, `screen_read` and
`screen_play`.

    python -m tests.test_screen
    python -m tests.test_screen --mutate   # 10 mutations, exact sets

  A  with no candidate the wrapped engine plays the unwrapped game, every
     output key, in all eight decks
  B  a card's text is played when it says: Beast Whisperer draws for a creature
     spell and not for a sorcery; Primeval Bounty's landfall gains 3
  C  a lord counts others, not itself; Loxodon Warhammer is on one creature
  D  a line nothing plays is listed as unread, and nothing hangs on it
  H  Angelic Accord's Angel at 4 life gained, none at 3
  L-T  what is lent, Sagas, kicker clauses, cost reduction, extra turns and
     combats, token doublers, prices in life, clones, no mana cost (§0z393)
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
import edhmc.keywords as KW
import edhmc.opponents as OPP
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
    if "wake" in SP.Cur.on:
        KW.wake(g)
    for c in (SP.Cur.card, *others):
        g.board.append(EN.Permanent(card=c, sick=False))
    SP.flush(g)
    return g


def body(name, power=2):
    return EN.Card(name=name, types=frozenset({"Creature"}), power=power,
                   toughness=2, cost={"gen": 2})


def land():
    return EN.Card(name="Any land", types=frozenset({"Land"}), is_land=True,
                   produces=frozenset("WB"))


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
        PE.tell(g, "draw", o)
        return sum("Treasure" in p.card.name for p in g.board)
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

    # ---- §0z393: keywords, actions and the patterns read since -------------
    g = game("karlov", "Loxodon Warhammer", body("Bear"))
    SP.S(g)["host"] = g.board[1]
    lent = [OPP.keyword_granted(g, g.board[1], "trample"),
            OPP.lifelink_of(g, g.board[1]), OPP.lifelink_of(g, g.board[0])]
    g = game("karlov", "Always Watching", body("Bear"))
    check("L what it lends: trample and lifelink to one, vigilance to all",
          (*lent, OPP.vigilant(g, g.board[1])), (True, True, False, True))

    def saga(turns):
        g = game("karlov", "History of Benalia")
        for _ in range(turns):
            SP.call(g, "pre")
        return (sum("Knight" in p.card.name for p in g.board),
                "History of Benalia" in [p.card.name for p in g.board])
    check("M a Saga's chapters, gone after the third",
          [saga(k) for k in range(3)], [(1, True), (2, True), (2, False)])

    def kicked(tag):
        g = game("karlov", "Josu Vess, Lich Knight")
        KW.wake(g)
        p = g.board[0]
        if tag:
            g.kw.tags[id(p)] = tag
        SP.call(g, "enter")
        return sum("Zombie" in q.card.name for q in g.board)
    check("N eight Zombies if it was kicked, none if not",
          (kicked(("kicked", 1)), kicked(None)), (8, 0))

    g = game("karlov", "Pearl Medallion")
    KW.wake(g)
    white, black = (EN.Card(name="X", types=frozenset({"Sorcery"}),
                            cost={"gen": 2, c: 1}) for c in "WB")
    check("O a Medallion makes white spells cheaper, not black",
          [EN._ways(c, dict(c.cost), [], g)[0][0] for c in (white, black)],
          [{"gen": 1, "W": 1}, {"gen": 2, "B": 1}])

    def turns(name):
        g = game("karlov", name)
        SP.Cur.on.get("spell", print)(g, SP.Cur.card)
        return SP.S(g)["var"].get("turns", 0)
    g = game("karlov", "Aurelia, the Warleader")
    SP.call(g, "attack", [g.board[0]])
    check("P Time Warp owes a turn, Aurelia a combat",
          (turns("Time Warp"), SP.S(g)["turn"].get("combats")), (1, 1))
    g = game("karlov", "Anointed Procession")
    g.make_tokens(2, 1, 1, "Soldier")
    SP.flush(g)
    n = sum(p.is_token for p in g.board)
    SP.flush(g)
    check("Q two tokens are four, once",
          (n, sum(p.is_token for p in g.board)), (4, 4))
    g = game("karlov", "Greed", *(land() for _ in range(3)))
    life = g.your_life
    SP.call(g, "main2")
    SP.call(g, "main2")
    check("R a price in life and mana, once a turn",
          (len(g.hand), life - g.your_life), (1, 2))
    g = game("karlov", "Clone", body("Bear"), body("Titan", 6))
    n = [p.card.name for p in g.board]
    check("S a Clone is your best creature", sorted(n),
          ["Bear", "Titan", "Titan"])
    p = SR.read("Ancestral Vision")
    check("T no mana cost is not free (202.1b)",
          (p.fields["cost"], p.specs), ({"gen": 99}, {
              "Ancestral Vision": {"suspend": (4, {"U": 1})}}))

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
        {"B", "O"}),
    "nobody pays a tax": (PE, "pays", lambda g, o, tax: False, {"E"}),
    "an opponent is not heard": (SR, "POD", {}, {"E"}),
    # (H was in this set before its first run: an ability of a STEP does not
    # go through `hang`.)
    "no event is hung": (SR, "hang", lambda *a: False, {"B", "E", "N", "P"}),
    "nothing is lent": (KW, "granted", lambda g, p, k: False, {"L"}),
    "a Saga stays on its first chapter": (
        SP, "chapter", lambda last, acts: lambda g, s: [
            a(g, s, 1) for a in acts.get(1, ())], {"M"}),
    "a slot the owner has cut": (SC, "CUT", {
        **SC.CUT, "azusa": "Storm Cauldron"}, {"K"}),
    "an if is always true": (SR, "condition", lambda *a: lambda g, s: True, {"H", "N"}),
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

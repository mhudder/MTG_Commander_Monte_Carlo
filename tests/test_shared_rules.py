#!/usr/bin/env python3
"""§0z400: the shared rules, asked of EVERY engine. A deck cannot play one of
them its own way: each case runs on each deck's own Game class.

    python -m tests.test_shared_rules
    python -m tests.test_shared_rules --mutate   # 8 mutations, exact sets

CASES, every one on all the engines
  A  Lightning Greaves on a creature cast this turn: haste, and shroud, for it
     and nothing else; moved on, it is summoning sick again
  B  Whispersilk Cloak with one land: not worn. With two: worn, both tapped,
     unblockable and shrouded
  C  Greaves on nobody protect nobody; on the commander, the commander
  D  Equipment falls off a creature that left (301.5c); nothing is lost
  E  Skullclamp's bearer dies to the pod: two cards
  F  a blinked creature: a new object, untapped, sick, no counters, bare; a
     token stays in exile
  G  a token tagged "reach" and "deathtouch" has them
  H  Heroic Intervention: hexproof and indestructible to the end of that
     opponent's turn, not into the next one's
  I  the last opponent's goaded Birds attack you; while it has a rival, them
  J  Chaos Warp: the card is shuffled in and the top permanent comes in

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  equip costs nothing                        -> B
  Greaves give no haste                      -> A
  shroud is read by presence                 -> C
  a fallen host keeps its gear               -> D
  the bearer's death is unheard              -> E
  a grant lasts one event                    -> H
  the last Birds stay home                   -> I
  Chaos Warp gives nothing back              -> J
"""
import sys
from types import SimpleNamespace

import edhmc.engine as EN
import edhmc.opponents as OPP
from edhmc import attach as AT
from edhmc import pod_decks as PD
from edhmc.pending import build_pending
from edhmc.experiment import DEFAULT_CFG
from edhmc.registry import DECKS
from tests import _pod as P
from tests.test_hook_protocol import engine_classes

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
NAMES = [d for d in DECKS if d not in ("saga", "dathon")]
CLASSES = {d: next(c for c in engine_classes()
                   if c.__module__ == f"edhmc.{DECKS[d].engine}")
           for d in NAMES}
LISTS = {d: build_pending(d) for d in NAMES}


def check(label, got, want):
    """`got` is one answer a deck."""
    bad = {d: v for d, v in got.items() if v != want}
    (FAIL if bad else PASS).append(label.split(" ")[0])
    print(f"  {'FAIL' if bad else 'PASS'}  {label}"
          + (f"   got {bad!r}, want {want!r}" if bad else ""))


def card(name, kind, power=0, toughness=0, **more):
    return EN.Card(name=name, types=frozenset(kind.split()), power=power,
                   toughness=toughness, **more)


def game(deck, *names, lands=0, commander=False):
    import random
    lst, cmd = LISTS[deck]
    cls = CLASSES[deck]
    seed = random.Random(7) if deck == "rendmaw" else 7
    g = P.quiet(cls(list(lst), cmd, dict(DEFAULT_CFG, turns=20,
                                         watch=frozenset()), seed))
    g.opening_hand()
    g.library.extend(g.hand)
    g.hand, g.board, g.turn = [], EN.Board(), 6
    for _ in range(lands):
        colour = next(iter(cmd.cost.keys() - {"gen", "C"}))
        g.board.append(EN.Permanent(card=EN.Card(
            name="Wastes", types=frozenset({"Land"}), is_land=True,
            produces=frozenset({colour})), sick=False))
    for n in names:
        put(g, card(n, "Artifact"))
    if commander:
        g.commander_cast = True
        put(g, cmd)
    return g


def put(g, c, sick=False, **more):
    p = EN.Permanent(card=c, sick=sick, base_p=c.power, base_t=c.toughness,
                     **more)
    g.board.append(p)
    return p


def bear(g, name="Bear", **more):
    return put(g, card(name, "Creature", 3, 3), **more)


def every(fn):
    return {d: fn(d) for d in NAMES}


def greaves(d):
    g = game(d, "Lightning Greaves")
    a, b = bear(g, sick=True), bear(g, "Ox")
    AT.equip(g, "Lightning Greaves", a)
    on = a.sick, OPP.untargetable(g, a), OPP.untargetable(g, b)
    AT.equip(g, "Lightning Greaves", b)
    return on, a.sick, OPP.untargetable(g, a)


def cloak(d):
    out = []
    for n in (1, 2):
        g = game(d, "Whispersilk Cloak", lands=n)
        a = bear(g)
        ok = AT.equip(g, "Whispersilk Cloak", a)
        out.append((ok, sum(p.tapped for p in g.board),
                    id(a) in OPP.unblockable_ids(g), OPP.untargetable(g, a)))
    return out


def commander(d):
    g = game(d, "Lightning Greaves", commander=True)
    g.cfg["shroud_sources"] = ("Lightning Greaves",)
    was = OPP.commander_shrouded(g)
    AT.wear_step(g)
    return was, OPP.commander_shrouded(g)


def fell(d):
    g = game(d, "Swiftfoot Boots", lands=1)
    a = bear(g)
    AT.equip(g, "Swiftfoot Boots", a)
    g.board.remove(a)
    return AT.bearer(g, "Swiftfoot Boots"), g.has("Swiftfoot Boots")


def clamped(d):
    g = game(d, "Skullclamp")
    a = bear(g)
    AT.attach(g, g.board[0], a)
    size = AT.bonus(g, a)
    AT.wearer_died(g, a)
    return size, len(g.hand)


def blinked(d):
    g = game(d, "Lightning Greaves")
    a = bear(g, counters=2)
    a.tapped = True
    AT.equip(g, "Lightning Greaves", a)
    b = AT.blink(g, a)
    t = AT.blink(g, bear(g, "Token", is_token=True))
    return (b is a, b.tapped, b.sick, b.counters, AT.worn(g, b), t,
            len(g.board))


def tagged(d):
    g = game(d)
    t = put(g, card("Snake token", "Creature", 1, 1,
                    tags=frozenset({"reach", "deathtouch"})), is_token=True)
    return OPP.reach_of(g, t), OPP.own_deathtouch(g, t)


def intervention(d):
    g = game(d)
    a = bear(g)
    g.pod_seat = 0
    OPP.grant_team(g, SimpleNamespace(name="Heroic Intervention"))
    now = OPP.untargetable(g, a), OPP.is_hardy(g, a)
    g.pod_seat = 1
    return now, OPP.untargetable(g, a), OPP.is_hardy(g, a)


def birds(d):
    out = []
    for alive in (1, 2):
        g = game(d)
        for o in g.opponents[alive:]:
            o.life, o.alive = 0, False
        g.opponents[0].goaded_birds = 3.0
        life, his = g.your_life, g.opponents[1].life
        OPP.goaded_combat(g, 0)
        out.append((life - g.your_life, his - g.opponents[1].life))
    return out


def warp(d):
    g = game(d)
    o = g.opponents[0]
    kind = {k: next(c for c in PD.cards() if c.kind == k)
            for k in ("creature", "land", "counter")}
    out = []
    for k in ("creature", "land", "counter"):
        o.deck.library = [kind[k]] * 3
        n = len(o.bodies), o.deck.lands, len(o.deck.library)
        PD.warped(g, o, None)
        out.append((len(o.bodies) > n[0], o.deck.lands - n[1],
                    len(o.deck.library) - n[2]))
    return out


def run_cases():
    PASS.clear()
    FAIL.clear()
    check("A Greaves: haste and shroud follow the wearer", every(greaves),
          ((False, True, False), True, False))
    check("B the Cloak's {2} is paid", every(cloak),
          [(False, 0, False, False), (True, 2, True, True)])
    check("C the commander is shrouded by what it wears", every(commander),
          (False, True))
    check("D gear falls off what left", every(fell), (None, True))
    check("E Skullclamp's bearer dies: two cards", every(clamped),
          ((1, -1), 2))
    check("F a blink is a new object", every(blinked),
          (False, False, True, 0, [], None, 2))
    check("G a token's own keywords", every(tagged), (True, True))
    check("H a team grant lasts that turn", every(intervention),
          ((True, True), False, False))
    check("I the last Birds attack you", every(birds), [(6.0, 0), (0, 6.0)])
    check("J Chaos Warp gives a permanent back", every(warp),
          [(True, 0, -1), (False, 1, -1), (False, 0, 0)])
    return set(FAIL)


def presence(g):
    return any(g.has(n) for n in g.cfg.get("shroud_sources", ()))


MUTS = (
    ("equip costs nothing", {"B"}, AT, "GEAR",
     {k: EN._replace(v, cost={}) for k, v in AT.GEAR.items()}),
    ("Greaves give no haste", {"A"}, AT, "GEAR",
     {k: EN._replace(v, haste=False) for k, v in AT.GEAR.items()}),
    ("shroud is read by presence", {"C"}, OPP, "commander_shrouded", presence),
    ("a fallen host keeps its gear", {"D"}, AT, "_here", lambda g, p: True),
    ("the bearer's death is unheard", {"E"}, AT, "wearer_died",
     lambda g, p: None),
    ("a grant lasts one event", {"H"}, OPP, "grant_team",
     lambda *a, **k: None),
    ("the last Birds stay home", {"I"}, OPP, "birds_attack_you",
     lambda g, o: None),
    ("Chaos Warp gives nothing back", {"J"}, PD, "warped",
     lambda *a: None),
)


def main() -> int:
    if not MUTATE:
        print("§0z400: the shared rules, on every engine\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, where, name, new in MUTS:
        print(f"-- {label}")
        old = getattr(where, name)
        setattr(where, name, new)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, old)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

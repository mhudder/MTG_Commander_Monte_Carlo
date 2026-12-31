#!/usr/bin/env python3
"""The stack: an answer is a spell that can be answered (§0z345).

    python -m tests.test_stack
    python -m tests.test_stack --mutate    # 8 mutations, exact

CASES
  A  last in, first out: your spell, its counterspell, yours at that, theirs at
     yours; whoever casts last wins, each pays, and the stack is empty after
  B  you fight for a spell worth `counter_war_bar`, with the cheapest that hits
     and the mana you have
  C  a spell that can't be countered is never answered; split second is one
  D  the opponent whose removal you answer may counter the answer: paid for, in
     the graveyard, nothing saved, and a Teferi's Protection countered did not
     phase you out or go to exile; without mana or a counterspell it cannot,
     and it is asked once about each spell
  E  a rival counters the spell that would win an opponent the game, not a
     small one it does not fear, and the caster may fight back
  F  a rival counters a wrath by the board it would lose; with no board, never;
     the creatures live
  G  Greater Good: the biggest of your doomed creatures first, their power
     drawn, three discarded, at power 4 or more; not one the wrath leaves; not
     into an empty library
  H  Shilgengar makes Blood of what a wrath would take, an Angel's toughness of
     it, never of itself; an exile is dodged with any free outlet, a bounce not
  I  the pod's removal finds its target gone and does nothing
  J  a counterspell spent in the war over your first answer is not cast again

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  a counterspell cannot be answered by you          -> A, B, J
  the pod never answers an answer                   -> A, C, D, E, F, J
  the first cast resolves first           -> A, J (no war is ever fought)
  everything can be countered                       -> C
  no rival has a stake                              -> E, F
  a sacrifice is never made in response             -> G, H, I
  Greater Good draws from an empty library          -> G
  what survives is sacrificed too                   -> G
"""
import copy
import sys

import edhmc.azusa as AZ_
import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.pod_decks as PD
import edhmc.pod_wins as W
import edhmc.shilgengar as SH_
import edhmc.stack as ST
import edhmc.tivit as TV_
from tests import _pod as P
from edhmc.decks import azusa_v1 as AZ
from edhmc.decks import shilgengar_v1 as SH
from edhmc.decks import tivit_v1 as TV
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
DECKS = {"tivit": (TV_.TivitGame, *TV.build()),
         "azusa": (AZ_.AzusaGame, *AZ.build()),
         "shil": (SH_.ShilgengarGame, *SH.build())}
CARD = {n: c for d in ("tivit", "azusa", "shilgengar")
        for n, c in P.known(d).items()}
ISLAND = EN.Card(name="Island", types=frozenset({"Land"}), is_land=True,
                 produces=frozenset("WUBRG"))


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def give(o, n, mana=9.0):
    """`o` holds `n` Counterspells and has `mana` untapped."""
    P.holds(o, *["Counterspell"] * n, mana=mana)


def counters_of(o):
    return len(o.deck.hand)


def game(deck="tivit", hand=(), lands=0, board=(), counters=(0, 0, 0),
         mana=9.0, **cfg):
    """Counterspells and mana given to each opponent."""
    cls, d, cmd = DECKS[deck]
    g = P.quiet(cls(list(d), cmd, dict(DEFAULT_CFG, **cfg), 1))
    g.board, g.turn, g.graveyard = EN.Board(), 6, []
    g.hand = [copy.copy(CARD[n]) for n in hand]
    for _ in range(lands):
        g.board.append(EN.Permanent(card=ISLAND, sick=False))
    for n in board:
        g.board.append(EN.Permanent(card=CARD[n], sick=False))
    for o, k in zip(g.opponents, counters):
        give(o, k, mana)
    g.event_caster = g.opponents[0]
    g.in_pod_phase, g.pod_round_of = True, g.turn
    return g


def named(cards):
    return sorted(getattr(c, "name", None) or c.card.name for c in cards)


def spells(g):
    return [p.card.name for p in g.board if not p.card.is_land]


def run_cases():
    PASS.clear()
    FAIL.clear()
    COMBO = CARD["Time Sieve"]

    # -- A
    def war(theirs, mine, lands=9, stake=9.0, **cfg):
        g = game(hand=["Counterspell"] * mine, lands=lands,
                 counters=(theirs - 1, 0, 0), **cfg)   # one is at your spell
        o = g.opponents[0]
        stands = ST.counter_stands(g, o, COMBO, stake)
        return (not stands, len(g.hand), counters_of(o), 9.0 - o.mana_left,
                len(ST.pile(g)), g.m["stack_deepest"])
    check("A the last one cast resolves first",
          (war(1, 0), war(1, 1), war(2, 1), war(2, 2)),
          ((False, 0, 0, 0.0, 0, 2), (True, 0, 0, 0.0, 0, 3),
           (False, 0, 0, 2.0, 0, 4), (True, 0, 0, 2.0, 0, 5)))

    # -- B
    g = game(hand=["Counterspell", "Muddle the Mixture"], lands=2,
             counters=(1, 0, 0))
    ST.counter_stands(g, g.opponents[0], COMBO, 9.0)
    check("B what you fight for",
          (war(1, 1, stake=5.0)[:2], war(1, 1, lands=1)[:2], len(g.hand)),
          ((False, 1), (False, 1), 1))

    # -- C
    g = game("azusa", hand=["Krosan Grip", "Beast Within"], lands=9,
             counters=(1, 0, 0))
    o = g.opponents[0]
    kept = [ST.your_spell(g, CARD[n], 9.0, o) for n in
            ("Krosan Grip", "Beast Within")]
    check("C split second", (kept, counters_of(o)), ([True, False], 0))

    # -- D
    def protect(counters, mana=9.0):
        g = game("shil", hand=["Teferi's Protection"], lands=5,
                 counters=(counters, 0, 0), mana=mana)
        o = g.opponents[0]
        ok = OPP._cast_response(g, g.hand[0], "protect", o, 9.0)
        return ok, OPP.phased_out(g), named(g.graveyard), counters_of(o)
    g = game(hand=["Path to Exile"], lands=5, counters=(3, 0, 0))
    OPP._cast_response(g, g.hand[0], "end_step", g.opponents[0], 4.0)
    check("D the pod answers your answer",
          (protect(1), protect(0), protect(1, mana=0.0),
           g.m["stack_answers_offered"]),
          ((False, False, ["Teferi's Protection"], 0), (True, True, [], 0),
           (True, True, [], 1), 1))

    # -- E
    def cast(ask, name, counters):
        g = game(counters=counters)
        stopped = ask(g, g.opponents[0], P.CARD[name])
        return stopped, [counters_of(x) for x in g.opponents]
    win, small = (W.countered, "Grave Titan"), (PD.rivals_counter,
                                                "Llanowar Elves")
    check("E a rival stops a win",
          (cast(*win, (0, 0, 1)), cast(*small, (0, 0, 1)),
           cast(*win, (1, 1, 0)), cast(*win, (1, 1, 1))),
          ((True, [0, 0, 0]), (False, [0, 0, 1]),
           (False, [0, 0, 0]), (True, [0, 0, 0])))

    # -- F
    def wrath(power, counters=(0, 1, 0)):
        g = game(counters=counters)
        r = P.field(g.opponents[1], P.body(power, 3), P.body(power, 3))
        PD.sweep(g, g.opponents[0], P.CARD["Wrath of God"].data,
                 [0.0] * 5 + [0.99, 0.0, 0.0], "Wrath of God")
        return len(r.bodies), counters_of(r)
    check("F a rival saves its board",
          (wrath(9), wrath(0), wrath(9, (1, 1, 0))), ((2, 0), (0, 1), (0, 0)))

    # -- G
    def good(names, fate="destroy", library=60, hardy=()):
        g = game("azusa", board=["Greater Good", *names], lands=3)
        g.library = g.library[:library]
        real, OPP.is_hardy = OPP.is_hardy, \
            lambda g, p: p.card.name in hardy
        try:
            n = ST.sacrifice_in_response(
                g, [p for p in g.board if p.card.is_creature], fate)
        finally:
            OPP.is_hardy = real
        return n, len(g.hand), sorted(set(spells(g)) - {"Greater Good"})
    big, small = "Hexhaven Invigorator", "Sakura-Tribe Elder"
    if small not in CARD:
        small = next(c.name for c in CARD.values() if c.is_creature
                     and c.power == 1 and c in DECKS["azusa"][1])
    check("G Greater Good",
          (good([big, small]), good([big, small], hardy=(big,)),
           good([big], library=4)),
          ((1, 3, [small]), (0, 0, sorted([big, small])), (0, 0, [big])))

    # -- H
    def blood(names, fate, commander=True):
        g = game("shil", board=names, lands=1)
        if commander:
            g.commander_cast = True
            g.board.append(EN.Permanent(card=g.commander, sick=False))
        before = g.blood
        n = ST.sacrifice_in_response(
            g, [p for p in g.board if p.card.is_creature], fate)
        left = [x for x in spells(g) if x != g.commander.name]
        return n, g.blood - before, left
    angel = next(c for c in DECKS["shil"][1] if c.is_creature
                 and "Angel of" in c.name and "Avacyn" not in c.name)
    check("H Blood, and an exile dodged",
          (blood([angel.name, "Viscera Seer"], "destroy"),
           blood(["Viscera Seer"], "exile", False),
           blood(["Viscera Seer"], "hand", False)),
          ((2, angel.toughness + 1, []), (1, 0, []),
           (0, 0, ["Viscera Seer"])))

    # -- I
    g = game("azusa", board=["Greater Good", big], lands=3)
    victim = next(p for p in g.board if p.card.name == big)
    o = P.holds(g.opponents[0], "Vindicate", lands=3)
    OPP._spot_at_you(g, [0.0] * 8, victim=victim, opp=o,
                     answer=(P.CARD["Vindicate"], "spot"))
    check("I the removal finds nothing",
          (g.m["removal_fizzled"], g.m["removal_eaten"], len(g.hand)),
          (1, 0, 3))

    # -- J
    g = game(hand=["Counterspell", "Counterspell"], lands=9,
             counters=(3, 0, 0))
    how = OPP.try_protect(g, 0.99, "wipe")
    check("J a card cast in the war is not cast again",
          (how, len(g.hand), named(g.graveyard), counters_of(g.opponents[0]),
           g.m["responses_counter_war"]),
          (None, 0, ["Counterspell"] * 2, 1, 1))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("The stack (§0z345)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    import edhmc.engine as E

    def first_first(g, spell):
        s = ST.pile(g)
        s.append(spell)
        g.m["stack_deepest"] = max(g.m["stack_deepest"], len(s))
        try:
            answer = None if spell.fixed else ST.next_answer(
                g, spell, s[-2] if len(s) > 1 else None)
            if answer is not None:
                g.m["stack_deepest"] = max(g.m["stack_deepest"], len(s) + 1)
            return answer is None
        finally:
            s.pop()

    muts = {
        "you cannot answer a counterspell":
            ({"A", "B", "J"}, ST, "you_answer", lambda g, spell, below: None),
        "the pod never answers an answer":
            ({"A", "C", "D", "E", "F", "J"}, ST, "opponent_answers",
             lambda g, o, spell: None),
        "the first cast resolves first":
            ({"A", "J"}, ST, "resolves", first_first),
        "everything can be countered":
            ({"C"}, ST, "fixed_of", lambda g, card: False),
        "no rival has a stake":
            ({"E", "F"}, ST, "rivals_stop", lambda *a: False),
        "nothing is sacrificed in response":
            ({"G", "H", "I"}, ST, "sacrifice_in_response",
             lambda g, victims, fate: 0),
        "an empty library is drawn from":
            ({"G"}, E, "draw_is_safe", lambda g, n: True),
        "what survives is sacrificed too":
            ({"G"}, ST, "goes", lambda g, p, fate: True),
    }
    bad = 0
    for label, (want, where, name, fn) in muts.items():
        print(f"-- {label}")
        orig = getattr(where, name)
        setattr(where, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(where, name, orig)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

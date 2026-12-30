#!/usr/bin/env python3
"""§0z400: lines of lorehold's card text its engine did not play.

    python -m tests.test_text_lorehold
    python -m tests.test_text_lorehold --mutate

One constructed state per line. The mutations' failing sets were written
down before the run.
"""
import sys

from edhmc import engine as EN
from edhmc import lorehold as L
from edhmc import opponents as OPP
from edhmc import pod_decks as PD
from edhmc import pod_gifts as GF
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

PASS, FAIL = [], []
MUTATE = "--mutate" in sys.argv
DECK, CMD = build_pending("lorehold")
CARDS = {c.name: c for c in DECK}
CARDS[CMD.name] = CMD


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def filler(i):
    return EN.Card(name=f"filler {i}", types=frozenset({"Artifact"}),
                   cost={"gen": 1})


def bear():
    return EN.Card(name="bear", types=frozenset({"Creature"}), power=2,
                   toughness=2)


def card(n):
    return CARDS[n]


def fresh(board=(), hand=(), yard=()):
    g = L.LoreholdGame(list(DECK), CMD, dict(DEFAULT_CFG, turns=20), 3)
    g.board = EN.Board()
    for c in board:
        g.board.append(EN.Permanent(card=c, sick=False))
    g.hand = list(hand)
    g.graveyard = list(yard)
    g.library = [filler(i) for i in range(30)]
    g.turn = 6
    g.your_life = 40.0
    return g


def names(g):
    return [p.card.name for p in g.board]


def life(g):
    return [o.life for o in g.opponents]


def run_cases():
    PASS.clear()
    FAIL.clear()

    plaza, lore = card("Plaza of Heroes"), card(CMD.name)
    g = fresh([plaza, lore])
    g.commander_cast = True
    check("P1 Plaza of Heroes on the battlefield shrouds nothing",
          OPP.commander_shrouded(g), False)
    g.float_mana = 4
    saved = g.self_protects(g.board[1])
    check("P2 Plaza: {3} and itself, the legendary creature is safe",
          (saved, names(g), g.float_mana), (True, [CMD.name], 0))
    g = fresh([plaza, bear()])
    g.float_mana = 4
    check("P3 Plaza does nothing for a creature that is not legendary",
          (g.self_protects(g.board[1]), len(g.board)), (False, 2))

    g = fresh([card("Guttersnipe")])
    before = life(g)
    L.resolve_spell(g, card("Blasphemous Act"), 9)
    check("C1 Guttersnipe's trigger resolves before the sweeper kills it",
          (names(g), [a - b for a, b in zip(before, life(g))]),
          ([], [2.0, 2.0, 2.0]))
    g = fresh()
    L.countered_cast_triggers(g, card("Approach of the Second Sun"))
    check("C2 a countered Approach was still cast",
          g.m["approach_casts"], 1)

    g = fresh()
    g.float_mana = 2
    L.add_cross_mana(g, 2)
    g.float_mana -= 1
    L.expire_cross_mana(g)
    check("W1 Waterskin's mana is gone with the turn, the lands' is not",
          g.float_mana, 2)

    g = fresh([bear(), bear()])
    check("B1 Blasphemous Act's reduction is the miracle's too",
          L.miracle_reduction(g, card("Blasphemous Act")),
          2 + OPP.pod_creatures(g))

    g = fresh([card("Smothering Tithe")])
    OPP.owe(g, "tithe", 2)
    check("T1 a Tithe Treasure arrives when the opponent draws",
          g.treasures, 2)

    g = fresh()
    L.on_cast_triggers(g, card("Big Score"))
    g.board.append(EN.Permanent(card=card("Double Vision"), sick=False))
    L.on_cast_triggers(g, card("Big Score"))
    check("F1 Double Vision out after the first cast copies nothing",
          g.m["double_vision_copies"], 0)
    g = fresh(hand=[filler(100), filler(101)])
    L.apply_spell_effects(g, card("Reforge the Soul"), is_copy=True,
                          was_cast=False)
    check("F2 a copy of Reforge the Soul wheels", len(g.hand), 7)
    g = fresh(yard=[card("Enlightened Tutor")])
    g.last_paid = 4
    L.apply_spell_effects(g, card("Mizzix's Mastery"), is_copy=True,
                          was_cast=False)
    check("F3 a copy of Mizzix's Mastery copies from the graveyard",
          g.m["mastery_copies"], 1)

    g = fresh([card("Library of Leng")], hand=[card("Ultima")])
    L.discard_cards(g, 1)
    check("L1 Library of Leng takes a spell's discard to the top",
          (g.library[-1].name, len(g.graveyard)), ("Ultima", 0))

    thrill = card("Thrill of Possibility")
    g = fresh(hand=[thrill])
    alone = L.pilot_may_cast(g, thrill)
    g.hand.append(filler(100))
    check("D1 Thrill cannot be cast with nothing to discard",
          (alone, L.pilot_may_cast(g, thrill)), (False, True))
    g = fresh(hand=[filler(100)])
    L.countered_cast_triggers(g, thrill)
    check("D2 a countered Thrill's discard is paid", len(g.hand), 0)

    g = fresh()
    g.library = [EN.Card(name=f"f{i}", types=frozenset({"Instant"}))
                 for i in range(20)] + [card("Sol Ring")]
    order = [c.name for c in g.library[:-1]]
    L.apply_spell_effects(g, card("Enlightened Tutor"))
    check("S1 Enlightened Tutor shuffles, then puts the card on top",
          (g.library[-1].name, [c.name for c in g.library[:-1]] == order),
          ("Sol Ring", False))

    g = fresh([bear()])
    L.resolve_spell(g, card("Ultima"), 5)
    check("U1 Ultima ends the turn and is exiled",
          (g.turn_ended, "Ultima" in [c.name for c in g.graveyard]),
          (True, False))

    g = fresh([card("Mountain") for _ in range(9)]
              + [card("Reliquary Tower"), card("Slayers' Stronghold"),
                 card("Sunhome, Fortress of the Legion")],
              hand=[card("Rise of the Eldrazi")])
    g.commander_cast, g.commander_tax = True, 0
    L.main_phase(g)
    check("E1 Rise of the Eldrazi is cast with nothing to destroy",
          g.m["extra_turns"], 1)

    g = fresh([card("Longshot, Rebel Bowman")])
    check("R1 Longshot reduces a spell cast on the pod's turn",
          OPP.response_cost_of(g, card("Perch Protection")),
          {"gen": 3, "W": 2})

    g = fresh()
    o = [o for o in g.opponents if o.deck is not None]
    held = sum(len(x.deck.hand) for x in o)
    g.response_cast(card("Dawn's Truce"))
    g.before_wipe()
    check("O1 Dawn's Truce's gift: an opponent draws",
          sum(len(x.deck.hand) for x in o) - held, 1)
    bend = card("Bolt Bend")
    g = fresh([lore, bear()], hand=[bend])
    g.commander_cast, g.float_mana = True, 4
    saved = g.self_protects(g.board[0])
    check("O2 Bolt Bend turns the removal aimed at Lorehold",
          (saved, g.m["bolt_bends"], bend in g.hand), (True, 1, False))
    g = fresh()
    check("O3 Volcanic Vision is not cast with no target",
          L.pilot_may_cast(g, card("Volcanic Vision")), False)

    # -- the shared half: ending their turn, phasing out, their discards
    g = fresh([lore, bear()])
    P.quiet(g)
    g.commander_cast, g.pod_seat = True, 0
    L.apply_spell_effects(g, card("Ultima"))
    ended = (g.turn_ended, g.pod_turn_over)
    acted = []
    real, PD.main1 = PD.main1, lambda g, i: acted.append(i)
    g.pod_upkeep = lambda i: None
    try:
        OPP._pod_seat_round(g)
    finally:
        PD.main1 = real
    check("U1 Ultima on their upkeep ends that turn only", (ended, acted),
          ((False, True), [1, 2]))
    g = fresh([lore])
    GF.gifted_turn(g, card("Perch Protection"))
    check("U2 Perch Protection's gift phases you out",
          (OPP.phased_out(g), g.has(CMD.name), len(g.turns_owed)),
          (True, False, 1))
    g = fresh([card("Library of Leng")])
    big = card("Ultima")
    EN.put_discarded(g, big)
    EN.put_discarded(g, filler(1))
    check("U3 Library of Leng keeps a miracle they make you discard",
          (g.library[-1] is big, len(g.graveyard)), (True, 1))
    g = fresh([card("Longshot, Rebel Bowman")])
    m = card("Mizzix's Mastery")
    modes = {t: c for c, t, _p in EN.castable_modes(m, L.reduce_cost(g, m))}
    check("U4 a discount reaches the overload",
          (modes[None]["gen"], modes["overload"]["gen"]),
          (m.cost["gen"] - 1, 4))
    g = fresh([card("Arcane Bombardment")], yard=[card("Ultima")])
    L.on_cast_triggers(g, card("Thrill of Possibility"), is_copy=True)
    check("U5 a copy that is cast is the turn's first spell",
          len(g.bombardment_exiled), 1)

    lands = [card("Mountain") for _ in range(4)] + [card("Plains")
                                                    for _ in range(4)]
    g = fresh(lands + [card("Slayers' Stronghold"),
                       card("Sunhome, Fortress of the Legion"), bear()])
    g.board[-1].sick = True
    g.combat_begins()
    b = next(p for p in g.board if p.card.name == "bear")
    check("H1 Slayers' Stronghold: +2/+0, haste, vigilance",
          (g.power_of(b), b.sick, g.grants_vigilance(b)), (4, False, True))
    check("H2 Sunhome: double strike", OPP.double_strike_of(g, b), True)
    g = fresh(lands + [card("Sunbaked Canyon")])
    L.sunbaked_canyon(g)
    check("K1 Sunbaked Canyon is sacrificed for a card when flooded",
          (len(g.hand), "Sunbaked Canyon" in names(g)), (1, False))
    g = fresh()
    g.treasures = 3
    check("M1 a Treasure makes no colourless mana",
          L.can_pay({"C": 1}, L.mana_units(g)), None)
    g = fresh()
    L.furygale_flocking(g)
    g.your_life = 1.0                       # the hold-back keeps them home
    check("G1 Furygale's Elementals attack though the pilot would hold back",
          len(g.choose_attackers()), 6)

    return set(FAIL)




_noop = lambda *a, **k: None


def mutations():
    return [
        ("cross-turn mana never expires", {"W1"},
         [(L, "expire_cross_mana", _noop)]),
        ("no discard cost", {"D2"}, [(L, "discard_cost", _noop)]),
        ("nothing phases out", {"U2"}, [(OPP, "start_teferi", _noop)]),
        ("Library of Leng ignores their discards", {"U3"},
         [(L.LoreholdGame, "leng_takes", lambda s, c: False)]),
        ("Library of Leng ignores effects", {"L1"},
         [(L, "effect_discard",
           lambda g, cards: g.graveyard.extend(cards))]),
        ("no cast triggers from a resolved or countered spell", {"C1"},
         [(L, "cast_triggers", _noop)]),
        ("Plaza and Bolt Bend protect nothing", {"P2", "O2"},
         [(L.LoreholdGame, "self_protects", lambda s, v: False),
          ]),
        ("taxes wait for the upkeep", {"T1"},
         [(L.LoreholdGame, "collect_tax", _noop)]),
        ("no land is activated", {"H1", "H2", "K1"},
         [(L.LoreholdGame, "land_ability", lambda s, n, c: False)]),
    ]


def main() -> int:
    if not MUTATE:
        print("§0z400: lorehold's card text\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad, muts = 0, mutations()
    for label, want, patches in muts:
        print(f"-- {label}")
        saved = [(o, n, getattr(o, n)) for o, n, _v in patches]
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            broke = run_cases()
        finally:
            for o, n, v in saved:
                setattr(o, n, v)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(muts)} mutations, {len(muts) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

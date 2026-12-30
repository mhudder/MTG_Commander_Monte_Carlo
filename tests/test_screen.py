#!/usr/bin/env python3
"""The automatic card screen (§0z389): `tools.screen`, `screen_read` and
`screen_play`.

    python -m tests.test_screen
    python -m tests.test_screen --mutate   # 37 mutations, exact sets

  A  with no candidate the wrapped engine plays the unwrapped game, every
     output key, in all eight decks
  B  a card's text is played when it says: Beast Whisperer draws for a creature
     spell and not for a sorcery; Primeval Bounty's landfall gains 3
  C  a lord counts others, not itself; Loxodon Warhammer is on one creature
  D  a line nothing plays is listed as unread, and nothing hangs on it
  H  Angelic Accord's Angel at 4 life gained, none at 3
  L-T  what is lent, Sagas, kicker clauses, cost reduction, extra turns and
     combats, token doublers, prices in life, clones, no mana cost (§0z393)
  a-i  what is counted, creature types, responses on the pod's turn,
     alternative and additional costs, copies, the top of the library
  j-n  counters that are a number, thresholds, winning the game, leaving the
     battlefield, one activation for all its effects
  r-s  a fight, a doubling, day and night, "activate only if", increment,
     waterbend, evidence and blight as costs
  t    where a search puts what it finds
  u-v  mana for one turn (`screen_mana`), and what a permanent says of the
       whole table: more counters, no countering, lands from the graveyard
  w    what a card costs you: life, a hand, a creature; and once a turn
  x    its limits: which creature, which wipe, until the end of the turn
  q    what is sacrificed, leaves the graveyard, is created
  o-p  the face it turns into, its size and its text
  U-Z  a card's other half, modes, energy, a dig, soulbond, a gift
  E  Smothering Tithe hears an opponent's draw, and not one it paid for
  F  only a seed that shows the slot early is played, and the row is scaled
     by their share
  2-4  a condition, X, what is worn; a Titan that did not escape; what
       an opponent is given
  5    a price said last
  6    a leveler's mana, once its level is paid for
  G  a pool: legal in the deck, not in it, under the price
  K  the slot each deck lends (`CUT`) is a card of its list as staged

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets: beside each one below.

It wraps the engines' classes for the life of this process, which is why it
must stay a module of its own (`tests/__main__` runs each in its own).
"""
import re
import sys

import edhmc.effects as FX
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
                   produces=frozenset("WBG"))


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

    # ---- the second wave: other halves, modes, energy, prices "you may" ----
    def halves(name, lands, phase="main2", where="hand", ev="hand", n=1):
        g = game("azusa", name, *(land() for _ in range(lands)))
        c = SP.Cur.card
        g.board.remove(g.board[0])
        SP.flush(g)
        g.m.clear()
        getattr(g, where).append(c)
        for _ in range(n):
            if ev in SP.Cur.on:
                SP.Cur.on[ev](g, c, phase)
            SP.flush(g)
        return g, c, [z for z in ("hand", "graveyard", "library") if any(
            x is c for x in getattr(g, z))]
    g, c, at = halves("Lovestruck Beast // Heart's Desire", 1, n=2)
    adv = sum(p.is_token for p in g.board), at
    g, c, at = halves("Lovestruck Beast // Heart's Desire", 0)
    check("U an adventure: a Human once, the creature still in hand; unpaid",
          (*adv, sum(p.is_token for p in g.board)), (1, ["hand"], 0))
    g, c, at = halves("Dusk // Dawn", 5, where="graveyard", ev="yard")
    check("U aftermath from the graveyard, then exiled", at, [])
    p = SR.read("Malakir Rebirth // Malakir Mire")
    q = SR.read("Growing Rites of Itlimoc // Itlimoc, Cradle of the Sun")
    check("U a land on the back, not one it turns into",
          (p.fields["land_face"], "land_face" in q.fields),
          ((frozenset("B"), True), False))

    g = game("karlov", "Kolaghan's Command")
    foe = sum(o.life for o in g.opponents)
    SP.Cur.on.get("spell", print)(g, SP.Cur.card)
    check("V a mode with nothing to do leaves its choice to the next: two "
          "damage", foe - sum(o.life for o in g.opponents), 2)
    r = SR.modal("choose one \u2014 \u2022 draw a card. \u2022 you gain 4 life. "
                 "\u2022 scry 2.", "X", "cast")
    both = SR.modal("choose one or both \u2014 \u2022 draw a card. \u2022 you "
                    "gain 4 life.", "X", "cast")
    paid = SR.modal("choose one or more \u2014 \u2022 draw a card. \u2022 you "
                    "gain 4 life.", "X", "cast", {"escalate": {"gen": 1}})

    def ran(act, lands=0):
        g = game("karlov", "Panharmonicon", *(land() for _ in range(lands)))
        life = g.your_life
        act(g, None, 1)
        return len(g.hand), g.your_life - life
    check("V one mode, both, and a second that is paid for",
          (ran(r[0]), ran(both[0]), ran(paid[0]), ran(paid[0], 1)),
          ((1, 0), (1, 4), (1, 0), (1, 4)))

    g = game("karlov", "Guide of Souls", body("Bear"))
    SP.S(g)["var"].clear()
    for _ in range(3):
        SP.call(g, "attack", [g.board[1]])
        SP.call(g, "sees", g.board[1])
        SP.S(g)["turn"].clear()
    first = sum(p.counters for p in g.board)
    SP.call(g, "attack", [g.board[1]])
    check("W three energy buys Guide of Souls' counters, two do not",
          (first, sum(p.counters for p in g.board),
           SP.S(g)["var"].get("energy")), (0, 2, 0))

    g = game("karlov", "Panharmonicon")
    g.library = [body("Deep")] + [EN.Card(
        name="Rite", types=frozenset({"Sorcery"}))] * 2 + [body("Bear", 9)]
    SP.dig(g, 3, 1, lambda c: c.is_creature)
    check("X look at three, take the creature, the rest on the bottom",
          ([c.name for c in g.hand], [c.name for c in g.library]),
          (["Bear"], ["Rite", "Rite", "Deep"]))

    g = game("karlov", "Wolfir Silverheart", body("Bear"), body("Cub", 1))
    check("Y soulbond: itself and the better one, not the third",
          [g.power_of(p) for p in g.board], [8, 6, 1])
    p = SR.read("Dawn's Truce")
    got = SR.spell_text(["frobnicate it. each opponent draws a card."], "X",
                        {}, {}, dict(tags=frozenset(), cost={}))
    check("Y a card cast for what nobody reads is unread, its gift too",
          (got[0], len(got[1]), p.share), ([], 1, 1.0))
    check("Z a rival's colour is not known",
          SR.effects("destroy target blue permanent.", when="cast"), [])

    # ---- the third wave: counts, kinds, responses, other ways to pay ------
    def deal(deck, name, *others, hand=(), lands=0):
        """`name` in hand, `others` and `lands` on your board."""
        g = game(deck, name, *others, *(land() for _ in range(lands)))
        c = SP.Cur.card
        g.board.remove(g.board[0])
        SP.flush(g)
        g.hand = [c, *hand]
        SP.Cur.fires = 0
        return g, c

    def elf(name):
        EN.CREATURE_SUBTYPES[name] = ("Elf",)
        return body(name)
    g = game("karlov", "Elvish Archdruid", elf("Llano"), elf("Fyndh"),
             body("Bear"))
    SP.call(g, "pre")
    check("a an Elf lord: Elves alone, not itself; its mana counts the Elves",
          ([g.power_of(p) for p in g.board],
           g.board[0].card.mana_ability), ([2, 3, 3, 2], (3, {"G"})))
    n = SR.SC.counted("draw a card for each creature you control with power 3 "
                      "or greater.", "draw")(g, None)
    m = SR.SC.counted("draw two cards.", "draw")
    check("a a count, and no count", (n, m), (2, None))
    g = game("karlov", "Vanquisher's Banner", elf("Llano"), body("Bear"))
    SP.S(g)["var"]["chosen"] = "elf"
    SP.call(g, "cast", elf("Fyndh"))
    SP.call(g, "cast", body("Bear"))
    check("a the chosen type: +1/+1 and a card for each such spell",
          ([g.power_of(p) for p in g.board[1:]], len(g.hand)), ([3, 2], 1))

    def answered(name, event, victim=None, **k):
        if name == "Snakeskin Veil":             # in no list: read each time
            OPP.PROTECTION.pop(name, None)
        g, c = deal("azusa", name, body("Bear"), lands=4, **k)
        g.cfg = dict(g.cfg, protection_cards=(name,))
        for p in g.board:
            p.tapped = False
        got = OPP.try_protect(g, 0.0, event, victim and g.board[0])
        return got, sum(p.counters for p in g.board), len(g.hand)
    check("b hexproof answers a removal, indestructible a wrath, a counter is "
          "put, a counterspell counters", [
              answered("Heroic Intervention", "spot", True),
              answered("Heroic Intervention", "wipe"),
              answered("Snakeskin Veil", "spot", True),
              answered("Snakeskin Veil", "wipe"),
              answered("Beast Within", "wipe"),
              answered("Counterspell", "wipe")[0]],
          [("blank", 0, 0), ("indestructible", 0, 0), ("blank", 1, 0),
           (None, 0, 1), (None, 0, 1), None])
    rite = EN.Card(name="Rite", types=frozenset({"Sorcery"}), cost={"gen": 4},
                   priority=1.0)
    blue = EN.Card(name="Blue", types=frozenset({"Creature"}), cost={"U": 1})
    g, c = deal("azusa", "Solitude", body("Bear"), hand=(blue,))
    KW.wake(g)
    none = KW._alternative(g, c, "exile", "W")
    how = KW._alternative(g, c, "exile", "U")
    KW.pay_alternative(g, *how)
    check("c a card of the colour is exiled in place of mana, or it cannot be",
          (none, [x.name for x in g.hand], SR.read("Solitude").specs[
              "Solitude"]["evoke alt"]), (None, ["Solitude"], ("exile", "W")))

    said = []
    real, SP.FX.copy_spell = SP.FX.copy_spell, lambda g, x: said.append(x.name)
    try:
        for lands in (1, 2):
            g, c = deal("azusa", "Reverberate", lands=lands)
            c.cost.clear()
            c.cost.update(gen=2)
            SP.Cur.on["reply"] = SP.reply({"gen": 2})
            OPP.countered(g, rite, 0)
        g = game("azusa", "Swarm Intelligence")
        OPP.countered(g, rite, 0)
        OPP.countered(g, body("Bear"), 0)
    finally:
        SP.FX.copy_spell = real
    check("d a copy in hand when it can be paid, one on the battlefield for "
          "each instant or sorcery", said, ["Rite", "Rite"])

    g = game("azusa", "Courser of Kruphix")
    g.library += [body("Next"), land()]
    g.hand = []
    g.land_drops, g.land_drops_used = 1, 0
    SP.call(g, "pre")
    SP.call(g, "pre")
    one = [c.name for c in g.hand]
    g = game("karlov", "Elven Chorus", *(land() for _ in range(9)))
    g.library += [rite, body("Under"), body("Top")]
    SP.call(g, "main")
    check("e a land off the top once a drop; creature spells while they are "
          "paid for, not a sorcery",
          (one, sorted(p.card.name for p in g.board if p.card.is_creature),
           g.library[-1].name), (["Any land"], ["Top", "Under"], "Rite"))

    def dispute(*others):
        g, c = deal("karlov", "Village Rites", *others)
        SP.Cur.on.get("spell", print)(g, c)
        return len(g.hand) - 1
    check("f an additional cost is paid, or nothing happens",
          (dispute(body("Bear")), dispute()), (2, 0))
    g = game("karlov", "Vito, Thorn of the Dusk Rose", body("Bear"),
             *(land() for _ in range(5)))
    before = OPP.lifelink_of(g, g.board[1])
    SP.call(g, "combat")
    now = OPP.lifelink_of(g, g.board[1])
    SP.S(g)["turn"].clear()
    check("g lifelink until end of turn, and no longer",
          (before, now, OPP.lifelink_of(g, g.board[1])), (False, True, False))
    ok = SR.SC.cards_of("an elf or artifact card with mana value 2 or less")
    check("h what a search may find", (
        [ok(g, c) for c in (elf("Llano"), body("Bear"), rite, EN.Card(
            name="Rock", types=frozenset({"Artifact"}), cost={"gen": 3}))],
        SR.SC.cards_of("a card that shares a name")),
        ([True, False, False, False], None))

    def lore(deck):
        g = game(deck, "History of Benalia")
        for _ in range(2):
            SP.call(g, "pre")
        if type(g)._keeps_lore:
            g.resolve_chapter(g.board[0], 1)
        return sum("Knight" in p.card.name for p in g.board)
    check("i an engine that keeps the lore plays each chapter once",
          (lore("tivit"), lore("karlov")), (1, 2))

    # ---- counters that are a number, and what waits for them -------------
    g = game("karlov", "Treasure Map // Treasure Cove",
             *(land() for _ in range(9)))
    said = []
    for _ in range(3):
        for p in g.board:
            p.tapped = False
        SP.S(g)["turn"] = {}
        SP.call(g, "main2")
        said.append(sum(p.is_token for p in g.board))
    check("j three Treasures at the third landmark, and it is a land then",
          (said, g.board[0].card.name, g.board[0].card.is_land),
          ([0, 0, 3], "Treasure Cove", True))
    g = game("karlov", "Khalni Heart Expedition")
    SP.call(g, "main2")
    SP.S(g)["var"]["marks"] = {(id(g.board[0]), "quest"): 2}
    SP.call(g, "main2")
    two = len(g.board)
    SP.call(g, "sees", EN.Permanent(land()))
    SP.call(g, "main2")
    check("j a cost in counters waits for the third, and it is sacrificed",
          (two, "Khalni Heart Expedition" in [p.card.name for p in g.board]),
          (1, False))
    g = game("karlov", "Beastmaster Ascension", body("Bear"))
    bear = g.board[1]
    was = []
    for n in (6, 7):
        SP.S(g)["var"]["marks"] = {(id(g.board[0]), "quest"): n}
        was.append(g.power_of(bear))
    check("j as long as it has seven", was, [2, 7])

    def wins(life):
        g = game("karlov", "Test of Endurance")
        g.your_life = life
        SP.call(g, "upkeep")
        return g.result
    check("k you win the game at 50 life, not at 49; no win where its \"if\" is "
          "not read", (wins(49), wins(50), len(SR.read(
              "Mechanized Production").unread)), (None, "win", 1))
    g = game("karlov", "Circuit Mender")
    n = len(g.hand)
    g.board.pop(0)
    SP.flush(g)
    one = len(g.hand) - n
    g = game("karlov", "Nadier's Nightblade", body("Bear"),
             EN.token_of(body("Soldier", 1)))
    g.board[2].is_token = True
    life = g.your_life
    g.board.pop(1)
    SP.flush(g)
    mid = g.your_life - life
    g.board.pop(1)
    SP.flush(g)
    check("l leaving is not dying; a token's leaving, not a card's",
          (one, mid > 0, g.your_life > life + mid), (1, False, True))
    g = game("karlov", "Dark Confidant")
    g.library.append(EN.Card(name="Five", types=frozenset({"Artifact"}),
                             cost={"gen": 5}))
    life, n = g.your_life, g.m["cards_drawn"]
    SP.call(g, "upkeep")
    check("m the top card for its mana value in life, and it is no draw",
          (g.hand[-1].name, life - g.your_life, g.m["cards_drawn"] - n),
          ("Five", 5, 0))
    got = []
    for text in ("{1}, {t}: draw a card. you gain 2 life.",):
        on = {}
        SR.read_line(text, "X", on, dict(cost={}), {})
        g = game("karlov", "Test of Endurance", *(land() for _ in range(4)))
        SP.Cur.on = {"main2": lambda g, s: [f(g, s) for f in on["main2"]]}
        life, n = g.your_life, len(g.hand)
        SP.call(g, "main2")
        got.append((len(g.hand) - n, g.your_life - life > 1))
    check("n one activation does all it says", got, [(1, True)])

    # ---- the other face --------------------------------------------------
    full = next(n for n in SR.DB.load() if n.startswith("King T'Challa"))
    g = game("karlov", full, *(land() for _ in range(14)))
    k = g.board[0]
    n = len(g.hand)
    SP.call(g, "draw", 2)
    front = len(g.hand) - n
    SP.call(g, "main2")
    seen = k.card.name, g.power_of(k), k.sick, k is g.board[0]
    n = len(g.hand)
    SP.call(g, "main2")
    check("o it turns over where it is, plays its other face's text and no "
          "more of its own", (front, seen, len(g.hand) - n, k.card.name),
          (1, ("Black Panther, Hope Enduring", 3, False, True), 0,
           "Black Panther, Hope Enduring"))
    g = game("karlov", "The Modern Age // Vector Glider")
    for _ in range(3):
        SP.S(g)["turn"] = {}
        SP.call(g, "pre")
    SP.flush(g)
    p = next((p for p in g.board if p.card.name == "Vector Glider"), None)
    if p in g.board:
        g.board.remove(p)
    check("o a Saga comes back as a creature: new, sick, flying, and one card "
          "with the front", p is not None and (p.card.is_creature, p.sick, p.card.flying,
                             p.card.front is SP.Cur.card, any(
                                 c is SP.Cur.card for c in g.graveyard)),
          (True, True, True, True, False))
    g = game("karlov", "Lunarch Veteran // Luminous Phantom",
             *(land() for _ in range(3)))
    v, life = g.board.pop(0), g.your_life
    SP.flush(g)
    g.graveyard.append(v.card)
    SP.Cur.on["yard"](g, v.card, "main2")
    p = g.board[-1]
    g.board.insert(0, EN.Permanent(body("Bear")))
    SP.flush(g)
    none = g.your_life - life
    g.board.pop(0)
    SP.flush(g)
    check("p disturb: the back face from the graveyard, hearing what leaves "
          "and not what enters, and exiled after",
          (p.card.name, none, g.your_life > life, len(g.graveyard),
           id(p) in g.kw.gone_for_good),
          ("Luminous Phantom", 0, True, 0, True))
    check("p a face's keywords are its own", [
        SR.read(n).fields["flying"] for n in (
            "Delver of Secrets // Insectile Aberration",
            "Lunarch Veteran // Luminous Phantom")], [False, False])

    got = []
    for name, others in (("Tireless Tracker", ["Clue", "Treasure"]),
                         ("Spirit Mascot", ()), ("Teval's Judgment", ()),
                         ("Staff of the Storyteller", ())):
        g = game("karlov", name, *(EN.Card(name=n, types=frozenset({
            "Artifact"})) for n in others))
        for p in g.board[1:]:
            p.is_token = True
        g.hand, g.graveyard = [], [body("Bear"), land()]
        SP.flush(g)
        board = len(g.board)
        for _ in others:
            g.board.pop()
            SP.flush(g)
        if name == "Staff of the Storyteller":
            was = SP.marked(g, g.board[0], "story")     # its own Spirit
            for c in (EN.token_of(body("Spirit")), EN.Card(
                    name="Food", types=frozenset({"Artifact"}))):
                g.board.append(EN.Permanent(card=c, is_token=True))
                SP.flush(g)
            got.append(SP.marked(g, g.board[0], "story") - was)
            continue
        g.graveyard.pop()
        SP.flush(g)
        got.append((g.board[0].counters, len(g.hand) + len(g.board) - board
                    + len(others)))
    check("q a Clue sacrificed and no Treasure; a card out of the graveyard, "
          "one mode of three; a creature token and no Food",
          got, [(1, 0), (1, 0), (0, 1), 1])

    # ---- a fight, a doubling, the day, and what a cost or an "if" asks ----
    def fought(mine, *theirs):
        g = game("karlov", "Bushwhack")
        g.board.pop()
        g.board.append(EN.Permanent(card=body("Bear", mine), sick=False))
        P.field(g.opponents[0], *theirs)
        SP.fight(g, None, False)
        return sorted(b.power for b in g.opponents[0].bodies), len(g.board)
    check("r a 5/2 kills the biggest it survives, trades up and not down, and "
          "leaves what it cannot kill",
          (fought(5, P.body(1, 5), P.body(1, 1)), fought(5, P.body(6, 5)),
           fought(5, P.body(3, 5)), fought(5, P.body(1, 6))),
          (([1], 1), ([], 0), ([3], 1), ([1], 1)))
    g = game("karlov", "Kalonian Hydra", body("Bear"), body("Cub"))
    for p, n in zip(g.board, (4, 3, 0)):
        p.counters = n
    SP.call(g, "attack", [g.board[0]])
    check("r each creature's +1/+1 counters are doubled",
          [p.counters for p in g.board], [8, 6, 0])
    g = game("karlov", "Unnatural Growth", body("Bear", 3))
    SP.call(g, "combat")
    check("r its power is doubled at the beginning of combat",
          g.power_of(g.board[1]), 6)

    def wolf(name, *said):
        """Its face at each upkeep, `said[i]` spells cast before it by you
        and by each opponent."""
        g = game("karlov", name)
        faces = []
        for n in said:
            g.turn += 1
            for who, k in zip(("you", *map(id, g.opponents)), n):
                for _ in range(k):
                    SP.spell_said(g, who)
            SP.call(g, "upkeep")
            faces.append(g.board[0].card.name.split(" // ")[0])
        return faces
    check("s night after a turn with no spell, day after two in one",
          [wolf(n, (1, 1, 1, 1), (1, 1, 0, 1), (1, 1, 1, 1), (1, 1, 1, 2))
           for n in ("Outland Liberator // Frenzied Trapbreaker",
                     "Breakneck Rider // Neck Breaker")],
          [["Outland Liberator", "Frenzied Trapbreaker",
            "Frenzied Trapbreaker", "Outland Liberator"],
           ["Breakneck Rider", "Neck Breaker", "Neck Breaker",
            "Breakneck Rider"]])

    def angels(life):
        g = game("karlov", "Speaker of the Heavens")
        g.your_life = life
        SP.call(g, "main2")
        return len(g.board) - 1, g.board[0].tapped
    check("s \"activate only if\": an Angel at 47 life, and not tapped for "
          "nothing at 46", (angels(47), angels(46)), ((1, True), (0, False)))
    g = game("karlov", "Pensive Professor")
    for mv in (0, 1):
        SP.call(g, "cast", EN.Card(name="Rite", types=frozenset({"Sorcery"}),
                                   cost={"gen": mv}))
    check("s increment: for the spell of one on a 0/2 and not the free one",
          g.board[0].counters, 1)

    def paid(text, *more):
        g = game("karlov", "Bushwhack", *more)
        g.board.pop(0)
        g.graveyard = [body("Bear"), body("Cub")]
        ok = SR.priced(text)(g, None)
        return ok, sum(p.tapped for p in g.board), len(g.graveyard), sum(
            p.counters for p in g.board)
    bears = [body("Bear", n) for n in (1, 2, 3)]
    check("s waterbend taps creatures, evidence is exiled, blight is a -1/-1 "
          "counter; none of them on credit",
          [paid("waterbend {3}", *bears), paid("waterbend {4}", *bears),
           paid("collect evidence 3"), paid("collect evidence 5"),
           paid("blight 1", *bears), paid("blight 1")],
          [(True, 3, 2, 0), (False, 0, 2, 0), (True, 0, 0, 0),
           (False, 0, 2, 0), (True, 0, 2, -1), (False, 0, 2, 0)])

    def sought(text):
        g = game("karlov", "Bushwhack")
        g.board.pop()
        basic = [EN.Card(name=n, types=frozenset({"Land"}), is_land=True,
                         produces=frozenset(c)) for n, c in (
                             ("Plains", "W"), ("Swamp", "B"), ("Plains", "W"))]
        g.library = [*basic, body("Bear"), body("Cub", 3), land()]
        for e in SR.effects(text):
            SR.effect_fn(e, text, "Bushwhack")(g, None, 1)
        return [len(z) for z in (g.hand, g.graveyard, g.board, g.library)] + [
            sum(c.is_land for c in g.hand)]
    find = "search your library for "
    check("t lands to the hand, one of two into play, a card into the "
          "graveyard or on top, two creatures into play",
          [sought(find + t) for t in (
              "up to three basic land cards, reveal them, put them into your "
              "hand, then shuffle.",
              "up to two basic land cards, reveal those cards, put one onto the "
              "battlefield tapped and the other into your hand, then shuffle.",
              "a creature card, put it into your graveyard, then shuffle.",
              "a creature card, reveal it, then shuffle and put that card on "
              "top.",
              "up to two creature cards, put those cards onto the battlefield, "
              "then shuffle.")],
          [[3, 0, 0, 3, 3], [1, 0, 1, 4, 1], [0, 1, 0, 5, 0], [0, 0, 0, 6, 0],
           [0, 0, 2, 4, 0]])
    g = game("karlov", "Vampiric Tutor")
    g.library = [body("Bear"), *(land() for _ in range(20))]
    top = SR.effect_fn(("tutor", 1), find + "a creature card, then shuffle and "
                      "put that card on top.", "Vampiric Tutor")
    top(g, None, 1)
    check("t the top of the library is what you draw next",
          g.library[-1].name, "Bear")

    # ---- mana for one turn ------------------------------------------------
    def rich(name, lands, want, *more, hand=True):
        """What `name` leaves with `lands` lands and a creature of cost `want`
        in hand: (mana to spend, cards in the graveyard, permanents)."""
        g = game("karlov", name, *(land() for _ in range(lands)), *more)
        big = EN.Card(name="Big", types=frozenset({"Creature"}), power=5,
                      toughness=5, cost={"gen": want}, priority=5.0)
        g.hand, g.land_drops_used = [big], g.land_drops
        g.commander_tax = 40
        if hand:
            mine = g.board.pop(0).card
            g.hand.append(mine)
            SP.Cur.on["hand"](g, mine, "pre")
        else:
            SP.call(g, "pre")
        return len(g.available_mana()), len(g.graveyard), len(g.board)
    check("u Dark Ritual is cast for a five on three lands, and for nothing "
          "else", [rich("Dark Ritual", 3, n) for n in (5, 3, 6)],
          [(5, 1, 3), (3, 0, 3), (3, 0, 3)])
    check("u Lotus Petal and Ashnod's Altar give what they cost, when it casts "
          "something", [rich("Lotus Petal", 3, 4, hand=False),
                        rich("Lotus Petal", 3, 3, hand=False),
                        rich("Ashnod's Altar", 3, 5, body("Bear", 1),
                             hand=False)],
          [(4, 1, 3), (3, 0, 4), (5, 1, 4)])
    g = game("karlov", "Lotus Cobra", land())
    g.board.append(EN.Permanent(land()))
    SP.flush(g)
    units = len(g.available_mana())
    paid = g.pay({"gen": 1})
    lands = sum(p.tapped for p in g.board)
    n = len(g.board)
    SP.MA.empties(g)
    check("u landfall mana is spent before a land's, is no permanent, and is "
          "gone with the phase", (units, paid, lands, n,
                                  len(g.available_mana())), (4, True, 0, 3, 2))
    g = game("karlov", "Cryptolith Rite", body("Bear"), body("Cub"))
    check("u creatures tap for any colour", (
        len(g.available_mana()), g.pay({"R": 1, "U": 1}),
        sum(p.tapped for p in g.board)), (2, True, 2))

    # ---- what a permanent says of the whole table ------------------------
    g = game("karlov", "Hardened Scales")
    one = EN.plus_counters(g, 1), EN.plus_counters(g, 0)
    g.board.pop()
    check("v Hardened Scales: one more, none of none, and not from the yard",
          (one, EN.plus_counters(g, 1)), ((2, 0), 1))
    rite = EN.Card(name="Rite", types=frozenset({"Sorcery"}), cost={"gen": 1})
    got = []
    for name in ("Rhythm of the Wild", "Grand Abolisher"):
        g = game("karlov", name)
        got += [OPP.uncounterable(g, body("Bear")), OPP.uncounterable(g, rite)]
    check("v creature spells, or all of yours, can't be countered", got,
          [True, False, True, True])
    g = game("karlov", "Ramunap Excavator")
    g.hand, g.graveyard = [], [land(), land(), body("Bear")]
    g.land_drops_used = 0
    SP.call(g, "pre")
    first = len(g.hand), len(g.graveyard)
    SP.call(g, "pre")
    check("v a land from the graveyard for the drop, and no more", (
        first, len(g.hand)), ((1, 2), 1))
    check("v a legend by the first word of its name", len(
        SR.read("Loran of the Third Path").unread), 0)

    # w, x: the audit of a thousand cards against their text (§0z393).
    def cast(name, *others, yard=(), hand=()):
        g = game("karlov", name, *others)
        g.graveyard, g.hand = list(yard), list(hand)
        for f in SP.Cur.on.get("spell", ()) if isinstance(
                SP.Cur.on.get("spell", ()), (list, tuple)) else [
                SP.Cur.on["spell"]]:
            f(g, SP.Cur.card)
        return g

    g = game("karlov", "Phyrexian Arena")
    life = g.your_life
    SP.call(g, "upkeep")
    check("w Phyrexian Arena: a card and 1 life",
          (len(g.hand), life - g.your_life), (1, 1.0))
    out = []
    for name in ("Read the Bones", "Sign in Blood"):
        g = cast(name)
        out.append((len(g.hand), 40.0 - g.your_life))
    check("w 2 life for two cards, said either way", out, [(2, 2.0)] * 2)
    g = cast("Snort", hand=[body("A"), body("B"), body("C")])
    check("w Snort: five cards for the hand, not with it",
          (len(g.hand), len(g.graveyard)), (5, 3))
    out = []
    for others in ((), (body("Bear"),)):
        g = cast("Deadly Dispute", *others)
        out.append((len(g.hand), sum(p.card.name == "Bear" for p in g.board)))
    check("w Deadly Dispute: an artifact OR a creature, or nothing",
          out, [(0, 0), (2, 0)])
    g = game("karlov", "Morbid Opportunist")
    SP.call(g, "poddeaths", None, 3)
    one = len(g.hand)
    g2 = game("karlov", "Blood Artist")
    SP.call(g2, "poddeaths", None, 3)
    check("w three deaths: one card a turn; one drain each, not two",
          (one, g2.your_life - 40.0), (1, 3.0))
    check("w a price nothing here takes: not played", [
        SR.read(n).share for n in (
            "Entish Restoration", "Sylvan Library", "Force of Will",
            "Mox Opal")], [0, 0, 0, 0])

    g = game("karlov", "Reanimate")
    yard = [body("Small"), EN._replace(body("Vast"), cost={"gen": 6})]
    g = cast("Reanimate", yard=yard)
    paid = 40.0 - g.your_life
    g = game("karlov", "Sun Titan")
    g.graveyard = [EN._replace(body("Vast"), cost={"gen": 6}), body("Small")]
    SP.call(g, "attack", [g.board[0]])
    check("x Reanimate costs the mana value; Sun Titan's limit is three",
          (paid in (2.0, 6.0), [c.name for c in g.graveyard]),
          (True, ["Vast"]))
    tags = [("wipe" in SR.read(n).fields["tags"]) for n in (
        "Damnation", "Damning Verdict", "Ghostway", "Final Showdown",
        "Chain Reaction")]
    check("x a wipe is one only if it spares nobody", tags,
          [True, False, False, False, False])
    g = game("karlov", "Kiki-Jiki, Mirror Breaker", body("Bear"))
    SP.call(g, "main2")
    two = sum(p.card.name == "Bear" for p in g.board)
    g.turn_cleanup()
    check("x Kiki-Jiki's copy is gone at the end of the turn",
          (two, sum(p.card.name == "Bear" for p in g.board)), (2, 1))
    g = cast("Overwhelming Stampede", body("Bear"), body("Big", 9))
    p = SR.read("Dawn's Truce")
    check("x a gift is theirs: no card of it is yours",
          [d for d in p.read if d.startswith("draw")], [])
    check("x +X/+X is counted: the greatest power",
          [g.power_of(p) for p in g.board[1:]], [11, 18])
    rock = [SR.read(n).fields.get("mana_ability") for n in (
        "Talisman of Dominance", "Arcane Signet")]
    check("x {U} or {B} is both", (rock[0], rock[1][0]),
          ((1, frozenset("UB")), 1))

    check("y a card whose drawback is not played is under half read",
          [n for n in ("Eldrazi Monument", "Xenagos, God of Revels",
                       "Dance of the Dead", "Koskun Falls", "Pact of Negation",
                       "Wayward Swordtooth", "Mox Diamond") if SR.read(n).share >= 0.5], [])
    check("y a cost or a condition nothing here asks: not played",
          [SR.read(n).share for n in ("Tavern Swindler", "Seedtime",
                                      "Alliance of Arms")],
          [0, 0, 0])
    g = cast("Pointed Discussion")
    check("y 'you draw two cards, lose 2 life'",
          (len(g.hand), g.your_life), (2, 38.0))
    g = game("karlov", "Idol of False Gods")
    SP.call(g, "main2")
    check("y what it gives another in quotes is not its own cost",
          [p.card.name for p in g.board][:1], ["Idol of False Gods"])
    g = game("karlov", "Eradicator Valkyrie", body("Bear"))
    SP.call(g, "main2")
    check("y no boast without an attack", len(g.board), 2)
    g = cast("Call of the Death-Dweller", yard=[
        EN._replace(body(n), cost={"gen": 2}) for n in ("A", "B")])
    check("y a TOTAL mana value of three: one of the two",
          len(g.graveyard), 1)
    out = []
    for hand in ([], [body("A"), body("B")]):
        g = game("karlov", "Origin of Thor", body("Big", 9))
        g.hand = list(hand)
        SP.Cur.on["lore"](g, g.board[0], 1)
        out.append(len(g.hand))
        SP.Cur.on["lore"](g, g.board[0], 3)
    check("y a chapter's price is paid; its creature's power is counted",
          (out, [round(o.life) for o in g.opponents]), ([0, 3], [31] * 3))

    out = []
    rocks = [EN._replace(body(f"R{n}"), types=frozenset({"Artifact"}),
                         cost={"gen": n}) for n in (1, 2, 3, 4)]
    for name in ("Trophy Mage", "Tribute Mage"):
        g = game("karlov", name)
        g.library, g.hand = list(rocks), []
        SP.Cur.on.get("enter", lambda *a: None)(g, g.board[0])
        out.append([c.name for c in g.hand])
    ok = SR.SC.cards_of("a dragon creature card")
    check("t mana value 3 is three; a Dragon creature card is a Dragon",
          (out, ok(None, body("Bear"))), ([["R3"], ["R2"]], False))

    real, old = SC.play, dict(SC.W)
    SC.W["arms"] = [None] * 3

    def play(k, seed):
        if k == 1:
            raise ValueError("its reading")
        return 1.0, 2.0, 3
    SC.play = play
    row = SC.job(7)
    SC.play = real
    SC.W.clear()
    SC.W.update(old)
    check("z a card that breaks a game is left out, the others stay",
          (row[0], "its reading" in row[1], row[2]),
          ((1.0, 2.0, 0.0), True, (1.0, 2.0, 0.0)))

    mine = {c.name for c in LIST["karlov"][0]}
    rows = SC.pool("karlov", 40, 5.0, True)
    out = []
    for gained in (2, 3):
        g = game("karlov", "Haliya, Guided by Light")
        SP.S(g)["turn"]["gained"] = gained
        SP.call(g, "end")
        out.append(len(g.hand))
    check("2 'draw a card if you've gained 3 or more life this turn'", out,
          [0, 1])
    g = game("karlov", "Arabella, Abandoned Doll", body("Bear"), body("Big", 9))
    SP.call(g, "attack", [g.board[0]])
    check("2 X is the creatures with power 2 or less", g.your_life, 42.0)
    out = []
    for lands in (4, 5):
        g = game("karlov", "Helm of the Host", body("Bear"),
                 *[land() for _ in range(lands)])
        SP.call(g, "main")
        SP.call(g, "combat")
        out.append(sum(p.card.name == "Bear" for p in g.board))
    check("2 a copy of the equipped creature, once {5} is paid", out, [1, 2])
    g = game("karlov", "Shadrix Silverquill", body("Bear"))
    SP.call(g, "combat")
    check("2 each mode for a different player: one is yours",
          len(g.hand) + len(g.board), 3)
    g = game("karlov", "Winds of Change")
    g.hand = [body(n) for n in "ABCD"]
    SP.Cur.on.get("spell", lambda *a: None)(g, SP.Cur.card)
    check("2 a hand shuffled away and as many cards drawn",
          (len(g.hand), len(g.graveyard)), (4, 0))

    uro = "Uro, Titan of Nature's Wrath"
    out = []
    for way in ("cast", "escaped", "cast again"):
        g = game("dathonlist", uro)
        KW.wake(g)
        card = SP.Cur.card
        for turn in way.split()[1:] and ("escaped", "cast") or (way,):
            g.board, life = EN.Board(), g.your_life
            SP.flush(g)
            if turn == "escaped":
                g.graveyard.append(card)
                KW._from_yard(g, card, back=True)
            else:
                g.graveyard.clear()
                FX.resolve(g, card)
            SP.flush(g)
        out.append((len(g.board), g.your_life - life))
    check("3 Uro stays only if it escaped; its other trigger is the same",
          out, [(0, 3.0), (1, 3.0), (0, 3.0)])
    out = []
    for n in (2, 3):
        g = cast("Thrilling Discovery", hand=[body(x) for x in "ABC"[:n]])
        out.append((len(g.hand), len(g.graveyard)))
    check("5 'then you may discard two cards': three for two, or nothing",
          out, [(2, 0), (4, 2)])
    out = []
    for lands, sick in ((1, False), (2, False), (2, True)):
        g = game("azusa", "Joraga Treespeaker",
                 *[land() for _ in range(lands)])
        KW.wake(g, SR.read("Joraga Treespeaker").specs)
        g.board[0].sick = sick
        SP.call(g, "pre")
        made = g.board[0].card.mana_ability
        out.append((made and made[0], sum(p.tapped for p in g.board[1:]),
                    g.power_of(g.board[0])))
    check("6 a leveler makes mana once its level is paid, and not before",
          out, [(None, 0, 1), (2, 2, 1), (None, 0, 1)])
    staff, out = "Caduceus, Staff of Hermes", []
    for life, lands in ((30, 3), (29, 3), (30, 1)):
        g = game("karlov", staff, body("Bear"), *[land() for _ in range(lands)])
        g.your_life = life
        SP.call(g, "main")
        out.append((g.power_of(g.board[1]), len(g.available_mana())))
    check("3 its second line asks the one equip cost, and its own condition",
          out, [(7, 1), (2, 1), (2, 1)])
    out = []
    for name in ("Salt Vampire", "Dowsing Dagger // Lost Vale"):
        g = game("karlov", name)
        out.append((len(g.hand), len(g.board)))
    check("4 what an opponent draws or creates is not yours", out,
          [(0, 1), (0, 1)])
    check("y a price said as 'sacrifice it unless' is a price",
          SR.read("Phyrexian Dreadnought").share < 0.5, True)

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
        {"B", "O", "a", "e", "o", "w"}),
    "nobody pays a tax": (PE, "pays", lambda g, o, tax: False, {"E"}),
    "an opponent is not heard": (SR, "POD", {}, {"E"}),
    # (3 was left out of this set at first: Uro's 3 life is a hung event.
    # Nor 5: so is what a spell does.)
    # (H was in this set before its first run: an ability of a STEP does not
    # go through `hang`.)
    "no event is hung": (SR, "hang", lambda *a: False, {
        "B", "E", "N", "P", "U", "V", "W", "a", "b", "d", "f", "j", "o", "r", "t",
        "2", "3", "5", "u", "v", "w", "x", "y"}),
    "every price in mana is free": (SP, "pays", lambda g, cost: True,
                                    {"U", "V", "d"}),
    # (t was left out of this set at first: a Bear is then a Dragon card too.)
    "every creature is of the kind": (SR.SC, "is_kin", lambda *a: True,
                                      {"a", "h", "t"}),
    "nothing answers the pod": (SR, "shield", lambda text: (None, [text]),
                                {"b", "Y"}),
    "a counter that is a number is never there": (
        SP, "marked", lambda g, s, kind: 0, {"j", "q"}),
    "it never turns over": (SP, "transform", lambda g, s, *_: None,
                            {"j", "o", "s"}),
    "what is spent, milled out or made is not heard": (
        SR, "SPENT", re.compile(r"^(?P<spent>never)(?P<yard>)(?P<dead>)"
                                r"(?P<body>)"), {"q"}),
    "a search finds nothing": (SP, "search", lambda *a: None, {"t"}),
    "nothing floats": (SP.MA, "add", lambda *a: None, {"u"}),
    "a ritual is always worth it": (SP.MA, "enables", lambda *a, **k: True,
                                    {"u"}),
    "a counter is a counter": (SP.MA, "counters_more", lambda t, p: lambda n: n,
                               {"v"}),
    "life lost is free": (SP, "bleed", lambda g, n: None,
                          {"m", "w", "x", "y"}),
    "a drawback left out is no matter": (SR, "OWES", re.compile("^never$"),
                                         {"y"}),
    "every wipe takes everything": (SR, "sweeps", lambda text: True, {"x"}),
    "no price is out of reach": (SR, "UNPAID", re.compile("^never$"),
                               {"w", "y"}),
    "nobody fights": (SP, "fight", lambda *a: None, {"r"}),
    "nothing is doubled": (SP, "twice", lambda *a: None, {"r"}),
    "the sun never sets": (SP, "spell_said", lambda g, who: SP.S(g)[
        "var"]["said"].update({who: 2}), {"s"}),
    "no text wins the game": (SP, "win", lambda g: None, {"k"}),
    "it never comes back": (SP, "come_back", lambda *a: None, {"o"}),
    "the other price is not paid": (KW, "pay_alternative", lambda *a: None,
                                    {"c"}),
    "nobody counts the energy": (SP, "energy", lambda g, n: True, {"W"}),
    "nobody is paired": (SP, "pair", lambda g, src: None, {"Y"}),
    "nothing is lent": (KW, "granted", lambda g, p, k: False,
                        {"L", "g"}),
    "a Saga stays on its first chapter": (
        SP, "chapter", lambda last, acts: lambda g, s: [
            a(g, s, 1) for a in acts.get(1, ())], {"M", "i", "o"}),
    "a slot the owner has cut": (SC, "CUT", {
        **SC.CUT, "azusa": "Storm Cauldron"}, {"K"}),
    "an if is always true": (SR, "condition", lambda *a: lambda g, s: True,
                            # (3 was left out at first: 30 life is an if.)
                            {"2", "3", "H", "N", "j", "k", "s"}),
    "the question is left at the end": (SR, "asked_first", lambda line: line,
                                        {"2"}),
    "a price said last is not asked": (SR, "THENPAY", re.compile("^never$"),
                                       {"5"}),
    "what they are given is yours": (SR, "THEIR_GAIN", re.compile("^never$"),
                                     {"4"}),
    "what is worn costs nothing": (SR, "wearer", lambda on, p, t, cost, *a, real=
                                   SR.wearer, **k: real(on, p, t, 0, *a, **k),
                                   {"2", "3"}),
    "every level is reached": (SP, "risen", lambda n: lambda g, s: True,
                               {"6"}),
    "a Titan always escaped": (SR, "escaped", lambda g, p: True, {"3"}),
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

#!/usr/bin/env python3
"""Pin the Saga rules (`edhmc.sagas`, CR 714) and the four commanders'
text in the Saga engine (`edhmc.saga`), §0z286.

    python -m tests.test_saga_engine
    python -m tests.test_saga_engine --mutate   # 9 mutations, exact sets

CASES
  A a Saga enters with one lore counter and chapter I resolves (714.3a):
    History of Benalia makes one Knight
  B as main phase 1 begins, a lore counter on each Saga (714.3c): chapter II
  C at its final chapter the Saga is SACRIFICED (714.4): off the
    battlefield, in the graveyard
  D NARCI: that sacrifice draws a card ("whenever you sacrifice an
    enchantment"), and the final chapter drains X = the Saga's mana value
    from each opponent and gains X
  E a flip Saga's final chapter EXILES it, which is not a sacrifice: no Narci
    draw, the drain still fires (the final chapter resolved), the back face
    is on the battlefield
  F READ AHEAD at chapter II triggers chapter II only (702.155a): The
    Weatherseed Treaty makes a Saproling and fetches no land
  G two lore counters at once trigger both chapters they cross (714.2b):
    Three Blind Mice copies a token twice
  H SIGURD: a +1/+1 counter per lore COUNTER (603.2c), including the one a
    Saga enters with (122.6): 1 entering + 2 at once = 3
  I GARNET: her attack removes a counter from each Saga and puts that many
    on her; the next main phase re-triggers the same chapter (Knights of
    Round makes three Knights again)
  J DATHON: casting a Saga draws a card and deals 2 to each opponent;
    casting a non-Saga enchantment draws and deals nothing
  K DATHON's {2}: a lore counter per {2} on a Saga, and its chapters resolve
  L `sagas.check_chapters` raises on a table missing a chapter, and on a
    table naming a card that is not a Saga; the engine's table passes
  M proliferate: a lore counter on a Saga that has one, none on a Saga at
    zero; +1 on a creature with counters, none on one without
  N SATSUKI's {T}: a lore counter on each Saga
  O the generator reads chapter numerals (`tag_flying.roman`), and the
    generated SAGA has Knights of Round's five chapters and Love Song's read
    ahead
  P a played game under each commander fires its own counter in 60 games

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  state_based never sacrifices                 -> C, D
  read ahead ignored                           -> F
  only the highest chapter crossed triggers    -> G
  Sigurd's trigger once per event              -> H
  garnet_rewind "none" (cfg)                   -> I, P
  dathon_sink False (cfg)                      -> K
  a flip is a sacrifice                        -> E
  check_chapters accepts anything              -> L
  proliferate_sagas False (cfg)                -> M

UNMUTATED (§0z15): A, B, J, N and O pin the reading itself -- a mutation of
each would be the case restated. P is a smoke test: it proves each counter
fires, not that it fires the right number of times (the cases above do).
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.saga as SA
import edhmc.sagas as S
from edhmc.decks import saga_v1 as D
from edhmc.decks._evasion import SAGA
from edhmc.experiment import DEFAULT_CFG
from tools.tag_flying import roman

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, _ = D.build(D.NARCI)
CARD = {c.name: c for c in DECK}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(cmd=D.NARCI, on_board=True, lands=0):
    g = SA.SagaGame(list(DECK), cmd, dict(DEFAULT_CFG, turns=20, **CFG), 1)
    g.board = EN.Board()
    g.hand, g.graveyard, g.lore = [], [], {}
    g.turn = 3
    perm = None
    if on_board:
        g.commander_cast = True
        perm = g.make_permanent(cmd, sick=False)
    for _ in range(lands):
        g.board.append(EN.Permanent(card=CARD["Forest"], sick=False))
    return g, perm


def enter(g, name):
    return g.enter_permanent(CARD[name])


def opp_life(g):
    return sum(o.life for o in OPP.living(g))


def run_cases():
    PASS.clear()
    FAIL.clear()

    g, _ = game(on_board=False)
    s = enter(g, "History of Benalia")
    check("A enters with one lore counter, chapter I: one Knight",
          (S.lore_of(g, s), g.m["tokens_made"]), (1, 1))
    S.precombat_main(g)
    check("B main phase 1: a lore counter, chapter II: a second Knight",
          (S.lore_of(g, s), g.m["tokens_made"]), (2, 2))
    S.precombat_main(g)
    check("C the final chapter: sacrificed, in the graveyard",
          (any(p is s for p in g.board), CARD["History of Benalia"] in
           g.graveyard, g.m["sagas_sacrificed"]), (False, True, 1))

    g, _ = game()
    s = enter(g, "History of Benalia")
    before, life, hand = opp_life(g), g.your_life, len(g.hand)
    n_opp = len(OPP.living(g))
    S.precombat_main(g)
    S.precombat_main(g)
    check("D Narci: the sacrifice draws, the final chapter drains 3",
          (len(g.hand) - hand, before - opp_life(g), g.your_life - life),
          (1, 3 * n_opp, 3))

    g, _ = game()
    s = enter(g, "Azusa's Many Journeys")
    hand = len(g.hand)
    S.precombat_main(g)
    S.precombat_main(g)
    check("E a flip is not a sacrifice: no draw, the drain fires, the back "
          "face is out",
          (len(g.hand) - hand, g.m["narci_drains"], g.has(SA.LIKENESS.name),
           CARD["Azusa's Many Journeys"] in g.graveyard),
          (0, 1, True, False))

    saved = dict(CFG)
    CFG["read_ahead_start"] = 2
    g, _ = game(on_board=False)
    s = enter(g, "The Weatherseed Treaty")
    check("F read ahead at II: a Saproling, no land",
          (S.lore_of(g, s), g.m["tokens_made"], g.m["lands_fetched"]),
          (2, 1, 0))
    CFG.clear()
    CFG.update(saved)

    g, _ = game(on_board=False)
    s = enter(g, "Three Blind Mice")
    S.put_lore(g, s, 2)
    check("G two counters at once: chapters II and III both resolve",
          (S.lore_of(g, s), g.m["tokens_made"], g.m["tokens_copied"]),
          (3, 3, 2))

    g, sig = game(D.SIGURD)
    g.tokens(SA.MOUSE, 1)
    s = enter(g, "History of Benalia")
    S.put_lore(g, s, 2)
    check("H Sigurd: one counter per lore counter, entering included",
          g.m["sigurd_counters"], 3)

    g, garnet = game(D.GARNET)
    s = enter(g, "Summon: Knights of Round")
    g.garnet_attacks(garnet)
    S.precombat_main(g)
    knights = sum(1 for p in g.board if p.card is SA.KNIGHT)
    check("I Garnet: a counter off each Saga onto her, chapter I again",
          (garnet.counters, S.lore_of(g, s), knights), (1, 1, 6))

    g, _ = game(D.DATHON)
    before, drawn = opp_life(g), g.m["cards_drawn"]
    n_opp = len(OPP.living(g))
    g.on_cast(CARD["Three Blind Mice"])
    saga = (g.m["cards_drawn"] - drawn, before - opp_life(g))
    before, drawn = opp_life(g), g.m["cards_drawn"]
    g.on_cast(CARD["Enchantress's Presence"])
    check("J Dathon: a Saga draws and deals 2 each; another enchantment draws",
          (saga, (g.m["cards_drawn"] - drawn, before - opp_life(g))),
          ((1, 2 * n_opp), (1, 0)))

    g, _ = game(D.DATHON, lands=4)
    s = enter(g, "Three Blind Mice")
    g.dathon_step()
    check("K Dathon's {2}: two counters for four mana, chapters resolve",
          (g.m["dathon_lore"], S.lore_of(g, s), g.m["tokens_copied"]),
          (2, 3, 2))

    f = (lambda g, s: None)
    bad = []
    for table, names in (({"History of Benalia": {1: f, 2: f}},
                          ["History of Benalia"]),
                         ({"Sol Ring": {1: f}}, ["Sol Ring"])):
        try:
            S.check_chapters(table, names)
            bad.append(False)
        except ImportError:
            bad.append(True)
    try:
        S.check_chapters(SA.CHAPTERS, [c.name for c in DECK])
        real_ok = True
    except ImportError:
        real_ok = False
    check("L check_chapters raises on a missing chapter and a non-Saga",
          (bad, real_ok), ([True, True], True))

    g, _ = game(on_board=False)
    a = enter(g, "History of Benalia")
    b = enter(g, "Three Blind Mice")
    g.lore[id(b)] = 0
    c1, c2 = g.tokens(SA.BEAST, 2)
    c1.counters = 1
    g.proliferate()
    check("M proliferate: a Saga with lore and a creature with counters only",
          (S.lore_of(g, a), S.lore_of(g, b), c1.counters, c2.counters),
          (2, 0, 2, 0))

    g, _ = game(on_board=False)
    sat = g.make_permanent(CARD["Satsuki, the Living Lore"], sick=False)
    a = enter(g, "History of Benalia")
    b = enter(g, "Three Blind Mice")
    g.satsuki_step()
    check("N Satsuki: a lore counter on each Saga",
          (S.lore_of(g, a), S.lore_of(g, b), sat.tapped), (2, 2, True))

    check("O the generator's numerals and the generated chapters",
          ([roman(x) for x in ("I", "II", "III", "IV", "V", "VI", "IX")],
           [k for k, _ in SAGA["Summon: Knights of Round"][1]],
           SAGA["Summon: Knights of Round"][0],
           SAGA["Love Song of Night and Day"][0]),
          ([1, 2, 3, 4, 5, 6, 9], [1, 2, 3, 4, 5], False, True))

    fired = {}
    for cmd, key in ((D.NARCI, "narci_drains"), (D.SIGURD, "sigurd_counters"),
                     (D.GARNET, "garnet_rewinds")):
        deck, _ = D.build(cmd)
        fired[key] = sum(
            SA.simulate(deck, cmd, dict(DEFAULT_CFG, turns=12, **CFG),
                        9000 + i)[key] > 0 for i in range(60)) > 0
    check("P each commander's counter fires in played games",
          sorted(k for k, v in fired.items() if v),
          ["garnet_rewinds", "narci_drains", "sigurd_counters"])
    return set(FAIL)


def main():
    if not MUTATE:
        print("the Saga rules and the four commanders (§0z286)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_sb, real_ra, real_put = S.state_based, S.read_ahead, S.put_lore
    real_lore_put, real_flip = SA.SagaGame.on_lore_put, SA.SagaGame.flip
    real_check = S.check_chapters

    def put_top_only(g, perm, k=1, only=None):
        top = S.lore_of(g, perm) + k
        return real_put(g, perm, k, only=only if only is not None else top)

    def flip_sacrifices(self, perm):
        if not S.on_battlefield(self, perm):
            return None
        self.sacrifice(perm)
        back = self.make_permanent(SA.BACK_FACE[perm.card.name], sick=True)
        return back

    patches = {
        "state_based": (S, "state_based", lambda g, perm: None),
        "read_ahead": (S, "read_ahead", lambda card: False),
        "put_lore": (S, "put_lore", put_top_only),
        "on_lore_put": (SA.SagaGame, "on_lore_put",
                        lambda self, perm, k: real_lore_put(self, perm, 1)),
        "flip": (SA.SagaGame, "flip", flip_sacrifices),
        "check_chapters": (S, "check_chapters", lambda table, names: None),
    }
    muts = [
        ("state_based never sacrifices", {"C", "D"}, None, "state_based"),
        ("read ahead ignored", {"F"}, None, "read_ahead"),
        ("only the highest chapter triggers", {"G"}, None, "put_lore"),
        ("Sigurd once per event", {"H"}, None, "on_lore_put"),
        ("garnet_rewind none", {"I", "P"}, {"garnet_rewind": "none"}, None),
        ("dathon_sink False", {"K"}, {"dathon_sink": False}, None),
        ("a flip is a sacrifice", {"E"}, None, "flip"),
        ("check_chapters accepts anything", {"L"}, None, "check_chapters"),
        ("proliferate_sagas False", {"M"}, {"proliferate_sagas": False}, None),
    ]
    bad = 0
    for label, want, cfg, patch in muts:
        CFG.clear()
        if cfg:
            CFG.update(cfg)
        if patch:
            obj, attr, fn = patches[patch]
            setattr(obj, attr, fn)
        try:
            got = run_cases()
        finally:
            S.state_based, S.read_ahead, S.put_lore = real_sb, real_ra, real_put
            SA.SagaGame.on_lore_put, SA.SagaGame.flip = real_lore_put, real_flip
            S.check_chapters = real_check
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

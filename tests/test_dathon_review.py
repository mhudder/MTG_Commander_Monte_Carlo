#!/usr/bin/env python3
"""The Dathon list's review fixes (§0z322), each on a game state built by
hand.

    python -m tests.test_dathon_review
    python -m tests.test_dathon_review --mutate   # 20 mutations, exact sets

CASES:
  RV1 Heroic Intervention is held as protection: a wipe with it in hand and
      mana up is met with indestructible and the card is spent (the engine
      had set `protection_cards` to (), and it played as a blank)
  RV2 Sanctum Weaver taps for the commander's colour the hand wants: {U}
      for a blue hand, {R} for a red one (it was W or G only)
  RV3 a land put onto the battlefield keeps its own entry rule: The Mending
      of Dominaria III returns Ketria Triome tapped; Nature's Lore at 3 life
      puts Breeding Pool in tapped and pays nothing (both came in untapped
      for free)
  RV4 Summon: Fenrir III against the pod's bodies' power: your 3-power
      creature draws against bodies of power 2, not against one of power 5
  RV5 Summon: Kujata I is a route answer: up to two creature pieces of
      toughness 3 or less (it was blind)
  RV6 Summon: Kujata II: the pod's three biggest untapped bodies cannot
      block this turn, and block again after their untap step
  RV7 `chapter_draws` reads Heaven Sent III's "draw seven cards" as 7
  RV8 Summon: Bahamut IV counts a token copy's mana value
  RV9 Boseiju Reaches Skyward II puts a land on top only while land-light:
      not with six lands out, yes with three and none in hand

FROM THE THREE REVIEWERS:
  RV10 a flip Saga's back face ENTERS: Fable III's Reflection of Kiki-Jiki
       draws for Eidolon of Blossoms, and `lore_draws` counts that draw
  RV11 Geist's {1} off holds on the pod's turn: Arcane Denial cast as a
       response from one Island
  RV12 Karn's Bastion keeps a held Counterspell's {U}{U}, as Dathon's sink
       does, and does not proliferate a creature Saga
  RV13 the discard keeps a land below five lands out, and keeps the
       Counterspell over a card whose table row is lower (Power Conduit)
  RV14 a fetchland is two landfalls: itself and the land it finds
  RV15 Summon: Titan has its printed trample (the generated set)
  RV16 Avatar Kuruk's Spirits cannot block
  RV17 Branch of Boseiju has reach
  RV18 Remnant of the Rising Star has trample with its +5/+5, not without
  RV19 the legend rule: a second Smaug is made, the first dies, 14 Treasures
  RV20 a copy is chosen by copiable size: a 2/2 over a 1/1 with 3 counters
  RV21 a lethal Saga cast with Dathon out is made with 7 cards left
  RV22 an exiled land (Roku I) is played before a hand land
  RV23 each fetchland's colours are what it finds; a wrong one is caught

MUTATIONS, WRITTEN BEFORE THE RUN (RV10, RV12, RV14 and RV19 set a switch
until Stage 3.4 removed it, §0z335; each now writes the old rule out, with
the same set), exact sets:
  protection_cards () (cfg)                      -> RV1
  weaver_colour_legacy True (cfg)                -> RV2
  put_land forces an untapped entry              -> RV3
  fenrir_vs_bodies False (cfg)                   -> RV4
  Kujata I blind again                           -> RV5
  cant_block_bodies does nothing                 -> RV6
  the draw regex without five to seven           -> RV7
  Bahamut IV leaves tokens out again             -> RV8
  boseiju_top "always" (cfg)                     -> RV9
  the flipped back face only "creature enters"    -> RV10
  response_cost pays the printed cost            -> RV11
  proliferate takes every Saga                   -> RV12
  discard_rule "legacy" (cfg)                    -> RV13
  landfall by board difference (a fetch is one)  -> RV14
  cant_block answers False                       -> RV16
  reach_granted answers False                    -> RV17
  remnant_on is always False                     -> RV18
  no token copy of a legend already out          -> RV19
  win_beats_reserve False (cfg)                  -> RV21
  exiled_lands_first False (cfg)                 -> RV22
UNMUTATED (§0z15): RV15 and RV23 read generated data and the module's own
check, which nothing switches; RV20 has no switch (the old key is gone).
NOT PINNED, measured as switches instead: `sink_then_cast` (a turn-order
change in `take_turn`) and the per-step reserve in `dathon_step`.
"""
import re
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.saga as SA
import edhmc.sagas as S
from edhmc.decks import dathonlist_v1 as DL
from edhmc.experiment import DEFAULT_CFG

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = DL.build()
CARD = {c.name: c for c in DECK}
LAND = {c.name: c for c in DECK if c.is_land}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(lands=0, life=30.0, **cfg):
    g = SA.SagaGame(list(DECK), CMD, dict(DEFAULT_CFG, turns=20,
                                          **{**cfg, **CFG}), 1)
    g.board = EN.Board()
    g.hand, g.graveyard, g.lore = [], [], {}
    g.turn = 6
    g.your_life = life
    for _ in range(lands):
        g.board.append(EN.Permanent(card=CARD["Forest"], sick=False))
    return g


def put(g, name):
    return g.make_permanent(CARD[name], sick=False)


def pod(g, counts):
    for q, n in zip(g.opponents, counts):
        q.creatures = float(n)
        OPP.pod_bodies(g, q)


def run_cases():
    PASS.clear()
    FAIL.clear()
    g = game(lands=5)
    g.hand = [CARD["Heroic Intervention"]]
    check("RV1 Heroic Intervention meets a wipe with indestructible, spent",
          (OPP.try_protect(g, 0.0, "wipe"), len(g.hand)),
          ("indestructible", 0))

    g = game()
    w = put(g, "Sanctum Weaver")
    for n in ("Wild Growth", "Exploration", "Rhystic Study"):
        put(g, n)
    cols = []
    for hand in (["Counterspell", "Kiora Bests the Sea God"],
                 ["The Wrath of Khan", "Maximum Carnage"]):
        g.hand = [CARD[n] for n in hand]
        units = g.available_mana()
        cols.append(sorted({"".join(sorted(u)) for u, o in
                            zip(units, units.owners) if o is w}))
    check("RV2 Sanctum Weaver: {U} for a blue hand, {R} for a red one",
          cols, [["U"], ["R"]])

    g = game()
    g.graveyard = [CARD["Ketria Triome"]]
    s = put(g, "The Mending of Dominaria")
    SA.CHAPTERS["The Mending of Dominaria"][3](g, s)
    triome = next(p for p in g.board if p.card.name == "Ketria Triome")
    g2 = game(life=3.0)
    g2.library = [CARD["Breeding Pool"]]
    g2.resolve(CARD["Nature's Lore"])
    pool = next(p for p in g2.board if p.card.name == "Breeding Pool")
    check("RV3 Mending III: Ketria Triome tapped; Nature's Lore at 3 life: "
          "Breeding Pool tapped, no life paid",
          (triome.tapped, pool.tapped, g2.your_life), (True, True, 3.0))

    drew = []
    for counts, big in (((2, 0, 0), 2), ((1, 0, 0), 5)):
        g = game()
        g.make_permanent(CARD["Destiny Spinner"], sick=False)   # power 2
        g.board[-1].counters = 1                                # -> 3
        pod(g, counts)
        b = OPP.pod_bodies(g, g.opponents[0])
        for i, body in enumerate(b):
            b[i] = body._replace(power=big) if hasattr(body, "_replace") \
                else body
        g.opponents[0].bodies = b
        n0 = len(g.hand)
        fen = put(g, "Summon: Fenrir")
        SA.CHAPTERS["Summon: Fenrir"][3](g, fen)
        drew.append(len(g.hand) - n0)
    check("RV4 Fenrir III: draws against bodies of power 2, not of power 5",
          drew, [1, 0])

    seen = []
    real = OPP.answer_pieces
    OPP.answer_pieces = lambda g, name, reach: seen.append(reach) or 0
    try:
        g = game()
        kuj = put(g, "Summon: Kujata")
        SA.CHAPTERS["Summon: Kujata"][1](g, kuj)
    finally:
        OPP.answer_pieces = real
    check("RV5 Kujata I: a route answer, two creature pieces, toughness 3",
          [(sorted(r.types), r.n, r.max_toughness) for r in seen],
          [(["Creature"], 2, 3)])

    g = game()
    pod(g, (3, 2, 0))
    before = sum(len(OPP.available_blockers(g, o)[0]) for o in g.opponents)
    kuj = put(g, "Summon: Kujata")
    SA.CHAPTERS["Summon: Kujata"][2](g, kuj)
    during = sum(len(OPP.available_blockers(g, o)[0]) for o in g.opponents)
    for o in g.opponents:
        OPP.untap_bodies(o, len(OPP.pod_bodies(g, o)))
    after = sum(len(OPP.available_blockers(g, o)[0]) for o in g.opponents)
    check("RV6 Kujata II: three bodies can't block this turn, then can",
          (before, during, after), (5, 2, 5))

    g = game()
    check("RV7 chapter_draws reads Heaven Sent III's seven",
          SA.chapter_draws(g, CARD["Heaven Sent"], 3), 7)

    g = game()
    bah = put(g, "Summon: Bahamut")
    copy = g.make_permanent(CARD["Summon: Titan"], sick=False, is_token=True)
    life = sum(o.life for o in OPP.living(g))
    SA.CHAPTERS["Summon: Bahamut"][4](g, bah)
    check("RV8 Bahamut IV counts a token copy's mana value (5)",
          (life - sum(o.life for o in OPP.living(g))) / OPP.pod_size(g),
          float(copy.card.mv))

    tops = []
    for lands in (6, 3):
        g = game(lands=lands)
        g.graveyard = [CARD["Island"]] if "Island" in CARD else [
            c for c in DECK if c.name == "Island"][:1]
        bos = put(g, "Boseiju Reaches Skyward")
        top = g.library[-1]
        SA.CHAPTERS["Boseiju Reaches Skyward"][2](g, bos)
        tops.append(g.library[-1] is not top)
    check("RV9 Boseiju II: no land on top with six lands out, yes with three",
          tops, [False, True])
    run_review()
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return set(FAIL)


def run_review():
    from edhmc.decks._evasion import TRAMPLE
    g = game()
    g.make_permanent(CARD["Eidolon of Blossoms"], sick=False)
    fable = put(g, "Fable of the Mirror-Breaker")
    g.lore[id(fable)] = 2
    guard = g.lore_draws(fable)
    n0 = len(g.hand)
    S_put(g, fable)
    check("RV10 Fable III's back face enters: Eidolon draws, and the guard "
          "counted it", (len(g.hand) - n0, guard), (1, 1))

    g = game()
    g.board.append(EN.Permanent(card=CARD["Island"] if "Island" in CARD
                                else LAND["Island"], sick=False))
    put(g, "Geist of Saint Thalia")
    g.hand = [CARD["Arcane Denial"]]
    check("RV11 Geist's {1} off on the pod's turn: Arcane Denial from one "
          "Island", OPP._cast_response(g, CARD["Arcane Denial"], "test"),
          True)

    g = game(lands=2)
    for _ in range(2):
        g.board.append(EN.Permanent(card=LAND["Island"], sick=False))
    g.board.append(EN.Permanent(card=CARD["Karn's Bastion"], sick=False))
    bath = put(g, "The Bath Song")
    g.lore[id(bath)] = 1
    g.hand = [CARD["Counterspell"]]
    g.sinks()
    kept = g.can_afford({"U": 2})
    g2 = game(lands=6)
    g2.board.append(EN.Permanent(card=CARD["Karn's Bastion"], sick=False))
    kuj = put(g2, "Summon: Kujata")
    g2.lore[id(kuj)] = 1
    g2.sinks()
    check("RV12 Karn's Bastion keeps {U}{U} for a held Counterspell and "
          "leaves a creature Saga alone",
          (kept, S.lore_of(g, bath), S.lore_of(g2, kuj)), (True, 1, 1))

    g = game(lands=3)
    forest = LAND["Forest"]
    # Power Conduit's T20 row (+0.0032) is below Counterspell's (+0.0079):
    # the old key took the land, then the Counterspell (priority 2).
    g.hand = [forest, CARD["Counterspell"], CARD["Power Conduit"]]
    first = SA._worst(g)
    check("RV13 the discard keeps a land below five, and the Counterspell "
          "over a card whose row is lower",
          first.name, "Power Conduit")

    g = game(lands=5)
    g.land_drops, g.land_drops_used = 1, 0
    calls = []
    real = g.landfall
    g.landfall = lambda p: (calls.append(p.card.name), real(p))
    g.hand = [CARD["Misty Rainforest"]]
    g.land_step()
    check("RV14 a fetchland is two landfalls", len(calls), 2)

    check("RV15 Summon: Titan has its printed trample",
          "Summon: Titan" in TRAMPLE, True)

    g = game()
    spirit = g.make_permanent(SA.KURUK_SPIRIT, sick=False, is_token=True)
    check("RV16 Avatar Kuruk's Spirit cannot block",
          any(b.ref is spirit for b in OPP.your_blockers(g)), False)

    g = game(lands=4)
    branch = g.make_permanent(SA.BRANCH, sick=False)
    check("RV17 Branch of Boseiju has reach", OPP.reach_of(g, branch), True)

    g = game()
    rem = g.make_permanent(SA.REMNANT, sick=False)
    before = OPP.trample_of(g, rem)
    for _ in range(5):
        q = put(g, "Destiny Spinner")
        q.counters = 1
    check("RV18 Remnant: trample with five modified creatures, not before",
          (before, OPP.trample_of(g, rem)), (False, True))

    g = game()
    g.tokens(SA.SMAUG, 1)
    g.tokens(SA.SMAUG, 1)
    check("RV19 the legend rule: one Smaug left, 14 Treasures",
          (sum(1 for p in g.board if p.card is SA.SMAUG),
           sum(1 for p in g.board if p.card is SA.TREASURE)), (1, 14))

    g = game()
    soldier = g.make_permanent(SA.SOLDIER, sick=False, is_token=True)
    soldier.counters = 3
    g.make_permanent(SA.GOBLIN_SHAMAN, sick=False, is_token=True)
    made = g.copy_token()
    check("RV20 a copy by copiable size: the 2/2 Goblin, not the 1/1 with "
          "counters", [p.card.name for p in made], [SA.GOBLIN_SHAMAN.name])

    g = game(lands=4)
    g.commander_cast = True
    g.make_permanent(CMD, sick=False)
    for o in g.opponents:
        o.life = 2.0
    g.library = g.library[:7]
    check("RV21 a lethal Saga cast is made with 7 cards left",
          g.cast_safe(CARD["Song of Freyalise"]), True)

    g = game()
    for _ in range(2):
        g.board.append(EN.Permanent(card=LAND["Island"], sick=False))
    g.land_drops, g.land_drops_used = 1, 0
    g.hand = [LAND["Forest"]]
    island = [c for c in DECK if c.name == "Island"][1]
    g.playable = [island]
    g.playable_until[id(island)] = g.turn
    g.land_step()
    check("RV22 the exiled land is played before the hand's",
          (any(p.card is island for p in g.board), LAND["Forest"] in g.hand),
          (True, True))

    from edhmc.decks.saga_v1 import L
    bad = [L("Polluted Delta", "U") if c.name == "Polluted Delta" else c
           for c in DECK]
    try:
        DL.check_fetch_colours(bad)
        caught = False
    except AssertionError:
        caught = True
    DL.check_fetch_colours(DECK)
    check("RV23 each fetch's colours are what it finds; a wrong one caught",
          caught, True)


def S_put(g, perm):
    import edhmc.sagas as S
    S.put_lore(g, perm, 1)


def _bahamut_4_old(g, s):
    x = sum(p.card.mv for p in g.board if p is not s and not p.is_token)
    g.deal_pod_damage(x * OPP.pod_size(g), each=True)


def main():
    if not MUTATE:
        return 1 if run_cases() else 0
    real_put = SA.SagaGame.put_land
    real_kuj1 = SA.CHAPTERS["Summon: Kujata"][1]
    real_cant = OPP.cant_block_bodies
    real_re = SA._DRAW_RE
    real_bah = SA.CHAPTERS["Summon: Bahamut"][4]
    real_rc = SA.SagaGame.response_cost
    real_cb = SA.SagaGame.cant_block
    real_rg = SA.SagaGame.reach_granted
    real_ro = SA.SagaGame.remnant_on

    def forced_untapped():
        SA.SagaGame.put_land = lambda self, card, tapped=None: real_put(
            self, card, tapped=False if tapped is None else tapped)

    real_flip = SA.SagaGame.flip
    real_takes = SA.SagaGame.proliferate_takes
    real_landfalls = SA.SagaGame.landfalls
    real_tokens = SA.SagaGame.tokens

    def old_flip():
        def flip(self, perm):
            self.etb = self.creature_entered     # the old entry
            try:
                return real_flip(self, perm)
            finally:
                del self.etb
        SA.SagaGame.flip = flip

    def old_landfalls():
        def landfalls(self, before, mark):
            del self.land_entry_log[mark:]
            for p in [p for p in self.board if p.card.is_land
                      and id(p) not in before]:
                self.landfall(p)
        SA.SagaGame.landfalls = landfalls

    def old_legend():
        def tokens(self, card, n=1, tapped=False, hasty=False):
            if "legendary" in card.tags and self.has(card.name):
                return []
            return real_tokens(self, card, n, tapped, hasty)
        SA.SagaGame.tokens = tokens

    muts = [
        ("protection_cards ()", {"RV1"}, {"protection_cards": ()}, None),
        ("weaver_colour_legacy True", {"RV2"},
         {"weaver_colour_legacy": True}, None),
        ("put_land forces an untapped entry", {"RV3"}, None, forced_untapped),
        ("fenrir_vs_bodies False", {"RV4"}, {"fenrir_vs_bodies": False},
         None),
        ("Kujata I blind again", {"RV5"}, None,
         lambda: SA.CHAPTERS["Summon: Kujata"].__setitem__(1, SA._blind)),
        ("cant_block_bodies does nothing", {"RV6"}, None,
         lambda: setattr(OPP, "cant_block_bodies", lambda g, k: 0)),
        ("the draw regex without five to seven", {"RV7"}, None,
         lambda: setattr(SA, "_DRAW_RE", re.compile(
             r"\bdraws? (a|one|two|three|four|that many) cards?\b"))),
        ("Bahamut IV leaves tokens out again", {"RV8"}, None,
         lambda: SA.CHAPTERS["Summon: Bahamut"].__setitem__(
             4, _bahamut_4_old)),
        ("boseiju_top always", {"RV9"}, {"boseiju_top": "always"}, None),
        ("the flipped back face only creature-enters", {"RV10"}, None,
         old_flip),
        ("response_cost pays the printed cost", {"RV11"}, None,
         lambda: setattr(SA.SagaGame, "response_cost",
                         lambda self, card: dict(card.cost))),
        ("proliferate takes every Saga", {"RV12"}, None,
         lambda: setattr(SA.SagaGame, "proliferate_takes",
                         lambda self, saga: True)),
        ("discard_rule legacy", {"RV13"}, {"discard_rule": "legacy"}, None),
        ("landfall by board difference", {"RV14"}, None, old_landfalls),
        ("cant_block answers False", {"RV16"}, None,
         lambda: setattr(SA.SagaGame, "cant_block", lambda self, p: False)),
        ("reach_granted answers False", {"RV17"}, None,
         lambda: setattr(SA.SagaGame, "reach_granted",
                         lambda self, p: False)),
        ("remnant_on is always False", {"RV18"}, None,
         lambda: setattr(SA.SagaGame, "remnant_on", lambda self: False)),
        ("no token copy of a legend already out", {"RV19"}, None,
         old_legend),
        ("win_beats_reserve False", {"RV21"}, {"win_beats_reserve": False},
         None),
        ("exiled_lands_first False", {"RV22"},
         {"exiled_lands_first": False}, None),
    ]
    bad = 0
    for label, want, cfg, patch in muts:
        CFG.clear()
        if cfg:
            CFG.update(cfg)
        if patch:
            patch()
        try:
            got = run_cases()
        finally:
            SA.SagaGame.put_land = real_put
            SA.CHAPTERS["Summon: Kujata"][1] = real_kuj1
            OPP.cant_block_bodies = real_cant
            SA._DRAW_RE = real_re
            SA.CHAPTERS["Summon: Bahamut"][4] = real_bah
            SA.SagaGame.response_cost = real_rc
            SA.SagaGame.cant_block = real_cb
            SA.SagaGame.reach_granted = real_rg
            SA.SagaGame.remnant_on = real_ro
            SA.SagaGame.flip = real_flip
            SA.SagaGame.proliferate_takes = real_takes
            SA.SagaGame.landfalls = real_landfalls
            SA.SagaGame.tokens = real_tokens
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""The Karlov review's fixes in `edhmc/karlov.py` (§0z323), each on a game
state built by hand.

    python -m tests.test_karlov_review
    python -m tests.test_karlov_review --mutate   # 14 mutations, exact sets

CASES:
  KR1  Karlov's +1/+1 counters are toughness too: ten counters, a 12/12 (the
       engine read a 12/2)
  KR2  a Sorin, Vengeful Bloodlord cast in main phase 1 activates that turn
  KR3  his +2 is a lifelink lifegain event on your turn: 1 damage, 1 life
  KR4  Exemplar of Light draws once each TURN: a gain on yours and one on an
       opponent's are two draws (it was one a round)
  KR5  Karlov's exile pays with counters Archangel of Thune put on him
  KR6  Felidar Sovereign reads the life as the upkeep begins: 39 that Ajani's
       Mantra makes 40 does not win; 40 that Phyrexian Arena makes 39 does
  KR7  Syr Konrad's damage gains life under Sorin, Vengeful Bloodlord on your
       turn, and not on the pod's
  KR8  a creature card discarded in the cleanup step triggers Syr Konrad
  KR9  Syr Konrad's mill keeps Karlov's {W}{B} when six counters are on him
  KR10 an Aetherflux Reservoir shot that kills the last opponent records
       win_route 4 and the turn
  KR11 Exquisite Blood + Sanguine Bond is declared before the damage: a win,
       route 2, with opponents at 200 life (it recursed)
  KR12 Well of Lost Dreams' "may" draw asks the decking guard
  KR14 Aetherflux with Exquisite Blood fires shot after shot, not nested
  KR13 an instant cast on the pod's turn fires "whenever you cast a spell":
       Aetherflux Reservoir gains 1 (`response_cast`)

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  toughness_of leaves out Karlov's counters (patched)   -> KR1
  walker_after_main False           -> KR2
  Sorin's step gains no life (patched)                  -> KR3
  Exemplar's flag reset on your turn only (patched)     -> KR4
  exile_all_counters False          -> KR5
  Felidar checked at the upkeep's end (patched)         -> KR6
  konrad_lifelink False             -> KR7
  the cleanup without Konrad (patched)                  -> KR8
  konrad_keeps_exile False          -> KR9
  aetherflux keeps the old route check (patched)   -> KR10
  loop_before_damage False          -> KR11
  may_draw_guard False              -> KR12
  response_cast does nothing (patched)                  -> KR13
  reservoir_floor 1, the old rule                       -> KR15
  (KR3, KR4 and KR8's were switches -- sorin_ping_lifelink,
  exemplar_each_turn, konrad_cleanup -- until Stage 3.4's card-text batch,
  §0z335; their stand-ins write the old rule out, the expected sets
  unchanged.)
  (The three patched ones were switches -- karlov_counters_toughness,
  felidar_upkeep_first, response_cast_triggers -- until Stage 3.4 removed
  them, §0z335; each now writes the old rule out, with the same set.)
"""
import sys
import types

import edhmc.engine as EN
import edhmc.karlov as K
import edhmc.opponents as OPP
from edhmc.decks import karlov_v2 as KM
from edhmc.experiment import DEFAULT_CFG

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECK, CMD = KM.build()
POOL = {c.name: c for c in list(DECK) + [v for v in vars(KM).values()
                                         if isinstance(v, EN.Card)]}


def card(name):
    if name in POOL:
        return POOL[name]
    raise KeyError(name)


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def filler(i):
    return EN.Card(name=f"Filler{i}", types=frozenset({"Sorcery"}),
                   cost={"gen": 3})


def game(*names, life=30.0, lands=(), library=30, **cfg):
    g = K.KarlovGame(list(DECK), CMD, dict(DEFAULT_CFG, turns=20,
                                           **{**cfg, **CFG}), 7)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.library = [filler(i) for i in range(library)]
    g.turn = 6
    g.my_turn = True
    g.your_life = life
    for o in g.opponents:
        o.life = 40.0
    for n in list(names) + list(lands):
        c = CMD if n == CMD.name else card(n)
        g.board.append(EN.Permanent(card=c, sick=False))
    return g


def perm(g, name):
    return next(p for p in g.board if p.card.name == name)


def run_cases():
    PASS.clear()
    FAIL.clear()

    g = game(CMD.name)
    g.karlov_counters = 10
    k = perm(g, CMD.name)
    check("KR1 Karlov with ten counters is a 12/12",
          (g.power_of(k), g.toughness_of(k)), (12, 12))

    # KR2: main phase 1 puts Sorin onto the battlefield; does he act?
    g = game(lands=("Plains", "Swamp"), opponents=False)
    real_main = K.main_phase
    state = {"n": 0}

    def main_once(gg):
        state["n"] += 1
        if state["n"] == 1:
            gg.board.append(EN.Permanent(
                card=card("Sorin, Vengeful Bloodlord"), sick=True))
            perm(gg, "Sorin, Vengeful Bloodlord").counters = 4
    K.main_phase = main_once
    try:
        g.turn = 5
        K.take_turn(g)
    finally:
        K.main_phase = real_main
    check("KR2 a Sorin cast in main 1 activates that turn",
          g.m["sorin_pings"] + g.m["sorin_reanimations"], 1)

    g = game("Sorin, Vengeful Bloodlord", life=20.0)
    perm(g, "Sorin, Vengeful Bloodlord").counters = 4
    K.sorin_bloodlord_step(g)
    check("KR3 Sorin's +2 gains 1 life on your turn", g.your_life, 21.0)

    g = game("Exemplar of Light")
    hand = len(g.hand)
    K.gain_life(g, 1)
    g.my_turn = False
    g.pod_upkeep(0)
    K.gain_life(g, 1)
    check("KR4 Exemplar draws on your turn and on an opponent's",
          len(g.hand) - hand, 2)

    g = game(CMD.name, lands=("Plains", "Swamp"))
    perm(g, CMD.name).counters = 6          # Archangel of Thune's
    real = (OPP.answer_target, OPP.remove_threat_piece, OPP.pod_threats_on)
    o = types.SimpleNamespace()
    picks = [(o, OPP.PodBody(2, 2))]
    OPP.answer_target = lambda gg, reach: picks.pop() if picks else None
    OPP.remove_threat_piece = lambda gg, o, body: None
    OPP.pod_threats_on = lambda gg: True
    try:
        n = K.karlov_exile_step(g)
    finally:
        OPP.answer_target, OPP.remove_threat_piece, OPP.pod_threats_on = real
    check("KR5 the exile pays with counters on his permanent",
          (n, perm(g, CMD.name).counters), (1, 0))

    g = game("Felidar Sovereign", "Ajani's Mantra", life=39.0)
    K.upkeep(g)
    a = g.result
    g = game("Felidar Sovereign", "Phyrexian Arena", life=40.0)
    K.upkeep(g)
    check("KR6 Felidar: 39 + Mantra does not win; 40 - Arena does",
          (a, g.result), (None, "win"))

    g = game("Syr Konrad, the Grim", "Sorin, Vengeful Bloodlord", life=20.0)
    K.konrad_damage(g)
    mine = g.your_life
    g.my_turn = False
    K.konrad_damage(g)
    check("KR7 Konrad gains 3 under Sorin on your turn, none on the pod's",
          (mine, g.your_life), (23.0, 23.0))

    g = game("Syr Konrad, the Grim", "Reliquary Tower")
    g.board.pop()                           # no Tower: a maximum hand size
    g.hand = [card(n) for n in (
        "Blood Artist", "Soul Warden", "Soul's Attendant", "Auriok Champion",
        "Suture Priest", "Mother of Runes", "Serra Ascendant",
        "Cliffhaven Vampire", "Drana's Emissary")]   # nine creatures: two go
    K.karlov_cleanup(g)
    check("KR8 creature cards discarded in cleanup trigger Konrad",
          g.m["konrad_card_triggers"] > 0, True)

    g = game("Syr Konrad, the Grim", CMD.name,
             lands=("Plains", "Swamp", "Swamp", "Swamp"))
    g.karlov_counters = 6
    real_on = OPP.pod_threats_on
    OPP.pod_threats_on = lambda gg: True
    try:
        K.konrad_mill(g)
    finally:
        OPP.pod_threats_on = real_on
    check("KR9 Konrad's mill keeps {W}{B} for the exile",
          g.m["konrad_mills"], 1)

    g = game("Aetherflux Reservoir", life=60.0)
    for o in g.opponents[1:]:
        o.life = 0.0
        o.alive = False
    g.opponents[0].life = 10.0
    K.aetherflux_fire(g)
    check("KR10 the Aetherflux kill records route 4 and the turn",
          (g.result, g.m["win_route"], g.m["turn_won"]), ("win", 4, 6))

    g = game("Exquisite Blood", "Sanguine Bond")
    for o in g.opponents:
        o.life = 200.0
    try:
        K.gain_life(g, 1)
        got = (g.result, g.m["win_route"])
    except RecursionError:
        got = "RecursionError"
    check("KR11 Blood + Bond: a win, route 2, before the damage",
          got, ("win", 2))

    g = game("Well of Lost Dreams", lands=("Plains", "Swamp"), library=5)
    hand = len(g.hand)
    g.commander_cast = True           # or its {W}{B} is kept for him, §0z400
    K.gain_life(g, 2)
    check("KR12 Well of Lost Dreams does not draw past the reserve",
          len(g.hand) - hand, 0)

    g = game("Aetherflux Reservoir", life=20.0)
    g.my_turn = False
    g.pod_spells = 0
    g.response_cast(card("Swords to Plowshares"))
    check("KR13 a pod-turn instant fires Aetherflux: +1 life",
          g.your_life, 21.0)

    g = game("Aetherflux Reservoir", "Exquisite Blood", life=60.0)
    for o in g.opponents[1:]:
        o.life = 0.0
        o.alive = False
    g.opponents[0].life = 40000.0
    try:
        K.aetherflux_fire(g)
        got = (g.result, g.m["win_route"], g.m["exquisite_gains"])
    except RecursionError:
        got = "RecursionError"
    check("KR14 Aetherflux + Exquisite Blood: 800 shots, one after another, "
          "the last a win before its gain (§0z391)", got, ("win", 4, 799))

    def shots(life, foes, *board):
        g = game("Aetherflux Reservoir", *board, life=life)
        for i, o in enumerate(g.opponents):
            o.life = foes[i] if i < len(foes) else 0.0
            o.alive = i < len(foes)
        K.aetherflux_fire(g)
        return g.m["reservoir_shots"]
    check("KR15 Aetherflux waits for a shot that wins or leaves 20 life "
          "(§0z410): held at 69 with two alive, and at 51 with one on 90; "
          "fired at 70, at 51 for the win, and at 51 when Exquisite Blood pays",
          (shots(69.0, [90.0, 90.0]), shots(51.0, [90.0]),
           shots(70.0, [90.0, 90.0]), shots(51.0, [50.0]),
           shots(51.0, [90.0], "Exquisite Blood")), (0, 0, 1, 1, 2))
    return set(FAIL)


def main():
    if not MUTATE:
        return 1 if run_cases() else 0
    real_fire = K.aetherflux_fire

    def old_fire(g):
        if g.has("Aetherflux Reservoir") and g.your_life >= 51 \
                and g.result is None:
            g.your_life -= 50
            g.m["damage"] += OPP.damage_single(g, 50)
            if g.result is None and len(OPP.living(g)) == 0:
                g.m["win_route"] = 4
    real_tough = K.KarlovGame.toughness_of
    real_upkeep = K.upkeep
    real_response = K.KarlovGame.response_cast

    def old_tough(self, perm):
        extra = self.karlov_counters if perm.card is self.commander else 0
        return real_tough(self, perm) - extra

    def old_felidar(g):
        has = g.has
        g.has = lambda name: name != "Felidar Sovereign" and has(name)
        try:
            real_upkeep(g)
        finally:
            del g.has
        if (g.has("Felidar Sovereign") and g.your_life >= 40
                and g.result is None):
            K.felidar_win(g)

    real_sorin = K.sorin_bloodlord_step
    real_pod_upkeep = K.KarlovGame.pod_upkeep
    real_cleanup = K.karlov_cleanup

    def sorin_no_life(g):
        gain = K.gain_life
        K.gain_life = lambda g, n, *a, **kw: None
        try:
            real_sorin(g)
        finally:
            K.gain_life = gain

    def exemplar_round(self, i):
        drew = self.exemplar_drew_this_turn
        real_pod_upkeep(self, i)
        self.exemplar_drew_this_turn = drew

    muts = [
        ("toughness_of leaves out Karlov's counters", {"KR1"}, None,
         lambda: setattr(K.KarlovGame, "toughness_of", old_tough)),
        ("walker_after_main False", {"KR2"}, {"walker_after_main": False},
         None),
        ("Sorin's step gains no life", {"KR3"}, None,
         lambda: setattr(K, "sorin_bloodlord_step", sorin_no_life)),
        ("Exemplar's flag reset on your turn only", {"KR4"}, None,
         lambda: setattr(K.KarlovGame, "pod_upkeep", exemplar_round)),
        ("exile_all_counters False", {"KR5"}, {"exile_all_counters": False},
         None),
        ("Felidar checked at the upkeep's end", {"KR6"}, None,
         lambda: setattr(K, "upkeep", old_felidar)),
        ("konrad_lifelink False", {"KR7"}, {"konrad_lifelink": False}, None),
        ("the cleanup without Konrad", {"KR8"}, None,
         lambda: setattr(K, "karlov_cleanup", K.cleanup_step)),
        ("konrad_keeps_exile False", {"KR9"}, {"konrad_keeps_exile": False},
         None),
        # The stand-in is the whole old rule, "at 51", so KR15 fails too.
        ("aetherflux's old route check, each shot nested",
         {"KR10", "KR14", "KR15"}, None,
         lambda: setattr(K, "aetherflux_fire", old_fire)),
        ("loop_before_damage False", {"KR11"}, {"loop_before_damage": False},
         None),
        ("may_draw_guard False", {"KR12"}, {"may_draw_guard": False}, None),
        ("reservoir_floor 1, the old rule", {"KR15"}, {"reservoir_floor": 1},
         None),
        ("response_cast does nothing", {"KR13"}, None,
         lambda: setattr(K.KarlovGame, "response_cast",
                         lambda self, card: None)),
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
            K.aetherflux_fire = real_fire
            K.KarlovGame.toughness_of = real_tough
            K.upkeep = real_upkeep
            K.KarlovGame.response_cast = real_response
            K.sorin_bloodlord_step = real_sorin
            K.KarlovGame.pod_upkeep = real_pod_upkeep
            K.karlov_cleanup = real_cleanup
            CFG.clear()
        ok = got == want
        bad += not ok
        print(f"\n{'OK ' if ok else 'BAD'}  {label}: failed {sorted(got)}, "
              f"expected {sorted(want)}\n")
    print(f"{len(muts) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

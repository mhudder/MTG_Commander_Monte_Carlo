#!/usr/bin/env python3
"""§0z340: the turn read against the Comprehensive Rules, and what was wrong.

    python -m tests.test_rules_review
    python -m tests.test_rules_review --mutate   # 13 mutations, exact sets

CASES
  A  103.5c: your FIRST mulligan costs no card
  B  ...the second costs one (NEIGHBOUR: the London rule is still there)
  C  one roll says what the pod's answer does: destroy, die, exile, bounce,
     tuck, in the census's shares; indestructible survives only "destroy"
  D  700.4: a creature the pod EXILES fires no Blood Artist and reaches no
     graveyard; NEIGHBOUR: a destroyed one does both
  E  bounced to the hand, tucked into the library; a bounced token is gone;
     a bounced commander is in the command zone at +2, not in the hand
  F  a wrath that exiles kills none of the pod's bodies either
  G  a token can be aimed at; a hexproof one cannot, and nobody spends a
     card on a Treasure
  H  the artifact sweeper takes the Treasures kept as a count
  I  the turn's end: monarch, the end step, the held answers, the cleanup,
     then the pod (513 before 514)
  J  704.5a: 0 life on your own turn has lost, and a later gain does not
     undo it (`loss_route` 4)
  K  one event is checked once: a loss and a gain inside `one_event` net,
     and a net loss still loses at its end
  L  in the pod's round the round asks, not the write (`loss_route` 1)
  M  a turn stops at the loss, though rendmaw's gates name no phase
  N  double strike with trample still owes the blocker its lethal damage
     (702.19b): 3 power into 8 toughness is 0 through, 6 power is 4
  O  the pilot does not tap Ancient Tomb for its last life, and a painland
     then offers only {C}
  P  ...nor cast "you lose 3 life" at 3 life; at 4 it may
  Q  702.20b: trostani's vigilant attacker stays untapped, its neighbour taps
  R  119.4: 2 life pays 2 (and has lost); it cannot pay 3, nor half a life
     pay 1, and the refusal raises; 0 can always be paid (119.4b)
  S  ...for the pilot who does not guard its life too: a horizon land ("Pay 1
     life") offers nothing at half a life, one mana at 1, and nothing beside
     a Tomb that may be tapped first; NEIGHBOUR: the Tomb's damage is no
     payment, so it still taps at 1
  T  Havengul Mystery ("Pay 1 life"), in both of tivit's pools: refused at
     half a life by the rule, at 1 by the pilot
  U  Toxic Deluge under the naive cap (`deluge_life_cap` False): X is never
     more than the life there is

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  no free mulligan                              -> A, B
  every other answer is a death (the old rule)  -> C, D, E, F
  the pod cannot aim at a token (the old rule)  -> G
  the sweeper leaves the counted tokens         -> H
  the old turn (no end-step windows, no stop)   -> I, M
  0 life is never checked                       -> J, K, L, M, R
  one event is not one event                    -> K
  the write asks in the pod's round too         -> L
  the naive pilot (`life_guard` off)            -> O, P, T
  119.4 is not asked                            -> R, T
  the horizon lands never refuse                -> S
  blockers absorb nothing                       -> N
  every attacker taps                           -> Q
"""
import random
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.rendmaw as RM_
import edhmc.tivit as TI
import edhmc.trostani as TR_
from edhmc.decks import _removal
from edhmc.experiment import DEFAULT_CFG
from edhmc.registry import DECKS
from tests import test_oracle_remainder as B

# These cases set the pod's board by hand: a pod with no deck (§0z348).
DEFAULT_CFG = dict(DEFAULT_CFG, pod_real_decks=False)

LAB = "Havengul Laboratory // Havengul Mystery"

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA = {}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def game(deck="rendmaw", cls=RM_.Game, **cfg):
    lst, cmd = DECKS[deck].build()
    g = cls(list(lst), cmd, dict(DEFAULT_CFG, watch=frozenset(),
                                 **dict(EXTRA, **cfg)),
            random.Random(1), seed_for_pod=1)
    g.board = EN.Board()
    g.hand, g.graveyard = [], []
    g.turn = 6
    return g


def body(name, p=2, t=2, types=("Creature",), token=False, **kw):
    c = EN.Card(name=name, types=frozenset(types), power=p, toughness=t, **kw)
    return EN.Permanent(card=c, base_p=p, base_t=t, sick=False,
                        is_token=token)


def roll_for(kind, fate):
    """The middle of `fate`'s stretch of the pre-rolled line."""
    share = {"spot": _removal.DESTROY_SHARE_SPOT,
             "wipe": _removal.DESTROY_SHARE_WIPE}[kind]
    if fate == "destroy":
        return share / 2
    fates = _removal.OTHER_FATES[kind]
    before = 0
    for f, n in fates.items():
        if f == fate:
            return share + (1 - share) * (before + n / 2) / sum(fates.values())
        before += n
    raise KeyError(fate)


def mulligan(hands):
    """`london_mulligan` on scripted hands ("L" a land, "S" a spell)."""
    land = EN.Card(name="Plains", types=frozenset({"Land"}), is_land=True)
    spell = EN.Card(name="Spell", types=frozenset({"Sorcery"}),
                    cost={"gen": 2})
    pick = {"L": land, "S": spell}
    todo = [[pick[x] for x in h] for h in hands]
    g = SimpleNamespace(hand=[], library=[])

    def deal(library):
        library[:] = [spell] * 50 + todo.pop(0)
    g.rng = SimpleNamespace(shuffle=deal)
    deal(g.library)
    EN.london_mulligan(g)
    return len(g.hand)


def run_cases():
    PASS.clear()
    FAIL.clear()

    check("A the first mulligan is free",
          mulligan(["SSSSSSS", "LLLSSSS"]), 7)
    check("B the second costs one card",
          mulligan(["SSSSSSS", "SSSSSSS", "LLLSSSS"]), 6)

    g = game()
    got = {}
    for fate in ("destroy", "dies", "exile", "hand", "library"):
        r = roll_for("spot", fate)
        hardy = body("Hardy", indestructible=True)
        g.board.append(hardy)
        OPP.destroy(g, hardy, r, kind="spot")
        got[fate] = (OPP.pod_answer_fate(g, "spot", r), hardy in g.board)
        if hardy in g.board:
            g.board.remove(hardy)
    check("C one roll, five fates; only `destroy` is survived", got,
          {f: (f, f == "destroy")
           for f in ("destroy", "dies", "exile", "hand", "library")})

    got = {}
    for fate in ("exile", "destroy"):
        g = game()
        g.board.append(body("Blood Artist", 0, 1))
        bear = body("Bear")
        g.board.append(bear)
        life = sum(o.life for o in g.opponents)
        OPP.destroy(g, bear, roll_for("spot", fate), kind="spot")
        got[fate] = (bear in g.board, bear.card in g.graveyard,
                     life > sum(o.life for o in g.opponents))
    check("D exiled: no graveyard, no drain; destroyed: both", got,
          {"exile": (False, False, False), "destroy": (False, True, True)})

    g = game()
    a, b, t = body("A"), body("B"), body("T", token=True)
    cmd = EN.Permanent(card=g.commander, sick=False)
    g.commander_cast, g.commander_tax = True, 0
    n = len(g.library)
    for p, fate in ((a, "hand"), (b, "library"), (t, "hand"), (cmd, "hand")):
        g.board.append(p)
        OPP.destroy(g, p, roll_for("spot", fate), kind="spot")
    check("E hand, library, a token gone, the commander at +2",
          ([c.name for c in g.hand], len(g.library) - n, len(g.graveyard),
           len(g.board), g.commander_cast, g.commander_tax),
          (["A"], 1, 0, 0, False, 2))

    got = {}
    for fate in ("exile", "destroy"):
        g = game(pod_bodies=True, pod_responses=False)
        for o in g.opponents:
            o.creatures = 3.0
        opp = g.opponents[0]
        opp.p["wipe"] = 9.0
        opp.mana_left = opp.mana = 99.0
        rolls = [0.0] * OPP.N_SLOTS
        rolls[7] = roll_for("wipe", fate)
        OPP.board_wipe(g, opp, rolls)
        got[fate] = (g.m["pod_bodies_exiled"] > 0, g.m["pod_bodies_killed"] > 0)
    check("F an exiling wrath kills nobody's creatures", got,
          {"exile": (True, False), "destroy": (False, True)})

    g = game()
    big = body("Beast token", 8, 8, token=True)
    kraken = body("Kraken token", 8, 8, token=True, hexproof=True)
    treasure = body("Treasure", 0, 0, types=("Artifact",), token=True)
    for p in (big, kraken, treasure):
        g.board.append(p)
    check("G a token is a target; not a hexproof one, not a Treasure",
          [p.card.name for p in OPP._spot_targets(g)], ["Beast token"])

    g = game(pod_responses=False)
    g.board.append(body("Relic", 0, 0, types=("Artifact",)))
    g.treasures = 5
    opp = g.opponents[0]
    opp.bracket, opp.p["ae"] = 4, 9.0
    opp.mana_left = opp.mana = 99.0
    rolls = [0.0] * OPP.N_SLOTS
    rolls[3] = -1.0                         # aimed at you
    OPP.ae_removal(g, opp, g.opponents[1:], rolls)
    check("H the sweeper takes the Relic and the counted Treasures",
          (len(g.board), g.treasures, g.m["ae_tokens_swept"]), (0, 0, 5))

    log = []
    g = game()
    for ph in ("upkeep", "draw", "main1", "combat", "main2"):
        setattr(g, "turn_" + ph, lambda: None)
    g.turn_end = lambda: log.append("end step")
    g.turn_cleanup = lambda: log.append("cleanup")
    real = OPP.monarch_end_step, OPP.held_answer_window, OPP.pod_phase
    try:
        OPP.monarch_end_step = lambda g: log.append("monarch")
        OPP.held_answer_window = lambda g, when, pieces=(): log.append(when)
        OPP.pod_phase = lambda g, before_act=None: log.append("pod")
        g.take_turn()
    finally:
        OPP.monarch_end_step, OPP.held_answer_window, OPP.pod_phase = real
    check("I monarch, end step, held answers, cleanup, pod", log,
          ["monarch", "end step", "end", "cleanup", "pod"])

    g = game()
    g.your_life = 2.0
    g.your_life -= 2
    g.your_life += 10
    check("J 0 life has lost; the gain after it does nothing",
          (g.result, g.m["loss_route"]), ("loss", 4))

    out = []
    for gain in (5, 1):
        g = game()
        g.your_life = 2.0
        with OPP.one_event(g):
            g.your_life -= 3
            g.your_life += gain
        out.append(g.result)
    check("K one event nets, and is still checked at its end", out,
          [None, "loss"])

    g = game()
    g.in_pod_phase = True
    g.your_life = -1.0
    before = g.result
    over = OPP.game_over(g)
    check("L the pod's round asks between its steps",
          (before, over, g.result, g.m["loss_route"]),
          (None, True, "loss", 1))

    ran = []
    g = game(opponents=False)

    def suicide():
        ran.append("main1")
        g.your_life = 0.0
    g.turn_main1 = suicide
    g.turn_combat = lambda: ran.append("combat")
    g.turn_main2 = lambda: ran.append("main2")
    g.play_your_turn()
    check("M the turn stops at the loss", ran, ["main1"])

    got = []
    real = OPP.attack_facts, OPP.plan_blocks
    try:
        for power in (3, 6):
            g = game()
            p = body("Striker", power, 5)
            wall = SimpleNamespace(tough=8, power=0, fs=False)
            OPP.attack_facts = lambda g, p, k, d: SimpleNamespace(
                k=k, power=g.power_of(p), tough=5, ds=True, fs=True,
                hardy=False, trample=True, dt=False)
            OPP.plan_blocks = lambda *a, **k: {0: [wall]}
            got.append(OPP._trade_through(g, [p], g.opponents[0], None, None))
    finally:
        OPP.attack_facts, OPP.plan_blocks = real
    check("N 3 power twice into 8 toughness: 0; 6 twice: 4", got, [0.0, 4.0])

    def pool(life, name, mana):
        g = game()
        g.board.append(EN.Permanent(card=EN.Card(
            name=name, types=frozenset({"Land"}), is_land=True,
            produces=frozenset(mana)), sick=False))
        g.your_life = float(life)
        return [sorted(u) for u in EN.available_mana(g)]
    check("O no last life for mana",
          (len(pool(2, "Ancient Tomb", "C")), len(pool(3, "Ancient Tomb", "C")),
           pool(1, "Caves of Koilos", "WBC"), pool(2, "Caves of Koilos", "WBC")),
          (0, 2, [["C"]], [["B", "C", "W"]]))

    un = EN.Card(name="Anguished Unmaking", types=frozenset({"Instant"}),
                 cost={"gen": 1, "W": 1, "B": 1})
    got = []
    for life in (3, 4):
        g = game()
        g.your_life = float(life)
        got.append(OPP.spell_kills_you(g, un))
    check("P no last life for a spell", got, [True, False])

    lst, tcmd = DECKS["trostani"].build()
    g = TR_.TrostaniGame(list(lst), tcmd, dict(DEFAULT_CFG, watch=frozenset()),
                         1)
    g.board = EN.Board()
    vig, plain = body("Knight", vigilance=True, token=True), body("Bear")
    for p in (vig, plain):
        g.board.append(p)
    g.declare_attackers([vig, plain])
    check("Q vigilance does not tap", (vig.tapped, plain.tapped),
          (False, True))

    got = []
    for life, n in ((2.0, 2), (2.0, 3), (0.5, 1), (0.5, 0)):
        g = game()
        g.your_life = life
        try:
            EN.pay_life(g, n)
            got.append((g.your_life, g.result))
        except EN.IllegalPayment:
            got.append(("refused", g.your_life))
    check("R 119.4: pay only what you have", got,
          [(0.0, "loss"), ("refused", 2.0), ("refused", 0.5), (0.5, None)])

    def naive(life, *names):
        g = game(life_guard=False)
        for n in names:
            g.board.append(EN.Permanent(card=EN.Card(
                name=n, types=frozenset({"Land"}), is_land=True,
                produces=frozenset("C" if n == "Ancient Tomb" else "WB")),
                sick=False))
        g.your_life = float(life)
        return len(EN.available_mana(g))
    check("S 119.4 binds the naive pilot's mana",
          (naive(.5, "Silent Clearing"), naive(1, "Silent Clearing"),
           naive(1, "Ancient Tomb"), naive(2, "Silent Clearing", "Ancient Tomb"),
           naive(3, "Silent Clearing", "Ancient Tomb")), (0, 1, 2, 2, 3))

    got = []
    for shared in (True, False):
        for life, guard in ((.5, False), (1, False), (1, True), (2, True)):
            lab = B.card("tivit", LAB)
            g = B.fresh("tivit", board=[lab], tivit_shared_mana=shared,
                        life_guard=guard)
            for k in g.tokens:
                g.tokens[k] = 0
            g.havengul_mystery = next(p for p in g.board
                                      if p.card.name == LAB)
            g.havengul_mystery.tapped = False
            g.havengul_creature = None
            g.your_life = float(life)
            got.append(TI.pay(g, {"B": 1}))
    check("T Havengul Mystery's 1 life", got, [False, True, False, True] * 2)

    real = OPP.deluge_pod_x
    try:
        OPP.deluge_pod_x = lambda g: 4
        got = []
        for life in (2.5, 9.0):
            g = game(deluge_life_cap=False)
            g.your_life = life
            got.append(OPP.deluge_paid(g))
    finally:
        OPP.deluge_pod_x = real
    check("U Deluge's X is life you have", got, [2, 4])
    return set(FAIL)


def old_turn(self, extra=False):
    """`play_your_turn` before §0z340."""
    gates = self.TURN_GATES
    self.turn_begin(extra)
    for phase in self.TURN_PHASES:
        if getattr(self, "turn_" + phase)() is True:
            return True
        if phase in gates and self.result is not None:
            return True
    self.after_float()
    self.turn_cleanup()
    self.after_cleanup()
    return False


def main() -> int:
    global EXTRA
    if not MUTATE:
        print("§0z340: the turn against the Comprehensive Rules\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_life = EN.BaseGame.your_life

    def eager(self, n):
        self._life = n
        if n <= 0 and not self.life_hold:
            OPP.life_check(self)

    muts = {
        "no free mulligan": ({"A", "B"}, OPP, "FREE_MULLIGANS", 0),
        "every other answer is a death": (
            {"C", "D", "E", "F"}, OPP, "pod_answer_fate",
            lambda g, kind, roll: ("destroy" if roll < OPP.destroy_share_for(
                g, kind) else "dies")),
        "the pod cannot aim at a token": (
            {"G"}, OPP, "worth_a_card", lambda g, p: not p.is_token),
        "the sweeper leaves the counted tokens": (
            {"H"}, OPP, "sweep_counted_tokens", lambda g, to_graveyard: 0),
        "the old turn": ({"I", "M"}, EN.BaseGame, "play_your_turn", old_turn),
        "0 life is never checked": (
            {"J", "K", "L", "M", "R"}, OPP, "life_check", lambda g: None),
        "one event is not one event": (
            {"K"}, OPP, "one_event", lambda g: nullcontext()),
        "the write asks in the pod's round too": (
            {"L"}, EN.BaseGame, "your_life",
            property(real_life.fget, eager)),
        "the naive pilot": (
            {"O", "P", "T"}, EN, "life_guard", lambda g: False),
        "119.4 is not asked": (
            {"R", "T"}, EN, "can_pay_life", lambda g, n: True),
        "the horizon lands never refuse": (
            {"S"}, EN, "legal_pain", lambda name, src, budget: (src, budget)),
        "blockers absorb nothing": ({"N"}, OPP, "_absorb", lambda a, b: 0),
        "every attacker taps": (
            {"Q"}, OPP, "taps_to_attack", lambda g, p: True),
    }
    bad = 0
    for label, (want, owner, name, new) in muts.items():
        print(f"-- {label}")
        real = getattr(owner, name)
        setattr(owner, name, new)
        try:
            broke = run_cases()
        finally:
            setattr(owner, name, real)
        ok = broke == want
        bad += not ok
        print(f"   broke {sorted(broke)}  expected {sorted(want)}  "
              f"{'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed  "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

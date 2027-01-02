#!/usr/bin/env python3
"""§0z215: shilgengar's cards and steps by their text -- §0z208 items 1-3
and §0z184 finding 7's timing pair.

    python -m tests.test_shilgengar_text
    python -m tests.test_shilgengar_text --mutate   # 6 mutations, exact sets

Each fix is behind its own switch, and each switch False is the old rule:

  requiem_subtypes   Requiem Angel's "non-Spirit" read from the subtype
                     (Bloodghast and Kokusho are Spirits), not the name
  landfall_each      every land that enters is a landfall: Emeria Shepherd
                     once per land (a cracked fetch is two), and Wayfarer's
                     Bauble's basic fires it
  lifelink_snapshot  (no switch since Stage 3.4) combat lifelink at the power each attacker dealt, read
                     before the first gain's counters
  (no switch)        Black Market Connections at the first main phase,
                     after the draw, not in the upkeep (`bmc_main1` until
                     §0z402)
  main2_order        Pearl Collector's second-main trigger BEFORE the
                     sorcery-speed activations (inert on this list: Pearl
                     Collector is not in it)

CASES
  A  Requiem Angel, Bloodghast dies: no Spirit
  B  Requiem Angel, Viscera Seer dies: one Spirit
  C  Requiem Angel, Kokusho dies: no Spirit
  D  Emeria Shepherd, a Marsh Flats played and cracked: two landfalls, so
     both nonland permanents in the graveyard come back
  E  Emeria Shepherd, Wayfarer's Bauble cracked: its basic is a landfall,
     the graveyard's permanent comes back
  F  Archangel of Thune (3) and Speaker of the Heavens (1) lifelink: 4 life
     gained, the powers they dealt
  G  Black Market Connections: no card in the upkeep, one at the first main
     phase, 2 life
  H  the turn's order: the draw, then Connections, then the land step; and
     combat, then Pearl's trigger, then the activations

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  requiem_subtypes=False                         -> A, C
  landfall_each=False                            -> D, E
  lifelink read after each earlier gain          -> F
  (was "lifelink_snapshot=False", the switch, until Stage 3.4, §0z335;
  510.2 itself is mutated now, with the same set)
  Connections resolves in the upkeep             -> G
  main2_order=False                              -> H
  Emeria once per land STEP, not per land        -> D

UNMUTATED (§0z15): B is the non-Spirit that still makes one. H's upkeep is
a stub, so the mutation that moves Connections there is G's alone.
"""
import sys

import edhmc.engine as EN
import edhmc.opponents as OPP
import edhmc.shilgengar as SH
import edhmc.staples as SC
from edhmc.engine import Permanent
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from edhmc.shilgengar import ShilgengarGame
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA_CFG = {}
DECK, CMD = build_pending("shilgengar")


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def fresh(**cfg):
    g = ShilgengarGame(list(DECK), CMD,
                       dict(DEFAULT_CFG, turns=20, watch=frozenset(),
                            **{**EXTRA_CFG, **cfg}), 1234)
    g.opening_hand()
    g.board = EN.Board()
    return g


def take(g, name):
    for zone in (g.library, g.hand, g.graveyard):
        for c in zone:
            if c.name == name:
                EN.remove_card(zone, c)
                return c
    return P.known("shilgengar")[name]         # cut, its text still pinned


def put(g, *names, sick=False):
    out = []
    for n in names:
        p = Permanent(card=take(g, n), sick=sick)
        g.board.append(p)
        out.append(p)
    return out


def spirits(g):
    return sum(1 for p in g.board if p.card.name == "Spirit token")


def yard_permanents(g):
    return sorted(c.name for c in g.graveyard
                  if c.is_permanent and not c.is_land)


def run_cases():
    PASS.clear()
    FAIL.clear()

    for label, victim, want in (("A", "Bloodghast", 0),
                                ("B", "Viscera Seer", 1),
                                ("C", "Kokusho, the Evening Star", 0)):
        g = fresh()
        put(g, "Requiem Angel")
        v, = put(g, victim)
        OPP.destroy(g, v, destroys=True)
        check(f"{label} Requiem Angel, {victim} dies: {want} Spirit",
              spirits(g), want)

    g = fresh()
    put(g, "Emeria Shepherd")
    g.hand[:] = [take(g, "Marsh Flats")]
    g.graveyard[:] = [take(g, "Viscera Seer"), take(g, "Wayfarer's Bauble")]
    g.land_step()
    check("D a cracked fetch is two landfalls: both permanents back",
          yard_permanents(g), [])

    g = fresh()
    put(g, "Emeria Shepherd", "Wayfarer's Bauble", "Swamp", "Swamp")
    g.hand[:] = []
    g.graveyard[:] = [take(g, "Viscera Seer")]
    g.activations()
    # The Seer is back; the Bauble it cost is in the graveyard (§0z389).
    check("E Wayfarer's Bauble's basic is a landfall",
          yard_permanents(g), ["Wayfarer's Bauble"])

    g = fresh()
    attackers = put(g, "Archangel of Thune", "Speaker of the Heavens")
    gained = g.m["life_gained"]
    # Lifelink reads the damage each attacker DEALT, recorded as combat
    # deals it (`opponents.record_dealt`, §0z309): the combat's own step.
    OPP.record_dealt(g, attackers)
    g.combat_lifelink(attackers)
    check("F lifelink at the powers dealt: 3 + 1",
          g.m["life_gained"] - gained, 4)

    # G pins the TIMING; the modes are tests/test_fix6.py's B1-B3. No life
    # is over this floor, so one mode is taken, the card.
    g = fresh(bmc_floor=99, bmc_forced="draw")
    put(g, "Black Market Connections")
    hand, life = len(g.hand), g.your_life
    g.upkeep()
    up = len(g.hand) - hand
    SC.black_market(g)
    check("G Connections at the first main phase, not the upkeep",
          (up, len(g.hand) - hand, life - g.your_life), (0, 1, 2))

    g = fresh()
    log = []
    for name in ("upkeep", "land_step", "main_phase", "walker_step",
                 "combat", "activations", "speaker_step", "pearl_sink",
                 "avacyn_feed", "end_step"):
        setattr(g, name, (lambda n: lambda *a, **k: log.append(n))(name))
    g.draw = lambda *a, **k: log.append("draw")
    real_pearl, real_late = SH.pearl_collector_trigger, SH.late_land_drop
    SH.pearl_collector_trigger = lambda *a, **k: log.append("pearl")
    SH.late_land_drop = lambda *a, **k: False
    real_bmc, SC.black_market = SC.black_market, \
        lambda g: log.append("black_market")
    try:
        SH.take_turn(g)
    finally:
        SH.pearl_collector_trigger, SH.late_land_drop = real_pearl, real_late
        SC.black_market = real_bmc
    order = [n for n in log if n in ("draw", "black_market",
                                     "land_step", "combat", "pearl",
                                     "activations")]
    check("H the turn's order",
          order, ["draw", "black_market", "land_step", "combat",
                  "pearl", "activations"])
    return set(FAIL)


def _emeria_once(self, lands):
    if not lands:
        return
    self.bloodghast_landfall()
    if self.has("Emeria Shepherd"):
        self.emeria_return("Plains" in EN.land_types(lands[-1].card))


def _lifelink_one_by_one(g, attackers):
    """The old reading: each lifelinker's power read after the gains before
    it (`lifelink_snapshot=False` until Stage 3.4)."""
    for p in attackers:
        if g.lifelink_of(p):
            g.gain_life(g.power_of(p))


REAL_UPKEEP = ShilgengarGame.upkeep


def _early_connections(self):
    """The timing before §0z215: Connections in the upkeep."""
    SC.black_market(self)
    REAL_UPKEEP(self)


def main() -> int:
    global EXTRA_CFG
    if not MUTATE:
        print("§0z215: shilgengar by its text\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    muts = {
        "requiem_subtypes=False": ({"A", "C"}, None,
                                   {"requiem_subtypes": False}),
        "landfall_each=False": ({"D", "E"}, None, {"landfall_each": False}),
        "lifelink read after each earlier gain": ({"F"}, "lifelink", {}),
        "Connections resolves in the upkeep": ({"G"}, "upkeep", {}),
        "main2_order=False": ({"H"}, None, {"main2_order": False}),
        "Emeria once per land step": ({"D"}, _emeria_once, {}),
    }
    bad = 0
    for label, (want, fn, cfg) in muts.items():
        print(f"-- {label}")
        EXTRA_CFG = cfg
        real = ShilgengarGame.landfall
        real_lifelink = OPP.combat_lifelink
        real_upkeep = ShilgengarGame.upkeep
        if fn == "lifelink":
            OPP.combat_lifelink = _lifelink_one_by_one
        elif fn == "upkeep":
            ShilgengarGame.upkeep = _early_connections
        elif fn is not None:
            ShilgengarGame.landfall = fn
        try:
            broke = run_cases()
        finally:
            EXTRA_CFG = {}
            ShilgengarGame.landfall = real
            ShilgengarGame.upkeep = real_upkeep
            OPP.combat_lifelink = real_lifelink
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if ok else 'MISMATCH'}\n")
    print(f"{len(muts) - bad} of {len(muts)} mutations exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

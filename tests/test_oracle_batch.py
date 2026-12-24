#!/usr/bin/env python3
"""Pin §0z116's items 6-13, fixed in §0z118.

    python -m tests.test_oracle_batch
    python -m tests.test_oracle_batch --mutate   # 8 mutations, exact sets

CASES
  A  karlov: Mother of Runes in HAND answers nothing -- her text is a {T}
     ability on the battlefield
  B  lorehold: Sejiri Shelter answers a spot removal on a creature, never a
     wrath
  C  lorehold: Dawn's Truce against a wrath grants indestructible (gift
     promised), it does not blank the wrath
  D  karlov: Mother of Runes' {T} blanks ONE spot removal aimed at a
     creature you control; a sick Mother blanks nothing; she is no shroud
  E  ... and she never attacks, in karlov or lorehold (the owner's rule)
  V  ... `mother_use="attack"`: the commander, about to be chump-blocked,
     is given protection and cannot be blocked
  U  shilgengar: Teferi's Protection against the pod's wrath -- your board
     phases out, the pod's creatures still die
  F  karlov: Damn with only {B}{B} available is not cast as a wrath
  G  ... with {2}{W}{W} it is, and all four lands pay for it
  H  tivit: Kambal and five Treasures at once: each opponent loses 1, you
     gain 1
  I  rendmaw: Primal Vigor doubles Steel Overseer's counter
  J  ... and Verdurous Gearhulk's four
  K  rendmaw: Culling Ritual takes Sol Ring and a token, spares Rendmaw (MV 5)
     and the land, and floats {B}/{G} for each
  L  lorehold: Ondu Inversion takes every nonland permanent, Treasures too
  M  lorehold: Ultima takes artifacts and creatures, not enchantments, and
     ends the turn
  N  lorehold: Promise of Loyalty -- you keep the commander, each opponent
     keeps one
  T  rendmaw: the wipe gate casts Culling Ritual over your own Rendmaw,
     because it does not kill her
  O  shilgengar: Giada puts counters on a CAST Angel, one per Angel you have
  P  ... and on an Angel token, as before
  Q  rendmaw: Steel Overseer taps to activate, and a sick one cannot
  R  ... and `activations` no longer runs it free after combat
  S  azusa: Green Sun's Zenith shuffles into the library, not the graveyard

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  the old protection rule (every card blanks every
  event, Mother a hand card and a shroud source who
  attacks, a blanked wrath spares the pod)
                         -> A, B, C, D, E, U, V   (was
                            `protect_events=False`, Stage 3.4)
  Damn is a wrath at its printed cost
                         -> F, G
  the old per-token Kambal drain -> H   (was `kambal_batch=False`, Stage 3.4)
  Primal Vigor doubles nothing -> I, J   (was `vigor_counters=False`, Stage 3.4)
  own_wipe_scope=False   -> K, L, M, N, T
  Giada's counters only on tokens -> O   (was `giada_text=False`, Stage
      3.4; the first stand-in also zeroed the tokens' and broke P -- the
      stand-in was wrong, not the set)
  the old Overseer (free, untapped, after combat)
                         -> Q, R   (was `overseer_taps=False`, Stage 3.4)
  gsz_shuffle=False      -> S

UNMUTATED (§0z15): P -- the token path gave Giada's counters before the fix
and gives them after it.
"""
import random
import sys

import edhmc.azusa as AZ
import edhmc.engine as EN
import edhmc.rendmaw as RM
import edhmc.karlov as KA
import edhmc.lorehold as LO
import edhmc.opponents as OPP
import edhmc.shilgengar as SH
import edhmc.tivit as TI
from edhmc.experiment import DEFAULT_CFG, POD_PRE_V4

# Written on the pod before §0z140 and pinning that pod's mechanism: the
# old pod named, so POD_V4 becoming the default does not move it.
DEFAULT_CFG = dict(DEFAULT_CFG, **POD_PRE_V4)

# §0z243: THE POD BEFORE ITEM 50'S FLIP, NAMED. This file pins a mechanism
# that is not the pod's mana, on opponents set up by hand with none; under
# the flipped pod its event would be gated by that mana instead. Set after
# the flip, no expectation changed; the mana model's own tests are
# tests/test_pod_*.py.
from edhmc.experiment import POD_PRE_ITEM50 as _PRE_ITEM50  # noqa: E402
DEFAULT_CFG = dict(DEFAULT_CFG, **_PRE_ITEM50)
from edhmc.pending import build_pending

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
CFG = {}
DECKS = ("rendmaw", "lorehold", "karlov", "tivit", "shilgengar", "azusa")
LISTS = {d: build_pending(d) for d in DECKS}


def card(deck, name):
    return next(c for c in LISTS[deck][0] if c.name == name)


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def filler(i):
    return EN.Card(name=f"Filler {i}", types=frozenset({"Sorcery"}),
                   cost={"gen": 1})


def body(name, p=2, types=("Creature",), tags=()):
    return EN.Card(name=name, types=frozenset(types), power=p, toughness=p,
                   cost={"gen": 3}, tags=frozenset(tags))


def cfg(**kw):
    return dict(DEFAULT_CFG, turns=20, counter_threshold=99,
                **{**kw, **CFG})


def fresh(deck, board=(), hand=(), sick=()):
    d, cmd = LISTS[deck]
    if deck == "rendmaw":
        g = RM.Game(list(d), cmd, cfg(), random.Random(1), seed_for_pod=1)
    elif deck == "karlov":
        g = KA.KarlovGame(list(d), cmd, cfg(), 4242)
    elif deck == "lorehold":
        g = LO.LoreholdGame(list(d), cmd, cfg(), 1)
    elif deck == "shilgengar":
        g = SH.ShilgengarGame(list(d), cmd, cfg(), 7)
    elif deck == "tivit":
        g = TI.TivitGame(list(d), cmd, cfg(), 1)
    else:
        g = AZ.AzusaGame(list(d), cmd, cfg(), 1234)
    g.board = EN.Board()
    g.hand = list(hand)
    g.graveyard = []
    g.library = [filler(i) for i in range(30)]
    g.your_life = 40.0
    g.turn = 5
    for o in g.opponents:
        o.life = 40.0
        o.creatures = 0.0
    for c in board:
        g.board.append(EN.Permanent(card=c, sick=c in sick))
    return g


def lands(deck, *names):
    return [card(deck, n) for n in names]


def perm(g, name):
    return next(p for p in g.board if p.card.name == name)


def run_cases():
    PASS.clear()
    FAIL.clear()

    # -- 6: protection answers the events its text answers -------------------
    five = lands("karlov", "Plains", "Plains", "Swamp", "Swamp", "Plains")
    g = fresh("karlov", board=five, hand=[card("karlov", "Mother of Runes")])
    check("A Mother of Runes in hand answers no wrath",
          OPP.try_protect(g, 0.0, "wipe"), None)
    five = lands("lorehold", *["Plains"] * 5)
    g = fresh("lorehold", board=five + [body("Bear")],
              hand=[card("lorehold", "Sejiri Shelter")])
    check("B Sejiri Shelter: a creature's spot removal, never a wrath",
          (OPP.try_protect(g, 0.0, "wipe"),
           OPP.try_protect(g, 0.0, "spot", perm(g, "Bear"))),
          (None, "blank"))
    g = fresh("lorehold", board=five, hand=[card("lorehold", "Dawn's Truce")])
    check("C Dawn's Truce against a wrath: indestructible, not a blank",
          OPP.try_protect(g, 0.0, "wipe"), "indestructible")
    mother = card("karlov", "Mother of Runes")
    kcmd = LISTS["karlov"][1]
    g = fresh("karlov", board=[mother, kcmd, body("Bear")])
    g.commander_cast = True
    bear = perm(g, "Bear")
    first, second = OPP.mother_protects(g, bear), OPP.mother_protects(g, bear)
    shrouded = OPP.commander_shrouded(g)
    g = fresh("karlov", board=[mother, body("Bear")], sick=(mother,))
    check("D Mother's {T} blanks one removal on a creature; not sick, not "
          "twice, and she is no shroud",
          (first, second, OPP.mother_protects(g, perm(g, "Bear")), shrouded),
          (True, False, False, False))
    check("E ... and she never attacks, in either deck",
          [OPP.holds_back(fresh(d, board=[card(d, "Mother of Runes")]),
                          EN.Permanent(card=card(d, "Mother of Runes")))
           for d in ("karlov", "lorehold")], [True, True])
    g = fresh("karlov", board=[mother, kcmd])
    g.cfg["mother_use"] = "attack"
    g.commander_cast = True
    for o in g.opponents:
        o.creatures = 5.0
    attacker = perm(g, kcmd.name)
    OPP.mother_attack(g, [attacker])
    check("V mother_use='attack': the commander, about to be chump-blocked, "
          "cannot be blocked, and she is tapped",
          (id(attacker) in OPP.unblockable_ids(g),
           perm(g, "Mother of Runes").tapped), (True, True))

    # Two bodies (§0z262): the owner's policy casts Teferi's Protection at
    # a wrath that kills two nontoken creatures, not one. U's subject is
    # §0z118's -- your board phased out, the pod's creatures still dying.
    g = fresh("shilgengar",
              board=lands("shilgengar", *["Plains"] * 5)
              + [body("Bear"), body("Bear 2")],
              hand=[card("shilgengar", "Teferi's Protection")])
    g.turn = 10
    for o in g.opponents:
        o.creatures = 4.0
    OPP.board_wipe(g, g.opponents[0], [0.0] * 8)
    check("U Teferi's Protection: you phase out, the pod's creatures die",
          ([p.card.name for p in g.board if not p.card.is_land],
           [o.creatures for o in g.opponents]),
          (["Bear", "Bear 2"], [0.0, 0.0, 0.0]))

    # -- 7: Damn is a wrath only at its overload -----------------------------
    damn = card("karlov", "Damn")
    tapped = []
    for names in (("Swamp", "Swamp"), ("Plains", "Plains", "Swamp", "Swamp")):
        g = fresh("karlov", board=lands("karlov", *names), hand=[damn])
        g.commander_cast = True
        for o in g.opponents:
            o.creatures = 3.0
        KA.main_phase(g)
        tapped.append((damn in g.hand, g.m["own_wipes_cast"],
                       sum(p.tapped for p in g.board if p.card.is_land)))
    check("F Damn with {B}{B} only is held", tapped[0], (True, 0, 0))
    check("G ... and cast for {2}{W}{W} as the wrath", tapped[1],
          (False, 1, 4))

    # -- 8: Kambal, once per batch ------------------------------------------
    g = fresh("tivit", board=[card("tivit", "Kambal, Profiteering Mayor")])
    for k in list(g.tokens):
        g.tokens[k] = 0
    TI.make_token(g, "Treasure", 5)
    check("H Kambal: five Treasures at once drain 1 each, gain 1",
          ([o.life for o in g.opponents], g.your_life),
          ([39.0, 39.0, 39.0], 41.0))

    # -- 9: Primal Vigor's counters in rendmaw -------------------------------
    myr = body("Myr", 1, ("Artifact", "Creature"))
    g = fresh("rendmaw", board=[card("rendmaw", "Primal Vigor"),
                                card("rendmaw", "Steel Overseer"), myr])
    # Both paths, so exactly one activation runs under the rule or its old
    # stand-in (`overseer_taps` until Stage 3.4): I pins Vigor, not the tap (the first run of
    # this mutation list expected I to hold under `overseer_taps=False`; it
    # broke, because only `steel_overseer` was called).
    RM.steel_overseer(g)
    RM.activations(g)
    check("I Primal Vigor doubles Steel Overseer's counter",
          perm(g, "Myr").counters, 2)
    bear = body("Bear")
    g = fresh("rendmaw", board=[card("rendmaw", "Primal Vigor"), bear])
    hulk = EN.Permanent(card=card("rendmaw", "Verdurous Gearhulk"), sick=True)
    g.board.append(hulk)
    EN.run_etb(g, hulk)
    # Summed: where the four go is a policy (`gearhulk_best`, §0z153 -- the
    # best attacker, here the Gearhulk itself), and this case pins Vigor.
    check("J ... and Verdurous Gearhulk's four",
          sum(p.counters for p in g.board), 8)

    # -- 10: each sweeper destroys what its text says -------------------------
    rendmaw = LISTS["rendmaw"][1]
    token = EN.Card(name="Saproling token", types=frozenset({"Creature"}),
                    power=1, toughness=1)
    g = fresh("rendmaw", board=[rendmaw, card("rendmaw", "Sol Ring"),
                                card("rendmaw", "Forest")])
    g.commander_cast = True
    g.board.append(EN.Permanent(card=token, is_token=True, sick=False))
    OPP.resolve_own_wipe(g, card=card("rendmaw", "Culling Ritual"))
    check("K Culling Ritual: MV 2 or less, and {B}/{G} for each",
          (sorted(p.card.name for p in g.board), g.ritual_float,
           sum(u == frozenset({"B", "G"}) for u in RM.rendmaw_mana(g))),
          (["Forest", "Rendmaw, Creaking Nest"], 2, 2))

    ench = EN.Card(name="An Enchantment", types=frozenset({"Enchantment"}),
                   cost={"gen": 2})
    rock = EN.Card(name="A Rock", types=frozenset({"Artifact"}),
                   cost={"gen": 2})
    g = fresh("lorehold", board=[card("lorehold", "Plains"), ench, rock])
    g.treasures = 3
    OPP.resolve_own_wipe(g, card=card("lorehold", "Ondu Inversion"))
    check("L Ondu Inversion: every nonland permanent",
          (sorted(p.card.name for p in g.board), g.treasures),
          (["Plains"], 0))
    g = fresh("lorehold", board=[card("lorehold", "Plains"), ench, rock,
                                 body("Bear")])
    LO.apply_spell_effects(g, card("lorehold", "Ultima"))
    check("M Ultima: artifacts and creatures, then the turn ends",
          (sorted(p.card.name for p in g.board), g.turn_ended),
          (["An Enchantment", "Plains"], True))
    lore = LISTS["lorehold"][1]
    g = fresh("lorehold", board=[lore, body("Bear", 5)])
    g.commander_cast = True
    for o in g.opponents:
        o.creatures = 3.0
    OPP.resolve_own_wipe(g, card=card("lorehold", "Promise of Loyalty"))
    check("N Promise of Loyalty: you keep the commander, they keep one",
          (sorted(p.card.name for p in g.board),
           [o.creatures for o in g.opponents]),
          ([lore.name], [1.0, 1.0, 1.0]))
    g = fresh("rendmaw", board=[rendmaw])
    g.commander_cast = True
    for o in g.opponents:
        o.creatures = 2.0
        o._pcache = dict(o.p, power=1.0)
    check("T the gate casts Culling Ritual over Rendmaw: it spares her",
          OPP.should_cast_own_wipe(g, card("rendmaw", "Culling Ritual")),
          True)

    # -- 11: Giada on every Angel --------------------------------------------
    giada = card("shilgengar", "Giada, Font of Hope")
    other = body("An Angel", 3, tags=("angel",))
    g = fresh("shilgengar", board=[giada, other])
    cast = g.make_permanent(body("Cast Angel", 3, tags=("angel",)))
    check("O Giada: a cast Angel enters with one counter per Angel",
          cast.counters, 2)
    g = fresh("shilgengar", board=[giada, other])
    g.make_angel_tokens(1)
    check("P ... and an Angel token, as before",
          g.board[-1].counters, 2)

    # -- 12: Steel Overseer taps ----------------------------------------------
    over = card("rendmaw", "Steel Overseer")
    got = []
    for sick in (False, True):
        g = fresh("rendmaw", board=[over, myr], sick=(over,) if sick else ())
        RM.steel_overseer(g)
        got += [perm(g, "Steel Overseer").tapped, perm(g, "Myr").counters]
    check("Q Steel Overseer taps to activate; a sick one cannot", got,
          [True, 1, False, 0])
    g = fresh("rendmaw", board=[over, myr])
    RM.activations(g)
    check("R ... and does not activate free after combat",
          perm(g, "Myr").counters, 0)

    # -- 13: Green Sun's Zenith shuffles itself in ----------------------------
    gsz = card("azusa", "Green Sun's Zenith")
    g = fresh("azusa")
    g.resolve(gsz)
    check("S Green Sun's Zenith: into the library, not the graveyard",
          (gsz in g.library, gsz in g.graveyard), (True, False))
    return set(FAIL)


def main() -> int:
    if not MUTATE:
        print("§0z116's items 6-13 (§0z118)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    import edhmc.shilgengar as SG

    def old_kambal():
        # the old per-token drain, no life (`kambal_batch=False` until
        # Stage 3.4, §0z335)
        real = TI.on_tokens_created

        def per_token(g, n):
            if n <= 0:
                return
            per = 0.0
            if g.has("Mirkwood Bats"):
                per += n
            if g.has("Kambal, Profiteering Mayor"):
                per += n
            if per:
                dmg = per * OPP.pod_size(g)
                g.deal_pod_damage(dmg)
                g.m["token_drain"] += dmg
                if g.result == "win":
                    g.m["win_route"] = TI.ROUTE_DRAIN
        TI.on_tokens_created = per_token
        return lambda: setattr(TI, "on_tokens_created", real)

    def no_giada():
        # The old rule: no counters on an entering Angel card, but its
        # token path counted them inline. The first stand-in zeroed the
        # tokens' too and broke P as well; the set is as first written.
        real = SG.ShilgengarGame.giada_counters
        SG.ShilgengarGame.giada_counters = lambda self, card: (
            real(self, card) if card.name == "Angel token" else 0)
        return lambda: setattr(SG.ShilgengarGame, "giada_counters", real)

    def old_protection():
        """§0z118's old rule, written out: every protection card blanks
        every event (karlov's Mother among them), Mother is a shroud source
        who attacks and taps for nothing, and a blanked wrath spares the
        pod."""
        names = ("try_protect", "mother_protects", "mother_attack",
                 "holds_back", "commander_shrouded", "wipe_phased_out")
        real = {n: getattr(OPP, n) for n in names}

        def try_protect(g, roll, event=None, victim=None, spell=True):
            cfg = g.cfg
            old = cfg.get("protection_cards")
            if isinstance(g, KA.KarlovGame) and old == ():
                cfg["protection_cards"] = ("Mother of Runes",)
            try:
                return real["try_protect"](g, roll, None, victim)
            finally:
                cfg["protection_cards"] = old

        def shrouded(g):
            attached = getattr(g, "shroud_attached", None)
            return any(g.has(n) and (attached is None or attached(n))
                       for n in g.cfg.get("shroud_sources", ()))
        OPP.try_protect = try_protect
        OPP.mother_protects = lambda g, victim: False
        OPP.mother_attack = lambda g, attackers: False
        OPP.holds_back = lambda g, perm: False
        OPP.commander_shrouded = shrouded
        OPP.wipe_phased_out = lambda g, fate="dies": None

        def undo():
            for n, f in real.items():
                setattr(OPP, n, f)
        return undo

    def old_overseer():
        real = (RM.steel_overseer, RM.activations)

        def free_after_combat(g, *a, **kw):
            out = real[1](g, *a, **kw)
            if g.has("Steel Overseer"):
                for p in g.board:
                    if EN.is_artifact(g, p.card) and p.card.is_creature:
                        p.counters += EN.plus_counters(g, 1)
            return out
        RM.steel_overseer = lambda g: None
        RM.activations = free_after_combat

        def undo():
            RM.steel_overseer, RM.activations = real
        return undo

    def no_overload():
        real = OPP.OVERLOAD_WIPES
        OPP.OVERLOAD_WIPES = {}
        return lambda: setattr(OPP, "OVERLOAD_WIPES", real)

    def no_vigor():
        real = EN.plus_counters
        EN.plus_counters = lambda g, n: n
        return lambda: setattr(EN, "plus_counters", real)

    # (cfg overrides, expected set[, patch]): a patch mutates a rule whose
    # switch Stage 3.4 removed (§0z335) and returns its undo.
    mutations = [
        ({}, {"A", "B", "C", "D", "E", "U", "V"}, old_protection),
        ({}, {"F", "G"}, no_overload),
        ({}, {"H"}, old_kambal),
        ({}, {"I", "J"}, no_vigor),
        ({"own_wipe_scope": False}, {"K", "L", "M", "N", "T"}),
        ({}, {"O"}, no_giada),
        ({}, {"Q", "R"}, old_overseer),
        ({"gsz_shuffle": False}, {"S"}),
    ]
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for over, want, *patch in mutations:
        CFG.update(over)
        undo = patch[0]() if patch else None
        try:
            broke = run_cases()
        finally:
            CFG.clear()
            if undo:
                undo()
        ok = broke == want
        bad += not ok
        print(f"   {over or patch[0].__name__}: broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(mutations) - bad} passed, {bad} failed "
          f"({len(mutations)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

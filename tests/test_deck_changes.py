#!/usr/bin/env python3
"""§0z399: the cards of every deck change on record, and what each one's text
does that its engine did not play.

    python -m tests.test_deck_changes
    python -m tests.test_deck_changes --mutate   # 13 mutations, exact sets

CASES
  K1 Lightning Greaves on a Karlov cast this turn: haste, and shroud on him
  K2 Whispersilk Cloak with two lands: worn, Karlov can't be blocked
  K3 NEIGHBOUR: one land, the {2} is not paid: not worn, no shroud
  R1 Idol of Oblivion: a token made, one card; a second token, none
  R2 Skullclamp's carrier dies: two cards
  R3 Erebos's {1}{B}: a token for a toughness-1 creature of the pod's
  Z1 the land Nissa, Worldwaker animates is still a creature next turn
  Z2 Yavimaya Elder's {2}: a card, and two basics
  Z3 Oblivion Stone, behind on board: every nonland permanent goes
  Z4 Wayward Swordtooth, no blessing: a land drop, and it can't block
  Z5 Springheart bestowed: an Aura, host +1/+1; host gone, a creature
  Z6 Rude Awakening, a kill on board: cast and it is the attack; else held
  Z7 Perilous Forays: four tokens made this turn, four mana, four Forests
  Z8 Nissa, Who Shakes the World's land: a 3/3 for good, vigilance
  L1 Penance with Lorehold away places nothing; with it out, the spell
  L2 Scroll Rack exchanges: the hand keeps its size, the Rack is tapped
  L3 a copied Swords to Plowshares takes a creature; a hardcast one, one only
  L4 a reanimation spell takes the ten-drop over Sol Ring
  L5 Verge Rangers: a land off the top only while somebody has more lands
  L6 Urabrask adds {R} in a main phase, none outside it
  T1 a blinked Tivit is untapped and summoning sick
  T2 Greaves equipped on a sick Tivit: haste
  T3 Disciple of the Vault: three artifacts, one opponent loses 3
  T4 Split Decision counters a wrath with two opponents left, not with one
  T5 Ephemerate waits in main phase 1 for a Tivit that can attack

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  WORN has no haste                      -> K1
  the Cloak costs nothing                -> K3
  Idol does not tap                      -> R1
  clamp_death does nothing               -> R2
  erebos_shrink=False                    -> R3
  no animation is permanent              -> Z1, Z8
  the Stone is never used                -> Z3
  awakening_policy="greedy"              -> Z6
  a copy answers nothing                 -> L3
  the Verge filter never plays           -> L5
  VOTE_COUNTERS is empty                 -> T4
  blink_waits=False                      -> T5
  Disciple hears nothing                 -> T3
"""
import random
import sys

import edhmc.engine as EN
import edhmc.karlov as KA
import edhmc.lorehold as LH
import edhmc.opponents as OPP
import edhmc.rendmaw as RE
import edhmc.tivit as TV
from edhmc import azusa as AZ
from edhmc.experiment import DEFAULT_CFG
from edhmc.pending import build_pending
from tests import _pod as P

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
EXTRA = {}
CLS = {"azusa": AZ.AzusaGame, "karlov": KA.KarlovGame, "rendmaw": RE.Game,
       "lorehold": LH.LoreholdGame, "tivit": TV.TivitGame}
LISTS = {d: build_pending(d) for d in CLS}
KNOWN = {d: P.known(d) for d in CLS}


def C(name, kind, cost, power=0, toughness=0, **more):
    return EN.Card(name=name, types=frozenset(kind.split()), cost=cost,
                   power=power, toughness=toughness, **more)


# Cut before the module kept its cuts as constants (Scryfall, 2026-12-29).
CUT = {c.name: c for c in (
    C("Lightning Greaves", "Artifact", {"gen": 2}),
    C("Whispersilk Cloak", "Artifact", {"gen": 3}),
    C("Oblivion Stone", "Artifact", {"gen": 3}),
    C("Rude Awakening", "Sorcery", {"gen": 4, "G": 1}, priority=7,
      script="rude_awakening"),
    C("Nissa, Worldwaker", "Planeswalker", {"gen": 3, "G": 2}),
    C("Yavimaya Elder", "Creature", {"gen": 1, "G": 2}, 2, 1),
    C("Wayward Swordtooth", "Creature", {"gen": 2, "G": 1}, 5, 5),
    C("Urabrask // The Great Work", "Creature", {"gen": 2, "R": 2}, 4, 4),
)}


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


def card(g, name):
    c = next((c for c in g.library if c.name == name), None)
    if c is not None:
        EN.remove_card(g.library, c)
        return c
    return EN._replace(CUT.get(name) or KNOWN[g.deck_name][name])


def game(deck, lands=(), hand=(), out=True, **cfg):
    lst, cmd = LISTS[deck]
    seed = random.Random(1234) if deck == "rendmaw" else 1234
    g = P.quiet(CLS[deck](list(lst), cmd, dict(
        DEFAULT_CFG, turns=20, watch=frozenset(), **{**EXTRA, **cfg}), seed))
    g.deck_name = deck
    g.opening_hand()
    g.library.extend(g.hand)
    g.hand, g.board, g.turn = [], EN.Board(), 6
    g.commander_cast = False
    for n in lands:
        put(g, n)
    if out:
        g.commander_cast = True
        g.board.append(EN.Permanent(card=cmd, sick=False))
    g.hand = [card(g, n) for n in hand]
    return g


def put(g, name, sick=False):
    p = EN.Permanent(card=card(g, name), sick=sick)
    g.board.append(p)
    return p


def holder(g):
    return next(p for p in g.board if p.card is g.commander)


def karlov():
    g = game("karlov")
    holder(g).sick = True
    put(g, "Lightning Greaves")
    KA.wear_step(g)
    check("K1 Greaves: haste, and shroud on Karlov",
          (holder(g).sick, g.shroud_attached("Lightning Greaves")),
          (False, True))
    for tag, n, want in (("K2", 2, (True, True)), ("K3", 1, (False, False))):
        g = game("karlov", lands=["Plains"] * n)
        put(g, "Whispersilk Cloak")
        KA.wear_step(g)
        check(f"{tag} the Cloak with {n} lands",
              (g.cant_be_blocked() == [holder(g)],
               g.shroud_attached("Whispersilk Cloak")), want)


def rendmaw():
    g = game("rendmaw", out=False)
    put(g, "Idol of Oblivion")
    got = []
    for _ in range(2):
        g.make_tokens(1, 1, 1, "Bird")
        RE.idol_step(g)
        got.append(len(g.hand))
    check("R1 one card a turn from the Idol", got, [1, 1])

    g = game("rendmaw", lands=["Swamp"], out=False)
    put(g, "Skullclamp")
    g.make_tokens(1, 2, 2, "Bird")
    RE.clamp_equip(g)
    bird = next(p for p in g.board if p.is_token)
    size = (g.power_of(bird), g.toughness_of(bird))
    OPP.destroy(g, bird, destroys=True)
    check("R2 a 3/1 that dies is two cards", (size, len(g.hand)), ((3, 1), 2))

    g = game("rendmaw", lands=["Swamp"] * 2, out=False)
    put(g, "Erebos, Bleak-Hearted")
    g.make_tokens(1, 2, 2, "Bird")
    for p in g.board:
        p.sick = False
    o = P.field(g.opponents[0], P.body(3, 1, mv=3), P.body(4, 4, mv=5))
    RE.erebos_shrink(g)
    check("R3 the toughness-1 creature dies to Erebos",
          (o.creatures, any(p.is_token for p in g.board)), (1.0, False))


def azusa(tag):
    if tag == "Z1":
        g = game("azusa", lands=["Forest"] * 2)
        nissa = put(g, "Nissa, Worldwaker")
        nissa.counters = 4
        g._nissa_worldwaker(nissa)
        for _ in range(2):
            g.expire_animations()
            g.turn += 1
        return sum(g.counts_as_creature(p) for p in g.board
                   if p.card.is_land)
    if tag == "Z2":
        g = game("azusa", lands=["Forest"] * 2)
        g.land_drops_used = 0
        put(g, "Yavimaya Elder")
        g.elder_step()
        return len(g.hand), sum(c.is_land and "Basic" in c.tags or
                                c.name == "Forest" for c in g.hand) >= 2
    if tag == "Z3":
        g = game("azusa", lands=["Forest"] * 5, out=False)
        put(g, "Oblivion Stone")
        for o in g.opponents:
            P.field(o, P.body(6, 6), P.body(5, 5))
        g.stone_step()
        return sum(o.creatures for o in g.opponents), len(g.board)
    if tag == "Z4":
        g = game("azusa")
        n = g.land_drops_for_turn()
        p = put(g, "Wayward Swordtooth")
        return g.land_drops_for_turn() - n, g.cant_block(p)
    if tag == "Z5":
        g = game("azusa", lands=["Forest"] * 6)
        host = put(g, "Lotus Cobra")
        g.springheart_host = host
        size = g.power_of(host)
        g.springheart_host = None
        plus = size - g.power_of(host)
        sp = put(g, "Springheart Nantuko")
        g.springheart_host = host
        sp.card = EN.turned(EN._replace(
            sp.card, types=sp.card.types - {"Creature"}), sp.card)
        a = g.counts_as_creature(sp)
        g.board.remove(host)
        g.springheart_falls_off()
        return plus, a, g.counts_as_creature(sp)
    if tag == "Z6":
        out = []
        for lives in ((10, 40), (40, 40)):
            g = game("azusa", lands=["Forest"] * 12, hand=["Rude Awakening"])
            g.bonus_mana = []
            for i, o in enumerate(g.opponents):
                o.life = float(lives[i]) if i < 2 else 0.0
                o.alive = i < 2
            g.hand += [card(g, "Forest")]
            out.append(g.rude_step())
        return out
    if tag == "Z8":
        g = game("azusa", lands=["Forest"] * 2)
        nissa = put(g, "Nissa, Who Shakes the World")
        nissa.counters = 5
        g._nissa_who_shakes(nissa)
        for _ in range(2):
            g.expire_animations()
            g.turn += 1
        return [(g.power_of(p), g.grants_vigilance(p)) for p in g.board
                if p.card.is_land and g.counts_as_creature(p)]
    g = game("azusa", lands=["Forest"] * 4)
    put(g, "Perilous Forays")
    g.bonus_mana = []
    g.land_drops_used = 9
    g.make_tokens(4, 1, 1, "Insect")
    n = g.land_count()
    g.activations()
    return g.m["creatures_sacrificed"], g.land_count() - n


def lorehold(tag):
    if tag == "L1":
        out = []
        for there in (False, True):
            g = game("lorehold", lands=["Plains"] * 4, out=there,
                     hand=["Blasphemous Act", "Mountain"])
            put(g, "Penance")
            c = LH.set_top(g)
            out.append(c and c.name)
        return out
    if tag == "L2":
        g = game("lorehold", lands=["Plains"] * 4,
                 hand=["Blasphemous Act", "Mountain"])
        rack = put(g, "Scroll Rack")
        c = LH.set_top(g)
        return len(g.hand), g.library[-1] is c, rack.tapped, LH.set_top(g)
    if tag == "L3":
        out = []
        for copy in (True, False):
            g = game("lorehold")
            swords = card(g, "Swords to Plowshares")
            P.field(g.opponents[0], "Urabrask", "Urabrask, Heretic Praetor")
            if not copy:
                OPP.answer_pod_threat(g, swords)       # `countered`'s half
                g.answered = swords
            LH.apply_spell_effects(g, swords, is_copy=copy, was_cast=False)
            out.append(g.opponents[0].creatures)
        return out
    if tag == "L4":
        g = game("lorehold")
        g.graveyard = [card(g, "Sol Ring"), card(g, "The Dawning Archaic")]
        return LH.reanimation_target(g).name
    if tag == "L5":
        out = []
        for theirs in (5, 2):
            g = game("lorehold", lands=["Plains"] * 3)
            g.land_drops, g.land_drops_used = 1, 0
            put(g, "Verge Rangers")
            for o in g.opponents:
                o.deck.lands = theirs
            g.library.append(card(g, "Plains"))
            LH.verge_rangers_filter(g)
            out.append(sum(p.card.is_land for p in g.board))
        return out
    out = []
    for main in (True, False):
        g = game("lorehold")
        put(g, "Urabrask // The Great Work")
        g.in_main = main
        LH.on_cast_triggers(g, card(g, "Swords to Plowshares"))
        out.append(g.apex_mana)
    return out


def tivit(tag):
    if tag == "T1":
        g = game("tivit")
        holder(g).tapped = True
        TV.blink_tivit(g, "Ephemerate")
        return holder(g).sick, holder(g).tapped
    if tag == "T2":
        g = game("tivit")
        holder(g).sick = True
        put(g, "Lightning Greaves")
        TV.greaves_step(g)
        return holder(g).sick
    if tag == "T3":
        g = game("tivit")
        put(g, "Disciple of the Vault")
        before = [o.life for o in g.opponents]
        TV._artifacts_left(g, 3)
        return sorted(b - o.life for b, o in zip(before, g.opponents))
    if tag == "T4":
        out = []
        for alive in (2, 1):
            g = game("tivit", hand=["Split Decision"])
            for o in g.opponents[alive:]:
                o.alive, o.life = False, 0.0
            g.tokens["Treasure"] = 4
            g.event_caster = g.opponents[0]
            out.append(OPP.respond_to_event(g, "wipe", None, lambda c: None))
        return out
    g = game("tivit", lands=["Plains"], hand=["Ephemerate"])
    g.before_combat = True
    TV.main_phase(g)
    held = len(g.hand)
    g.before_combat = False
    TV.main_phase(g)
    return held, len(g.hand)


CASES = (
    (azusa, "Z1 Worldwaker's land, two turns on", 1),
    (azusa, "Z2 the Elder's card and basics", (3, True)),
    (azusa, "Z3 the Stone: theirs, and your lands", (0.0, 5)),
    (azusa, "Z4 Swordtooth: a drop, no block", (1, True)),
    (azusa, "Z5 Springheart as an Aura, then a creature", (1, False, True)),
    (azusa, "Z6 Rude Awakening: a kill, or held", [True, False]),
    (azusa, "Z7 Forays: four tokens, four Forests", (4, 4)),
    (azusa, "Z8 the other Nissa's land", [(3, True)]),
    (lorehold, "L1 Penance, Lorehold away or out", [None, "Blasphemous Act"]),
    (lorehold, "L2 the Rack exchanges, once", (2, True, True, None)),
    (lorehold, "L3 Swords copied, and hardcast", [1.0, 1.0]),
    (lorehold, "L4 the reanimation target", "The Dawning Archaic"),
    (lorehold, "L5 Verge Rangers: behind, or ahead", [4, 3]),
    (lorehold, "L6 Urabrask's {R}", [1, 0]),
    (tivit, "T1 Tivit blinked", (True, False)),
    (tivit, "T2 Tivit, Greaves equipped: still sick?", False),
    (tivit, "T3 Disciple, three artifacts", [0.0, 0.0, 3.0]),
    (tivit, "T4 Split Decision at a wrath", ["countered", None]),
    (tivit, "T5 Ephemerate held, then cast", (1, 0)),
)


def run_cases():
    PASS.clear()
    FAIL.clear()
    karlov()
    rendmaw()
    for fn, label, want in CASES:
        check(label, fn(label.split(" ")[0]), want)
    return set(FAIL)


def untapped_idol(g):
    REAL_IDOL(g)
    for p in g.board:
        p.tapped = False


REAL_IDOL = RE.idol_step


def never_permanent(self, *a, **k):
    k["permanent"] = False
    return REAL_ANIMATE(self, *a, **k)


REAL_ANIMATE = AZ.AzusaGame.animate_lands

MUTS = (
    ("WORN has no haste", {"K1"},
     [(KA, "WORN", {k: (c, False) for k, (c, _h) in KA.WORN.items()})], {}),
    ("the Cloak costs nothing", {"K3"},
     [(KA, "WORN", {**KA.WORN, "Whispersilk Cloak": ({}, False)})], {}),
    ("Idol does not tap", {"R1"}, [(RE, "idol_step", untapped_idol)], {}),
    ("clamp_death does nothing", {"R2"},
     [(RE, "clamp_death", lambda g, p: None)], {}),
    ("erebos_shrink=False", {"R3"}, [], {"erebos_shrink": False}),
    ("no animation is permanent", {"Z1", "Z8"},
     [(AZ.AzusaGame, "animate_lands", never_permanent)], {}),
    ("the Stone is never used", {"Z3"},
     [(AZ.AzusaGame, "stone_step", lambda self: None)], {}),
    ("awakening_policy greedy", {"Z6"}, [], {"awakening_policy": "greedy"}),
    ("a copy answers nothing", {"L3"},
     [(OPP, "answer_pod_threat", lambda g, c: 0)], {}),
    ("the Verge filter never plays", {"L5"},
     [(LH, "verge_rangers_filter", lambda g: None)], {}),
    ("VOTE_COUNTERS is empty", {"T4"}, [(OPP, "VOTE_COUNTERS", ())], {}),
    ("blink_waits=False", {"T5"}, [], {"blink_waits": False}),
    ("Disciple hears nothing", {"T3"},
     [(TV, "disciple_share", lambda g: 0.0)], {}),
)


def main() -> int:
    if not MUTATE:
        print("§0z399: the cards of every deck change\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0
    print("MUTATION RUN -- exact sets\n")
    bad = 0
    for label, want, patches, cfg in MUTS:
        print(f"-- {label}")
        saved = [(o, n, getattr(o, n)) for o, n, _v in patches]
        EXTRA.clear()
        EXTRA.update(cfg)
        for o, n, v in patches:
            setattr(o, n, v)
        try:
            broke = run_cases()
        finally:
            EXTRA.clear()
            for o, n, v in saved:
                setattr(o, n, v)
        bad += broke != want
        print(f"   broke {sorted(broke)}, want {sorted(want)}: "
              f"{'ok' if broke == want else 'MISMATCH'}\n")
    print(f"{len(MUTS)} mutations, {len(MUTS) - bad} exact")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

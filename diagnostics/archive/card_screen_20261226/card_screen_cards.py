"""The candidates of the 2026-12-26 card screen: each card's text as handlers
(`card_screen`'s events). `gap` is what the prototype leaves out, and which
way that pushes its number (floor: too low; ceiling: too high)."""
import dataclasses
import os
from card_screen import *          # noqa: F401,F403  the helpers
from card_screen import S, Cur, fire, srcs, once, is_c
from edhmc.engine import Card, crn_random, crn_randrange, crn_shuffle

CUTS = {"house": "Jan Jansen, Chaos Crafter"}
if os.environ.get("SCREEN_CUT"):          # DECK=CARD
    CUTS.update([os.environ["SCREEN_CUT"].split("=", 1)])
IS = frozenset({"Instant", "Sorcery"})


def tok_ct(g):
    return [p for p in g.board if p.is_token and is_c(g, p)]


def gained(g):
    return getattr(g, "life_gained_this_turn", 0)


def host(g, src):
    """The creature this Equipment or Aura is on, if both are still here."""
    h = S(g)["host"]
    return h if h is not None and any(p is h for p in g.board) else None


def attach(g, src):
    pool = [p for p in creatures(g) if not p.sick] or creatures(g)
    h = best(g, pool)
    if h is not None:
        S(g)["host"] = h
        fire()


def equip(cost):
    def f(g, src):
        if host(g, src) is None and creatures(g) and pay(g, gen=cost):
            attach(g, src)
    return f


# ============================================================ MR. HOUSE

def ping(n, ok=lambda g, q: True):
    def f(g, src, q):
        if is_c(g, q) and ok(g, q):
            each(g, n)
    return f


def agate_enter(g, src):
    if not src.is_token and pay(g, gen=1, R=1):
        g.tokens(dataclasses.replace(src.card, power=1, toughness=1), 1)


def kambal_batch(g, src, i):
    if i["tokens"]:
        each(g, 1)
        gain(g, 1)


def bombard(g, src):
    fodder = [p for p in tok_ct(g)]
    alive = OPP.living(g)
    if not alive:
        return
    o = min(alive, key=lambda o: o.life)
    if len(fodder) >= o.life:
        for p in fodder[:int(-(-o.life // 1))]:
            die(g, p)
            one(g, 1, o)


def crusade(g, src, q):
    if is_c(g, q):
        for p in creatures(g):
            p.counters += 1
        fire()


def d20_tokens(lo, hi, top):
    def f(g, *a):
        r = g.roll(20, 1, Cur.name)
        x = r[0] if r else 1
        n, p = lo if x < 10 else hi if x < 20 else top
        tokens(g, n, p, p, {1: "Soldier", 2: "Knight"}[p])
    return f


def clown(g, c):
    tokens(g, 2, 1, 1, "Clown Robot", artifact=True)
    r = g.roll(6, 1, Cur.name)
    robots = sum(1 for p in g.board if "Robot" in p.card.name
                 or "Securitron" in p.card.name)
    if r and r[0] <= robots:
        tokens(g, 1, 1, 1, "Clown Robot", artifact=True)


def chira(g, src, results):
    if results:
        src.counters += 1
        treasures(g, 1)


def hammer(g, src, attackers):
    h = host(g, src)
    if h is None or not any(p is h for p in attackers):
        return
    r = g.roll(6, 1, Cur.name)
    if r:
        eot(g, h, r[0])
        fire()
        if g.power_of(h) >= max(g.power_of(p) for p in creatures(g)):
            draw(g, 1, may=False)


def clay(g, src):
    if not S(g)["var"].get(id(src)) and pay(g, gen=6):
        S(g)["var"][id(src)] = True
        r = g.roll(8, 1, Cur.name)
        src.counters += r[0] if r else 0


def adeline(g, src, attackers):
    n = len(OPP.living(g))
    made = tokens(g, n, 1, 1, "Human")
    for p in made:
        p.tapped = True
    attackers.extend(made)


def animosity(g, src, attackers):
    kinds = Counter()

    def kind(p):
        n = p.card.name
        return "Robot" if "Robot" in n or "Securitron" in n else n
    for p in attackers:
        kinds[kind(p)] += 1
    for p in attackers:
        k = kinds[kind(p)] - 1
        if k:
            eot(g, p, k)
            fire()


def surge(g, src, q):
    if is_c(g, q):
        one(g, g.power_of(q))


def customer(g, src):
    r = g.roll(6, 1, Cur.name)
    if r and r[0] <= 3:
        g.your_life -= r[0]


HOUSE = {
    "Purphoros, God of the Forge": dict(pri=.8, on=dict(sees=ping(2)),
        fields={}, notcreature=True, gap="+1/+0 for {2}{R} and his own body: floor"),
    "Witty Roastmaster": dict(pri=.7, on=dict(sees=ping(1))),
    "Agate Instigator": dict(pri=.8, on=dict(sees=ping(1), enter=agate_enter)),
    "Warleader's Call": dict(pri=.8, on=dict(
        sees=ping(1), pump=lambda g, s, p: 1 if is_c(g, p) else 0)),
    "Kambal, Profiteering Mayor": dict(pri=.7, on=dict(batch=kambal_batch),
        gap="copies of the pod's tokens: floor"),
    "Disciple of the Vault": dict(pri=.8, on=dict(
        batch=lambda g, s, i: one(g, i["art_out"])),
        gap="the pod's artifacts: floor"),
    "Warstorm Surge": dict(pri=.6, on=dict(sees=surge)),
    "Goblin Bombardment": dict(pri=.5, on=dict(main2=bombard),
        gap="only fires to finish a player; no sacrifice in response: floor"),
    "Cathars' Crusade": dict(pri=.7, on=dict(sees=crusade)),
    "Chira, All In": dict(pri=.8, on=dict(dice=chira)),
    "Strength-Testing Hammer": dict(pri=.6, on=dict(pre=equip(3), attack=hammer)),
    "Swarming Goblins": dict(pri=.5, on=dict(
        enter=d20_tokens((1, 1), (2, 1), (3, 1)))),
    "Recruitment Drive": dict(pri=.6, on=dict(
        spell=d20_tokens((2, 1), (2, 2), (3, 2)))),
    "Clowning Around": dict(pri=.6, on=dict(spell=clown)),
    "Clay Golem": dict(pri=.5, on=dict(main2=clay),
        gap="Berserk's destroyed permanent: floor"),
    "Adeline, Resplendent Cathar": dict(pri=.8, pt=(0, 4), on=dict(
        attack=adeline, pump_power_only=True,
        pump=lambda g, s, p: len(creatures(g)) if p is s else 0),
        gap="she must be on the battlefield, not attacking"),
    "Shared Animosity": dict(pri=.6, on=dict(attack=animosity)),
    "Dissatisfied Customer": dict(pri=.6, on=dict(enter=customer)),
}

# ============================================================ TIVIT


def tv():
    from edhmc import tivit
    return tivit


def made_flag(g, src, i):
    if i["tokens"]:
        S(g)["turn"]["made"] = True


def idol(g, src):
    if S(g)["turn"].get("made") and once(g, "idol"):
        draw(g)


def investigator(g, src):
    tv().make_token(g, "Clue", max(1, len(OPP.living(g))))
    fire(3)


def drawn_at(g, src):
    S(g)["var"]["drawn"] = g.m["cards_drawn"]


def second_draw(g, src):
    b = S(g)["var"].get("drawn")
    if b is not None and g.m["cards_drawn"] - b >= 1:   # + the draw step
        tokens(g, 1, 1, 1, "Spirit", flying=True)


def spy_upkeep(g, src):
    if g.artifact_count() > 0:
        tokens(g, 1, 1, 1, "Thopter", artifact=True, flying=True)


def spy_dmg(g, src, attackers, lost):
    for _ in range(min(len(lost), 3)):
        if any("Artifact" in p.card.types for p in g.hits_now):
            draw(g, 1, may=False)


def servo(g, src):
    tokens(g, 1, 1, 1, "Servo", artifact=True)


def apprentice(g, src, i):
    n = i["art_out"] + sum(1 for q, d in i["fates"] if d and q is not src
                           and "Artifact" not in q.card.types
                           and q.card.is_creature)
    each(g, n)


def brago(g, src, attackers, lost):
    if any(p is src for p in g.hits_now):
        if tv().blink_tivit(g, "Brago, King Eternal"):
            fire()


def alela_cast(g, src, card):
    if card.types & {"Artifact", "Enchantment"}:
        tokens(g, 1, 1, 1, "Faerie", flying=True)


def lives(g, src):
    S(g)["var"]["lives"] = {id(o): o.life for o in g.opponents}


def teysa_end(g, src):
    was = S(g)["var"].get("lives")
    if was:
        n = sum(1 for o in g.opponents if o.life < was.get(id(o), o.life))
        if n:
            tv().make_token(g, "Clue", n)
            fire(n)


def teysa_batch(g, src, i):
    if i["kinds_out"].get("Clue") and once(g, "teysa"):
        tokens(g, 1, 1, 1, "Spirit", flying=True)


def golbez(g, src):
    n = g.artifact_count()
    pool = yard(g, lambda c: c.is_creature)
    if n >= 4 and pool:
        c = max(pool, key=rank)
        take(g.graveyard, c)
        g.hand.append(c)
        fire()
        if n >= 8:
            each(g, c.power)


def baron(g, src, i):
    if i["tokens"] and once(g, "baron"):
        tokens(g, 1, 1, 1, "Vampire", lifelink=True)


def baron_sac(g, src):
    if g.tokens.get("Food", 0) > 0 and len(g.hand) < 6 and pay(g, gen=1, B=1):
        tv().sacrifice_tokens(g, "Food", 1)
        draw(g)


def calgar_main(g, src):
    if pay(g, gen=6):
        tokens(g, 2, 2, 2, "Astartes", vigilance=True)


def nadier_batch(g, src, i):
    if i["tok_out"]:
        src.counters += i["tok_out"]
        fire(i["tok_out"])


def talent_batch(g, src, i):
    if i["tokens"] and once(g, "talent"):
        draw(g, 1, may=False)


def talent_main(g, src):
    if src.level == 1 and sum(g.tokens.values()) and pay(g, W=1):
        src.level = 2
        treasures(g, 1)
    elif src.level == 2 and len(tok_ct(g)) >= 2 and pay(g, gen=3, W=1):
        src.level = 3


def plating(g, src, perm):
    return g.artifact_count() if perm is host(g, src) else 0


def donatello(g, src, i):
    if i["artifacts"]:
        src.counters += i["artifacts"]
        fire(i["artifacts"])


TIVIT = {
    "Idol of Oblivion": dict(pri=.6, on=dict(batch=made_flag, main=idol, end=idol),
        gap="the {8} Eldrazi: floor"),
    "Ethereal Investigator": dict(pri=.6, on=dict(
        enter=investigator, upkeep=drawn_at, end=second_draw),
        gap="second draws on the pod's turns: floor"),
    "Thopter Spy Network": dict(pri=.7, on=dict(upkeep=spy_upkeep, dmg=spy_dmg)),
    "Marionette Apprentice": dict(pri=.7, on=dict(enter=servo, batch=apprentice)),
    "Brago, King Eternal": dict(pri=.7, on=dict(dmg=brago),
        gap="blinks only Tivit: floor"),
    "Alela, Artful Provocateur": dict(pri=.7, on=dict(
        cast=alela_cast, pump_power_only=True,
        pump=lambda g, s, p: 1 if p is not s and is_c(g, p)
        and OPP.flying_of(g, p) else 0)),
    "Teysa, Opulent Oligarch": dict(pri=.6, on=dict(
        upkeep=lives, end=teysa_end, batch=teysa_batch)),
    "Golbez, Crystal Collector": dict(pri=.6, on=dict(end=golbez),
        gap="surveil 1 per artifact: floor"),
    "Baron Bertram Graywater": dict(pri=.6, on=dict(
        batch=baron, main2=baron_sac)),
    "Fateful Discovery": dict(pri=.7, on=dict(
        batch=lambda g, s, i: draw(g, i["artifacts"], may=False))),
    "Marneus Calgar": dict(pri=.8, on=dict(
        batch=lambda g, s, i: i["tokens"] and draw(g, 1, may=False),
        main2=calgar_main)),
    "Nadier, Agent of the Duskenel": dict(pri=.5, on=dict(
        batch=nadier_batch, gone=lambda g, p, d: tokens(
            g, p.card.power + p.counters, 1, 1, "Elf"))),
    "Donatello, Way with Machines": dict(pri=.7, on=dict(batch=donatello)),
    "Caretaker's Talent": dict(pri=.7, on=dict(
        batch=talent_batch, main2=talent_main,
        pump=lambda g, s, p: 2 if s.level >= 3 and p.is_token
        and is_c(g, p) else 0)),
    "Cranial Plating": dict(pri=.6, on=dict(
        pre=equip(1), pump=plating, pump_power_only=True)),
    "Smothering Tithe": dict(pri=.8, on=dict(
        upkeep=lambda g, s: treasures(g, EN.tithe_treasures(g)))),
}

# ============================================================ KARLOV


def convocation_end(g, src):
    if gained(g) > 0:
        each(g, 1)
        if S(g)["turn"].get("paid"):
            tokens(g, 1, 1, 1, "Bat", flying=True)


def convocation_main(g, src):
    while (g.your_life > 25 and len(g.hand) < 7 and EN.draw_is_safe(g, 1)
           and pay(g, gen=1, B=1)):
        g.your_life -= 2
        S(g)["turn"]["paid"] = True
        draw(g)


def grow(k=None):
    def f(g, src, n):
        src.counters += int(n) if k is None else k
        fire()
    return f


def channeler_gone(g, p, died):
    h = best(g)
    if died and p.counters and h is not None:
        h.counters += p.counters


def angel_if(n):
    def f(g, src):
        if gained(g) >= n:
            angels(g, 1, vigilance=True)
    return f


def sunmare(g, src):
    if gained(g) > 0:
        tokens(g, 1, 5, 5, "Horse", indestructible=True)


def cleric_gain(g, src, n):
    if src.level >= 2:
        h = best(g)
        if h is not None:
            h.counters += 1
            fire()


def cleric_main(g, src):
    if src.level == 1 and pay(g, gen=3, W=1):
        src.level = 2
    elif src.level == 2 and yard(g, lambda c: c.is_creature) \
            and pay(g, gen=4, W=1):
        src.level = 3
        c = max(yard(g, lambda c: c.is_creature), key=rank)
        take(g.graveyard, c)
        put(g, c)
        gain(g, c.toughness)


def paragon(g, src, n):
    if n >= 1 and once(g, "paragon"):
        for p in creatures(g):
            p.counters += int(n)
        fire()


def promise_gain(g, src, n):
    h = host(g, src)
    if h is not None:
        h.counters += int(n)
        fire()


def aura_falls(g, src, *a):
    if host(g, src) is None and any(p is src for p in g.board):
        g.board.remove(src)
        g.graveyard.append(src.card)


def endurance(g, src):
    if g.your_life >= 50 and g.result is None:
        g.result = "win"
        fire()
        if g.m["turn_lethal"] == 99:
            g.m["turn_lethal"] = g.turn


def revenge(g, c):
    gain(g, g.your_life)
    if g.result is None and OPP.living(g):
        o = max(OPP.living(g), key=lambda o: o.life)
        one(g, -(-o.life // 2), o)


def perdition(g, src):
    v = S(g)["var"]
    if src.sick or src.tapped or v.get(id(src)):
        return
    o = max(OPP.living(g), key=lambda o: o.life, default=None)
    if o is not None and o.life >= 20:
        v[id(src)] = True
        src.tapped = True
        one(g, o.life - 13, o)


def axis(g, src):
    o = max(OPP.living(g), key=lambda o: o.life, default=None)
    if o is not None and o.life > g.your_life + 5:
        d = o.life - g.your_life
        one(g, d, o)
        gain(g, d)


def ocelot_sees(g, src, q):
    if q.is_token and is_c(g, q):
        S(g)["turn"].setdefault("new", []).append(q)


def ocelot_end(g, src):
    if gained(g) <= 0:
        return
    new = [q for q in S(g)["turn"].get("new", [])
           if any(p is q for p in g.board)]
    new += tokens(g, 1, 1, 1, "Cat")
    if len(g.board) >= 10 or S(g)["var"].get("blessed"):
        S(g)["var"]["blessed"] = True
        for q in new:
            tokens(g, 1, q.card.power, q.card.toughness,
                   q.card.name.replace(" token", ""), flying=q.card.flying,
                   lifelink=q.card.lifelink)


def ascension_mark(g, src, key, steps):
    v = S(g)["var"]
    was = v.get("asc")
    now = {id(o): o.life for o in g.opponents}
    if was is not None and src.level <= 3:
        if any(was.get(i, 0) - x >= 2 for i, x in now.items()):
            src.level += 1
            fire()
    v["asc"] = now


def ascension_deaths(g, src, o, n):
    if src.level > 3 and OPP.living(g):
        for _ in range(int(n)):
            one(g, 2, o if o in OPP.living(g) else None)
            gain(g, 2)


def deeds(g, src):
    if gained(g) >= 3:
        tokens(g, 1, 3, 3, "Angel", flying=True)


def niv(g, src, n):
    n = int(n)
    if (1 <= n and g.your_life - n >= 20 and len(g.hand) + n <= 8
            and EN.draw_is_safe(g, n)):
        g.your_life -= n
        draw(g, n)


KARLOV = {
    "Lunar Convocation": dict(pri=.7, on=dict(
        end=convocation_end, main2=convocation_main),
        gap="other life losses for the Bat: floor"),
    "Essence Channeler": dict(pri=.7, nokw=("Flying", "Vigilance"), on=dict(
        gain=grow(1), gone=channeler_gone),
        gap="flying and vigilance after a life loss: floor"),
    "Angelic Accord": dict(pri=.6, on=dict(end=angel_if(4)),
        gap="the pod's end steps: floor"),
    "Resplendent Angel": dict(pri=.7, nokw=("Lifelink",), on=dict(
        end=angel_if(5)), gap="the pod's end steps, her pump: floor"),
    "Crested Sunmare": dict(pri=.7, on=dict(end=sunmare),
        gap="the pod's end steps: floor; Horses keep indestructible: ceiling"),
    "Cleric Class": dict(pri=.8, on=dict(gainmod=lambda g, n: n + 1,
        gain=cleric_gain, main2=cleric_main)),
    "Nykthos Paragon": dict(pri=.6, on=dict(gain=paragon)),
    "Light of Promise": dict(pri=.6, on=dict(
        enter=lambda g, s: attach(g, s), gain=promise_gain, batch=aura_falls)),
    "Defiant Bloodlord": dict(pri=.5, on=dict(gain=lambda g, s, n: one(g, n))),
    "Test of Endurance": dict(pri=.6, on=dict(upkeep=endurance)),
    "Revival // Revenge": dict(pri=.5, cost={"gen": 4, "W": 1, "B": 1},
        on=dict(spell=revenge), gap="Revival's half: floor"),
    "Rhox Faithmender": dict(pri=.7, on=dict(gainmod=lambda g, n: 2 * n)),
    "Tree of Perdition": dict(pri=.7, tags=("defender",), nokw=("Defender",),
        on=dict(main=perdition), gap="one exchange only: floor"),
    "Axis of Mortality": dict(pri=.4, on=dict(upkeep=axis)),
    "Ocelot Pride": dict(pri=.7, on=dict(sees=ocelot_sees, end=ocelot_end)),
    "Bloodchief Ascension": dict(pri=.7, on=dict(
        upkeep=lambda g, s: ascension_mark(g, s, "u", 3),
        end=lambda g, s: ascension_mark(g, s, "e", 1),
        poddeaths=ascension_deaths),
        gap="spells into the pod's graveyards, two of the pod's end steps: floor"),
    "Excalibur II": dict(pri=.6, on=dict(gain=grow(1), pre=equip(3),
        pump=lambda g, s, p: s.counters if p is host(g, s) else 0)),
    "The Book of Exalted Deeds": dict(pri=.6, on=dict(end=deeds),
        gap="the can't-lose counter: floor"),
    "Niv-Mizzet, Ghost Counsel": dict(pri=.6, on=dict(gain=niv),
        gap="his {T} drain: floor"),
}

# ============================================================ LOREHOLD


def lh():
    from edhmc import lorehold
    return lorehold


def burn(g, n, all_=True):
    k = OPP.pod_size(g)
    if g.result is None and n > 0:
        fire()
        lh().deal_pod_damage(g, float(n * k if all_ else n), each=all_,
                             hits=k if all_ else 1, spell=False)


def on_is(f):
    def h(g, src, card):
        if card.types & IS:
            f(g, src)
    return h


def aria_enter(g, src):
    for o in OPP.living(g):
        o.life += 10


def aria_cast(g, src):
    src.level += 1
    burn(g, src.level - 1, all_=False)


def alchemist(g, src):
    if not src.sick:
        burn(g, 1)


def storm_copy(g, src):
    if not once(g, ("storm", g.m["spells_cast"])):
        return
    k = min(len(srcs(g)), 40)
    c = dataclasses.replace(src.card, haste=True)
    for _ in range(k):
        g.board.append(Permanent(card=c, sick=False, is_token=True))
    fire(k)


def storm_end(g, src):
    if src.is_token:
        g.board.remove(src)
        S(g)["seen"].pop(id(src), None)


def devils(g, src):
    pool = yard(g, lambda c: c.types & IS)
    if pool:
        c = pool[crn_randrange(g, "charmbreaker", len(pool))]
        take(g.graveyard, c)
        g.hand.append(c)
        fire()


def beacon_copy(g, src, card):
    if card.types & IS and once(g, "beacon"):
        fire()
        lh().apply_spell_effects(g, card, is_copy=True, was_cast=False)


def beacon_mana(g, src):
    g.treasures += 2
    S(g)["var"]["beacon"] = 2


def beacon_empty(g, src):
    k = S(g)["var"].pop("beacon", 0)
    g.treasures -= min(k, g.treasures)


def velomachus(g, src, attackers):
    if not any(p is src for p in attackers) or not g.library:
        return
    top = [g.library.pop() for _ in range(min(7, len(g.library)))]
    ok = [c for c in top if c.types & IS and c.free_mv <= g.power_of(src)
          and lh().pilot_may_cast(g, c)]
    pick = max(ok, key=rank, default=None)
    rest = [c for c in top if c is not pick]
    crn_shuffle(g, "velomachus", rest)
    g.library[:0] = rest
    if pick is not None:
        fire()
        lh().cast_free(g, pick)


def devotion(g, c):
    tokens(g, 5, 1, 1, "Human")


def devotion_yard(g):
    c = next((c for c in g.graveyard if c.name == Cur.name), None)
    if c is not None and pay(g, gen=7, W=2):
        take(g.graveyard, c)
        lh().on_cast_triggers(g, c)
        tokens(g, 10, 1, 1, "Human")


def titan(g, src, *a):
    if not a or any(p is src for p in a[0]):
        burn(g, 3, all_=False)


def impulsivity(g, src):
    best_ = lh().dawning_archaic_pick(g)
    if best_ is not None:
        take(g.graveyard, best_)
        fire()
        lh().cast_free(g, best_, exile=True)


def calamity(g, c):
    crn_shuffle(g, "calamity", g.library)
    out, total = [], 0.0
    while g.library and total <= 7:
        x = g.library.pop()
        out.append(x)
        total += x.free_mv
    if total > 13:
        return
    for x in sorted((x for x in out if not x.is_land), key=rank, reverse=True):
        if g.result is None and lh().pilot_may_cast(g, x):
            fire()
            lh().cast_free(g, x)


LOREHOLD = {
    "Solphim, Mayhem Dominus": dict(pri=.7, on=dict(burn_x=2),
        gap="damage to creatures: floor"),
    "Aria of Flame": dict(pri=.7, on=dict(enter=aria_enter, cast=on_is(aria_cast))),
    "Thermo-Alchemist": dict(pri=.7, tags=("defender",), on=dict(
        main=lambda g, s: once(g, ("ta", id(s))) and alchemist(g, s),
        cast=on_is(alchemist))),
    "Electrostatic Field": dict(pri=.7, tags=("defender",), on=dict(
        cast=on_is(lambda g, s: burn(g, 1)))),
    "Firebrand Archer": dict(pri=.7, on=dict(
        cast=lambda g, s, c: "Creature" not in c.types and burn(g, 1))),
    "Fiery Inscription": dict(pri=.7, on=dict(
        cast=on_is(lambda g, s: burn(g, 2))), gap="the Ring: floor"),
    "Rite of the Dragoncaller": dict(pri=.7, on=dict(
        cast=on_is(lambda g, s: tokens(g, 1, 5, 5, "Dragon", flying=True)))),
    "Stormsplitter": dict(pri=.7, on=dict(cast=on_is(storm_copy), end=storm_end)),
    "Young Pyromancer": dict(pri=.7, on=dict(
        cast=on_is(lambda g, s: tokens(g, 1, 1, 1, "Elemental")))),
    "Charmbreaker Devils": dict(pri=.6, on=dict(upkeep=devils,
        cast=on_is(lambda g, s: eot(g, s, 4)))),
    "Chandra, Hope's Beacon": dict(pri=.7, on=dict(firstcopy=beacon_copy,
        cast=lambda g, s, c: None, pre=beacon_mana, end=beacon_empty,
        enter=lambda g, s: setattr(s, "counters", 5)),
        gap="attacks on the walker: ceiling; -X and +1: floor"),
    "Velomachus Lorehold": dict(pri=.6, on=dict(attack=velomachus)),
    "Increasing Devotion": dict(pri=.6, on=dict(spell=devotion, yard=devotion_yard)),
    "Electro, Assaulting Battery": dict(pri=.8, on=dict(
        cast=on_is(lambda g, s: treasures(g, 1))),
        gap="the kept {R} is held as a Treasure: ceiling; X damage: floor"),
    "Inferno Titan": dict(pri=.6, on=dict(enter=titan, attack=titan),
        gap="the {R} pump: floor"),
    "Impulsivity": dict(pri=.6, on=dict(enter=impulsivity), gap="encore: floor"),
    "Dance with Calamity": dict(pri=.6, on=dict(spell=calamity)),
}

# ============================================================ AZUSA


def forests(g, n, src=None):
    got = []
    for _ in range(int(n)):
        c = next((c for c in g.library if c.name == "Forest"), None)
        if c is None:
            break
        take(g.library, c)
        g.make_permanent(c, tapped=True)
        got.append(c)
    if got:
        fire(len(got))
        g.searched()
        for c in got:
            g.land_entered(c, played=False)


def expedition(g, src, card):
    src.level += 1
    if src.level == 4 and any(p is src for p in g.board):
        g.board.remove(src)
        g.graveyard.append(src.card)
        forests(g, 2)


def manabond(g, src):
    lands = [c for c in g.hand if c.is_land]
    rest = [c for c in g.hand if not c.is_land]
    if lands and (len(rest) <= 1 or len(lands) >= 3 and len(rest) <= 2):
        for c in lands:
            take(g.hand, c)
            g.make_permanent(c, tapped=c.tapped)
        g.graveyard.extend(g.hand)
        g.hand.clear()
        fire(len(lands))
        for c in lands:
            g.land_entered(c, played=False)


def hydra(g, src):
    pool = [c for c in g.library if c.is_land]
    if pool:
        c = max(pool, key=g.land_rank)
        take(g.library, c)
        g.make_permanent(c, tapped=True)
        g.searched()
        fire()
        g.land_entered(c, played=False)


def lumra(g, src):
    mill(g, 4)
    lands = yard(g, lambda c: c.is_land)
    for c in lands:
        take(g.graveyard, c)
        g.make_permanent(c, tapped=True)
    fire(len(lands))
    for c in lands:
        g.land_entered(c, played=False)


def as_big(f):
    return lambda g, s, p: f(g) - 1 if p is s else 0


def lands_now(g):
    """`land_count`, kept while the board and the graveyard do not change
    size: it is asked by every power read."""
    key = (len(g.board), len(g.graveyard), g.turn)
    v = S(g)["var"]
    if v.get("lk") != key:
        v["lk"] = key
        v["ln"] = g.land_count()
        v["ly"] = v["ln"] + len(yard(g, lambda c: c.is_land))
    return v


def bond(g, src, q):
    if is_c(g, q) and not q.card.is_land and g.power_of(q) >= 3:
        draw(g, 1, may=False)


def tifa(g, src, card):
    eot(g, src, g.power_of(src))
    fire()


def cub(g, src, card):
    t = S(g)["turn"]
    t["cub"] = t.get("cub", 0) + 1
    h = best(g)
    if h is None:
        return
    fire()
    if t["cub"] == 2:
        big = max(creatures(g), key=lambda p: p.counters)
        big.counters *= 2
    else:
        h.counters += 1


def baru(g, src, card):
    from edhmc.azusa import is_forest
    if is_forest(card):
        fire()
        for p in creatures(g):
            if p.is_token or p.card.cost.get("G"):
                eot(g, p, 1)


def zopandrel(g, src):
    pool = creatures(g)
    fire(len(pool))
    for p, k in [(p, g.power_of(p)) for p in pool]:
        eot(g, p, k)


def bounty(g, src, card):
    if "Creature" in card.types:
        tokens(g, 1, 3, 3, "Beast")
    else:
        h = best(g)
        if h is not None:
            h.counters += 3
            fire()


def lives_double(g, old, n, p, t, sub, a, k):
    fire(n)
    return old(g, n, p, t, sub, *a, **k)


AZUSA = {
    "Boundless Realms": dict(pri=.5, on=dict(
        spell=lambda g, c: forests(g, g.land_count()))),
    "Multani, Yavimaya's Avatar": dict(pri=.6, pt=(1, 1), on=dict(pump=as_big(
        lambda g: lands_now(g)["ly"])),
        gap="his return from the graveyard: floor"),
    "Ulvenwald Hydra": dict(pri=.6, pt=(1, 1), on=dict(
        pump=as_big(lambda g: lands_now(g)["ln"]), enter=hydra)),
    "Elemental Bond": dict(pri=.7, on=dict(sees=bond)),
    "Khalni Heart Expedition": dict(pri=.8, on=dict(land=expedition)),
    "Manabond": dict(pri=.6, on=dict(end=manabond)),
    "Sporemound": dict(pri=.6, on=dict(
        land=lambda g, s, c: tokens(g, 1, 1, 1, "Saproling"))),
    "Undergrowth Champion": dict(pri=.7, on=dict(
        land=lambda g, s, c: grow(1)(g, s, 1)), gap="damage prevention: floor"),
    "Parallel Lives": dict(pri=.7, on=dict(tokmod=lives_double)),
    "Lumra, Bellow of the Woods": dict(pri=.7, pt=(1, 1), on=dict(
        pump=as_big(lambda g: lands_now(g)["ln"]), enter=lumra)),
    "Icetill Explorer": dict(pri=.8, on=dict(drops=1, yard_lands=True,
        land=lambda g, s, c: (mill(g, 1), fire())),
        gap="the drop counts from the next land step: floor"),
    "Primeval Bounty": dict(pri=.6, on=dict(cast=bounty,
        land=lambda g, s, c: gain(g, 3))),
    "Tifa Lockhart": dict(pri=.7, on=dict(land=tifa, pump_power_only=True)),
    "Scythecat Cub": dict(pri=.7, on=dict(land=cub)),
    "Baru, Fist of Krosa": dict(pri=.6, on=dict(land=baru),
        gap="trample for the team: floor"),
    "Eusocial Engineering": dict(pri=.7, on=dict(
        land=lambda g, s, c: tokens(g, 1, 2, 2, "Robot", artifact=True)),
        gap="warp: floor"),
    "Zopandrel, Hunger Dominus": dict(pri=.6, on=dict(combat=zopandrel)),
}

# ============================================================ THE DATHON LIST


def sg():
    from edhmc import saga
    return saga


def warcaller(g, src, attackers):
    from edhmc import sagas as SG
    if any(p is src for p in attackers):
        pool = [s for s in SG.sagas(g) if g.proliferate_takes(s)]
        if pool:
            fire()
            SG.put_lore(g, max(pool, key=lambda s: s.card.mv), 1)


def prolif(g, k=1):
    for _ in range(k):
        if g.result is None:
            fire()
            g.proliferate()


def engine_main(g, src):
    if not src.tapped and (g.creatures() or g.lore) and pay(g, gen=4):
        src.tapped = True
        prolif(g, 2)


def engine_enter(g, src):
    o = max(OPP.living(g), key=lambda o: o.creatures, default=None)
    if o is not None:
        OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 1)


def resonator(g, src, perm, n):
    fn = sg().CHAPTERS[perm.card.name][n]
    if (fn is None or fn in sg().NO_COPY or src.tapped or perm.card.mv < 4
            or not g.draws_ok(sg().chapter_draws(g, perm.card, n))):
        return
    # The copy never costs the turn's spell (round 1 paid it first, and the
    # card measured below a blank: §0z314's misplay).
    m = spare(g)
    if m - 2 < max((c.mv for c in g.hand if not c.is_land and c.mv <= m),
                   default=0):
        return
    if pay(g, gen=2):
        src.tapped = True
        fn(g, perm)


def terra(g, src):
    got = [c for c in mill(g, 5) if "Enchantment" in c.types]
    if got:
        c = max(got, key=rank)
        take(g.graveyard, c)
        g.hand.append(c)
        fire()


def bird_hits(g, src, attackers, lost):
    if any(p is src for p in g.hits_now):
        prolif(g)


def gambit(g, c):
    g.your_life -= 2
    draw(g, 2, may=False)
    prolif(g)


def hulk_chapters(m):
    def two(g, s):
        m._counters(3)(g, s)

    def one_(g, s):
        S(g)["var"]["free"] = g.turn

    def three(g, s):
        h = g.best_creature()
        if h is not None:
            fire()
            eot(g, h, g.power_of(h))
    return {1: one_, 2: two, 3: three}


def hulk_cost(g, card):
    if (S(g)["var"].get("free") == g.turn and "Creature" in card.types
            and (card.cost.get("R") or card.cost.get("G"))):
        return {}
    return None


def hulk_cast(g, src, card):
    if "Creature" in card.types and (card.cost.get("R") or card.cost.get("G")):
        if S(g)["var"].pop("free", None) == g.turn:
            fire()


def cave_chapters(m):
    ally = m.tok("Ally token", 1, 1)
    return {1: m._tokens(ally, 2),
            2: lambda g, s: g.fetch_land(
                lambda c: c.name == "Mountain", to="hand"),
            3: lambda g, s: g.earthbend(3)}


def same(name):
    return lambda m: m.CHAPTERS[name]


def blind(n):
    return lambda m: {k: m._blind for k in range(1, n + 1)}


def twice_not_turn(g, k):
    """Doubling Season: not 714.3c's turn-based counter."""
    import sys as _s
    f = _s._getframe(2)
    if f.f_code.co_name == "precombat_main" or \
            f.f_back.f_code.co_name in ("precombat_main", "plan_triggers"):
        return k
    fire()
    return 2 * k


def twice(g, k):
    fire()
    return 2 * k


DATHON = {
    "Long List of the Ents": dict(pri=.8, chapters=blind(6),
        SAGA=[(k, "Note a creature type.") for k in range(1, 7)],
        gap="its +1/+1 counters: floor"),
    "Fall of Gil-galad": dict(pri=.7, chapters=same("Fall of Gil-galad"),
        gap="III's fight: floor"),
    "The Cave of Two Lovers": dict(pri=.6, chapters=cave_chapters,
        SAGA=[(1, "Create two 1/1 white Ally creature tokens."),
              (2, "Search your library for a Mountain or Cave card."),
              (3, "Earthbend 3.")]),
    "The First Tyrannic War": dict(pri=.7, chapters=same("The First Tyrannic War")),
    "The Apprentice's Folly": dict(pri=.7, chapters=same("The Apprentice's Folly")),
    "The Hunger Tide Rises": dict(pri=.7, chapters=same("The Hunger Tide Rises")),
    "The Huntsman's Redemption": dict(pri=.7,
        chapters=same("The Huntsman's Redemption")),
    "Summon: Fat Chocobo": dict(pri=.6, nokw=("Trample",),
        chapters=same("Summon: Fat Chocobo")),
    "World War Hulk": dict(pri=.6, chapters=hulk_chapters,
        on=dict(costmod=hulk_cost, cast=hulk_cast),
        SAGA=[(1, "The next red or green creature spell is free."),
              (2, "Put three +1/+1 counters on target creature you control."),
              (3, "Double its power and toughness.")]),
    "Keldon Warcaller": dict(pri=.7, on=dict(attack=warcaller)),
    # In the engine already (the first Dathon draft's), so no handler.
    "Flux Channeler": dict(pri=.8),
    "Inexorable Tide": dict(pri=.7),
    "Contagion Engine": dict(pri=.5, on=dict(enter=engine_enter, main2=engine_main)),
    "Doubling Season": dict(pri=.7, on=dict(loremod=twice_not_turn,
        counters_x=True, tokens_x=True)),
    "Vorinclex, Monstrous Raider": dict(pri=.7, on=dict(
        loremod=twice, counters_x=True)),
    "Strionic Resonator": dict(pri=.6, on=dict(chapter=resonator)),
    "Terra, Magical Adept": dict(pri=.7, on=dict(enter=terra),
        pt=(4, 2), gap="Trance's other side: floor"),
    "Thrummingbird": dict(pri=.7),
    "Tezzeret's Gambit": dict(pri=.7, cost={"gen": 3}, on=dict(spell=gambit)),
}

# ============================================================ SHILGENGAR


def yc(g):
    return yard(g, lambda c: c.is_creature)


def raise_best(g, tapped=False, ok=lambda c: True):
    pool = [c for c in yc(g) if ok(c)]
    if not pool:
        return None
    c = max(pool, key=lambda c: (c.free_mv, c.priority))
    take(g.graveyard, c)
    return put(g, c, tapped)


def guide_enter(g, src):
    S(g)["var"][("echo", id(src))] = True
    raise_best(g, ok=lambda c: c.name != Cur.name)


def guide_echo(g, src):
    if S(g)["var"].pop(("echo", id(src)), None):
        die(g, src)


def destiny_dmg(g, src, attackers, lost):
    tot = 0
    for o, k in lost:
        tot += k
        if o.alive and o.life > 0:
            o.life += k
    if tot:
        gain(g, tot)
    if any(p is src for p in attackers) and lost:
        S(g)["turn"]["hit"] = max(lost, key=lambda t: t[0].life)[0]


def destiny_end(g, src):
    o = S(g)["turn"].get("hit")
    if o is not None and o in OPP.living(g) \
            and g.your_life >= g.cfg.get("starting_life", 40) + 15:
        one(g, o.life, o)


def starnheim_hand(g):
    v = S(g)["var"]
    c = v.get("foretold")
    if c is not None and v["foretold_on"] == g.turn:
        return                              # 702.143a: on a later turn
    if c is not None:
        x = (spare(g) - 1) // 2
        if x >= 2 and pay(g, gen=2 * x, W=1):
            v["foretold"] = None
            if not OPP.countered(g, c, g.spells_this_turn):
                S(g)["spells"].clear()
                angels(g, x, vigilance=True)
            g.graveyard.append(c)
        return
    c = next((c for c in g.hand if c.name == Cur.name), None)
    if c is not None and pay(g, gen=2):
        take(g.hand, c)
        v["foretold"], v["foretold_on"] = c, g.turn


def cavalry(g, src):
    n = len(creatures(g))
    for p in creatures(g):
        eot(g, p, n)
    fly_all(g)
    fire(n)


def gate(ok):
    """Keep the card in hand while it would do nothing."""
    def hide(g):
        v = S(g)["var"]
        c = next((c for c in g.hand if c.name == Cur.name), None)
        if c is not None and not ok(g):
            take(g.hand, c)
            v["hid"] = c
    return hide


def unhide(g, *a):
    c = S(g)["var"].pop("hid", None)
    if c is not None:
        g.hand.append(c)


def victims(g):
    pool = [p for p in creatures(g) if p.card is not g.commander]
    return sorted(pool, key=lambda p: (not p.is_token, g.power_of(p)))


def victimize(g, c):
    v = victims(g)
    if v and yc(g):
        die(g, v[0])
        raise_best(g, tapped=True, ok=lambda c: c is not v[0].card)
        raise_best(g, tapped=True, ok=lambda c: c is not v[0].card)


def reanimate(g, c):
    pool = [c for c in yc(g) if c.mv < g.your_life - 8]
    if pool:
        p = raise_best(g, ok=lambda c: c in pool)
        if p is not None:
            g.your_life -= p.card.mv


def dies_drain(n, gn, incl=False, single=False):
    def f(g, src, q, died):
        if died and q.card.is_creature and (incl or q is not src):
            (one if single else each)(g, n)
            gain(g, gn)
    return f


def souls_pod(g, src, o, n):
    k = min(int(n), max(0, 8 - len(g.hand)))
    draw(g, k)


def servos(g, src):
    tokens(g, 2, 1, 1, "Servo", artifact=True)


def court(g, src):
    if g.monarch:
        angels(g, 1)
    else:
        g.make_spirit_tokens(1)
        fire()


def prophet(g, src):
    if len(g.board) >= 10 and g.library:
        c = g.library[-1]
        draw(g, 1, may=False)
        k = len(OPP.living(g))
        if c.mv:
            each(g, c.mv)
            gain(g, c.mv)


def indemnity(g, src):
    pool = yard(g, lambda c: c.is_permanent and not c.is_land
                and c.free_mv <= 4)
    if pool:
        c = max(pool, key=rank)
        take(g.graveyard, c)
        put(g, c)


def aberration(g, src):
    small = [p for p in creatures(g) if p is not src and (
        p.card.power <= 1 or p.card.toughness <= 1)
        and p.card is not g.commander and p.card.name not in (
            "Blood Artist", "Zulaport Cutthroat")]
    for p in small:
        die(g, p)
    angels(g, len(small), vigilance=True)


def linvala(g, src):
    ops = OPP.living(g)
    if any(o.life > g.your_life for o in ops):
        gain(g, 5)
    if any(o.creatures > len(creatures(g)) for o in ops):
        angels(g, 1)


SHILGENGAR = {
    "Karmic Guide": dict(pri=.7, on=dict(hand=gate(yc), yard=unhide,
        enter=guide_enter, upkeep=guide_echo),
        gap="echo is never paid; protection from black: floor"),
    "Angel of Destiny": dict(pri=.6, on=dict(dmg=destiny_dmg, end=destiny_end)),
    "Valkyrie Harbinger": dict(pri=.6, on=dict(end=angel_if(4)),
        gap="the pod's end steps: floor"),
    "Starnheim Unleashed": dict(pri=.6, on=dict(hand=starnheim_hand,
        spell=lambda g, c: angels(g, 1, vigilance=True))),
    "Moonshaker Cavalry": dict(pri=.6, on=dict(enter=cavalry)),
    "Victimize": dict(pri=.6, on=dict(hand=gate(
        lambda g: len(yc(g)) >= 2 and victims(g)), spell=victimize,
        main2=None, yard=unhide)),
    "Reanimate": dict(pri=.6, on=dict(hand=gate(
        lambda g: any(c.mv >= 4 and c.mv < g.your_life - 8 for c in yc(g))),
        spell=reanimate, yard=unhide), gap="the pod's graveyards: floor"),
    "Cruel Celebrant": dict(pri=.7, on=dict(left=dies_drain(1, 1, True))),
    "Harvester of Souls": dict(pri=.6, on=dict(
        left=lambda g, s, q, d: d and not q.is_token and q is not s
        and q.card.is_creature and draw(g), poddeaths=souls_pod),
        gap="the pod's tokens count as nontoken: ceiling"),
    "Angel of Invention": dict(pri=.7, on=dict(enter=servos,
        pump=lambda g, s, p: 1 if p is not s and is_c(g, p) else 0)),
    "Court of Grace": dict(pri=.6, on=dict(
        enter=lambda g, s: OPP.become_monarch(g), upkeep=court)),
    "Twilight Prophet": dict(pri=.7, on=dict(upkeep=prophet)),
    "Vein Ripper": dict(pri=.6, on=dict(
        left=dies_drain(2, 2, True, single=True),
        poddeaths=lambda g, s, o, n: [(one(g, 2), gain(g, 2))
                                      for _ in range(int(n))]),
        gap="ward: floor"),
    "Angel of Indemnity": dict(pri=.6, on=dict(enter=indemnity),
        gap="encore: floor"),
    "Angelic Accord": dict(pri=.6, on=dict(end=angel_if(4)),
        gap="the pod's end steps: floor"),
    "Angelic Aberration": dict(pri=.5, on=dict(enter=aberration)),
    "Linvala, the Preserver": dict(pri=.6, on=dict(enter=linvala)),
}

# ============================================================ RENDMAW


def with_counters(n):
    return lambda g, s: setattr(s, "counters", s.counters + n)


def hangar_main(g, src):
    if not src.tapped and not src.sick and pay(g, gen=1):
        src.tapped = True
        src.counters += 1


def hangar_gone(g, p, died):
    if died:
        tokens(g, p.counters, 1, 1, "Thopter", artifact=True, flying=True)


def ballista_main(g, src):
    if pay(g, gen=4):
        src.counters += 1
    o = min(OPP.living(g), key=lambda o: o.life, default=None)
    if o is not None and 0 < o.life <= src.counters:
        k = int(-(-o.life // 1))
        src.counters -= k
        one(g, k, o)


def weaver_main(g, src):
    pool = yard(g, lambda c: not c.is_land)
    if pool and len(g.hand) <= 3 and pay(g, gen=1, B=1, G=1):
        g.board.remove(src)
        S(g)["seen"].pop(id(src), None)
        c = max(pool, key=rank)
        take(g.graveyard, c)
        g.hand.append(c)


def shrink(g, src, *a):
    if a and "Enchantment" not in a[0].card.types:
        return
    fire()
    for o in OPP.living(g):
        OPP.kill_pod_bodies(g, o, lambda b: b.toughness <= 1)


def archer(g, src, q, died):
    if died and q is not src and q.card.is_creature:
        each(g, 1)


def reclaim(g, src, q, died):
    if died and q.card.is_creature:
        gain(g, 1)
        draw(g, 1, may=False)


def kokusho(g, p, died):
    if died:
        gain(g, 5 * len(OPP.living(g)))
        each(g, 5)


def sphere_attack(g, src, attackers):
    myr = [p for p in g.board if "Myr" in p.card.name and not p.tapped
           and is_c(g, p) and not any(q is p for q in attackers)]
    if any(p is src for p in attackers) and myr:
        for p in myr:
            p.tapped = True
        eot(g, src, len(myr))
        one(g, len(myr))


def chatter(g, old, n, p, t, sub, a, k):
    if sub == "Squirrel":
        return []
    fire(n)
    return old(g, n, 1, 1, "Squirrel")


BLACK_T = ("Bird", "Zombie", "Snake", "Worm", "Rat", "Insect", "Faerie")
GREEN_T = ("Insect", "Saproling", "Squirrel", "Spider", "Beast", "Worm",
           "Elf")


def liege(g, src, p):
    if p is src or not is_c(g, p):
        return 0
    if p.is_token:
        n = p.card.name
        return (any(x in n for x in BLACK_T) + any(x in n for x in GREEN_T))
    return bool(p.card.cost.get("B")) + bool(p.card.cost.get("G"))


def balemurk(g, src, *a):
    if a and not any(p is src for p in a[0]):
        return
    mill(g, 4)
    pool = yard(g, lambda c: c.name != Cur.name and "Overlord" not in c.name
                and c.types & {"Creature", "Planeswalker"})
    if pool:
        c = max(pool, key=rank)
        take(g.graveyard, c)
        g.hand.append(c)
        fire()


def triad(g, src):
    src.impending = 0 if len(g.graveyard) >= 8 else 10 ** 6


def triad_tap(g, src):
    if src.tapped and once(g, ("triad", id(src))):
        mill(g, 1)
    triad(g, src)


def findbroker(g, src):
    pool = yard(g, lambda c: c.is_permanent and not c.is_land)
    if pool:
        c = max(pool, key=rank)
        take(g.graveyard, c)
        g.hand.append(c)
        fire()


def guardian(g, src, q):
    if "Enchantment" in q.card.types:
        each(g, 1)


RENDMAW = {
    "Hangarback Walker": dict(pri=.6, cost={"gen": 4}, on=dict(
        enter=with_counters(2), main2=hangar_main, gone=hangar_gone),
        gap="always cast for X=2: floor"),
    "Walking Ballista": dict(pri=.6, cost={"gen": 4}, on=dict(
        enter=with_counters(2), main2=ballista_main,
        gone=lambda g, p, d: d and one(g, p.counters)),
        gap="always cast for X=2; pings no creature: floor"),
    "Nyx Weaver": dict(pri=.6, on=dict(
        upkeep=lambda g, s: (mill(g, 2) if len(g.library) > 25 else None),
        main2=weaver_main), gap="its mill stops at 25 cards: ceiling"),
    "Nighthowler": dict(pri=.6, pt=(1, 1), on=dict(pump=as_big(
        lambda g: len(yc(g)))), gap="bestow, the pod's graveyards: floor"),
    "Doomwake Giant": dict(pri=.6, on=dict(enter=shrink, sees=shrink)),
    "Poison-Tip Archer": dict(pri=.7, on=dict(left=archer,
        poddeaths=lambda g, s, o, n: each(g, int(n)))),
    "Moldervine Reclamation": dict(pri=.7, on=dict(left=reclaim)),
    "Kokusho, the Evening Star": dict(pri=.6, on=dict(gone=kokusho)),
    "Myr Battlesphere": dict(pri=.6, on=dict(enter=lambda g, s: tokens(
        g, 4, 1, 1, "Myr", artifact=True), attack=sphere_attack)),
    "Chatterfang, Squirrel General": dict(pri=.8, on=dict(tokmod=chatter),
        gap="Treasures, the sacrifice, forestwalk: floor"),
    "Creakwood Liege": dict(pri=.8, hybrid="BGB", on=dict(pump=liege,
        upkeep=lambda g, s: tokens(g, 1, 1, 1, "Worm"))),
    "Overlord of the Balemurk": dict(pri=.7,
        fields=dict(alt_costs=(({"gen": 1, "B": 1}, "impending"),)),
        on=dict(enter=balemurk, attack=balemurk),
        gap="impending one turn short: ceiling"),
    "Psychosis Crawler": dict(pri=.6, pt=(1, 1), on=dict(
        draw=lambda g, s, n: each(g, n), pump=as_big(lambda g: len(g.hand)))),
    "Memnite": dict(pri=.9),
    "Shield Sphere": dict(pri=.9, tags=("defender",),
        gap="its shrinking when it blocks: ceiling"),
    "The Warring Triad": dict(pri=.8, nokw=("Haste",),
        fields=dict(mana_ability=(1, frozenset("BG"))),
        on=dict(enter=triad, upkeep=triad, main2=triad_tap)),
    "Grim Guardian": dict(pri=.6, on=dict(enter=lambda g, s: each(g, 1),
                                          sees=guardian)),
    "Golgari Findbroker": dict(pri=.6, on=dict(enter=findbroker)),
}

CARDS = {"house": HOUSE, "tivit": TIVIT, "karlov": KARLOV,
         "lorehold": LOREHOLD, "azusa": AZUSA, "dathonlist": DATHON,
         "shilgengar": SHILGENGAR, "rendmaw": RENDMAW}
for _d in CARDS.values():
    for _s in _d.values():
        _s["on"] = {k: v for k, v in _s.get("on", {}).items() if v}

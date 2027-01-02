"""CARDS MORE THAN ONE OF YOUR DECKS PLAYS, ONCE (§0z402).

Two engines that each wrote a card wrote two cards: one Phyrexian Arena
counted its life and the other did not, one Black Market Connections took the
2-life card at any life total and the other a Treasure, one Idol of Oblivion
heard the tokens of an opponent's turn. What the card does is here; an engine
says only WHEN in its turn it asks, and a list what its pilot wants, by a knob.

    phyrexian_arena(g)     your upkeep
    black_market(g)        the beginning of your first main phase
    idol_step(g)           Idol of Oblivion's card: wherever a token may have
                           been made and nothing is mid-loop over the hand, an
                           opponent's end step included
    idol_eldrazi(g)        its {8}, on mana nothing else wants
    treasure_vault(g)      its {X}{X}, likewise
    tax_treasures(g, kind) Smothering Tithe and Monologue Tax, as it is owed
    study(g, kind)         Rhystic Study and Mystic Remora, likewise
    massacre_wurm(g, o, n), revel(g, n)   creatures of an opponent's died
    revel_wins(g, have)    Revel in Riches, first thing in your upkeep
    thune(g)               you gained life
    act_discount(g)        Blasphemous Act's cost

Equipment, Auras and blinks are `attach`, keywords `keywords`, and the lands
and the cards written shared from the start `engine`.
`tools.text_check.apart` lists every card line two decks still play in two
places, each with its reason.
"""
from edhmc import effects as FX
from edhmc import opponents as OPP


def phyrexian_arena(g) -> None:
    """"At the beginning of your upkeep, you draw a card and you lose 1
    life.\""""
    for _ in range(g.count("Phyrexian Arena")):
        g.draw(1)
        lose(g, 1)
        g.m["arena_draws"] += 1


def lose(g, n) -> None:
    """You lose `n` life to a card of your own: no damage, and no payment."""
    g.your_life -= n
    g.m["life_lost_to_own_cards"] += n


# Black Market Connections' modes in the order the pilot wants them: the life
# each costs.
MODES = (("draw", 2), ("treasure", 1), ("mercenary", 3))


def black_market(g) -> None:
    """BLACK MARKET CONNECTIONS: "At the beginning of your first main phase,
    choose one or more -- Sell Contraband: create a Treasure token, you lose 1
    life. Buy Information: draw a card, you lose 2 life. Hire a Mercenary:
    create a 3/2 colorless Shapeshifter creature token with changeling, you
    lose 3 life."

    THE POLICY: the card, the Treasure, the body, each while it leaves you
    `bmc_floor` (20) life; where none does, `bmc_forced` ("treasure"), the one
    the text makes you take. Never the life that loses the game while a cheaper
    mode would not."""
    floor = g.cfg.get("bmc_floor", 20)
    for _ in range(g.count("Black Market Connections")):
        g.m["bmc_turns"] += 1
        left, take = g.your_life, []
        for mode, life in MODES:
            if left - life >= floor and (mode != "draw" or g.draws_ok(1)):
                take.append((mode, life))
                left -= life
        if not take:
            forced = g.cfg.get("bmc_forced", "treasure")
            if g.your_life <= 2 or not g.draws_ok(1):
                forced = "treasure"
            take = [(m, n) for m, n in MODES if m == forced]
            g.m["bmc_forced"] += 1
        for mode, life in take:
            lose(g, life)
            if mode == "draw":
                g.draw(1)
            elif mode == "treasure":
                FX.treasures(g, 1)
            else:
                FX.tokens(g, 1, 3, 2, "Shapeshifter",
                          tags=("angel", "cleric", "changeling"))
            g.m["bmc_" + mode] += 1


def idol_step(g) -> None:
    """IDOL OF OBLIVION: "{T}: Draw a card. Activate only if you created a
    token this turn." (§0z399.) It TAPS, so once per untap step, on whichever
    turn makes the first token: the pod's too. A "may": not past the library's
    last cards (`draws_ok`)."""
    if not g.made_token_this_turn or g.result is not None:
        return
    for p in g.board:
        if p.card.name == "Idol of Oblivion" and not p.tapped \
                and g.draws_ok(1):
            p.tapped = True
            g.draw(1)
            g.m["idol_draws"] += 1


def idol_eldrazi(g) -> None:
    """IDOL OF OBLIVION: "{8}, {T}, Sacrifice this artifact: Create a 10/10
    colorless Eldrazi creature token." (§0z400.) On eight mana nothing else
    used, no Treasure among it."""
    for p in [p for p in g.board if p.card.name == "Idol of Oblivion"]:
        if p.tapped or g.result is not None or g.spare_mana(p) < 8 \
                or not g.tapped_ability(p, {"gen": 8}):
            continue
        OPP.destroy(g, p)
        FX.tokens(g, 1, 10, 10, "Eldrazi")
        g.m["idol_eldrazi"] += 1


def treasure_vault(g) -> None:
    """TREASURE VAULT: "{X}{X}, {T}, Sacrifice this land: Create X Treasure
    tokens." (§0z68.)

    THE POLICY: with the mana you did not use, the largest X it pays, if that
    makes `vault_min_treasures` (4) AFTER your token doublers and you have
    `vault_lands` (7) lands out. Undoubled it is 2X mana and a land for X mana
    later, a bad trade but for a big next turn. No Treasure pays for it, nor
    the Vault's own {C}: the {T} is part of the cost."""
    for p in [p for p in g.board if p.card.name == "Treasure Vault"]:
        if p.tapped or g.result is not None \
                or sum(1 for q in g.board if q.card.is_land) \
                < g.cfg.get("vault_lands", 7):
            continue
        x = g.spare_mana(p) // 2
        if x <= 0 or x * g.token_multiplier() \
                < g.cfg.get("vault_min_treasures", 4) \
                or not g.tapped_ability(p, {"gen": 2 * x}):
            continue
        OPP.destroy(g, p)
        FX.treasures(g, x)
        g.m["vault_activations"] += 1
        g.m["vault_x"] += x


# ---- what the pod did --------------------------------------------------------

def tax_treasures(g, kind) -> int:
    """SMOTHERING TITHE ("tithe"): "Whenever an opponent draws a card, that
    player may pay {2}. If the player doesn't, you create a Treasure token."
    MONOLOGUE TAX ("monologue"): "Whenever an opponent casts their second
    spell each turn, you create a Treasure token." There as soon as it is
    owed, so an engine's `collect_tax` asks."""
    n = OPP.take_owed(g, kind)
    if n:
        FX.treasures(g, n)
        g.m[f"{kind}_treasures"] += n
    return n


def study(g, kind) -> None:
    """RHYSTIC STUDY ("rhystic"): "Whenever an opponent casts a spell, you may
    draw a card unless that player pays {1}." MYSTIC REMORA ("remora"): "a
    noncreature spell ... unless that player pays {4}." As it is owed, and
    not into an empty library (§0z42)."""
    for _ in range(OPP.take_owed(g, kind)):
        if g.result is not None or not g.draws_ok(1):
            break
        g.draw(1)
        g.m[f"{kind}_draws"] += 1


def massacre_wurm(g, o, n) -> None:
    """"Whenever a creature an opponent controls dies, that player loses 2
    life." A Wurm still entering (`g.etb_source`) sees what it killed."""
    src = getattr(g, "etb_source", None)
    wurms = g.count("Massacre Wurm") + (
        src is not None and src.name == "Massacre Wurm"
        and not any(p.card is src for p in g.board))
    if wurms and o.alive:
        dealt = OPP.damage_single(g, 2.0 * n * wurms, target=o)
        g.m["damage"] += dealt
        g.m["drain_damage"] += dealt
        g.m["wurm_drains"] += n * wurms


def revel(g, n) -> None:
    """REVEL IN RICHES: "Whenever a creature an opponent controls dies,
    create a Treasure token.\""""
    k = int(n) * g.count("Revel in Riches")
    if k:
        g.m["revel_treasures"] += FX.treasures(g, k)      # before doublers


def revel_wins(g, have) -> bool:
    """"At the beginning of your upkeep, if you control ten or more
    Treasures, you win the game." Asked first: a Treasure the same upkeep
    makes is too late (603.4)."""
    return g.result is None and have >= 10 and g.has("Revel in Riches")


# ---- you ---------------------------------------------------------------------

def thune(g) -> None:
    """ARCHANGEL OF THUNE: "Whenever you gain life, put a +1/+1 counter on
    each creature you control." A Vehicle crewed, a land animated: what is a
    creature now."""
    for p in g.board:
        if OPP.is_creature_now(g, p):
            p.counters += 1


def act_discount(g) -> int:
    """BLASPHEMOUS ACT: "This spell costs {1} less to cast for each creature
    on the battlefield." The pod's too."""
    return (sum(OPP.is_creature_now(g, p) for p in g.board)
            + OPP.pod_creatures(g))

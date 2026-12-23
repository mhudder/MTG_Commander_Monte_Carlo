"""TIMESIFTER, and turns out of order (§0z364).

"At the beginning of each upkeep, each player exiles the top card of their
library. The player who exiled the card with the greatest mana value takes an
extra turn after this one. If two or more players' cards are tied for greatest,
the tied players repeat this process until the tie is broken." (Scryfall,
2026-12-23; its rulings: a land's mana value is 0, a player who exiles nothing
takes no turn, and the player whose turn was next has it once Timesifter is
gone and the extra turns are over.)

So while it stays, no turn is anybody's by right: every turn makes the next.

THE ROUND STANDS STILL MEANWHILE. An extra turn is taken right after the one
that made it, the latest made first (500.7): `after_turn` is asked at the end of
each turn of the round, yours and each opponent's, and plays what is owed before
the next seat. An opponent's is a whole turn, one more for its clock and its
mana (`Opponent.ahead`); yours does not move the pod's clock (§0z86). When
nothing is owed the round goes on where it was, which is the last ruling.

THE PILOT (`timesifter_setup`): with the trigger on the stack, a card put on top
of your library is a bid. Sensei's Divining Top puts the dearest of three there.
Scroll Rack swaps, and Penance puts, the dearest card of the hand there if its
mana value is `timesifter_bid` or more: a turn is worth more than most cards.

AN ENGINE has it by calling `upkeep` at the beginning of each upkeep. Lorehold
does. The pod's lists have none.
"""
import edhmc.opponents as OPP

NAME = "Timesifter"
YOU = -1
MOST_TURNS = 60             # in one round: a guard, counted when it bites


def upkeep(g) -> None:
    """The beginning of an upkeep, anybody's: once for each Timesifter."""
    if any(o.deck is None for o in g.opponents):
        return                             # the old pod has no libraries
    for _ in range(sum(p.card.name == NAME for p in g.board)):
        g.m["timesifter_triggers"] += 1
        bid(g)
        seat = contest(g)
        if seat is None:
            continue
        g.turns_owed = g.turns_owed + (seat,)
        g.m["timesifter_yours" if seat == YOU else "timesifter_theirs"] += 1


def contest(g):
    """Who takes the turn: `YOU`, a seat, or None."""
    players = [YOU] + [i for i, o in enumerate(g.opponents) if o.alive]
    while players:
        shown = {}
        for p in players:
            card = exile_top(g, p)
            if card is not None:
                shown[p] = 0 if is_land(card) else card.mv
        if not shown:
            return None
        most = max(shown.values())
        players = [p for p, mv in shown.items() if mv == most]
        if len(players) == 1:
            return players[0]
        g.m["timesifter_ties"] += 1
    return None


def is_land(card) -> bool:
    return card.is_land if hasattr(card, "is_land") else card.kind == "land"


def exile_top(g, p):
    if p != YOU:
        library = g.opponents[p].deck.library
        return library.pop(0) if library else None
    if not g.library:
        return None
    g.m["timesifter_exiled"] += 1
    return g.library.pop()


# --------------------------------------------------------------------------
# Your bid
# --------------------------------------------------------------------------
def pay_one(g) -> bool:
    """{1}, from what floats through the pod's turns, or on your own turn."""
    if g.float_mana >= 1:
        g.float_mana -= 1
        return True
    if getattr(g, "pod_seat", None) is not None:
        return False
    from edhmc.engine import can_pay
    units = g.available_mana()
    idx = can_pay({"gen": 1}, units)
    if idx is None:
        return False
    g.pay_from({"gen": 1}, units, idx)
    return True


def bid(g) -> None:
    if not g.cfg.get("timesifter_setup", True) or not g.library:
        return
    def worth(c):
        return 0 if c.is_land else c.mv
    best = max(g.hand, key=worth, default=None)
    least = g.cfg.get("timesifter_bid", 5)
    if best is not None and worth(best) >= least:
        rack = next((p for p in g.board if p.card.name == "Scroll Rack"
                     and not p.tapped), None)
        swap = rack is not None and pay_one(g)
        if swap or g.has("Penance"):
            g.hand.remove(best)
            if swap:
                rack.tapped = True
                g.hand.append(g.library.pop())
            g.library.append(best)
            g.m["timesifter_bids"] += 1
            return
    if g.has("Sensei's Divining Top") and len(g.library) > 2 and pay_one(g):
        top = [g.library.pop() for _ in range(3)]
        g.library.extend(sorted(top, key=worth))
        g.m["timesifter_spins"] += 1


# --------------------------------------------------------------------------
# The turns
# --------------------------------------------------------------------------
def owed(g):
    """The next turn owed, the latest made first; None when there is none. A
    spell's comes before a Timesifter's of the same turn, whose upkeep was
    earlier. A player who has left the game takes none (800.4)."""
    if g.m["extra_turns"] > 0 and g.OWN_TURNS_MID_ROUND:
        g.m["extra_turns"] -= 1
        return YOU
    while g.turns_owed:
        seat, g.turns_owed = g.turns_owed[-1], g.turns_owed[:-1]
        if seat == YOU or g.opponents[seat].alive:
            return seat
    return None


def after_turn(g) -> None:
    """A turn of this round has ended: the extra turns due before the next."""
    if g.taking_turns or not g.OWN_TURNS_MID_ROUND:
        return
    g.taking_turns = True
    seat_now, g.pod_seat = getattr(g, "pod_seat", None), None
    try:
        for _ in range(MOST_TURNS):
            if OPP.game_over(g):
                return
            seat = owed(g)
            if seat is None:
                return
            if seat == YOU:
                your_turn(g)
            else:
                their_turn(g, seat)
        g.m["timesifter_capped"] += 1
        g.turns_owed = ()
    finally:
        g.pod_seat = seat_now
        g.taking_turns = False


def their_turn(g, i) -> None:
    o = g.opponents[i]
    o.ahead += 1
    o.kill_turn -= 1
    o.piece_lands = [t - 1 for t in o.piece_lands]
    g.m["pod_turns_owed"] += 1
    OPP._pod_seat_round(g, seats=(i,), closing=False)


def your_turn(g) -> None:
    """A whole turn of yours inside the pod's round."""
    OPP.close_round(g)
    if g.result is not None:
        return
    g.in_pod_phase = False
    g.m["extra_turns_taken"] += 1
    try:
        g.play_your_turn(extra=True)
    finally:
        g.in_pod_phase = True
    g.pod_round_of = g.turn
    if g.result is None:
        OPP.your_turn_ended(g)

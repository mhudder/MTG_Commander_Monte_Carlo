"""
edhmc.voting — the council mechanic, and an honest model of how a pod votes.

Nothing else in this project has to model an OPPONENT'S CHOICE. The opponent
model everywhere else is rules and rates: it never
decides anything. A vote does, and the answer changes the value of a third of
the Tivit deck, so the assumption has to be stated rather than buried.

WHAT THE MECHANIC ACTUALLY IS. Four keywords, and they resolve differently
enough that a single "who won the vote" helper would be wrong for most of them:

  will of the council   ONE outcome. The choice with the most votes happens;
                        ties go to the second-listed choice on most cards.
                        This is the one where being outvoted 3-1 hurts.
  council's dilemma     PER-VOTE. Every vote contributes its own effect, so
                        there is no winner and no tie. Tivit is this.
  tempting offer        Not a vote at all: you get the effect, then each
                        opponent MAY take a copy, and for each who does you
                        get the effect again. Model the acceptance rate.
  secret council        A simultaneous vote, so vote-control effects that read
                        "you choose how each player votes" still apply but
                        information does not.

WHY TIVIT DOES NOT CARE HOW THE POD VOTES. "For each evidence vote,
investigate. For each bribery vote, create a Treasure token." Both halves make
an artifact. An adversarial pod choosing every opponent vote cannot reduce the
COUNT — only the mix. That is a fact about the card, and it is why the
pessimistic default below costs the commander nothing while costing the
will-of-the-council cards a great deal. If a model makes Tivit look bad, the
model is wrong.

HOW OPPONENTS VOTE HERE, and why. `cfg["opp_vote_policy"]`:

  "interest"     (DEFAULT, §0z382) each opponent votes for what is best for
                 ITSELF, read off the board and the hands as they stand: one
                 rule a card (`BALLOTS`, and the votes for a permanent). A
                 vote whose choices are both yours -- Tivit's Clue or
                 Treasure, Plea for Power -- has only one answer for any
                 opponent, the one worse for you, and is cast that way.
  "adversarial"  every opponent votes for whichever choice is worse
                 for you, and they agree with each other. This is the
                 PESSIMISTIC bound, not a claim about real pods: the default
                 until §0z382.
  "selfish"      each opponent votes for what is best for that opponent,
                 which for most symmetric cards is not the same as what is
                 worst for you. `opp_vote_selfish_agree` is how often that
                 coincides with the adversarial choice.
  "random"       an independent coin per opponent.

THE DEFAULT IS A JUDGEMENT CALL. Three opponents voting as a bloc, the old
one, is close to a worst case: real tables are not coordinated and players vote
for what benefits them. Any card whose evaluation
swings on this knob must be reported with the knob said out loud -- the same
rule every judgement knob carries.

VOTE COUNTS. You get one vote, plus one for each source of an extra:

    Tivit, Seller of Secrets   "While voting, you may vote an additional time"
    Ballot Broker              "While voting, you may vote an additional time"
    Brago's Representative     "While voting, you get an additional vote"

All three are cumulative, and all three are on the battlefield or they do
nothing. With Tivit plus one other, you have three votes against three
opponents and TIE every will-of-the-council card -- which most of them resolve
in the second choice's favour, so a tie is not a win. With Tivit plus both,
you have four and win outright. That threshold is the reason Ballot Broker and
Brago's Representative are in the deck at all, and it is exactly the kind of
thing leave-one-out ablation gets wrong: cut either one alone and the other
still ties, so both look weak. ABLATE THEM AS A GROUP.
"""

from __future__ import annotations

from edhmc import opponents as OPP
# Imported as a module, not by name: `engine` imports nothing from
# `voting`, but `tivit` imports both, and a from-import here would make
# the cycle depend on which lands first.
from edhmc import engine as ENG

# Cards that grant you an extra vote while on the battlefield.
EXTRA_VOTE = ("Tivit, Seller of Secrets", "Ballot Broker",
              "Brago's Representative")


def my_votes(g) -> int:
    """Your vote count: one, plus one per extra-vote permanent on the board."""
    n = 1
    for name in EXTRA_VOTE:
        n += g.count(name)
    return n


def opp_votes(g) -> int:
    return len(OPP.living(g))


def vote_control(g) -> bool:
    """Illusion of Choice: "You choose how each player votes this turn."

    Set for the turn it resolves. While it is up, every vote is yours.
    """
    return getattr(g, "illusion_active", False)


def interest(g) -> bool:
    return g.cfg.get("opp_vote_policy", "interest") == "interest"


# --------------------------------------------------------------------------
# WHAT AN OPPONENT WANTS (§0z382, the owner, 2026-12-25). `BALLOTS[label]`
# (g, o): does opponent `o` vote for the choice you did not? Everything is on
# the one scale the table is read by (`threat_of` for yours, `spell_threat` for
# theirs, §0z359). No entry: both choices are yours, so all vote against you.
# --------------------------------------------------------------------------
def body_worth(b) -> float:
    """A creature on the table's scale; a token is its size."""
    return (OPP.PD.spell_threat(b.card) if b.card is not None
            and b.card.body is not None else b.power * 0.8)


def thing_worth(x) -> float:
    if isinstance(x, OPP.PodBody):
        return body_worth(x)
    return OPP.PD.spell_threat(x.card) if x.card is not None else x.mv * 0.5


def discard_costs(g, o) -> list:
    """What each card of its hand is worth to it, the least first. A land it
    has no more use for is free."""
    return sorted(
        (0.0 if o.deck.lands >= OPP.PD.RAMP_UNTIL else 1.0)
        if c.kind == "land" else OPP.PD.spell_threat(c) for c in o.deck.hand)


def _time(g, o) -> bool:
    """EXPROPRIATE, money against time: a time vote is a whole turn of yours,
    shared by the table; a money vote gives you the best thing it owns. It
    votes money unless that is worth more to it than its share of you."""
    best = max((thing_worth(x) for x in [*OPP.pod_bodies(g, o), *o.perms]
                if x.card is None or not x.card.taken), default=0.0)
    return best <= OPP.board_threat(g) / max(1, len(OPP.living(g)))


def _taxes(g, o) -> bool:
    """CAPITAL PUNISHMENT, a card against a creature. Each vote is one of them
    from EVERY opponent, and yours are for death already: with no creature
    left after those, one more death costs it nothing."""
    bodies = sorted(body_worth(b) for b in OPP.pod_bodies(g, o))
    left, hand = bodies[my_votes(g):], discard_costs(g, o)
    return bool(left) and (not hand or hand[0] < left[0])


def _sickness(g, o) -> bool:
    """BITE OF THE BLACK ROSE: -2/-2 on its creatures against its two worst
    cards. A tie is the discard's."""
    small = sum(body_worth(b) for b in OPP.pod_bodies(g, o)
                if b.toughness <= 2)
    return small < sum(discard_costs(g, o)[:2])


def _grace(g, o) -> bool:
    """MAGISTER OF WORTH: every graveyard's creatures back, or every other
    creature dead. Grace is worth to a player what it gets back plus what it
    keeps; it votes for it when that beats the table's average (§0z400: it
    had to beat every other player, which one opponent at most can, so grace
    never had the votes)."""
    from edhmc import pod_copies as CP

    def swing(r):
        return (sum(c.mv for c in CP.dead(r))
                + sum(b.mv for b in OPP.pod_bodies(g, r)))
    others = [swing(r) for r in OPP.living(g) if r is not o]
    others.append(sum(c.mv for c in CP.dead_yours(g)) + sum(
        p.card.mv for p in g.board if OPP.is_creature_now(g, p)
        and p.card.name != "Magister of Worth"))
    return swing(o) > sum(others) / len(others)


def _carnage(g, o) -> bool:
    """COERCIVE PORTAL: it wants every nonland permanent gone when it has less
    of them than the others have on average."""
    others = [OPP.rival_threat(g, r) for r in OPP.living(g) if r is not o]
    others.append(OPP.board_threat(g))
    return OPP.rival_threat(g, o) < sum(others) / len(others)


def _innocent(g, o) -> bool:
    """TRIAL OF A TIME LORD IV: the owner of a card it holds wants it back;
    nobody else does."""
    return any(r is o for r, _body in g.exiled_by.get(
        "Trial of a Time Lord", ()))


BALLOTS = {"expropriate": lambda g, o: _time(g, o), "capital": _taxes,
           "bite": _sickness, "magister": _grace, "portal": _carnage,
           "trial": _innocent}


def against_you(g, label="") -> list:
    """The living opponents who vote for the choice you did not."""
    pod = OPP.living(g)
    if vote_control(g):
        return []
    if interest(g):
        ballot = BALLOTS.get(label)
        return [o for o in pod if ballot is None or ballot(g, o)]
    return [o for o in pod if _opp_picks_against(g)]


def _opp_picks_against(g) -> bool:
    """Does a given opponent vote for the choice that is worse for you? The
    policies that do not read the board."""
    policy = g.cfg.get("opp_vote_policy", "interest")
    if policy == "adversarial":
        return True
    if policy == "random":
        return ENG.crn_random(g, "vote_random") < 0.5
    # "selfish": an opponent optimises for themselves, which lands on the
    # anti-you choice only some of the time.
    return (ENG.crn_random(g, "vote_selfish")
            < g.cfg.get("opp_vote_selfish_agree", 0.6))


def dilemma(g, label=""):
    """COUNCIL'S DILEMMA: every vote has its own effect. Returns (mine, theirs).

    `mine` is the number of votes you cast, `theirs` the number cast against.
    Neither is a winner -- the caller applies the per-vote effect to each.
    Under vote control every vote is yours.
    """
    voters = g.voted_against = against_you(g, label)
    mine, theirs = my_votes(g) + opp_votes(g) - len(voters), len(voters)
    g.m["votes_cast"] += mine + theirs
    g.m["votes_with_you"] += opp_votes(g) - theirs
    g.m["dilemmas"] += 1
    _vote_payoffs(g, voters)
    return mine, theirs


def council_votes(g, label="", voters=None):
    """WILL OF THE COUNCIL's tally: (votes with you, votes against you). The
    draws, metrics and vote payoffs `council` has always made, without the
    verdict -- the voting answers (§0z138) need the counts."""
    if voters is None:
        voters = against_you(g, label)
    against = len(voters)
    mine = my_votes(g) + opp_votes(g) - against
    g.m["votes_cast"] += mine + against
    g.m["votes_with_you"] += opp_votes(g) - against
    g.m["councils"] += 1
    g.voted_against = voters
    return mine, against


def council(g, tie_goes_to_you=False, label="") -> bool:
    """WILL OF THE COUNCIL: one outcome. Returns True if YOUR choice happens.

    Most of these cards list your preferred mode second and resolve ties in
    the second mode's favour, but not all -- pass `tie_goes_to_you` per card
    rather than assuming.
    """
    mine, against = council_votes(g, label)
    won = mine > against or (mine == against and tie_goes_to_you)
    g.m["councils_won"] += int(won)
    _vote_payoffs(g, g.voted_against)
    return won


# --------------------------------------------------------------------------
# A VOTE FOR A PERMANENT (§0z382). Three opponents who each want something gone
# do not want the same thing gone: nobody votes for its own, and the votes are
# counted a permanent at a time. Under the old policies the votes against you
# are one bloc, on one other permanent.
# --------------------------------------------------------------------------
def wanted_gone(g, o, creatures=False, yours=False, must=False,
                ok=lambda whose, what: True):
    """(whose, what) `o` most wants gone of what the vote lets it name: a
    half-made combo first, then by worth. `yours`: your creatures too. `ok`:
    what the vote does something to. `must`: nobody can abstain, so with
    nothing else to name it names the least of its own."""
    best, key = None, 0.0
    for r in OPP.living(g):
        if r is o:
            continue
        for x in [*OPP.pod_bodies(g, r), *(() if creatures else r.perms)]:
            if not ok(r, x):
                continue
            w = thing_worth(x) + 6.0 * OPP.W.hot(g, r, x)
            if best is None or w > key:
                best, key = (r, x), w
    if yours:
        for p in g.board:
            if OPP.is_creature_now(g, p) and (
                    best is None or OPP.threat_of(g, p) > key):
                best, key = (g, p), OPP.threat_of(g, p)
    if best is None and must:
        own = [*OPP.pod_bodies(g, o), *(() if creatures else o.perms)]
        if own:
            best = (o, min(own, key=thing_worth))
    return best


def bloc_on(g, pick, creatures=False):
    """What the votes against you name under the old policies: the least of
    the others' things."""
    rest = [(r, x) for r in OPP.living(g)
            for x in [*OPP.pod_bodies(g, r), *(() if creatures else r.perms)]
            if pick is None or not same_vote((r, x), pick)]
    return min(rest, key=lambda rx: thing_worth(rx[1]), default=pick)


def tally(g, pick, **how):
    """Everybody's votes: [(whose, what, votes)], yours all on `pick`. Under
    vote control every vote is on it. `how`: `wanted_gone`'s."""
    out = [[*pick, my_votes(g)]] if pick is not None else []
    voters, told = [], not interest(g) and not vote_control(g)
    for o in OPP.living(g):
        if vote_control(g):
            want = pick
        elif told:
            want = (bloc_on(g, pick, how.get("creatures", False))
                    if _opp_picks_against(g) else pick)
        else:
            want = wanted_gone(g, o, **how)
        if want is None:
            continue
        # Two players' copies of a card can share one body object.
        row = next((r for r in out if same_vote(r, want)), None)
        if row is None:
            out.append([*want, 1])
        else:
            row[2] += 1
        if pick is None or not same_vote(want, pick):
            voters.append(o)
    council_votes(g, voters=voters)
    return out


def same_vote(a, b) -> bool:
    return a[0] is b[0] and a[1] is b[1]


def most_voted(votes) -> list:
    top = max((n for _r, _x, n in votes), default=0)
    return [(r, x) for r, x, n in votes if n == top]


# THE VOTING ANSWERS (item 24, §0z138), under `opponents.vote_answers_on`.
# Both exile/destroy "each <object> with the most votes OR TIED for most
# votes", so a tie takes your pick too. An opponent voting against you votes
# for something other than your pick -- `_opp_picks_against`, the same
# per-policy draw every council makes, so `opp_vote_policy` decides these as
# it decides the others (say it out loud).

def judgment(g, name="Council's Judgment") -> bool:
    """"Each player votes for a nonland permanent you don't control. Exile
    each permanent with the most votes or tied for most votes." You vote for
    the piece `answer_target` would aim at; each opponent for what it most
    wants gone of the others' (`wanted_gone`), which is never yours. The old
    policies: it is exiled unless the votes against outnumber yours."""
    if interest(g):
        pick = OPP.answer_target(g, OPP.VOTE_ANSWERS[name])
        votes = tally(g, pick, must=True)
        _vote_payoffs(g, g.voted_against)
        gone = most_voted(votes)
        won = pick is not None and any(same_vote(v, pick) for v in gone)
        g.m["councils_won"] += int(won)
        g.m["threat_answers_cast"] += 1
        g.m["threat_answers_whiffed"] += not won
        g.m["vote_answers_won"] += int(won)
        g.m["judgment_exiled"] += len(gone)
        for r, x in gone:
            OPP.remove_threat_piece(g, r, x)
            OPP.piece_exiled(g, r, x, name)
        return won
    mine, against = council_votes(g)
    won = mine >= against
    g.m["councils_won"] += int(won)
    g.m["threat_answers_cast"] += 1
    pick = OPP.answer_target(g, OPP.VOTE_ANSWERS[name])
    _vote_payoffs(g, g.voted_against)
    if not won or pick is None:
        g.m["threat_answers_whiffed"] += 1
        return False
    OPP.remove_threat_piece(g, *pick)
    OPP.piece_exiled(g, *pick, name)                  # §0z269
    g.m["vote_answers_won"] += 1
    return True


def dilemma_vault(g, name="Vault 11: Voter's Dilemma") -> bool:
    """Vault 11, chapters II and III: "Each player secretly votes for up to
    one creature ... destroy each creature with the most votes or tied for
    most votes." You vote for a creature piece; each opponent for the creature
    it most wants gone, yours or a rival's (`wanted_gone`). The old policies
    put every vote against you on YOUR creature the table most wants gone
    (`threat_of`, a destroyable one): more votes against than for and yours
    dies and the piece lives; a tie, both. Returns whether the piece died."""
    if interest(g):
        pick = OPP.answer_target(g, OPP.VOTE_ANSWERS[name])
        votes = tally(g, pick, creatures=True, yours=True,
                      ok=lambda _o, b: not OPP.hardy_body(b))
        _vote_payoffs(g, g.voted_against)
        if not votes:                  # "if no creature got votes, each
            g.draw(1)                  # player draws a card"
            OPP.PD.they_draw(g, 1, OPP.living(g))
        gone, took = most_voted(votes), False
        for r, x in gone:
            if r is g:
                g.m["vault_votes_lost_creature"] += bool(
                    OPP.destroy(g, x, destroys=True))
                continue
            OPP.remove_threat_piece(g, r, x, "destroy")
            took = took or pick is not None and same_vote((r, x), pick)
        g.m["councils_won"] += int(took)
        g.m["vote_answers_won"] += int(took)
        return took
    mine, against = council_votes(g)
    g.m["councils_won"] += int(mine > against)
    pick = OPP.answer_target(g, OPP.VOTE_ANSWERS[name])
    _vote_payoffs(g, g.voted_against)
    took = False
    if mine >= against and pick is not None:
        OPP.remove_threat_piece(g, *pick, "destroy")
        g.m["vote_answers_won"] += 1
        took = True
    if against and against >= mine:
        mine_c = [p for p in g.board if OPP.is_creature_now(g, p)
                  and not OPP.is_hardy(g, p)]
        if mine_c:
            victim = max(mine_c, key=lambda p: OPP.threat_of(g, p))
            if OPP.destroy(g, victim, destroys=True):
                g.m["vault_votes_lost_creature"] += 1
    return took


def tempting_offer(g) -> int:
    """TEMPTING OFFER: you get it once, plus once more per opponent who takes it.

    Not a vote, so vote control does nothing here and Grudge Keeper does not
    trigger. `tempting_offer_rate` is the share of opponents who accept; the
    default 0.5 is a judgement call, and a generous one -- accepting usually
    helps you more than them, which is the whole design of the mechanic.
    """
    return 1 + len(tempting_takers(g))


def tempting_takers(g) -> list:
    """The living opponents who take a tempting offer (or Tempting
    Contract's "each opponent may"), in seat order: `tempting_offer`'s
    roll, which only counted them. Named because Tempting Contract hands
    each taker a Treasure (§0z245). The draws are addressed by seat index,
    so naming the takers changes no stream (§0z17)."""
    rate = g.cfg.get("tempting_offer_rate", 0.5)
    takers = [o for i, o in enumerate(OPP.living(g))
              if ENG.crn_random(g, f"tempting_offer{i}") < rate]
    g.m["offers_taken"] += len(takers)
    return takers


def _vote_payoffs(g, voters: list):
    """Cards that read the vote itself rather than its outcome. `voters`: the
    opponents who voted for a choice you did not."""
    votes_against = len(voters)
    if votes_against and g.has("Grudge Keeper"):
        # "Each opponent who voted for a choice you didn't vote for loses 2."
        # EACH VOTER, 2 apiece (§0z214, §0z207 item 3): it was the whole
        # `2 x votes_against` at the opponent closest to dying, so three
        # voters took one player down by 6. `grudge_each=False` is the old
        # rule.
        if g.cfg.get("grudge_each", True):
            for o in voters:
                g.deal_pod_damage(2.0, each=False, target=o)
            g.m["grudge_damage"] += 2.0 * len(voters)
        else:
            g.deal_pod_damage(2.0 * votes_against, each=False)
            g.m["grudge_damage"] += 2.0 * votes_against
    if g.has("Model of Unity"):
        # "You and each opponent who voted for a choice you voted for may
        # scry 2" -- you, always: you voted for your own choice. By the one
        # scry rule (`engine.scry`, §0z271); `unity_scry=False` is the old
        # count, nothing read it. The opponents' scry: the pod has no
        # library order.
        g.m["unity_scrys"] += 1               # the reach, either rule
        if g.cfg.get("unity_scry", True):
            ENG.scry(g, 2)

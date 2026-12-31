"""What the engines do with each card: the notes an ablation table prints.

DATA, split from `tools/ablation.py` in §0z376. That file is in every cache's
fingerprint, because it is the harness that measures; these lists decide only
which part of a table a row is printed in and the reason beside it, so they
are in none, and rewording a note leaves every cache CURRENT.

  SCRIPTED_*        cards whose text the engine implements
  PARTLY_MODELLED   implemented, short of something the reason names
  KNOWN_BLIND       not implemented: a low row is evidence about the model
  BLIND_BUT_LIVE    blind cards that play unlike a blank, and why they stay

A CARD IN A LIST TAKES ITS PLACE FROM `tools/text_marks/<deck>.json` (§0z400,
`by_marks` at the end), not from these sets: every line of its text is marked
there, so the table names what is left out and cannot name what is played. The
hand-written entries are for candidates and the drafts.

`ablation.check_scripted_coverage` holds them to the decks, and
`tests/test_blind_labels.py` to what the engine does.
"""

# Cards whose actual text the engine implements. Everything else is a body.
SCRIPTED_RENDMAW = {
    # Biotransference (§0z117): creatures are artifacts everywhere
    # (`engine.card_types`), and every artifact spell cast is 1 life and a
    # 2/2 Necron (`biotransference_cast`).
    "Biotransference",
    # Midnight Reaper (item 24, 2026-10-13): KNOWN_BLIND here for want of
    # code while shilgengar modelled it; `engine.midnight_reaper`, look-back,
    # nontoken deaths only.
    "Midnight Reaper",
    # Massacre Wurm (§0z151): KNOWN_BLIND and BLIND_BUT_LIVE here, SCRIPTED in
    # shilgengar -- §0z116's "same card, two engines". Under POD_V4 both
    # engines read it the same way: the ETB's -2/-2 kills the pod's bodies of
    # toughness 2 or less (`minus_2`), and
    # each death drains its controller 2 (`on_pod_creature_deaths`). Its old
    # reason described the count pod. Cast in 17 of 400 games; the 40-seed
    # identity test never drew it.
    "Massacre Wurm",
    # --- scripted LANDS, classified since 2026-09-12 ---
    # `check_scripted_coverage` used to skip every land, so a script on a
    # land was an unchecked claim. These are implemented; Rogue's Passage
    # was the one that was not, until §0z107 (`opponents.rogues_passage`).
    "Khalni Garden",               # engine.run_etb -> a 0/1 Plant
    # mana
    "Sol Ring", "Arcane Signet", "Golgari Signet", "Copper Myr", "Leaden Myr",
    "Palladium Myr", "Ornithopter of Paradise", "Twitching Doll",
    "Dryad of the Ilysian Grove", "Enduring Vitality", "The Great Henge",
    "Overlord of the Hauntwoods", "Foundry Inspector",
    # token engines
    "Bitterblossom", "Ophiomancer", "Tendershoot Dryad", "Grist, the Hunger Tide",
    # Woe Strider LEFT for PARTLY_MODELLED (§0z197 C, item 46): its Goat,
    # its free outlet and its escape are implemented (§0z227), its scry not.
    "Grave Titan", "Arasta of the Endless Web",
    # The Swarmweaver (candidate) from PARTLY_MODELLED, §0z232: two flying
    # Insects, delirium's +1/+1 and deathtouch, all read.
    "The Swarmweaver",
    "Primal Vigor", "Metallic Mimic",
    # payoffs / draw / sac  (Skullclamp left the deck in v12)
    "Idol of Oblivion", "Steel Overseer", "Ohran Frostfang",
    "Coat of Arms", "Beastmaster Ascension", "Verdurous Gearhulk",
    "Roaming Throne", "Erebos, Bleak-Hearted", "Dockside Chef",
    "Solemn Simulacrum",
    # aristocrats drain
    "Blood Artist", "The Meathook Massacre",
    # Staged 2026-09-04. Both halves are in engine.py: the "each opponent
    # loses 1 life and you gain 1" death trigger, and the {1}{B}{G}, {T}, sac
    # a creature reanimation in activations().
    "Cauldron of Essence",
    # --- §3 closed 2026-09-13 (§0z20). Both were in KNOWN_BLIND while being
    # implemented in activations(), which is §0q's shape: the label is a claim
    # and the claim was false.
    # Ashnod's Altar: "Sacrifice a creature: Add {C}{C}." Both halves now --
    # the deaths it manufactures for Blood Artist / Meathook, and the MANA,
    # which used to arrive after the main phase and so could not be spent.
    # Deathreap Ritual: PARTLY_MODELLED.
    "Ashnod's Altar",
    # --- §7 closed for Rendmaw 2026-09-13 (§0z19) ---
    # "When this creature dies, return ANOTHER target artifact card from your
    # graveyard to your hand." Both are the same trigger; Junk Diver also
    # flies, which decks/_evasion.py already carries. Fully implemented in
    # Game.artifact_died, reached through opponents.destroy().
    "Myr Retriever", "Junk Diver",
    # Scrap Trawler: both clauses. Its "another artifact" clause fires when
    # the pod's `ae_removal` destroys a NONCREATURE artifact -- which the
    # PARTLY reason it carried until 2026-09-30 said never happened (§0z89).
    "Scrap Trawler",
    # Overwhelming Stampede: +X/+X AND, since §0z92, trample for the team
    # (`opponents.trample_of` reads `stampede_bonus`).
    "Overwhelming Stampede",
    # protection the opponent model respects
    "Heroic Intervention",
    # static P/T setter (implemented in Game.power_of / toughness_of), and
    # since §0z47 the Elephant trigger, on the one opponent spell the model
    # puts on your turn (a counterspell) -- `engine.march_elephant`
    "March of the World Ooze",
    # "As an additional cost to cast this spell, sacrifice a creature. Draw
    # two cards." `engine.village_rites`, which PAYS its {B} since §0z70 and
    # sacrifices a token through `on_creature_death`. It sat in KNOWN_BLIND
    # through all of that; the triage back-test (§0z66) found it and §0z78
    # moved it.
    "Village Rites",
    # --- §0z83 / §0z85, 2026-09-29: the text is the engine's now ---
    # Sakura-Tribe Elder (was PARTLY): its sacrifice for a basic, at the end
    # step (`sakura_tribe_elder`). Gloomshrieker (was PARTLY): menace, the ETB
    # return of a permanent card, and "exile it instead" (the
    # `exiled_instead_of_dying` hook). Burnished Hart, Filigree Familiar and
    # Whip of Erebos (all were KNOWN_BLIND): `burnished_hart`, the Familiar's
    # 2 life and death draw, and the Whip's lifelink and its hasty,
    # end-step-exiled reanimation. Solemn Simulacrum was SCRIPTED already --
    # and wrong until §0z83 (a land entering, a card dying).
    "Sakura-Tribe Elder", "Gloomshrieker", "Burnished Hart",
    "Filigree Familiar", "Whip of Erebos",
    # --- The owner's multi-type batch, 2026-10-10 (§0z125). Candidates. ---
    # Wickerfolk Indomitable: cast from the graveyard for 2 life and a
    # sacrifice (`wickerfolk_option`). Fire Navy Trebuchet: defender (the
    # generated DEFENDER), and a Ballistic Boulder in every attack,
    # sacrificed at the end step; reach is inert (your creatures never
    # block, §4). The pilot's sacrifice choices are floors, said on each.
    "Wickerfolk Indomitable", "Fire Navy Trebuchet",
    # THE CARD SCREEN'S LEADERS (candidates, §0z388), every clause
    "Poison-Tip Archer", "Creakwood Liege",
    "Essence Warden",                          # candidate, §0z401
}

# Reviewed 2026-09-03. Monologue Tax, Hidden Retreat, Urabrask and Triumph of
# Saint Katherine left the deck in v16 and are gone from this list with them.
SCRIPTED_LOREHOLD = {
    # --- item 24, change 0 (2026-10-13): two Lessons that were KNOWN_BLIND
    # for want of code. Each effect (`restoration_seminar`,
    # `improvisation_capstone`) and PARADIGM (`paradigm_step`: a free copy,
    # cast, at the beginning of each precombat main phase; the Capstone's
    # declined at `capstone_min_library` or fewer cards).
    "Restoration Seminar", "Improvisation Capstone",
    # --- §0f closed 2026-09-12, except Borrowed Knowledge's mode 1 ---
    # Apex of Power: exile seven, cast from among them, and ten mana of ONE
    # colour -- and no mana on a copy, which is the 'cast from your hand'
    # clause. Hit the Mother Lode: Discover 10 with the free cast and
    # 10-minus-MV TAPPED Treasures, which are not mana until they untap.
    "Apex of Power", "Hit the Mother Lode",
    # --- §7 closed for Lorehold 2026-09-13 (§0z19) ---
    # Invoke Calamity: up to two instants/sorceries, TOTAL mana value 6 or
    # less, from graveyard AND hand, free, then exiled. A FLOOR only in that
    # it is an instant and this engine casts at sorcery speed.
    # Goliath Daydreamer: BOTH halves, and the first is a drawback -- spells
    # cast from hand are exiled with a dream counter instead of reaching the
    # graveyard this deck's whole engine feeds on. Measured at +0.0033
    # ±0.0057, i.e. inside its bar: the anti-synergy §7 warned about is real
    # and does not dominate.
    "Invoke Calamity", "Goliath Daydreamer",
    # mana
    "Sol Ring", "Arcane Signet", "Boros Signet", "Talisman of Conviction",
    "Ruby Medallion", "Bender's Waterskin", "Victory Chimes",
    # top-of-library manipulation. Penance and Scroll Rack are STAGED OUT
    # (2026-09-05) and stay classified: both are implemented (lorehold's
    # top-setter table prices them), and a staged cut's row has to be known
    # to have been evidence -- `pending.check_cuts_are_measured` refuses a
    # cut in no category (§0z31). A name here that is not in the measured
    # list is a NOTE, not a failure, by check_scripted_coverage's design.
    # (Sensei's Divining Top left for PARTLY_MODELLED, §0z382.)
    "Library of Leng", "Penance", "Scroll Rack",
    # Replaced Penance in the 2026-09-05 re-staging, having beaten Galvanoth
    # head to head (+0.0093 win at 20 turns). Implemented in full in
    # lorehold.apply_spell_effects: a +1/+1 counter FIRST, then damage equal
    # to its power to ONE opponent, on every instant or sorcery CAST — so
    # Bombardment and Mastery copies set it off and Double Vision copies,
    # which are put on the stack rather than cast, do not. It is a flier and
    # is tagged as one in decks/_evasion.py; that was not true before
    # 2026-09-05, when tag_flying.py did not walk candidates.
    "Caldera Pyremaw",
    # card flow. Borrowed Knowledge and Apex of Power were here until
    # 2026-09-10 and are now in PARTLY_MODELLED -- §0f found neither is
    # implemented as its text, and this set is a claim that they are.
    "Thrill of Possibility", "Faithless Looting", "Big Score",
    "Unexpected Windfall", "Reforge the Soul",
    # treasures / cost. Hit the Mother Lode likewise: see PARTLY_MODELLED.
    "Storm-Kiln Artist",
    # (Smothering Tithe left 2026-11-22 for PARTLY_MODELLED, §0z246.)
    # damage / win conditions
    "Guttersnipe", "Longshot, Rebel Bowman", "Soulfire Eruption",
    "Boros Charm", "Olórin's Searing Light", "Emeria's Call",
    "Rise of the Eldrazi",
    # Proposed 2026-10-09. Every clause: the opponents' choice is the knob
    # `dilemma_choice` (snitch, the dominant strategy, or silence, the table
    # colluding), the damage goes through `deal_pod_damage`, and its own
    # Flashback {5}{R}{R} is cast from the graveyard (`flashback_options`).
    # Faithless Looting's flashback, in the list above as SCRIPTED since
    # before then, was never cast until the same change.
    "Prisoner's Dilemma",
    # Staged 2026-09-04. lorehold.sunbird() implements the whole text: reveal
    # the top X where X is the triggering spell's mana value, free-cast one
    # spell of MV <= X from among them, bottom the rest in random order — and
    # it fires only on casts FROM HAND, so miracles trigger it and Galvanoth,
    # Scrollwielder, Archaic and the copy engines do not.
    "Sunbird's Invocation",
    # copy engines
    "Double Vision", "Arcane Bombardment", "Mizzix's Mastery",
    "Monastery Mentor", "Monument to Endurance",
    # protection the opponent model respects. Lightning Greaves and Verge
    # Rangers left with v17 (committed out, 2026-10-10) and left this set.
    "Mother of Runes",
    # cost reduction that scales with the graveyard / board
    # (Blasphemous Act moved to PARTLY_MODELLED 2026-09-12: it is a symmetric
    #  wipe, and those are derived into that category -- see symmetric_wipes().)
    "The Dawning Archaic",
    # All three levels since §0z48: the level-1 rummage, the level-2
    # noncreature discount, the level-3 +2 per noncombat hit at
    # `deal_pod_damage`, and a level-up POLICY (spare post-combat mana). It
    # was BLIND until then -- level 2 granted free on resolution, applied to
    # creature spells too, and levels 1 and 3 absent.
    "Artist's Talent",
    # X is your life total at resolution since §0z49. It was BLIND while X
    # was a constant 40, written when this engine tracked no life.
    "Storm Herd",
    # Its "otherwise" -- seventh from the top, 7 life -- and the win on a
    # second cast from hand, since §0z55. It was BLIND while the second cast
    # could not happen.
    "Approach of the Second Sun",
    # --- LEFT KNOWN_BLIND 2026-09-29 (§0z78); the triage back-test (§0z66)
    # proved the engine acts on all three ---
    # Enlightened Tutor was the third, and is PARTLY_MODELLED since
    # 2026-10-09 (§0z123): the owner's call that its row understates it.
    # Land Tax: the upkeep fetch of up to three basics to hand. "An opponent
    # controls more lands than you" is read as `lands < min(turn, 10)`, the
    # §4 abstraction -- the pod has no lands to count.
    # Dawn's Truce: held up in `protection_cards` and spent by
    # `opponents.try_protect` on the events its text answers (§0z118):
    # hexproof blanks a spot or artifact removal; against a wrath the gift is
    # promised and everything is indestructible, which exile ignores.
    # The gift's card to an opponent is not given.
    "Land Tax", "Dawn's Truce",
    # Dragon's Rage Channeler (was PARTLY, §0z83): surveil, and delirium's
    # flying AND +2/+2 through one `opponents.delirium`. "Attacks each combat
    # if able" is unmodelled -- a DRAWBACK, and one the engine's attack
    # policy mostly satisfies anyway, so its absence cannot flatter a low row.
    "Dragon's Rage Channeler",
    # The owner's second batch, 2026-10-09. Searing Wind: 10 to the opponent
    # closest to dying. Explosive Welcome: 5 and 3 to two DIFFERENT
    # opponents, and {R}{R}{R} kept only in a main phase (500.5). Profound
    # Journey: the best permanent card from the graveyard through
    # `enters_battlefield`, and rebound read from Scryfall. "Any target"'s
    # creature and planeswalker halves are §4, unused rather than missing.
    "Searing Wind", "Explosive Welcome", "Profound Journey",
    # THE CARD SCREEN'S LEADERS (candidates, §0z388), every clause
    "Dance with Calamity", "Increasing Devotion",
    "Return to the Light Realms",              # candidate, §0z401
}

# Reviewed 2026-09-03 against the oracle audit. Membership here is a claim
# that the ENGINE implements the card's text, so a low score is evidence about
# the card. Cards whose text is still approximated belong in the blind group
# even when they are not literally absent from the engine.
SCRIPTED_KARLOV = {
    # Rogue's Passage (§0z107): "{4}, {T}: Target creature can't be blocked
    # this turn." `opponents.rogues_passage`, before blocks. It was a plain
    # land here, unclassified because lands without a script are exempt, so
    # it carries `script="rogues_passage"` now and the claim is checked.
    "Rogue's Passage",
    # Lurrus of the Dream-Den (was PARTLY, §0z84): the 3/2 lifelink body, its
    # hybrid cost and devotion (§0z52), and "once during each of your turns,
    # cast a permanent spell with mana value 2 or less from your graveyard"
    # (`karlov.lurrus_pool`). Companion does not apply in the 99.
    "Lurrus of the Dream-Den",
    # Bolas's Citadel (staged 2026-09-12). `karlov.citadel_step` plays lands
    # and casts spells off the top paying LIFE = mana value with X = 0, in
    # forced library order, in both main phases; Top, Necropotence, Konrad
    # and Enlightened Tutor get past a card it cannot take; an instant on top
    # is cast on the pod's turn (§0z160). `citadel_land_step` spends the land
    # drop on a land on top. The sac-ten drain is lethal-only, a floor.
    "Bolas's Citadel",
    # lifegain engines
    "Soul Warden", "Soul's Attendant", "Suture Priest", "Auriok Champion",
    "Daxos, Blessed by the Sun",
    "Ajani's Mantra", "Fountain of Renewal", "Drana's Emissary",
    "Kambal, Consul of Allocation", "Sunscorch Regent",
    "Elas il-Kor, Sadistic Pilgrim", "Radiant Fountain",
    # lifegain payoffs
    "Voice of the Blessed", "Archangel of Thune", "Cliffhaven Vampire",
    "Marauding Blight-Priest", "Sanguine Bond",
    "Exquisite Blood", "Felidar Sovereign",
    "Aetherflux Reservoir", "Well of Lost Dreams", "Cosmos Elixir",
    "Blood Artist", "Syr Konrad, the Grim",
    "Debt to the Deathless", "Serra Ascendant",
    # other
    "Sol Ring", "Orzhov Signet", "Pristine Talisman", "Land Tax",
    "Phyrexian Arena", "Mother of Runes",
    "Sorin, Vengeful Bloodlord",
    # (Authority of the Consuls, Blind Obedience, Vito, Vizkopa Guildmage,
    # Dawn of Hope and Swiftfoot Boots left 2026-12-13 for PARTLY_MODELLED,
    # §0z323: each was listed here with a clause the engine does not run.)
    "Sorin, Solemn Visitor",
    # (Kalitas left 2026-10-22 for PARTLY_MODELLED, §0z151: SCRIPTED while no
    # code read its name, §0z116.)
    # Added to the deck in v2, 2026-09-04. All three have their full text in
    # karlov.py: Starscape Cleric's "each opponent loses 1" and its Offspring
    # token copy, Enduring Tenacity's Sanguine Bond trigger AND its
    # return-as-an-enchantment death trigger (it is also in COMBO_LOOP), and
    # Exemplar of Light's counter-per-lifegain-event with the once-a-turn
    # draw. Their flying is read by the pod's blocks (`_evasion.FLYING`;
    # this note called it unmodelled until §0z323).
    "Starscape Cleric", "Enduring Tenacity", "Exemplar of Light",
    # Its ETB tutor since §0z51 (it was "draw 2"): karlov.ranger_of_eos_etb.
    "Ranger of Eos",
    # Both were BLIND from 2026-09-03 until their text went in: Necropotence
    # skips the draw step and pays life for cards at the end step (§0z57 --
    # the amount is a POLICY, `necro_hand_target` 7 / `necro_life_floor` 20,
    # confirmed by the owner); Benevolent Offering does both its
    # sentences, three flying Spirits each way and 2 life per creature (§0z56).
    "Necropotence", "Benevolent Offering",
    # Candidates, 2026-10-12 (§0z128). Epicure of Blood is Blight-Priest's
    # text and nothing else. Polluted Bonds reads the pod's land drops off
    # Land Tax's approximation (`opp_land_plateau`) -- an assumption about
    # the pod, as Land Tax's own is, not a missing clause. Forbidden
    # Orchard's trigger fires on every tap (`karlov.orchard_tapped`) and its
    # idle tap is a policy said out loud (`orchard_idle_tap`).
    "Epicure of Blood", "Polluted Bonds", "Forbidden Orchard",
    # Item 24, change 0 (2026-10-13): three cards that were KNOWN_BLIND for
    # want of code, not for want of a model. Sun Titan's ETB and attack
    # triggers (`karlov.sun_titan`, the pick shared as
    # `engine.sun_titan_pick`); Soulmender's tap as a lifegain event at the
    # end step, staying home (`soulmender_tap`); Phyrexian Reclamation's
    # return, in two windows and above `reclamation_life_floor`. Vigilance
    # is inert: nothing here reads your untapped creatures on the pod's turn.
    "Sun Titan", "Soulmender", "Phyrexian Reclamation",
    # Dr. Beverly Crusher (candidate, 2026-10-23): every "whenever you gain
    # life" trigger of a permanent fires an additional time, her own counter
    # included (`karlov._gain_life`); the 2/2 body. Nothing else to model.
    "Dr. Beverly Crusher",
    "Splinter's Technique",                    # candidate, §0z401
    # Bloodthirsty Conqueror and South Wind Avatar LEFT PARTLY_MODELLED in
    # item 46 (§0z197 D): the one clause each called missing, deathtouch, is
    # read since the combat flip (§0z204) -- by the pod's block plan and its
    # blockers' deaths when they attack (`_first_strike_kills`, `_absorb`)
    # and by an attacker's death when they block (`_kills`, A2). Conqueror:
    # flying, deathtouch, and Exquisite Blood's text word for word, both
    # halves (§0z26, §0z90), heard from rival-on-rival life loss too under
    # A4 (`lost_life`, §0z200). Avatar: deathtouch, a creature's death as
    # life equal to its toughness, and "whenever you gain life, each
    # opponent loses 1" (DRAIN_ON_GAIN, an Exquisite Blood loop partner).
    # Their rows at 63d20e7 predate A2, when neither blocked: floors THERE.
    "Bloodthirsty Conqueror", "South Wind Avatar",
}

# Written 2026-09-05 with the deck. Membership here is a CLAIM THAT THE ENGINE
# IMPLEMENTS THE CARD'S TEXT, so a low score is evidence about the card. A card
# whose text is only approximated belongs in KNOWN_BLIND even when it has
# engine code -- that distinction is the one this project has got wrong twice.
SCRIPTED_TIVIT = {
    # 2026-09-16 (§0z26). Doubles BOTH of this engine's token paths --
    # make_tokens() for creature tokens and the module-level
    # make_token() for the Clue/Food/Treasure piles. Fully implemented,
    # so a low score would be evidence about the card.
    "Anointed Procession",

    # --- scripted LANDS, classified since 2026-09-12 ---
    # `check_scripted_coverage` used to skip every land, so a script on a
    # land was an unchecked claim. These are implemented; Rogue's Passage
    # was the one that was not, until §0z107 (`opponents.rogues_passage`).
    # Havengul Laboratory LEFT for PARTLY_MODELLED (§0z207 item 11): its
    # transform is not modelled, as `havengul_end_step` says.
    # Rogue's Passage (§0z107): "{4}, {T}: Target creature can't be blocked
    # this turn." `opponents.rogues_passage`, before blocks; it was KNOWN_BLIND
    # with `script="rogues_passage"` naming a function nothing defined, and a
    # real gap since §0z91 made Tivit's trigger need Tivit to connect. Paid
    # from what the main phase left, so a FLOOR on the card.
    "Rogue's Passage",
    # --- the artifact engine ---
    # Implemented in tivit.make_token / sacrifice_tokens / deadeye_loop.
    # SEVEN LEFT for PARTLY_MODELLED on 2026-11-15 (§0z207, the oracle
    # re-audit): Mechanized Production, Disciple of the Vault, Marionette
    # Master, Nadier's Nightblade, Kambal, Cyberdrive Awakener, Soulherder --
    # each with a clause nothing implements; this comment used to say
    # "every one of these is fully implemented".
    "Academy Manufactor",          # the Clue/Food/Treasure replacement
    "Time Sieve", "Revel in Riches", "Mirkwood Bats",
    # --- blink: each is a fresh Tivit ETB, which is a fresh dilemma ---
    # (§0z207 item 1: four of these TARGET, which Lightning Greaves' shroud
    # forbids; that is a behaviour defect, open, not a label.)
    "Ephemerate", "Displacer Kitten", "Teleportation Circle",
    "Conjurer's Closet", "Deadeye Navigator",
    # --- sweepers, live since 2026-09-12 ---
    # `tivit.resolve` had no `wipe` branch, so these did nothing; they are
    # implemented now. DAMN AND FAREWELL LEFT THIS SET ON 2026-09-12 (the same
    # day) for PARTLY_MODELLED: both are SYMMETRIC wipes, and the claim made
    # here -- that "your board dies, theirs goes to 0" is faithful -- is only
    # half true. Your half is faithful; theirs zeroes an abstract creature
    # count. See symmetric_wipes(), which now derives that category.
    # Sadistic Shell Game STAYS, and the distinction is the point: it is one
    # kill per player off the biggest board, which is exactly what its text
    # says and what the `creatures` float can carry. It is not a wipe.
    "Sadistic Shell Game",
    # --- the vote ---
    # Extra votes are the whole mechanic and are read by voting.my_votes().
    "Ballot Broker", "Brago's Representative",
    "Illusion of Choice",          # voting.vote_control
    "Grudge Keeper",               # voting._vote_payoffs
    "Master of Ceremonies", "Tempting Contract", "Tempt with Bunnies",
    "Coercive Portal", "Plea for Power", "Lieutenants of the Guard",
    "Messenger Jays", "Tyrant's Choice", "Custodi Squire",
    # --- mana and draw ---
    "Sol Ring", "Arcane Signet", "Azorius Signet", "Dimir Signet",
    "Orzhov Signet", "Demonic Tutor", "Idyllic Tutor",
    # Model of Unity, Monologue Tax and Tamiyo's Journal LEFT for
    # PARTLY_MODELLED (§0z207 items 10, 13, 14).
    # Mr. Spock (candidate, 2026-10-23): every draw is two
    # (`TivitGame.draw`), decking charged, optional draws guarded
    # (`spock_draw_safe`). The 2/4 body. Every clause.
    "Mr. Spock, Science Officer",
    # COERCIVE PORTAL'S SLOT (candidates, §0z381), every clause: Tataru's draw,
    # the opponent's (a policy, `tataru_offer_taken`) and her Treasures off the
    # pod's real draws; the Automaton's Thopter in every artifact-token path,
    # its +1/+1, Time Sieve; Mister Fantastic's draw a batch.
    "Tataru Taru", "Stridehangar Automaton",
    "Mister Fantastic, Reed Richards",
    # --- protection the opponent model respects ---
    "Lightning Greaves",
    # THE CARD SCREEN'S LEADERS (candidates, §0z388), every clause
    "Alela, Artful Provocateur", "Teysa, Opulent Oligarch",
    "Ethereal Investigator",
    "Scour for Scrap",                         # candidate, §0z401
}

# Written 2026-09-07 with the deck (the least tuned of the five -- see
# shilgengar_v1.py). Membership is a claim that edhmc.shilgengar implements
# the card's text; several entries are explicitly PARTIAL and say so at their
# definition in that module (Massacre Wurm's ETB, Elesh Norn's team half only,
# Avacyn's protection against opponent-sourced destroy() only, Skullclamp
# restricted to token fodder, Voldaren Bloodcaster with no transform).
SCRIPTED_SHILGENGAR = {
    # Bloodghast (item 24, 2026-10-13): landfall return from the graveyard,
    # haste while an opponent is at 10 or less, and aristocrats fodder when
    # a land in hand will bring it back (`bloodghast_fodder`, a policy).
    # "Can't block" is read: `opponents.your_blockers` skips the generated
    # CANT_BLOCK under A2 (§0z199). (It said "inert: your creatures never
    # block here" until item 46, §0z197 D.)
    "Bloodghast",
    # Herald of War and Twilight Shepherd (both were PARTLY, §0z84). Herald:
    # the flier, its attack counter, and the Angel-and-Human discount per
    # counter (`herald_cost`). Shepherd: the flying vigilance body, its ETB
    # regrowth of this turn's dead, and persist (`shepherd_persists`, reached
    # through the `after_died` hook on both death paths).
    "Herald of War", "Twilight Shepherd",
    # BACK from PARTLY 2026-11-26 (§0z261, fix 6): the one clause each note
    # named is modelled, and what is left is POLICY, said in its method:
    # Viscera Seer's scry, Priest of Fell Rites' unearth, Resplendent
    # Angel's pump, Giada's Angel mana in the main phase (`giada_mana`),
    # Mind Stone's draw, Black Market Connections' modes (`bmc_modes`),
    # Flawless Maneuver's free cast with the commander out
    # (`flawless_free`). The scry, unearth, pump and draw are card text
    # with no switch since §0z335.
    "Viscera Seer", "Priest of Fell Rites", "Resplendent Angel",
    "Giada, Font of Hope", "Mind Stone", "Black Market Connections",
    "Flawless Maneuver",
    # BACK from PARTLY 2026-11-25 (§0z254): Massacre Wurm's and Sun Titan's
    # ETBs, and Twilight Shepherd's, fire on every entry, not a cast alone
    # (`returned_etb`; card text with no switch since §0z335) -- the one
    # clause each note named, and the
    # one Avacyn's named for them. Avacyn's return is a POLICY (`avacyn_feed`).
    "Massacre Wurm", "Sun Titan", "Avacyn, Angel of Horror",
    # NOTE: the commander itself is never in `deck` (build() returns it
    # separately), so it does not belong in this set -- same as every other
    # deck's commander.
    # THIRTEEN LEFT for PARTLY_MODELLED on 2026-11-15 (§0z208, the oracle
    # re-audit; docs/ORACLE_AUDIT_SHILGENGAR.md): Resplendent Angel, Giada,
    # Elesh Norn, Voldaren Bloodcaster, Viscera Seer, Cartel Aristocrat,
    # Priest of Fell Rites, Sun Titan, Massacre Wurm, Black Market
    # Connections, Mind Stone, Flawless Maneuver, Teferi's Protection --
    # each with a clause nothing implements. (Sun Titan and Massacre Wurm
    # came back on 2026-11-25, §0z254, above; seven more on 2026-11-26,
    # §0z261. Left: Elesh Norn, Voldaren Bloodcaster, Cartel Aristocrat,
    # Teferi's Protection.)
    # Angels tribal
    "Archangel of Thune", "Righteous Valkyrie",
    # Staged 2026-09-26 (§0z69), from preview text; the printed text is
    # the same (Scryfall, 2026-11-15, §0z208). Flying, and a +1/+1 counter
    # on each Angel whenever you gain life; tests/test_fra_batch2.py.
    "Lyra, Archangel of Dawn",
    "Bishop of Wings", "Youthful Valkyrie",
    "Lyra Dawnbringer", "Speaker of the Heavens",
    "Emeria's Call // Emeria, Shattered Skyclave",
    "Avacyn, Angel of Hope",
    # aristocrats: death triggers and sac outlets. (Requiem Angel's
    # non-Spirit test is wrong, §0z208 item 1: a behaviour defect, open.)
    "Blood Artist", "Zulaport Cutthroat", "Midnight Reaper", "Grim Haruspex",
    "Dark Prophecy", "Pitiless Plunderer", "Requiem Angel",
    "Vampiric Rites", "Skullclamp",
    # reanimation (Emeria Shepherd's landfall rule, §0z208 item 2, open)
    "Reya Dawnbringer", "Emeria Shepherd",
    # drain on a body that is a REAL death trigger, not blank
    "Kokusho, the Evening Star",
    # Revel in Riches CAME FROM PARTLY_MODELLED (§0z208 item 17): its reason
    # called "whenever a creature an opponent controls dies, create a
    # Treasure" missing, and `on_pod_creature_deaths` makes it. Every clause
    # is modelled -- as tivit's, which was SCRIPTED all along. The row reads
    # Smothering Tithe's knob, which is Tithe's.
    "Revel in Riches",
    # mana and draw
    # (Smothering Tithe left 2026-11-22 for PARTLY_MODELLED, §0z246.)
    "Phyrexian Arena",
    "Sol Ring", "Arcane Signet", "Orzhov Signet", "Fellwar Stone",
    "Marble Diamond", "Talisman of Hierarchy",
    "Wayfarer's Bauble",
    # The two wraths (Damn, Wrath of God) moved to PARTLY_MODELLED 2026-09-12:
    # symmetric wipes are derived into that category by symmetric_wipes().
    # THE CARD SCREEN'S LEADERS (candidates, §0z388), every clause
    "Angel of Destiny", "Angel of Invention", "Linvala, the Preserver",
    "True Conviction",                         # candidate, §0z401
}

# Written 2026-09-07 with the deck (the least tuned of the six -- see
# azusa_v1.py). Membership is a claim that edhmc.azusa implements the card's
# text; X-spells are modelled at a fixed X (documented in azusa_v1.py).
#
# ASHAYA AND BANE OF PROGRESS HAVE MOVED to PARTLY_MODELLED (2026-09-10),
# which is the third category this comment used to say the project did not
# have. Queued items 14 and 14b, KNOWN_ISSUES §0z and §0z2.
#
# (An earlier version of this comment said Ashaya's gap was "called out at its
# definition in edhmc/azusa.py". It was not, and never had been -- a pointer
# to a note that does not exist is worse than no note, because it stops the
# next reader looking. The call-out now exists, in DYNAMIC_PT_LANDS.)
SCRIPTED_AZUSA = {
    # Item 24's change 4 (§0z139), both every clause: SYLVAN LIBRARY draws
    # two more in the draw step and keeps the better of the two least wanted
    # for 4 life while life stays at `library_life_floor` (20), the rest back
    # on top (`engine.sylvan_library`); ABUNDANCE replaces every draw with a
    # land or a nonland, the want order's choice, and saves you from an
    # empty library (`engine.abundance_draw`). Both pick by the shared want
    # order, a pilot's judgement said in engine.py.
    "Sylvan Library", "Abundance",
    # Captain Pike (candidate, 2026-10-23): "play lands from the top of your
    # library" (`top_access`) and the */* of differently named lands
    # (`named_land_count`). "Look at the top card any time" is information
    # the pilot already acts on. Every clause.
    "Captain Pike, Fullness of Time",
    # Quirion Ranger (item 24, 2026-10-13): "Return a Forest you control to
    # its owner's hand" is the card here -- the Forest is replayed with a
    # spare land drop (`AzusaGame.quirion_ranger_bounce`), a tapped one
    # first. The untap is inert: no creature in the list taps for value.
    "Quirion Ranger",
    # ASHAYA CAME BACK 2026-09-13 (§0z18, queued 15). Both clauses are now
    # implemented: the */* off the land count, and "nontoken creatures you
    # control are Forest lands in addition to their other types" -- the mana
    # ability (305.7), the landfall its creatures fire as they enter (the
    # official ruling, and the opposite of what the old note said), Titania
    # reading creature deaths as land deaths, and the Forest count that
    # Sapling Nursery and Nissa read. It spent three days in PARTLY_MODELLED,
    # which is the category working as designed: the label named the missing
    # clause, the clause got written, and the label moved back.
    "Ashaya, Soul of the Wild",
    # --- scripted LANDS, classified since 2026-09-12 ---
    # `check_scripted_coverage` used to skip every land, so a script on a
    # land was an unchecked claim. These are implemented; Rogue's Passage
    # was the one that was not, until §0z107 (`opponents.rogues_passage`).
    # Fetches crack for a land, which is a landfall trigger and a shuffle
    # drawn from a pre-rolled stream so CRN survives (engine.CRNStreams).
    "Terramorphic Expanse", "Windswept Heath", "Wooded Foothills",
    # STAGED 2026-10-06 (§0z114): every clause modelled, neither pays life.
    "Fabled Passage", "Evolving Wilds",
    # extra land drops (Wayward Swordtooth CUT 2026-10-03 for Mole Man)
    "Exploration", "Oracle of Mul Daya",
    # landfall payoffs
    "Avenger of Zendikar", "Courser of Kruphix", "Lotus Cobra",
    # lands from the graveyard and a Moloid per landfall, all of it modelled
    # (§0z101's table: nothing unmodelled); committed 2026-10-03
    "Mole Man, Moloid Master",
    "Rampaging Baloths", "Scute Swarm", "Tireless Provisioner",
    "Tireless Tracker", "Titania, Protector of Argoth",
    "Nissa, Who Shakes the World",
    "Horn of Greed",
    # play lands from an extra zone
    "Augur of Autumn", "Ramunap Excavator", "Crucible of Worlds",
    # tutors / ETB value
    "Craterhoof Behemoth", "Eternal Witness", "Woodland Bellower",
    "Nissa, Vastwood Seer // Nissa, Sage Animist",
    # (Yavimaya Elder was here until 2026-09-29: committed OUT of the list on
    # 2026-09-22, so its label described a card no deck, staging or ledger
    # entry holds. §0z80.)
    # Bane of Progress and Ashaya were HERE until 2026-09-10 and are now in
    # PARTLY_MODELLED, which is the category this comment block used to say the
    # project did not have. See below.
    # --- 2026-09-10 additions. Each of these is a CLAIM that edhmc.azusa
    # implements the card's text, made deliberately and with its limits said:
    #
    #   Ancient Greenwarden   FULL -- graveyard lands, the 5/7 reach body, and
    #       the landfall DOUBLER (every payoff in _landfall_payoffs runs
    #       twice). §0x measured the halves apart; both are real.
    #   Greensleeves          FULL -- landfall makes a 3/3 Badger, and its
    #       */* reads the land count via DYNAMIC_PT_LANDS.
    #   Ka-Zar of the Savage  FULL -- top-of-library land access plus Zabu,
    #       Land              the token that takes a +1/+1 counter on every
    #                         landfall. (STAGED, not committed; it is here
    #                         because build_pending applies the stage.)
    #   Springheart Nantuko   A FLOOR, and the only one of the four that is.
    #       Bestow and the pay-{1}{G}-to-copy-the-host mode ARE implemented
    #       (§0z1), but a token copy does NOT re-trigger the host's ETB, so
    #       copying Avenger of Zendikar or Craterhoof scores as a bare body.
    #       SCRIPTED rather than KNOWN_BLIND because the mechanism is real and
    #       measured; the understatement is bounded and one-directional.
    "Ancient Greenwarden", "Greensleeves, Maro-Sorcerer",
    "Ka-Zar of the Savage Land", "Springheart Nantuko",
    # Traveling Chocobo (STAGED 2026-09-22, not committed; here because
    # build_pending applies the stage). FULL on what the list can reach: the
    # landfall DOUBLER stacks with Greenwarden's (three reps, not four), and
    # it is a source of `top_access`. "Cast Bird spells from the top" is
    # modelled as nothing because this card is the only Bird in the list --
    # exact for this list, a floor for any list with another Bird. The
    # doubler does NOT reach Horn of Greed, which triggers on PLAYING a land
    # (§0z41), and until that fix it did.
    "Traveling Chocobo",
    # Chord of Calling is the shared rule since §0z213 (`engine.convoke_pool`,
    # `engine.x_plan`, as trostani plays it). What stays a floor: azusa's
    # tokens carry no colour, so they convoke for {1} only, and the engine
    # has no instant speed -- the same in both decks.
    "Green Sun's Zenith", "Chord of Calling",
    # ramp / land tutors. Journey of Discovery and Nylea's Intervention LEFT
    # for PARTLY_MODELLED on 2026-11-15 (§0z209 items 6 and 7). Journey BACK
    # 2026-11-25 (§0z253): both modes and the entwine, `journey_text`; its
    # pilot rules -- entwine whenever affordable, the drops mode only with
    # two spare lands in hand, cast before the drops -- are policies, said
    # in `AzusaGame.journey_of_discovery`, not missing clauses.
    "Journey of Discovery",
    "Cultivate", "Kodama's Reach", "Seek the Horizon",
    "Realms Uncharted",
    "Regrowth", "Animist's Awakening", "Genesis Wave",
    # (Life from the Loam CUT 2026-10-03 for Mossborn Hydra)
    # counters that double per landfall, on a trampler -- all of it modelled
    # (§0z101's table); committed 2026-10-03
    "Mossborn Hydra",
    # sac-for-value (token fodder only)
    "Perilous Forays", "Momentous Fall",
    # LAND ANIMATION LEFT THIS DECK on 2026-09-10. Sylvan Awakening, Rude
    # Awakening and Nissa, Worldwaker were all here -- the animations were
    # real continuous effects with per-card durations as of 2026-09-07, and
    # Nissa moved here from KNOWN_BLIND the same day -- and all three were cut
    # for Ancient Greenwarden, Greensleeves and Springheart Nantuko (§0y).
    # SYLVAN AWAKENING CAME BACK on 2026-09-30 when the owner moved
    # Greenwarden's cut to Oblivion Stone (§0z88); the other two scripts
    # remain in edhmc/azusa.py for diag_azusa_animation.py.
    # SYLVAN AWAKENING LEFT for PARTLY_MODELLED on 2026-11-15 (§0z209 item 9):
    # its reach and indestructible are carried and read by nothing. BACK
    # 2026-11-17 (§0z231): both are read (`indestructible_granted`,
    # `reach_granted`), so every clause is.
    "Sylvan Awakening",
    #
    # Nissa, Vastwood Seer // Sage Animist is NOT affected and stays: §0s found
    # the Nissas were never the animation story, and she is a top-five card.
    "Sol Ring", "Harmonize", "Eye of Ugin",
    # Kozilek and Ulamog moved to PARTLY_MODELLED on 2026-10-06 (§0z114):
    # both have a clause the engine does not model, and Kozilek's cast draw
    # was missing entirely while this set claimed it.
    # THE CARD SCREEN'S LEADERS (candidates, §0z388), every clause
    "Primeval Bounty", "Lumra, Bellow of the Woods",
    "Essence Warden",                          # candidate, §0z401
}


# Written 2026-10-01 with the deck, from the owner's spreadsheet. Membership is
# a claim that edhmc.trostani implements the card's text; the module docstring
# names every policy (Karmic Guide's echo declined, Processor's life, Sylvan
# Library's floor, Greater Good once a turn) and each is a knob.
SCRIPTED_TROSTANI = {
    # the token engine -- one token path, every doubler said once there
    "Soul of Eternity",          # */* = life, and encore {7}{W}{W}
    "Bramble Sovereign",         # copies YOUR nontoken creatures; the pod's are a count
    "Seedborn Muse",             # a round of instant-speed abilities per opponent
    "Growing Ranks", "Nesting Dovehawk", "Caretaker's Talent",
    "Phyrexian Processor", "God-Pharaoh's Gift", "King Darien XLVIII",
    "Queen Allenal of Ruadach", "Wurmcoil Engine", "Dawn of Hope",
    "Anointed Procession", "Parallel Lives",
    # Primal Vigor's symmetric half -- the OPPONENTS' tokens doubled -- is the
    # pod's abstract board growth (§4), as in rendmaw, where it is SCRIPTED
    # through the same reading.
    "Primal Vigor",
    # value and recursion
    "Sun Titan", "Karmic Guide", "Eternal Witness", "Timeless Witness",
    "Ulvenwald Hydra", "Selfless Spirit",
    # engines and the payoff
    "Mirari's Wake", "Sylvan Library", "Alhammarret's Archive",
    "Aetherflux Reservoir", "Defense of the Heart",
    # tutors -- Chord's convoke included
    "Chord of Calling", "Green Sun's Zenith", "Worldly Tutor",
    "Enlightened Tutor", "Eladamri's Call", "Congregation at Dawn",
    # ramp
    "Sol Ring", "Arcane Signet", "Talisman of Unity", "Birds of Paradise",
    "Elvish Mystic", "Avacyn's Pilgrim", "Sylvan Caryatid",
    "Sakura-Tribe Elder", "Wood Elves", "Farhaven Elf", "Solemn Simulacrum",
    "Skyshroud Claim",
}


SCRIPTED_SAGA = {
    # A DRAFT (§0z286): no table is built for it, and these labels exist so
    # the ledger's coverage check passes and the first table, when the
    # owner's list arrives, prints under honest headings.
    # Sagas whose every chapter is modelled (`edhmc/saga.py`, CHAPTERS)
    "Summon: Knights of Round", "The Mending of Dominaria", "City of Death",
    "Of Herbs and Stewed Rabbit", "Summon: Good King Mog XII",
    "The First Iroan Games", "Three Blind Mice", "Battle for Bretagard",
    "Welcome to Sweettooth", "The Hunger Tide Rises", "Summon: Fat Chocobo",
    "Summon: Choco/Mog", "History of Benalia", "Leaves from the Vine",
    "The Mountain-king's Return", "Down in the Valley",
    "Origin of the Avengers", "Song of Freyalise", "The Birth of Meletis",
    "Tale of Tinúviel",
    # Branch of Boseiju's reach through `reach_granted` (§0z322), its last
    # gap
    "Boseiju Reaches Skyward",
    # every chapter modelled since a keyword granted to one creature is
    # (`opponents.keyword_granted`, §0z321): trample, first strike, double
    # strike
    "Summon: Titan", "The Weatherseed Treaty", "Origin of the Hulk",
    "The Huntsman's Redemption", "Triumph of Gerrard", "Origin of Spider-Man",
    # §0z322: III's "the creature with the greatest power" against the pod's
    # bodies' power (`_fenrir_3`); I and II were modelled
    "Summon: Fenrir",
    # payoffs: lore counters, enchantment-cast draws, constellation,
    # proliferate
    "Satsuki, the Living Lore", "Sythis, Harvest's Hand",
    "Enchantress's Presence", "Setessan Champion", "Eidolon of Blossoms",
    "Mesa Enchantress", "Verduran Enchantress", "Satyr Enchanter",
    "Evolution Sage", "Grateful Apparition",
    # ramp
    "Sol Ring", "Arcane Signet", "Rampant Growth", "Nature's Lore",
    "Three Visits", "Farseek", "Cultivate", "Kodama's Reach", "Wood Elves",
}

# THE DATHON DRAFT (§0z287) is saga_v1 slot for slot with its white cards
# swapped (`dathon_v1.SWAPS`): a shared card keeps saga's label, derived
# here rather than typed twice, and the swapped-in cards are labelled below.
from edhmc.decks import dathon_v1 as _DATHON
SCRIPTED_DATHON = (SCRIPTED_SAGA - set(_DATHON.SWAPS)) | {
    "The Misty Mountains Cold", "Roar of Endless Song",
    "The First Tyrannic War", "Song of Eärendil", "The Bath Song",
    "The Apprentice's Folly", "Fable of the Mirror-Breaker",
    "Inexorable Tide", "Flux Channeler", "Thrummingbird",
    "Ezuri, Stalker of Spheres", "Chong and Lily, Nomads",
}

# THE OWNER'S DATHON LIST (§0z290): a card it shares with the Dathon draft
# keeps the draft's label, derived below once PARTLY_MODELLED exists
# (`_DATHONLIST_SHARED`); these are the cards no Saga list ran before.
from edhmc.decks import dathonlist_v1 as _DATHONLIST
_DATHONLIST_NAMES = {c.name for c in _DATHONLIST.build()[0] if not c.is_land}
SCRIPTED_DATHONLIST = ({n for n in SCRIPTED_DATHON
                        if n in _DATHONLIST_NAMES} | {
    # Sagas whose every chapter is modelled; Heaven Sent's Clues and its
    # exile-and-recast (§0z299, pinned HS1-HS3), in the list since §0z302
    "All Good Things...", "The Aesir Escape Valhalla", "Heaven Sent",
    # engines: Herald's cost and life, Wildsear's cascade, the counter
    # removers, Pia's search, Rydia's rummage and Summon
    "Herald of the Pantheon", "Wildsear, Scouring Maw", "Power Conduit",
    "Pia, Aether Ascetic", "Rydia, Summoner of Mist",
    # Geist of Saint Thalia's {1} off a noncreature spell (`cost_of`, pinned
    # GT), its body and generated flying; in O'aka's position since §0z320
    "Geist of Saint Thalia",
    # ramp: Birds, the land Auras; Llanowar Elves, the shared mana-creature
    # rule (§0z296)
    "Birds of Paradise", "Wild Growth", "Utopia Sprawl", "Fertile Ground",
    "Llanowar Elves",
    # Exploration's extra land drop (`turn_land_drops`, §0z296, pinned RB),
    # in the list since §0z302
    "Exploration",
    # draw: the pod's taxes (`pod_mana`); Eternal Witness's ranked return
    "Eternal Witness",
    # (Sylvan Library, the shared rule, was cut for Cloud Key in §0z312.)
    # §0z312's adds, every clause pinned (§0z304: CK, TV): Cloud Key's {1}
    # off the chosen type (`cloud_key_type`), Thought Vessel's {C} and no
    # maximum hand size (the generated NO_MAX_HAND_SIZE)
    "Cloud Key", "Thought Vessel",
    # (Argothian Enchantress, SCRIPTED for its shroud since §0z291, was cut
    # for Exploration in §0z302.)
    # protection: `opponents.PROTECTION`, held up and spent by
    # `try_protect`, as rendmaw's is (SCRIPTED there)
    "Heroic Intervention",
    # THE CARD SCREEN'S LEADERS (candidates, §0z388), every clause
    "Doubling Season", "Summon: Fat Chocobo",
    "The Hunger Tide Rises", "Flux Channeler",
})

# ---------------------------------------------------------------------------
# PARTLY MODELLED — the third category (2026-09-10, queued items 14 and 14b)
# ---------------------------------------------------------------------------
# The two-way split was a lie for five cards, and CLAUDE.md had asked for this
# category twice: "the project needs a third category, PARTLY MODELLED, where
# A LOW SCORE MEANS NOTHING AND A HIGH SCORE MEANS SOMETHING."
#
# That asymmetry is the whole definition. These cards have a real, implemented
# component -- a body that attacks, a draw that happens -- and a missing one,
# and every missing component here UNDERSTATES. So:
#
#   a HIGH score is evidence. The card cleared the bar on the half that works,
#   and the missing half can only add to it.
#   a LOW score is NOT evidence, about the card or against it. It is the score
#   of a fraction of the card, and nobody knows what fraction.
#
# NEVER CUT ON A ROW IN THIS TABLE. Two swaps have already been withdrawn or
# refused on exactly this: a cut of Ashaya was staged and withdrawn (§0z), and
# Ka-Zar's best-scoring cut was Bane of Progress and was refused (§0z2).
#
# THE REASON IS REQUIRED, not decorative. A name in a set says "something is
# wrong here" and a reader cannot tell what; check_scripted_coverage() raises
# on an empty reason, and the reason is PRINTED in the table, so the row
# carries its own caveat to whoever reads it next.
PARTLY_MODELLED = {
    # 2026-10-01, with the deck. Each reason names the clause that is missing
    # and why it can only UNDERSTATE the card.
    "trostani": {
        "Elspeth, Sun's Champion":
            "MODELLED: +1 (three Soldiers, through the doublers) every turn and "
            "the -7 emblem (+2/+2 and flying for the team, read by "
            "flying_of). NOT: the -3, which would destroy your own Soul "
            "tokens and aims at a pod that is a creature count (§4). Loyalty "
            "only goes up -- the pod does not attack walkers. A floor on the "
            "-3, a ceiling on her survival; the +1 is most of the card.",
        "Selesnya Eulogist":
            "MODELLED: the 3/3 and its {2}{G} populate, as often as mana and "
            "a target allow. The target is a creature card in YOUR graveyard "
            "or, from pod turn `eulogist_opp_yard_turn` (4), one a round from "
            "the pod's graveyards, which are not modelled (§4). The row "
            "reads that knob as much as the card.",
        "Luminarch Ascension":
            "MODELLED: the {1}{W} 4/4 flying Angel at four quest counters. "
            "The counters are added once per pod ROUND, one per living "
            "opponent, and only in a round in which you lost no life -- a "
            "FLOOR, since the loss may have come on only one opponent's turn.",
        "Mimic Vat":
            "MODELLED: imprinting YOUR nontoken creatures as they die and the "
            "{3},{T} hasty copy, exiled at the end step. NOT: imprinting the "
            "pod's creatures, which die as a number (§4). A floor.",
        "Blade of Selves":
            "MODELLED: equip {4} on the best attacker and myriad's copies -- "
            "tokens ENTERING, so Trostani, the doublers and Caretaker's "
            "Talent see them -- exiled at end of combat. The copies join the "
            "one attack the pod model declares rather than each being forced "
            "at its own opponent (§0v).",
        "Mondrak, Glory Dominus":
            "MODELLED: the 4/4 and its token doubling on the one token path. "
            "NOT: '{1}{W/P}{W/P}, Sacrifice two other artifacts and/or "
            "creatures: Put an indestructible counter on Mondrak' -- a "
            "protection line, so the row is a floor.",
        "Sundering Growth":
            "MODELLED: 'then populate' -- held until there is a token to "
            "copy. NOT: 'destroy target artifact or enchantment', whose "
            "targets are the pod's (§4). A floor.",
        "Archon of Valor's Reach":
            "MODELLED: the 5/6 body with flying and trample (generated "
            "sets). NOT: 'Players can't cast spells of the chosen type' -- "
            "the pod casts no typed spells here (§4). Vigilance is inert, "
            "since your creatures never block. A floor.",
        "Angel of Sanctions":
            "MODELLED: the 3/4 flier and embalm {5}{W} (a token copy, which "
            "Trostani and the doublers see). NOT: the ETB exile of an "
            "opposing nonland permanent (§4). A floor.",
        "Greater Good":
            "MODELLED: sacrifice a creature, draw its power, discard three -- "
            "once a turn, with two cards or fewer in hand, on a body the "
            "library can afford. NOT: the instant-speed sacrifice in response "
            "to removal, which is where the card is best. A floor.",
        "Lightning Greaves":
            "MODELLED: shroud on Trostani (`shroud_sources`). NOT: haste -- "
            "the Greaves never move off the commander, so a Soul of Eternity "
            "cast this turn does not swing. A floor.",
    },
    "karlov": {
        # §0z151.
        "Kalitas, Traitor of Ghet":
            "MODELLED: the 3/4 lifelink body, and under POD_V4 the "
            "replacement -- a pod creature that would die is exiled and you "
            "get a 2/2 Zombie, so karlov's death triggers do not hear it "
            "(every pod body read as nontoken, an overstatement). NOT: "
            "'{2}{B}, sacrifice another Vampire or Zombie: two +1/+1 "
            "counters'. A floor on that half.",
        # Item 24's change 4 (§0z139).
        "Sensei's Divining Top":
            "MODELLED: '{1}: look at the top three, put them back in any "
            "order' ONCE A TURN before the draw (the owner's policy), paid from "
            "mana left up through the pod's turn or else in the upkeep, in the "
            "shared want order (the missing combo half first); and '{T}: "
            "draw a card, then put this on top' (§0z382, `top_tap`): in "
            "response to its removal, for a land or a castable spell the "
            "spin left on top, and past a card the Citadel cannot play. Top "
            "is then the next draw and is cast again. NOT: a second spin "
            "after a shuffle. A floor.",
        "Enlightened Tutor":
            "MODELLED: an artifact or enchantment put on top, the shared want "
            "order's pick -- the missing half of the Exquisite Blood loop "
            "first, else priority. NOT: the answer a pilot fetches for the "
            "TABLE: the search does not read what the pod has out. A floor.",
        "Umezawa's Jitte":
            "MODELLED (item 24): equip {2} at the end of the first main "
            "phase, two charge counters whenever the holder attacks (it deals "
            "combat damage to a player or to the pod's chump blocker), "
            "'-1/-1' on a combo or engine creature the counters kill "
            "(`jitte_minus`, §0z372), and every other counter spent at once "
            "on 'you gain 2 life', one lifegain EVENT each. NOT: the +2/+2 "
            "mode (a policy choice -- an event is worth more here); and "
            "counters are lost with a holder that dies in the same combat "
            "damage. A floor.",
        "Ginger, Queen of Sweets":
            "Two clauses of three are modelled and the third is a POLICY "
            "omission rather than a gap. MODELLED: the ETB crown "
            "(opponents.become_monarch), the Gingerbrute at each of the four "
            "upkeeps while you hold it, the token's HASTE, and its '{2}, {T}, "
            "Sacrifice: gain 3 life' -- which in this deck is a lifegain "
            "EVENT and not merely three life. NOT MODELLED, and named: (1) "
            "the Gingerbrute's '{1}: can't be blocked except by creatures "
            "with haste', which the pod's blocks do not read -- so an evasive "
            "attacker is scored as a ground one; and (2) Ginger's OWN '{2}, "
            "{T}, Sacrifice Ginger: you gain 6 life', deliberately "
            "unimplemented because a pilot who sacrifices her ends the token "
            "engine and the crown that feeds it, and a greedy sacrifice "
            "policy is the exact shape of the four conservatisms in "
            "CLAUDE.md's policy table. Both make the row a FLOOR. And the "
            "pod's three upkeeps are taken before pod_phase can take the "
            "crown, which makes the TOKEN COUNT a ceiling by at most two in "
            "the round it changes hands -- so the row is bounded on both "
            "sides and neither bound is tight.",
        # Bloodthirsty Conqueror and South Wind Avatar moved to SCRIPTED in
        # item 46 (§0z197 D): deathtouch, their one NOT, is read now.
        "Slaughter Specialist":
            "MODELLED: the 3/3, and 'each opponent creates a 1/1' on entering "
            "-- +1 to each opponent's creature count and three opponent "
            "creatures entering for the soul sisters, and 'whenever a "
            "creature an opponent controls dies, put a +1/+1 counter on this "
            "creature' (`on_pod_creature_deaths`, "
            "this label called it unmodelled until §0z323).",
        # §0z323: listed as SCRIPTED with a clause the engine does not run.
        "Authority of the Consuls":
            "MODELLED: 'whenever a creature an opponent controls enters, you "
            "gain 1 life', and 'creatures your opponents control enter "
            "tapped' (`pod_statics.YOUR_TAPPERS`, §0z372).",
        "Blind Obedience":
            "MODELLED: extort, and 'creatures your opponents control enter "
            "tapped' (see Authority of the Consuls). NOT: their artifacts, "
            "whose mana is there the turn they are cast. A floor.",
        "Vito, Thorn of the Dusk Rose":
            "MODELLED: 'whenever you gain life, target opponent loses that "
            "much life' the Exquisite Blood loop, and '{3}{B}{B}: creatures "
            "you control gain lifelink until end of turn' as two attackers "
            "without it are declared, on mana the main phase left "
            "(`lifelink_abilities`, §0z372).",
        "Vizkopa Guildmage":
            "MODELLED: as the Exquisite Blood loop's other half. And both "
            "{1}{W}{B} abilities as attacks are declared, on mana the main "
            "phase left (`lifelink_abilities`, §0z372): lifelink for the "
            "strongest attacker, then 'whenever you gain life this turn, each "
            "opponent loses that much'. NOT: either at any other time. A "
            "floor.",
        "Dawn of Hope":
            "MODELLED: 'whenever you gain life, you may pay {2}; if you do, "
            "draw a card' (with the decking guard, §0z323); '{3}{W}: create a "
            "1/1 white Soldier creature token with lifelink' on the mana the "
            "turn left (§0z389). NOT: a Soldier at any other time. A floor.",
        "Swiftfoot Boots":
            "PARTLY: shroud for your best creature while the Boots are on the "
            "battlefield. NOT: the equip {1} (free here) and haste (never "
            "given). Bounded both ways: a free equip is a ceiling, no haste a "
            "floor.",
        # LEFT KNOWN_BLIND 2026-09-29 (§0z78).
    },
    "rendmaw": {
        # Moved from SCRIPTED (§0z197 C, queue item 46): its row was a floor
        # printed under MODEL-EVALUATED, where a low score reads as evidence.
        "Woe Strider":
            "MODELLED: the 3/2 and 'When this creature enters, create a 0/1 "
            "white Goat creature token' (`script=\"woe_strider\"`, "
            "`engine.run_etb`); 'Sacrifice another creature' as a free outlet "
            "beside Ashnod's Altar for Blood Artist and The Meathook Massacre "
            "(`engine.woe_strider_outlet`, the Altar's rule); and escape "
            "({3}{B}{B}, exile four other cards: cast from the graveyard with "
            "two +1/+1 counters, `engine.woe_strider_escape_option`, "
            "§0z227). NOT: the scry (item 4). A floor.",
        # §0z151: its first line is Ohran Frostfang's, and is read now.
        "Bow of Nylea":
            "MODELLED: 'Attacking creatures you control have deathtouch' "
            "(`opponents.deathtouch_of`) -- worth +0.0004 ±0.0004 at T20, "
            "since a chump blocker dies without it. NOT: the four {1}{G}, "
            "{T} modes (a counter, 2 to a flier, 3 life, four cards back "
            "under the library). A floor.",
        # The owner's multi-type batch, 2026-10-10 (§0z125). Candidates.
        "H.E.R.B.I.E., Lovable Robot":
            "MODELLED: the 1/1 flier, {T}: Add {C} (a summoning-sick mana "
            "creature), and the surveil at the beginning of combat after a "
            "noncreature spell (`herbie_surveil`, lorehold's land-binning "
            "rule). NOT: '{1}, {T}: Add one mana of any color' -- a net-zero "
            "filter the payment solver cannot express. A floor on fixing.",
        # The Swarmweaver LEFT 2026-11-17 for SCRIPTED (§0z232): its
        # delirium deathtouch, the one clause missing, is read both ways.
        "Dalek Squadron":
            "MODELLED: menace, and myriad -- a 3/3 menace copy per other "
            "living opponent, tapped and attacking, exiled after combat. NOT: "
            "'attacking THAT player': the copies join the one attack "
            "`combat_damage` splits, so their targets are the pilot's plan, "
            "not one each. A slight CEILING (Furygale Flocking's caveat).",
        # Scrap Trawler LEFT PARTLY on 2026-09-30 (§0z89): its reason said
        # no noncreature artifact is ever destroyed, and the pod's
        # `ae_removal` destroys them. It is SCRIPTED_RENDMAW now.
        # --- LEFT KNOWN_BLIND 2026-09-29 (§0z78). The triage back-test
        # (§0z66) proved the engine acts on each; every missing clause below
        # understates. Oracle text read from Scryfall the same day. ---
        # Overwhelming Stampede LEFT PARTLY 2026-09-30: its one gap was
        # trample, modelled since §0z92. SCRIPTED_RENDMAW now.
        "Hagra Mauling":
            "MODELLED: the back face, Hagra Broodpit (enters tapped, {T}: add "
            "{B}), played when the engine needs a land. And the front face's "
            "'Destroy target creature' as an answer "
            "(`opponents.ANSWERS`), at a combo or engine creature.",
        # --- §0z85 ---
        "Shigeki, Jukai Visionary":
            "MODELLED: the 1/3, which stays home, and '{1}{G}, {T}, return "
            "Shigeki to hand: reveal four, a land onto the battlefield "
            "tapped, the rest to the graveyard' at the end step, while the "
            "library holds more than `shigeki_min_library`. NOT: Channel -- "
            "'{X}{X}{G}{G}, discard: return X nonlegendary cards from your "
            "graveyard to your hand'. A floor.",
    },
    "azusa": {
        "Greater Good":
            "MODELLED since §0z345 (a row measured before it is a blank): "
            "in response to removal, a doomed creature of power 4 or more is "
            "sacrificed for its power in cards, then three are discarded. "
            "And once a turn after combat, at power `greater_good_min` (6) "
            "with three cards or fewer in hand (§0z389). A floor.",
        # The owner's proposal, 2026-11-22 (§0z249).
        "Hexhaven Invigorator":
            "MODELLED: the 6/6 vigilance body, and 'whenever this creature is "
            "dealt damage' in the pod's combat -- blocked when it attacks, or "
            "blocking the pod's attacks at you and your walkers -- for up to "
            "that many `land_rank` lands onto the battlefield tapped, each a "
            "landfall. NOT: damage from the pod's spells and wipes . And the "
            "pod's blocks do not know the trigger, where a real opponent "
            "declines to block it: the combat half is a CEILING.",
        "Mind's Eye":
            "MODELLED (§0z246, item 52): each card an opponent draws, its "
            "draw step's and those of its spells and engines (§0z348), and "
            "you pay {1} from what you left untapped on your turn, when the "
            "draw is safe. NOT: mana held up FOR it -- the pilot spends first "
            "and pays from the rest. A floor.",
        # Item 24's change 4 (§0z139).
        "Sylvan Scrying":
            "MODELLED: a land to hand, `AzusaGame.land_rank`'s: a fetch, then "
            "green, then untapped. NOT: the utility lands' own abilities as a "
            "reason to fetch them (Eye of Ugin's search, Nykthos's mana, or "
            "Strip Mine for a pod land, §0z344). A floor.",
        "Crop Rotation":
            "MODELLED: a tapped land sacrificed (a land death: the graveyard, "
            "Titania) for `land_rank`'s land onto the battlefield, a fetch "
            "cracked at once -- two or three landfall triggers for {G}. NOT: "
            "fetching a utility land for its ability, or a land that answers "
            "the table; the sacrifice is taken at resolution. A floor.",
        "Memory Jar":
            "MODELLED (§0z228): {T}, sacrifice -- your hand exiled, seven "
            "drawn after the draw step, before the land drops, when the hand "
            "holds `memory_jar_hand` (2) or fewer and the draw cannot deck "
            "you; at your end step the seven left are discarded (a land there "
            "is playable from the graveyard) and the hand returns. NOT: the "
            "pod's half -- each opponent's seven, with their instants, for "
            "your turn (the pod holds real cards now; its seven are not "
            "dealt). A CEILING by that half, a floor by the crack's timing "
            "(never the turn it is cast).",
        "Storm Cauldron":
            "MODELLED (§0z135): your extra land drop, and every land tapped "
            "for mana returning to hand to be replayed by the drops left -- "
            "one more mana and one more landfall a drop. NOT: the pod's half "
            "(their lands bounce too and they get the drop), which slows them "
            "-- a floor. Pilot rules: token lands and Ashaya creature-lands "
            "are not tapped under it.",
        # §0z114; the reasons corrected 2026-11-15 (§0z209 items 10-12):
        # annihilator sacrifices creatures.
        "Kozilek, Butcher of Truth":
            "MODELLED: the cast draw; annihilator 4 as the defender's four "
            "smallest BODIES sacrificed, each a death (`kill_pod_count`). "
            "APPROXIMATE: the defender is the opponent on the least life, not "
            "the one attacked. "
            "Its graveyard shuffle is a step late (`titan_shuffle`, §0z389).",
        "Ulamog, the Infinite Gyre":
            "MODELLED: indestructible; annihilator 4 as Kozilek's, the same "
            "approximation; the cast trigger 'destroy target permanent' as a "
            "answer (`opponents.ANSWERS`), and Kozilek's graveyard shuffle "
            "(§0z389).",
        "Bane of Progress":
            "MODELLED (§0z258, `bane_text`): the ETB destroys your artifacts "
            "and enchantments, artifact lands (Scene of the Crime, a land "
            "death), your Treasures and Clues, and the pod's artifact and "
            "enchantment ROUTE PIECES -- a counter for each; it fires when a "
            "tutor or Genesis Wave puts it in (§0z212). The pilot responds "
            "(`bane_response`): cracks the Clues the mana pays for and "
            "sacrifices its Treasures for floating mana first. The pod's "
            "other artifacts and enchantments go too, a counter each "
            "(§0z344). It is cast with no gate on either side -- a policy.",
        # --- LEFT SCRIPTED 2026-11-15, the oracle re-audit (§0z209, whose
        # item numbers these cite; docs/ORACLE_AUDIT_AZUSA.md). Each row
        # printed under MODEL-EVALUATED while a clause was missing. ---
        "Nylea's Intervention":
            "MODELLED: 'search your library for up to X land cards', at the "
            "X the mana pays (§0z248) -- ANY land, the best by `land_rank`, "
            "a fetch first (§0z256). NOT: the mode that "
            "deals twice X damage to each creature with flying. The pod's "
            "bodies carry ONE flag for flying or reach (`PodBody.reach`, "
            "A1's 'fliers plus reach' share), so 'each creature with flying' "
            "cannot be read without inventing the split -- a flagged gap, "
            "not a guess (§0z256). A floor.",
    },
    "tivit": {
        "Rhystic Study":
            "MODELLED (§0z246, item 52): every spell the pod casts -- "
            "creatures, removal, wipes, counterspells -- and whether its "
            "caster pays {1}, from what it has left over after its turn's "
            "spending and the mana it keeps up for yours. The draws are taken "
            "in your upkeep. The pod plays real decks (§0z348), so its draw "
            "and ramp spells count too.",
        "Promise of Loyalty":
            "'Each player puts a vow counter on a creature they control and "
            "SACRIFICES THE REST': each player keeps one (§0z118 -- until "
            "then the model kept none). The vow, 'can't attack you or "
            "planeswalkers you control', is a counter on the creature each "
            "opponent keeps (`opponents.vow`, §0z372). "
            "Sacrifice gets around indestructible: "
            "WIPE_IGNORES_INDESTRUCTIBLE.",
        "Magister of Worth":
            "The CONDEMNATION half is implemented (2026-09-12): a symmetric "
            "wipe that spares only itself, conditional on the council vote. "
            "GRACE -- 'EACH PLAYER returns each creature card from their "
            "graveyard to the battlefield' -- is everybody's: yours, and the "
            "creature cards of the pod's real graveyards (`pod_copies.grace`, "
            "§0z372). An opponent votes grace when that gains it more "
            "than the wipe does (§0z382).",
        # --- LEFT KNOWN_BLIND 2026-09-29 (§0z78). The vote is a clause of
        # its own: `voting.council` / `voting.dilemma` cast it correctly, and
        # Grudge Keeper, Model of Unity and the extra-vote creatures read it.
        # What each card DOES with the result needs opposing permanents,
        # spells or hands (§4), and every one of those effects helps you, so
        # each row is a floor. ---
        "Split Decision":
            "MODELLED: the will-of-the-council vote. NOT: countering or "
            "copying the target instant or sorcery -- the pilot casts it in "
            "the main phase, with nothing on the stack. A floor.",
        "Bite of the Black Rose":
            "MODELLED (§0z348): the vote; psychosis, 'each opponent discards "
            "two cards' of its real hand; sickness, which kills the pod's "
            "creatures of toughness 2 or less. NOT: a survivor's -2/-2 until "
            "end of turn.",
        "Capital Punishment":
            "MODELLED: the council's dilemma vote, and since §0z348 'each "
            "opponent sacrifices a creature for each death vote and discards "
            "a card for each taxes vote'.",
        "Expropriate":
            "MODELLED: an extra turn per time vote -- the half that wins "
            "games. And 'for each money vote, gain control of a permanent "
            "owned by the voter' (`pod_theft.to_you`, §0z372): its strongest "
            "creature or best rock, else a land. NOT: what a stolen card's "
            "text does beyond its size, flying or mana. A floor.",
        "Council's Judgment":
            "MODELLED: the vote, and since POD_V4 is the default (§0z138, "
            "§0z140) its exile. You vote for what `answer_target` aims at, "
            "each opponent for what it most wants gone of the others', never "
            "yours (§0z382); every permanent tied for the most goes. Held "
            "while there is nothing to aim at.",
        # --- rewritten §0z83: the votes are on their real chapters now ---
        "Vault 11: Voter's Dilemma":
            "MODELLED: chapter I's 1/1 Human Soldier per opponent, and the "
            "votes of chapters II and III on the draw steps they fall on "
            "(`saga_step`), then the sacrifice; since POD_V4 is the default "
            "(§0z138, §0z140) each destroys every creature tied for the most "
            "votes: yours on a pod creature, each opponent's on the one it "
            "most wants gone, yours included (§0z382). With no creature to "
            "name, everybody draws.",
        "Trial of a Time Lord":
            "MODELLED: chapters I-III's 'exile target nontoken creature an "
            "opponent controls' as answers, I as it is cast "
            "(`opponents.ANSWERS`), II and III on any creature (§0z372), and "
            "the chapter IV vote, then the sacrifice, the exiled creatures "
            "back when innocent wins (`trial_ends`).",
        # --- LEFT SCRIPTED 2026-11-15, the oracle re-audit (§0z207, whose
        # item numbers these cite; docs/ORACLE_AUDIT_TIVIT.md). Each row
        # printed under MODEL-EVALUATED while a clause was missing. ---
        "Kambal, Profiteering Mayor":
            "MODELLED: 'whenever one or more tokens you control enter, each "
            "opponent loses 1 life and you gain 1 life', once per batch "
            "(§0z118). And 'whenever one or more tokens your opponents "
            "control enter, for each of them, create a tapped token that's a "
            "copy of it', once each turn (§0z267).",
        # Nightblade, Disciple and Marionette: item 8 FIXED 2026-11-15
        # (§0z214) -- a creature token dying and an artifact reaching the
        # graveyard are heard now. What stays partial is said per card.
        "Nadier's Nightblade":
            "MODELLED (§0z214): every token of yours leaving -- a Treasure, "
            "Clue, Food or Powerstone sacrificed, a creature token dying in "
            "combat, to a wipe or to Promise of Loyalty, every token of "
            "Coercive Portal's carnage -- each opponent 1 AND you 1 (the life "
            "was modelled nowhere before). APPROXIMATE: in a wipe each death "
            "reads the Nightblade still on the battlefield, so one destroyed "
            "earlier in the same event misses the tokens after it (CR "
            "603.10a looks back), except in Portal's carnage. A floor.",
        "Disciple of the Vault":
            "MODELLED (§0z214): an artifact of yours put into a graveyard "
            "from the battlefield -- tivit's sacrifices, Portal's carnage, an "
            "artifact creature dying, a rock the pod's removal destroys -- as "
            "a 1/living share of each opponent (`disciple_share`; the text "
            "targets ONE, item 25). An opponent's artifact too, where it is a "
            "permanent of its board (§0z344). A floor.",
        "Marionette Master":
            "MODELLED (§0z214): 'target opponent loses life equal to this "
            "creature's power' on every artifact of yours put into a "
            "graveyard from the battlefield, at the opponent closest to "
            "dying. APPROXIMATE: fabricate 3 is always counters (a policy: "
            "never the three Servo artifacts, item 24) and the power a "
            "constant 4. Bounded both ways.",
        "Soulherder":
            "MODELLED: the end-step blink of Tivit, and a +1/+1 counter for "
            "each creature exiled from the battlefield (§0z269); with no "
            "Tivit to take, `OTHER_BLINKS`' creatures (§0z389). NOT: a "
            "Magister of Worth, left alone. A floor.",
        "Cyberdrive Awakener":
            "MODELLED: the flier, the flying it gives your other artifact "
            "creatures, and the ETB's attackers: each token you had since "
            "the turn began attacks as a 4/4 flier (§0z273). NOT: the real "
            "noncreature artifacts it animates, which stay home. A floor.",
        "Tamiyo's Journal":
            "MODELLED: 'at the beginning of your upkeep, investigate', and "
            "'{T}, Sacrifice three Clues: Search your library for a card' at "
            "your end step with three Clues left idle (§0z272). NOT: Clues "
            "kept back for it. A floor.",
        "Model of Unity":
            "MODELLED: '{T}: Add one mana of any color' and your scry 2 "
            "after every vote (§0z271). NOT: the scry of an opponent who "
            "voted with you: a slight ceiling.",
        "Monologue Tax":
            "MODELLED (§0z246, item 52): each opponent that casts a second "
            "spell in a turn -- its own or yours -- counted from the pod's "
            "own casting; the Treasures are made in your upkeep. The pod "
            "plays real decks (§0z348), so its draw and ramp spells count "
            "too.",
        "Mechanized Production":
            "MODELLED (§0z270): it enchants your biggest pile of tokens, or a "
            "real artifact with none; a copy each upkeep, and the win at "
            "eight of a name. NOT: the pod's removal choosing it for the win "
            "it threatens beyond its `threat` score.",
        "Havengul Laboratory // Havengul Mystery":
            "MODELLED: '{4}, {T}: Investigate' at the end step on the mana the "
            "turn left (§0z112); the transform after three Clues sacrificed "
            "in a turn, the creature the Mystery returns, and its '{T}, Pay 1 "
            "life: Add {B}' (§0z274).",
        "Torment of Hailfire":
            "MODELLED: X is every mana the turn affords (§0z248), and each "
            "opponent chooses 3 life, a permanent or a card from its real "
            "hand (§0z348). NOT: a Treasure's later "
            "worth when X spends it. The opponents' choice is a policy: spare "
            "cards first, and what they need only when it would kill them.",
        "Trap the Trespassers":
            "MODELLED (§0z382): a stun counter a vote, and tapped. You vote "
            "for the pod's biggest attacker, each opponent for the rival "
            "creature it fears most; cast in your main phase, so the "
            "creatures neither block you nor attack next turn. NOT: held up "
            "for an opponent's turn. A floor.",
    },
    "lorehold": {
        "Bolt Bend":
            "MODELLED (§0z400): held for a spot removal aimed at Lorehold or "
            "a creature of mana value 4 or more, {3} less with a creature of "
            "power 4. NOT: the creature the removal is turned on. A floor.",
        "Sejiri Shelter":
            "MODELLED: a land, or held up to blank a spot removal aimed at a "
            "creature. NOT: the removal's colour, which always matches (a "
            "ceiling), nor the protection for the rest of the turn.",
        "Impulsivity":
            "PARTLY: the 7/5 and its free recast are modelled (candidate, "
            "§0z388), and encore ({7}{R}{R} from the graveyard: a hasty copy "
            "for each opponent, §0z393); an instant or sorcery in an "
            "OPPONENT'S graveyard is not. A floor.",
        "Smothering Tithe":
            "MODELLED (§0z246, item 52): each opponent's draw step -- every "
            "turn, its first included (103.8c) -- and whether it pays the "
            "{2}, from what it has left over after its turn's spending and "
            "the mana it keeps up for yours. Draws of its own spells and "
            "engines count too (§0z348); lorehold's draws you force (Reforge "
            "the Soul) are never paid, the owner's 2026-10-22 call, a small "
            "ceiling.",
        # §0z151: "can't be countered" exists since 2026-10-22.
        "Hexing Squelcher":
            "MODELLED: 'This spell can't be countered' and 'Spells you "
            "control can't be countered' (`opponents.uncounterable`): the "
            "table keeps its counterspell for a spell it can counter, and "
            "ward -- pay 2 life on it and (its grant) your other creatures: "
            "the pod's spot removal pays the life or aims elsewhere "
            "(`opponents.ward_choice`, §0z224).",
        # Item 24's change 4 (§0z139).
        "Gamble":
            "MODELLED: any card to hand by the shared want order, then a "
            "random discard among the whole hand (the card found included) "
            "that fires the discard triggers; cast holding `gamble_min_hand` "
            "(2) other cards. NOT: the answer a pilot fetches for the TABLE, "
            "or a miracle target set up for the next window. A floor.",
        # The owner's second batch, 2026-10-09.
        "Furygale Flocking":
            "MODELLED: {1} less per instant and sorcery in the graveyard, on "
            "the hardcast AND the miracle {2} (`self_reduction`); two 3/3 "
            "flying tokens per living opponent, unsick the turn they are made. "
            "NOT: 'attack THAT opponent' -- the six join the one attack "
            "`combat_damage` splits across the pod rather than going two at "
            "each player, so the split is the pilot's, a slight CEILING.",
        "Gideon's Phalanx":
            "MODELLED: four 2/2 Knights with vigilance: an attacking Knight "
            "stays untapped to block (§0z186, A2). NOT: spell mastery's "
            "indestructible, which matters only cast in response to a wrath "
            "-- the pod's removal is a round no miracle window overlaps, and "
            "`try_protect` cannot hold up a seven-mana spell. A FLOOR; "
            "`phalanx_mastery` counts when it would have applied.",
        "Raphael's Technique":
            "MODELLED: Reforge the Soul's `wheel` (discard the hand, draw "
            "seven, declined when seven would deck you); each opponent wheels "
            "its real hand too (`pod_decks.they_wheel`, §0z348). NOT: Sneak "
            "{2}{R}, which returns an unblocked attacker -- usually the "
            "commander, whose recast costs more than the sneak saves -- and "
            "'may': the pilot always wheels.",
        "Immolating Gyre":
            "MODELLED: X = instants and sorceries in your graveyard, read on "
            "resolution; one-sided, through `resolve_own_wipe` and the wipe "
            "gate. The pod's creatures die by their real toughness. NOT: the "
            "pod's planeswalkers. A floor.",
        # Candidate, 2026-10-23 (the owner's Star Trek review). A symmetric
        # wipe, so PARTLY anyway; this names the clause more exactly.
        "Join the Collective":
            "MODELLED: 'destroy all creatures' through `resolve_own_wipe` and "
            "the wipe gate, and X 1/1 Borg tokens for the nonartifact "
            "creatures it destroyed (`join_the_collective`). CEILING: the "
            "pod's artifact creatures are counted as nonartifact. FLOOR: the "
            "wipe gate prices the wipe, not the tokens it leaves you. The "
            "symmetric-wipe caveat stands.",
        # The owner, 2026-10-09 (§0z123): "a difficult card to model, as there
        # are so many options depending on opponents board states".
        "Enlightened Tutor":
            "MODELLED: an artifact or enchantment from the library put ON TOP "
            "(`resolve_spell`'s tutor branch), which spends the next draw. "
            "NOT: the choice a pilot makes from the TABLE -- fetching the "
            "answer an opponent's board calls for, or the protection a "
            "threatened engine needs -- because the search does not read what "
            "the pod has out. The pick is Land Tax, then Sol Ring, through "
            "turn 4, and Arcane Bombardment after it (§0z371). A floor.",
        "Goldspan Dragon":
            "Staged 2026-09-26 (§0z69). MODELLED: the 4/4 flying haste body, "
            "a Treasure whenever it attacks, and Treasures tapping for TWO "
            "(`lorehold.available_mana`'s `per`), and since §0z77 'or becomes "
            "the target of a spell' when the pod's spot removal picks it "
            "(0.018 Treasures a game). NOT: the same trigger when "
            "`try_protect` blanks the removal -- that path names no target "
            "-- nor when your own spells target it. A floor by those.",
        "Volcanic Vision":
            "The RECURSION half is implemented (2026-09-13, §0z19): it "
            "returns the largest instant or sorcery from the graveyard to "
            "hand and exiles itself. So is the DAMAGE half, 'damage equal to "
            "that card's mana value to each creature your opponents control', "
            "against their real toughness. The pilot returns the largest "
            "card, whatever the board. §7.",
        "Borrowed Knowledge":
            "MODE 2 IS IMPLEMENTED as of 2026-09-11 ('discard your hand, then "
            "draw cards equal to the number of cards discarded this way'), "
            "including the discards, which is the half this deck's graveyard "
            "engines actually wanted. Mode 1, 'draw cards equal to the number "
            "of cards in TARGET OPPONENT'S HAND', counts the fullest real "
            "hand (`pod_decks.biggest_hand`, §0z348), and the pilot takes the "
            "mode that draws more. §0f.",
        # --- rewritten §0z83 ---
        "Pinnacle Monk":
            "MODELLED: the 2/2 body, its ETB 'return target instant or "
            "sorcery card from your graveyard to your hand' (the largest, "
            "Volcanic Vision's pick, `regrow_best_spell`), and the back face, "
            "Mystic Peak (enters tapped; the pay-3-life untapped option is "
            "not taken, a floor), and prowess (§0z393).",
    },
    "shilgengar": {
        "Smothering Tithe":
            "MODELLED (§0z246, item 52): each opponent's draw step -- every "
            "turn, its first included (103.8c) -- and whether it pays the "
            "{2}, from what it has left over after its turn's spending and "
            "the mana it keeps up for yours. Draws of its own spells and "
            "engines count too (§0z348); lorehold's draws you force (Reforge "
            "the Soul) are never paid, the owner's 2026-10-22 call, a small "
            "ceiling.",
        "Angel of Suffering":
            "MODELLED (§0z135): every point of damage dealt to you -- the "
            "pod's combat, painlands, Midnight Reaper -- prevented, and twice "
            "it milled (`engine.damage_you`). NOT: life LOSS and life "
            "payments. A floor.",
        # Revel in Riches moved to SCRIPTED (§0z208 item 17).
        # --- LEFT KNOWN_BLIND 2026-09-29 (§0z78). Each is a modelled body
        # -- flying from decks/_evasion.py -- with an unmodelled ability that
        # helps you. (Herald of War and Twilight Shepherd went on to SCRIPTED
        # in §0z84.) ---
        "Serra's Emissary":
            "MODELLED: the 7/7 flier, and protection from the chosen card "
            "type as `emissary_type` 'Creature' (§0z84): the pod's creatures "
            "cannot block yours and their combat damage does not reach you. A "
            "combat kill is an attack by those creatures (§0z346), so it is "
            "stopped too. NOT: a drain or a combo, rightly.",
        "Angel of Serenity":
            "MODELLED: the 5/6 flier, and its ETB at up to three of the pod's "
            "creatures -- a census answer since §0z263 (`opponents.ANSWERS`; "
            "§0z255 read it by hand), on its cast and on every other entry "
            "(§0z349). NOT: the graveyard half, never taken in a deck that "
            "reanimates (a policy); the return to hand tied to the Angel "
            "leaving. A floor.",

        "Angel of Despair":
            "MODELLED: the 5/5 flier, and 'When this creature enters, destroy "
            "target permanent' as an answer (`opponents.ANSWERS`, "
            "Vindicate's rule) -- on its cast since item 24, and on every "
            "other entry (the ultimate, Avacyn, Sun Titan's and the other "
            "returns) since §0z252. It is NOT held: it enters when it is cast "
            "or returned, and takes one of the opponents' creatures or "
            "permanents (§0z344, §0z349).",
        "Angel of the Ruins":
            "MODELLED: the 5/7 flying artifact creature, and Plainscycling "
            "{2} (`engine.cycle_step`, §0z226: cycled for a Plains card when "
            "the hand holds no land and the Angel cannot be cast next turn), "
            "and its ETB, 'exile up to two target artifacts and/or "
            "enchantments', as an answer at the pod's artifacts and "
            "enchantments (`opponents.ANSWERS`) -- on its cast since item 24, "
            "and on every other entry since §0z252. It is NOT held: it enters "
            "when it is cast or returned (§0z344).",
        "Angelic Arbiter":
            "MODELLED: the 5/6 flier, and that each opponent's turn is for "
            "attacking or for casting (§0z382, `pod_yokes.arbiter`): it "
            "attacks when that kills somebody or its ready power beats the "
            "mana it could spend (`arbiter_attack_ratio`, a judgement).",
        "Agadeem's Awakening // Agadeem, the Undercrypt":
            "MODELLED: the back face, played as a land; the front face "
            "(§0z248, `agadeem_x`): creatures of different mana values X or "
            "less from your graveyard, X the largest the mana affords above "
            "the ultimate's reserve. NOT: a pilot casting it to hold a land "
            "drop back, or X chosen below the largest. A floor.",
        "Malakir Rebirth // Malakir Mire":
            "MODELLED: the back face, played as a land; the front face "
            "(§0z251) as a protection spell held for the pod's spot removal "
            "at one of your creatures, 2 life paid, priced as indestructible "
            "(`opponents.PROTECTION`). NOT: its edge over indestructible "
            "(an edict, damage, -X/-X), one creature saved from a wrath, "
            "the return tapped and its ETB again. A floor.",
        # --- LEFT SCRIPTED 2026-11-15, the oracle re-audit (§0z208, whose
        # item numbers these cite; docs/ORACLE_AUDIT_SHILGENGAR.md). ---
        "Cartel Aristocrat":
            "MODELLED: 'Sacrifice another creature' -- a free outlet -- and "
            "the protection against the pod's spot removal aimed at it "
            "(§0z261, `cartel_protects`: a token or the lowest threat "
            "sacrificed, the removal assumed coloured). NOT: the protection "
            "from a blocker's colour in combat. A floor.",
        "Voldaren Bloodcaster // Bloodbat Summoner":
            "MODELLED: the flier, and a Blood token when it or another "
            "nontoken creature you control dies; the transform at five Blood "
            "to Bloodbat Summoner, a 3/3 flier, and its Bat each combat -- a "
            "Blood token made a 2/2 flying, hasty Bat that is still Blood for "
            "Shilgengar's ultimate (§0z229). NOT: the Blood token's own "
            "'{1}, {T}, Discard a card, Sacrifice: Draw a card' (item 11). A "
            "floor.",
        "Elesh Norn, Grand Cenobite":
            "MODELLED: +2/+2 to your other creatures, the commander included "
            "(§0z151), and -2/-2 killing the pod's bodies of toughness 2 or "
            "less as she enters and at each upkeep (`minus_two_pod`). Its "
            "survivors keep the -2/-2 in every block and attack "
            "(`pod_pt_shift`, §0z268).",
        "Teferi's Protection":
            "MODELLED (§0z262): its whole round -- your life "
            "cannot change (the pod's kills by drain or combat, its attacks "
            "and chip damage), and your permanents are phased out of its "
            "removal and wraths -- on the owner's policy: cast at a wrath "
            "that would kill two nontoken creatures or the commander, or at "
            "a lethal drain or combat kill aimed at you, never at one spot "
            "removal. NOT, each a small ceiling: your phased-out permanents' "
            "own triggers that round still fire, and your life GAIN that "
            "round is not stopped; a combo kill is not stopped, rightly.",

    },
}


# POD_V4 IS THE DEFAULT POD (§0z140), and these cards left KNOWN_BLIND with it.
# One reason per mechanism, so the 39 rows say one thing each way (§0u).
ROUTE_ANSWER_REASON = (
    "MODELLED (§0z131, on real cards since §0z374): it takes an opponent's "
    "card its text can hit (`opponents.ANSWERS`, derived from the removal "
    "census), for good: first a card of a combo that is most of the way "
    "there, else its engine, permanent or creature; it is held until such a "
    "card is out, and an instant answers a combo as it goes off. A plain body "
    "is never worth the card (measured, §0z371). What its text gives the "
    "victim, a land, a token or life, it gets (§0z241, §0z382).")
COUNTER_REASON = (
    "MODELLED (§0z134; the default pod since §0z140): cast on the pod's turn "
    "from mana held up, against its removal, its wraths and its wins, "
    "at its real cost and tempo. NOT, by policy: the pod's other spells (its "
    "creatures, draw and ramp). A floor.")
ATTACK_TAX_REASON = (
    "MODELLED (§0z138; the default pod since §0z140): since item 44's flip "
    "(§0z204) it is a tax on each body the pod DECLARES at you (A2, "
    "`seat_attack`): a taxed body stays home. An attacker pays from its real "
    "mana (§0z238), and sends as many as it can pay for.")
_R, _C, _T = ROUTE_ANSWER_REASON, COUNTER_REASON, ATTACK_TAX_REASON
_POD_V4_PARTLY = {
    "rendmaw": {
        "Nameless Inversion": _R, "Assassin's Trophy": _R,
        "Beast Within": _R, "Eyeblight's Ending": _R,
        "Haywire Mite":
            "MODELLED since §0z347 (a row measured before it is a 1/1 body): "
            "{G} and its sacrifice exile an artifact or enchantment of the "
            "pod's, seen in main phase 1 or as a combo goes off, and it gives "
            "2 life whenever it dies (`mite_policy`).",
        "Deathreap Ritual":
            "MODELLED: a card at each of the four end steps in which a "
            "creature died, anybody's (§0z132, §0z382).",
        "Reap":
            "MODELLED (§0z382): X is the most black permanents one opponent "
            "controls, the Birds Rendmaw gave it included; the best X cards "
            "of your graveyard that are not lands come back. `reap_min`: how "
            "many make it worth casting.",
        "Lignify":
            "MODELLED (§0z382): the pod's best creature is a 0/4 with no "
            "abilities until the Aura leaves, and the Bird it makes as a "
            "two-type card. NOT: the +1/+1 counters the creature had, which "
            "go with its size. A slight ceiling.",
        "Pygmy Kavu":
            "MODELLED (§0z132; the default pod since §0z140): the body, and a "
            "card for each black creature the pod's bodies hold. Their colour "
            "is their card's.",
    },
    "lorehold": {
        "Swords to Plowshares": _R, "Path to Exile": _R, "Chaos Warp": _R,
        "Generous Gift": _R,
        "Call Forth the Tempest":
            "MODELLED (§0z382): both cascades, on the cast, and the damage to "
            "each creature of the pod's: the mana value of the turn's other "
            "spells, the cascades' included.",
        "Perch Protection":
            "MODELLED: held up in `protection_cards` and spent by "
            "`try_protect`, which with the gift is faithful: everything "
            "phases out, the opponent who threatens least takes the extra "
            "turn promised (§0z368), and the four 2/2 fliers are made "
            "(§0z389; before the phasing here, so they are safe a round).",
        "Sensei's Divining Top":
            "MODELLED: '{1}: look at the top three' before each miracle "
            "window that could pay for one, and '{T}: draw a card, then put "
            "this on top' (§0z382, `top_tap`): in response to its removal, "
            "for a land it knows is on top, and as an opponent's turn's first "
            "draw with no hand to rummage. Top is then the next draw. NOT: a "
            "miracle off the draw its removal provokes. A floor.",
    },
    "karlov": {n: _R for n in ("Swords to Plowshares", "Path to Exile",
                               "Anguished Unmaking", "Fracture",
                               "Return to Dust")},
    "tivit": {
        "Path to Exile": _R, "Swords to Plowshares": _R, "Void Rend": _R,
        "Counterspell": _C, "Dovin's Veto": _C,
        "Muddle the Mixture": _C + " And its transmute, for Time Sieve "
            "(`transmute_when`, §0z389).",
        "An Offer You Can't Refuse": _C,
        "Ghostly Prison": _T, "Propaganda": _T,
    },
    "shilgengar": {n: _R for n in ("Path to Exile", "Swords to Plowshares",
                                   "Anguished Unmaking", "Generous Gift",
                                   "Despark", "Vindicate", "Mortify",
                                   "Utter End")},
    "azusa": {
        "Terastodon": _R, "Krosan Grip": _R, "Beast Within": _R,
        "Hall of Gemstone":
            "MODELLED (§0z382): each player's lands make one colour in each "
            "turn: green in yours, so the pod's lands cannot pay for a blue "
            "or white instant then, and in an opponent's the colour that "
            "casts the most of its hand. Colourless mana, rocks, creatures "
            "and Treasures are not changed. An ability's cost has no colour "
            "in this model: a floor.",
    },
    # Suspended: its table is re-rendered for the label, its numbers stay
    # the old pod's until it is rebuilt.
    "trostani": {**{n: _R for n in ("Acidic Slime", "Swords to Plowshares",
                                    "Path to Exile", "Beast Within")},
                 "Aura Shards":
                     "MODELLED since §0z347 (a row measured before it is a "
                     "blank's): each creature of yours that enters destroys "
                     "an artifact or enchantment of the pod's."},
}
for _deck, _rows in _POD_V4_PARTLY.items():
    assert not set(_rows) & set(PARTLY_MODELLED.get(_deck, {})), _deck
    PARTLY_MODELLED.setdefault(_deck, {}).update(_rows)
# THE SAGA DRAFT (§0z286). Every reason names the missing clause, and each
# missing clause can only UNDERSTATE the card.
# The four `_SAGA_TRAMPLE` Sagas, Triumph of Gerrard and Origin of Spider-Man
# were PARTLY for a keyword granted to ONE creature, which the pod read from
# the generated sets by name; `opponents.keyword_granted` (§0z321) models it,
# and they are SCRIPTED (`SCRIPTED_SAGA`).
_SAGA_ROUTE = ("PARTLY: its removal chapter is an answer (`answer_"
               "chapter` -> `opponents.answer_pieces`, the census's reading of "
               "the clause), as every deck's removal is under POD_V4 (see "
               "ROUTE_ANSWER_REASON).")
PARTLY_MODELLED["saga"] = {
    "Fall of Gil-galad":
        "PARTLY: I and II modelled; III (a fight that is 'up to one', and a "
        "dies-draw-two grant) is not -- the pod's bodies are not objects to "
        "fight (§4). Understates.",
    "Kraven's Last Hunt":
        "PARTLY: the mill, the pump and the regrowth are modelled; I's damage "
        "to a creature is not (§4). Understates.",
    "Amok Time":
        "PARTLY: II and III modelled; I's fight ('up to one target creature "
        "an opponent controls', so it can be declined) is not (§4).",
    "Summon: Magus Sisters":
        "PARTLY: the random mode is rolled (addressed, §0z17); Combine "
        "Powers and Defense's life are modelled, the shield counter and the "
        "'up to one' fight are not. Understates.",
    "The Binding of the Titans":
        "PARTLY: the mill and the regrowth are modelled; II's exile from "
        "graveyards and its life are not. Understates.",
    "Jugan Defends the Temple":
        "PARTLY: the chapters and the back face's body, flying, +5/+5 and "
        "trample (§0z322) are modelled; Remnant of the Rising Star's 'you "
        "may pay {X}' is always declined. Understates.",
    "Azusa's Many Journeys":
        "PARTLY: the chapters and Likeness of the Seeker's 3/3 body are "
        "modelled; its 'becomes blocked, untap up to three lands' is not. "
        "Understates.",
    "The Restoration of Eiganjo":
        "PARTLY: the chapters and Architect of Restoration's attack trigger "
        "are modelled; its BLOCK trigger is not. Understates.",
    "Sanctum Weaver":
        "PARTLY: X mana of the colour the hand wants more of; what the "
        "payment that taps it does not spend is lost, where a pilot floats "
        "it for the next spell. Understates.",
    "Summon: Bahamut": _SAGA_ROUTE + " IV's damage and III's draw are "
        "modelled.",
    "Elspeth Conquers Death": _SAGA_ROUTE + " II's tax is not modelled; III "
        "is.",
    "Fall of the Impostor": _SAGA_ROUTE + " I and II are modelled.",
}

# THE DATHON DRAFT (§0z287): saga's reasons for the shared cards, and the
# swapped-in cards' own. Each missing clause UNDERSTATES.
PARTLY_MODELLED["dathon"] = {
    n: why for n, why in PARTLY_MODELLED["saga"].items()
    if n not in _DATHON.SWAPS}
PARTLY_MODELLED["dathon"].update({
    "There and Back Again":
        "PARTLY: I's can't-block (§0z389), II's Mountain and Smaug (6/6 "
        "flying haste; dies, fourteen Treasures) are modelled; the Ring is "
        "not.",
    "Arni Slays the Troll":
        "PARTLY: II (the {R} floats, two counters) and III are modelled; I's "
        "'up to one' fight is not (§4).",
    "The Legend of Kuruk":
        "PARTLY: the chapters, Avatar Kuruk's Spirit per spell and that "
        "Spirits block and are blocked by Spirits alone (§0z389) are "
        "modelled, and the waterbend extra turn (§0z393).",
    "Korvold and the Noble Thief":
        "PARTLY: the Treasures are modelled; III plays an OPPONENT's cards "
        "(§4).",
    "Maximum Carnage":
        "MODELLED: I, the pod's attacks sent away from you for a round "
        "(`OPP.turned_away`, §0z389), II's {R}{R}{R} and III's 5 to each "
        "opponent. ASSUMED: every creature that can attack does, at the "
        "rival it likes least.",
    "Book of Mazarbul":
        "PARTLY: the Army and III's +1/+0 are modelled; the menace is not "
        "(the pod reads menace by name).",
    "Kumano Faces Kakkazan":
        "PARTLY: the damage, the counter and Etching of Kumano's hasty body "
        "are modelled; Etching's exile clause is not.",
    "Origin of the Hidden Ones":
        "PARTLY: the 4 damage, the Assassins and III's attacking copies are "
        "modelled; the Assassins' menace is not.",
    "Vault 87: Forced Evolution":
        "PARTLY: II and III's draw are modelled; I's stolen creature is not "
        "(§4).",
    "Behold the Unspeakable":
        "PARTLY: II's draw and the Vision's flying body are modelled; I's "
        "-2/-0 and the Vision's trample are not.",
    "Summon: Kujata": _SAGA_ROUTE + " I is that answer, up to two "
        "creatures of toughness 3 or less (§0z322); II's can't-block "
        "takes the pod's three biggest untapped bodies; the 7/5 trample "
        "haste body and III's draw and damage are modelled.",
    "Burn, Burn, Tree and Fern": _SAGA_ROUTE + " III and IV's {R} float.",
})

# THE OWNER'S DATHON LIST (§0z290): the draft's reasons for the shared
# cards, the other decks' for the interaction they run, and the new cards'
# own. Each missing clause UNDERSTATES. (Blasphemous Act is a symmetric wipe
# and so PARTLY by derivation, `symmetric_wipes`.)
PARTLY_MODELLED["dathonlist"] = {
    n: why for n, why in PARTLY_MODELLED["dathon"].items()
    if n in _DATHONLIST_NAMES}
PARTLY_MODELLED["dathonlist"].update({
    "Counterspell": PARTLY_MODELLED["tivit"]["Counterspell"],
    # §0z313: read by the census since the list's promotion, so cast as the
    # other decks' counterspells and answers are. Arcane Denial's draws (the
    # caster's one, the opponent's two) are not modelled; Swan Song's kind is
    # an enchantment, instant or sorcery (`counter_hits`), and the 2/2 flying
    # Bird it gives the caster is a body of theirs (§0z347); Cyclonic Rift's
    # overload is cast since §0z389.
    "Arcane Denial": PARTLY_MODELLED["tivit"]["Counterspell"]
        + " Its draws, yours and theirs, are taken at once (§0z389), not at "
          "the next upkeep.",
    "Swan Song": PARTLY_MODELLED["tivit"]["Counterspell"]
        + " It counters an enchantment, instant or sorcery, and its caster "
          "gets the 2/2 flying Bird (§0z347).",
    "Cyclonic Rift": PARTLY_MODELLED["lorehold"]["Chaos Warp"]
        + " Its overload ({6}{U}, every nonland permanent) is cast at a board "
          "worth `rift_overload_min` (24) mana (§0z389).",
    # The pod casts only what it models (§0z291's ablation): tivit's reason.
    "Rhystic Study": PARTLY_MODELLED["tivit"]["Rhystic Study"],
    # Mystic Remora was PARTLY here until it was cut for Llanowar Elves
    # (§0z296); its reason is the ledger Change's `cut_unmeasured`.
    # §0z322: what Chaos Warp GIVES the opponent is not charged, so its row
    # is a ceiling by that much. The tokens are, since §0z347.
    "Beast Within": PARTLY_MODELLED["rendmaw"]["Beast Within"]
        + " Its controller gets the 3/3 Beast (§0z347).",
    "Chaos Warp": PARTLY_MODELLED["lorehold"]["Chaos Warp"]
        + " The permanent the revealed card may put onto the battlefield is "
          "NOT charged: a ceiling.",
    "The Legend of Kyoshi":
        "PARTLY: I's draws, II's earthbend (a land creature the pod's "
        "wraths and removal see, §0z291), Avatar Kyoshi's body, X mana and "
        "the lands' trample and hexproof are modelled; the Island's {U} is "
        "not, and an earthbent land never blocks the pod.",
    "The Legend of Roku":
        "PARTLY: I's three playable cards, II's mana and Avatar Roku's {8} "
        "Dragons are modelled, and firebending's combat mana for them "
        "(§0z393); it casts no instant.",
    "Kiora Bests the Sea God": _SAGA_ROUTE + " I's 8/8 (a token: never "
        "the pod's target) and II's stun of one opponent's bodies (§0z291) "
        "are modelled, and the permanent III gains (§0z389); the tapped "
        "rocks' mana is not.",
    "The Wrath of Khan": _SAGA_ROUTE + " II's loot and III's edict, read "
        "as a land each opponent sacrifices (§0z291), are modelled; I's "
        "borrowed attacker is not.",
    "Summon: Valefor": _SAGA_ROUTE + " The 5/4 flier, I's bounce of each "
        "opponent's greatest-mana-value creature and "
        "II-IV's stuns are modelled (§0z291).",
    "Destiny Spinner":
        "MODELLED: 'can't be countered' (`opponents.uncounterable`), and "
        "'{3}{G}: target land becomes X/X with trample and haste' before "
        "combat (`spinner_min`, §0z389). NOT: a land held back to block. A "
        "floor.",
    "Weaver of Harmony":
        "PARTLY: the +1/+1 and its copy of a Saga chapter are modelled; its "
        "copies of Enchantress's Presence, Eidolon of Blossoms and Mystic "
        "Remora's triggers are never taken.",
})


# THE MR. HOUSE LIST (§0z325), on the dice engine (`edhmc/house.py`, a
# subclass of the Saga engine). SCRIPTED: every clause of the card's text
# the model can carry is in `house.py`, each roll through `dice.roll`.
SCRIPTED_HOUSE = {
    "Lightning Greaves",             # §0z389, `greaves_haste`
    # rollers whose whole table is modelled
    "Wyll, Blade of Frontiers", "Hoarding Ogre", "Myrkul's Edict",
    "Iron Mastiff", "Attempted Murder", "Treasure Chest", "Six-Sided Die",
    "Night Shift of the Living Dead", "Reckless Endeavor",
    "Ancient Copper Dragon", "Ancient Gold Dragon", "Delina, Wild Mage",
    "Luck Bobblehead", "Component Pouch", "Brazen Dwarf", "Maddening Hex",
    # Robots, Treasures, the token path
    "Academy Manufactor", "Xorn", "Mirkwood Bats", "Reckless Fireweaver",
    "Securitron Squadron", "Goldspan Dragon", "Anointed Procession",
    "Smothering Tithe",
    # ramp, draw
    "Sol Ring", "Arcane Signet", "Talisman of Conviction",
    "Talisman of Indulgence", "Talisman of Hierarchy", "Deadly Dispute",
    "Big Score", "Black Market Connections", "Dispatch",
    # both abilities since §0z327, the trade a knob (`jan_mode`)
    "Jan Jansen, Chaos Crafter",
    # §0z386: what pays for tokens and artifacts coming and going
    "Nadier's Nightblade", "Marionette Apprentice", "Impact Tremors",
    "Ingenious Artillerist",
    # THE CARD SCREEN'S LEADERS (candidates, §0z388), every clause
    "Adeline, Resplendent Cathar",
}
_TP = next(r["Teferi's Protection"] for r in PARTLY_MODELLED.values()
           if "Teferi's Protection" in r)
PARTLY_MODELLED["house"] = {
    # §0z328 (the owner, 2026-12-16: "the label should change to partly
    # modelled"): it fails `test_blind_labels` as KNOWN_BLIND -- the engine
    # holds it (`house.HELD`), and a held card is not its blank.
    "Wyll's Reversal":
        "MODELLED: held in hand, never cast -- a dead card that takes a hand "
        "slot, can be discarded by cleanup, and counts for The Deck of Many "
        "Things' cards-in-hand modifier. NOT: its effect, whose targets are "
        "the pod's spells and abilities, which are not objects here. Its row "
        "is a held card against a cast blank (§0z66), not the card's value.",
    "Barbarian Class":
        "MODELLED: the extra die and the lowest ignored (706.6), level 2's "
        "+2/+0 and menace on the best creature at each roll, level 3's "
        "haste. ASSUMED: the levels are bought from main phase 2's spare "
        "mana, never before a spell.",
    "Vexing Puzzlebox":
        "MODELLED: a mana rock that rolls a d20 whenever it is tapped (at "
        "your end step if no payment tapped it), its charge counters, and "
        "the 100-counter search. ASSUMED: several dice put counters equal "
        "to the kept results' total -- no ruling covers it.",
    "Contraband Livestock":
        "MODELLED: the exile, the roll and the Ox, Boar or Goat its "
        "controller gets for it (§0z347).",
    "Generous Gift": PARTLY_MODELLED["lorehold"]["Generous Gift"]
        + " Its controller gets the 3/3 Elephant (§0z347).",
    "Swords to Plowshares": PARTLY_MODELLED["lorehold"]["Swords to Plowshares"],
    "Path to Exile": PARTLY_MODELLED["lorehold"]["Path to Exile"],
    "Chaos Warp": PARTLY_MODELLED["lorehold"]["Chaos Warp"]
        + " The permanent the revealed card may put onto the battlefield is "
          "NOT charged: a ceiling.",
    "Anguished Unmaking": PARTLY_MODELLED["karlov"]["Anguished Unmaking"],
    "Teferi's Protection": _TP,
    "Ruinous Ultimatum":
        "A one-sided wipe of nonland permanents (`resolve_own_wipe`, "
        "spare_own; scope 'nonland'): the pod's creatures and its other "
        "permanents (§0z344).",
    "Berserker's Frenzy":
        "MODELLED: cast before combat for its roll (two d20, the lower "
        "ignored: one result). NOT: the blocks it dictates.",
    "Lightfoot Rogue":
        "MODELLED: the body, its attack roll and what each result grants "
        "(§0z389). ASSUMED: the pod's blocks read it (706.2: the roll comes "
        "before them).",
    "Chaos Dragon":
        "MODELLED: a 4/4 flying haste attacker, your d20 each combat. NOT: "
        "the opponents' rolls and the players it then cannot attack -- a "
        "ceiling.",
    "Celebr-8000":
        "MODELLED: two d6 at each combat; +1/+1, vigilance, lifelink, flying "
        "and indestructible until end of turn, menace and double strike "
        "(§0z389). ASSUMED: first-strike damage and the regular are one step.",
    "Chaos Channeler":
        "MODELLED: the roll on attack and the cards exiled, a land among "
        "them too, playable this turn (the Saga engine's `playable`). NOT: "
        "holding a land drop back for them. A floor.",
    "Wand of Wonder":
        "MODELLED: {4}, {T}: the d20. NOT: the opponents' instants and "
        "sorceries it casts -- a floor.",
    "The Deck of Many Things":
        "MODELLED: {2}, {T} with two cards or fewer in hand (`deck_max_hand`)"
        ", the hand subtracted (a modifier, 706.2), every row. NOT: the "
        "pod's creature at 20, nor its loss clause -- yours only.",
    "Comet, Stellar Pup":
        "MODELLED: a 0 each turn (main phase 1, or main 2 the turn it is "
        "cast), every row, a 6's two more, loyalty to 0. NOT: the pod "
        "attacking or burning him -- a ceiling.",
    "Clown Car":
        "MODELLED: X d6 for every land and rock left (`x_min` 2), a Clown "
        "Robot per odd, a counter per even, crewed by 2 (§0z393).",
    "Danse Macabre":
        "MODELLED: your smallest nontoken creature and each opponent's "
        "sacrificed, the roll, and the dearest of them back on your side, "
        "theirs too (§0z389). NOT: what a stolen card's text does beyond its "
        "size and keywords -- a floor.",
    "Revivify":
        "MODELLED: cast in your main phase when a creature of yours died "
        "this turn; the roll plus that count; hand or battlefield. NOT: "
        "after the pod's wrath on its own turn (no instant window).",
    "Losheel, Clockwork Scholar":
        "MODELLED: a card when artifact creatures enter, once a turn. NOT: "
        "the prevention of combat damage to your attacking artifact "
        "creatures -- a floor.",
    "Weftstalker Ardent":
        "MODELLED: 1 damage to each opponent as another creature or artifact "
        "of yours enters, and warp {R}, the early one-turn cast (§0z393).",
    "Professional Face-Breaker":
        "MODELLED: menace body, a Treasure for each player your creatures "
        "damage, and 'sacrifice a Treasure: exile the top card, play it this "
        "turn' with the Treasures past `facebreaker_keep` (4) (§0z389). NOT: "
        "one dug for a card the turn needs. A floor.",
    "Mondrak, Glory Dominus":
        "MODELLED: the token doubling (Delina copies it too: the cap guards "
        "the simulator, `token_cap`). NOT: its indestructible counter.",
    "Idol of Oblivion":
        "MODELLED: {T}: a card when you made a token this turn. NOT: the "
        "{8} 10/10.",
}

# DAMN was never blind -- it is a symmetric wipe, derived -- but its
# single-target mode is read only under `pod_threats` (§0z138), so it carries
# its own reason now that that is the default; a hand-written entry wins over
# the derived one (`partly_for`).
for _deck in ("karlov", "shilgengar", "tivit"):
    PARTLY_MODELLED[_deck].setdefault("Damn", (
        "SYMMETRIC WIPE, and since POD_V4 is the default (§0z138, §0z140) a "
        "SPOT ANSWER: priced at {B}{B} against a creature when "
        "the wipe gate refuses the wrath or the overload cannot be paid. "
        "Your half of the wrath is faithful; the pod's half kills its bodies "
        "(§0z132). The cost is modelled, the benefit an estimate."))
# ---------------------------------------------------------------------------
# A SYMMETRIC WIPE IS PARTLY MODELLED BY CONSTRUCTION (2026-09-12)
# ---------------------------------------------------------------------------
# `opponents.resolve_own_wipe` does two different-quality things in one call:
# it destroys YOUR real board through `destroy()`, honouring indestructible
# from the sweeper's own oracle text (§0z10) -- faithful -- and it sets each
# living opponent's `creatures` float to 0.0, which is the §4 abstraction with
# no card-level detail behind it. So the cost is modelled and the benefit is
# an estimate: a HIGH score is evidence, a LOW score is not. That is the
# definition of PARTLY MODELLED, and it is true of every symmetric wipe in
# every deck.
#
# THIS SET IS DERIVED FROM THE `wipe` TAG, NOT LISTED. Before this, the same
# card carried different labels in different decks -- Farewell was SCRIPTED in
# tivit and KNOWN_BLIND in lorehold and karlov, Damn was SCRIPTED in tivit and
# shilgengar and KNOWN_BLIND in karlov -- through the IDENTICAL shared code
# path. `check_scripted_coverage` could not see it, because it checks one deck
# at a time and each deck was internally consistent. §0q's rule is that the fix
# for a hand-maintained name set is derivation, so the category now follows the
# tag that makes the card a wipe in the first place.
#
# ONESIDED WIPES ARE EXCLUDED: `spare_own=True` skips the half that is
# faithful. Massacre Wurm is the only one: SCRIPTED in rendmaw since POD_V4
# gave the pod bodies for its -2/-2 (§0z151), PARTLY in shilgengar since
# §0z208 (its ETB on the deck's returns).
SYMMETRIC_WIPE_REASON = (
    "SYMMETRIC WIPE. Your half is faithful (destroyed through destroy(), "
    "honouring indestructible from this card's oracle text, §0z10); the "
    "opponents' half kills their bodies (§0z132, each a death the payoffs "
    "hear) and, since POD_V4 is the default (§0z140), takes what its text "
    "takes of their other permanents (§0z344). The COST is modelled and the "
    "BENEFIT is an estimate."
)

# Cards carrying `wipe` that are NOT symmetric wipes, with the reason each is
# judged faithfully modelled instead. Adding a name here is a CLAIM.
WIPE_NOT_SYMMETRIC = {
    # One kill per player off the biggest board, which is exactly what the
    # text says and exactly what the `creatures` float can carry -- it needs
    # no knowledge of WHICH creature dies. It is not a board wipe. §0z12.
    "Sadistic Shell Game",
}


def symmetric_wipes(deck):
    """The wipe-tagged cards in `deck` that are symmetric, hence PARTLY."""
    return {c.name for c in deck
            if "wipe" in getattr(c, "tags", frozenset())
            and "onesided" not in getattr(c, "tags", frozenset())
            and c.name not in WIPE_NOT_SYMMETRIC}


def partly_for(deck_name, deck):
    """PARTLY_MODELLED for `deck_name`, plus the derived symmetric wipes.

    A hand-written entry WINS over the derived one: Promise of Loyalty
    (tivit) and Magister of Worth carry reasons naming the specific clause
    that is missing, which is strictly more useful than the generic wipe
    reason.
    """
    out = dict(PARTLY_MODELLED.get(deck_name, {}))
    for name in symmetric_wipes(deck):
        if name not in MARKED.get(deck_name, ()):       # its lines say it
            out.setdefault(name, SYMMETRIC_WIPE_REASON)
    return out


# The kinds of "left out" (`text_check.KINDS`) that leave a card short of its
# text; the others are the pilot's choice or can never matter.
SHORT_KINDS = ("gap", "pod")
MARKED = {}                 # deck -> the names its text marks cover


def by_marks(deck, marks) -> None:
    """Sort `deck`'s marked cards by what their lines say."""
    MARKED[deck] = frozenset(marks)
    done = set(SCRIPTED_BY_DECK[deck])
    partly = PARTLY_MODELLED[deck] = dict(PARTLY_MODELLED.get(deck, {}))
    blind = KNOWN_BLIND[deck] = set(KNOWN_BLIND.get(deck, ()))
    live = BLIND_BUT_LIVE[deck] = dict(BLIND_BUT_LIVE.get(deck, {}))
    for name, lines in marks.items():
        partly.pop(name, None)
        live.pop(name, None)
        blind.discard(name)
        done.discard(name)
        short = [f"'{m[0]}' ({m[3].rstrip('.')})" for m in lines
                 if m[1] == "left out" and m[2] in SHORT_KINDS
                 or m[1] == "missing"]
        if short:
            partly[name] = "NOT: " + "; ".join(short) + "."
        else:
            done.add(name)
    SCRIPTED_BY_DECK[deck] = done


SCRIPTED_BY_DECK = {"lorehold": SCRIPTED_LOREHOLD, "rendmaw": SCRIPTED_RENDMAW,
                    "karlov": SCRIPTED_KARLOV, "tivit": SCRIPTED_TIVIT,
                    "shilgengar": SCRIPTED_SHILGENGAR, "azusa": SCRIPTED_AZUSA,
                    "trostani": SCRIPTED_TROSTANI, "saga": SCRIPTED_SAGA,
                    "dathon": SCRIPTED_DATHON,
                    "dathonlist": SCRIPTED_DATHONLIST,
                    "house": SCRIPTED_HOUSE}


# Cards deliberately left out of the SCRIPTED set: the engine does NOT
# implement their text and a low score is evidence about the model. Listing
# them explicitly is what lets the assertion below be strict.
#
# 39 CARDS LEFT ON 2026-10-15, WHEN POD_V4 BECAME THE DEFAULT POD (§0z140).
# Every one plays unlike its matched blank under it (`test_blind_labels`), so
# each is PARTLY_MODELLED now, with its reason in `_POD_V4_PARTLY`: the
# removal, tivit's counterspells and attack taxes,
# and rendmaw's two readers of the pod's bodies. A comment below that
# introduced one of them describes the old pod; the ones still here passed
# the same test.
KNOWN_BLIND = {
    # Summon: Fenrir left the three Saga lists' sets for SCRIPTED in §0z322:
    # its III reads the pod's bodies' power (`_fenrir_3`).
    "dathon": set(),
    "dathonlist": set(),
    # §0z325: artifacts only here (equip is not modelled); `test_triage`
    # finds each plays seed for seed as its matched blank. Wyll's Reversal
    # was here (§0z327) and is PARTLY_MODELLED since §0z328: held, it is a
    # card in hand the blank is not, so it does not play as its blank.
    # Lightning Greaves left in §0z389 (`greaves_haste`).
    "house": {"Sword of Hours"},
    # §0z290: Fenrir as the draft. (Arcane Denial, Swan Song and Cyclonic
    # Rift were held and never cast, `saga.CENSUS_BLIND`, until the list's
    # promotion put them in the census, §0z313; Year of Hell, live but a
    # ceiling, was cut for Thought Vessel in §0z312.)
    "saga": {
        # each is BLIND_BUT_LIVE: the engine acts on it, and the row could
        # be a ceiling (§0z78)
        "Summon: Ixion", "Battle at the Helvault",
        "Love Song of Night and Day",
    },
    "trostani": set(),      # (Aura Shards left in §0z347.)
    # EMPTY SINCE §0z382 (Lignify and Reap left it): `set()`, not `{}`, see
    # karlov's.
    "rendmaw": set(),
    "lorehold": {
        # (Bolt Bend and Sejiri Shelter left in §0z400: both are played.)
        # (Call Forth the Tempest and Perch Protection left in §0z382.)
        # (Gamble left 2026-10-14 for PARTLY_MODELLED, item 24's change 4.)
        # (Hexing Squelcher left 2026-10-22 for PARTLY_MODELLED, §0z151.)
        # (Improvisation Capstone and Restoration Seminar left 2026-10-13:
        # both effects and paradigm implemented, item 24.)
    },
    # EMPTY SINCE §0z140, and `set()`, not `{}`: braces holding only comments
    # are an empty DICT, which `check_scripted_coverage` cannot intersect.
    # (Enlightened Tutor and Sensei's Divining Top left 2026-10-14 for
    # PARTLY_MODELLED, item 24's change 4; Sun Titan, Soulmender, Phyrexian
    # Reclamation and Umezawa's Jitte on 2026-10-13, change 0; its five
    # removal spells on 2026-10-15, POD_V4.)
    "karlov": set(),
    # EMPTY SINCE §0z382: Torment of Hailfire, Trap the Trespassers and
    # azusa's Hall of Gemstone were the last. check_scripted_coverage() raises
    # if a nonland card is in no set (the 2026-09-04 labelling bug); nothing
    # can CHECK that a classification is TRUE.
    "tivit": set(),
    "azusa": set(),
    # EMPTY SINCE §0z140 -- `set()`, not `{}` (see karlov's). The comments
    # are the record of what left and why.
    # removal -- opponents' boards are a blocker count, so none of it has
    # a legal target. Same limitation as every other deck in this project.
    # (The eight removal spells left on 2026-10-15: POD_V4, §0z140.)
    # (The three removal ANGELS left on 2026-09-29, §0z78: each is a
    # modelled flying body, so they are PARTLY MODELLED now.)
    # HALF implemented, and the half that works is NOT the obvious one.
    # Its Treasure-generation clause needs opponents' creatures to die as
    # discrete events, which nothing in this model tracks -- but its
    # ALTERNATE WIN (ten Treasures at upkeep) is live, and it fires off
    # Treasures other cards made. Measured 2026-09-07 at N=15,000 it is
    # +0.0063 +-0.0019 win rate, which is why it is the one card in this
    # deck's blind table that is not near zero. Traced: it resolves in
    # 12.1% of games, wins via the alt-win in 0.83% of ALL games, and in
    # 33 of 33 of those wins SMOTHERING TITHE WAS ON THE BATTLEFIELD.
    # THAT MAKES IT A KNOB RESULT: `shilgengar.upkeep` gives Tithe one
    # Treasure per living opponent per turn on the assumption that
    # opponents never pay the {2}. Make them pay sometimes and this line
    # gets much worse. Do not read the +0.0063 as a fact about the card.
    # MOVED TO PARTLY_MODELLED 2026-10-06 (§0z115): the 40 label seeds
    # reach its alt-win under some engines and not others, so the label
    # test flipped with every land change. The clause is modelled; that
    # is PARTLY, said once.
    # (Angel of Suffering left 2026-10-14 for PARTLY_MODELLED, §0z135.)
    # (Bloodghast left 2026-10-13: its landfall recursion and haste are
    # modelled, item 24 -- "not worth the engine complexity" was the
    # reason it sat here.)
    # (Herald of War, Angelic Arbiter, Twilight Shepherd, Serra's
    # Emissary, and the two MDFCs Agadeem's Awakening and Malakir Rebirth
    # left on 2026-09-29, §0z78: each has a modelled body or land face
    # and every missing clause understates -- PARTLY MODELLED, with the
    # clauses named there. Angel of Suffering stays, in BLIND_BUT_LIVE.)
    "shilgengar": set(),
}


# KNOWN_BLIND CARDS THE ENGINE ACTS ON, AND WHY THEY STAY BLIND (§0z78).
#
# The triage back-test (§0z66) found 33 KNOWN_BLIND cards that play
# differently from a blank matched on cost, types, body, priority and threat
# -- the engine does something with each. 27 moved: to SCRIPTED where the
# text is modelled, to PARTLY_MODELLED where every missing clause
# understates. These six did not, because PARTLY's contract is that a HIGH
# row is evidence, and for each of them it is not: the modelled part is a
# ceiling, or the unmodelled parts point both ways. "Not measured" is the
# honest heading for a row like that.
#
# A CLAIM, SO IT IS CHECKED (§0q). `tests/test_blind_labels.py` runs the
# identity test over every KNOWN_BLIND card and FAILS on a card the engine
# acts on that is not listed here, and on a card listed here the engine no
# longer acts on. The reason is printed under the card's row.
BLIND_BUT_LIVE = {
    "saga": {
        "Summon: Ixion":
            "I's exile 'until this Saga leaves the battlefield' takes a "
            "permanent and never returns it -- a CEILING on the chapter; II "
            "and III are modelled.",
        "Battle at the Helvault":
            "I and II exile permanents 'until this Saga leaves' and never "
            "return them -- a CEILING; Avacyn is modelled.",
        "Love Song of Night and Day":
            "I's 'you and target opponent each draw two' draws yours and not "
            "theirs, an uncharged cost -- a CEILING.",
    },
    # The Dathon draft shares Fenrir; its reason is saga's, set below.
    "dathon": {},
    # rendmaw's Massacre Wurm left 2026-10-22 for SCRIPTED (§0z151).
    "lorehold": {
    },
    "tivit": {},
    # (shilgengar's Angel of Suffering left 2026-10-14 for PARTLY_MODELLED,
    # §0z135: its text is modelled now.)
}

BLIND_BUT_LIVE["dathonlist"] = {}         # Fenrir left in §0z322
BLIND_BUT_LIVE["house"] = {}


def _read_marks() -> None:
    import json
    from pathlib import Path
    for path in sorted((Path(__file__).parent / "text_marks").glob("*.json")):
        by_marks(path.stem, json.loads(path.read_text(encoding="utf-8")))


_read_marks()

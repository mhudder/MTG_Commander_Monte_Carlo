#!/usr/bin/env python3
"""The wide search's five leaders as real swaps, in six decks (§0z395, §0z401).

    python -m diagnostics.run_five_leads 15000 OUTDIR [--decks=a,b]
    python -m diagnostics.run_five_leads --report OUTDIR [--out=PATH]
    ... --policy     how each new card is played, on seeds of their own

`run_screen_leaders`' harness (chunks saved, resumed, timed out), with this
file's arms. Two cuts a deck: cards whose rows say little and whose play was
checked against their text (§0z398 to §0z400). The first cut of each deck but rendmaw (the
second) went out on 2026-12-31, so this runs as written on the list before it.
"""
import dataclasses
import sys

from diagnostics import run_screen_leaders as L
from edhmc import ledger
from edhmc.tivit import TivitGame

WARDEN, CONVICTION = "Essence Warden", "True Conviction"
SCOUR, REALMS = "Scour for Scrap", "Return to the Light Realms"
TECHNIQUE = "Splinter's Technique"
SWAPS = {
    "shilgengar": (CONVICTION, "Viscera Seer", "Voldaren Bloodcaster // Bloodbat Summoner"),
    "azusa": (WARDEN, "Sylvan Awakening", "Exploration"),
    "rendmaw": (WARDEN, "Coat of Arms", "Dockside Chef"),
    "tivit": (SCOUR, "Grudge Keeper", "Tyrant's Choice"),
    "lorehold": (REALMS, "Goliath Daydreamer", "Faithless Looting"),
    "karlov": (TECHNIQUE, "Well of Lost Dreams", "Dawn of Hope"),
}
POLICY = {
    "karlov": {"no sneak": {"sneak_spells": False},
               "holds for a sneak": {"sneak_hold": True},
               "gives a 3-drop": {"sneak_give": 3},
               "finds Felidar Sovereign": {"fetch_lists": {
                   "splinters_technique": ((99, ("Felidar Sovereign",)),)}},
               "finds Bolas's Citadel": {"fetch_lists": {
                   "splinters_technique": ((99, ("Bolas's Citadel",)),)}}},
    "tivit": {k: {"fetch_lists": {**TivitGame.FETCH, "scour_for_scrap": v}}
              for k, v in {
                  "finds Academy Manufactor": ((99, ("Academy Manufactor",)),),
                  "finds Cyberdrive Awakener": ((99, ("Cyberdrive Awakener",)),),
                  "finds mana to turn 5": ((5, ("Sol Ring",
                                                "Arcane Signet")),)}.items()},
    "shilgengar": {}, "rendmaw": {}, "azusa": {},
    "lorehold": {"4 mana value back": {"realms_min": 4},
                 "8 mana value back": {"realms_min": 8}},
}
RANKS = {"karlov": (5, 7), "lorehold": (5,), "tivit": (5, 9),
         "shilgengar": (5, 7), "rendmaw": (4, 9.5), "azusa": (4, 9.5)}


def ranked(real=ledger.catalogs):
    """The catalogs, with a copy of each new card at each rank under test."""
    out = dict(real())
    for d, (a, *_cuts) in SWAPS.items():
        mod, cards = out[d]
        out[d] = (mod, {**cards, **{
            f"{a} @{r}": dataclasses.replace(cards[a], priority=r)
            for r in RANKS[d]}})
    return out


L.OWN = ("warden_life", "warden_pod_life", "scour_found", "scour_returned",
         "realms_returns", "realms_mv", "technique_found", "kw_sneak",
         "life_gained", "combat_damage")
L.COLS = ("won10", "won", "damage", "cast_test_card") + L.OWN
L.SEED0 = 9_000_000
L.ARMS = {d: {f"{a} for {c}": ([c], [a], {}) for c in cuts}
          for d, (a, *cuts) in SWAPS.items()}
if "--policy" in sys.argv:
    sys.argv.remove("--policy")
    L.SEED0 = 9_100_000
    L.ARMS = {d: {"as built": ([SWAPS[d][1]], [SWAPS[d][0]], {}),
                  **{k: ([SWAPS[d][1]], [SWAPS[d][0]], v)
                     for k, v in arms.items()},
                  **{f"rank {r}": ([SWAPS[d][1]], [f"{SWAPS[d][0]} @{r}"], {})
                     for r in RANKS[d]}} for d, arms in POLICY.items()}
    ledger.catalogs = ranked

if __name__ == "__main__":
    L.main()

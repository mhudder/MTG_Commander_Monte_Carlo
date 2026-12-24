#!/usr/bin/env python3
"""The ranked card pools the Dathon draft lists were picked from (§0z288).

    python -m diagnostics.run_saga_card_pools [--identity=gur] [--top=70]
                                              [--since=2025-09-01]

For each deckbuilding role -- Sagas, enchantment payoffs, lore/proliferate/
historic support, ramp, card draw, removal and counterspells, wipes and
protection, nonbasic lands -- a Scryfall search inside the colour identity,
ordered by `edhrec_rank` (EDHREC's popularity rank as Scryfall republishes
it: lower is more played, across ALL decks on EDHREC, not per commander).
Then every Saga in the identity released since `--since`, by date.

WHY THE SECOND LIST (§0z288): EDHREC's rank counts decks, so a card printed
weeks ago ranks in the 25,000s however good it is -- the Star Trek Sagas
(Year of Hell, The Wrath of Khan) were missing from draft 2 for exactly that
reason. Recent Sagas are read by hand, not ranked.

Scryfall is the one external host this repo contacts (CLAUDE.md); EDHREC's
own per-commander pages need `edhrec.com` / `json.edhrec.com`, which a
session reaches only on the "MTG_Commander_Monte_Carlo" environment.
Oracle tags (`otag:`) are Scryfall Tagger's community tags: a role pool is a
starting point, never a claim about a card's text.
"""
import json
import sys
import time
import urllib.parse
import urllib.request

HEADERS = {"User-Agent": "EDHMC/1.0", "Accept": "application/json"}


def search(q, order="edhrec", limit=70, direction="auto"):
    out = []
    url = "https://api.scryfall.com/cards/search?" + urllib.parse.urlencode(
        {"q": q, "order": order, "dir": direction})
    while url and len(out) < limit:
        data = json.load(urllib.request.urlopen(
            urllib.request.Request(url, headers=HEADERS)))
        out += data["data"]
        url = data.get("next_page")
        time.sleep(0.1)                       # Scryfall's rate limit
    return out[:limit]


def pools(identity):
    base = f"legal:commander id<={identity} game:paper"
    return {
        "sagas": f"{base} t:saga",
        "enchantment payoffs": f'{base} (o:"cast an enchantment spell" or '
                               f'o:"constellation" or o:"enchantment you '
                               f'control enters" or o:"enchantments you control")',
        "lore, proliferate, historic": f'{base} (o:proliferate or o:"lore '
                                       f'counter" or o:"historic spell" or '
                                       f'o:"saga") -t:saga',
        "ramp": f"{base} otag:ramp -t:land",
        "card draw": f"{base} otag:card-advantage -t:land -t:saga",
        "removal and counters": f"{base} (otag:removal or otag:counterspell) "
                                f"-t:land",
        "wipes and protection": f'{base} (otag:board-wipe or o:"hexproof and '
                                f'indestructible" or o:"phase out")',
        "nonbasic lands": f"{base} t:land -t:basic",
    }


def main():
    opts = {a.split("=")[0]: a.split("=", 1)[1] for a in sys.argv[1:]
            if a.startswith("--") and "=" in a}
    identity = opts.get("--identity", "gur")
    top = int(opts.get("--top", 70))
    since = opts.get("--since", "2025-09-01")
    for role, q in pools(identity).items():
        print(f"\n### {role}")
        for c in search(q, limit=top):
            print(f'{c.get("edhrec_rank")} | {c["name"]} | '
                  f'{"".join(c["color_identity"])} | {c.get("type_line")}')
    print(f"\n### Sagas released since {since} (by date; their rank is young)")
    for c in search(f"t:saga legal:commander id<={identity} date>={since}",
                    order="released", limit=500, direction="desc"):
        print(f'{c["released_at"]} | {c["name"]} | '
              f'{"".join(c["color_identity"])} | rank {c.get("edhrec_rank")}')
    return 0


if __name__ == "__main__":
    sys.exit(main())

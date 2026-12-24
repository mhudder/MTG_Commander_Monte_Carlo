#!/bin/sh
# The ablation tables, rebuilt IN SERIES on this machine.
#
#     ./tools/regen_tables.sh                     # every active deck
#     DECKS="azusa lorehold" ./tools/regen_tables.sh
#     ./tools/regen_tables.sh --resume            # continue an interrupted run
#     DECKS=azusa PART=2/3 ./tools/regen_tables.sh   # one share of its cards
#
# FROM THE REPO ROOT. SEVERAL DECKS AT ONCE: use .claude/skills/parallel-rebuild
# (§0z94) -- cloud sessions, each running tools/rebuild_deck.sh, which calls
# this script for its one deck or its one part of a deck (§0z376).
#
# THE CACHE IS DELETED FIRST. ablation.py keys its cache on deck, horizons and
# N, not on the code that produced it, so a full cache makes a run silently
# REPRINT THE OLD NUMBERS. Rebuild only a deck whose baseline moved, and prove
# which did with tools/check_unchanged_decks.py rather than arguing it.
#
# The budget below is per ablation.py invocation; the loop runs it again, with
# what the cache has, until the table prints. ABLATE_PROCS limits the workers
# (default: every core).
#
# DO NOT LOWER N HERE ALONE: this script overwrites ablation_<deck>.txt, and a
# table means something only beside the others at one N. Keep the cache's name
# below in step with `ablation.Run.cache`, or the `rm -f` deletes nothing.

set -e
# THE REBUILD FREEZE (edhmc/registry.py, REBUILD_FREEZE): the owner froze
# table rebuilds for the engine refactor, docs/ENGINE_REFACTOR.md.
python -m edhmc.registry --refuse-if-frozen tools/regen_tables.sh || exit 3
RESUME=""
[ "$1" = "--resume" ] && RESUME=1
N=15000

# Run from the REPO ROOT (`./tools/regen_tables.sh`), not from tools/. Every
# path below is root-relative, and `python -m tools.ablation` needs the root on
# sys.path to import edhmc.
#
# `DECKS="azusa lorehold" ./tools/regen_tables.sh` rebuilds ONLY those decks
# -- CLAUDE.md's rule is that only a deck whose baseline moved is rebuilt, and
# at ~2.3 CPU-hours a deck the other four are not free. The default is every
# deck a review covers, read from edhmc/registry.py: a SUSPENDED deck is left
# out, and is rebuilt only when named (`DECKS=trostani ./tools/regen_tables.sh`).
ACTIVE_DECKS=$(python -m edhmc.registry --active) || exit 1
# More than one deck in series is the FALLBACK, not the method (§0z94,
# §0z126): one cloud session per deck finishes in the slowest deck's time
# instead of the sum. A parallel leg (tools/rebuild_deck.sh) passes one deck,
# so this only speaks when someone is about to wait for several in a row.
set -- ${DECKS:-$ACTIVE_DECKS}
if [ "$#" -gt 1 ]; then
    echo "NOTE: rebuilding $# decks in series. The preferred method is one" >&2
    echo "cloud session per deck: .claude/skills/parallel-rebuild/SKILL.md." >&2
    echo "Serial is the fallback when sessions are unavailable." >&2
fi
for deck in ${DECKS:-$ACTIVE_DECKS}; do
    cache="ablation_cache_${deck}_10-20_n${N}_medblank.json"
    done_at="MODEL-EVALUATED"
    if [ -n "$PART" ]; then           # k/n: a cache of its own, and no table
        cache="part${PART%/*}of${PART#*/}.${cache}"
        done_at="^PART $PART COMPLETE"
    fi
    cache="results/caches/$cache"
    [ -z "$RESUME" ] && rm -f "$cache"
    : > "results/ablation_${deck}.log"
    for _ in $(seq 1 400); do
        ABLATE_PART="$PART" ABLATE_BUDGET=1800 python -m tools.ablation "$deck" "$N" 10,20 \
            > "results/ablation_${deck}.txt.new" \
            2>> "results/ablation_${deck}.log"
        # ablation.py returns early, printing nothing, while cards remain.
        if grep -q "$done_at" "results/ablation_${deck}.txt.new"; then
            if [ -n "$PART" ]; then
                cat "results/ablation_${deck}.txt.new"
                rm -f "results/ablation_${deck}.txt.new"
            else
                mv "results/ablation_${deck}.txt.new" "results/ablation_${deck}.txt"
            fi
            echo "DONE $deck $PART"
            break
        fi
    done
    if [ -e "results/ablation_${deck}.txt.new" ]; then
        # §0z370: 400 passes without a table is a failure, not a table.
        rm -f "results/ablation_${deck}.txt.new"
        echo "NO TABLE for $deck: see results/ablation_${deck}.log" >&2
        exit 1
    fi
done
echo "ALL DONE"

#!/usr/bin/env python3
"""A parallel rebuild's provenance: legs stamp shards, the coordinator merges
them, and nothing is merged that was built on other code (§0z94).

    python -m tests.test_parallel_rebuild
    python -m tests.test_parallel_rebuild --mutate   # 7 mutations, exact sets

Every case runs in its own temporary cache directory, so the repository's
PROVENANCE.json is never read or written.

CASES
  A  with PROVENANCE_SHARD set, a stamp goes to provenance.<deck>.json and
     PROVENANCE.json is not written
  B  --merge-shards folds the shard into PROVENANCE.json and deletes it
  C  a shard whose built-at fingerprint is not the live one is REFUSED:
     nothing is merged and the shard stays
  D  NEIGHBOUR: without PROVENANCE_SHARD a stamp writes PROVENANCE.json, as it
     always did, and makes no shard
  E  check_docs' cache check fails while a shard is unmerged
  F  a shard carries the record it supersedes, so a rebuild's history is
     longer and not different (stamp_built's `fresh` rule)

A DECK SPLIT OVER SEVERAL SESSIONS (§0z376)
  G  the shares cover every card once, whatever n, and no share's games are
     more than one card above another's
  H  a part's cache and shard have names of their own, which `caches()` does
     not take for a table's
  I  the parts are joined into the whole cache, in deck order, and removed
  J  a missing part is refused, and nothing is written
  K  parts from two different baselines are refused
  L  parts that measured one card twice are refused

MUTATIONS, WRITTEN BEFORE THE RUN, exact sets:
  stamp_built ignores PROVENANCE_SHARD            -> A, F
  the merge accepts any fingerprint               -> C
  nothing can see a shard (shards() is empty)     -> B, C, E

  every share is the whole deck                   -> G
  a part writes the whole deck's cache            -> H
  every part reads as having one baseline         -> K
  a row seen before is dropped from a later part  -> L
The first set was A, F before the split's cases were here; they stamp parts,
so it is A, F, H, I, J, K, L.

UNMUTATED (§0z15): D is the neighbour -- the serial path is unchanged. J has
two guards, the count of the parts and the deck's cards, and either refuses.
"""
import json
import os
import sys
import tempfile

import tools.ablation as AB
import tools.cache_manifest as CM
import tools.check_docs as CD
from edhmc.pending import build_pending

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
NAME = "ablation_cache_karlov_10-20_n15000_medblank.json"


def check(label, got, want):
    ok = got == want
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"   got {got!r}, want {want!r}"))


class Sandbox:
    """A temporary CACHE_DIR with one (empty) karlov cache in it."""

    def __enter__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = (CM.CACHE_DIR, CM.PROVENANCE)
        CM.CACHE_DIR = self.tmp.name
        CM.PROVENANCE = os.path.join(self.tmp.name, "PROVENANCE.json")
        with open(os.path.join(self.tmp.name, NAME), "w") as fh:
            json.dump({}, fh)
        return self

    def __exit__(self, *exc):
        CM.CACHE_DIR, CM.PROVENANCE = self.saved
        os.environ.pop("PROVENANCE_SHARD", None)
        self.tmp.cleanup()

    @property
    def shard(self):
        return os.path.join(self.tmp.name, "provenance.karlov.json")


def run_cases():
    PASS.clear()
    FAIL.clear()
    with Sandbox() as sb:
        os.environ["PROVENANCE_SHARD"] = "1"
        CM.stamp_built(NAME, "karlov", fresh=True)
        check("A a shard, and PROVENANCE.json untouched",
              (os.path.exists(sb.shard), os.path.exists(CM.PROVENANCE)),
              (True, False))
    with Sandbox() as sb:
        os.environ["PROVENANCE_SHARD"] = "1"
        CM.stamp_built(NAME, "karlov", fresh=True)
        os.environ.pop("PROVENANCE_SHARD")
        CM.merge_shards()
        check("B merged into PROVENANCE.json, shard gone",
              (NAME in CM.load_provenance(), os.path.exists(sb.shard)),
              (True, False))
    with Sandbox() as sb:
        with open(sb.shard, "w") as fh:
            json.dump({NAME: {"deck": "karlov", "built_at": "0" * 16,
                              "built_commit": "x", "verified": []}}, fh)
        try:
            CM.merge_shards()
            refused = False
        except SystemExit:
            refused = True
        check("C a shard built on other code is refused, nothing merged",
              (refused, NAME in CM.load_provenance(),
               os.path.exists(sb.shard)), (True, False, True))
    with Sandbox() as sb:
        CM.stamp_built(NAME, "karlov", fresh=True)
        check("D without the variable: PROVENANCE.json, no shard",
              (NAME in CM.load_provenance(), os.path.exists(sb.shard)),
              (True, False))
    with Sandbox() as sb:
        CM.stamp_built(NAME, "karlov", fresh=True)        # a recorded cache
        with open(sb.shard, "w") as fh:
            json.dump({}, fh)
        r = CD.check_caches_recorded()
        check("E check_docs fails on an unmerged shard",
              (r.ok, "unmerged provenance shard" in r.detail), (False, True))
    with Sandbox() as sb:
        CM.stamp_built(NAME, "karlov", fresh=True)        # the old record
        old = CM.load_provenance()[NAME]["built_utc"]
        os.environ["PROVENANCE_SHARD"] = "1"
        CM.stamp_built(NAME, "karlov", fresh=True)
        shard = (json.load(open(sb.shard)) if os.path.exists(sb.shard)
                 else {})
        sup = shard.get(NAME, {}).get("superseded", [])
        check("F the shard supersedes the old record",
              [s.get("built_utc") for s in sup], [old])
    split_cases()
    return set(FAIL)


def shares(costs, n):
    return [AB.share_of(costs, (k, n)) for k in range(1, n + 1)]


def split_cases():
    costs = {f"c{i}": (i * 7919) % 97 for i in range(63)}
    ok = True
    for n in (1, 2, 3, 5):
        got = shares(costs, n)
        load = [sum(costs[c] + AB.SHARE_OVERHEAD for c in s) for s in got]
        ok &= (sorted(c for s in got for c in s) == sorted(costs)
               and max(load) - min(load) <= max(costs.values())
               + AB.SHARE_OVERHEAD)
    check("G the shares cover each card once, evenly", ok, True)

    part = AB.Run("karlov", 15000, (10, 20), part=(2, 3))
    names = [c.name for c in build_pending("karlov")[0] if not c.is_land]
    with Sandbox() as sb:
        os.remove(os.path.join(sb.tmp.name, NAME))
        with open(os.path.join(sb.tmp.name, os.path.basename(part.cache)),
                  "w") as fh:
            json.dump({}, fh)
        os.environ["PROVENANCE_SHARD"] = "1"
        CM.stamp_built(os.path.basename(part.cache), "karlov", fresh=True)
        check("H a part has files of its own",
              (list(CM.caches()), sorted(os.listdir(sb.tmp.name))),
              ([], [f"part2of3.{NAME}", "provenance.karlov.2of3.json"]))

    def join(rows, bases=(1, 1, 1), n=3):
        """(joined or refused, the cache's keys, the files left)."""
        with Sandbox() as sb:
            os.remove(os.path.join(sb.tmp.name, NAME))
            os.environ["PROVENANCE_SHARD"] = "1"
            for k, (mine, base) in enumerate(zip(rows, bases), 1):
                f = f"part{k}of{n}.{NAME}"
                with open(os.path.join(sb.tmp.name, f), "w") as fh:
                    json.dump({"(baseline)": base, **{c: k for c in mine}}, fh)
                CM.stamp_built(f, "karlov", fresh=True)
            try:
                CM.merge_parts()
                done = "joined"
            except SystemExit:
                done = "refused"
            left = sorted(os.listdir(sb.tmp.name))
            keys = (list(json.load(open(os.path.join(sb.tmp.name, NAME))))
                    if NAME in left else None)
            return done, keys, len(left)

    thirds = [names[0::3], names[1::3], names[2::3]]
    check("I joined in deck order, the parts gone", join(thirds),
          ("joined", names + ["(baseline)"], 2))
    check("J a missing part is refused", join(thirds[:2]),
          ("refused", None, 4))
    check("K two baselines are refused", join(thirds, (1, 1, 2)),
          ("refused", None, 6))
    check("L a card measured twice is refused",
          join([names[0::3], names[1::3] + names[:1], names[2::3]]),
          ("refused", None, 6))


def main() -> int:
    if not MUTATE:
        print("Parallel rebuild provenance (§0z94)\n")
        run_cases()
        print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
        return 1 if FAIL else 0

    print("MUTATION RUN -- exact sets\n")
    real_stamp = CM.stamp_built

    def ignores_shard(*a, **k):
        v = os.environ.pop("PROVENANCE_SHARD", None)
        try:
            real_stamp(*a, **k)
        finally:
            if v is not None:
                os.environ["PROVENANCE_SHARD"] = v

    read, seen = CM.read_part, {}

    def one_base(path, shard):
        entry, got = read(path, shard)
        return entry, dict(got, **{"(baseline)": 1})

    def unseen(path, shard):
        entry, got = read(path, shard)
        before = seen.setdefault(os.path.dirname(path), set())
        new = {c: v for c, v in got.items()
               if c == "(baseline)" or c not in before}
        before.update(new)
        return entry, new

    muts = {
        "stamp_built ignores PROVENANCE_SHARD":
            (set("AFHIJKL"), (CM, "stamp_built", ignores_shard)),
        "the merge accepts any fingerprint":
            ({"C"}, (CM, "fingerprint", lambda deck: ("0" * 16, []))),
        "nothing can see a shard":
            ({"B", "C", "E"}, (CM, "shards", lambda: [])),
        "every share is the whole deck":
            ({"G"}, (AB, "share_of", lambda costs, part: list(costs))),
        "a part writes the whole deck's cache":
            ({"H"}, (AB.Run, "cache", property(
                lambda self: os.path.join("results", "caches", NAME)))),
        "every part reads as having one baseline":
            ({"K"}, (CM, "read_part", one_base)),
        "a row seen before is dropped from a later part":
            ({"L"}, (CM, "read_part", unseen)),
    }
    bad = 0
    for label, (want, (owner, name, fn)) in muts.items():
        print(f"-- {label}")
        real = getattr(owner, name)
        setattr(owner, name, fn)
        try:
            broke = run_cases()
        finally:
            setattr(owner, name, real)
        ok = broke == want
        bad += (not ok)
        print(f"   broke {sorted(broke) or 'nothing'}  expected "
              f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
    print(f"{len(muts) - bad} passed, {bad} failed "
          f"({len(muts)} mutations, exact sets)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

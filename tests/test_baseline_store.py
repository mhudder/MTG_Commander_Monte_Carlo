#!/usr/bin/env python3
"""A restarted ablation reads its finished games back instead of playing them
again (§0z280, §0z377).

    python -m tests.test_baseline_store
    python -m tests.test_baseline_store --mutate   # 6 mutations, exact sets

`main` keeps each finished chunk of games beside the cache, keyed on the code,
the run, its cards and the interpreter; a resumed run reads them, replays a few,
and plays only the chunks it lacks; they are deleted once the table is
complete. All of it on karlov, three cards, 10 seeds in chunks of 3, T10+T20,
one process, in a temporary directory -- no committed cache or provenance file
is touched.

CASES
  A  a stream with the store on writes one file a chunk, each with the run's
     key, and their untouched rows are `columns_all`'s
  B  a stream cut after two chunks and started again plays the other two only,
     and its rows are those of a stream with the store off, exactly
  C  the key: another N, other cards or a changed file each have another key;
     a chunk whose key was altered is not read, and is deleted
  D  the replay check: stored rows altered at a checked seed raise, the
     untouched game's (D1) and a card's (D2); at a seed the check does not
     replay they do NOT (D3 -- what it is blind to: it replays
     `STORE_CHECK_GAMES` seeds, not N)
  E  `main`, cut by its budget and run again, prints the table and deletes the
     store, playing each chunk once; with ABLATE_KEEP_GAMES=0 it plays the
     first ones again

MUTATIONS, WRITTEN BEFORE THE FIRST RUN, exact sets:
  `load_chunks` finds nothing                          -> B, C, D1, D2, E
  (D1 and D2 because they check what `load_chunks` returned. C was not in the
  set written before the run: it also asks that a foreign chunk is deleted,
  which is `load_chunks`'s work)
  the key covers no file (only the run's parameters)   -> C
  a chunk of another key is read                       -> C
  `check_store` checks nothing                         -> D1, D2
  `drop_store` deletes nothing                         -> E
  `save_chunk` writes nothing                          -> A, B, D1, D2, E
  (written with C, which saves its own chunk by the real function)

UNMUTATED (§0z15): the pool in `ablation_stream`, which is the same
`_play_chunk` in several processes -- read, not executed here; a rebuild runs
it.
"""
import contextlib
import io
import os
import shutil
import sys
import tempfile

import numpy as np

import tools.ablation as AB
import tools.cache_manifest as CM
from edhmc.pending import build_pending

MUTATE = "--mutate" in sys.argv
PASS, FAIL = [], []
TMP = tempfile.mkdtemp(prefix="edhmc_store_")
_REAL = {k: getattr(AB, k) for k in (
    "load_chunks", "check_store", "drop_store", "save_chunk", "parse_args",
    "STORE_KEY_FILES", "store_key", "_play_chunk", "CHUNK_GAMES",
    "build_pending", "check_scripted_coverage", "render_table")}
DECK, CMD = build_pending("karlov")
CARDS = [c.name for c in DECK if not c.is_land][:3]
PLAYED = []


class TmpRun(AB.Run):
    @property
    def cache(self):
        return os.path.join(TMP, f"ablation_cache_{self.deck}_n{self.n}.json")


def check(label, ok, detail=""):
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"\n        {detail}"))


def counting(args):
    PLAYED.append(args[0])
    return _REAL["_play_chunk"](args)


def rows(run, store):
    return dict(x for x in AB.ablation_stream(run, CARDS, 1, store=store) if x)


def empty():
    shutil.rmtree(TMP)
    os.makedirs(TMP)
    del PLAYED[:]


def run_cases():
    del PASS[:], FAIL[:]
    empty()
    AB._play_chunk, AB.CHUNK_GAMES = counting, 3
    run = TmpRun("karlov", 10, (10, 20), audit=0)
    chunks = [0, 3, 6, 9]
    where = AB.store_path(run)

    # A
    on = rows(run, True)
    files = sorted(os.listdir(where)) if os.path.isdir(where) else []
    ok = files == sorted(f"{lo}.npz" for lo in chunks)
    if ok:
        got = []
        for lo in chunks:
            with np.load(os.path.join(where, f"{lo}.npz")) as z:
                ok &= str(z["key"]) == AB.store_key(run, CARDS)
                got.append(z["base"])
        got = AB.as_columns(run, np.concatenate(got))
        want = AB.columns_all(run, DECK, CMD, 0, run.n)
        ok &= all(np.array_equal(got[t][m], want[t][m])
                  for t in run.horizons for m in run.metrics)
    check("A a file a chunk, with the run's key and the untouched rows", ok,
          f"files {files}")

    # B
    empty()
    stream = AB.ablation_stream(run, CARDS, 1, store=True)
    next(stream), next(stream)
    stream.close()
    again = rows(run, True)
    played = list(PLAYED)
    off = rows(run, False)
    check("B a cut stream plays only the chunks it lacks, to the same rows",
          played == chunks and again == off == on,
          f"played {played}, rows equal {again == off == on}")

    # C
    key = AB.store_key(run, CARDS)
    other = (AB.store_key(TmpRun("karlov", 11, (10, 20)), CARDS) != key
             and AB.store_key(run, CARDS[:2]) != key)
    probe = os.path.join(TMP, "probe.py")
    AB.STORE_KEY_FILES = AB.STORE_KEY_FILES + (probe,)
    moved = []
    for body in ("x = 1\n", "x = 2\n"):
        with open(probe, "w") as fh:
            fh.write(body)
        moved.append(AB.store_key(run, CARDS))
    AB.STORE_KEY_FILES = _REAL["STORE_KEY_FILES"]
    _REAL["save_chunk"](run, "0" * 64, 6, {"base": np.zeros(1)})
    there = os.path.exists(os.path.join(where, "6.npz"))
    left = AB.load_chunks(run, key)
    check("C another N, other cards, a changed file and an altered key miss",
          other and moved[0] != moved[1] and there
          and sorted(left) in ([0, 3, 9], [])
          and not os.path.exists(os.path.join(where, "6.npz")),
          f"other {other}, moved {moved[0] != moved[1]}, left {sorted(left)}")

    # D
    empty()
    rows(run, True)
    at = sorted(set(np.linspace(0, run.n - 1, AB.STORE_CHECK_GAMES)
                    .astype(int).tolist()))
    free = next(i for i in range(run.n) if i not in at)

    def raises(change):
        done = AB.load_chunks(run, key)
        if not done:
            return False
        change(done)
        try:
            AB.check_store(run, done)
        except RuntimeError:
            return True
        return False

    def base(i):
        def change(done):
            if done:
                done[i - i % 3]["base"][i % 3] += 1.0
        return change

    def cards(done):
        for c in done.values():
            for k in [k for k in c if k.startswith("r|")]:
                c[k] = c[k] + 1.0
    check("D1 an untouched row altered at a checked seed raises",
          raises(base(at[1])), "no error")
    check("D2 a card's rows altered raise", raises(cards), "no error")
    check("D3 a row altered at an unchecked seed is not caught (blind)",
          not raises(base(free)), "raised: it replays more than it says")

    # E: `main` on a deck of three cards and its lands
    small = [c for c in DECK if c.is_land or c.name in CARDS]
    AB.build_pending = lambda deck: ((small, CMD) if AB.parse_args([]) is run
                                     and sys._getframe(1).f_code.co_name
                                     == "main" else (DECK, CMD))
    AB.parse_args = lambda argv: run
    AB.check_scripted_coverage = lambda *a: None
    AB.render_table = lambda *a: "TABLE"
    stamp, CM.stamp_built = CM.stamp_built, lambda *a, **k: None
    names = ("ABLATE_PROCS", "ABLATE_KEEP_GAMES", "ABLATE_BUDGET")
    env = {k: os.environ.get(k) for k in names}

    def twice(keep):
        empty()
        os.environ.update(ABLATE_PROCS="1", ABLATE_KEEP_GAMES=keep)
        out = []
        for budget in ("0", "3600"):
            os.environ["ABLATE_BUDGET"] = budget
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), \
                    contextlib.redirect_stderr(io.StringIO()):
                AB.main([])
            out.append(buf.getvalue())
        return out, list(PLAYED), os.path.exists(where)
    try:
        kept, fresh = twice("1"), twice("0")
    finally:
        CM.stamp_built = stamp
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        for k in ("build_pending", "parse_args", "check_scripted_coverage",
                  "render_table"):
            setattr(AB, k, _REAL[k])
    check("E main cut and run again plays each chunk once, prints, and deletes "
          "the store; ABLATE_KEEP_GAMES=0 plays from the start",
          kept == (["", "TABLE"], chunks, False)
          and fresh == (["", "TABLE"], [0] + chunks, False),
          f"kept {kept}, fresh {fresh}")
    AB._play_chunk, AB.CHUNK_GAMES = _REAL["_play_chunk"], _REAL["CHUNK_GAMES"]
    return set(FAIL)


def restore():
    for k, v in _REAL.items():
        setattr(AB, k, v)


def any_key(run, key):
    """`load_chunks` that does not look at the key."""
    out = {}
    where = AB.store_path(run)
    for f in os.listdir(where) if os.path.isdir(where) else ():
        with np.load(os.path.join(where, f)) as z:
            out[int(f[:-4])] = {k: z[k] for k in z.files if k != "key"}
    return out


def main() -> int:
    try:
        if not MUTATE:
            print("The stored games: write, cut, resume, replay, delete\n")
            run_cases()
            print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
            return 1 if FAIL else 0
        print("MUTATION RUN -- exact sets\n")
        muts = {
            "load_chunks finds nothing":
                ({"B", "C", "D1", "D2", "E"}, "load_chunks", lambda run, key: {}),
            "the key covers no file":
                ({"C"}, "store_key", lambda run, names: repr(
                    (run.deck, run.n, run.horizons, names))),
            "a chunk of another key is read":
                ({"C"}, "load_chunks", any_key),
            "check_store checks nothing":
                ({"D1", "D2"}, "check_store", lambda *a: None),
            "drop_store deletes nothing":
                ({"E"}, "drop_store", lambda run: None),
            "save_chunk writes nothing":
                ({"A", "B", "D1", "D2", "E"}, "save_chunk",
                 lambda *a: None),
        }
        bad = 0
        for label, (want, name, val) in muts.items():
            print(f"-- {label}")
            setattr(AB, name, val)
            try:
                broke = run_cases()
            finally:
                restore()
            ok = broke == want
            bad += not ok
            print(f"   broke {sorted(broke) or 'nothing'}  expected "
                  f"{sorted(want)}  {'OK' if ok else '!!! UNEXPECTED'}\n")
        print(f"{len(muts) - bad} passed, {bad} failed "
              f"({len(muts)} mutations, exact sets)")
        return 1 if bad else 0
    finally:
        restore()
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

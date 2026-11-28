#!/usr/bin/env python3
"""A restarted ablation reads its baseline back instead of re-playing it
(§0z280).

    python -m tests.test_baseline_store
    python -m tests.test_baseline_store --mutate   # 5 mutations, exact sets

`main` stores the whole baseline (every metric column, every horizon, the
read masks) beside the cache, keyed on the code, the run and the
interpreter; a resumed run reads it, replays a few of its games, and uses it;
the store is deleted once the table is complete. All of it on karlov, N=24,
T10+T20, one process, in a temporary directory -- no committed cache or
provenance file is touched.

CASES
  A  a stream with the store on writes it: the file's key is the run's, its
     columns equal `columns_all` of the untouched deck, and its read masks
     equal `measure_baseline`'s
  B  a second stream with the store on does not measure the baseline (no
     `measure_baseline` call), and its card row equals the row of a stream
     with the store off, exactly, at both horizons
  C  the key: a run at another N does not read the store; a store whose key
     was altered is not read; the key moves when the content of a file it
     covers moves
  D  the replay check: a stored baseline altered at a checked seed raises;
     one altered at a seed the check does not replay does NOT (D2 -- what
     the check is blind to: it replays `STORE_CHECK_GAMES` games, not N)
  E  `main` resuming a cache with one card left and a valid store measures
     no baseline, prints the table, and deletes the store; with
     ABLATE_KEEP_BASELINE=0 it measures the baseline

MUTATIONS, WRITTEN BEFORE THE FIRST RUN, exact sets:
  `load_baseline_store` returns None (the store is never read) -> B, E
  the key covers no file (only the run's parameters)           -> C
  `check_baseline_store` checks nothing                        -> D
  `drop_baseline_store` deletes nothing                        -> E
  `save_baseline_store` writes nothing                         -> A, B, E

UNMUTATED (§0z15): the multi-process path of `ablation_stream` (the same
three calls, around a Pool) -- read, not executed here; a rebuild runs it.
"""
import contextlib
import io
import json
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
    "load_baseline_store", "check_baseline_store", "drop_baseline_store",
    "save_baseline_store", "measure_baseline", "parse_args",
    "STORE_KEY_FILES", "baseline_store_key")}


class TmpRun(AB.Run):
    @property
    def cache(self):
        return os.path.join(TMP, f"ablation_cache_{self.deck}_n{self.n}.json")


def check(label, ok, detail=""):
    (PASS if ok else FAIL).append(label.split(" ")[0])
    print(f"  {'PASS' if ok else 'FAIL'}  {label}"
          + ("" if ok else f"\n        {detail}"))


CALLS = [0]


def counting(*a, **k):
    CALLS[0] += 1
    return _REAL["measure_baseline"](*a, **k)


def stream_row(run, card, store):
    CALLS[0] = 0
    out = dict(AB.ablation_stream(run, [card], 1, store=store))
    return out[card], CALLS[0]


def same_row(a, b):
    return all(np.array_equal(np.asarray(a[t][m]), np.asarray(b[t][m]))
               for t in a for m in a[t]) and set(a) == set(b)


def run_cases():
    del PASS[:], FAIL[:]
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))
    AB.measure_baseline = counting
    run = TmpRun("karlov", 24, (10, 20))
    deck, cmd = build_pending("karlov")
    card = next(c.name for c in deck if not c.is_land)
    path = AB.baseline_store_path(run)

    # A
    row_on, _ = stream_row(run, card, True)
    ok, detail = os.path.exists(path), "no store written"
    if ok:
        direct = AB.columns_all(run, deck, cmd, 0, run.n)
        AB._worker_init(run, None)
        _b, masks = _REAL["measure_baseline"](run, None, 1)
        with np.load(path) as z:
            ok = (str(z["key"]) == AB.baseline_store_key(run)
                  and all(np.array_equal(z[f"col|{t}|{m}"], direct[t][m])
                          for t in run.horizons for m in run.metrics)
                  and np.array_equal(z["reads"], masks))
        detail = "key, columns or read masks differ"
    check("A the store is written with the run's key, columns and masks",
          ok, detail)

    # B
    row_again, calls = stream_row(run, card, True)
    row_off, _ = stream_row(run, card, False)
    check("B a resumed stream reads the store, and its row is the fresh row",
          calls == 0 and same_row(row_again, row_off) and same_row(row_on, row_off),
          f"measure_baseline calls={calls}, rows equal="
          f"{same_row(row_again, row_off)}")

    # C
    AB._worker_init(run, None)
    base, reads = _REAL["measure_baseline"](run, None, 1)
    _REAL["save_baseline_store"](run, base, reads)
    other_n = AB.load_baseline_store(TmpRun("karlov", 25, (10, 20))) is None
    with np.load(path) as z:
        arrays = {k: z[k] for k in z.files}
    arrays["key"] = np.array("0" * 64)
    np.savez_compressed(open(path, "wb"), **arrays)
    tampered = AB.load_baseline_store(run) is None
    probe = os.path.join(TMP, "probe.py")
    open(probe, "w").write("x = 1\n")
    AB.STORE_KEY_FILES = AB.STORE_KEY_FILES + (probe,)
    k1 = AB.baseline_store_key(run)
    open(probe, "w").write("x = 2\n")
    k2 = AB.baseline_store_key(run)
    AB.STORE_KEY_FILES = tuple(f for f in AB.STORE_KEY_FILES if f != probe)
    check("C another N, an altered key, and a changed file each miss",
          other_n and tampered and k1 != k2,
          f"other N missed={other_n} tampered missed={tampered} "
          f"key moved={k1 != k2}")

    # D
    idx = sorted(set(np.linspace(0, run.n - 1, AB.STORE_CHECK_GAMES)
                     .astype(int).tolist()))
    unchecked = next(i for i in range(run.n) if i not in idx)

    def altered(i):
        b = {t: {m: base[t][m].copy() for m in run.metrics}
             for t in run.horizons}
        b[20][run.metrics[0]][i] += 1.0
        return b
    try:
        AB.check_baseline_store(run, altered(idx[1]), reads)
        caught = False
    except RuntimeError:
        caught = True
    check("D1 a stored baseline altered at a checked seed raises", caught,
          "no error")
    try:
        AB.check_baseline_store(run, altered(unchecked), reads)
        blind = True
    except RuntimeError:
        blind = False
    check("D2 one altered at an unchecked seed is not caught (the blind spot)",
          blind, "raised: the check replays more than it says")

    # E
    for f in os.listdir(TMP):
        os.remove(os.path.join(TMP, f))
    nonlands = [c.name for c in deck if not c.is_land]
    cell = {t: {m: [float(v) for v in row_off[t][m]] for m in row_off[t]}
            for t in row_off}
    fake = {n: cell for n in nonlands[:-1]}
    fake[AB.BASELINE_KEY] = AB.baseline_record(base)
    json.dump(fake, open(run.cache, "w"))
    AB.save_baseline_store(run, base, reads)
    AB.parse_args = lambda argv: run
    stamp, CM.stamp_built = CM.stamp_built, lambda *a, **k: None
    env = {k: os.environ.get(k) for k in ("ABLATE_PROCS",
                                          "ABLATE_KEEP_BASELINE")}
    os.environ["ABLATE_PROCS"] = "1"
    try:
        CALLS[0] = 0
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), \
                contextlib.redirect_stderr(io.StringIO()):
            AB.main([])
        read_back = CALLS[0] == 0 and "MODEL-EVALUATED" in buf.getvalue()
        gone = not os.path.exists(path)
        json.dump(fake, open(run.cache, "w"))
        AB.save_baseline_store(run, base, reads)
        os.environ["ABLATE_KEEP_BASELINE"] = "0"
        CALLS[0] = 0
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            AB.main([])
        off_measures = CALLS[0] == 1
    finally:
        CM.stamp_built = stamp
        AB.parse_args = _REAL["parse_args"]
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    check("E main resumes on the store, completes, and deletes it; "
          "ABLATE_KEEP_BASELINE=0 measures",
          read_back and gone and off_measures,
          f"read back={read_back} deleted={gone} off measures={off_measures}")
    AB.measure_baseline = _REAL["measure_baseline"]
    return set(FAIL)


def restore():
    for k, v in _REAL.items():
        setattr(AB, k, v)


def main() -> int:
    try:
        if not MUTATE:
            print("The stored baseline, write -> resume -> replay -> delete\n")
            run_cases()
            print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
            return 1 if FAIL else 0
        print("MUTATION RUN -- exact sets\n")
        muts = {
            "load_baseline_store returns None":
                ({"B", "E"}, "load_baseline_store", lambda run: None),
            "the key covers no file":
                ({"C"}, "baseline_store_key",
                 lambda run: repr((run.deck, run.n, run.horizons))),
            "check_baseline_store checks nothing":
                ({"D1"}, "check_baseline_store", lambda *a: None),
            "drop_baseline_store deletes nothing":
                ({"E"}, "drop_baseline_store", lambda run: None),
            "save_baseline_store writes nothing":
                ({"A", "B", "E"}, "save_baseline_store", lambda *a: None),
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

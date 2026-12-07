#!/usr/bin/env python3
"""
validate.py - check that the MapReduce WordCount gives the right answer
(CST435 Assignment 2, Member 2)

The reference answer is computed with a plain single-process Python
collections.Counter over the same input, using the same word rule as mapper.py.

Modes
  local   simulate Hadoop Streaming on this machine:
              cat input | mapper.py | sort | reducer.py
          and compare the result with the reference count.
  hadoop  compare a Hadoop output folder (part-00000 ...) or a single
          merged file (hdfs dfs -getmerge) with the reference count.

Examples
  python3 validate.py local  datasets/small
  python3 validate.py hadoop results/wc_small --input datasets/small
  python3 validate.py local  sample.txt --top 20
"""
import argparse
import collections
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)*")  # same rule as mapper.py


def input_files(path):
    if os.path.isdir(path):
        return sorted(os.path.join(path, f) for f in os.listdir(path)
                      if os.path.isfile(os.path.join(path, f)) and not f.startswith((".", "_")))
    return [path]


def reference_count(files):
    c = collections.Counter()
    for fp in files:
        with open(fp, encoding="utf-8", errors="replace") as f:
            for line in f:
                c.update(WORD_RE.findall(line.lower()))
    return c


def parse_output(lines):
    c = {}
    for line in lines:
        line = line.rstrip("\n")
        if not line:
            continue
        word, _, n = line.rpartition("\t")
        if word in c:
            raise ValueError(f"word {word!r} appears twice in the output (reducer grouping failed)")
        c[word] = int(n)
    return c


def run_local_pipeline(files, mapper, reducer):
    """cat files | mapper | sort | reducer, all on this machine."""
    py = sys.executable
    t0 = time.perf_counter()
    mapped = []
    for fp in files:
        with open(fp, "rb") as f:
            r = subprocess.run([py, mapper], stdin=f, capture_output=True, check=True)
        mapped.extend(r.stdout.splitlines(keepends=True))
    t1 = time.perf_counter()
    mapped.sort()  # byte order, like Hadoop's shuffle/sort for Text keys
    t2 = time.perf_counter()
    r = subprocess.run([py, reducer], input=b"".join(mapped), capture_output=True, check=True)
    t3 = time.perf_counter()
    out = r.stdout.decode("utf-8").splitlines()
    timing = {"map": t1 - t0, "sort": t2 - t1, "reduce": t3 - t2, "total": t3 - t0}
    return parse_output(out), timing


def read_hadoop_output(path):
    files = input_files(path)
    files = [f for f in files if os.path.basename(f).startswith("part-") or not os.path.isdir(path)]
    if not files:
        raise SystemExit(f"no part-* files found in {path}")
    lines = []
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            lines.extend(f)
    return parse_output(lines)


def compare(result, ref, top):
    ok = True
    missing = [w for w in ref if w not in result]
    extra = [w for w in result if w not in ref]
    wrong = [w for w in ref if w in result and result[w] != ref[w]]
    total_ref, total_res = sum(ref.values()), sum(result.values())
    print(f"  total words    reference = {total_ref:,}   mapreduce = {total_res:,}")
    print(f"  distinct words reference = {len(ref):,}   mapreduce = {len(result):,}")
    for label, items in (("missing words", missing), ("extra words", extra), ("wrong counts", wrong)):
        if items:
            ok = False
            sample = ", ".join(f"{w}({result.get(w)} vs {ref.get(w)})" for w in items[:10])
            print(f"  ! {len(items)} {label}: {sample}")
    print(f"\n  Top {top} words:")
    for i, (w, n) in enumerate(sorted(result.items(), key=lambda kv: (-kv[1], kv[0]))[:top], 1):
        print(f"   {i:>3}. {w:<15} {n:>12,}")
    print("\nRESULT:", "PASS - MapReduce counts match the reference exactly" if ok else "FAIL - see differences above")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="mode", required=True)
    lp = sub.add_parser("local", help="run mapper|sort|reducer locally and compare")
    lp.add_argument("input", help="input file or folder")
    lp.add_argument("--mapper", default=os.path.join(HERE, "mapper.py"))
    lp.add_argument("--reducer", default=os.path.join(HERE, "reducer.py"))
    lp.add_argument("--top", type=int, default=10)
    hp = sub.add_parser("hadoop", help="compare Hadoop output with the reference")
    hp.add_argument("output", help="Hadoop output folder (part-*) or merged file")
    hp.add_argument("--input", required=True, help="the input file or folder the job used")
    hp.add_argument("--top", type=int, default=10)
    args = ap.parse_args()

    files = input_files(args.input)
    size = sum(os.path.getsize(f) for f in files)
    print(f"Input: {args.input}  ({len(files)} file(s), {size / 1024 ** 2:.1f} MB)")
    if args.mode == "local" and size > 200 * 1024 ** 2:
        print("  note: local mode keeps all mapper output in memory; use the small/medium dataset")

    t0 = time.perf_counter()
    ref = reference_count(files)
    t_ref = time.perf_counter() - t0
    print(f"Reference (single-process Counter): {t_ref:.2f}s")

    if args.mode == "local":
        result, t = run_local_pipeline(files, args.mapper, args.reducer)
        print(f"Local MapReduce pipeline: map {t['map']:.2f}s, sort {t['sort']:.2f}s, "
              f"reduce {t['reduce']:.2f}s, total {t['total']:.2f}s")
    else:
        result = read_hadoop_output(args.output)
        print(f"Hadoop output: {args.output}")

    sys.exit(0 if compare(result, ref, args.top) else 1)


if __name__ == "__main__":
    main()

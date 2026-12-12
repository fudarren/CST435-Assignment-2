#!/usr/bin/env python3
"""Time a child command with a monotonic clock and emit its duration."""

import subprocess
import sys
import time


def main():
    if len(sys.argv) < 3:
        print("usage: measure_command.py <timing-file> <command> [args...]", file=sys.stderr)
        return 2

    timing_file, command = sys.argv[1], sys.argv[2:]
    started = time.perf_counter()
    result = subprocess.run(command, check=False)
    elapsed = time.perf_counter() - started

    with open(timing_file, "w", encoding="ascii") as output:
        output.write(f"{elapsed:.6f}")
    print(f"BENCHMARK_SECONDS={elapsed:.6f}", flush=True)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
mapper.py - WordCount Mapper for Hadoop Streaming (CST435 Assignment 2, Member 2)

Reads raw text lines from STDIN and writes one "word<TAB>1" line per word to STDOUT.

Normalisation rules (kept identical in validate.py so results can be compared):
  * lower-case everything
  * a "word" is a run of letters a-z, optionally with inner apostrophes
    (e.g. "don't", "o'clock"); digits and punctuation are separators
"""
import re
import sys

WORD_RE = re.compile(r"[a-z]+(?:'[a-z]+)*")


def tokenize(line):
    return WORD_RE.findall(line.lower())


def main():
    # errors="replace" so one bad byte in a big dataset does not kill the task
    stdin = open(sys.stdin.fileno(), "r", encoding="utf-8", errors="replace", closefd=False)
    out = sys.stdout
    for line in stdin:
        for word in tokenize(line):
            out.write(f"{word}\t1\n")


if __name__ == "__main__":
    main()

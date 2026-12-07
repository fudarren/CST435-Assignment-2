#!/usr/bin/env python3
"""
reducer.py - WordCount Reducer for Hadoop Streaming (CST435 Assignment 2, Member 2)

Reads "word<TAB>count" lines from STDIN. Hadoop sorts the mapper output by key
before the reducer sees it, so all lines for the same word arrive together.
We keep a running total and emit "word<TAB>total" whenever the word changes.

Because addition is associative, the same script also works as the Combiner
(-combiner reducer.py), which pre-sums counts on each mapper node and cuts
the amount of data sent over the network during the shuffle.
"""
import sys


def main():
    current_word = None
    current_count = 0
    out = sys.stdout
    for line in sys.stdin:
        line = line.rstrip("\n")
        if not line:
            continue
        word, _, count = line.partition("\t")
        try:
            count = int(count)
        except ValueError:
            continue  # skip malformed lines instead of failing the job
        if word == current_word:
            current_count += count
        else:
            if current_word is not None:
                out.write(f"{current_word}\t{current_count}\n")
            current_word = word
            current_count = count
    if current_word is not None:
        out.write(f"{current_word}\t{current_count}\n")


if __name__ == "__main__":
    main()

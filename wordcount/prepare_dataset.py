#!/usr/bin/env python3
"""
prepare_dataset.py - build WordCount input datasets of several sizes
(CST435 Assignment 2, Member 2)

Two sources:
  gutenberg  (default) download public-domain books from Project Gutenberg,
             strip the licence header/footer, and use them as the base corpus.
  synthetic  offline fallback: generate English-like text whose word
             frequencies follow Zipf's law (like real text). Seeded, so every
             member who runs it gets byte-identical files.

The base corpus is then repeated until each target size is reached, and each
dataset is split into several part files so Hadoop creates several map tasks
(one per file / block). That matters for Member 3's 1 vs 2 vs 4 worker tests:
with a single small file, only one mapper runs and extra workers sit idle.

Examples
  python3 prepare_dataset.py                          # small/medium/large from Gutenberg
  python3 prepare_dataset.py --source synthetic       # no internet needed
  python3 prepare_dataset.py --sizes 50MB,1GB --parts 16
"""
import argparse
import json
import os
import random
import re
import sys
import urllib.request

# Well-known public-domain books (Project Gutenberg ebook ids)
GUTENBERG_IDS = {
    1342: "Pride and Prejudice", 84: "Frankenstein", 11: "Alice's Adventures in Wonderland",
    2701: "Moby Dick", 1661: "The Adventures of Sherlock Holmes", 98: "A Tale of Two Cities",
    74: "The Adventures of Tom Sawyer", 345: "Dracula", 1080: "A Modest Proposal",
    2600: "War and Peace", 1400: "Great Expectations", 174: "The Picture of Dorian Gray",
    76: "Adventures of Huckleberry Finn", 5200: "Metamorphosis", 1952: "The Yellow Wallpaper",
    16328: "Beowulf", 4300: "Ulysses", 2554: "Crime and Punishment", 64317: "The Great Gatsby",
    120: "Treasure Island",
}
URL = "https://www.gutenberg.org/cache/epub/{id}/pg{id}.txt"
START_RE = re.compile(r"\*\*\* ?START OF (THE|THIS) PROJECT GUTENBERG.*?\*\*\*", re.I)
END_RE = re.compile(r"\*\*\* ?END OF (THE|THIS) PROJECT GUTENBERG", re.I)


def parse_size(s):
    s = s.strip().upper()
    for unit, mult in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if s.endswith(unit):
            return int(float(s[: -len(unit)]) * mult)
    return int(s)


def fmt_size(n):
    for unit, mult in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if n >= mult:
            return f"{n / mult:g}{unit}"
    return f"{n}B"


def strip_gutenberg(text):
    m = START_RE.search(text)
    if m:
        text = text[m.end():]
    m = END_RE.search(text)
    if m:
        text = text[: m.start()]
    return text.strip() + "\n"


def get_gutenberg_corpus(cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    books, sources = [], []
    for bid, title in GUTENBERG_IDS.items():
        path = os.path.join(cache_dir, f"pg{bid}.txt")
        if not os.path.exists(path):
            try:
                print(f"  downloading #{bid} {title} ...", flush=True)
                req = urllib.request.Request(URL.format(id=bid), headers={"User-Agent": "cst435-wordcount"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    raw = r.read().decode("utf-8", errors="replace")
                with open(path, "w", encoding="utf-8") as f:
                    f.write(strip_gutenberg(raw))
            except Exception as e:  # network down, blocked, etc.
                print(f"  ! skipped #{bid}: {e}", file=sys.stderr)
                continue
        with open(path, encoding="utf-8") as f:
            books.append(f.read())
        sources.append({"id": bid, "title": title, "url": URL.format(id=bid)})
    if not books:
        raise RuntimeError("no Gutenberg books could be downloaded; try --source synthetic")
    return "".join(books), sources


COMMON = ("the of and to a in that is was he for it with as his on be at by i this had not are but from "
          "or have an they which one you were her all she there would their we him been has when who will "
          "more no if out so said what up its about into than them can only other new some could time these "
          "two may then do first any my now such like our over man me even most made after also did many "
          "before must through back years where much your way well down should because each just those people "
          "how too little state good very make world still own see men work long get here between both life "
          "being under never day same another know while last might us great old year off come since against "
          "go came right used take three cloud parallel data computer hadoop python docker map reduce node").split()


def synthetic_corpus(target_bytes, seed=435):
    """Zipf-distributed text, ~target_bytes, deterministic for a given seed."""
    rng = random.Random(seed)
    letters = "abcdefghijklmnopqrstuvwxyz"
    vocab = list(dict.fromkeys(COMMON))
    while len(vocab) < 50000:
        w = "".join(rng.choice(letters) for _ in range(rng.randint(3, 10)))
        if w not in vocab:
            vocab.append(w)
    weights = [1.0 / (r + 1) for r in range(len(vocab))]  # Zipf, s = 1
    cum, total = [], 0.0
    for w in weights:
        total += w
        cum.append(total)
    out, size = [], 0
    while size < target_bytes:
        n = rng.randint(6, 16)
        words = rng.choices(vocab, cum_weights=cum, k=n)
        line = " ".join(words).capitalize() + rng.choice([".", ".", ",", "!", "?"]) + "\n"
        out.append(line)
        size += len(line)
    return "".join(out)


def write_dataset(corpus, name, target, parts, out_dir):
    ddir = os.path.join(out_dir, name)
    os.makedirs(ddir, exist_ok=True)
    for f in os.listdir(ddir):
        if f.startswith("part-"):
            os.remove(os.path.join(ddir, f))
    per_part = max(1, target // parts)
    data = corpus.encode("utf-8")
    pos, written = 0, 0
    files = []
    for i in range(parts):
        path = os.path.join(ddir, f"part-{i:03d}.txt")
        want = per_part if i < parts - 1 else target - written
        with open(path, "wb") as f:
            got = 0
            while got < want:
                chunk = data[pos: pos + (want - got)]
                # finish on a line boundary so no word is cut in half
                nl = chunk.rfind(b"\n")
                if nl == -1:
                    chunk = data[pos:]
                    nl = chunk.find(b"\n")
                    chunk = chunk[: nl + 1] if nl != -1 else chunk
                else:
                    chunk = chunk[: nl + 1]
                f.write(chunk)
                got += len(chunk)
                pos += len(chunk)
                if pos >= len(data):
                    pos = 0  # wrap around: repeat the corpus
        written += got
        files.append(os.path.basename(path))
    return {"name": name, "dir": ddir, "bytes": written, "size": fmt_size(written), "files": files}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", choices=["gutenberg", "synthetic"], default="gutenberg")
    ap.add_argument("--sizes", default="10MB,100MB,500MB", help="comma list, e.g. 10MB,100MB,1GB")
    ap.add_argument("--names", default="small,medium,large", help="names matching --sizes")
    ap.add_argument("--parts", type=int, default=8, help="part files per dataset (>= number of workers)")
    ap.add_argument("--out", default="datasets")
    args = ap.parse_args()

    sizes = [parse_size(s) for s in args.sizes.split(",")]
    names = args.names.split(",")
    if len(names) != len(sizes):
        names = [fmt_size(s) for s in sizes]
    os.makedirs(args.out, exist_ok=True)

    print(f"Building base corpus from source = {args.source}")
    if args.source == "gutenberg":
        corpus, sources = get_gutenberg_corpus(os.path.join(args.out, "_gutenberg_cache"))
    else:
        corpus = synthetic_corpus(min(max(sizes), 20 * 1024 ** 2))
        sources = [{"title": "synthetic Zipf text", "seed": 435}]
    print(f"Base corpus: {fmt_size(len(corpus.encode('utf-8')))} from {len(sources)} source(s)")

    manifest = {"source": args.source, "sources": sources, "datasets": []}
    for name, size in zip(names, sizes):
        info = write_dataset(corpus, name, size, args.parts, args.out)
        manifest["datasets"].append(info)
        print(f"  {name:<8} {info['size']:>8}  {len(info['files'])} files -> {info['dir']}")
    with open(os.path.join(args.out, "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"Manifest written to {os.path.join(args.out, 'manifest.json')}")


if __name__ == "__main__":
    main()

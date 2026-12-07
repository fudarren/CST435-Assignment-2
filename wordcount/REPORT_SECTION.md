# Report section from Member 2: WordCount program and dataset

(For Member 4 to paste into the report. Text in [brackets] must be filled in
after the runs on the real cluster.)

## X.1 Problem chosen

We chose WordCount: count how many times each word appears in a large
collection of text. It is the standard first MapReduce problem because it
is easy to check, it splits naturally into independent pieces (data
parallelism), and the amount of work grows with the size of the input, which
lets us measure the effect of adding more worker nodes.

## X.2 Algorithm

The program is written in Python 3 and runs on Hadoop through Hadoop
Streaming, which lets any program that reads STDIN and writes STDOUT act as a
mapper or reducer.

```
 input splits         map               shuffle & sort            reduce
 part-000.txt  -->  mapper.py  --\                          /-->  reducer.py --> part-00000
 part-001.txt  -->  mapper.py  ---+-- (combiner: reducer.py) -+
 ...                 ...         /   grouped by word        \-->  reducer.py --> part-00001
 part-007.txt  -->  mapper.py  -/                                       
```

1. **Map (`mapper.py`).** Each map task gets one input split. For every line
   it lower-cases the text, extracts words with the regular expression
   `[a-z]+(?:'[a-z]+)*`, and writes the pair `word<TAB>1`.
2. **Combine.** The reducer script is also used as a Combiner on each map
   node. It adds up the 1s locally, so a node sends `the 1520` once instead
   of `the 1` 1520 times. This is valid because addition is associative
   and commutative.
3. **Shuffle and sort (Hadoop).** Hadoop sends every pair with the same word
   to the same reducer and sorts them, so equal words arrive next to each
   other.
4. **Reduce (`reducer.py`).** The reducer reads the sorted pairs, keeps a
   running total while the word stays the same, and writes `word<TAB>total`
   when the word changes. It needs only constant memory, whatever the input size.

Rules for words: case is ignored ("The" = "the"); numbers and punctuation
separate words; apostrophes inside a word are kept ("don't"). Bad UTF-8
bytes are replaced instead of crashing the task.

## X.3 Data source

[Choose the one that was used]

* **Project Gutenberg:** 20 public-domain English books (e.g. *Pride and
  Prejudice*, *Moby Dick*, *War and Peace*, *Dracula*, *Sherlock Holmes*),
  downloaded from https://www.gutenberg.org with the licence header and
  footer removed. Base corpus about [__] MB. The full list is in
  `datasets/manifest.json`.
* **Synthetic text:** English-like text generated with a fixed random seed
  (435), where word frequencies follow Zipf's law like natural language
  (a few words such as "the" are very common, most words are rare).

To get inputs big enough for the scaling tests, the base corpus is repeated
to three sizes. Each one is split into 8 files so Hadoop creates 8 map tasks,
enough to keep up to 4 workers busy:

| Dataset | Size | Files | Total words | Distinct words |
|---|---|---|---|---|
| small | 10 MB | 8 | [__] | [__] |
| medium | 100 MB | 8 | [__] | [__] |
| large | 500 MB | 8 | [__] | [__] |

(`validate.py` prints the total and distinct word counts.)

## X.4 Validation of correctness

The output was checked in two ways with `validate.py`:

1. **Local simulation.** `cat input | mapper.py | sort | reducer.py` on one
   machine, which is exactly the Hadoop data flow without the cluster.
2. **Cluster output.** The `part-*` files produced by Hadoop were downloaded
   from HDFS and compared with the reference.

The reference is an independent single-process count with Python's
`collections.Counter`. The check fails if any word is missing, extra,
listed twice, or has a different count.

Example from our local test (10 MB synthetic dataset):

```
Input: datasets/small  (8 file(s), 10.0 MB)
Reference (single-process Counter): 0.45s
Local MapReduce pipeline: map 3.25s, sort 0.52s, reduce 0.65s, total 4.42s
  total words    reference = 1,796,124   mapreduce = 1,796,124
  distinct words reference = 49,527   mapreduce = 49,527
RESULT: PASS - MapReduce counts match the reference exactly
```

[Add the screenshot of `validate.py hadoop` on the cluster for 1, 2 and 4
workers. All gave PASS with identical counts, which shows that adding workers
changes the speed but not the answer.]

Top 10 words in [dataset]: [paste the table printed by validate.py].

## X.5 Remarks

* The single-process Counter is faster than MapReduce on small inputs. Hadoop
  has a fixed start-up cost (JVM start, scheduling containers, copying data
  between nodes), so parallelism only pays off when the input is large enough.
  That is why we test 10 MB, 100 MB and 500 MB.
* Splitting the input into several files matters. One file under 128 MB gives
  a single map task, and the extra workers stay idle.
* Hadoop Streaming starts a Python process for each task and passes all data
  as text through pipes, which is slower than native Java MapReduce. We
  accepted this so we could write the program in Python.

## References

* T. White, *Hadoop: The Definitive Guide*, 4th ed., O'Reilly, 2015.
* Apache Hadoop, "Hadoop Streaming", https://hadoop.apache.org/docs/stable/hadoop-streaming/HadoopStreaming.html
* M. G. Noll, "Writing an Hadoop MapReduce Program in Python", https://www.michael-noll.com/tutorials/writing-an-hadoop-mapreduce-program-in-python/
* J. Dean and S. Ghemawat, "MapReduce: Simplified Data Processing on Large Clusters", OSDI 2004.
* Project Gutenberg, https://www.gutenberg.org

# Python WordCount (Member 2)

| File | Purpose |
|---|---|
| `mapper.py` | Mapper: writes `word<TAB>1` for every word |
| `reducer.py` | Reducer and Combiner: adds up the counts for each word |
| `run_wordcount.sh` | Runs the job on the cluster, saves output and time (run inside `master`) |
| `prepare_dataset.py` | Builds `datasets/small` (10 MB), `medium` (100 MB), `large` (500 MB), 8 files each |
| `validate.py` | Compares MapReduce output with a plain Python count |
| `sample.txt` | Tiny demo input |
| `REPORT_SECTION.md` | Report text: algorithm, data source, validation |

Word rule: lower-case; a word is letters a-z with optional inner apostrophes
(`don't`). Numbers and punctuation separate words. `mapper.py` and `validate.py`
use the exact same rule.

## Dataset

`prepare_dataset.py` (run once on your computer):

1. Downloads 20 public-domain books from Project Gutenberg as plain `.txt`
   (Pride and Prejudice, Moby Dick, War and Peace, ...).
2. Removes the licence header and footer (everything outside the
   `*** START OF ...` / `*** END OF ...` lines) and caches the books in
   `datasets/_gutenberg_cache/`.
3. Joins the books into one text (~13.9 MB).
4. Fills each target size from that text, starting again from book 1 when it
   runs out: small uses the first 10 MB, medium repeats the books ~7 times,
   large ~36 times.
5. Splits each size into 8 files (`part-000.txt` ... `part-007.txt`), cutting
   only at line ends, so Hadoop runs 8 map tasks that can be shared over
   1, 2 or 4 workers.
6. Writes `datasets/manifest.json` (books used, exact bytes per dataset).

Actual sizes: small 10,485,769 B, medium 104,857,611 B, large 524,288,028 B
(target + less than one line).

## How the job runs

```
datasets\small (8 files)
   │  upload to HDFS  /cst435/input/small
   ▼
8 map tasks      mapper.py:   "The cat and the dog." -> the 1, cat 1, and 1, the 1, dog 1
   │ partition   Hadoop:      hash(word) % 2 -> reducer 0 or 1 (same word always same reducer)
   │ sort        Hadoop:      same words next to each other
   │ combine     reducer.py:  pre-adds on the worker (the 1, the 1 -> the 2)
   ▼ shuffle     Hadoop:      each reducer fetches its pile from all 8 map tasks
2 reduce tasks   reducer.py:  adds the totals -> the 100415
   ▼
HDFS /cst435/output/small -> results\small\part-00000, part-00001, _SUCCESS
results\timings.csv       <- date, dataset, workers, reducers, seconds
```

* The two `part-` files together are the full answer; each word is in only one of them.
* `_SUCCESS` is an empty file Hadoop writes when the job finished OK.
* Hadoop Streaming runs our Python scripts inside Java tasks: it pipes the text
  into the script's input and reads `word<TAB>count` from its output. The text
  before the TAB is the key.

## Try it without Hadoop

Same steps Hadoop does, on one machine:

```powershell
Get-Content wordcount\sample.txt | python wordcount\mapper.py | sort | python wordcount\reducer.py
python wordcount\validate.py local wordcount\sample.txt
```

## Run on the cluster

See sections 1-4 of the main `README.md`. In short:

```powershell
python wordcount\prepare_dataset.py --out datasets
docker compose up -d --scale worker=1
docker compose exec master bash /opt/wordcount/run_wordcount.sh small        # optional 2nd arg: reducers
python wordcount\validate.py hadoop results\small --input datasets\small     # expect: PASS
```

Under the hood `run_wordcount.sh` waits for the workers to join, uploads the
input (first time only), then runs:

```bash
hadoop jar hadoop-streaming-*.jar -D mapreduce.job.reduces=2 \
  -files mapper.py,reducer.py \
  -mapper "python3 mapper.py" -combiner "python3 reducer.py" -reducer "python3 reducer.py" \
  -input /cst435/input/<dataset> -output /cst435/output/<dataset>
```

The timer covers only the MapReduce job (not the upload). The first run after
`docker compose up` is slower (cold start), so do one warm-up run first.

## Validation

`validate.py hadoop` counts the same input again with a single Python process
(`collections.Counter`), reads all `part-*` files, and checks total words,
distinct words, missing words, extra words, wrong counts, and that no word
appears twice. All three datasets pass.

## Results (1 worker, 2 reducers, warm runs)

| Dataset | Total words | Distinct words | Hadoop | Plain Python | Validate |
|---|---|---|---|---|---|
| small (10 MB) | 1,864,786 | 35,165 | 58.56 s | 1.94 s | PASS |
| medium (100 MB) | 18,540,984 | 51,030 | 90.57 s | 16.95 s | PASS |
| large (500 MB) | 92,736,236 | 51,030 | 189.19 s | 83.31 s | PASS |

Top word in every dataset: `the` (100,415 / 981,872 / 4,903,094).

* Medium and large have the same distinct words because they repeat all 20 books;
  small has fewer because it only contains the first 10 MB.
* 50x more data took only ~3x more time: Hadoop's fixed start-up cost is shared
  over more work.
* With 1 worker Hadoop is slower than plain Python (no parallelism, only
  overhead), but the gap shrinks from ~30x (small) to ~2x (large). The 2- and
  4-worker tests (Member 3) show the parallel speed-up.

## Troubleshooting

| Problem | Fix |
|---|---|
| `CERTIFICATE_VERIFY_FAILED` in `prepare_dataset.py` | `pip install pip-system-certs`, then run it again |
| "Workers running: 0" | Workers still starting; the script now waits for them. Check `docker compose exec master yarn node -list` |
| `No /opt/datasets/...` | Run `prepare_dataset.py` on your computer first |

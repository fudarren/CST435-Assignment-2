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
(`don't`). Numbers and punctuation separate words.

Try it without Hadoop (same steps Hadoop does, on one machine):

```powershell
Get-Content wordcount\sample.txt | python wordcount\mapper.py | sort | python wordcount\reducer.py
python wordcount\validate.py local wordcount\sample.txt
```

On the cluster, see sections 1-4 of the main `README.md`. Under the hood
`run_wordcount.sh` runs:

```bash
hadoop jar hadoop-streaming-*.jar -D mapreduce.job.reduces=2 \
  -files mapper.py,reducer.py \
  -mapper "python3 mapper.py" -combiner "python3 reducer.py" -reducer "python3 reducer.py" \
  -input /cst435/input/<dataset> -output /cst435/output/<dataset>
```

# Performance experiment evidence

These results are retained in Git for the performance-testing contribution.
The experiment used Hadoop Streaming WordCount on a fixed synthetic dataset
(seed 435), eight input files totaling 104,857,635 bytes, and two reducers.
All containers ran on one Windows/WSL 2 host.

## Organization

| Directory | Evidence |
|---|---|
| [raw/](raw/) | Original append-only JSONL logs, including timings, warm-ups, readiness, validation and environment metadata |
| [processed/](processed/) | Statistical summary in CSV and Markdown |
| [graphs/](graphs/) | Execution time, speedup and efficiency figures in 300 DPI PNG and SVG |
| [medium/](medium/) | Last downloaded one-worker Hadoop output: two reducer partitions and `_SUCCESS` |

The downloaded output is a snapshot of the final job, not a separate output
archive for each run. Per-run validation results are preserved in the raw logs.
Do not manually edit raw timings or overwrite these logs with new experiments.

## Which logs enter the final comparison?

- [medium-strong-scaling-baseline.jsonl](raw/medium-strong-scaling-baseline.jsonl):
  one worker, one warm-up and five validated measured runs.
- [medium-strong-scaling-resume.jsonl](raw/medium-strong-scaling-resume.jsonl):
  two and four workers, one warm-up and five validated measured runs each.
- [medium-strong-scaling.jsonl](raw/medium-strong-scaling.jsonl):
  retained initial attempt. It completed one-worker runs, then encountered
  a readiness probe timeout at two workers. Its image ID differs from the
  final series, so it is **excluded** from the final comparison.

The final two logs have matching image IDs and input hashes. The reported
comparison contains 15 successful measured runs, excludes three warm-ups,
and has no failed or invalid measured runs. Each accepted output matched
17,960,671 total tokens and 49,984 distinct words.

## Results

| Workers | Valid runs | Mean (s) | Sample SD (s) | Speedup | Efficiency (%) |
|---:|---:|---:|---:|---:|---:|
| 1 | 5 | 100.49 | 9.66 | 1.000 | 100.00 |
| 2 | 5 | 96.05 | 6.43 | 1.046 | 52.32 |
| 4 | 5 | 95.79 | 15.20 | 1.049 | 26.23 |

See the [complete summary](processed/summary_medium.md) and
[performance analysis](../docs/performance-analysis.md). The timing ranges
overlap, and these observations do not establish a reliable speed advantage
for four workers. The final scale order was 2, 4, then 1.

## Regenerate the tables and figures

From the repository root in PowerShell:

```powershell
python benchmarks\analyze.py --input results\raw\medium-strong-scaling-baseline.jsonl results\raw\medium-strong-scaling-resume.jsonl --dataset medium
```

For a new experiment, follow the [benchmark guide](../benchmarks/README.md)
and choose a new experiment ID. Generated input datasets are not committed;
the guide provides the deterministic generation command.

## Verification

The following checks passed:

- `python -m unittest discover -s benchmarks -p "test_*.py"`: eight tests.
- Python compilation, shell syntax and local sample WordCount validation.
- Independent recalculation of the summary metrics from the final raw logs.
- Input hash and image-ID equality across the final logs.
- Verification of three 300 DPI PNGs and three SVGs.
- Successful Compose cleanup after both final experiment logs.

The logs record the pre-commit source revision and a dirty worktree because
the benchmark was implemented and tested before committing. A future commit
containing these scripts does not retroactively change that recorded revision.

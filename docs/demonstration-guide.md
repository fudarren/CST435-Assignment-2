# Performance demonstration guide (2–3 minutes)

The full benchmark is longer than this presentation slot. Start it before
recording, capture genuine clips of worker registration as the scale changes,
and use saved results for the comparison segment.

## Demonstration sequence

1. Show `docker compose version`, `docker info`, and `wsl --status` to establish
   the runtime and WSL backend.
2. Show the dataset manifest and the local sample correctness check:

   ```powershell
   Get-Content datasets\manifest.json
   python wordcount\validate.py local wordcount\sample.txt
   ```

3. Run the complete 1/2/4-worker series (the default is one warm-up and five
   measured runs per worker count):

   ```powershell
   python benchmarks\benchmark.py --dataset-path datasets\medium --workers 1 2 4 --warmups 1 --repetitions 5
   ```

   The harness recreates the cluster per configuration, waits for YARN and
   HDFS readiness, and validates every output before treating its timing as
   valid. To show worker registration independently while a configuration is
   running, use another terminal:

   ```powershell
   docker compose exec master yarn node -list
   docker compose exec master hdfs dfsadmin -report
   ```

4. Rebuild tables and figures from the completed experiment:

   ```powershell
   python benchmarks\analyze.py --input results\raw\medium-strong-scaling-baseline.jsonl results\raw\medium-strong-scaling-resume.jsonl --dataset medium
   ```

5. Present `results\processed\summary_medium.md` and the three figures in
   `results\graphs\`. Explain the measured speedup, efficiency, run variability,
   and that the containers share one physical machine.

## Suggested spoken script

> “Our performance test uses strong scaling: the input, WordCount program and
> reducer count remain constant while we increase the Hadoop worker containers
> from one to two and four. The benchmark waits for the requested workers,
> excludes cluster startup and input upload from job time, and validates each
> result against a sequential reference. This table and these plots come from
> the recorded repeated runs; failed or invalid outputs are excluded. The
> containers all share one laptop, so these results measure worker scaling on a
> single host, not a multi-computer cloud cluster. The mean dropped from
> 100.49 seconds to 95.79 seconds, or roughly 1.05 times speedup at four
> workers. That small difference was less than the run-to-run spread, and
> four-worker efficiency was about 26 percent.”


## Evidence to capture

- Docker/WSL versions and host CPU/memory/resource settings.
- `docker compose ps` and YARN node listing for 1, 2, and 4 workers.
- Raw JSONL run events showing warm-ups, measured durations, and validation.
- The processed summary table and all three generated figures.
- A Hadoop output validation showing `RESULT: PASS`.

Capture genuine terminal output/screenshots during the actual run; this
repository does not include fabricated screenshots or measurements.

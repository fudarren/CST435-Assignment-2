# Performance testing plan and repository assessment

## Repository assessment

- **Problem and algorithm:** Python 3 WordCount using Hadoop Streaming. The
  mapper lowercases and tokenizes text, Hadoop shuffles/sorts the keys, and
  the reducer (also used as a combiner) sums counts.
- **Framework:** Apache Hadoop 3.5.0, configured for YARN inside the Docker
  image. Python workers are launched by Hadoop Streaming; Spark, Hadoop, and
  MPI are not installed as host dependencies.
- **Architecture:** one Compose master container runs NameNode and
  ResourceManager. Scaling the `worker` service adds containers running
  DataNode and NodeManager. The README documents scaling through one, two, or
  four workers. These are containers on one physical host, not separate
  computers.
- **Workload:** the dataset generator creates eight input files, providing
  eight map tasks. The current Hadoop job uses two reducers. Holding reducers
  constant isolates worker-count changes, though it limits reduce-stage
  parallelism to two tasks.
- **Existing performance support:** `run_wordcount.sh` already runs a Hadoop
  job and appends manual timings, while `validate.py` verifies exact output
  counts. Before this change, there was no repeatable orchestration for all
  worker counts, no persisted per-run validity metadata, and no statistical
  or graph-generation workflow.
- **Core algorithm changes:** none. The mapper and reducer are unchanged. The
  run script now delegates job timing to a small monotonic-clock wrapper and
  exposes a machine-readable duration for the separate benchmark harness.

## Environment and setup

The inspected host is Windows 11 with Git 2.39.0, Python 3.11.3 (and a Python
3.14.2 launcher entry), Java 23.0.1, and Matplotlib 3.8.4. The CPU is an Intel
i5-10300H with four physical cores and eight logical processors; Windows
reports 23.8 GiB visible memory. The initial attempt was blocked by the
unavailable Docker/WSL 2 setup. After the user enabled WSL 2 and installed
Docker Desktop, its per-user CLI directory was added to the test process's
PATH. Docker Desktop 4.102.0, Engine 29.10.1 and Compose v5.8.1 were verified.
The engine reported eight logical CPUs and 12,434,030,592 bytes of RAM.

No system software or Python packages were installed by the benchmark. The
user moved Docker storage to `D:\` before the Hadoop image was built.
Matplotlib 3.8.4 was already available. No standalone Spark, Hadoop, or MPI
installation was needed.

The medium dataset was generated offline from the seeded synthetic Zipf
corpus: eight files totaling 104,857,635 bytes. Prior one-worker timings
are not used, as their original raw log and inputs are absent.

## Controlled experiment

Use the same prepared dataset, source revision, Hadoop image, host, two-reducer
configuration, and Docker resource allocation for worker counts 1, 2, and 4.
For each configuration, recreate the cluster and wait for the requested YARN
nodes and HDFS DataNodes. Execute one warm-up and at least five measured runs.
The timer covers Hadoop job submission through completion, excluding container
startup, the initial HDFS upload, result download, and validation. Validate
every output against the single-process reference before accepting its timing.

Capture raw JSONL events with timestamps, Git commit, dataset byte size and
files, worker/container counts, YARN resources, run type/status, elapsed time,
and validation output. Preserve failed runs but exclude them from summary
statistics. Analyze mean, median, sample standard deviation, min/max, speedup,
efficiency, and time reduction; regenerate the execution-time, ideal-versus-
measured speedup, and parallel-efficiency graphs from raw data.

Run commands and manual setup, troubleshooting, and report/demonstration
guidance are in [benchmarks/README.md](../benchmarks/README.md),
[performance-analysis.md](performance-analysis.md), and
[demonstration-guide.md](demonstration-guide.md).

## Contribution summary

- Added the Compose benchmark driver, JSONL event recording, validation gates,
  analyzer, tests, and reproducible plotting.
- Updated the WordCount job timer to measure the Hadoop child process with a
  single monotonic clock and precise machine-readable output; the algorithm
  itself is unchanged.
- Added performance methodology, setup instructions, a results-ready report
  section, and a short demonstration guide.
- Verified the local sample WordCount pipeline and analyzer calculations and
  graph outputs.
- Completed 15 comparable measured runs and three warm-ups; all passed
  exact output validation. Kept the original failed configuration log
  separately and repeated the baseline with the same image as the scaled
  configurations. Generated the summary and three figures in both PNG and SVG.
- Experimental evidence and conclusions are tracked in
  [performance-analysis.md](performance-analysis.md).

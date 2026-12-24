# Distributed WordCount with Docker and Apache Hadoop

CST435 Assignment 2. A Python WordCount (Hadoop Streaming) runs on a Hadoop
cluster built with Docker Compose. We compare the run time with 1, 2 and 4 workers.

## Cluster design

```
                 +-------------------------------+
                 |  master                       |
                 |  - NameNode       (HDFS boss) |   http://localhost:9870
                 |  - ResourceManager (YARN boss)|   http://localhost:8088
                 +---------------+---------------+
                                 |
         +-----------------------+-----------------------+
         |                       |                       |
 +-------+--------+      +-------+--------+      +-------+--------+
 | worker 1       |      | worker 2       |  ... | worker N       |
 | - DataNode     |      | - DataNode     |      | - DataNode     |
 | - NodeManager  |      | - NodeManager  |      | - NodeManager  |
 +----------------+      +----------------+      +----------------+
```

* **master** (1 container): keeps the list of files in HDFS and decides which
  worker runs which task.
* **worker** (N containers): stores pieces of the input and runs the Python
  map and reduce tasks. Each worker offers 3 task slots of 512 MB, so more
  workers = more tasks at the same time.

| File / folder | Purpose |
|---|---|
| `Dockerfile` | Hadoop 3.5.0 image + Python 3 + our config and start scripts |
| `docker-compose.yaml` | The `master` and `worker` services |
| `conf/` | Hadoop config files (core, hdfs, yarn, mapred, scheduler, log4j) |
| `scripts/` | `start-master.sh`, `start-worker.sh` |
| `wordcount/` | Python mapper/reducer, dataset and validation scripts, `run_wordcount.sh` (Member 2) |
| `datasets/` | Input text (generated, not committed) |
| `benchmarks/` | Automated 1/2/4-worker benchmark, analysis and tests |
| `results/` | Committed benchmark evidence: raw logs, summaries, graphs and sample output (see `results/README.md`) |

## Installation

For the four-VM assignment deployment (one dedicated master and three workers),
use the [GCP deployment and benchmarking guide](GCP-FOUR-VM-SETUP.md).
The installation and benchmark commands below are for local single-host testing.

1. Install [Git](https://git-scm.com/downloads/) and check `git --version`.
2. Install [Docker Desktop](https://www.docker.com/products/docker-desktop/)
   (Windows: Linux containers, WSL 2 backend). Check with `docker info`.
   In Docker Desktop > Settings > Resources, give Docker **at least 8 GB memory**
   for the 4-worker test.
3. Install [Python 3](https://www.python.org/downloads/) on your computer
   (used to make the datasets and check results).
4. Clone the repo and build the image (first build downloads Hadoop, ~10 min):

```powershell
git clone https://github.com/fudarren/CST435-Assignment-2.git
cd CST435-Assignment-2
docker compose build
```

## 1. Make the datasets (once)

```powershell
python wordcount\prepare_dataset.py --out datasets      # no internet: add --source synthetic
python wordcount\validate.py local datasets\small       # expect: RESULT: PASS
```

Downloads 20 public-domain books from Project Gutenberg (~13.9 MB of text after
removing the licence header/footer), then repeats them to build
`datasets\small` (10 MB), `medium` (100 MB) and `large` (500 MB), 8 files each.

## 2. Start the cluster

```powershell
docker compose up -d --scale worker=1
docker compose ps
```

Wait about 30 seconds, then check the workers joined:

```powershell
docker compose exec master yarn node -list          # "Total Nodes:1"
docker compose exec master hdfs dfsadmin -report    # "Live datanodes (1)"
```

## 3. Run WordCount

```powershell
docker compose exec master bash /opt/wordcount/run_wordcount.sh small
```

The script waits until the workers have joined, uploads the dataset to HDFS
(first time only), runs the job, prints the time and the top 10 words, saves
the output in `results\small\`, and (for manual runs) adds a line to
`results\timings.csv`.
An optional 2nd argument sets the number of reducers (default 2), e.g.
`run_wordcount.sh small 1`.

Check the answer is correct:

```powershell
python wordcount\validate.py hadoop results\small --input datasets\small   # expect: PASS
```

## 4. Compare 1, 2 and 4 workers (Member 3)

After preparing the datasets, run the automated strong-scaling benchmark from
the repository root:

```powershell
python benchmarks\benchmark.py --dataset-path datasets\medium --workers 1 2 4 --warmups 1 --repetitions 5
```

The harness recreates the cluster for each worker count, verifies YARN and HDFS
readiness, performs one warm-up and five measured runs, and validates every
output. It saves append-only raw JSONL in `results\raw\`; failed or unvalidated
runs are retained but excluded from the calculations. Cluster startup, initial
input upload, result download, and validation are outside the Hadoop job timer.
the benchmark cleans up only the Compose cluster it started and refuses to run
if this project already has containers (including stopped containers).

Generate the processed table and figures using the experiment ID printed by
the benchmark:

```powershell
python benchmarks\analyze.py --input results\raw\<experiment-id>.jsonl --dataset medium
```

The processed table is written under `results\processed\` and the three
publication figures under `results\graphs\`. Containers share one computer's
CPU and memory, so this measures single-host worker-container scaling, not
multiple physical computers. See [benchmarks/README.md](benchmarks/README.md)
for setup, D: drive install guidance, timing details, and troubleshooting.

## Results

Previously documented baseline with 1 worker and 2 reducers (warm runs):

| Dataset | Total words | Distinct words | Hadoop, 1 worker | Plain Python, 1 process |
|---|---|---|---|---|
| small (10 MB) | 1,864,786 | 35,165 | 58.56 s | 1.94 s |
| medium (100 MB) | 18,540,984 | 51,030 | 90.57 s | 16.95 s |
| large (500 MB) | 92,736,236 | 51,030 | 189.19 s | 83.31 s |

These values were recorded in earlier project documentation, but their raw
timing log and datasets are not present in this checkout, so they cannot be
independently checked or used in the new analysis. Run the benchmark in
`benchmarks\README.md` to produce auditable 1-, 2-, and 4-worker results.

The completed synthetic 100 MiB experiment, original logs, summary tables,
and figures are retained under [results/](results/README.md). See
[the performance analysis](docs/performance-analysis.md) for the final
comparison and experimental limitations.

## Stop and resume

```powershell
docker compose stop      # pause, keeps HDFS data
docker compose start
docker compose down      # remove containers and HDFS data
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Build fails downloading Hadoop (404) | `docker compose build --build-arg BASE_URL=https://archive.apache.org/dist/hadoop/common` |
| `CERTIFICATE_VERIFY_FAILED` when making datasets | `pip install pip-system-certs`, then run `prepare_dataset.py` again |
| `yarn node -list` shows fewer nodes than expected | Wait 30 s more; `docker compose logs worker` |
| `python3\r: not found` or `bad interpreter` | Files have Windows line endings. `.gitattributes` prevents this for new clones. Fix: `git add --renormalize .` then commit, and clone again |
| Job stuck at `map 0%` | Not enough memory for Docker; raise it in Docker Desktop settings or use fewer workers |
| `subprocess failed with code 127` | Python missing in the image; rebuild with `docker compose build --no-cache` |

## Team

| Member | Main responsibility |
| --- | --- |
| 1 | Docker, Hadoop configuration, and local cluster infrastructure |
| 2 | Python mapper/reducer and input datasets |
| 3 | Benchmarks, runtime comparisons, and graphs |
| 4 | Integration, documentation, and report |

## References

- [Apache Hadoop 3.5.0](https://hadoop.apache.org/docs/r3.5.0/) and [Hadoop Streaming](https://hadoop.apache.org/docs/r3.5.0/hadoop-streaming/HadoopStreaming.html)
- [Apache Hadoop Docker example](https://github.com/apache/hadoop/tree/docker-hadoop-3.5.0)
- [Docker Compose](https://docs.docker.com/reference/cli/docker/compose/)
- [Project Gutenberg](https://www.gutenberg.org/) (public-domain books used as input)

Infrastructure files are adapted from the Apache Software Foundation's Hadoop
Docker example. Retain the applicable Apache License 2.0 headers and notices in copied files.

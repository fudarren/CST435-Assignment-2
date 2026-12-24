# Hadoop WordCount performance benchmark

For the four-VM GCP cluster (one master, three workers), follow the
[GCP guide](../GCP-FOUR-VM-SETUP.md). The instructions below are for local
single-host testing.

This benchmark measures **strong scaling**: the input dataset, WordCount code,
two reducers, container image, and host remain fixed while the number of Hadoop
worker containers changes to 1, 2, and 4. Each worker container runs on the
same physical Windows host through Docker Desktop; this is not a multi-machine
cloud experiment.

## Requirements

- Python 3.11 or newer (the current harness uses standard-library features from
  Python 3.11).
- Docker Desktop with its WSL 2 backend and Linux containers.
- The project Hadoop image, built by Docker Compose.
- A prepared input directory below `datasets\`, containing one or more files.
- Matplotlib for graph generation: `python -m pip install -r benchmarks\requirements.txt`.

The test host uses Python 3.11.3, Git 2.39.0, a 4-core/8-thread Intel
i5-10300H, and 23.8 GiB visible RAM. Docker Desktop 4.102.0 ran through WSL 2;
Docker reported eight logical processors and 11.58 GiB of memory. Host Java
is not used. Raw measurements, processed tables, output validation evidence,
and graphs are retained in Git under [results/](../results/README.md).
Generated input datasets remain ignored and can be reproduced with the command below.

## Prepare inputs and run the complete experiment

Run these commands from the repository root in PowerShell. Dataset generation
is a separate step, so the exact chosen source and byte sizes can be recorded:

```powershell
python wordcount\prepare_dataset.py --source synthetic --sizes 100MB --names medium --parts 8 --out datasets
python benchmarks\benchmark.py --dataset-path datasets\medium --workers 1 2 4 --warmups 1 --repetitions 5 --experiment-id medium-strong-scaling-new
python benchmarks\analyze.py --input results\raw\medium-strong-scaling-new.jsonl --dataset medium
```

The default workload is the prepared 100 MB `medium` dataset; choose
`datasets\small` or `datasets\large` with `--dataset-path` for optional runs.
The benchmark requires the dataset to be under `datasets\` because that path is
the one mounted into the master container. Dataset sizes and files are recorded
in every raw event.
Choose a new experiment ID for each repetition of the full workflow. To
regenerate the figures for the completed comparison without rerunning jobs:

```powershell
python benchmarks\analyze.py --input results\raw\medium-strong-scaling-baseline.jsonl results\raw\medium-strong-scaling-resume.jsonl --dataset medium
```

`benchmark.py` builds the image once and recreates the cluster for each worker count, waits
until the requested number of YARN nodes and HDFS DataNodes are live, performs
one warm-up and five measured runs by default, validates each result against
the input using `validate.py`, and then removes the Compose containers it
started. It does not remove source data or `results\`. To protect existing
container-local HDFS data, it refuses to start if any containers from this
Compose project already exist, including stopped containers; inspect and remove
those deliberately before running. If a run fails, that failure is appended
to the raw log and that worker configuration stops rather than recording later
runs as if they were valid.

To keep installation downloads and package caches on `D:`, configure those
locations before installing Docker Desktop or Python packages:

```powershell
$env:TEMP = 'D:\Temp'
$env:TMP = 'D:\Temp'
New-Item -ItemType Directory -Force D:\Temp, D:\pip-cache | Out-Null
python -m pip install --cache-dir D:\pip-cache -r benchmarks\requirements.txt
```

If WSL 2 is not already enabled, it requires Windows administrator access and a
restart. In an elevated PowerShell, enable the required Windows features:

```powershell
dism.exe /online /enable-feature /featurename:Microsoft-Windows-Subsystem-Linux /all /norestart
dism.exe /online /enable-feature /featurename:VirtualMachinePlatform /all /norestart
```

Restart Windows manually, then run `wsl --set-default-version 2` and
`wsl --update`. Download the official Docker Desktop installer to
`D:\Downloads` and install it with the WSL 2 backend. In Docker Desktop settings,
enable the WSL 2 based engine and set its disk image/storage location to a
directory on `D:\` before building the Hadoop image; moving only the installer
download does not relocate Docker's image data. After WSL 2 and Docker Desktop
are operational, verify:

```powershell
wsl --status
docker info
docker compose version
```

If an existing VS Code session cannot find Docker after a per-user installation,
open a fresh terminal or prepend its installed CLI directory in that session:

```powershell
$env:Path = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin;$env:Path"
```

The project README also lists Docker Desktop's 8 GB minimum recommendation for
the four-worker experiment. Containers share the same host's four physical CPU
cores and 24 GiB host memory; Hadoop's YARN configuration advertises 1,536 MiB
and 2 vcores per worker, with 512 MiB map/reduce task containers. These YARN
resources are scheduling allocations, not Docker CPU/memory limits.

## Timing and raw data

The timer is `time.perf_counter()` in `wordcount\measure_command.py`, around
the Hadoop child process from immediately before `hadoop jar` starts until it
returns. This uses one monotonic clock in one process, includes job submission,
scheduling, mapping, shuffle/sort, reduction, and Hadoop job completion, but
excludes cluster startup, first HDFS upload, result download, and correctness
validation. The first run uploads data and is discarded as a warm-up;
subsequent measured runs reuse the same HDFS input. All worker counts use the
same input and reducer count.

The append-only JSONL file under `results\raw\` records each experiment,
configuration, warm-up, measured/failed run, readiness result, exact duration,
validation output, dataset hashes, image ID, Git commit, host details, and
YARN memory and vcore allocations. Failed or unvalidated runs are retained
but excluded from summary statistics. When combining logs, the analyzer
checks that the dataset hashes, image ID, revision, reducers, and Docker
resources match. To continue a series without rebuilding, pass `--no-build`
and verify the recorded image ID has not changed.

## Analysis and output locations

```powershell
python benchmarks\analyze.py --input results\raw\<experiment-id>.jsonl --dataset medium
```

The analyzer writes:

- `results\processed\summary_medium.csv` and `summary_medium.md`: valid-run
  counts, failed/invalid counts, mean, median, sample standard deviation,
  minimum, maximum, speedup, efficiency, and time reduction.
- `results\graphs\medium_execution_time.png` / `.svg`,
  `medium_speedup.png` / `.svg`, and `medium_efficiency.png` / `.svg`.

PNG graphs are exported at 300 DPI. If there are no validated measured runs,
the analyzer writes empty-result tables and does not create misleading graphs.
The speedup is `mean(1 worker) / mean(p workers)`; efficiency is speedup divided
by `p`; time reduction compares the `p`-worker mean with the 1-worker mean.
Sample standard deviation is left undefined for fewer than two valid runs.

Run the focused analyzer tests with:

```powershell
python -m unittest discover -s benchmarks -p "test_*.py"
```

## Limitations and troubleshooting

- This measures multiple containers on one laptop, not independent computers.
- There are eight input files/map tasks and two reducer tasks. Reducer
  parallelism is fixed at two to avoid changing two experiment variables at
  once; this may limit gains at four workers.
- Start-up is excluded; job scheduling and task/container overhead within each
  Hadoop job are included.
- Do not run background CPU- or disk-heavy work during measurements. Keep the
  same Docker Desktop resource allocation and power mode for the full series.
- `Docker CLI not found`: install Docker Desktop and configure its WSL 2
  backend. Do not install Hadoop/Spark/MPI separately; Hadoop is in the image.
- `Workers not ready`: wait for Docker Desktop to finish starting, inspect
  `docker compose logs master worker`, and retry with a larger
  `--readiness-timeout`.
- `output did not pass validate.py`: treat the run as failed and inspect its
  raw JSONL error/validation output; do not include it in calculations.
- A failed run leaves a raw failure event. After investigating, rerun with a
  new `--experiment-id` to preserve the original evidence.

The documented one-worker times in the project README have no checked-in raw
timing file and are not used by this pipeline. For the local smoke test, run
`python wordcount\validate.py local wordcount\sample.txt`.

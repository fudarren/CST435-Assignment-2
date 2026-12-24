#!/usr/bin/env python3
"""Run repeatable strong-scaling benchmarks against local Compose or GCP Hadoop."""

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
import uuid
from functools import partial
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
DATASETS = ROOT / "datasets"
RESULTS = ROOT / "results"
RUN_TIME_RE = re.compile(r"BENCHMARK_SECONDS=([0-9]+(?:\.[0-9]+)?)")


def utc_now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def run_command(command, timeout, *, check=True, env=None):
    try:
        result = subprocess.run(
            command,
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"Command timed out after {timeout}s: {' '.join(command)}") from exc
    if check and result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(
            f"Command failed ({result.returncode}): {' '.join(command)}\n{detail[-4000:]}"
        )
    return result


def compose(*args, timeout, check=True, gcp=False):
    options = ["-f", "compose-master.gcp.yaml"] if gcp else []
    return run_command(["docker", "compose", *options, *args], timeout, check=check)


def find_dataset(path):
    dataset = path.expanduser()
    if not dataset.is_absolute():
        dataset = ROOT / dataset
    dataset = dataset.resolve()
    try:
        dataset.relative_to(DATASETS.resolve())
    except ValueError as exc:
        raise ValueError(
            f"Dataset must be inside {DATASETS}; that directory is mounted into the master container."
        ) from exc
    if not dataset.is_dir():
        raise ValueError(f"Dataset directory does not exist: {dataset}")
    files = sorted(
        file for file in dataset.iterdir()
        if file.is_file() and not file.name.startswith((".", "_"))
    )
    if not files:
        raise ValueError(f"Dataset directory contains no input files: {dataset}")
    return dataset, files


def git_commit():
    result = run_command(
        ["git", "rev-parse", "HEAD"], timeout=15, check=False
    )
    return result.stdout.strip() if result.returncode == 0 else None


def gcp_configuration():
    return dict(
        line.split("=", 1)
        for line in (ROOT / "config.gcp").read_text(encoding="utf-8").splitlines()
        if line and not line.startswith("#")
    )


def worker_resources(gcp=False):
    import xml.etree.ElementTree as ET

    def values(filename):
        if gcp:
            prefix = f"{filename.upper()}_"
            return dict(
                (key.removeprefix(prefix), value)
                for key, value in gcp_configuration().items()
                if key.startswith(prefix)
            )
        root = ET.parse(ROOT / "conf" / filename).getroot()
        return {
            entry.findtext("name"): entry.findtext("value")
            for entry in root.findall("property")
        }

    yarn = values("yarn-site.xml")
    mapred = values("mapred-site.xml")
    return {
        "yarn_memory_mb_per_worker": int(yarn["yarn.nodemanager.resource.memory-mb"]),
        "yarn_vcores_per_worker": int(yarn["yarn.nodemanager.resource.cpu-vcores"]),
        "map_memory_mb_per_task": int(mapred["mapreduce.map.memory.mb"]),
        "reduce_memory_mb_per_task": int(mapred["mapreduce.reduce.memory.mb"]),
    }


def parse_worker_readiness(deadline, gcp=False):
    def probe(*args):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RuntimeError("Readiness deadline reached")
        return compose(
            "exec", "-T", "namenode" if gcp else "master", *args,
            timeout=min(30, remaining), check=False, gcp=gcp,
        )

    nodes = probe("yarn", "node", "-list", "-states", "RUNNING")
    hdfs = probe("hdfs", "dfsadmin", "-report", "-live")
    if nodes.returncode or hdfs.returncode:
        return None, None, (nodes.stderr or hdfs.stderr or "Readiness command failed").strip()
    node_match = re.search(r"Total Nodes:\s*(\d+)", nodes.stdout)
    datanode_match = re.search(r"Live datanodes\s*\((\d+)\)", hdfs.stdout)
    if not node_match or not datanode_match:
        return None, None, f"Could not parse worker readiness:\n{nodes.stdout}\n{hdfs.stdout}"
    if gcp:
        master = urlsplit(gcp_configuration()["CORE-SITE.XML_fs.defaultFS"]).hostname
        live_hosts = re.findall(r"^Name:\s+([^:\s]+):\d+", hdfs.stdout, re.MULTILINE)
        if len(live_hosts) != int(datanode_match.group(1)):
            return None, None, f"Could not identify all live DataNodes:\n{hdfs.stdout}"
        if master not in live_hosts:
            return None, None, f"Expected the master DataNode {master} to remain online."
    return int(node_match.group(1)), int(datanode_match.group(1)), None


def wait_for_workers(expected, timeout_seconds, gcp=False):
    deadline = time.monotonic() + timeout_seconds
    last_status = "No readiness response yet"
    while time.monotonic() < deadline:
        try:
            node_count, datanode_count, error = parse_worker_readiness(deadline, gcp)
        except RuntimeError as exc:
            node_count, datanode_count, error = None, None, str(exc)
        if error:
            last_status = error
        elif node_count == expected and datanode_count == (3 if gcp else expected):
            return node_count, datanode_count
        else:
            last_status = (
                f"YARN nodes={node_count}, HDFS datanodes={datanode_count}; expected {expected}"
            )
        time.sleep(max(0, min(5, deadline - time.monotonic())))
    raise RuntimeError(f"Workers not ready after {timeout_seconds}s: {last_status}")


def write_event(output_file, event):
    with output_file.open("a", encoding="utf-8", newline="\n") as result_file:
        result_file.write(json.dumps(event, sort_keys=True) + "\n")


def display_path(path):
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def sha256_file(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def base_event(args, dataset, files, commit, docker_memory_bytes, resources, workers):
    event = {
        "timestamp_utc": utc_now(),
        "experiment_id": args.experiment_id,
        "git_commit": commit,
        "dataset": dataset.name,
        "dataset_path": str(dataset.relative_to(ROOT)),
        "dataset_bytes": sum(file.stat().st_size for file in files),
        "dataset_file_count": len(files),
        "dataset_files": [file.name for file in files],
        "workers": workers,
        "reducers": args.reducers,
        "host_platform": platform.platform(),
        "host_logical_processors": os.cpu_count(),
        "docker_memory_bytes": docker_memory_bytes,
        **resources,
    }
    if not args.gcp:
        event.update(expected_worker_containers=workers, expected_total_containers=workers + 1)
    return event


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-path", type=Path, default=Path("datasets/medium"))
    parser.add_argument("--workers", type=int, nargs="+", help="Local default: 1 2 4")
    parser.add_argument("--gcp", action="store_true", help="Use the already running GCP cluster")
    parser.add_argument("--repetitions", type=int, default=5)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--reducers", type=int, default=2)
    parser.add_argument("--readiness-timeout", type=int, default=180)
    parser.add_argument("--timeout-seconds", type=int, default=1800)
    parser.add_argument("--output-dir", type=Path, default=Path("results/raw"))
    parser.add_argument("--experiment-id", default=None)
    parser.add_argument("--no-build", action="store_true", help="Reuse the existing cst435-hadoop image")
    args = parser.parse_args()

    if args.gcp and (not args.workers or len(args.workers) != 1
                     or args.workers[0] not in (1, 2, 3)):
        parser.error("--gcp requires exactly one worker count (1, 2 or 3); scale on the VMs first")
    args.workers = args.workers or [1, 2, 4]
    if args.repetitions < 1 or args.warmups < 0:
        parser.error("--repetitions must be at least 1 and --warmups cannot be negative")
    if args.reducers < 1 or any(worker < 1 for worker in args.workers):
        parser.error("Worker and reducer counts must be positive integers")
    if len(set(args.workers)) != len(args.workers):
        parser.error("--workers cannot contain duplicates")
    if args.readiness_timeout < 1 or args.timeout_seconds < 1:
        parser.error("Timeouts must be positive")
    if args.experiment_id and not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.experiment_id):
        parser.error("--experiment-id may contain only letters, numbers, dots, underscores, and hyphens")
    if shutil.which("docker") is None:
        parser.error("Docker CLI not found. Configure Docker Engine on GCP or Docker Desktop locally.")

    dataset, files = find_dataset(args.dataset_path)
    args.experiment_id = args.experiment_id or dt.datetime.now(dt.timezone.utc).strftime(
        "wordcount-%Y%m%dT%H%M%SZ"
    )
    output_dir = args.output_dir if args.output_dir.is_absolute() else ROOT / args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{args.experiment_id}.jsonl"
    if output_file.exists():
        parser.error(f"Output file already exists; choose a different --experiment-id: {output_file}")

    version = run_command(["docker", "compose", "version"], args.timeout_seconds)
    engine_cpus, memory_bytes = map(int, run_command(
        ["docker", "info", "--format", "{{.NCPU}} {{.MemTotal}}"], args.timeout_seconds
    ).stdout.split())
    cluster = partial(compose, gcp=args.gcp)
    wordcount_service = "namenode" if args.gcp else "master"
    job_env = ["-e", "CST435_BENCHMARK=1"]
    job_results = RESULTS
    hdfs_root = None
    if args.gcp:
        job_results = RESULTS / "gcp" / args.experiment_id
        if job_results.exists():
            parser.error(f"Output directory already exists; choose a different --experiment-id: {job_results}")
        hdfs_root = f"/cst435/benchmarks/{args.experiment_id}-{uuid.uuid4().hex}"
        job_env += ["-e", f"CST435_HDFS_ROOT={hdfs_root}",
                    "-e", f"CST435_RESULTS_DIR=/opt/results/gcp/{args.experiment_id}"]
    elif cluster("ps", "--all", "-q", timeout=args.timeout_seconds).stdout.strip():
        parser.error(
            "This Compose project already has containers (possibly stopped). "
            "Inspect and remove them deliberately before benchmarking; recreating "
            "the cluster discards its container-local HDFS data."
        )

    commit = git_commit()
    resources = worker_resources(args.gcp)
    common = base_event(args, dataset, files, commit, memory_bytes, resources, 0)
    write_event(output_file, {
        **common,
        "event": "experiment",
        "status": "started",
        "docker_compose_version": version.stdout.strip(),
        "docker_logical_processors": engine_cpus,
        "dataset_sha256": {file.name: sha256_file(file) for file in files},
        "deployment": "gcp" if args.gcp else "local",
        "gcp_config_sha256": sha256_file(ROOT / "config.gcp") if args.gcp else None,
        "hdfs_benchmark_root": hdfs_root,
        "worktree_dirty": bool(run_command(["git", "status", "--porcelain"], 15).stdout.strip()),
        "warmups_per_configuration": args.warmups,
        "measured_repetitions_per_configuration": args.repetitions,
        "timing_boundary": (
            "Monotonic wall time around hadoop jar submission through job completion; "
            "excludes Compose startup, HDFS input upload, output download, and validation."
        ),
    })

    cluster_started = False
    overall_failed = False
    try:
        try:
            if args.gcp:
                container = cluster("ps", "-q", wordcount_service, timeout=args.timeout_seconds).stdout.strip()
                if not container:
                    raise RuntimeError("The GCP NameNode is not running. Start the master Compose services first.")
                image_command = ["docker", "inspect", "--format", "{{.Image}}", container]
            else:
                if not args.no_build:
                    cluster("build", timeout=args.timeout_seconds)
                image_command = ["docker", "image", "inspect", "cst435-hadoop:latest", "--format", "{{.Id}}"]
            image = run_command(
                image_command, args.timeout_seconds,
            ).stdout.strip()
            write_event(output_file, {**common, "event": "image", "status": "ready", "image_id": image})
        except (RuntimeError, OSError) as exc:
            write_event(output_file, {**common, "event": "image", "status": "failed", "error": str(exc)})
            print(exc, file=sys.stderr)
            return 1
        for workers in args.workers:
            setup = base_event(args, dataset, files, commit, memory_bytes, resources, workers)
            setup_started = time.monotonic()
            try:
                if not args.gcp:
                    cluster_started = True
                    cluster(
                        "up", "-d", "--no-build", "--force-recreate",
                        "--scale", f"worker={workers}",
                        timeout=args.timeout_seconds,
                    )
                yarn_nodes, hdfs_datanodes = wait_for_workers(
                    workers, args.readiness_timeout, args.gcp
                )
                write_event(output_file, {
                    **setup,
                    "event": "configuration",
                    "status": "ready",
                    "startup_seconds": round(time.monotonic() - setup_started, 6),
                    "yarn_nodes_ready": yarn_nodes,
                    "hdfs_datanodes_ready": hdfs_datanodes,
                })
            except (RuntimeError, OSError) as exc:
                overall_failed = True
                print(exc, file=sys.stderr)
                write_event(output_file, {
                    **setup,
                    "event": "configuration",
                    "status": "failed",
                    "startup_seconds": round(time.monotonic() - setup_started, 6),
                    "error": str(exc),
                })
                break

            run_group_failed = False
            for run_type, count in (("warmup", args.warmups), ("measured", args.repetitions)):
                for run_number in range(1, count + 1):
                    event = {
                        **base_event(args, dataset, files, commit, memory_bytes, resources, workers),
                        "event": "run",
                        "run_type": run_type,
                        "run_number": run_number,
                        "status": "failed",
                        "output_validated": False,
                    }
                    try:
                        result = cluster(
                            "exec", "-T", *job_env,
                            "-e", f"CST435_EXPECTED_WORKERS={workers}",
                            wordcount_service, "bash", "/opt/wordcount/run_wordcount.sh",
                            dataset.name, str(args.reducers),
                            timeout=args.timeout_seconds,
                            check=False,
                        )
                        if result.returncode:
                            raise RuntimeError(
                                f"WordCount exited {result.returncode}: "
                                f"{(result.stderr or result.stdout).strip()[-4000:]}"
                            )
                        seconds_match = RUN_TIME_RE.search(result.stdout)
                        if not seconds_match:
                            raise RuntimeError(
                                "WordCount completed without its BENCHMARK_SECONDS timing marker."
                            )
                        elapsed = float(seconds_match.group(1))
                        if not (elapsed > 0):
                            raise RuntimeError(f"Invalid measured duration: {elapsed}")
                        validation = run_command(
                            [
                                sys.executable,
                                str(ROOT / "wordcount" / "validate.py"),
                                "hadoop",
                                str(job_results / dataset.name),
                                "--input",
                                str(dataset),
                            ],
                            args.timeout_seconds,
                            check=False,
                        )
                        event["seconds"] = elapsed
                        event["output_validated"] = validation.returncode == 0
                        event["validation_output"] = (
                            validation.stdout.strip()[-4000:]
                            if validation.returncode == 0
                            else (validation.stdout + "\n" + validation.stderr).strip()[-4000:]
                        )
                        if validation.returncode:
                            raise RuntimeError("Hadoop output did not pass validate.py.")
                        event["status"] = "success"
                    except (RuntimeError, OSError) as exc:
                        print(exc, file=sys.stderr)
                        event["error"] = str(exc)
                        event["status"] = "failed"
                        overall_failed = True
                        run_group_failed = True
                    except KeyboardInterrupt:
                        event["error"] = "Interrupted by user"
                        event["status"] = "failed"
                        write_event(output_file, event)
                        raise
                    write_event(output_file, event)
                    print(
                        f"{workers} worker(s), {run_type} {run_number}/{count}: "
                        f"{event['status']}"
                        + (f" ({event['seconds']:.6f}s)" if "seconds" in event else ""),
                        flush=True,
                    )
                    if run_group_failed:
                        break
                if run_group_failed:
                    break
            if run_group_failed:
                write_event(output_file, {
                    **base_event(args, dataset, files, commit, memory_bytes, resources, workers),
                    "event": "configuration",
                    "status": "stopped_after_run_failure",
                })
            if workers != args.workers[-1]:
                try:
                    cluster("down", timeout=args.timeout_seconds)
                    cluster_started = False
                except (RuntimeError, OSError) as exc:
                    overall_failed = True
                    write_event(output_file, {**setup, "event": "cleanup", "status": "failed", "error": str(exc)})
                    break
    finally:
        if cluster_started:
            try:
                cleanup = cluster(
                    "down", "--remove-orphans",
                    timeout=args.timeout_seconds,
                    check=False,
                )
                cleanup_error = (
                    ((cleanup.stderr or cleanup.stdout).strip()[-4000:] or f"Exit {cleanup.returncode}")
                    if cleanup.returncode else None
                )
            except (RuntimeError, OSError) as exc:
                cleanup_error = str(exc)
            if cleanup_error:
                overall_failed = True
                write_event(output_file, {
                    **common,
                    "event": "cleanup",
                    "status": "failed",
                    "error": cleanup_error,
                })
            else:
                write_event(output_file, {
                    **common,
                    "event": "cleanup",
                    "status": "success",
                })

    write_event(output_file, {
        **common,
        "event": "experiment",
        "status": "failed" if overall_failed else "completed",
        "raw_results": display_path(output_file),
    })
    print(f"Raw experiment log: {display_path(output_file)}")
    if hdfs_root:
        print(f"GCP benchmark HDFS namespace: {hdfs_root}")
    return 1 if overall_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Summarize benchmark JSONL results and regenerate performance graphs."""

import argparse
import csv
import json
import math
import statistics
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKER_COUNTS = (1, 2, 4)
SUMMARY_FIELDS = (
    "workers",
    "valid_runs",
    "failed_or_invalid_runs",
    "mean_time_s",
    "median_time_s",
    "std_dev_sample_s",
    "min_time_s",
    "max_time_s",
    "speedup",
    "efficiency_percent",
    "time_reduction_percent",
)


def read_events(files):
    events = []
    for path in files:
        with path.open(encoding="utf-8") as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                try:
                    events.append(json.loads(line))
                except json.JSONDecodeError as exc:
                    raise ValueError(f"{path}:{line_number}: invalid JSON: {exc}") from exc
    return events


def verify_comparable_logs(files, dataset):
    signatures = set()
    for path in files:
        events = read_events([path])
        runs = [event for event in events if event.get("event") == "run" and event.get("dataset") == dataset]
        if not runs:
            continue
        start = next((event for event in events if event.get("event") == "experiment"
                      and event.get("status") == "started"), {})
        image = next((event for event in events if event.get("event") == "image"
                      and event.get("status") == "ready"), {})
        signature = (
            json.dumps(start.get("dataset_sha256"), sort_keys=True),
            image.get("image_id"),
            start.get("git_commit"),
            start.get("reducers"),
            start.get("docker_logical_processors"),
            start.get("docker_memory_bytes"),
            start.get("deployment", "local"),
            start.get("gcp_config_sha256"),
        )
        if not start.get("dataset_sha256") or not image.get("image_id"):
            raise ValueError(f"{path}: cannot verify dataset or image identity across logs.")
        signatures.add(signature)
    if len(signatures) > 1:
        raise ValueError("Logs differ in dataset, image, source revision, reducer count, Docker resources or deployment.")


def summarize(events, dataset, worker_counts=WORKER_COUNTS):
    selected = [
        event for event in events
        if event.get("event") == "run"
        and event.get("run_type") == "measured"
        and event.get("dataset") == dataset
    ]
    valid = {worker: [] for worker in worker_counts}
    invalid = {worker: 0 for worker in worker_counts}
    for event in selected:
        worker = event.get("workers")
        if worker not in valid:
            continue
        seconds = event.get("seconds")
        if (
            event.get("status") == "success"
            and event.get("output_validated") is True
            and isinstance(seconds, (int, float))
            and math.isfinite(seconds)
            and seconds > 0
        ):
            valid[worker].append(float(seconds))
        else:
            invalid[worker] += 1

    baseline = statistics.mean(valid[1]) if valid.get(1) else None
    rows = []
    for worker in worker_counts:
        samples = valid[worker]
        mean = statistics.mean(samples) if samples else None
        median = statistics.median(samples) if samples else None
        deviation = statistics.stdev(samples) if len(samples) >= 2 else None
        speedup = baseline / mean if baseline is not None and mean else None
        efficiency = speedup / worker * 100 if speedup is not None else None
        reduction = (baseline - mean) / baseline * 100 if baseline and mean is not None else None
        rows.append({
            "workers": worker,
            "valid_runs": len(samples),
            "failed_or_invalid_runs": invalid[worker],
            "mean_time_s": mean,
            "median_time_s": median,
            "std_dev_sample_s": deviation,
            "min_time_s": min(samples) if samples else None,
            "max_time_s": max(samples) if samples else None,
            "speedup": speedup,
            "efficiency_percent": efficiency,
            "time_reduction_percent": reduction,
        })
    return rows


def write_csv(rows, path):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({
                key: "" if value is None else (
                    value if key in ("workers", "valid_runs", "failed_or_invalid_runs")
                    else f"{value:.6f}"
                )
                for key, value in row.items()
            })


def write_markdown(rows, path, dataset):
    columns = (
        ("Workers", "workers"),
        ("Valid runs", "valid_runs"),
        ("Failed/invalid", "failed_or_invalid_runs"),
        ("Mean (s)", "mean_time_s"),
        ("Median (s)", "median_time_s"),
        ("Sample SD (s)", "std_dev_sample_s"),
        ("Min (s)", "min_time_s"),
        ("Max (s)", "max_time_s"),
        ("Speedup", "speedup"),
        ("Efficiency (%)", "efficiency_percent"),
        ("Time reduction (%)", "time_reduction_percent"),
    )
    with path.open("w", encoding="utf-8", newline="\n") as output:
        output.write(f"# WordCount performance summary: {dataset}\n\n")
        output.write("| " + " | ".join(name for name, _ in columns) + " |\n")
        output.write("|" + "|".join("---" for _ in columns) + "|\n")
        for row in rows:
            cells = [
                "" if row[key] is None else (
                    str(row[key]) if key in ("workers", "valid_runs", "failed_or_invalid_runs")
                    else f"{row[key]:.4f}"
                )
                for _, key in columns
            ]
            output.write("| " + " | ".join(cells) + " |\n")
        output.write(
            "\nOnly successful measured runs whose Hadoop output passed validation are included. "
            "Standard deviation is the sample standard deviation and is blank when fewer than "
            "two valid measurements exist. Missing or invalid observations remain in the raw log "
            "and are excluded from these statistics.\n"
        )


def plot_results(rows, output_dir, dataset):
    available = [row for row in rows if row["mean_time_s"] is not None]
    if not available:
        print("No validated measured runs: summary tables written; charts were not generated.")
        return False
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError as exc:
        raise RuntimeError("Install benchmark dependencies with: python -m pip install -r benchmarks/requirements.txt") from exc

    output_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "font.size": 10,
        "axes.grid": True,
        "grid.alpha": 0.25,
    })
    workers = [row["workers"] for row in available]

    fig, axis = plt.subplots(figsize=(6.4, 4.2), constrained_layout=True)
    means = [row["mean_time_s"] for row in available]
    deviations = [row["std_dev_sample_s"] or 0 for row in available]
    axis.errorbar(workers, means, yerr=deviations, marker="o", capsize=4, linewidth=1.8)
    axis.set(title=f"WordCount execution time — {dataset}", xlabel="Workers", ylabel="Mean wall time (s)")
    axis.set_xticks(workers)
    save_figure(fig, output_dir, f"{dataset}_execution_time")

    fig, axis = plt.subplots(figsize=(6.4, 4.2), constrained_layout=True)
    speedups = [row["speedup"] for row in available]
    axis.plot(workers, speedups, marker="o", label="Measured speedup", linewidth=1.8)
    axis.plot(workers, workers, linestyle="--", label="Ideal linear speedup", linewidth=1.5)
    axis.set(title=f"WordCount speedup — {dataset}", xlabel="Workers", ylabel="Speedup")
    axis.set_xticks(workers)
    axis.legend()
    save_figure(fig, output_dir, f"{dataset}_speedup")

    fig, axis = plt.subplots(figsize=(6.4, 4.2), constrained_layout=True)
    efficiencies = [row["efficiency_percent"] for row in available]
    axis.plot(workers, efficiencies, marker="o", label="Measured efficiency", linewidth=1.8)
    axis.axhline(100, linestyle="--", color="gray", label="100% efficiency")
    axis.set(title=f"WordCount parallel efficiency — {dataset}", xlabel="Workers", ylabel="Efficiency (%)")
    axis.set_xticks(workers)
    axis.legend()
    save_figure(fig, output_dir, f"{dataset}_efficiency")
    return True


def save_figure(fig, output_dir, stem):
    for extension in ("png", "svg"):
        fig.savefig(output_dir / f"{stem}.{extension}", dpi=300, bbox_inches="tight")
    import matplotlib.pyplot as plt
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, nargs="+", required=True, help="One or more raw JSONL logs")
    parser.add_argument("--dataset", required=True, help="Dataset name to summarize")
    parser.add_argument("--workers", type=int, nargs="+", default=WORKER_COUNTS,
                        help="Worker counts to report (default: 1 2 4)")
    parser.add_argument("--output-dir", type=Path, default=Path("results/processed"))
    parser.add_argument("--graphs-dir", type=Path, default=Path("results/graphs"))
    args = parser.parse_args()

    if any(worker < 1 for worker in args.workers) or len(set(args.workers)) != len(args.workers):
        parser.error("--workers must contain distinct positive counts")
    files = [path if path.is_absolute() else ROOT / path for path in args.input]
    missing = [path for path in files if not path.is_file()]
    if missing:
        parser.error("Input JSONL file(s) not found: " + ", ".join(str(path) for path in missing))
    if len(set(files)) != len(files):
        parser.error("Do not provide the same raw results file more than once.")
    if len(files) > 1:
        try:
            verify_comparable_logs(files, args.dataset)
        except ValueError as exc:
            parser.error(str(exc))
    events = read_events(files)
    unexpected = {
        event["workers"] for event in events
        if event.get("event") == "run" and event.get("dataset") == args.dataset
        and event.get("workers") not in args.workers
    }
    if unexpected:
        parser.error(f"Logs contain worker counts not included in --workers: {unexpected}")
    output_dir = args.output_dir if args.output_dir.is_absolute() else ROOT / args.output_dir
    graphs_dir = args.graphs_dir if args.graphs_dir.is_absolute() else ROOT / args.graphs_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    rows = summarize(events, args.dataset, sorted(args.workers))
    csv_path = output_dir / f"summary_{args.dataset}.csv"
    markdown_path = output_dir / f"summary_{args.dataset}.md"
    write_csv(rows, csv_path)
    write_markdown(rows, markdown_path, args.dataset)
    generated = plot_results(rows, graphs_dir, args.dataset)
    print(f"Processed results: {csv_path.relative_to(ROOT) if csv_path.is_relative_to(ROOT) else csv_path}")
    print(f"Summary table: {markdown_path.relative_to(ROOT) if markdown_path.is_relative_to(ROOT) else markdown_path}")
    if generated:
        print(f"Graphs: {graphs_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

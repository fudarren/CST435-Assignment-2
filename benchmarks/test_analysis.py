import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import analyze


class SummarizeTests(unittest.TestCase):
    def test_reports_three_worker_speedup_against_one_worker_baseline(self):
        events = [
            {"event": "run", "run_type": "measured", "dataset": "medium", "workers": workers,
             "status": "success", "output_validated": True, "seconds": seconds}
            for workers, seconds in [(1, 120), (2, 80), (3, 50)]
        ]
        rows = analyze.summarize(events, "medium", (1, 2, 3))
        self.assertEqual([row["workers"] for row in rows], [1, 2, 3])
        self.assertAlmostEqual(rows[-1]["speedup"], 2.4)
        self.assertAlmostEqual(rows[-1]["efficiency_percent"], 80)

    def test_analysis_rejects_merging_logs_from_different_images(self):
        events = [
            {"event": "experiment", "status": "started", "dataset_sha256": {"part-0": "a"}},
            {"event": "image", "status": "ready", "image_id": "image-a"},
            {"event": "run", "dataset": "medium"},
        ]
        with tempfile.TemporaryDirectory() as temp_dir:
            paths = [Path(temp_dir) / name for name in ("first.jsonl", "second.jsonl")]
            for path, image in zip(paths, ("image-a", "image-b")):
                events[1]["image_id"] = image
                path.write_text("\n".join(map(json.dumps, events)), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Logs differ"):
                analyze.verify_comparable_logs(paths, "medium")

    def test_metrics_use_only_successful_validated_measured_runs(self):
        events = [
            {"event": "run", "run_type": "measured", "dataset": "medium", "workers": 1,
             "status": "success", "output_validated": True, "seconds": 10.0},
            {"event": "run", "run_type": "measured", "dataset": "medium", "workers": 1,
             "status": "success", "output_validated": True, "seconds": 14.0},
            {"event": "run", "run_type": "measured", "dataset": "medium", "workers": 1,
             "status": "failed", "output_validated": False, "seconds": 1.0},
            {"event": "run", "run_type": "warmup", "dataset": "medium", "workers": 1,
             "status": "success", "output_validated": True, "seconds": 1.0},
            {"event": "run", "run_type": "measured", "dataset": "medium", "workers": 2,
             "status": "success", "output_validated": True, "seconds": 6.0},
            {"event": "run", "run_type": "measured", "dataset": "other", "workers": 4,
             "status": "success", "output_validated": True, "seconds": 1.0},
        ]

        one, two, four = analyze.summarize(events, "medium")

        self.assertEqual(one["valid_runs"], 2)
        self.assertEqual(one["failed_or_invalid_runs"], 1)
        self.assertEqual(one["mean_time_s"], 12.0)
        self.assertEqual(one["median_time_s"], 12.0)
        self.assertAlmostEqual(one["std_dev_sample_s"], math.sqrt(8.0))
        self.assertEqual(one["speedup"], 1.0)
        self.assertEqual(one["efficiency_percent"], 100.0)
        self.assertEqual(one["time_reduction_percent"], 0.0)
        self.assertEqual(two["speedup"], 2.0)
        self.assertEqual(two["efficiency_percent"], 100.0)
        self.assertEqual(two["time_reduction_percent"], 50.0)
        self.assertIsNone(four["mean_time_s"])
        self.assertIsNone(four["speedup"])

    def test_missing_baseline_and_single_sample_have_undefined_metrics(self):
        events = [
            {"event": "run", "run_type": "measured", "dataset": "small", "workers": 2,
             "status": "success", "output_validated": True, "seconds": 4.0},
        ]

        rows = analyze.summarize(events, "small")

        self.assertIsNone(rows[0]["mean_time_s"])
        self.assertIsNone(rows[1]["std_dev_sample_s"])
        self.assertIsNone(rows[1]["speedup"])
        self.assertIsNone(rows[1]["efficiency_percent"])
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertTrue(analyze.plot_results(rows, Path(temp_dir) / "graphs", "small"))

    def test_analysis_writes_tables_without_fabricating_graphs_for_empty_data(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            rows = analyze.summarize([], "large")
            csv_file = root / "summary.csv"
            markdown_file = root / "summary.md"
            analyze.write_csv(rows, csv_file)
            analyze.write_markdown(rows, markdown_file, "large")

            self.assertIn("workers,valid_runs", csv_file.read_text(encoding="utf-8"))
            self.assertIn("| 4 | 0 | 0 |", markdown_file.read_text(encoding="utf-8"))
            self.assertFalse(analyze.plot_results(rows, root / "graphs", "large"))
            self.assertFalse((root / "graphs").exists())

    def test_graph_generation_writes_png_and_svg_for_all_metrics(self):
        events = []
        for workers, times in ((1, (10.0, 12.0)), (2, (6.0, 7.0)), (4, (4.0, 5.0))):
            for seconds in times:
                events.append({
                    "event": "run",
                    "run_type": "measured",
                    "dataset": "small",
                    "workers": workers,
                    "status": "success",
                    "output_validated": True,
                    "seconds": seconds,
                })

        with tempfile.TemporaryDirectory() as temp_dir:
            graph_dir = Path(temp_dir) / "graphs"
            rows = analyze.summarize(events, "small")
            self.assertTrue(analyze.plot_results(rows, graph_dir, "small"))
            for stem in ("small_execution_time", "small_speedup", "small_efficiency"):
                self.assertGreater((graph_dir / f"{stem}.png").stat().st_size, 0)
                self.assertGreater((graph_dir / f"{stem}.svg").stat().st_size, 0)

    def test_timing_wrapper_runs_command_and_emits_duration(self):
        wrapper = Path(__file__).resolve().parents[1] / "wordcount" / "measure_command.py"
        with tempfile.TemporaryDirectory() as temp_dir:
            timing_file = Path(temp_dir) / "elapsed.txt"
            result = subprocess.run(
                [
                    sys.executable,
                    str(wrapper),
                    str(timing_file),
                    sys.executable,
                    "-c",
                    "print('child ran')",
                ],
                capture_output=True,
                text=True,
                check=False,
            )

            self.assertEqual(result.returncode, 0)
            self.assertIn("child ran", result.stdout)
            self.assertRegex(result.stdout, r"BENCHMARK_SECONDS=\d+\.\d{6}")
            self.assertRegex(timing_file.read_text(encoding="ascii"), r"^\d+\.\d{6}$")


if __name__ == "__main__":
    unittest.main()

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import benchmark


class ReadinessTests(unittest.TestCase):
    def test_wait_retries_probe_timeout_and_requires_both_services(self):
        responses = [
            RuntimeError("Command timed out"),
            (2, 1, None),
            (2, 2, None),
        ]
        with patch.object(benchmark, "parse_worker_readiness", side_effect=responses) as probe:
            with patch.object(benchmark.time, "sleep"):
                self.assertEqual(benchmark.wait_for_workers(2, 30), (2, 2))
        self.assertEqual(probe.call_count, 3)

    def test_parses_yarn_and_hdfs_counts(self):
        responses = [
            subprocess.CompletedProcess([], 0, "Total Nodes:4\n", ""),
            subprocess.CompletedProcess([], 0, "Live datanodes (4):\n", ""),
        ]
        with patch.object(benchmark, "compose", side_effect=responses):
            deadline = benchmark.time.monotonic() + 30
            self.assertEqual(benchmark.parse_worker_readiness(deadline), (4, 4, None))


class GcpBenchmarkTests(unittest.TestCase):
    def test_rejects_live_master_datanode_even_when_counts_match(self):
        responses = [
            subprocess.CompletedProcess([], 0, "Total Nodes:3\n", ""),
            subprocess.CompletedProcess([], 0, (
                "Live datanodes (3):\n"
                "Name: 10.42.0.10:9866 (cst435-master)\n"
                "Name: 10.42.0.11:9866 (cst435-worker2)\n"
                "Name: 10.42.0.12:9866 (cst435-worker3)\n"
            ), ""),
        ]
        with patch.object(benchmark, "compose", side_effect=responses):
            deadline = benchmark.time.monotonic() + 30
            yarn_count, hdfs_count, error = benchmark.parse_worker_readiness(deadline, gcp=True)
        self.assertIsNone(yarn_count)
        self.assertIsNone(hdfs_count)
        self.assertIn("master 10.42.0.10 is still registered", error)

    def test_runs_and_validates_on_live_gcp_cluster_without_mutating_compose(self):
        def fake_command(command, timeout, *, check=True):
            if command[:3] == ["docker", "compose", "version"]:
                output = "Compose test version"
            elif command[:2] == ["docker", "info"]:
                output = "2 4096"
            elif command[:2] == ["git", "rev-parse"]:
                output = "test-commit"
            elif command[:2] == ["git", "status"]:
                output = ""
            elif command == ["docker", "inspect", "--format", "{{.Image}}", "nn-container"]:
                output = "sha256:test-image"
            elif command[:4] == ["docker", "compose", "-f", "compose-master.gcp.yaml"]:
                if command[4:] == ["ps", "-q", "namenode"]:
                    output = "nn-container"
                elif command[4:] == ["exec", "-T", "namenode", "yarn", "node", "-list", "-states", "RUNNING"]:
                    output = "Total Nodes:3\n"
                elif command[4:] == ["exec", "-T", "namenode", "hdfs", "dfsadmin", "-report", "-live"]:
                    output = (
                        "Live datanodes (3):\n"
                        "Name: 10.42.0.11:9866 (cst435-worker2)\n"
                        "Name: 10.42.0.12:9866 (cst435-worker3)\n"
                        "Name: 10.42.0.13:9866 (cst435-worker4)\n"
                    )
                else:
                    self.assertIn("CST435_EXPECTED_WORKERS=3", command)
                    self.assertIn("CST435_RESULTS_DIR=/opt/results/gcp/gcp-test", command)
                    self.assertTrue(any(arg.startswith("CST435_HDFS_ROOT=/cst435/benchmarks/gcp-test-")
                                        for arg in command))
                    self.assertEqual(command[-5:], [
                        "namenode", "bash", "/opt/wordcount/run_wordcount.sh", "medium", "2",
                    ])
                    output = "BENCHMARK_SECONDS=12.5"
            else:
                self.assertEqual(command[1:], [
                    str(benchmark.ROOT / "wordcount" / "validate.py"), "hadoop",
                    str(results / "gcp" / "gcp-test" / "medium"), "--input", str(dataset),
                ])
                output = "PASS"
            return subprocess.CompletedProcess(command, 0, output, "")

        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            results = root / "results"
            dataset = root / "datasets" / "medium"
            dataset.mkdir(parents=True)
            (dataset / "part.txt").write_text("apple banana", encoding="utf-8")
            (root / "config.gcp").write_bytes((benchmark.ROOT / "config.gcp").read_bytes())
            output_dir = results / "raw"
            args = [
                "benchmark.py", "--gcp", "--workers", "3", "--warmups", "0", "--repetitions", "1",
                "--experiment-id", "gcp-test", "--output-dir", str(output_dir),
            ]
            with patch.object(benchmark, "ROOT", root), patch.object(benchmark, "RESULTS", results), \
                    patch.object(benchmark, "DATASETS", root / "datasets"), \
                    patch.object(benchmark.sys, "argv", args), \
                    patch.object(benchmark.shutil, "which", return_value="docker"), \
                    patch.object(benchmark, "run_command", side_effect=fake_command):
                self.assertEqual(benchmark.main(), 0)
            events = [json.loads(line) for line in
                      (output_dir / "gcp-test.jsonl").read_text(encoding="utf-8").splitlines()]
            run = next(event for event in events if event["event"] == "run")
            self.assertEqual((run["workers"], run["seconds"], run["output_validated"]), (3, 12.5, True))
            self.assertEqual(events[0]["deployment"], "gcp")
            self.assertEqual(events[-1]["status"], "completed")


if __name__ == "__main__":
    unittest.main()

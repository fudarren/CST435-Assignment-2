import subprocess
import unittest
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


if __name__ == "__main__":
    unittest.main()

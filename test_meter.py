import runpy
import unittest
from pathlib import Path
from unittest.mock import patch

meter = runpy.run_path(str(Path(__file__).with_name("gh-merge-meter")))


class ProgressTests(unittest.TestCase):
    def test_boundaries(self):
        for total, goal, remaining in [
            (0, 2, 2), (1, 2, 1), (2, 16, 14), (15, 16, 1),
            (16, 128, 112), (127, 128, 1), (128, 1024, 896),
            (1024, None, 0), (1050, None, 0),
        ]:
            with self.subTest(total=total):
                viewer = {"login": "example", "pullRequests": {"totalCount": total}}
                stats = meter["progress"](viewer)
                self.assertEqual((stats["next_milestone"], stats["remaining"]), (goal, remaining))
                self.assertIn(f"@example authored {total} merged", meter["render"](stats))

    @patch("subprocess.run")
    def test_partial_results_fail(self, run):
        run.return_value.returncode = 0
        run.return_value.stdout = '{"errors":[{"message":"unavailable"}],"data":{"viewer":null}}'
        with self.assertRaises(RuntimeError):
            meter["github"](meter["COUNTS"])

    @patch("subprocess.run")
    def test_error_does_not_echo_server_output(self, run):
        run.return_value.returncode = 1
        run.return_value.stderr = "private details"
        with self.assertRaises(RuntimeError) as raised:
            meter["github"](meter["COUNTS"])
        self.assertNotIn("private details", str(raised.exception))

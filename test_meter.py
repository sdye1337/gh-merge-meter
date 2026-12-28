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


def page(nodes, cursor=None):
    return {"login": "example", "pullRequests": {
        "totalCount": 2, "nodes": nodes,
        "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor},
    }}


def pr(key, visibility="PRIVATE", login="example", reviews=0):
    return {
        "id": key, "repository": {"visibility": visibility},
        "mergedBy": {"login": login} if login else None,
        "reviews": {"totalCount": reviews},
    }


class BreakdownTests(unittest.TestCase):
    def scan(self, *pages):
        fn = meter["breakdown"]
        with patch.dict(fn.__globals__, {"github": unittest.mock.Mock(side_effect=pages)}):
            return fn()

    def test_pagination_and_privacy(self):
        result = self.scan(page([pr("secret-key")], "more"),
                           page([pr("second", "PUBLIC", "another-user")]))
        self.assertEqual(result["breakdown"], {
            "public": 1, "private": 1, "internal": 0, "self_merged_without_review": 1,
        })
        self.assertNotIn("secret-key", str(result))
        self.assertNotIn("another-user", meter["render"](result))

    def test_missing_merger_and_reviews(self):
        result = self.scan(page([pr("a", "INTERNAL", None), pr("b", reviews=1)]))
        self.assertEqual(result["breakdown"]["self_merged_without_review"], 0)
        self.assertEqual(result["breakdown"]["internal"], 1)

    def test_duplicate_or_missing_pr(self):
        for nodes in [[pr("a"), pr("a")], [pr("b")]]:
            with self.assertRaises(RuntimeError):
                self.scan(page(nodes))

    def test_changed_total(self):
        changed = page([pr("b")])
        changed["pullRequests"]["totalCount"] = 3
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.scan(page([pr("a")], "more"), changed)

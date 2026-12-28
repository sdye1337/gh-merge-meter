import contextlib
import io
import json
import runpy
import subprocess
import sys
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


def author_page(credits, *, cursor=None, total=None, head="head", state="MERGED", merge=None):
    def commit(values):
        nodes = [{"user": {"isViewer": me} if me is not None else None} for me in values]
        return {"authors": {"nodes": nodes, "totalCount": len(nodes)}}

    return {"viewer": {"id": "viewer-id"}, "repository": {"pullRequest": {
        "state": state, "id": "pr-id", "headRefOid": head,
        "mergeCommit": commit(merge) if merge is not None else None,
        "commits": {
            "totalCount": total if total is not None else len(credits),
            "nodes": [{"id": key, "commit": commit(authors)} for key, authors in credits.items()],
            "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor},
        },
    }}}


class CoauthorTests(unittest.TestCase):
    def scan(self, *pages):
        fn = meter["coauthors"]
        with patch.dict(fn.__globals__, {"graphql": unittest.mock.Mock(side_effect=pages)}):
            return fn(("example", "private-repo", 7))

    def test_multiple_people_on_different_commits_are_not_coauthors(self):
        result = self.scan(author_page({"a": [True], "b": [False], "c": [True, True]},
                                       state="OPEN"))
        self.assertEqual(result["shared_commits"], 0)
        self.assertIsNone(result["merge_commit"])
        self.assertIn("OPEN", meter["render"](result))

    def test_separate_merge_and_unlinked_credits(self):
        result = self.scan(author_page({"a": [True, False]}, cursor="more", total=2),
                           author_page({"b": [True, None]}, total=2, merge=[True]))
        self.assertEqual(result, {
            "state": "MERGED", "commits": 2, "shared_commits": 1, "unlinked_credits": 1,
            "merge_commit": {"shared": False, "unlinked_credits": 0},
        })
        self.assertIn("1/2", meter["render"](result))

    def test_incomplete_authors_or_new_head_fail_the_scan(self):
        page = author_page({"a": [True]})
        node = page["repository"]["pullRequest"]["commits"]["nodes"][0]
        node["commit"]["authors"]["totalCount"] = 2
        with self.assertRaisesRegex(RuntimeError, "author"):
            self.scan(page)
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.scan(author_page({"a": [True]}, cursor="more", total=2),
                      author_page({"b": [False]}, total=2, head="different"))
        with self.assertRaisesRegex(RuntimeError, "unavailable"):
            self.scan({"viewer": {"id": "viewer-id"}, "repository": None})

    @patch("subprocess.run")
    def test_cli_reports_linked_merge_without_identifiers(self, run):
        run.return_value.returncode = 0
        page = author_page({"secret-id": [True, False]}, merge=[True, False, None])
        run.return_value.stdout = json.dumps({"data": page})
        out = io.StringIO()
        args = ["gh-merge-meter", "--coauthors", "example/secret-repo#7", "--json"]
        with contextlib.redirect_stdout(out), patch.object(sys, "argv", args):
            self.assertEqual(meter["main"](), 0)
        self.assertEqual(json.loads(out.getvalue())["merge_commit"],
                         {"shared": True, "unlinked_credits": 1})
        for private in ("viewer-id", "secret-repo", "pr-id", "secret-id", "example"):
            self.assertNotIn(private, out.getvalue())
        argv = run.call_args.args[0]
        self.assertEqual(argv[argv.index("number=7") - 1], "-F")
        self.assertIn("name=secret-repo", argv)

    @patch("subprocess.run")
    def test_timeout_keeps_request_arguments_private(self, run):
        run.side_effect = subprocess.TimeoutExpired(["gh", "name=secret-repo"], 30)
        err = io.StringIO()
        args = ["gh-merge-meter", "--coauthors", "example/secret-repo#7"]
        with contextlib.redirect_stderr(err), patch.object(sys, "argv", args):
            self.assertEqual(meter["main"](), 1)
        self.assertIn("timed out", err.getvalue())
        self.assertNotIn("secret-repo", err.getvalue())

    def test_absent_merge_commit_is_not_a_negative_result(self):
        result = self.scan(author_page({"a": [True, False]}))
        self.assertIn("Merge commit unavailable", meter["render"](result))
        self.assertIsNone(result["merge_commit"])

    @patch("subprocess.run")
    def test_invalid_refs_and_mixed_modes_fail_before_request(self, run):
        for args in (["repo"], ["o/r#0"], ["o/r#2147483648"], ["o/r#2", "--community"],
                     ["o/r#1", "--breakdown"], ["o/r#1?key=value"], ["o/r#x"]):
            with contextlib.redirect_stderr(io.StringIO()), patch.object(
                sys, "argv", ["gh-merge-meter", "--coauthors", *args]
            ), self.assertRaises(SystemExit) as exc:
                meter["main"]()
            self.assertEqual(exc.exception.code, 2)
        run.assert_not_called()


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


def answer(key, visibility="PUBLIC", repo_id=42, **fields):
    return {
        "id": key, "isAnswer": True, "isMinimized": False, "viewerDidAuthor": True,
        "discussion": {"repository": {"databaseId": repo_id, "visibility": visibility}},
        **fields,
    }


def community_page(nodes, stars=None, cursor=None, total=None):
    return {
        "login": "example", "pullRequests": {"totalCount": 2},
        "originals": {"nodes": [] if stars is None else [{"stargazerCount": stars}]},
        "answers": {
            "totalCount": len(nodes) if total is None else total, "nodes": nodes,
            "pageInfo": {"hasNextPage": bool(cursor), "endCursor": cursor},
        },
    }


class CommunityTests(unittest.TestCase):
    def scan(self, *pages, breakdown=False):
        fn = meter["report"]
        fetch = unittest.mock.Mock(side_effect=pages)
        with patch.dict(fn.__globals__, {"github": fetch}):
            return fn(breakdown, True)

    def test_only_visible_public_answers_in_project_repositories(self):
        first = [
            answer("accepted"), answer("hidden", isMinimized=True),
            answer("secret", "PRIVATE"), answer("internal", "INTERNAL"),
            answer("forum", repo_id=301573344), answer("other", viewerDidAuthor=False),
            answer("pending", isAnswer=False),
        ]
        result = self.scan(
            community_page(first, 16, "more", 8),
            community_page([answer("also-accepted")], 16, total=8),
        )
        self.assertEqual(result["community"], {
            "accepted_answers": {"count": 2, "next_milestone": 8, "remaining": 6},
            "most_stars": {"count": 16, "next_milestone": 128, "remaining": 112},
        })
        self.assertNotIn("secret", json.dumps(result))
        self.assertNotIn("also-accepted", meter["render"](result))
        self.assertIn("2/8 accepted answers", meter["render"](result))
        self.assertIn("16/128 stars", meter["render"](result))

    def test_empty_account_and_fork_filter(self):
        result = self.scan(community_page([]))
        self.assertEqual(result["community"]["most_stars"]["count"], 0)
        self.assertEqual(result["community"]["accepted_answers"]["remaining"], 2)
        for clause in ("isFork: false", "ownerAffiliations: [OWNER]", "privacy: PUBLIC",
                       "field: STARGAZERS", "direction: DESC", "onlyAnswers: true"):
            self.assertIn(clause, meter["COMMUNITY"])

    def test_final_milestones(self):
        result = self.scan(community_page([answer(i) for i in range(32)], 4096))
        for item in result["community"].values():
            self.assertIsNone(item["next_milestone"])
            self.assertEqual(item["remaining"], 0)
        self.assertNotIn("/None", meter["render"](result))

    def test_incomplete_or_repeated_results_fail(self):
        with self.assertRaisesRegex(RuntimeError, "Missing"):
            self.scan(community_page([], total=1))
        with self.assertRaisesRegex(RuntimeError, "Repeated"):
            self.scan(community_page([answer(1), answer(1)]))
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.scan(community_page([answer(1)], cursor="next", total=2),
                      community_page([answer(2)], total=3))
        with self.assertRaisesRegex(RuntimeError, "cursor"):
            self.scan(*(community_page([answer(i)], cursor=c, total=4)
                        for i, c in enumerate(["first", "next", "first"])))

    def test_combined_scan_rejects_account_switch(self):
        changed = page([pr(1), pr(2)])
        changed["login"] = "someone-else"
        with self.assertRaisesRegex(RuntimeError, "changed"):
            self.scan(community_page([]), changed, breakdown=True)

    def test_cli_json_combines_both_reports_without_identifiers(self):
        out = io.StringIO()
        fn = meter["main"]
        fetch = unittest.mock.Mock(side_effect=[
            community_page([answer("comment-id")], 12),
            page([pr("pr-id"), pr("other-pr", "PUBLIC", "another-user")]),
        ])
        with patch.dict(fn.__globals__, {"github": fetch}), contextlib.redirect_stdout(out), \
                patch.object(sys, "argv", ["gh-merge-meter", "--community", "--breakdown", "--json"]):
            self.assertEqual(fn(), 0)
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["merged"], 2)
        self.assertEqual(payload["community"]["most_stars"]["remaining"], 4)
        self.assertEqual(payload["breakdown"]["public"], 1)
        for private in ("comment-id", "pr-id", "another-user"):
            self.assertNotIn(private, out.getvalue())

    def test_default_command_uses_one_request_and_keeps_original_schema(self):
        fn = meter["report"]
        viewer = {"login": "example", "pullRequests": {"totalCount": 0}}
        fetch = unittest.mock.Mock(return_value=viewer)
        with patch.dict(fn.__globals__, {"github": fetch}):
            self.assertEqual(fn(False, False), {
                "login": "example", "merged": 0, "next_milestone": 2, "remaining": 2,
            })
        fetch.assert_called_once_with(meter["COUNTS"])

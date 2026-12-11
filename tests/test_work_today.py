import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "skills", "work-today", "scripts"))

import work_today as wt  # noqa: E402


def load_page1():
    with open(os.path.join(HERE, "fixtures", "page1.json"), encoding="utf-8") as f:
        return json.load(f)


def issue(number):
    nodes = load_page1()["data"]["repository"]["issues"]["nodes"]
    node = next(n for n in nodes if n["number"] == number)
    return wt.normalize_issue(node, {2})


class NormalizeTests(unittest.TestCase):
    def test_normalize_issue_without_project_or_labels(self):
        i = issue(10)
        self.assertEqual(i["type"], "other")
        self.assertIsNone(i["priority"])
        self.assertIsNone(i["size"])
        self.assertIsNone(i["due"])
        self.assertIsNone(i["project"])

    def test_normalize_skips_empty_field_nodes(self):
        i = issue(42)
        self.assertEqual(i["status"], "Ready")
        self.assertEqual(i["priority"], 0)
        self.assertEqual(i["size"], "S")
        self.assertEqual(i["owner_action"], "Claude")
        self.assertEqual(i["milestone_due"], date(2026, 12, 12))
        self.assertEqual(i["due"], date(2026, 12, 12))
        self.assertEqual(i["milestone"], "Sprint 12 · beta")

    def test_normalize_prefers_repo_linked_project(self):
        i = issue(50)
        self.assertEqual(i["priority"], 1)
        self.assertEqual(i["project"], 2)
        self.assertEqual(i["type"], "bug")
        self.assertEqual(i["target"], date(2026, 12, 20))
        self.assertEqual(i["due"], date(2026, 12, 20))

    def test_normalize_label_fallback(self):
        i = issue(70)
        self.assertEqual(i["priority"], 1)
        self.assertIs(i["needs_owner"], True)
        self.assertEqual(i["type"], "decision")

    def test_normalize_blocked_label(self):
        i = issue(61)
        self.assertIs(i["blocked"], True)
        self.assertEqual(i["type"], "tech-debt")

    def test_normalize_week_iteration(self):
        i = issue(80)
        self.assertEqual(i["week"], {"title": "Week 50", "start": date(2026, 12, 7), "duration": 7})


def all_issues():
    nodes = load_page1()["data"]["repository"]["issues"]["nodes"]
    return [wt.normalize_issue(n, {2}) for n in nodes]


TODAY = date(2026, 12, 11)


def extra(number, **kw):
    rec = {
        "number": number,
        "title": f"t{number}",
        "url": None,
        "type": "other",
        "priority": None,
        "size": "XS",
        "status": "Ready",
        "owner_action": None,
        "target": None,
        "milestone": None,
        "milestone_due": None,
        "due": None,
        "week": None,
        "blocked": False,
        "needs_owner": False,
        "project": None,
    }
    rec.update(kw)
    return rec


def nums(items):
    return [i["number"] for i in items]


class ReportTests(unittest.TestCase):
    def report(self, issues=None, **kw):
        return wt.build_report(issues or all_issues(), TODAY, **kw)

    def test_continue_holds_in_progress_and_in_review(self):
        r = self.report()
        self.assertEqual(nums(r["continue"]), [60])
        self.assertNotIn(60, nums(r["plan"]))

    def test_waiting_excluded_from_plan(self):
        r = self.report()
        self.assertEqual(nums(r["waiting"]), [61, 70])
        for n in (61, 70):
            self.assertNotIn(n, nums(r["plan"]))
            self.assertNotIn(n, nums(r["next_up"]))

    def test_plan_order(self):
        r = self.report()
        self.assertEqual(nums(r["plan"]), [42, 50, 10])
        self.assertEqual(nums(r["next_up"]), [80])

    def test_budget_cap(self):
        self.assertEqual(nums(self.report(budget_hours=3)["plan"]), [42, 50])
        self.assertEqual(nums(self.report(budget_hours=0)["plan"]), [42])

    def test_max_five_items(self):
        r = self.report([extra(n) for n in range(100, 108)], budget_hours=100)
        self.assertEqual(len(r["plan"]), 5)
        self.assertEqual(len(r["next_up"]), 3)

    def test_overdue_first(self):
        r = self.report(all_issues() + [extra(99, target=date(2026, 12, 1), due=date(2026, 12, 1))])
        self.assertEqual(r["plan"][0]["number"], 99)
        self.assertIs(r["plan"][0]["overdue"], True)
        self.assertEqual(r["plan"][0]["target"], "2026-12-01")
        self.assertEqual(r["counts"]["overdue"], 1)

    def test_milestone_at_risk(self):
        r = self.report()
        self.assertEqual(
            r["milestones_at_risk"],
            [{"title": "Sprint 12 \u00b7 beta", "due": "2026-12-12", "open": 1}],
        )

    def test_counts_by_type(self):
        c = self.report()["counts"]
        self.assertEqual(
            c["by_type"],
            {"other": 1, "ops": 1, "bug": 1, "story": 2, "tech-debt": 1, "decision": 1},
        )
        self.assertEqual(c["total"], 7)


def fixture(name):
    return os.path.join(HERE, "fixtures", name)


def fake_runner(calls):
    def run(args):
        calls.append(args)
        name = "page2.json" if "cursor=C1" in args else "page1.json"
        with open(fixture(name), encoding="utf-8") as f:
            return f.read()

    return run


class FetchCliTests(unittest.TestCase):
    def test_fetch_follows_pagination(self):
        calls = []
        nodes, projects = wt.fetch_issues("x/y", runner=fake_runner(calls))
        self.assertEqual(len(nodes), 8)
        self.assertEqual(projects, [{"number": 2, "title": "Team Board"}])
        self.assertEqual(len(calls), 2)
        self.assertIn("cursor=C1", calls[1])
        self.assertIn("-f", calls[1])

    def test_fetch_reports_gh_failure(self):
        def boom(args):
            raise wt.GhError("HTTP 401")

        with self.assertRaises(wt.GhError):
            wt.fetch_issues("x/y", runner=boom)

    def test_cli_offline_input(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = wt.main(
                [
                    "--input",
                    fixture("page1.json"),
                    "--input",
                    fixture("page2.json"),
                    "--date",
                    "2026-12-11",
                    "--repo",
                    "x/y",
                ]
            )
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["repo"], "x/y")
        self.assertEqual([i["number"] for i in out["plan"]][:2], [42, 90])
        self.assertEqual(out["today_label"], "Fri 11 Dec")
        self.assertEqual(out["plan_hours"], sum(i["hours"] for i in out["plan"]))

    def test_cli_bad_date_gives_error_json(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = wt.main(["--input", fixture("page1.json"), "--date", "bad"])
        self.assertEqual(rc, 2)
        self.assertIn("error", json.loads(buf.getvalue()))

    def test_cli_float_hours(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = wt.main(
                [
                    "--input",
                    fixture("page1.json"),
                    "--input",
                    fixture("page2.json"),
                    "--date",
                    "2026-12-11",
                    "--hours",
                    "2.5",
                ]
            )
        self.assertEqual(rc, 0)
        out = json.loads(buf.getvalue())
        self.assertEqual(out["budget_hours"], 2.5)
        self.assertTrue(len(out["plan"]) == 1 or out["plan_hours"] <= 2.5)

    def test_invalid_project_size_is_unknown(self):
        node = {
            "number": 1,
            "title": "t",
            "labels": {"nodes": []},
            "projectItems": {
                "nodes": [
                    {
                        "project": {"number": 2},
                        "fieldValues": {"nodes": [{"name": "Huge", "field": {"name": "Size"}}]},
                    }
                ]
            },
        }
        self.assertIsNone(wt.normalize_issue(node, {2})["size"])

    def test_cli_error_json(self):
        buf = io.StringIO()
        with mock.patch("work_today.detect_repo", side_effect=wt.GhError("not a git repository")):
            with redirect_stdout(buf):
                rc = wt.main(["--date", "2026-12-11"])
        self.assertEqual(rc, 2)
        self.assertEqual(json.loads(buf.getvalue()), {"error": "not a git repository"})


if __name__ == "__main__":
    unittest.main()

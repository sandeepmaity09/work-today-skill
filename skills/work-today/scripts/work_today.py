#!/usr/bin/env python3
"""work-today: rank a GitHub repo's open issues into a daily plan (read-only)."""

import argparse
import json
import subprocess
import sys
from datetime import date, timedelta

TYPE_MAP = {
    "type:bug": "bug",
    "bug": "bug",
    "type:feature": "story",
    "enhancement": "story",
    "type:chore": "tech-debt",
    "dependencies": "tech-debt",
    "type:ops": "ops",
    "type:decision": "decision",
}
SIZE_HOURS = {"XS": 1, "S": 2, "M": 4, "L": 8}
DEFAULT_HOURS = 2


def _date(s):
    return date.fromisoformat(s[:10]) if s else None


def _pick_item(items, linked_projects):
    """Prefer a project item from a repo-linked project, else the first one."""
    for it in items:
        if (it.get("project") or {}).get("number") in linked_projects:
            return it
    return items[0] if items else None


def _fields(item):
    """Map field name -> value node, skipping nodes without a field (e.g. {})."""
    out = {}
    if not item:
        return out
    for node in (item.get("fieldValues") or {}).get("nodes") or []:
        name = (node.get("field") or {}).get("name")
        if name:
            out[name] = node
    return out


def _label_value(labels, prefix):
    for label in labels:
        if label.startswith(prefix):
            return label[len(prefix) :]
    return None


def normalize_issue(node, linked_projects):
    labels = [lbl["name"] for lbl in (node.get("labels") or {}).get("nodes") or []]
    item = _pick_item((node.get("projectItems") or {}).get("nodes") or [], linked_projects)
    f = _fields(item)

    type_ = "other"
    for label in labels:
        if label in TYPE_MAP:
            type_ = TYPE_MAP[label]
            break

    priority = None
    if f.get("Priority", {}).get("name"):
        txt = f["Priority"]["name"].strip().upper()
        if txt[:1] == "P" and txt[1:].isdigit():
            priority = int(txt[1:])
    if priority is None:
        lp = _label_value(labels, "priority:p")
        if lp is not None and lp.isdigit() and 0 <= int(lp) <= 2:
            priority = int(lp)

    size = ((f.get("Size") or {}).get("name") or "").strip().upper()
    if size not in SIZE_HOURS:
        ls = _label_value(labels, "size:")
        size = ls.upper() if ls and ls.upper() in SIZE_HOURS else None

    status = (f.get("Status") or {}).get("name")
    owner_action = (f.get("Owner action") or {}).get("name")
    target = _date((f.get("Target") or {}).get("date"))

    ms = node.get("milestone")
    milestone = ms["title"] if ms else None
    milestone_due = _date(ms.get("dueOn")) if ms else None
    dues = [d for d in (target, milestone_due) if d]

    week = None
    w = f.get("Week")
    if w and w.get("startDate"):
        week = {"title": w.get("title"), "start": _date(w["startDate"]), "duration": w.get("duration")}

    return {
        "number": node["number"],
        "title": node["title"],
        "url": node.get("url"),
        "type": type_,
        "priority": priority,
        "size": size,
        "status": status,
        "owner_action": owner_action,
        "target": target,
        "milestone": milestone,
        "milestone_due": milestone_due,
        "due": min(dues) if dues else None,
        "week": week,
        "blocked": status == "Blocked" or "blocked" in labels,
        "needs_owner": "needs-owner" in labels,
        "project": (item.get("project") or {}).get("number") if item else None,
    }


MAX_PLAN = 5
MAX_NEXT_UP = 3
DUE_SOON_DAYS = 7
MILESTONE_RISK_DAYS = 2
CONTINUE_STATUSES = ("In progress", "In review")


def _is_overdue(issue, today):
    return issue["due"] is not None and issue["due"] < today


def _due_within_7(issue, today):
    return issue["due"] is not None and (issue["due"] - today).days <= DUE_SOON_DAYS


def _in_week(issue, today):
    w = issue.get("week")
    if not w or not w.get("start"):
        return False
    start = w["start"]
    return start <= today < start + timedelta(days=w.get("duration") or 7)


def rank_key(issue, today):
    return (
        not _is_overdue(issue, today),
        not _due_within_7(issue, today),
        issue["priority"] if issue["priority"] is not None else 3,
        issue["due"] or date.max,
        issue["type"] != "bug",
        not _in_week(issue, today),
        issue["number"],
    )


def _iso(v):
    return v.isoformat() if isinstance(v, date) else v


def _item(issue, today):
    out = dict(issue)
    for k in ("target", "milestone_due", "due"):
        out[k] = _iso(out.get(k))
    if issue.get("week"):
        out["week"] = dict(issue["week"], start=_iso(issue["week"].get("start")))
    out["hours"] = SIZE_HOURS.get(issue.get("size"), DEFAULT_HOURS)
    out["overdue"] = _is_overdue(issue, today)
    out["in_week"] = _in_week(issue, today)
    return out


def build_report(issues, today, budget_hours=8, repo="", project=None):
    def key(i):
        return rank_key(i, today)

    open_ = [i for i in issues if i["status"] != "Done"]
    cont = sorted((i for i in open_ if i["status"] in CONTINUE_STATUSES), key=key)
    cont_ids = {i["number"] for i in cont}
    waiting = sorted(
        (i for i in open_ if i["number"] not in cont_ids and (i["blocked"] or i["needs_owner"])), key=key
    )
    wait_ids = {i["number"] for i in waiting}
    eligible = sorted(
        (i for i in open_ if i["number"] not in cont_ids and i["number"] not in wait_ids), key=key
    )

    plan, used = [], 0
    for i in eligible:
        if len(plan) >= MAX_PLAN:
            break
        h = _item(i, today)["hours"]
        if not plan or used + h <= budget_hours:
            plan.append(i)
            used += h
    plan_ids = {i["number"] for i in plan}
    next_up = [i for i in eligible if i["number"] not in plan_ids][:MAX_NEXT_UP]

    by_ms = {}
    for i in issues:
        if i["milestone"] and i["milestone_due"]:
            by_ms.setdefault((i["milestone"], i["milestone_due"]), []).append(i)
    at_risk = [
        {"title": t, "due": d.isoformat(), "open": len(v)}
        for (t, d), v in sorted(by_ms.items(), key=lambda kv: kv[0][1])
        if (d - today).days <= MILESTONE_RISK_DAYS
    ]

    by_type = {}
    for i in issues:
        by_type[i["type"]] = by_type.get(i["type"], 0) + 1

    return {
        "repo": repo,
        "today": today.isoformat(),
        "project": project,
        "today_label": f"{today.strftime('%a')} {today.day} {today.strftime('%b')}",
        "budget_hours": budget_hours,
        "plan_hours": sum(_item(i, today)["hours"] for i in plan),
        "continue": [_item(i, today) for i in cont],
        "plan": [_item(i, today) for i in plan],
        "next_up": [_item(i, today) for i in next_up],
        "waiting": [_item(i, today) for i in waiting],
        "milestones_at_risk": at_risk,
        "counts": {
            "total": len(issues),
            "overdue": sum(1 for i in issues if _is_overdue(i, today)),
            "by_type": by_type,
        },
    }


QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    projectsV2(first: 10) { nodes { number title } }
    issues(states: OPEN, first: 100, after: $cursor) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        number title url
        labels(first: 30) { nodes { name } }
        milestone { title dueOn }
        projectItems(first: 10) {
          nodes {
            project { number title }
            fieldValues(first: 30) {
              nodes {
                ... on ProjectV2ItemFieldSingleSelectValue { name field { ... on ProjectV2FieldCommon { name } } }
                ... on ProjectV2ItemFieldDateValue { date field { ... on ProjectV2FieldCommon { name } } }
                ... on ProjectV2ItemFieldIterationValue { title startDate duration field { ... on ProjectV2FieldCommon { name } } }
              }
            }
          }
        }
      }
    }
  }
}
"""


class GhError(Exception):
    pass


def run_gh(args):
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    except FileNotFoundError:
        raise GhError("gh CLI not found") from None
    if proc.returncode != 0:
        raise GhError(proc.stderr.strip() or f"gh exited with code {proc.returncode}")
    return proc.stdout


def detect_repo(runner=run_gh):
    return runner(["repo", "view", "--json", "nameWithOwner", "-q", ".nameWithOwner"]).strip()


def fetch_issues(repo, runner=run_gh):
    owner, _, name = repo.partition("/")
    nodes, projects, cursor = [], [], None
    while True:
        args = ["api", "graphql", "-f", "query=" + QUERY, "-f", "owner=" + owner, "-f", "name=" + name]
        if cursor:
            args += ["-f", "cursor=" + cursor]
        data = json.loads(runner(args))
        repo_data = (data.get("data") or {}).get("repository")
        if repo_data is None:
            raise GhError("repository not found or no data: " + repo)
        if not projects:
            projects = (repo_data.get("projectsV2") or {}).get("nodes") or []
        issues = repo_data["issues"]
        nodes.extend(issues["nodes"])
        info = issues["pageInfo"]
        if not info["hasNextPage"]:
            return nodes, projects
        cursor = info["endCursor"]


def _load_pages(paths):
    nodes, projects = [], []
    for n, path in enumerate(paths):
        with open(path, encoding="utf-8") as f:
            repo_data = json.load(f)["data"]["repository"]
        if n == 0:
            projects = (repo_data.get("projectsV2") or {}).get("nodes") or []
        nodes.extend(repo_data["issues"]["nodes"])
    return nodes, projects


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rank open GitHub issues into a daily plan.")
    ap.add_argument("--repo", help="OWNER/NAME (default: detect via gh)")
    ap.add_argument("--date", help="YYYY-MM-DD (default: local today)")
    ap.add_argument("--hours", type=float, default=8)
    ap.add_argument("--input", action="append", help="offline page JSON (repeatable)")
    args = ap.parse_args(argv)
    try:
        today = date.fromisoformat(args.date) if args.date else date.today()
        if args.input:
            repo = args.repo or "local"
            raw, projects = _load_pages(args.input)
        else:
            repo = args.repo or detect_repo()
            raw, projects = fetch_issues(repo)
        linked = {p["number"] for p in projects}
        issues = [normalize_issue(n, linked) for n in raw]
        project = projects[0] if projects else None
        report = build_report(issues, today, args.hours, repo, project)
    except GhError as e:
        print(json.dumps({"error": str(e)}))
        return 2
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as e:
        print(json.dumps({"error": f"{type(e).__name__}: {e}"}))
        return 2
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

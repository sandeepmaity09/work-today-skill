---
name: work-today
description: Use when the user asks what to pick up next, what the plan for today is, or runs /work-today. Reads the current repo's open GitHub issues and Project fields (read-only) and gives a ranked one-day plan.
license: MIT
allowed-tools: Bash(python3 "${CLAUDE_SKILL_DIR}/scripts/work_today.py" *)
---

# work-today

Ranks the current repo's open GitHub issues into a one-day plan. This skill is read-only: it never edits issues, labels, or the Project board. Requires the `gh` CLI (signed in) and Python 3.10+.

## Steps

1. From the repo root, run `python3 "${CLAUDE_SKILL_DIR}/scripts/work_today.py"`. Add `--hours N` if the user names a time budget ("I have 3 hours"); a non-integer like 2.5 is fine to pass as-is. Add `--repo owner/name` only if the user names a repo.
2. If the JSON has an `error` key, report it word for word plus the likely fix, then stop:
   - auth failure: run `gh auth login`
   - error mentions a missing scope or "project": run `gh auth refresh -s read:project`
   - not in a repo (e.g. "not a git repository"): cd into a GitHub repo, or pass `--repo owner/name`
3. Otherwise render the layout below exactly. Leave out empty sections. Do not re-rank, and do not add issues that are not in the JSON.
4. End with one line: "Say `start #N` to begin."

## Layout

```
Today · <today_label>        [Milestone at risk: <title> (due DD Mon, <n> open)]

▶ Continue
  [#N](url) <title>   <Status> · <Size> · <You|Claude|Both>

★ Today's plan  (~<plan_hours>h of <budget_hours>h)
  1. [#N](url) <title>   P<n> · <type> · <size> · [due DD Mon|OVERDUE] · <You|Claude|Both>
     ↳ <reason: facts from this item's fields only>

⛔ Waiting: [#N](url) <title> (<Blocked|needs-owner>) · <You|Claude|Both>
   +N more waiting

Next up: [#N](url), [#N](url), [#N](url)
Open <total> · overdue <n> · bugs <n> · stories <n> · tech debt <n> · ops <n> · decisions <n> · other <n>
```

## Field mapping

- Dates: use `DD Mon` everywhere (e.g. 12 Dec). The header is `Today · ` plus `today_label` verbatim. Do not compute dates or hours yourself.
- Milestone bracket: from `milestones_at_risk` (`title`, `due`, `open`); show at most 2, joined with `;`, then `+N more` if there are others; omit the bracket if the list is empty.
- Continue: `continue[]` in JSON order, status from `status`, at most 3. If there are more, add one line `   +N more in progress`.
- Plan: `plan[]` in the given order. Use `plan_hours` for `~<h>h` (do not sum it yourself); `budget_hours` is the budget.
- Waiting: `waiting[]` in JSON order, one `⛔ Waiting:` line per entry, at most 3. If there are more, add one line `   +N more waiting`. Show `Blocked` if `blocked`, else `needs-owner`.
- Next up: `next_up[]`, issue numbers only.
- Counts line: `counts.total`, `counts.overdue`, and `counts.by_type`; leave out any type whose count is 0 or missing.
- `P<n>` only when `priority` is not null. `OVERDUE` when `overdue` is true, else `due DD Mon` when `due` is set, else nothing.
- Type labels: `tech-debt` is shown as "tech debt"; others as is.
- `owner_action`: "Owner" is **You**, "Claude" is **Claude**, "Both" is **Both**, missing means leave it out.
- Write every issue number as `[#N](url)` using the item's `url`.
- Reason line: state only facts from that item's fields. Allowed: overdue, due DD Mon, P<n>, bug, size (e.g. "quick, 1h" for XS), milestone at risk, in this week's iteration, In progress. Do not explain why it sits in its position, and never re-rank.

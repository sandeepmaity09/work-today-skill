# work-today: design notes

## Intent

A slash command, run inside any GitHub repo, that answers **"what do I pick up next?"** and
**"what's the plan for today?"** in one screen and in under a minute of reading.

## Goals

- One command, one screen, one decision.
- Use the dates that already exist: milestone due dates and the Project fields `Target` and `Week`.
- Work in any repo, falling back to labels and milestones when there is no Project.
- Be deterministic: the same GitHub state always gives the same ranking.

## Non-goals

- A full backlog report. The breakdown by type is a single count line.
- Writing to GitHub. The skill never edits issues, labels or boards.
- Starting work, such as creating branches. Other skills can do that.

## Anti-goals

- A list too long to act on. Every section is capped: plan at 5; continue, waiting and milestones
  at risk at 3, 3 and 2, with "+N more".
- A ranking that changes between two runs when nothing changed on GitHub.

## Architecture

| Approach | Trade-off | Verdict |
|---|---|---|
| `SKILL.md` instructions only (Claude runs several `gh` commands) | Nothing to maintain, but slow, and the ranking drifts between runs | Rejected |
| **Script + `SKILL.md`**: the script fetches, normalises and ranks; Claude renders | A small Python file to maintain, but deterministic and testable | **Chosen** |
| Script prints the final text | Fully deterministic, but rigid, with no per-item reasons | Rejected |

`scripts/work_today.py` makes one paginated `gh api graphql` query: open issues, each with its labels,
milestone and Project items with their field values. It turns each issue into a flat record, ranks
the records, fills the day budget and prints a JSON report. The report includes `today_label` and
`plan_hours`, so the model does no date or arithmetic work. `SKILL.md` maps that JSON onto a fixed
layout.

## Decisions

- **Project field values win over labels.** `priority:*`, `size:*` and `blocked` labels are the
  fallback. Size values outside XS/S/M/L count as unknown.
- **When an issue is on several Projects,** the one linked to the repo wins; otherwise the first.
- **Continue** means Status *In progress* or *In review*. These issues don't use up the day budget.
- **Day budget:** XS = 1h, S = 2h, M = 4h, L = 8h, unknown = 2h; 8h by default (`--hours`, decimals
  allowed). The plan holds at most 5 items and at least 1. Filling is greedy in rank order: an item
  that doesn't fit is skipped and the next one is tried.
- **Due date** is the earlier of Project `Target` and the milestone due date. "Due soon" means within
  7 days.
- **Ranking key:** overdue → due within 7 days → priority P0 > P1 > P2 > none → due date → bugs first
  → in the current `Week` iteration → lower issue number.
- **Waiting** means Status *Blocked*, or the `blocked` or `needs-owner` label. These issues never
  enter the plan.
- **Milestone at risk:** due within 2 days, or overdue, and still has open issues.
- **Errors:** every failure is printed as `{"error": "..."}` with exit code 2, never as a traceback.
- **Dates:** the day boundary is local time; milestone dates use their UTC date part.

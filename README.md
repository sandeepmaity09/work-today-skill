<p align="center">
  <img src=".claude-plugin/icon.png" alt="work-today icon: a sunrise over a checklist" width="128" height="128">
</p>

<h1 align="center">work-today</h1>

<p align="center">
  <a href="https://github.com/sandeepmaity09/work-today-skill/actions/workflows/ci.yml"><img src="https://github.com/sandeepmaity09/work-today-skill/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT"></a>
</p>

A [Claude Code](https://code.claude.com) skill that answers two questions from inside any GitHub repo:

- **What do I pick up next?**
- **What's the plan for today?**

It reads the repo's open issues, milestones and GitHub Project fields. It ranks them and prints one screen:
what to continue, a plan that fits about a day of work, what's blocked, and which milestones are at risk.

It is **read-only**. It never edits issues, labels or your Project board.

```
Today · Fri 11 Dec        [Milestone at risk: Sprint 12 · beta (due 12 Dec, 8 open)]

▶ Continue
  #87 Wire up the billing webhook   In progress · M · You
  #91 Fix flaky login test          In review · S · Claude

★ Today's plan  (~8h of 8h)
  1. #46 Rotate expired API keys     P0 · ops · S · OVERDUE · You
     ↳ overdue, P0, milestone at risk
  2. #82 Crash on empty cart         P0 · bug · S · due 12 Dec · Claude
     ↳ due 12 Dec, P0 bug
  3. #43 Add retry to email sender   P1 · story · XS · due 14 Dec · Claude
     ↳ due 14 Dec, P1, quick, 1h

⛔ Waiting: #44 Choose a payments provider (needs-owner) · You
   +2 more waiting

Next up: #73, #78, #90
Open 52 · overdue 1 · bugs 6 · stories 21 · tech debt 9 · ops 12 · decisions 4
```

## What it runs and what it reads

When you run the skill, Claude runs one bundled script on your machine:
`python3 skills/work-today/scripts/work_today.py`. Python's standard library is all it needs, so it
downloads and installs nothing. The script runs only these commands:

| Command | Why | What it reads |
|---|---|---|
| `gh repo view --json nameWithOwner` | Find which GitHub repo you are in | The repo's `owner/name` |
| `gh api graphql` (read-only query) | Fetch the open issues, 100 per page | For each open issue: number, title, URL, labels, milestone (title and due date), and its Project field values (Status, Priority, Size, Owner action, Target, Week). It also reads the titles and numbers of the Projects linked to the repo. |

- **Data stays local.** The script talks only to GitHub's API (`api.github.com`), through your own
  `gh` login. It sends nothing to any other server, has no telemetry, and writes no files. The
  results go only into your Claude Code session.
- **Read-only.** The query has no mutations, so the skill can't create, edit, close, label or move
  anything.
- **Permissions.** The skill pre-approves only that one script, so Claude can run it without a
  prompt. Everything else follows your normal Claude Code permissions.

## Requirements

- [Claude Code](https://code.claude.com)
- [GitHub CLI](https://cli.github.com) `gh`, signed in (`gh auth login`). To read Project fields, the
  token also needs the `read:project` scope: `gh auth refresh -s read:project`.
- Python 3.10 or newer. Only the standard library is used, so there is nothing to `pip install`.

## Install

### As a plugin (recommended)

In Claude Code:

```
/plugin marketplace add sandeepmaity09/work-today-skill
/plugin install work-today@work-today-skill
```

Or from a terminal:

```bash
claude plugin marketplace add sandeepmaity09/work-today-skill
claude plugin install work-today@work-today-skill
```

Restart Claude Code (or start a new session) so the skill loads.

To pick up new versions later:

```bash
claude plugin marketplace update work-today-skill
```

### As a personal skill (manual copy)

```bash
git clone https://github.com/sandeepmaity09/work-today-skill.git
mkdir -p ~/.claude/skills
cp -R work-today-skill/skills/work-today ~/.claude/skills/work-today
```

### For a whole team

Commit this to a repo's `.claude/settings.json`. Everyone who trusts the repo is then offered the
marketplace and the plugin:

```json
{
  "extraKnownMarketplaces": {
    "work-today-skill": {
      "source": { "source": "github", "repo": "sandeepmaity09/work-today-skill" }
    }
  },
  "enabledPlugins": { "work-today@work-today-skill": true }
}
```

## Use

Open Claude Code inside a GitHub repo, then do one of these:

- Run `/work-today`. When installed as a plugin, the full name is `/work-today:work-today`.
- Ask in plain words: *"what should I pick up next?"*, *"what's my plan for today?"*
- Give a time budget: *"I have 3 hours, what should I do?"* This sets `--hours 3`. The default is 8.
- Point it at another repo: *"plan for today in octo-org/api"*. This sets `--repo octo-org/api`.

You can also run the script on its own, without Claude. It prints JSON:

```bash
python3 skills/work-today/scripts/work_today.py [--repo OWNER/NAME] [--hours 8] [--date YYYY-MM-DD]
```

## How it ranks

1. **Continue** lists issues whose Project Status is *In progress* or *In review*. They come first and
   don't use up the day's hours.
2. **Waiting** lists issues with Status *Blocked*, or the `blocked` or `needs-owner` label. These are
   never put in the plan.
3. Every other open issue is sorted by:
   overdue → due within 7 days → priority (P0 > P1 > P2 > none) → due date → bugs first →
   in the current **Week** iteration → lower issue number.
4. **Today's plan** takes issues in that order until about a day is filled. Hours come from the size:
   XS = 1h, S = 2h, M = 4h, L = 8h, unknown = 2h. The plan holds at most 5 issues, and always at
   least 1.
5. A **milestone is at risk** when it is due within 2 days, or overdue, and still has open issues.

The due date is the earlier of the Project **Target** date and the milestone due date. The ranking is
done by the script, not by the model, so the same GitHub state always gives the same plan.

## Your board and labels

work-today works best with a GitHub Project (v2) linked to the repo, using these field names. Every
field is optional.

| Project field | Values used | Label fallback |
|---|---|---|
| `Status` | `In progress`, `In review`, `Blocked`, `Done`; anything else counts as to-do | `blocked` |
| `Priority` | `P0`, `P1`, `P2` | `priority:p0`, `priority:p1`, `priority:p2` |
| `Size` | `XS`, `S`, `M`, `L` | `size:xs`, `size:s`, `size:m`, `size:l` |
| `Owner action` | `Owner` (shown as **You**), `Claude`, `Both` | none |
| `Target` | date | milestone due date |
| `Week` | iteration | none |

Issue type comes from labels:

| Label | Shown as |
|---|---|
| `type:bug`, `bug` | bug |
| `type:feature`, `enhancement` | story |
| `type:chore`, `dependencies` | tech debt |
| `type:ops` | ops |
| `type:decision` | decision |
| anything else | other |

A repo with no Project still works, using labels and milestones only. If an issue is on several
Projects, the one linked to the repo wins.

## Troubleshooting

| Message | Fix |
|---|---|
| `not a git repository` | `cd` into a GitHub repo, or pass `--repo owner/name` |
| `gh CLI not found` | Install the [GitHub CLI](https://cli.github.com) |
| authentication or 401 errors | `gh auth login` |
| mentions a missing scope or `project` | `gh auth refresh -s read:project` |
| `/work-today` not found | Restart Claude Code after installing; with a plugin, try `/work-today:work-today` |

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). Quick start:

```bash
python3 -m unittest discover -s tests -v
ruff check . && ruff format --check .
claude plugin validate .
```

Layout:

```
.claude-plugin/           plugin.json, marketplace.json and icon.png
assets/icon.svg           icon source
skills/work-today/        SKILL.md (render rules) and scripts/work_today.py (fetch, rank, JSON)
tests/                    offline unit tests and GraphQL fixtures
docs/DESIGN.md            goals, non-goals and design decisions
```

## License

[MIT](LICENSE)

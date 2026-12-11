# Contributing

Thanks for helping improve work-today.

## Ground rules

- **Read-only, always.** The script may only run `gh repo view` and `gh api graphql`
  *queries*. Pull requests that add mutations or any other write will be declined.
- **Standard library only.** No third-party runtime dependencies.
- **Deterministic.** Ranking and arithmetic live in the script, not in `SKILL.md`,
  so the same GitHub state always gives the same plan.

## Development

```bash
python3 -m unittest discover -s tests -v   # offline tests, no GitHub calls
ruff check . && ruff format --check .      # lint and format (CI runs both)
python3 skills/work-today/scripts/work_today.py \
  --input tests/fixtures/page1.json --input tests/fixtures/page2.json \
  --date 2026-12-11 --repo example/repo      # see the JSON the skill renders
```

If you have Claude Code installed, `claude plugin validate .` checks the manifests.

## Pull requests

1. Open an issue first for anything beyond a small fix.
2. Add or update a test in `tests/` for every behaviour change; fixtures in
   `tests/fixtures/` mirror the real GraphQL response shape.
3. If the JSON output changes, update `SKILL.md` (it renders that JSON) and
   `CHANGELOG.md`, and bump `version` in `.claude-plugin/plugin.json`.

# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.1.1] - 2026-12-11

### Added
- Plugin icon (`.claude-plugin/icon.png`, source in `assets/icon.svg`).
- README section "What it runs and what it reads", disclosing every command
  the skill runs and that no data leaves your machine except calls to GitHub.

## [0.1.0] - 2026-12-11

### Added
- `work-today` skill: a ranked, one-screen plan for today from the current repo's
  open GitHub issues, milestones and GitHub Project (v2) fields.
- Read-only script `skills/work-today/scripts/work_today.py` (Python 3.10+ stdlib,
  uses the `gh` CLI) that fetches, normalises and ranks issues and emits JSON.
- Claude Code plugin and marketplace manifests, so the skill installs with
  `/plugin marketplace add sandeepmaity09/work-today-skill`.

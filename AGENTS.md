# WeaMind Coding Agent Instructions

## Project Overview
WeaMind delivers fast and intuitive weather query services through LINE Bot. This repository contains only the `line-bot` (FastAPI) service; weather ETL (`weamind-data`) and K8s deployment (`weamind-infra`) live in separate repositories.

## Coding Conventions
- **API Router Functions**: Name the request body parameter `payload`.
- **Docstrings**: When adding or editing Python docstrings, follow `.github/instructions/docstring-guidelines.instructions.md`.

## Git Workflow

- **Branch protection**: Keep direct pushes to main available. Do not propose or enable mandatory PRs or required status checks unless Kyo explicitly reopens [the branch protection decision](references/FIX-2026-12-13-main-branch-rules.md).
- **Branches**: Use feature branches for new features and bug fixes (e.g., `feature/location-settings`). Docs, README, and other non-code edits go directly on `main`.
- **Commit Messages**: Write clear, imperative English sentences in sentence case (e.g., `Add location settings feature`).

## References
Load these only when relevant to the task:
- **System boundaries (`line-bot` vs `weamind-data`)**: read `docs/Architecture.md`.
- **Codebase module internals**: read `docs/Architecture-Code.md`.
- **Writing or modifying tests and fixtures**: read `.github/instructions/testing-guidelines.instructions.md`.
- **Finding a task-specific workflow prompt**: start at `.github/prompts/index.md`. After adding/removing a prompt or changing its `description:`, run `make update-prompt-index` and commit the updated index.
- **Drafting CHANGELOG or releasing a version**: follow `.github/prompts/release.prompt.md` (includes the required CHANGELOG approval gate).
- **Project shortcuts and scripts**: inspect `Makefile`.
- **Product background (internal only)**: read `prd/` when product specs are needed.
- **Historical task history**: `docs/Todo.md` is historical context only; active tracking uses GitHub Issues below.

## Scheduled Maintenance
- `~/Code/agent-scheduler` runs the `weamind-maintenance-codex` job every Saturday 02:00 (Asia/Taipei). It executes `.github/prompts/github-maintenance.prompt.md` unattended in this repo and may merge PRs, push commits, and rerun workflows.
- Before moving, renaming, or restructuring `github-maintenance.prompt.md`, check that the job still works; the job lives in another repository, so confirm with the user before changing it.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues for `kyomind/WeaMind`. See `docs/agents/issue-tracker.md`.

### Triage labels

Use the five default triage labels. See `docs/agents/triage-labels.md`.

### Domain docs

Use a single-context layout: root `GLOSSARY.md` and `docs/adr/`. See `docs/agents/domain.md`.

## Core Development Commands
Before running commands, follow `.github/instructions/tool-usage.instructions.md`.

**Important**: This project uses `uv` for package and virtual environment management. Always prefix Python commands with `uv run`.

- Tests (includes terminal and `coverage.xml` coverage by default via `pyproject.toml`): `uv run pytest`
- HTML coverage report (only when needed): `uv run pytest --cov-report=html`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`
- Type check: `uv run pyright .`

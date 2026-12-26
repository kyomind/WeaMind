# WeaMind Coding Agent Instructions

This repo owns the FastAPI `line-bot` service. Weather ETL (`wea-data`, called `weamind-data` in the architecture docs) and Kubernetes deployment (`weamind-infra`) live in separate repositories.

Before running commands, follow `.github/instructions/tool-usage.instructions.md`. Use `uv` for packages and virtual environments; prefix all Python commands with `uv run`.

## Coding Conventions
- **API Router Functions**: Name the request body parameter `payload`.
- **Docstrings**: When adding or editing Python docstrings, follow `.github/instructions/docstring-guidelines.instructions.md`.

## Git Workflow

- **Branch protection**: Keep direct pushes to main available. Do not propose or enable mandatory PRs or required status checks unless Kyo explicitly reopens [the branch protection decision](references/FIX-2026-12-13-main-branch-rules.md).
- **Branches**: Use feature branches for new features and bug fixes (e.g., `feature/location-settings`). Docs, README, and other non-code edits go directly on `main`.
- **Commit Messages**: Write clear, imperative English sentences in sentence case (e.g., `Add location settings feature`).

## References
Load these only when relevant to the task:
- **Bot and ETL responsibilities**: read `docs/Architecture.md`.
- **Codebase module internals**: read `docs/Architecture-Code.md`.
- **Writing or modifying tests and fixtures**: read `.github/instructions/testing-guidelines.instructions.md`.
- **Finding a task-specific workflow prompt**: start at `.github/prompts/index.md`. After adding/removing a prompt or changing its `description:`, run `make update-prompt-index` and commit the updated index.
- **Drafting CHANGELOG or releasing a version**: follow `.github/prompts/release.prompt.md` (includes the required CHANGELOG approval gate).
- **Project shortcuts and scripts**: inspect `Makefile`.
- **Product background (internal only)**: consult the local `prd/` directory when available.

## Agent skills
- **Issues, PR triage and specs**: follow `docs/agents/issue-tracker.md` for `kyomind/WeaMind` GitHub Issues. `docs/Todo.md` is historical only.
- **Triage labels**: use the five default triage labels in `docs/agents/triage-labels.md`.
- **Before exploring a domain**: follow `docs/agents/domain.md` for the single-context glossary (`GLOSSARY.md`) and relevant decisions (`docs/adr/`).

## Scheduled Maintenance
- `~/Code/agent-scheduler` runs the `weamind-maintenance-codex` job on the schedule in its `jobs.toml`. It executes `.github/prompts/github-maintenance.prompt.md` unattended in a temporary clone of this repo and may merge PRs, push commits, and rerun workflows.
- Before moving, renaming, or restructuring `github-maintenance.prompt.md`, check that the job still works; the job lives in another repository, so confirm with the user before changing it.

## Core Development Commands

- Tests: follow `.github/instructions/testing-execution.instructions.md`. `uv run pytest` runs fast without coverage by default; run `make test-cov` or `uv run pytest --cov=app --cov-report=xml --cov-report=term-missing` when coverage reports are needed (CI passes `--cov` explicitly).
- HTML coverage report (only when needed): `uv run pytest --cov=app --cov-report=html`
- Lint: `uv run ruff check .`
- Format: `uv run ruff format .`
- Type check: `uv run pyright .`

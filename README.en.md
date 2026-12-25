[![WeaMind CI](https://github.com/kyomind/WeaMind/actions/workflows/ci.yml/badge.svg)](https://github.com/kyomind/WeaMind/actions/workflows/ci.yml)
[![CodeQL](https://github.com/kyomind/WeaMind/actions/workflows/codeql.yml/badge.svg)](https://github.com/kyomind/WeaMind/security/code-scanning)
[![codecov](https://codecov.io/gh/kyomind/WeaMind/branch/main/graph/badge.svg)](https://codecov.io/gh/kyomind/WeaMind)
[![SonarCloud](https://sonarcloud.io/api/project_badges/measure?project=kyomind_WeaMind&metric=sqale_rating)](https://sonarcloud.io/summary/overall?id=kyomind_WeaMind)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Checked with pyright](https://microsoft.github.io/pyright/img/pyright_badge.svg)](https://microsoft.github.io/pyright/)
[![uv](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/uv/main/assets/badge/v0.json)](https://github.com/astral-sh/uv)

# WeaMind

> A production-grade LINE chatbot for real-time Taiwan weather queries, built with FastAPI.

| 📖 中文版 | 📚 Wiki | 🚀 K8s Deployment | 📝 Blog Series |
| --- | --- | --- | --- |
| [README.md](README.md) | [WeaMind Wiki](https://kyomind.github.io/WeaMind/wiki/) | [weamind-infra](https://github.com/kyomind/weamind-infra) | [Posts](https://blog.kyomind.tw/weamind-series/) |

## Features

- **Smart Text Search** — Type any district name (e.g. `大安區`, `中壢`) and get instant results; no menus needed.
- **Saved Locations** — Set a home and work address for one-tap weather lookups.
- **Recent Queries** — Quickly revisit any of your last 5 searched locations.
- **Map Query** — Tap anywhere on a map to check the weather — not just your current location.
- **Weather Map** — Tap `天氣地圖` in the menu to open the [web map](https://k8s.kyomind.tw/map/) in your external browser, browse precipitation forecasts by county and township, and pin locations.

---

## Engineering Highlights

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/weamind-architecture-dark.png">
  <img alt="WeaMind Architecture" src="docs/weamind-architecture.png">
</picture>

[HTML version](https://kyomind.github.io/WeaMind/)

### Fast ACK Webhook Architecture
- **Sub-50ms acknowledgement** (measured ~15–30ms in production): validates and responds to LINE Platform immediately on receipt, preventing platform-side retries.
- **End-to-end reply under 2 seconds**: request flows through fast ACK → background task → push reply.
- **Non-blocking design**: all business logic runs in FastAPI `BackgroundTasks`, keeping the webhook handler free.

### Redis Distributed Lock
- **2-second deduplication window**: drops repeated processing from rapid button taps.
- **Graceful degradation**: core functionality stays available when Redis is down.
- **Selective locking**: locks apply only to button actions; free-text queries are never blocked.

### Domain-Driven Design (DDD) Architecture
- **Four domain modules**: `core` (infrastructure), `user`, `line` (LINE Bot), `weather` — each with a clear bounded context.
- **Layered separation**: modules separate routing, service logic, and data models according to their responsibilities (e.g., `router.py`, `service.py`, `models.py`, and domain-specific helpers).

### Test Suite
- **Full module coverage**: mirrors `app/` across `core`, `line`, `weather`, and `user` (see the Codecov badge above for live coverage).
- **Fully isolated tests**: each test gets a fresh in-memory SQLite database via pytest fixtures — no shared state.
- **Codecov on every PR**: coverage diffs are reported automatically, catching regressions before merge.

### Modern Toolchain
- **uv**: one tool for packages and virtual environments; everything runs via `uv run`.
- **Ruff**: a single tool replacing Pylint, Black, and isort.
- **Pyright**: strict static type checking with 100% type hint coverage.
- **pre-commit hooks**: linting and formatting enforced at commit time.
- **Security scanning**: Bandit, pip-audit, and detect-secrets cover static analysis, CVE checks, and secret detection.

### CI/CD Pipeline
- **Full quality gate on every push**: Ruff → Pyright → Bandit → pip-audit → pytest + Codecov.
- **Image build and publishing**: after CI succeeds on `main`, the multi-arch `latest` image is published to [GHCR](https://github.com/kyomind/WeaMind/pkgs/container/weamind); release workflows publish semantic version tags such as `1.2.2`, `1.2`, and `1`.
- **Triple security scanning**: main CI pipeline + CodeQL + SonarCloud.
- **Release-driven CD flow**: follows [Semantic Versioning](https://semver.org/); release tags publish versioned images and automatically open a version update PR against [weamind-infra](https://github.com/kyomind/weamind-infra), completing the app repo's delivery responsibilities in CD.

## Project Structure

| Directory | Purpose |
| --- | --- |
| `app/` | FastAPI application (`core`, `line`, `user`, `weather`) |
| `tests/` | pytest unit tests mirroring `app/` |
| `migrations/` | Alembic database migration scripts |
| `static/` | LIFF web assets and Taiwan administrative division data |
| `redis/` | Production Redis ACL template and notes |
| `scripts/` | Operational, release, and Rich Menu management scripts |
| `docs/` | Architecture docs, Rich Menu specs, and project notes |

- **Run tests**: `uv run pytest`
- **Deployment**: Production runs on Kubernetes; see [weamind-infra](https://github.com/kyomind/weamind-infra) for cluster manifests and deployment configuration.

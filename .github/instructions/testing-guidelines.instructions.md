---
applyTo: 'tests/**/*.py'
---

# WeaMind Testing Guidelines Index

This file serves as an index for WeaMind testing guidelines. The guidelines have been split into specialized instruction files for better organization and targeted application.

## Instruction Files

### 🔧 testing-fixtures.instructions.md
- **Path**: `.github/instructions/testing-fixtures.instructions.md`
- **Apply to**: `tests/**/conftest.py`
- **Content**: Pytest fixtures naming conventions, organization, and performance considerations
- **Use cases**: When creating or modifying fixture files

### 🧪 testing-functions.instructions.md
- **Path**: `.github/instructions/testing-functions.instructions.md`
- **Apply to**: `tests/**/test_*.py`
- **Content**: Test function structure, naming patterns, assertions, mocking, and parameterized testing
- **Use cases**: When writing or modifying test functions

### 🏃 testing-execution.instructions.md
- **Path**: `.github/instructions/testing-execution.instructions.md`
- **Apply to**: `tests/**/*.py`
- **Content**: Test execution and output-focusing guidelines aligned with `.github/instructions/tool-usage.instructions.md`
- **Use cases**: When executing or debugging tests

## File Location Guide
All testing instruction files live under `.github/instructions/testing-*.instructions.md`. Use dedicated file-reading tools or `rg` per `.github/instructions/tool-usage.instructions.md`.

## Core Testing Principles
- Mirror `app/` directory structure in `tests/`
- Fixtures: verb prefix for helpers, noun for objects
- Variables: use descriptive names, avoid generic terms
- Assertions: status code first, then content validation
- Add `# noqa: S101` for assert statements

## Priority Coverage Areas
1. **Service Layer**: Core business logic
2. **API Endpoints**: All HTTP interfaces
3. **Model Validation**: Data validation logic
4. **Error Handling**: Exception scenarios

## Coverage Analysis Guidelines
Follow `.github/instructions/tool-usage.instructions.md` when inspecting or generating coverage:
1. **Treat existing reports as historical evidence**: Do not trust `coverage.xml` or `coverage_html_report/index.html` until freshness is verified.
2. **Coverage via pytest**: `uv run pytest` runs without coverage by default for fast local feedback; run `make test-cov` or `uv run pytest --cov=app --cov-report=xml --cov-report=term-missing` when coverage reports are needed (CI passes these flags explicitly).
3. **HTML coverage (only when needed)**: Run `uv run pytest --cov=app --cov-report=html --tb=short` (or scope to specific test paths to keep output focused).
4. **Confirm full results**: Check the final exit status; if output is truncated, retrieve the saved output or narrow the test target before drawing conclusions.

---

*Note: These guidelines follow pytest best practices and WeaMind project coding standards.*

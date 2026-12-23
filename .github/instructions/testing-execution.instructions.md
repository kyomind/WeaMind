---
applyTo: 'tests/**/*.py'
---

# Test Execution Guidelines

Follow `.github/instructions/tool-usage.instructions.md` when running tests.

## Tool Selection
- Use the tools available in the current agent runtime; do not assume VS Code-specific tools exist.
- If the active runtime provides integrated test tools, you may use them; otherwise run tests via `uv run pytest`.

## Focused CLI Execution
Keep output focused and verify the final exit status:

```bash
# Run a specific test file
uv run pytest tests/specific_test.py --tb=short

# Run a specific test function
uv run pytest tests/specific_test.py -k test_function --tb=short

# Run the full test suite (fast default without coverage)
uv run pytest

# Run the full test suite with coverage (same flags as CI)
uv run pytest --cov=app --cov-report=xml --cov-report=term-missing
```

## Handling Long Runs and Truncated Output
- Allow sufficient time for test commands to finish and confirm the final exit status; partial output is not success.
- If output is truncated, retrieve the saved output or narrow the pytest target instead of guessing results.
- Treat existing `coverage.xml` or HTML reports as historical evidence until their freshness is verified.

## Avoid Ineffective Retries
If a test command produces no actionable output or fails due to environment limits:
- Do not repeat the same command blindly.
- Report what was attempted, what failed or was truncated, and what checks could not run.

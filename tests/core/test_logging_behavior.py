"""
Behavior tests for app.core.config.setup_logging using real emitted log output.

Each case runs setup_logging in-process with fake settings, a temporary logs directory,
and a captured stdout stream, while snapshotting and restoring all touched loggers so
pytest's logging state remains isolated.
"""

import io
import logging
import sys
from pathlib import Path
from typing import NamedTuple

import httpx
import pytest

from app.core import config

# Fake values only; nothing here is a real credential or endpoint.
FAKE_TOKEN = "fake-token-for-logging-test"  # noqa: S105
FAKE_REQUEST_URL = "https://fake-line.invalid/verify"
APP_MESSAGE = "application info message still emitted"
UVICORN_MESSAGE = "uvicorn operational message"
UVICORN_ACCESS_MESSAGE = "uvicorn access message"

_TRACKED_LOGGERS = (
    "",
    "sqlalchemy.engine",
    "httpx",
    "httpcore",
    "uvicorn",
    "uvicorn.access",
    "app.test",
    "app.core.config",
)


class ProbeResult(NamedTuple):
    """Observable outcome of one setup_logging run."""

    console_output: str
    file_output: str
    root_level: int
    httpx_level: int
    httpcore_level: int


def run_logging_probe(
    monkeypatch: pytest.MonkeyPatch, base_dir: Path, env: str, debug: bool
) -> ProbeResult:
    """
    Run setup_logging in-process with isolated logging state and collect emitted output.

    Args:
        monkeypatch: Pytest monkeypatch fixture for restoring config and stdout.
        base_dir: Temporary directory used as the application base (logs go to base_dir/logs).
        env: Fake ENV setting for the probe.
        debug: Fake DEBUG setting for the probe.

    Returns:
        Console output, log file content, and resulting logger thresholds.
    """
    saved_state: dict[str, tuple[int, list[logging.Handler], bool, bool]] = {}
    for name in _TRACKED_LOGGERS:
        logger = logging.getLogger(name)
        saved_state[name] = (logger.level, list(logger.handlers), logger.propagate, logger.disabled)

    fake_settings = config.Settings(
        _env_file=None,  # type: ignore[call-arg]
        ENV=env,
        DEBUG=debug,
        POSTGRES_USER="test_user",
        POSTGRES_PASSWORD="test_password",  # noqa: S105
        POSTGRES_HOST="localhost",
        POSTGRES_DB="test_db",
        LINE_CHANNEL_SECRET="TEST_SECRET",  # noqa: S105
        LINE_CHANNEL_ACCESS_TOKEN="TEST_ACCESS_TOKEN",  # noqa: S105
        BASE_URL="https://example.test",
    )
    console_stream = io.StringIO()
    monkeypatch.setattr(config, "BASE_DIR", base_dir)
    monkeypatch.setattr(config, "settings", fake_settings)
    monkeypatch.setattr(sys, "stdout", console_stream)

    try:
        for name in _TRACKED_LOGGERS:
            logger = logging.getLogger(name)
            logger.handlers.clear()
            logger.setLevel(logging.NOTSET)
            logger.propagate = True
            logger.disabled = False

        config.setup_logging()

        def _transport_handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={})

        with httpx.Client(transport=httpx.MockTransport(_transport_handler)) as client:
            client.get(FAKE_REQUEST_URL, params={"access_token": FAKE_TOKEN})

        logging.getLogger("app.test").info(APP_MESSAGE)
        logging.getLogger("uvicorn").info(UVICORN_MESSAGE)
        logging.getLogger("uvicorn.access").info(UVICORN_ACCESS_MESSAGE)

        for name in _TRACKED_LOGGERS:
            for log_handler in logging.getLogger(name).handlers:
                log_handler.flush()

        root_level = logging.getLogger().level
        httpx_level = logging.getLogger("httpx").level
        httpcore_level = logging.getLogger("httpcore").level
        console_output = console_stream.getvalue()
        file_output = (base_dir / "logs" / "app.log").read_text(encoding="utf-8")
    finally:
        closed_handlers: set[int] = set()
        for name in _TRACKED_LOGGERS:
            for log_handler in logging.getLogger(name).handlers:
                if id(log_handler) not in closed_handlers:
                    closed_handlers.add(id(log_handler))
                    log_handler.close()
        for name, (level, handlers, propagate, disabled) in saved_state.items():
            logger = logging.getLogger(name)
            logger.handlers.clear()
            logger.handlers.extend(handlers)
            logger.setLevel(level)
            logger.propagate = propagate
            logger.disabled = disabled

    return ProbeResult(
        console_output=console_output,
        file_output=file_output,
        root_level=root_level,
        httpx_level=httpx_level,
        httpcore_level=httpcore_level,
    )


@pytest.mark.parametrize(
    ("env", "debug"),
    [("production", False), ("production", True), ("development", False), ("development", True)],
)
def test_http_client_request_not_logged_to_console_or_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env: str, debug: bool
) -> None:
    """Test that a query-bearing httpx request leaks into neither console nor file output."""
    result = run_logging_probe(monkeypatch, tmp_path, env, debug)

    for output in (result.console_output, result.file_output):
        assert APP_MESSAGE in output  # noqa: S101
        assert FAKE_TOKEN not in output  # noqa: S101
        assert FAKE_REQUEST_URL not in output  # noqa: S101


@pytest.mark.parametrize(
    ("env", "debug", "expected_root_level"),
    [
        ("production", False, 20),
        ("production", True, 20),
        ("prod", True, 20),
        ("development", False, 20),
        ("development", True, 10),
        ("dev", True, 10),
    ],
)
def test_log_levels_by_environment_and_debug(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env: str, debug: bool, expected_root_level: int
) -> None:
    """Test root level follows ENV/DEBUG while HTTP client loggers stay at WARNING in all modes."""
    result = run_logging_probe(monkeypatch, tmp_path, env, debug)

    assert result.root_level == expected_root_level  # noqa: S101
    assert result.httpx_level == 30  # noqa: S101
    assert result.httpcore_level == 30  # noqa: S101


@pytest.mark.parametrize(("env", "debug"), [("production", True), ("development", False)])
def test_uvicorn_info_logs_still_reach_console_and_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, env: str, debug: bool
) -> None:
    """Test that uvicorn INFO operational logs are still emitted to console and file."""
    result = run_logging_probe(monkeypatch, tmp_path, env, debug)

    for output in (result.console_output, result.file_output):
        assert UVICORN_MESSAGE in output  # noqa: S101
        assert UVICORN_ACCESS_MESSAGE in output  # noqa: S101

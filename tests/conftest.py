"""Global test configuration and fixtures for WeaMind test suite."""

import ipaddress
import logging
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Real network access is denied by default; tests inject fakes instead. An audit hook
# sees every DNS lookup and socket connect, whichever client library makes it.
# Loopback and Unix-socket traffic stay allowed. Installed before the app is imported.
_violations: list[str] = []


def _text(value: object) -> str:
    return os.fsdecode(value) if isinstance(value, str | bytes | os.PathLike) else str(value)


def _is_local(host: object) -> bool:
    name = _text(host).partition("%")[0]
    try:
        return name == "localhost" or ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def _is_dns_lookup(host: object) -> bool:
    if host is None or _is_local(host):
        return False
    try:
        ipaddress.ip_address(_text(host).partition("%")[0])
    except ValueError:
        return True
    return False


_GUARDED_EVENTS = frozenset(("socket.connect", "socket.getaddrinfo", "socket.gethostbyname"))


def _guard(event: str, args: tuple[object, ...]) -> None:
    if event not in _GUARDED_EVENTS:
        return
    if event == "socket.connect":
        address = args[1]
        if not isinstance(address, tuple) or _is_local(address[0]):
            return  # Unix socket path or loopback
        message = f"Real network access blocked: {address!r}; inject a fake"
    elif _is_dns_lookup(args[0]):
        message = f"Real DNS lookup blocked: {args[0]!r}; inject a fake resolver"
    else:
        return
    _violations.append(message)
    raise RuntimeError(message)


sys.addaudithook(_guard)


@pytest.fixture(autouse=True)
def block_real_side_effects() -> Iterator[None]:
    """
    Fail a test that reached a real boundary, even if the code swallowed the error.

    Violations recorded earlier (imports, collection, wider-scoped fixtures) fail the
    next test instead of being discarded.
    """
    earlier = _violations[:]
    _violations.clear()
    if earlier:
        pytest.fail("Before this test:\n" + "\n".join(earlier))
    yield
    found = _violations[:]
    _violations.clear()
    if found:
        pytest.fail("\n".join(found))


# Test environment setup
os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"
os.environ["LINE_CHANNEL_SECRET"] = "TEST_SECRET"
os.environ["LINE_CHANNEL_ACCESS_TOKEN"] = "TEST_ACCESS_TOKEN"
os.environ["ENABLE_ID_TOKEN_SIGNATURE_VERIFICATION"] = "false"
os.environ["POSTGRES_USER"] = "test_user"
os.environ["POSTGRES_PASSWORD"] = "test_password"
os.environ["POSTGRES_HOST"] = "localhost"
os.environ["POSTGRES_DB"] = "test_db"
os.environ["BASE_URL"] = "https://example.test"

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.core.database import Base, engine
from app.main import app

# Avoid writing test log lines to logs/app.log on disk during the test session.
# Logging-specific tests configure their own temporary handlers explicitly.
for _logger_name in ("", "uvicorn", "uvicorn.access"):
    _logger = logging.getLogger(_logger_name)
    for _handler in list(_logger.handlers):
        if isinstance(_handler, logging.FileHandler):
            _logger.removeHandler(_handler)
            _handler.close()

Base.metadata.create_all(bind=engine)


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    """Provide a FastAPI test client with a reused lifespan/portal across the session."""
    with TestClient(app) as test_client:
        yield test_client

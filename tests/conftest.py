"""Global test configuration and fixtures for WeaMind test suite."""

import ipaddress
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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

Base.metadata.create_all(bind=engine)
# Use a module-level singleton instead of creating a new client per fixture
_client = TestClient(app)


@pytest.fixture()
def client() -> TestClient:
    """Provide a FastAPI test client."""
    return _client


# Real network access is denied by default; tests inject fakes instead. An audit hook
# sees every Python socket connect, whichever client library opens it. Loopback and
# Unix-socket connections stay allowed.
_violations: list[str] = []


def _is_local(address: object) -> bool:
    if not isinstance(address, tuple):
        return True  # Unix socket path
    host = str(address[0]).partition("%")[0]
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _guard(event: str, args: tuple[object, ...]) -> None:
    if event != "socket.connect" or _is_local(args[1]):
        return
    message = f"Real network access blocked: {args[1]!r}; inject a fake"
    _violations.append(message)
    raise RuntimeError(message)


sys.addaudithook(_guard)


@pytest.fixture(autouse=True)
def block_real_side_effects() -> Iterator[None]:
    """Fail a test that reached a real boundary, even if the code swallowed the error."""
    _violations.clear()
    yield
    if _violations:
        pytest.fail("\n".join(_violations))

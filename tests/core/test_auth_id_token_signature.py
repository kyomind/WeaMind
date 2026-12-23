"""Tests for ID Token signature and audience verification logic."""

from __future__ import annotations

import json
import time
from functools import lru_cache
from typing import Any

import httpx
import jwt
import pytest
from fastapi import HTTPException
from jwt import algorithms as jwt_algorithms

from app.core import auth as auth_module

# Skip module if cryptography is not available at runtime
try:  # pragma: no cover - environment dependent
    import importlib.util

    if importlib.util.find_spec("cryptography") is None:  # type: ignore[truthy-bool]
        raise ImportError
except Exception:  # noqa: BLE001
    pytest.skip("cryptography not installed", allow_module_level=True)


# Non-secret deterministic 2048-bit RSA test key components to avoid repeated
# prime generation during unit tests.
_TEST_RSA_E = 65537
_TEST_RSA_P = (
    (
        0xE31E502A1118E12B4949A415E6B3CBC40A12DF56C5D34FAC7C371B339842474C89D12C3015A4D0BC829CC2DD2F436DDD
        << 640
    )
    | (
        0x39EDDE6B8756B27936FEAE8383E298F4F86C30CAF1DA4BE84530E7365E2FDF24DD3A46D2819C9F773251C6CC1D2C49B4
        << 256
    )
    | 0xDC3A5411ECD90B4CF4E889F4B554D6FFE7FEB57FB1BA405C4422C0D116D65DED
)
_TEST_RSA_Q = (
    (
        0xC74ACF792A034A405AA5BA49818DC00D0B771ED6C3EAC0516B5235A6CA37E968F07F0256866CE9C5BFAFF584D2A2BEC2
        << 640
    )
    | (
        0x08262D5D31B230EAD3DB418AB354ADA44C7F9C6488677371E290619EA3D380F08F2A75333216237E03B61586033A8CF3
        << 256
    )
    | 0x711C72CB3C95D5E354BCB7427FAA660941E6DAA1D4C05D6176740C2220FC9579
)
_TEST_RSA_N = _TEST_RSA_P * _TEST_RSA_Q
_TEST_RSA_D = pow(_TEST_RSA_E, -1, (_TEST_RSA_P - 1) * (_TEST_RSA_Q - 1))
_TEST_RSA_DMP1 = _TEST_RSA_D % (_TEST_RSA_P - 1)
_TEST_RSA_DMQ1 = _TEST_RSA_D % (_TEST_RSA_Q - 1)
_TEST_RSA_IQMP = pow(_TEST_RSA_Q, -1, _TEST_RSA_P)


@lru_cache(maxsize=1)
def _rsa_keypair() -> tuple[Any, dict[str, Any]]:
    """Build and cache the deterministic 2048-bit RSA test keypair + JWK dict."""
    from cryptography.hazmat.primitives.asymmetric import rsa  # type: ignore[import-not-found]

    priv_key = rsa.RSAPrivateNumbers(
        p=_TEST_RSA_P,
        q=_TEST_RSA_Q,
        d=_TEST_RSA_D,
        dmp1=_TEST_RSA_DMP1,
        dmq1=_TEST_RSA_DMQ1,
        iqmp=_TEST_RSA_IQMP,
        public_numbers=rsa.RSAPublicNumbers(e=_TEST_RSA_E, n=_TEST_RSA_N),
    ).private_key(unsafe_skip_rsa_key_validation=True)
    jwk_dict = json.loads(jwt_algorithms.RSAAlgorithm.to_jwk(priv_key.public_key()))
    return priv_key, jwk_dict


@lru_cache(maxsize=2)
def _ec_keypair(slot: int = 0) -> tuple[Any, dict[str, Any]]:
    """Generate and cache an EC P-256 keypair + JWK dict for the test module."""
    from cryptography.hazmat.primitives.asymmetric import ec  # type: ignore[import-not-found]

    _ = slot
    priv_key = ec.generate_private_key(ec.SECP256R1())
    jwk_dict = json.loads(jwt_algorithms.ECAlgorithm.to_jwk(priv_key.public_key()))
    return priv_key, jwk_dict


def _reset_jwks_cache() -> None:
    # Reset private cache in module
    auth_module._JWKS_CACHE = None  # type: ignore[attr-defined]


def _set_sig_verify(enabled: bool) -> None:
    # Modify settings for test
    auth_module.settings.ENABLE_ID_TOKEN_SIGNATURE_VERIFICATION = enabled  # type: ignore[attr-defined]


def _set_channel_id(channel_id: str | None) -> None:
    auth_module.settings.LINE_CHANNEL_ID = channel_id  # type: ignore[attr-defined]


def _install_jwks(jwks_by_kid: dict[str, dict[str, Any]]) -> None:
    # Install in cache with fresh timestamp
    auth_module._JWKS_CACHE = (jwks_by_kid, time.time())  # type: ignore[attr-defined]


def _make_jwt(header: dict[str, Any], payload: dict[str, Any], key: Any) -> str:  # noqa: ANN401
    return jwt.encode(payload, key=key, algorithm=header["alg"], headers=header)


@pytest.mark.parametrize("alg", ["RS256", "ES256"])
def test_id_token_signature_success(alg: str) -> None:
    """Valid token passes with signature and audience check."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("1234567890")

    now = int(time.time())
    kid = "kid-1"
    if alg == "RS256":
        signing_key, base_jwk = _rsa_keypair()
    else:
        signing_key, base_jwk = _ec_keypair(0)
    jwk_dict = {**base_jwk, "kid": kid}
    _install_jwks({kid: jwk_dict})

    header = {"alg": alg, "typ": "JWT", "kid": kid}
    payload = {
        "iss": "https://access.line.me",
        "sub": "U" + "x" * 32,  # length 33
        "exp": now + 3600,
        "aud": "1234567890",
        "iat": now,
    }
    token = _make_jwt(header, payload, signing_key)

    user_id = auth_module.verify_line_id_token(token)
    assert user_id == payload["sub"]


def test_id_token_audience_mismatch() -> None:
    """Audience mismatch yields 401."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("expected-aud")

    priv_key, base_jwk = _rsa_keypair()
    kid = "kid-aud"
    _install_jwks({kid: {**base_jwk, "kid": kid}})

    token = jwt.encode(
        {
            "iss": "https://access.line.me",
            "sub": "U" + "y" * 32,
            "exp": int(time.time()) + 3600,
            "aud": "other-aud",
        },
        key=priv_key,
        algorithm="RS256",
        headers={"kid": kid},
    )
    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 401


def test_id_token_missing_kid() -> None:
    """Missing kid is rejected."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("123")
    priv_key, _ = _rsa_keypair()
    token = jwt.encode(
        {
            "iss": "https://access.line.me",
            "sub": "U" + "z" * 32,
            "exp": int(time.time()) + 3600,
            "aud": "123",
        },
        key=priv_key,
        algorithm="RS256",
        headers={},
    )
    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 401


def test_id_token_invalid_signature() -> None:
    """Token signed with a different key than JWKS public key -> invalid signature (401)."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("chan-1")

    # Key A is installed to JWKS; token is signed by Key B
    _, base_jwk_a = _ec_keypair(0)
    kid = "kid-x"
    _install_jwks({kid: {**base_jwk_a, "kid": kid}})

    priv_key_b, _ = _ec_keypair(1)

    token = jwt.encode(
        {
            "iss": "https://access.line.me",
            "sub": "U" + "s" * 32,
            "exp": int(time.time()) + 3600,
            "aud": "chan-1",
        },
        key=priv_key_b,
        algorithm="ES256",
        headers={"kid": kid},
    )

    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 401


def test_id_token_expired_signature() -> None:
    """Signed token with past exp should raise 401 (ExpiredSignatureError path)."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("chan-exp")

    priv_key, base_jwk = _rsa_keypair()
    kid = "kid-exp"
    _install_jwks({kid: {**base_jwk, "kid": kid}})

    token = jwt.encode(
        {
            "iss": "https://access.line.me",
            "sub": "U" + "e" * 32,
            "exp": int(time.time()) - 3600,  # expired well beyond 5m leeway
            "aud": "chan-exp",
        },
        key=priv_key,
        algorithm="RS256",
        headers={"kid": kid},
    )

    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 401


def test_id_token_invalid_issuer_signature() -> None:
    """Signed token with invalid issuer hits InvalidIssuerError path (401)."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("chan-iss")

    priv_key, base_jwk = _rsa_keypair()
    kid = "kid-iss"
    _install_jwks({kid: {**base_jwk, "kid": kid}})

    token = jwt.encode(
        {
            "iss": "https://invalid.issuer.example",  # wrong iss
            "sub": "U" + "i" * 32,
            "exp": int(time.time()) + 3600,
            "aud": "chan-iss",
        },
        key=priv_key,
        algorithm="RS256",
        headers={"kid": kid},
    )

    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 401


def test_unknown_kid_refresh_still_unknown(monkeypatch: pytest.MonkeyPatch) -> None:
    """kid not in cache and still not after refresh -> 401."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("chan-2")

    # Install JWKS with kid-a
    priv_key, base_jwk = _rsa_keypair()
    jwk_a = {**base_jwk, "kid": "kid-a"}
    _install_jwks({"kid-a": jwk_a})

    # Token uses kid-b which isn't present
    token = jwt.encode(
        {
            "iss": "https://access.line.me",
            "sub": "U" + "t" * 32,
            "exp": int(time.time()) + 3600,
            "aud": "chan-2",
        },
        key=priv_key,
        algorithm="RS256",
        headers={"kid": "kid-b"},
    )

    # Refresh returns same JWKS (still no kid-b)
    def _fake_load() -> dict[str, dict[str, Any]]:
        return {"kid-a": jwk_a}

    monkeypatch.setattr(auth_module, "_load_jwks_from_network", _fake_load)

    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 401


def test_refresh_network_error_uses_stale_then_unknown_kid(monkeypatch: pytest.MonkeyPatch) -> None:
    """On refresh network error, stale cache is used but unknown kid still yields 401."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("chan-3")

    priv_key, base_jwk = _rsa_keypair()
    jwk_a = {**base_jwk, "kid": "kid-a"}
    _install_jwks({"kid-a": jwk_a})

    token = jwt.encode(
        {
            "iss": "https://access.line.me",
            "sub": "U" + "u" * 32,
            "exp": int(time.time()) + 3600,
            "aud": "chan-3",
        },
        key=priv_key,
        algorithm="RS256",
        headers={"kid": "kid-b"},
    )

    def _raise_request_error() -> dict[str, dict[str, Any]]:  # type: ignore[return-type]
        raise httpx.RequestError("boom")

    monkeypatch.setattr(auth_module, "_load_jwks_from_network", _raise_request_error)

    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 401


def test_invalid_jwks_raises_503(monkeypatch: pytest.MonkeyPatch) -> None:
    """Invalid JWKS response (non-network error) should yield 503."""
    _reset_jwks_cache()
    _set_sig_verify(True)
    _set_channel_id("chan-4")

    priv_key, base_jwk = _rsa_keypair()
    jwk_a = {**base_jwk, "kid": "kid-a"}
    _install_jwks({"kid-a": jwk_a})

    token = jwt.encode(
        {
            "iss": "https://access.line.me",
            "sub": "U" + "v" * 32,
            "exp": int(time.time()) + 3600,
            "aud": "chan-4",
        },
        key=priv_key,
        algorithm="RS256",
        headers={"kid": "kid-b"},
    )

    def _raise_value_error() -> dict[str, dict[str, Any]]:  # type: ignore[return-type]
        raise ValueError("invalid jwks payload")

    monkeypatch.setattr(auth_module, "_load_jwks_from_network", _raise_value_error)

    with pytest.raises(HTTPException) as exc:
        auth_module.verify_line_id_token(token)
    assert exc.value.status_code == 503

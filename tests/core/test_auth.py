"""Test authentication utilities."""

from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

import httpx
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

from app.core import auth as auth_module
from app.core.auth import (
    get_current_line_user_id_from_access_token,
    verify_line_access_token,
)


@pytest.fixture
def line_login_channel_id(monkeypatch: pytest.MonkeyPatch) -> str:
    """Configure the fake expected LINE Login channel and restore settings at teardown."""
    channel_id = "test_client_id"
    monkeypatch.setattr(auth_module.settings, "LINE_CHANNEL_ID", channel_id)
    return channel_id


class TestVerifyLineAccessToken:
    """Test LINE Access Token verification."""

    @pytest.mark.asyncio
    async def test_verify_line_access_token_success(self, line_login_channel_id: str) -> None:
        """Test successful LINE Access Token verification."""
        access_token = "test_access_token"
        line_user_id = str(uuid4())

        # Mock verify response
        verify_response_mock = Mock()
        verify_response_mock.status_code = 200
        verify_response_mock.json.return_value = {
            "client_id": line_login_channel_id,
            "expires_in": 3600,
        }

        # Mock profile response
        profile_response_mock = Mock()
        profile_response_mock.status_code = 200
        profile_response_mock.json.return_value = {"userId": line_user_id}

        with patch("httpx.AsyncClient") as mock_client:
            mock_client_instance = AsyncMock()
            mock_client.return_value.__aenter__.return_value = mock_client_instance
            mock_client_instance.get.side_effect = [verify_response_mock, profile_response_mock]

            result = await verify_line_access_token(access_token)

            assert result == line_user_id

            assert mock_client_instance.get.call_count == 2

    @pytest.mark.asyncio
    async def test_verify_line_access_token_verify_failed(self, line_login_channel_id: str) -> None:
        """Test LINE Access Token verification when verify API fails."""
        access_token = "invalid_token"

        verify_response_mock = Mock()
        verify_response_mock.status_code = 401

        with patch("httpx.AsyncClient") as mock_client:
            mock_client_instance = AsyncMock()
            mock_client.return_value.__aenter__.return_value = mock_client_instance
            mock_client_instance.get.return_value = verify_response_mock

            with pytest.raises(HTTPException) as exc_info:
                await verify_line_access_token(access_token)

            assert exc_info.value.status_code == 401
            assert "Invalid LINE Access Token" in exc_info.value.detail

    @pytest.mark.asyncio
    async def test_verify_line_access_token_no_client_id(self, line_login_channel_id: str) -> None:
        """Test LINE Access Token verification when response has no client_id."""
        access_token = "test_access_token"

        verify_response_mock = Mock()
        verify_response_mock.status_code = 200
        verify_response_mock.json.return_value = {"expires_in": 3600}  # No client_id

        with patch("httpx.AsyncClient") as mock_client:
            mock_client_instance = AsyncMock()
            mock_client.return_value.__aenter__.return_value = mock_client_instance
            mock_client_instance.get.return_value = verify_response_mock

            with pytest.raises(HTTPException) as exc_info:
                await verify_line_access_token(access_token)

            assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_verify_line_access_token_expired(self, line_login_channel_id: str) -> None:
        """Test LINE Access Token verification when token is expired."""
        access_token = "expired_token"

        verify_response_mock = Mock()
        verify_response_mock.status_code = 200
        verify_response_mock.json.return_value = {
            "client_id": line_login_channel_id,
            "expires_in": 0,  # Expired
        }

        with patch("httpx.AsyncClient") as mock_client:
            mock_client_instance = AsyncMock()
            mock_client.return_value.__aenter__.return_value = mock_client_instance
            mock_client_instance.get.return_value = verify_response_mock

            with pytest.raises(HTTPException) as exc_info:
                await verify_line_access_token(access_token)

            assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_verify_line_access_token_profile_failed(
        self, line_login_channel_id: str
    ) -> None:
        """Test LINE Access Token verification when profile API fails."""
        access_token = "test_access_token"

        verify_response_mock = Mock()
        verify_response_mock.status_code = 200
        verify_response_mock.json.return_value = {
            "client_id": line_login_channel_id,
            "expires_in": 3600,
        }

        profile_response_mock = Mock()
        profile_response_mock.status_code = 401

        with patch("httpx.AsyncClient") as mock_client:
            mock_client_instance = AsyncMock()
            mock_client.return_value.__aenter__.return_value = mock_client_instance
            mock_client_instance.get.side_effect = [verify_response_mock, profile_response_mock]

            with pytest.raises(HTTPException) as exc_info:
                await verify_line_access_token(access_token)

            assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_verify_line_access_token_no_user_id(self, line_login_channel_id: str) -> None:
        """Test LINE Access Token verification when profile has no userId."""
        access_token = "test_access_token"

        verify_response_mock = Mock()
        verify_response_mock.status_code = 200
        verify_response_mock.json.return_value = {
            "client_id": line_login_channel_id,
            "expires_in": 3600,
        }

        profile_response_mock = Mock()
        profile_response_mock.status_code = 200
        profile_response_mock.json.return_value = {}  # No userId

        with patch("httpx.AsyncClient") as mock_client:
            mock_client_instance = AsyncMock()
            mock_client.return_value.__aenter__.return_value = mock_client_instance
            mock_client_instance.get.side_effect = [verify_response_mock, profile_response_mock]

            with pytest.raises(HTTPException) as exc_info:
                await verify_line_access_token(access_token)

            assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_verify_line_access_token_network_error(self, line_login_channel_id: str) -> None:
        """Test LINE Access Token verification with network error."""
        access_token = "test_access_token"

        with patch("httpx.AsyncClient") as mock_client:
            mock_client_instance = AsyncMock()
            mock_client.return_value.__aenter__.return_value = mock_client_instance
            mock_client_instance.get.side_effect = httpx.RequestError("Network error")

            with pytest.raises(HTTPException) as exc_info:
                await verify_line_access_token(access_token)

            assert exc_info.value.status_code == 503
            assert "network error" in exc_info.value.detail


class TestAuthDependencies:
    """Test FastAPI authentication dependencies."""

    @pytest.mark.asyncio
    async def test_get_current_line_user_id_from_access_token(self) -> None:
        """Test get current LINE user ID from access token dependency."""
        line_user_id = str(uuid4())
        token = HTTPAuthorizationCredentials(scheme="Bearer", credentials="test_token")

        with patch("app.core.auth.verify_line_access_token") as mock_verify:
            mock_verify.return_value = line_user_id

            result = await get_current_line_user_id_from_access_token(token)

            assert result == line_user_id
            mock_verify.assert_called_once_with("test_token")

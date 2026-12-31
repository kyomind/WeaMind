"""
Authentication utilities.

This module verifies LINE Access Tokens for LIFF requests:
- Access Token verification via the LINE Platform API
- Channel binding check, so a token issued to another channel is rejected

Notes:
- `LINE_CHANNEL_ID` must be set to the LINE Login channel that issues the tokens.
"""

import logging
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import settings

logger = logging.getLogger(__name__)


class _AccessTokenRejectedError(Exception):
    """
    Raised when LINE rejects an access token or returns unusable data.

    Only fixed, credential-free reasons are used as the message, so it is safe to log.
    """


async def verify_line_access_token(access_token: str) -> str:
    """
    Verify LINE Access Token using LINE Platform API and extract LINE user ID.

    Args:
        access_token: LINE Access Token from LIFF

    Returns:
        LINE user ID

    Raises:
        HTTPException: 500 if `LINE_CHANNEL_ID` is not configured, 503 on network errors,
            401 if the token is invalid or was not issued to the configured channel
    """
    # Fail closed in every mode when the expected channel is unknown. This guard sits outside
    # the try block so the broad handler below can never remap a server misconfiguration to 401.
    expected_channel_id = (settings.LINE_CHANNEL_ID or "").strip()
    if not expected_channel_id:
        logger.error("LINE_CHANNEL_ID is not configured; cannot verify LINE Access Token")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Server configuration error: LINE Login channel is not configured",
        )

    try:
        # Verify access token using LINE Platform API
        async with httpx.AsyncClient() as client:
            verify_response = await client.get(
                "https://api.line.me/oauth2/v2.1/verify",
                params={"access_token": access_token},
                timeout=10.0,
            )

            if verify_response.status_code != 200:
                logger.warning(f"Token verification failed: {verify_response.status_code}")
                raise _AccessTokenRejectedError("LINE verify endpoint rejected the token")

            verify_data = verify_response.json()

            # The token must have been issued to our LINE Login (LIFF) channel
            if verify_data.get("client_id") != expected_channel_id:
                raise _AccessTokenRejectedError("Token was not issued to the configured channel")

            expires_in = verify_data.get("expires_in", 0)
            if expires_in <= 0:
                raise _AccessTokenRejectedError("Token expired")

            logger.info(f"Access token verified successfully, expires in: {expires_in} seconds")

        # Get user profile using the access token
        async with httpx.AsyncClient() as client:
            profile_response = await client.get(
                "https://api.line.me/v2/profile",
                headers={"Authorization": f"Bearer {access_token}"},
                timeout=10.0,
            )

            if profile_response.status_code != 200:
                logger.warning(f"Profile retrieval failed: {profile_response.status_code}")
                raise _AccessTokenRejectedError("LINE profile endpoint rejected the token")

            profile_data = profile_response.json()
            line_user_id = profile_data.get("userId")

            if not line_user_id:
                raise _AccessTokenRejectedError("Profile response has no user ID")

            logger.info("Access token verified successfully")
            return line_user_id

    # The handlers below deliberately avoid exception strings, request URLs and exc_info: httpx
    # errors and parsing errors may embed the access token, which must never reach logs or clients.
    except httpx.RequestError:
        logger.warning("Network error during LINE Access Token verification")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to verify token due to network error",
        ) from None
    except _AccessTokenRejectedError as e:
        logger.warning("LINE Access Token rejected: %s", e)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid LINE Access Token",
        ) from None
    except Exception:  # noqa: BLE001
        logger.warning("LINE Access Token verification failed on unexpected response data")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid LINE Access Token",
        ) from None


security = HTTPBearer()


async def get_current_line_user_id_from_access_token(
    token: Annotated[HTTPAuthorizationCredentials, Depends(security)],
) -> str:
    """
    Dependency to get current LINE user ID from Bearer Access token.

    Args:
        token: HTTP Bearer token (LINE Access Token)

    Returns:
        LINE user ID
    """
    return await verify_line_access_token(token.credentials)

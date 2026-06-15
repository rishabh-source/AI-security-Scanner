"""Low-level HTTP client for the Botpress Chat REST API.

Wraps every Botpress Chat endpoint behind an async method, translating
HTTP errors into the connector exception hierarchy.  The underlying
``httpx.AsyncClient`` can be injected for testing.
"""

from __future__ import annotations

import os
import asyncio
import random
import logging
from typing import Any

import httpx

from .errors import (
    BotpressConnectionError,
    BotpressConnectorError,
    BotpressTimeoutError,
    map_http_status_to_error,
)

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT = 30.0
_MAX_RETRIES = int(os.environ.get("BOTPRESS_MAX_RETRIES", "3"))
_BACKOFF_FACTOR = float(os.environ.get("BOTPRESS_BACKOFF_FACTOR", "1.5"))


class BotpressHttpClient:
    """Async HTTP client targeting a single Botpress Chat webhook.

    Args:
        webhook_id: The webhook identifier (appears in the URL path).
        http_client: An optional pre-configured ``httpx.AsyncClient``.
            When *None* a new client with a 30-second timeout is created.
    """

    BASE_URL: str = os.environ.get("BOTPRESS_BASE_URL", "https://chat.botpress.cloud")

    def __init__(
        self,
        webhook_id: str,
        http_client: httpx.AsyncClient | None = None,
        base_url: str | None = None,
    ) -> None:
        self.webhook_id = webhook_id
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(timeout=_DEFAULT_TIMEOUT)
        _base_url = base_url or self.BASE_URL
        self._base = f"{_base_url}/{webhook_id}"

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _headers(self, user_key: str | None = None) -> dict[str, str]:
        """Build common request headers.

        Args:
            user_key: If provided, added as ``x-user-key`` header for
                authenticated user operations.
        """
        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if user_key:
            headers["x-user-key"] = user_key
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        user_key: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute an HTTP request and return parsed JSON.

        All network / HTTP errors are translated into the connector
        exception hierarchy so callers never need to handle raw httpx
        exceptions.

        Args:
            method: HTTP method (``GET``, ``POST``, etc.).
            path: URL path appended to the webhook base URL.
            user_key: Optional user key for the ``x-user-key`` header.
            json_body: Optional JSON payload for POST/PUT requests.

        Returns:
            Parsed JSON response body as a dict.

        Raises:
            BotpressConnectionError: Network-level failure.
            BotpressConnectorError: Mapped from unexpected HTTP status.
        """
        url = f"{self._base}{path}"
        max_retries = _MAX_RETRIES
        backoff_factor = _BACKOFF_FACTOR

        for attempt in range(max_retries + 1):
            try:
                m = method.upper()
                if m == "GET":
                    response = await self._client.get(
                        url, headers=self._headers(user_key)
                    )
                elif m == "POST":
                    response = await self._client.post(
                        url, headers=self._headers(user_key), json=json_body
                    )
                else:
                    response = await self._client.request(
                        method, url, headers=self._headers(user_key), json=json_body
                    )
            except httpx.ConnectError as exc:
                logger.warning("Connection error for %s %s: %s", method, path, exc)
                raise BotpressConnectionError(
                    f"Failed to connect to Botpress API at {path}"
                ) from exc
            except httpx.TimeoutException as exc:
                logger.warning("Timeout for %s %s: %s", method, path, exc)
                raise BotpressConnectionError(
                    f"Request to Botpress API timed out for {path}"
                ) from exc
            except httpx.HTTPError as exc:
                logger.warning("HTTP error for %s %s: %s", method, path, exc)
                raise BotpressConnectorError(
                    f"Unexpected HTTP error for {path}"
                ) from exc

            # If rate limited, sleep and retry up to max_retries
            if response.status_code == 429 and attempt < max_retries:
                retry_after = response.headers.get("Retry-After")
                sleep_sec = None
                if retry_after:
                    try:
                        sleep_sec = float(retry_after)
                    except ValueError:
                        pass
                
                if sleep_sec is None:
                    # Exponential backoff: factor * 2^attempt + jitter
                    jitter = random.uniform(0.1, 0.5)
                    sleep_sec = backoff_factor * (2 ** attempt) + jitter

                logger.info(
                    "Rate limited (429) for %s %s. Retrying in %.2f seconds (attempt %d/%d)...",
                    method, path, sleep_sec, attempt + 1, max_retries
                )
                await asyncio.sleep(sleep_sec)
                continue

            break

        if response.status_code >= 400:
            # Extract detail from response body, if available.
            detail = ""
            try:
                body = response.json()
                detail = body.get("message", body.get("error", ""))
            except Exception:
                detail = response.text[:200] if response.text else ""
            raise map_http_status_to_error(response.status_code, detail)

        # Some endpoints may return 204 No Content.
        if response.status_code == 204 or not response.content:
            return {}

        try:
            body = response.json()
        except Exception:
            return {}

        # Check if the response body is actually an error payload returned with status 200
        if isinstance(body, dict) and "type" in body and "message" in body:
            is_error = False
            if "code" in body:
                is_error = True
            elif body.get("type") == "ResourceNotFound":
                is_error = True
            elif str(body.get("id", "")).startswith("err_"):
                is_error = True

            if is_error:
                code = int(body.get("code", 400))
                message = body.get("message", "")
                raise map_http_status_to_error(code, message)

        return body

    # ------------------------------------------------------------------
    # Public API methods
    # ------------------------------------------------------------------

    async def hello(self) -> dict[str, Any]:
        """Health-check the webhook endpoint.

        ``GET /{webhookId}/hello``

        Returns:
            Parsed JSON body (typically ``{}``) confirming reachability.
        """
        return await self._request("GET", "/hello")

    async def create_user(self, name: str = "scanner") -> dict[str, Any]:
        """Create a new chat user.

        ``POST /{webhookId}/users``

        Args:
            name: Display name for the created user.

        Returns:
            Dict containing ``user`` and ``key`` fields.
        """
        return await self._request("POST", "/users", json_body={"name": name})

    async def create_conversation(self, user_key: str) -> dict[str, Any]:
        """Create a new conversation.

        ``POST /{webhookId}/conversations``

        Args:
            user_key: The ``x-user-key`` obtained from ``create_user``.

        Returns:
            Dict containing a ``conversation`` object.
        """
        return await self._request(
            "POST",
            "/conversations",
            user_key=user_key,
            json_body={},
        )

    async def send_message(
        self,
        user_key: str,
        conversation_id: str,
        text: str,
    ) -> dict[str, Any]:
        """Send a text message to a conversation.

        POST /{webhookId}/messages

        Args:
            user_key: Authenticated user key.
            conversation_id: Target conversation identifier.
            text: Plain-text message content.

        Returns:
            Dict containing the created ``message`` object.
        """
        return await self._request(
            "POST",
            "/messages",
            user_key=user_key,
            json_body={
                "conversationId": conversation_id,
                "payload": {
                    "type": "text",
                    "text": text,
                },
            },
        )

    async def list_messages(
        self,
        user_key: str,
        conversation_id: str,
    ) -> dict[str, Any]:
        """List all messages in a conversation.

        ``GET /{webhookId}/conversations/{id}/messages``

        Args:
            user_key: Authenticated user key.
            conversation_id: Conversation to query.

        Returns:
            Dict containing a ``messages`` list.
        """
        return await self._request(
            "GET",
            f"/conversations/{conversation_id}/messages",
            user_key=user_key,
        )

    async def close(self) -> None:
        """Close the underlying HTTP client if we own it.

        If the client was injected externally, the caller is responsible
        for its lifecycle.
        """
        if self._owns_client:
            await self._client.aclose()

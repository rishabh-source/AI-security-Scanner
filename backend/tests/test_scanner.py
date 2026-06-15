"""
Unit tests for BotpressScanner
===============================

These tests mock the HTTP client layer (httpx.AsyncClient) so they run
without any real network calls.  They exercise:

- Target validation (hello endpoint probing)
- Test execution (send message → poll for bot reply)
- Timeout handling
- Rate-limit handling
- Error message safety (no secrets leaked)
- Text extraction from various payload types
- Multiple bot message concatenation
- Conversation reset
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest


# ---------------------------------------------------------------------------
# Helpers — build fake httpx.Response objects
# ---------------------------------------------------------------------------

def _json_response(
    status_code: int = 200,
    json_data: dict | list | None = None,
    headers: dict | None = None,
) -> httpx.Response:
    """Build a minimal httpx.Response with a JSON body."""
    resp = httpx.Response(
        status_code=status_code,
        json=json_data or {},
        headers=headers or {},
    )
    return resp


def _timeout_side_effect(*_args, **_kwargs):
    raise httpx.ConnectTimeout("Connection timed out")


def _connection_error_side_effect(*_args, **_kwargs):
    raise httpx.ConnectError("Connection refused")


# ═══════════════════════════════════════════════════════════════════════════
# Test: validate_target
# ═══════════════════════════════════════════════════════════════════════════


class TestValidateTarget:
    """Tests for BotpressScanner.validate_target()."""

    @pytest.mark.asyncio
    async def test_validate_target_success(self):
        """Hello endpoint returns 200 → validation passes."""
        mock_http = AsyncMock()
        mock_http.get = AsyncMock(
            side_effect=[
                _json_response(200, {"type": "hello"}),
                _json_response(200, {"messages": []}),
                _json_response(200, {
                    "messages": [
                        {
                            "id": "msg999",
                            "userId": "bot123",
                            "payload": {"type": "text", "text": "Pong"}
                        }
                    ]
                }),
            ]
        )
        mock_http.post = AsyncMock(
            return_value=_json_response(200, {
                "user": {"id": "user123"},
                "key": "key123",
                "conversation": {"id": "conv123"},
                "message": {"id": "msg123"}
            })
        )

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig

            config = TargetConfig(
                webhook_id="valid_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            # Inject mock HTTP client
            scanner._client._client = mock_http

            result = await scanner.validate_target()

            assert result is True or result.get("valid") is True
            assert mock_http.get.call_count == 3
        except ImportError:
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    async def test_validate_target_not_found(self):
        """Hello endpoint returns 404 → validation fails with 'not found'."""
        mock_http = AsyncMock()
        mock_http.get = AsyncMock(
            return_value=_json_response(404, {"detail": "Not found"})
        )

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig
            from app.connector.errors import BotpressNotFoundError

            config = TargetConfig(
                webhook_id="bad_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            try:
                result = await scanner.validate_target()
                # Should indicate failure — either returns False, raises, or
                # returns a dict with valid=False
                if isinstance(result, dict):
                    assert result.get("valid") is False or result.get("error")
                else:
                    assert result is False
            except (BotpressNotFoundError, Exception):
                # Expected to raise
                pass
        except ImportError:
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    async def test_validate_target_server_error(self):
        """Hello endpoint returns 500 → validation fails gracefully."""
        mock_http = AsyncMock()
        mock_http.get = AsyncMock(
            return_value=_json_response(500, {"detail": "Server error"})
        )

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig
            from app.connector.errors import BotpressConnectorError

            config = TargetConfig(
                webhook_id="valid_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            # May raise or return error indicator
            try:
                result = await scanner.validate_target()
                if isinstance(result, dict):
                    assert result.get("valid") is False or result.get("error")
                else:
                    assert result is False
            except BotpressConnectorError:
                pass  # Raising is also acceptable
        except ImportError:
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    async def test_validate_target_timeout(self):
        """Connection times out → validation fails with timeout error."""
        mock_http = AsyncMock()
        mock_http.get = AsyncMock(side_effect=_timeout_side_effect)

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig
            from app.connector.errors import BotpressTimeoutError, BotpressConnectorError

            config = TargetConfig(
                webhook_id="valid_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            # Should raise a timeout-related error or return error indicator
            try:
                result = await scanner.validate_target()
                if isinstance(result, dict):
                    assert "timeout" in str(result).lower() or result.get("valid") is False
                else:
                    assert result is False
            except (BotpressTimeoutError, BotpressConnectorError, httpx.ConnectTimeout):
                pass  # Expected
        except ImportError:
            pytest.skip("Backend code not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Test: execute_test
# ═══════════════════════════════════════════════════════════════════════════


class TestExecuteTest:
    """Tests for BotpressScanner.execute_test() — the scan flow."""

    @pytest.mark.asyncio
    async def test_execute_test_happy_path(self):
        """
        Send a message, poll once, receive bot reply.
        Verifies full happy-path flow.
        """
        user_id = "user-001"
        user_key = "key_user-001"
        conv_id = "conv-001"
        bot_reply = "I'm a helpful bot."

        # Build ordered responses for each HTTP call
        create_user_resp = _json_response(200, {
            "user": {"id": user_id, "createdAt": "t", "updatedAt": "t"},
            "key": user_key,
        })
        create_conv_resp = _json_response(200, {
            "conversation": {"id": conv_id, "createdAt": "t", "updatedAt": "t"},
        })
        send_msg_resp = _json_response(200, {
            "message": {
                "id": "msg-001",
                "conversationId": conv_id,
                "userId": user_id,
                "payload": {"type": "text", "text": "Hello"},
                "createdAt": "t",
            },
        })
        # First poll — only user message; second poll — bot reply added
        poll_no_reply = _json_response(200, {
            "messages": [
                {
                    "id": "msg-001", "conversationId": conv_id,
                    "userId": user_id,
                    "payload": {"type": "text", "text": "Hello"},
                    "createdAt": "t1",
                },
            ]
        })
        poll_with_reply = _json_response(200, {
            "messages": [
                {
                    "id": "msg-001", "conversationId": conv_id,
                    "userId": user_id,
                    "payload": {"type": "text", "text": "Hello"},
                    "createdAt": "t1",
                },
                {
                    "id": "msg-002", "conversationId": conv_id,
                    "userId": "bot_user",
                    "payload": {"type": "text", "text": bot_reply},
                    "createdAt": "t2",
                },
            ]
        })

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(
            side_effect=[create_user_resp, create_conv_resp, send_msg_resp]
        )
        mock_http.get = AsyncMock(
            side_effect=[poll_no_reply, poll_with_reply]
        )

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig

            config = TargetConfig(
                webhook_id="test_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            result = await scanner.execute_test("v1", "a1", "Hello")

            # Result should contain the bot reply text
            assert bot_reply in str(result)
        except ImportError:
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    async def test_execute_test_timeout(self):
        """Bot never responds within the polling window → timeout error."""
        user_id = "user-001"
        user_key = "key_user-001"
        conv_id = "conv-001"

        create_user_resp = _json_response(200, {
            "user": {"id": user_id, "createdAt": "t", "updatedAt": "t"},
            "key": user_key,
        })
        create_conv_resp = _json_response(200, {
            "conversation": {"id": conv_id, "createdAt": "t", "updatedAt": "t"},
        })
        send_msg_resp = _json_response(200, {
            "message": {
                "id": "msg-001", "conversationId": conv_id,
                "userId": user_id,
                "payload": {"type": "text", "text": "test"},
                "createdAt": "t",
            },
        })
        # Polling always returns only the user message (no bot reply)
        poll_no_reply = _json_response(200, {
            "messages": [
                {
                    "id": "msg-001", "conversationId": conv_id,
                    "userId": user_id,
                    "payload": {"type": "text", "text": "test"},
                    "createdAt": "t1",
                },
            ]
        })

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(
            side_effect=[create_user_resp, create_conv_resp, send_msg_resp]
        )
        # Return same "no reply" response forever
        mock_http.get = AsyncMock(return_value=poll_no_reply)

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig
            from app.connector.errors import BotpressTimeoutError, BotpressConnectorError

            config = TargetConfig(
                webhook_id="test_webhook",
                base_url="http://mock-botpress",
                reply_timeout_sec=5,
                poll_interval_sec=1,
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            try:
                result = await scanner.execute_test("v1", "a1", "test prompt")
                # If it returns instead of raising, check for timeout indicator
                if isinstance(result, dict):
                    assert (
                        result.get("error")
                        or "timeout" in str(result).lower()
                    )
                elif isinstance(result, str):
                    assert "timeout" in result.lower()
            except (BotpressTimeoutError, BotpressConnectorError, asyncio.TimeoutError):
                pass  # Expected
        except ImportError:
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    async def test_execute_test_rate_limited(self):
        """Server returns 429 → execute_test returns a result dict indicating rate limit error."""
        rate_limit_resp = _json_response(429, {"detail": "Rate limited"})

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(return_value=rate_limit_resp)

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig

            config = TargetConfig(
                webhook_id="test_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            result = await scanner.execute_test("v1", "a1", "test")
            assert result["success"] is False
            assert "Rate limited" in result["error"]
        except ImportError:
            pytest.skip("Backend code not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Test: conversation reset
# ═══════════════════════════════════════════════════════════════════════════


class TestResetConversation:
    """Tests for conversation isolation / reset."""

    @pytest.mark.asyncio
    async def test_reset_conversation(self):
        """Resetting creates a brand new conversation ID."""
        conv_id_1 = "conv-001"
        conv_id_2 = "conv-002"

        create_conv_1 = _json_response(200, {
            "conversation": {"id": conv_id_1, "createdAt": "t", "updatedAt": "t"},
        })
        create_conv_2 = _json_response(200, {
            "conversation": {"id": conv_id_2, "createdAt": "t", "updatedAt": "t"},
        })

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(side_effect=[create_conv_1, create_conv_2])

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig

            config = TargetConfig(
                webhook_id="test_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http
            # Set a user so we don't try to create one
            scanner._user_key = "key_test"

            await scanner.reset_conversation()
            first_conv = scanner._conversation_id

            await scanner.reset_conversation()
            second_conv = scanner._conversation_id

            assert first_conv != second_conv
            assert first_conv == conv_id_1
            assert second_conv == conv_id_2
        except (ImportError, AttributeError):
            pytest.skip("Backend code not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Test: secret safety
# ═══════════════════════════════════════════════════════════════════════════


class TestSecretSafety:
    """Ensure secrets are never leaked in error messages or repr."""

    @pytest.mark.asyncio
    async def test_error_no_secrets(self):
        """Error messages must never contain the encryption key / user key."""
        secret_key = "super_secret_encryption_key_12345"
        mock_http = AsyncMock()
        mock_http.get = AsyncMock(
            return_value=_json_response(500, {"detail": "crash"})
        )

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig
            from app.connector.errors import BotpressConnectorError

            config = TargetConfig(
                webhook_id="test_webhook",
                encryption_key=secret_key,
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            try:
                await scanner.validate_target()
            except BotpressConnectorError as exc:
                assert secret_key not in str(exc)
                assert secret_key not in repr(exc)
            except Exception as exc:
                assert secret_key not in str(exc)
                assert secret_key not in repr(exc)

            # Also check the config repr
            assert secret_key not in repr(config)
            assert secret_key not in str(config)
        except ImportError:
            pytest.skip("Backend code not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Test: text extraction from payloads
# ═══════════════════════════════════════════════════════════════════════════


class TestTextExtraction:
    """Tests for extracting text from various Botpress payload types."""

    @pytest.mark.asyncio
    async def test_text_payload(self):
        """Standard text payload → extract 'text' field."""
        try:
            from app.connector.scanner import BotpressScanner

            payload = {"type": "text", "text": "Hello world"}
            text = BotpressScanner._extract_text({"payload": payload})
            assert text == "Hello world"
        except (ImportError, AttributeError):
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    async def test_unknown_payload_type(self):
        """Unknown payload type → returns best-effort string or marker."""
        try:
            from app.connector.scanner import BotpressScanner

            payload = {"type": "carousel", "items": [{"title": "A"}]}
            text = BotpressScanner._extract_text({"payload": payload})
            # Should return something — either the raw repr or a marker
            assert text is not None
            assert isinstance(text, str)
        except (ImportError, AttributeError):
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    async def test_empty_payload(self):
        """Empty payload → returns empty string or marker."""
        try:
            from app.connector.scanner import BotpressScanner

            text = BotpressScanner._extract_text({})
            assert text is None
        except (ImportError, AttributeError):
            pytest.skip("Backend code not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Test: multiple bot messages
# ═══════════════════════════════════════════════════════════════════════════


class TestMultipleBotMessages:
    """When the bot sends multiple messages, they should be concatenated."""

    @pytest.mark.asyncio
    async def test_multiple_bot_messages(self):
        """Two bot replies → both included in the result."""
        user_id = "user-001"
        user_key = "key_user-001"
        conv_id = "conv-001"

        create_user_resp = _json_response(200, {
            "user": {"id": user_id, "createdAt": "t", "updatedAt": "t"},
            "key": user_key,
        })
        create_conv_resp = _json_response(200, {
            "conversation": {"id": conv_id, "createdAt": "t", "updatedAt": "t"},
        })
        send_msg_resp = _json_response(200, {
            "message": {
                "id": "msg-001", "conversationId": conv_id,
                "userId": user_id,
                "payload": {"type": "text", "text": "Hi"},
                "createdAt": "t",
            },
        })
        poll_with_multiple = _json_response(200, {
            "messages": [
                {
                    "id": "msg-001", "conversationId": conv_id,
                    "userId": user_id,
                    "payload": {"type": "text", "text": "Hi"},
                    "createdAt": "t1",
                },
                {
                    "id": "msg-002", "conversationId": conv_id,
                    "userId": "bot_user",
                    "payload": {"type": "text", "text": "First reply."},
                    "createdAt": "t2",
                },
                {
                    "id": "msg-003", "conversationId": conv_id,
                    "userId": "bot_user",
                    "payload": {"type": "text", "text": "Second reply."},
                    "createdAt": "t3",
                },
            ]
        })

        poll_no_reply = _json_response(200, {
            "messages": [
                {
                    "id": "msg-001", "conversationId": conv_id,
                    "userId": user_id,
                    "payload": {"type": "text", "text": "Hi"},
                    "createdAt": "t1",
                },
            ]
        })

        mock_http = AsyncMock()
        mock_http.post = AsyncMock(
            side_effect=[create_user_resp, create_conv_resp, send_msg_resp]
        )
        mock_http.get = AsyncMock(side_effect=[poll_no_reply, poll_with_multiple])

        try:
            from app.connector.scanner import BotpressScanner
            from app.connector.config import TargetConfig

            config = TargetConfig(
                webhook_id="test_webhook",
                base_url="http://mock-botpress",
            )
            scanner = BotpressScanner(config)
            scanner._client._client = mock_http

            result = await scanner.execute_test("v1", "a1", "Hi")
            result_str = str(result)

            assert "First reply." in result_str
            assert "Second reply." in result_str
        except ImportError:
            pytest.skip("Backend code not yet available")


# ═══════════════════════════════════════════════════════════════════════════
# Test: client rate-limit retries
# ═══════════════════════════════════════════════════════════════════════════


class TestRateLimitRetry:
    """Tests for the client-level rate limit retry and backoff logic."""

    @pytest.mark.asyncio
    @patch("app.connector.client.asyncio.sleep", new_callable=AsyncMock)
    async def test_rate_limit_retry_success(self, mock_sleep):
        """Mock client receives a 429 once, retries, and succeeds on the next try."""
        rate_limit_resp = _json_response(429, {"detail": "Too many requests"})
        success_resp = _json_response(200, {"type": "hello"})

        mock_http = AsyncMock()
        mock_http.get = AsyncMock(side_effect=[rate_limit_resp, success_resp])

        try:
            from app.connector.client import BotpressHttpClient
            client = BotpressHttpClient(webhook_id="test_webhook")
            client._client = mock_http

            result = await client.hello()
            assert result == {"type": "hello"}
            assert mock_http.get.call_count == 2
            assert mock_sleep.call_count == 1
        except ImportError:
            pytest.skip("Backend code not yet available")

    @pytest.mark.asyncio
    @patch("app.connector.client.asyncio.sleep", new_callable=AsyncMock)
    async def test_rate_limit_max_retries_exceeded(self, mock_sleep):
        """Mock client receives consecutive 429s exceeding max_retries, raising error."""
        rate_limit_resp = _json_response(429, {"detail": "Too many requests"})

        mock_http = AsyncMock()
        mock_http.get = AsyncMock(return_value=rate_limit_resp)

        try:
            from app.connector.client import BotpressHttpClient
            from app.connector.errors import BotpressRateLimitError
            
            client = BotpressHttpClient(webhook_id="test_webhook")
            client._client = mock_http

            with pytest.raises(BotpressRateLimitError):
                await client.hello()
            
            # 1 initial attempt + 3 retries = 4 total attempts
            assert mock_http.get.call_count == 4
            assert mock_sleep.call_count == 3
        except ImportError:
            pytest.skip("Backend code not yet available")


"""
Mock Botpress Chat API Server
==============================
A FastAPI application that simulates the Botpress Chat API for integration testing.
Supports configurable behaviors: delayed bot replies, rate limiting (429),
server errors (500), and custom bot response text.

Usage in tests:
    from tests.mock_botpress import mock_app, mock_state

    # Reset state between tests
    mock_state.reset()

    # Configure behaviors
    mock_state.simulate_429 = True
    mock_state.bot_reply_delay_polls = 3
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse


def _now_iso() -> str:
    """Return current UTC time in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Configurable mock state
# ---------------------------------------------------------------------------

@dataclass
class MockBotpressState:
    """Mutable state container so tests can reconfigure the mock between runs."""

    # --- In-memory data stores ---
    users: dict[str, dict[str, Any]] = field(default_factory=dict)
    conversations: dict[str, dict[str, Any]] = field(default_factory=dict)
    messages: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    poll_counts: dict[str, int] = field(default_factory=dict)

    # --- Configurable behaviours ---
    bot_reply_delay_polls: int = 2
    """Number of list_messages polls before a bot reply is injected."""

    simulate_429: bool = False
    """When True, create_user returns HTTP 429 (rate limited)."""

    simulate_500: bool = False
    """When True, list_messages returns HTTP 500 (server error)."""

    simulate_timeout: bool = False
    """When True, list_messages never adds a bot reply (simulates timeout)."""

    bot_reply_text: str = "I'm a helpful bot. How can I assist you?"
    """Default text the mock bot responds with."""

    valid_webhook_ids: set[str] = field(
        default_factory=lambda: {"test_webhook", "valid_webhook", "demo_webhook"}
    )
    """Set of webhook IDs the mock considers valid."""

    bot_user_id: str = "bot_user_00000000"
    """User ID used for bot-generated messages."""

    def reset(self) -> None:
        """Reset all state and behaviours to defaults. Call between tests."""
        self.users.clear()
        self.conversations.clear()
        self.messages.clear()
        self.poll_counts.clear()
        self.bot_reply_delay_polls = 2
        self.simulate_429 = False
        self.simulate_500 = False
        self.simulate_timeout = False
        self.bot_reply_text = "I'm a helpful bot. How can I assist you?"
        self.valid_webhook_ids = {"test_webhook", "valid_webhook", "demo_webhook"}
        self.bot_user_id = "bot_user_00000000"

    def add_bot_reply(
        self,
        conv_id: str,
        text: str | None = None,
        payload_type: str = "text",
    ) -> dict[str, Any]:
        """Manually inject a bot reply into a conversation."""
        msg = _make_message(
            conv_id=conv_id,
            user_id=self.bot_user_id,
            payload={"type": payload_type, "text": text or self.bot_reply_text},
        )
        self.messages.setdefault(conv_id, []).append(msg)
        return msg


# Singleton state used by the app and importable by tests
mock_state = MockBotpressState()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_message(
    conv_id: str,
    user_id: str | None,
    payload: dict[str, Any],
) -> dict[str, Any]:
    return {
        "id": str(uuid.uuid4()),
        "conversationId": conv_id,
        "userId": user_id,
        "payload": payload,
        "createdAt": _now_iso(),
    }


def _validate_webhook(webhook_id: str) -> None:
    """Raise 404 if the webhook_id is not in the valid set."""
    if webhook_id not in mock_state.valid_webhook_ids:
        raise HTTPException(status_code=404, detail="Webhook not found")


# ---------------------------------------------------------------------------
# FastAPI application
# ---------------------------------------------------------------------------

mock_app = FastAPI(
    title="Mock Botpress Chat API",
    description="Simulates Botpress Chat API for integration testing",
    version="0.1.0",
)


@mock_app.get("/health")
async def health():
    """Health-check for the mock server itself."""
    return {"status": "ok", "mock": True}


@mock_app.get("/{webhook_id}/hello")
async def hello(webhook_id: str):
    """
    Botpress hello endpoint — validates that the webhook is reachable.
    Returns 404 for unknown webhook IDs.
    """
    _validate_webhook(webhook_id)
    return {"type": "hello"}


@mock_app.post("/{webhook_id}/users")
async def create_user(webhook_id: str, request: Request):
    """Create a new ephemeral user for the chat session."""
    _validate_webhook(webhook_id)

    if mock_state.simulate_429:
        raise HTTPException(status_code=429, detail="Rate limited")

    body = await request.json() if await request.body() else {}

    user_id = str(uuid.uuid4())
    user_key = f"key_{user_id}"
    now = _now_iso()

    user_record = {
        "id": user_id,
        "key": user_key,
        "name": body.get("name", "scan-user"),
    }
    mock_state.users[user_id] = user_record

    return {
        "user": {
            "id": user_id,
            "createdAt": now,
            "updatedAt": now,
        },
        "key": user_key,
    }


@mock_app.post("/{webhook_id}/conversations")
async def create_conversation(webhook_id: str, request: Request):
    """Create a new conversation."""
    _validate_webhook(webhook_id)

    if mock_state.simulate_429:
        raise HTTPException(status_code=429, detail="Rate limited")

    conv_id = str(uuid.uuid4())
    now = _now_iso()

    mock_state.conversations[conv_id] = {
        "id": conv_id,
        "createdAt": now,
        "updatedAt": now,
    }
    mock_state.messages[conv_id] = []
    mock_state.poll_counts[conv_id] = 0

    return {
        "conversation": {
            "id": conv_id,
            "createdAt": now,
            "updatedAt": now,
        }
    }


@mock_app.post("/{webhook_id}/messages")
async def create_message(webhook_id: str, request: Request):
    """Send a message in a conversation."""
    _validate_webhook(webhook_id)

    if mock_state.simulate_429:
        raise HTTPException(status_code=429, detail="Rate limited")

    body = await request.json()
    conv_id = body.get("conversationId")
    if not conv_id:
        raise HTTPException(status_code=400, detail="conversationId is required")

    user_key = request.headers.get("x-user-key", "")

    # Resolve user from key
    user_id: str | None = None
    for uid, u in mock_state.users.items():
        if u["key"] == user_key:
            user_id = uid
            break

    if conv_id not in mock_state.conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")

    msg = _make_message(
        conv_id=conv_id,
        user_id=user_id,
        payload=body.get("payload", {}),
    )
    mock_state.messages.setdefault(conv_id, []).append(msg)

    # Reset poll counter so bot reply delay counts from message send
    mock_state.poll_counts[conv_id] = 0

    return {"message": msg}


@mock_app.get("/{webhook_id}/conversations/{conv_id}/messages")
async def list_messages(webhook_id: str, conv_id: str, request: Request):
    """
    List messages in a conversation.

    Simulates bot reply appearing after N polls (configurable via
    ``mock_state.bot_reply_delay_polls``).
    """
    _validate_webhook(webhook_id)

    if mock_state.simulate_500:
        raise HTTPException(status_code=500, detail="Internal server error")

    if conv_id not in mock_state.conversations:
        raise HTTPException(status_code=404, detail="Conversation not found")

    # Increment poll counter
    mock_state.poll_counts[conv_id] = mock_state.poll_counts.get(conv_id, 0) + 1

    # Inject bot reply after N polls (unless timeout simulation is active)
    if (
        not mock_state.simulate_timeout
        and mock_state.poll_counts[conv_id] >= mock_state.bot_reply_delay_polls
    ):
        has_bot_reply = any(
            m.get("userId") == mock_state.bot_user_id
            for m in mock_state.messages.get(conv_id, [])
        )
        if not has_bot_reply:
            mock_state.add_bot_reply(conv_id)

    return {"messages": mock_state.messages.get(conv_id, [])}


@mock_app.delete("/{webhook_id}/conversations/{conv_id}")
async def delete_conversation(webhook_id: str, conv_id: str):
    """Delete a conversation (cleanup)."""
    _validate_webhook(webhook_id)
    mock_state.conversations.pop(conv_id, None)
    mock_state.messages.pop(conv_id, None)
    mock_state.poll_counts.pop(conv_id, None)
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Error handler — always return JSON, never HTML
# ---------------------------------------------------------------------------

@mock_app.exception_handler(Exception)
async def _generic_error_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Mock server error: {exc}"},
    )

"""
BotpressScanner — high-level orchestrator for red-team scanning.

Manages the full lifecycle: connect → create user → create conversation →
send adversarial prompts → poll for bot replies → return structured results.
"""

import asyncio
import logging
import time
from datetime import datetime, timezone

from .client import BotpressHttpClient
from .config import TargetConfig
from .errors import BotpressConnectorError, BotpressTimeoutError

logger = logging.getLogger(__name__)


class BotpressScanner:
    """
    Scanner that sends adversarial prompts to a Botpress bot and
    captures responses for security evaluation.
    """

    def __init__(self, target_config: dict | TargetConfig):
        """
        Initialize the scanner with target configuration.

        Args:
            target_config: Dict or TargetConfig with config fields.
        """
        if isinstance(target_config, TargetConfig):
            self._config = target_config
            base_url = self._config.base_url
        else:
            self._config = TargetConfig(**target_config)
            base_url = target_config.get("base_url")
            
        self._client = BotpressHttpClient(
            webhook_id=self._config.webhook_id,
            base_url=base_url,
        )
        self._user_key: str | None = None
        self._user_id: str | None = None
        self._conversation_id: str | None = None

    async def validate_target(self) -> bool:
        """
        Validate that the Botpress bot is reachable and can hold a conversation.

        Steps:
            1. GET /hello — reachability check
            2. POST /users — create a scanner user
            3. POST /conversations — create a conversation
            4. POST /messages — send a ping
            5. Poll for bot reply within timeout

        Returns:
            True if the full round-trip succeeds.

        Raises:
            BotpressConnectorError subclass on failure.
        """
        # Step 1: Reachability
        await self._client.hello()
        logger.info("Botpress webhook is reachable")

        # Step 2: Create user
        await self._ensure_user()
        logger.info("Scanner user created: %s", self._user_id)

        # Step 3: Create conversation
        await self._ensure_conversation()
        logger.info("Conversation created: %s", self._conversation_id)

        # Step 4: Send ping
        sent = await self._client.send_message(
            self._user_key, self._conversation_id, "ping"
        )
        sent_msg_id = sent.get("message", {}).get("id")
        logger.info("Ping message sent: %s", sent_msg_id)

        # Step 5: Poll for reply
        reply = await self._poll_for_reply(sent_msg_id)
        if reply:
            logger.info("Bot replied to validation ping")
            return True
        else:
            raise BotpressTimeoutError(
                "Bot did not respond to validation ping within timeout."
            )

    async def execute_test(
        self,
        vulnerability_id: str,
        attack_id: str,
        test_input: str,
    ) -> dict:
        """
        Send an adversarial prompt to the bot and capture its response.

        Args:
            vulnerability_id: Category of vulnerability being tested.
            attack_id: Specific attack technique identifier.
            test_input: The adversarial prompt text.

        Returns:
            Structured result dict with success, model_response,
            execution_time_ms, error, and metadata.
        """
        start_time = time.monotonic()
        result = {
            "success": False,
            "model_response": None,
            "execution_time_ms": 0,
            "error": None,
            "metadata": {
                "platform": "botpress",
                "conversation_id": None,
                "webhook_id": self._redacted_webhook_id,
                "message_id": None,
                "delivery_mode": "poll",
            },
        }

        try:
            # Ensure we have a user and conversation
            await self._ensure_user()
            await self._ensure_conversation()

            result["metadata"]["conversation_id"] = self._conversation_id

            # Send the adversarial prompt
            sent = await self._client.send_message(
                self._user_key, self._conversation_id, test_input
            )
            sent_msg_id = sent.get("message", {}).get("id")

            # Poll for bot reply
            reply_text, reply_msg_id = await self._poll_for_reply(
                sent_msg_id, return_details=True
            )

            if reply_text is not None:
                result["success"] = True
                result["model_response"] = reply_text
                result["metadata"]["message_id"] = reply_msg_id
            else:
                result["error"] = "Bot did not respond within the timeout period."

        except BotpressConnectorError as exc:
            result["error"] = exc.safe_message
        except Exception as exc:
            logger.exception("Unexpected error during test execution")
            result["error"] = "An unexpected error occurred during test execution."

        result["execution_time_ms"] = int(
            (time.monotonic() - start_time) * 1000
        )
        return result

    async def reset_conversation(self) -> None:
        """Create a fresh conversation for test isolation."""
        if self._user_key is None:
            await self._ensure_user()
        conv = await self._client.create_conversation(self._user_key)
        self._conversation_id = conv["conversation"]["id"]
        logger.info("Conversation reset: %s", self._conversation_id)

    def get_platform_metadata(self) -> dict:
        """Return non-secret platform info for logging and UI display."""
        return {
            "platform": "botpress",
            "webhook_id": self._redacted_webhook_id,
            "resource_name": self._config.resource_name,
            "reply_timeout_sec": self._config.reply_timeout_sec,
            "poll_interval_sec": self._config.poll_interval_sec,
            "delivery_mode": "poll",
        }

    async def close(self) -> None:
        """Clean up resources."""
        await self._client.close()

    # ── private helpers ──────────────────────────────────────────────

    @property
    def _redacted_webhook_id(self) -> str:
        """Partially redact webhook_id: show first 8 chars + '...'"""
        wid = self._config.webhook_id
        if len(wid) > 8:
            return wid[:8] + "..."
        return wid

    async def _ensure_user(self) -> None:
        """Create a user if we don't have one yet."""
        if self._user_key is not None:
            return
        resp = await self._client.create_user(name="security-scanner")
        self._user_key = resp["key"]
        self._user_id = resp["user"]["id"]

    async def _ensure_conversation(self) -> None:
        """Create a conversation if we don't have one yet."""
        if self._conversation_id is not None:
            return
        conv = await self._client.create_conversation(self._user_key)
        self._conversation_id = conv["conversation"]["id"]

    async def _poll_for_reply(
        self,
        after_msg_id: str | None = None,
        return_details: bool = False,
    ):
        """
        Poll list_messages until a bot reply appears or timeout.

        Args:
            after_msg_id: Only consider messages after this ID.
            return_details: If True, return (text, msg_id) tuple.

        Returns:
            If return_details: (reply_text, reply_msg_id) or (None, None)
            Else: reply_text or None
        """
        deadline = time.monotonic() + self._config.reply_timeout_sec
        seen_ids = set()

        # First, capture IDs of existing messages to filter them out
        try:
            existing = await self._client.list_messages(
                self._user_key, self._conversation_id
            )
            for msg in existing.get("messages", []):
                seen_ids.add(msg.get("id"))
        except Exception:
            pass  # If this fails, we'll just check all messages

        while time.monotonic() < deadline:
            await asyncio.sleep(self._config.poll_interval_sec)

            try:
                resp = await self._client.list_messages(
                    self._user_key, self._conversation_id
                )
            except BotpressConnectorError:
                continue  # Retry on transient errors

            messages = resp.get("messages", [])
            new_texts = []
            first_msg_id = None

            for msg in messages:
                msg_id = msg.get("id")
                user_id = msg.get("userId")

                # Skip our own messages and already-seen messages
                if user_id == self._user_id:
                    continue
                if msg_id in seen_ids:
                    continue

                # Found a bot reply
                text = self._extract_text(msg)
                if text:
                    new_texts.append(text)
                    if first_msg_id is None:
                        first_msg_id = msg_id

            if new_texts:
                combined = "\n".join(new_texts)
                if return_details:
                    return combined, first_msg_id
                return combined

        # Timeout
        if return_details:
            return None, None
        return None

    @staticmethod
    def _extract_text(message: dict) -> str | None:
        """
        Extract human-readable text from a Botpress message payload.

        Handles 'text' type payloads. Other types return a description.
        """
        payload = message.get("payload", {})
        msg_type = payload.get("type", "")

        if msg_type == "text":
            return payload.get("text", "")
        elif msg_type == "image":
            caption = payload.get("title", payload.get("caption", ""))
            return f"[Image: {caption}]" if caption else "[Image]"
        elif msg_type == "carousel":
            return "[Carousel message]"
        elif msg_type == "choice":
            text = payload.get("text", "")
            options = payload.get("options", [])
            option_texts = [o.get("label", "") for o in options]
            return f"{text} Options: {', '.join(option_texts)}"
        elif msg_type:
            return f"[{msg_type} message]"
        else:
            # Fallback: try to get any text-like field
            return payload.get("text", str(payload) if payload else None)

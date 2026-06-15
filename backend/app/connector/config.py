"""Botpress connector configuration model.

Defines the Pydantic model used to validate and parse target
configuration for connecting to a Botpress Chat webhook.
"""

from pydantic import BaseModel, Field


class TargetConfig(BaseModel):
    """Configuration for a Botpress Chat API target.

    Attributes:
        webhook_id: The Botpress webhook identifier used to route messages.
        resource_name: A human-readable label for this target resource.
        encryption_key: Optional encryption key for payload verification.
            This value is NEVER exposed in API responses.
        user_id: Optional pre-existing Botpress user ID to reuse.
        reply_timeout_sec: Maximum seconds to wait for a bot reply
            when polling. Must be between 5 and 300.
        poll_interval_sec: Seconds between successive poll requests
            for new messages. Must be between 1 and 10.
    """

    webhook_id: str
    resource_name: str = ""
    encryption_key: str | None = Field(default=None, repr=False)
    user_id: str | None = None
    reply_timeout_sec: int = Field(default=60, ge=5, le=300)
    poll_interval_sec: int = Field(default=2, ge=1, le=10)
    base_url: str | None = None

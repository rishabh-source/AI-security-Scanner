"""
Pydantic v2 request / response schemas for the REST API.
"""

from pydantic import BaseModel, Field
from typing import Optional


# ── Resource schemas ──────────────────────────────────────────────────

class ResourceCreate(BaseModel):
    """Payload for onboarding a new Botpress resource."""
    account_name: str = Field(..., min_length=1, max_length=200)
    resource_name: str = Field(..., min_length=1, max_length=200)
    webhook_id: str = Field(..., min_length=1, max_length=200)
    encryption_key: Optional[str] = None
    user_id: Optional[str] = None
    description: Optional[str] = None


class ResourceResponse(BaseModel):
    """Resource data returned to clients (secrets redacted)."""
    id: str
    account_name: str
    resource_name: str
    webhook_id: str
    encryption_key: Optional[str] = None
    user_id: Optional[str] = None
    description: Optional[str] = None
    validation_status: str
    created_at: str
    updated_at: str


# ── Scan schemas ──────────────────────────────────────────────────────

class ScanPrompt(BaseModel):
    """A single adversarial prompt to test against the bot."""
    vulnerability_id: str
    attack_id: str
    test_input: str = Field(..., min_length=1)


class ScanRequest(BaseModel):
    """Request to run one or more scans against a resource."""
    prompts: list[ScanPrompt] = Field(..., min_length=1)
    reset_conversation: bool = True


class ScanResultItem(BaseModel):
    """Result of a single adversarial test."""
    vulnerability_id: str
    attack_id: str
    test_input: str
    success: bool
    model_response: Optional[str] = None
    execution_time_ms: int = 0
    error: Optional[str] = None
    metadata: dict = {}


class ScanResponse(BaseModel):
    """Response for a scan execution."""
    scan_id: str
    resource_id: str
    results: list[ScanResultItem]
    created_at: str


# ── Validation schemas ────────────────────────────────────────────────

class ValidationResponse(BaseModel):
    """Result of a validate_target() call."""
    resource_id: str
    valid: bool
    message: str
    details: Optional[dict] = None

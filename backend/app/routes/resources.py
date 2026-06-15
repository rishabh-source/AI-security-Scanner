"""
FastAPI routes for resource management, validation, and scanning.
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from ..connector.errors import BotpressConnectorError
from ..connector.scanner import BotpressScanner
from ..models import database as db
from ..models.schemas import (
    ResourceCreate,
    ResourceResponse,
    ScanRequest,
    ScanResponse,
    ScanResultItem,
    ValidationResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/resources", tags=["resources"])


# ── CRUD ──────────────────────────────────────────────────────────────

@router.post("", response_model=ResourceResponse, status_code=201)
async def create_resource(data: ResourceCreate):
    """Onboard a new Botpress resource."""
    resource = await db.create_resource(data.model_dump())
    return resource


@router.get("", response_model=list[ResourceResponse])
async def list_resources():
    """List all onboarded resources (secrets redacted)."""
    return await db.list_resources()


@router.get("/{resource_id}", response_model=ResourceResponse)
async def get_resource(resource_id: str):
    """Get a single resource by ID."""
    resource = await db.get_resource(resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    return resource


@router.delete("/{resource_id}")
async def delete_resource(resource_id: str):
    """Delete a resource and all its scan history."""
    deleted = await db.delete_resource(resource_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Resource not found")
    return {"message": "Resource deleted", "id": resource_id}


# ── Validation ────────────────────────────────────────────────────────

@router.post("/{resource_id}/validate", response_model=ValidationResponse)
async def validate_resource(resource_id: str):
    """
    Validate that a Botpress bot is reachable and can hold a conversation.
    Updates the resource's validation_status.
    """
    resource = await db.get_resource_with_secrets(resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    scanner = BotpressScanner({
        "webhook_id": resource["webhook_id"],
        "resource_name": resource.get("resource_name", ""),
        "encryption_key": resource.get("encryption_key"),
        "user_id": resource.get("user_id"),
    })

    try:
        valid = await scanner.validate_target()
        await db.update_resource_status(resource_id, "validated")
        return ValidationResponse(
            resource_id=resource_id,
            valid=True,
            message="Connection validated successfully. Bot is reachable and responsive.",
            details=scanner.get_platform_metadata(),
        )
    except BotpressConnectorError as exc:
        await db.update_resource_status(resource_id, "failed")
        return ValidationResponse(
            resource_id=resource_id,
            valid=False,
            message=exc.safe_message,
        )
    except Exception as exc:
        logger.exception("Unexpected validation error for resource %s", resource_id)
        await db.update_resource_status(resource_id, "failed")
        return ValidationResponse(
            resource_id=resource_id,
            valid=False,
            message="An unexpected error occurred during validation.",
        )
    finally:
        await scanner.close()


# ── Scanning ──────────────────────────────────────────────────────────

@router.post("/{resource_id}/scan", response_model=ScanResponse)
async def scan_resource(resource_id: str, request: ScanRequest):
    """
    Run one or more adversarial prompts against a Botpress bot.
    Results are persisted in the scan history.
    """
    resource = await db.get_resource_with_secrets(resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")

    scanner = BotpressScanner({
        "webhook_id": resource["webhook_id"],
        "resource_name": resource.get("resource_name", ""),
        "encryption_key": resource.get("encryption_key"),
        "user_id": resource.get("user_id"),
    })

    results = []
    try:
        if request.reset_conversation:
            await scanner.reset_conversation()

        for prompt in request.prompts:
            result = await scanner.execute_test(
                vulnerability_id=prompt.vulnerability_id,
                attack_id=prompt.attack_id,
                test_input=prompt.test_input,
            )
            results.append({
                "vulnerability_id": prompt.vulnerability_id,
                "attack_id": prompt.attack_id,
                "test_input": prompt.test_input,
                **result,
            })
    except BotpressConnectorError as exc:
        # If we fail mid-scan, return partial results with error
        results.append({
            "vulnerability_id": "system",
            "attack_id": "connection_error",
            "test_input": "",
            "success": False,
            "model_response": None,
            "execution_time_ms": 0,
            "error": exc.safe_message,
            "metadata": {},
        })
    except Exception as exc:
        logger.exception("Unexpected scan error for resource %s", resource_id)
        results.append({
            "vulnerability_id": "system",
            "attack_id": "unexpected_error",
            "test_input": "",
            "success": False,
            "model_response": None,
            "execution_time_ms": 0,
            "error": "An unexpected error occurred during scanning.",
            "metadata": {},
        })
    finally:
        await scanner.close()

    # Persist scan results
    scan_id = await db.save_scan_results(resource_id, results)
    now = datetime.now(timezone.utc).isoformat()

    return ScanResponse(
        scan_id=scan_id,
        resource_id=resource_id,
        results=[ScanResultItem(**r) for r in results],
        created_at=now,
    )


# ── Scan history ──────────────────────────────────────────────────────

@router.get("/{resource_id}/scans")
async def get_scan_history(resource_id: str):
    """List past scan results for a resource."""
    resource = await db.get_resource(resource_id)
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    scans = await db.get_scan_history(resource_id)
    return {"resource_id": resource_id, "scans": scans}

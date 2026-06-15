"""
SQLite persistence layer using aiosqlite.

Manages resources (onboarded Botpress bots) and scan history.
Secrets like encryption_key are redacted in all public-facing functions.
"""

import aiosqlite
import json
import os
import uuid
from datetime import datetime, timezone

DATABASE_PATH = os.environ.get("DATABASE_PATH", "./data/app.db")


def _now_iso() -> str:
    """Current UTC time in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _redact_resource(row: dict) -> dict:
    """Replace encryption_key with '***' if present."""
    result = dict(row)
    if result.get("encryption_key"):
        result["encryption_key"] = "***"
    return result


async def init_db() -> None:
    """Create the database tables if they don't exist."""
    os.makedirs(os.path.dirname(DATABASE_PATH) or ".", exist_ok=True)
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS resources (
                id TEXT PRIMARY KEY,
                account_name TEXT NOT NULL,
                resource_name TEXT NOT NULL,
                webhook_id TEXT NOT NULL,
                encryption_key TEXT,
                user_id TEXT,
                description TEXT,
                validation_status TEXT DEFAULT 'pending',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS scans (
                id TEXT PRIMARY KEY,
                resource_id TEXT NOT NULL,
                created_at TEXT NOT NULL,
                results_json TEXT NOT NULL,
                FOREIGN KEY (resource_id) REFERENCES resources(id)
            )
        """)
        await db.commit()


async def create_resource(data: dict) -> dict:
    """Insert a new resource and return it with a generated ID."""
    resource_id = f"res_{uuid.uuid4().hex[:12]}"
    now = _now_iso()
    resource = {
        "id": resource_id,
        "account_name": data["account_name"],
        "resource_name": data["resource_name"],
        "webhook_id": data["webhook_id"],
        "encryption_key": data.get("encryption_key"),
        "user_id": data.get("user_id"),
        "description": data.get("description"),
        "validation_status": "pending",
        "created_at": now,
        "updated_at": now,
    }
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            """INSERT INTO resources
               (id, account_name, resource_name, webhook_id, encryption_key,
                user_id, description, validation_status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                resource["id"],
                resource["account_name"],
                resource["resource_name"],
                resource["webhook_id"],
                resource["encryption_key"],
                resource["user_id"],
                resource["description"],
                resource["validation_status"],
                resource["created_at"],
                resource["updated_at"],
            ),
        )
        await db.commit()
    return _redact_resource(resource)


async def list_resources() -> list[dict]:
    """List all resources with secrets redacted."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM resources ORDER BY created_at DESC"
        ) as cursor:
            rows = await cursor.fetchall()
    return [_redact_resource(dict(row)) for row in rows]


async def get_resource(resource_id: str) -> dict | None:
    """Get one resource with secrets redacted."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM resources WHERE id = ?", (resource_id,)
        ) as cursor:
            row = await cursor.fetchone()
    if row is None:
        return None
    return _redact_resource(dict(row))


async def get_resource_with_secrets(resource_id: str) -> dict | None:
    """Get resource including all fields. For internal use only."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM resources WHERE id = ?", (resource_id,)
        ) as cursor:
            row = await cursor.fetchone()
    if row is None:
        return None
    return dict(row)


async def update_resource_status(resource_id: str, status: str) -> None:
    """Update the validation_status of a resource."""
    now = _now_iso()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "UPDATE resources SET validation_status = ?, updated_at = ? WHERE id = ?",
            (status, now, resource_id),
        )
        await db.commit()


async def delete_resource(resource_id: str) -> bool:
    """Delete a resource and all its scans. Returns True if found."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("DELETE FROM scans WHERE resource_id = ?", (resource_id,))
        cursor = await db.execute("DELETE FROM resources WHERE id = ?", (resource_id,))
        await db.commit()
        return cursor.rowcount > 0


async def save_scan_results(resource_id: str, results: list[dict]) -> str:
    """Save scan results and return the scan ID."""
    scan_id = f"scan_{uuid.uuid4().hex[:12]}"
    now = _now_iso()
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute(
            "INSERT INTO scans (id, resource_id, created_at, results_json) VALUES (?, ?, ?, ?)",
            (scan_id, resource_id, now, json.dumps(results)),
        )
        await db.commit()
    return scan_id


async def get_scan_history(resource_id: str) -> list[dict]:
    """Get all scans for a resource, newest first."""
    async with aiosqlite.connect(DATABASE_PATH) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM scans WHERE resource_id = ? ORDER BY created_at DESC",
            (resource_id,),
        ) as cursor:
            rows = await cursor.fetchall()
    results = []
    for row in rows:
        scan = dict(row)
        scan["results"] = json.loads(scan.pop("results_json"))
        results.append(scan)
    return results

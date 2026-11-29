from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.config import ensure_project_dirs, get_settings

SCHEMA_VERSION = 1

_SENSITIVE_KEY_TOKENS = (
    "api_key",
    "apikey",
    "password",
    "secret",
    "token",
    "authorization",
    "patient_name",
    "nhs_number",
    "ssn",
    "date_of_birth",
    "dob",
    "phone",
    "email",
    "address",
)


def sanitize_audit_payload(obj: Any) -> Any:
    """Recursively redact secrets, credentials, and direct patient identifiers."""
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k, v in obj.items():
            key_lower = str(k).lower()
            if any(tok in key_lower for tok in _SENSITIVE_KEY_TOKENS):
                cleaned[k] = "[REDACTED]"
            else:
                cleaned[k] = sanitize_audit_payload(v)
        return cleaned
    if isinstance(obj, list):
        return [sanitize_audit_payload(item) for item in obj]
    return obj


def compute_evidence_sha256(payload: Any) -> str:
    """Compute a tamper-evident SHA-256 digest over canonical sanitized JSON."""
    canonical = json.dumps(sanitize_audit_payload(payload), sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def get_default_audit_db_path() -> Path:
    settings = ensure_project_dirs(get_settings())
    return settings.outputs_reports_dir / "governance_audit.db"


def _connect(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def run_audit_db_migrations(db_path: str | Path | None = None) -> Path:
    """Apply idempotent versioned schema migrations to the SQLite audit database."""
    target_db = Path(db_path) if db_path is not None else get_default_audit_db_path()
    with _connect(target_db) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at_utc TEXT NOT NULL,
                description TEXT NOT NULL
            );
            """
        )
        row = conn.execute("SELECT MAX(version) AS v FROM schema_migrations;").fetchone()
        current_v = int(row["v"]) if row and row["v"] is not None else 0

        if current_v < 1:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    decision_id TEXT NOT NULL,
                    linked_decision_id TEXT,
                    record_type TEXT NOT NULL,
                    recorded_at_utc TEXT NOT NULL,
                    target_scope TEXT,
                    target_id TEXT,
                    target_name TEXT,
                    responsible_actor TEXT NOT NULL,
                    verification_status TEXT NOT NULL,
                    is_verified INTEGER NOT NULL DEFAULT 0,
                    jev_service_available INTEGER NOT NULL DEFAULT 0,
                    evidence_sha256 TEXT NOT NULL,
                    input_references_json TEXT NOT NULL,
                    output_summary_json TEXT NOT NULL,
                    full_record_json TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_audit_decision_id ON audit_events(decision_id);
                CREATE INDEX IF NOT EXISTS idx_audit_linked_id ON audit_events(linked_decision_id);
                CREATE INDEX IF NOT EXISTS idx_audit_record_type ON audit_events(record_type);
                CREATE INDEX IF NOT EXISTS idx_audit_recorded_at ON audit_events(recorded_at_utc DESC);
                """
            )
            conn.execute(
                "INSERT INTO schema_migrations (version, applied_at_utc, description) VALUES (?, ?, ?);",
                (
                    1,
                    datetime.now(timezone.utc).isoformat(),
                    "Initial persistent governance_audit schema for JEV verdicts, feasibility checks, AI recommendations, tool calls, and human approvals.",
                ),
            )
        conn.commit()
    return target_db


def record_audit_event(
    *,
    decision_id: str,
    record_type: str,
    responsible_actor: str,
    verification_status: str,
    is_verified: bool,
    jev_service_available: bool,
    input_references: dict[str, Any],
    output_summary: dict[str, Any],
    full_record: dict[str, Any],
    linked_decision_id: str | None = None,
    target_scope: str | None = None,
    target_id: str | None = None,
    target_name: str | None = None,
    recorded_at_utc: str | None = None,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Persist a sanitized, hash-indexed governance event to SQLite."""
    target_db = run_audit_db_migrations(db_path)
    ts = recorded_at_utc or datetime.now(timezone.utc).isoformat()

    safe_inputs = sanitize_audit_payload(input_references)
    safe_outputs = sanitize_audit_payload(output_summary)
    safe_full = sanitize_audit_payload(full_record)
    digest = compute_evidence_sha256(
        {
            "decision_id": decision_id,
            "linked_decision_id": linked_decision_id,
            "record_type": record_type,
            "recorded_at_utc": ts,
            "verification_status": verification_status,
            "inputs": safe_inputs,
            "outputs": safe_outputs,
        }
    )

    with _connect(target_db) as conn:
        cur = conn.execute(
            """
            INSERT INTO audit_events (
                decision_id, linked_decision_id, record_type, recorded_at_utc,
                target_scope, target_id, target_name, responsible_actor,
                verification_status, is_verified, jev_service_available,
                evidence_sha256, input_references_json, output_summary_json, full_record_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?);
            """,
            (
                decision_id,
                linked_decision_id,
                record_type,
                ts,
                target_scope,
                target_id,
                target_name,
                responsible_actor,
                verification_status,
                1 if is_verified else 0,
                1 if jev_service_available else 0,
                digest,
                json.dumps(safe_inputs, default=str),
                json.dumps(safe_outputs, default=str),
                json.dumps(safe_full, default=str),
            ),
        )
        event_id = int(cur.lastrowid)
        conn.commit()

    return {
        "event_id": event_id,
        "decision_id": decision_id,
        "linked_decision_id": linked_decision_id,
        "record_type": record_type,
        "recorded_at_utc": ts,
        "target_scope": target_scope,
        "target_id": target_id,
        "target_name": target_name,
        "responsible_actor": responsible_actor,
        "verification_status": verification_status,
        "is_verified": bool(is_verified),
        "jev_service_available": bool(jev_service_available),
        "evidence_sha256": digest,
        "hash_integrity_note": (
            "SHA-256 digest detects post-hoc payload modification; it does not by itself "
            "make local filesystem storage cryptographically immutable."
        ),
        "input_references": safe_inputs,
        "output_summary": safe_outputs,
        "full_record": safe_full,
    }


def query_audit_events(
    *,
    decision_id: str | None = None,
    record_type: str | None = None,
    limit: int = 100,
    db_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """Retrieve persisted audit events (survives process restarts)."""
    target_db = run_audit_db_migrations(db_path)
    clauses: list[str] = []
    params: list[Any] = []

    if decision_id:
        clauses.append("(decision_id = ? OR linked_decision_id = ?)")
        params.extend([decision_id, decision_id])
    if record_type:
        clauses.append("record_type = ?")
        params.append(record_type)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    sql = f"SELECT * FROM audit_events {where_sql} ORDER BY event_id DESC LIMIT ?;"
    params.append(int(limit))

    with _connect(target_db) as conn:
        rows = conn.execute(sql, params).fetchall()

    results: list[dict[str, Any]] = []
    for r in rows:
        results.append(
            {
                "event_id": int(r["event_id"]),
                "decision_id": r["decision_id"],
                "linked_decision_id": r["linked_decision_id"],
                "record_type": r["record_type"],
                "recorded_at_utc": r["recorded_at_utc"],
                "target_scope": r["target_scope"],
                "target_id": r["target_id"],
                "target_name": r["target_name"],
                "responsible_actor": r["responsible_actor"],
                "verification_status": r["verification_status"],
                "is_verified": bool(r["is_verified"]),
                "jev_service_available": bool(r["jev_service_available"]),
                "evidence_sha256": r["evidence_sha256"],
                "hash_integrity_note": (
                    "SHA-256 digest detects post-hoc payload modification; it does not by itself "
                    "make local filesystem storage cryptographically immutable."
                ),
                "input_references": json.loads(r["input_references_json"]),
                "output_summary": json.loads(r["output_summary_json"]),
                "full_record": json.loads(r["full_record_json"]),
            }
        )
    return results


def get_linked_decision_bundle(
    decision_id: str,
    db_path: str | Path | None = None,
) -> dict[str, Any]:
    """Return a recommendation/decision together with its linked JEV verification & human sign-off."""
    events = query_audit_events(decision_id=decision_id, limit=100, db_path=db_path)
    jev_verdicts = [e for e in events if e["record_type"] == "jev_verification"]
    feasibility_checks = [e for e in events if e["record_type"] == "feasibility_verification"]
    ai_recs = [e for e in events if e["record_type"] in ("ai_recommendation", "assistant_tool_call")]
    human_decisions = [e for e in events if e["record_type"] == "human_decision"]

    primary_status = (
        jev_verdicts[0]["verification_status"]
        if jev_verdicts
        else (events[0]["verification_status"] if events else "NOT_FOUND")
    )

    return {
        "decision_id": decision_id,
        "total_linked_events": len(events),
        "primary_verification_status": primary_status,
        "is_verified": any(e["is_verified"] for e in jev_verdicts),
        "jev_verdicts": jev_verdicts,
        "feasibility_checks": feasibility_checks,
        "ai_recommendations_and_tools": ai_recs,
        "human_decisions": human_decisions,
        "all_events": events,
    }

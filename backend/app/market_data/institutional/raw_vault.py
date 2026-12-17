"""Phase 14 Module 2: Immutable Raw Data Vault (SHA-256 Checksum, Duplicate Rejection, Corruption & Schema Checks)."""

from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Set
import uuid

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import RawDataArchiveRecord


DEFAULT_RAW_ARCHIVE_DIR = (
    Path("/tmp/aegisquant_data/raw_archive")
    if os.environ.get("VERCEL")
    else Path(__file__).resolve().parents[4] / "data" / "raw_archive"
)


def compute_bytes_sha256(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def _validate_raw_schema(raw_bytes: bytes, filename: str, expected_columns: Optional[Set[str]]) -> tuple[bool, str, Optional[str]]:
    """Verify bytes are intact UTF-8 CSV/JSON and satisfy required columns."""
    if not raw_bytes or len(raw_bytes) < 5:
        return False, "CORRUPTED", "Empty or truncated file (<5 bytes)."
    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        return False, "CORRUPTED", f"UTF-8 decode failure: {exc}"

    lower = filename.lower()
    if lower.endswith(".json"):
        try:
            obj = json.loads(text)
            if isinstance(obj, list) and expected_columns:
                if not obj or not isinstance(obj[0], dict):
                    return False, "SCHEMA_MISMATCH", "JSON list empty or non-object items."
                cols = {str(k).strip().lower() for k in obj[0].keys()}
                missing = sorted(expected_columns - cols)
                if missing:
                    return False, "SCHEMA_MISMATCH", f"Missing required JSON keys: {missing}"
            return True, "VERIFIED", "Valid UTF-8 JSON payload."
        except json.JSONDecodeError as exc:
            return False, "CORRUPTED", f"Corrupted JSON: {exc}"

    # Default CSV validation
    try:
        df = pd.read_csv(io.StringIO(text))
        if df.empty or len(df.columns) == 0:
            return False, "SCHEMA_MISMATCH", "CSV contains zero rows or columns."
        if expected_columns:
            cols = {str(c).strip().lower() for c in df.columns}
            missing = sorted(expected_columns - cols)
            if missing:
                return False, "SCHEMA_MISMATCH", f"Missing required CSV columns: {missing}"
        return True, "VERIFIED", f"Valid CSV ({len(df)} rows, {len(df.columns)} columns)."
    except Exception as exc:
        return False, "CORRUPTED", f"CSV parse failure: {exc}"


def ingest_raw_bytes(
    db: Session,
    source_id: str,
    original_filename: str,
    raw_bytes: bytes,
    publication_date: Optional[str] = None,
    schema_version: str = "v1.0",
    expected_columns: Optional[Iterable[str]] = None,
    archive_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Store raw source payload immutably (chmod 0444), rejecting duplicate checksums & recording invalid/corrupted files."""
    target_dir = archive_dir or DEFAULT_RAW_ARCHIVE_DIR
    target_dir.mkdir(parents=True, exist_ok=True)

    sha256 = compute_bytes_sha256(raw_bytes)
    safe_name = Path(original_filename).name.replace(" ", "_")

    # Reject exact duplicate checksums without overwriting prior verified artifact!
    existing = db.execute(
        select(RawDataArchiveRecord).where(
            RawDataArchiveRecord.sha256_checksum == sha256,
            RawDataArchiveRecord.ingestion_status.in_(("VERIFIED", "REPROCESSED")),
        )
    ).scalar_one_or_none()
    if existing is not None:
        dup_id = f"ARCH-DUP-{uuid.uuid4().hex[:8].upper()}"
        dup_rec = RawDataArchiveRecord(
            archive_id=dup_id,
            source_id=source_id,
            original_filename=safe_name,
            storage_uri=existing.storage_uri,
            sha256_checksum=sha256,
            byte_size=len(raw_bytes),
            publication_date=publication_date,
            schema_version=schema_version,
            ingestion_status="DUPLICATE_REJECTED",
            validation_notes=f"Rejected duplicate payload matching verified archive {existing.archive_id}. Original retained untouched.",
        )
        db.add(dup_rec)
        db.commit()
        return {
            "archive_id": dup_id,
            "ingestion_status": "DUPLICATE_REJECTED",
            "duplicate_of": existing.archive_id,
            "sha256_checksum": sha256,
            "storage_uri": existing.storage_uri,
            "validation_notes": dup_rec.validation_notes,
        }

    exp_cols = {c.strip().lower() for c in expected_columns} if expected_columns else None
    ok, status, notes = _validate_raw_schema(raw_bytes, safe_name, exp_cols)
    archive_id = f"ARCH-{source_id[:14].upper()}-{uuid.uuid4().hex[:8].upper()}"

    if not ok:
        bad_rec = RawDataArchiveRecord(
            archive_id=archive_id,
            source_id=source_id,
            original_filename=safe_name,
            storage_uri="QUARANTINED_NOT_STORED",
            sha256_checksum=sha256,
            byte_size=len(raw_bytes),
            publication_date=publication_date,
            schema_version=schema_version,
            ingestion_status=status,
            validation_notes=notes,
        )
        db.add(bad_rec)
        db.commit()
        return {
            "archive_id": archive_id,
            "ingestion_status": status,
            "sha256_checksum": sha256,
            "storage_uri": "QUARANTINED_NOT_STORED",
            "validation_notes": notes,
        }

    dest = target_dir / f"{archive_id}_{safe_name}"
    dest.write_bytes(raw_bytes)
    os.chmod(dest, 0o444)  # Enforce OS-level read-only immutability on archived raw file

    rec = RawDataArchiveRecord(
        archive_id=archive_id,
        source_id=source_id,
        original_filename=safe_name,
        storage_uri=str(dest),
        sha256_checksum=sha256,
        byte_size=len(raw_bytes),
        publication_date=publication_date,
        schema_version=schema_version,
        ingestion_status="VERIFIED",
        validation_notes=notes,
    )
    db.add(rec)
    db.commit()
    return {
        "archive_id": archive_id,
        "ingestion_status": "VERIFIED",
        "sha256_checksum": sha256,
        "storage_uri": str(dest),
        "byte_size": len(raw_bytes),
        "validation_notes": notes,
    }


def verify_raw_archive_checksum(db: Session, archive_id: str) -> Dict[str, Any]:
    """Verify disk file integrity against persisted immutable SHA-256 digest."""
    rec = db.execute(select(RawDataArchiveRecord).where(RawDataArchiveRecord.archive_id == archive_id)).scalar_one_or_none()
    if rec is None:
        raise FileNotFoundError(f"Archive '{archive_id}' not found.")
    path = Path(rec.storage_uri)
    if not path.exists():
        rec.ingestion_status = "CORRUPTED"
        rec.validation_notes = f"Archived file missing at {rec.storage_uri}"
        db.commit()
        return {"archive_id": archive_id, "checksum_match": False, "ingestion_status": "CORRUPTED", "reason": rec.validation_notes}

    actual_sha = compute_bytes_sha256(path.read_bytes())
    match = actual_sha == rec.sha256_checksum
    if not match:
        rec.ingestion_status = "CORRUPTED"
        rec.validation_notes = f"Checksum mismatch! expected={rec.sha256_checksum} actual={actual_sha}"
        db.commit()
    return {
        "archive_id": archive_id,
        "checksum_match": match,
        "expected_sha256": rec.sha256_checksum,
        "actual_sha256": actual_sha,
        "ingestion_status": rec.ingestion_status,
    }


def reprocess_raw_archive(db: Session, archive_id: str) -> Dict[str, Any]:
    """Verify checksum integrity and safely re-parse immutable bytes without touching source file."""
    chk = verify_raw_archive_checksum(db, archive_id)
    if not chk["checksum_match"]:
        raise ValueError(f"Cannot reprocess corrupted archive {archive_id}: {chk.get('reason')}")
    rec = db.execute(select(RawDataArchiveRecord).where(RawDataArchiveRecord.archive_id == archive_id)).scalar_one()
    raw_bytes = Path(rec.storage_uri).read_bytes()
    rec.reprocessed_count += 1
    rec.ingestion_status = "REPROCESSED"
    db.commit()

    row_count = 0
    if rec.original_filename.lower().endswith(".csv"):
        row_count = len(pd.read_csv(io.BytesIO(raw_bytes)))
    elif rec.original_filename.lower().endswith(".json"):
        obj = json.loads(raw_bytes.decode("utf-8"))
        row_count = len(obj) if isinstance(obj, list) else 1

    return {
        "archive_id": archive_id,
        "ingestion_status": rec.ingestion_status,
        "reprocessed_count": rec.reprocessed_count,
        "parsed_records": row_count,
        "sha256_checksum": rec.sha256_checksum,
    }

"""Phase 14 Module 6: Immutable Versioned Dataset Snapshots."""

from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import DatasetSnapshot


def compute_snapshot_hash(payload: Dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def create_immutable_dataset_snapshot(
    db: Session,
    snapshot_id: str,
    name: str,
    security_universe_version: str,
    corporate_action_version: str,
    constituent_version: str,
    included_security_ids: List[str],
    date_start: str,
    date_end: str,
    source_checksums: Dict[str, str],
    missing_data_report: Dict[str, Any],
    completeness_score: float,
    requested_classification: str,
) -> Dict[str, Any]:
    """Create an immutable versioned dataset snapshot; rejects overwrites and blocks false PIT_VERIFIED labels."""
    existing = db.execute(select(DatasetSnapshot).where(DatasetSnapshot.snapshot_id == snapshot_id)).scalar_one_or_none()
    if existing is not None:
        raise ValueError(f"DatasetSnapshot '{snapshot_id}' is immutable and already exists. Mint a new snapshot ID instead.")

    # Never allow POINT_IN_TIME_VERIFIED if missing delisted/merged or unverified sources or completeness < 0.90!
    has_missing = (
        int(missing_data_report.get("delisted_missing_count", 0)) > 0
        or int(missing_data_report.get("unverified_feeds_count", 0)) > 0
        or float(completeness_score) < 0.90
        or not bool(missing_data_report.get("official_constituents_verified", False))
    )
    enforced_class = requested_classification
    if has_missing and requested_classification == "POINT_IN_TIME_VERIFIED":
        enforced_class = "SURVIVORSHIP_BIASED" if int(missing_data_report.get("delisted_missing_count", 0)) > 0 else "PARTIALLY_VERIFIED"

    hash_input = {
        "snapshot_id": snapshot_id,
        "security_universe_version": security_universe_version,
        "corporate_action_version": corporate_action_version,
        "constituent_version": constituent_version,
        "included_security_ids": sorted(included_security_ids),
        "date_start": date_start,
        "date_end": date_end,
        "source_checksums": source_checksums,
        "pit_classification": enforced_class,
        "completeness_score": round(float(completeness_score), 4),
    }
    frozen_hash = compute_snapshot_hash(hash_input)

    snap = DatasetSnapshot(
        snapshot_id=snapshot_id,
        name=name,
        security_universe_version=security_universe_version,
        corporate_action_version=corporate_action_version,
        constituent_version=constituent_version,
        included_security_ids=sorted(included_security_ids),
        date_start=date_start,
        date_end=date_end,
        source_checksums=source_checksums,
        missing_data_report=missing_data_report,
        completeness_score=round(float(completeness_score), 4),
        pit_classification=enforced_class,
        frozen_hash=frozen_hash,
    )
    db.add(snap)
    db.commit()
    return {
        "snapshot_id": snap.snapshot_id,
        "pit_classification": snap.pit_classification,
        "completeness_score": snap.completeness_score,
        "frozen_hash": snap.frozen_hash,
        "included_securities_count": len(snap.included_security_ids),
        "date_range": f"{date_start}..{date_end}",
    }

"""Phase 16A Module 4: Authorized Sample File Validation Workflow (Separate from Full Archive Validation)."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Set
import uuid

import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.db.models import SampleDataValidationRun
from app.market_data.calendar import is_market_holiday
from app.market_data.institutional.raw_vault import DEFAULT_RAW_ARCHIVE_DIR, compute_bytes_sha256

ISIN_PATTERN = re.compile(r"^IN[A-Z0-9]{10}$")

# Explicitly documented provider/exchange sample schemas accepted for structural validation
DOCUMENTED_SCHEMAS: Dict[str, Dict[str, Any]] = {
    "NSE_BHAVCOPY": {
        "formats": {"CSV"},
        "required_cols": {"symbol", "open", "high", "low", "close"},
        "optional_cols": {"isin", "exchange", "bar_date", "date", "timestamp", "volume", "series"},
        "date_cols": ("bar_date", "timestamp", "date"),
    },
    "BSE_BHAVCOPY": {
        "formats": {"CSV"},
        "required_cols": {"symbol", "open", "high", "low", "close"},
        "optional_cols": {"sc_code", "isin", "exchange", "bar_date", "date", "volume"},
        "date_cols": ("bar_date", "date", "trd_dt"),
    },
    "EODHD_EOD_SAMPLE": {
        "formats": {"CSV", "JSON"},
        "required_cols": {"symbol", "date", "open", "high", "low", "close", "volume"},
        "optional_cols": {"adjusted_close", "isin", "exchange"},
        "date_cols": ("date", "bar_date"),
    },
    "KITE_TRUEDATA_OHLCV": {
        "formats": {"CSV", "JSON"},
        "required_cols": {"symbol", "open", "high", "low", "close", "volume"},
        "optional_cols": {"date", "timestamp", "bar_date", "exchange", "isin"},
        "date_cols": ("timestamp", "date", "bar_date"),
    },
    "CMIE_PROWESSDX_SAMPLE": {
        "formats": {"CSV"},
        "required_cols": {"symbol", "open", "high", "low", "close"},
        "optional_cols": {"co_code", "isin", "exchange", "bar_date", "date", "volume"},
        "date_cols": ("bar_date", "date"),
    },
}


def validate_sample_payload(
    db: Session,
    provider_id: str,
    original_filename: str,
    raw_bytes: bytes,
    acquisition_date: str,
    license_or_sample_authorization: str,
    schema_name: str,
    expected_exchange: str = "NSE",
    archive_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """Preserve original bytes (chmod 0444), compute SHA-256, run all 15 validations, never equate sample with full archive."""
    sample_id = f"SMP-{uuid.uuid4().hex[:10].upper()}"
    safe_name = Path(original_filename).name.replace(" ", "_")
    target_dir = (archive_dir or DEFAULT_RAW_ARCHIVE_DIR) / "samples"
    target_dir.mkdir(parents=True, exist_ok=True)
    sha256 = compute_bytes_sha256(raw_bytes)

    auth_text = (license_or_sample_authorization or "").strip()
    if not auth_text or "UNAUTHORIZED" in auth_text.upper():
        raise ValueError("Valid sample authorization or evaluation license metadata is required.")

    ext = Path(safe_name).suffix.lower()
    file_format = "CSV" if ext in (".csv", ".txt") else ("JSON" if ext == ".json" else "UNKNOWN")

    schema_key = schema_name.strip().upper()
    schema_spec = DOCUMENTED_SCHEMAS.get(schema_key)
    schema_documented = schema_spec is not None and file_format in schema_spec["formats"]

    # Always preserve original file immutably before integrity inspection
    dest = target_dir / f"{sample_id}_{safe_name}"
    dest.write_bytes(raw_bytes)
    os.chmod(dest, 0o444)

    findings: List[Dict[str, Any]] = []
    checks: Dict[str, Any] = {
        "schema_documented": schema_documented,
        "trading_dates_valid": False,
        "isin_valid": False,
        "exchange_symbol_valid": False,
        "ohlc_relationships_valid": False,
        "volume_valid": False,
        "duplicate_records": 0,
        "missing_sessions_detected": 0,
        "ca_discontinuities_detected": 0,
    }

    if not schema_documented:
        findings.append({"severity": "CRITICAL", "check": "SCHEMA_DOCUMENTED", "detail": f"Schema '{schema_name}' with format '{file_format}' is not documented."})
        rec = SampleDataValidationRun(
            sample_id=sample_id,
            provider_id=provider_id,
            original_filename=safe_name,
            file_format=file_format,
            archive_storage_uri=str(dest),
            sha256_checksum=sha256,
            byte_size=len(raw_bytes),
            acquisition_date=acquisition_date,
            license_or_sample_authorization=auth_text,
            schema_documented=False,
            validation_status="REJECTED_SCHEMA",
            sample_only_disclaimer="SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE",
            rows_parsed=0,
            valid_rows=0,
            checks_summary=checks,
            findings=findings,
        )
        db.add(rec)
        db.commit()
        return _serialize_sample(rec)

    # Parse UTF-8 CSV or JSON
    try:
        text = raw_bytes.decode("utf-8")
        if file_format == "JSON":
            parsed = json.loads(text)
            if not isinstance(parsed, list):
                raise ValueError("JSON sample must be a list of objects.")
            df = pd.DataFrame(parsed)
        else:
            df = pd.read_csv(io.StringIO(text))
    except Exception as exc:
        findings.append({"severity": "CRITICAL", "check": "PARSE", "detail": f"Corrupted payload: {exc}"})
        rec = SampleDataValidationRun(
            sample_id=sample_id,
            provider_id=provider_id,
            original_filename=safe_name,
            file_format=file_format,
            archive_storage_uri=str(dest),
            sha256_checksum=sha256,
            byte_size=len(raw_bytes),
            acquisition_date=acquisition_date,
            license_or_sample_authorization=auth_text,
            schema_documented=True,
            validation_status="QUARANTINED_CORRUPTED",
            sample_only_disclaimer="SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE",
            rows_parsed=0,
            valid_rows=0,
            checks_summary=checks,
            findings=findings,
        )
        db.add(rec)
        db.commit()
        return _serialize_sample(rec)

    df.columns = [str(c).strip().lower() for c in df.columns]
    cols_set: Set[str] = set(df.columns)
    missing_cols = sorted(schema_spec["required_cols"] - cols_set)
    date_col = next((c for c in schema_spec["date_cols"] if c in cols_set), None)
    if missing_cols or date_col is None or df.empty:
        findings.append(
            {
                "severity": "CRITICAL",
                "check": "SCHEMA_COLUMNS",
                "detail": f"Missing required columns {missing_cols} or date column from {schema_spec['date_cols']}.",
            }
        )
        rec = SampleDataValidationRun(
            sample_id=sample_id,
            provider_id=provider_id,
            original_filename=safe_name,
            file_format=file_format,
            archive_storage_uri=str(dest),
            sha256_checksum=sha256,
            byte_size=len(raw_bytes),
            acquisition_date=acquisition_date,
            license_or_sample_authorization=auth_text,
            schema_documented=True,
            validation_status="REJECTED_SCHEMA",
            sample_only_disclaimer="SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE",
            rows_parsed=len(df),
            valid_rows=0,
            checks_summary=checks,
            findings=findings,
        )
        db.add(rec)
        db.commit()
        return _serialize_sample(rec)

    valid_rows = 0
    date_errs = 0
    isin_errs = 0
    ex_sym_errs = 0
    ohlc_errs = 0
    vol_errs = 0
    dup_count = 0
    ca_disc_count = 0
    seen_keys: Set[tuple[str, str, str]] = set()
    dates_by_sym: Dict[str, List[str]] = {}
    closes_by_sym: Dict[str, List[tuple[str, float]]] = {}

    for idx, row in df.iterrows():
        row_ok = True
        sym = str(row.get("symbol", "")).strip().upper()
        ex = str(row.get("exchange", expected_exchange)).strip().upper()
        if not sym or sym == "NAN" or ex not in ("NSE", "BSE"):
            ex_sym_errs += 1
            row_ok = False

        raw_dt = str(row.get(date_col, "")).strip()
        try:
            d = pd.Timestamp(raw_dt).date()
            d_iso = d.isoformat()
            if is_market_holiday(d, ex):
                findings.append({"severity": "MEDIUM", "check": "TRADING_DATE", "detail": f"Row {idx}: holiday candle {d_iso} on {ex}"})
                date_errs += 1
                row_ok = False
        except Exception:
            d_iso = raw_dt
            date_errs += 1
            row_ok = False

        if "isin" in cols_set:
            isin_val = str(row.get("isin", "")).strip().upper()
            if not ISIN_PATTERN.match(isin_val):
                isin_errs += 1
                row_ok = False

        key = (ex, sym, d_iso)
        if key in seen_keys:
            dup_count += 1
            row_ok = False
        seen_keys.add(key)

        try:
            o = float(row["open"])
            h = float(row["high"])
            l = float(row["low"])
            c = float(row["close"])
            if min(o, h, l, c) <= 0 or l > min(o, c) or h < max(o, c) or l > h:
                ohlc_errs += 1
                row_ok = False
        except Exception:
            ohlc_errs += 1
            c = 0.0
            row_ok = False

        if "volume" in cols_set:
            try:
                v = float(row["volume"])
                if v < 0:
                    vol_errs += 1
                    row_ok = False
            except Exception:
                vol_errs += 1
                row_ok = False

        if row_ok:
            valid_rows += 1
            dates_by_sym.setdefault(sym, []).append(d_iso)
            closes_by_sym.setdefault(sym, []).append((d_iso, c))

    # Missing trading sessions & CA discontinuity per symbol inside sample range
    missing_sess = 0
    for sym, dlist in dates_by_sym.items():
        if len(dlist) >= 2:
            sd = sorted(set(dlist))
            expected = [
                dt.date().isoformat()
                for dt in pd.bdate_range(pd.Timestamp(sd[0]).date(), pd.Timestamp(sd[-1]).date())
                if not is_market_holiday(dt.date(), expected_exchange)
            ]
            gap = max(0, len(expected) - len(sd))
            missing_sess += gap
            if gap > 0:
                findings.append({"severity": "LOW", "check": "MISSING_SESSIONS", "detail": f"{sym}: {gap} missing session(s) between {sd[0]} and {sd[-1]}."})

    for sym, clist in closes_by_sym.items():
        clist.sort(key=lambda x: x[0])
        for i in range(1, len(clist)):
            prev_dt, prev_c = clist[i - 1]
            cur_dt, cur_c = clist[i]
            if prev_c > 0 and abs(cur_c - prev_c) / prev_c > 0.25:
                ca_disc_count += 1
                findings.append(
                    {
                        "severity": "HIGH",
                        "check": "CA_DISCONTINUITY",
                        "detail": f"{sym}: {prev_dt}->{cur_dt} jump {prev_c}->{cur_c} (>25%); verify split/bonus or unadjusted raw event.",
                    }
                )

    checks["trading_dates_valid"] = date_errs == 0
    checks["isin_valid"] = isin_errs == 0
    checks["exchange_symbol_valid"] = ex_sym_errs == 0
    checks["ohlc_relationships_valid"] = ohlc_errs == 0
    checks["volume_valid"] = vol_errs == 0
    checks["duplicate_records"] = dup_count
    checks["missing_sessions_detected"] = missing_sess
    checks["ca_discontinuities_detected"] = ca_disc_count

    hard_fail = any(x > 0 for x in (date_errs, isin_errs, ex_sym_errs, ohlc_errs, vol_errs, dup_count))
    v_status = "REJECTED_INTEGRITY" if hard_fail else "ACCEPTED_SAMPLE_ONLY"

    if hard_fail:
        findings.append(
            {
                "severity": "CRITICAL",
                "check": "INTEGRITY_SUMMARY",
                "detail": f"Sample rejected: date_errs={date_errs}, isin_errs={isin_errs}, ex_sym_errs={ex_sym_errs}, ohlc_errs={ohlc_errs}, vol_errs={vol_errs}, dups={dup_count}.",
            }
        )

    rec = SampleDataValidationRun(
        sample_id=sample_id,
        provider_id=provider_id,
        original_filename=safe_name,
        file_format=file_format,
        archive_storage_uri=str(dest),
        sha256_checksum=sha256,
        byte_size=len(raw_bytes),
        acquisition_date=acquisition_date,
        license_or_sample_authorization=auth_text,
        schema_documented=True,
        validation_status=v_status,
        sample_only_disclaimer="SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE",
        rows_parsed=len(df),
        valid_rows=valid_rows,
        checks_summary=checks,
        findings=findings,
    )
    db.add(rec)
    db.commit()
    return _serialize_sample(rec)


def _serialize_sample(r: SampleDataValidationRun) -> Dict[str, Any]:
    return {
        "sample_id": r.sample_id,
        "provider_id": r.provider_id,
        "original_filename": r.original_filename,
        "file_format": r.file_format,
        "archive_storage_uri": r.archive_storage_uri,
        "sha256_checksum": r.sha256_checksum,
        "byte_size": r.byte_size,
        "acquisition_date": r.acquisition_date,
        "license_or_sample_authorization": r.license_or_sample_authorization,
        "schema_documented": r.schema_documented,
        "validation_status": r.validation_status,
        "sample_only_disclaimer": r.sample_only_disclaimer,
        "rows_parsed": r.rows_parsed,
        "valid_rows": r.valid_rows,
        "checks_summary": r.checks_summary,
        "findings": r.findings,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }


def list_sample_validations(db: Session, limit: int = 30) -> Dict[str, Any]:
    rows = db.execute(select(SampleDataValidationRun).order_by(desc(SampleDataValidationRun.created_at)).limit(limit)).scalars().all()
    return {
        "total_samples": len(rows),
        "documented_schemas": sorted(DOCUMENTED_SCHEMAS.keys()),
        "samples": [_serialize_sample(r) for r in rows],
    }

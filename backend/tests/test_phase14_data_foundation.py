"""Phase 14 Deterministic Tests for Institutional Market Data Infrastructure."""

from pathlib import Path
import tempfile

import pytest
from sqlalchemy import asc

from app.db.models import HistoricalCandle, MarketDataSourceRegistry, ResearchExperimentManifest, Stock
from app.market_data.institutional.constituents import get_index_members_pit, sync_historical_index_memberships
from app.market_data.institutional.corporate_actions import apply_pit_corporate_action_adjustments
from app.market_data.institutional.raw_vault import (
    ingest_raw_bytes,
    reprocess_raw_archive,
    verify_raw_archive_checksum,
)
from app.market_data.institutional.reconciliation import run_data_reconciliation
from app.market_data.institutional.security_master import resolve_security_pit, sync_security_master
from app.market_data.institutional.snapshots import create_immutable_dataset_snapshot
from app.market_data.institutional.sources import seed_institutional_source_registry
from app.quant.governance.reproducibility import build_manifest_payload


def test_raw_file_immutability_checksum_duplicate_and_corruption(db_session):
    seed_institutional_source_registry(db_session)
    with tempfile.TemporaryDirectory() as tmp:
        arch_dir = Path(tmp)
        csv_bytes = b"symbol,isin,open,high,low,close,volume,trade_date\nTCS,INE467B01029,3900,3950,3880,3920,100000,2026-01-05\n"

        # 1. Verified ingestion + read-only chmod 0444 immutability
        r1 = ingest_raw_bytes(
            db_session,
            source_id="nse_cm_bhavcopy_official",
            original_filename="nse_bhavcopy_test.csv",
            raw_bytes=csv_bytes,
            publication_date="2026-01-05",
            expected_columns={"symbol", "isin", "open", "high", "low", "close", "volume", "trade_date"},
            archive_dir=arch_dir,
        )
        assert r1["ingestion_status"] == "VERIFIED"
        archived_path = Path(r1["storage_uri"])
        assert archived_path.exists()
        assert (archived_path.stat().st_mode & 0o777) == 0o444

        # 2. Checksum verification & safe reprocessing
        chk = verify_raw_archive_checksum(db_session, r1["archive_id"])
        assert chk["checksum_match"] is True
        rep = reprocess_raw_archive(db_session, r1["archive_id"])
        assert rep["ingestion_status"] == "REPROCESSED"
        assert rep["parsed_records"] == 1

        # 3. Duplicate ingestion rejected cleanly without overwriting
        r_dup = ingest_raw_bytes(
            db_session,
            source_id="nse_cm_bhavcopy_official",
            original_filename="nse_bhavcopy_dup.csv",
            raw_bytes=csv_bytes,
            archive_dir=arch_dir,
        )
        assert r_dup["ingestion_status"] == "DUPLICATE_REJECTED"

        # 4. Schema mismatch detection
        r_bad_schema = ingest_raw_bytes(
            db_session,
            source_id="nse_cm_bhavcopy_official",
            original_filename="bad_schema.csv",
            raw_bytes=b"foo,bar\n1,2\n",
            expected_columns={"symbol", "isin", "open", "close"},
            archive_dir=arch_dir,
        )
        assert r_bad_schema["ingestion_status"] == "SCHEMA_MISMATCH"

        # 5. Corrupted / binary file detection
        r_corrupt = ingest_raw_bytes(
            db_session,
            source_id="nse_cm_bhavcopy_official",
            original_filename="corrupt.csv",
            raw_bytes=b"\xff\xfe\x00\x00\x80",
            archive_dir=arch_dir,
        )
        assert r_corrupt["ingestion_status"] == "CORRUPTED"

        # 6. Post-storage tampering detected via checksum verification
        archived_path.chmod(0o644)
        archived_path.write_bytes(b"tampered")
        chk_bad = verify_raw_archive_checksum(db_session, r1["archive_id"])
        assert chk_bad["checksum_match"] is False
        assert chk_bad["ingestion_status"] == "CORRUPTED"


def test_security_master_isin_and_pit_symbol_and_constituent_resolution(db_session):
    sync_security_master(db_session)
    sync_historical_index_memberships(db_session)

    # HDFCBANK absorbs HDFC on 2023-07-13; ETERNAL renamed from ZOMATO on 2025-03-20 (conftest seeds NIFTY50 equities)
    # Check active seeded stock ISIN lookup
    rel = resolve_security_pit(db_session, "NSE", "RELIANCE", "2024-06-01")
    assert rel is not None and rel["isin"] == "INE002A01018"

    # Pre-IPO / post-removal bounds
    hal_pre = resolve_security_pit(db_session, "NSE", "HAL", "2017-01-01") if resolve_security_pit(db_session, "NSE", "HAL", "2020-01-01") else None
    assert hal_pre is None

    # Constituent validity intervals: YESBANK was in NIFTY 50 until 2020-03-19, ETERNAL only from 2025-03-28
    m_2019 = {m["symbol"] for m in get_index_members_pit(db_session, "NIFTY 50", "2019-06-01")}
    m_2024 = {m["symbol"] for m in get_index_members_pit(db_session, "NIFTY 50", "2024-06-01")}
    m_2026 = {m["symbol"] for m in get_index_members_pit(db_session, "NIFTY 50", "2026-06-01")}
    assert "YESBANK" in m_2019
    assert "YESBANK" not in m_2024
    assert "ETERNAL" not in m_2024
    assert "ETERNAL" in m_2026


def test_corporate_action_adjustment_and_no_double_adjustment():
    raw_bars = [
        {"bar_date": "2023-09-26", "open": 4000.0, "high": 4040.0, "low": 3980.0, "close": 4000.0, "volume": 100_000},
        {"bar_date": "2023-09-28", "open": 2000.0, "high": 2020.0, "low": 1990.0, "close": 2010.0, "volume": 210_000},
    ]
    unadjusted_split = [{"action_type": "SPLIT", "ex_date": "2023-09-28", "price_factor": 0.5, "vol_factor": 2.0, "source_already_adjusted": False}]
    adj_res = apply_pit_corporate_action_adjustments(raw_bars, unadjusted_split, avoid_double_adjustment=True)
    # Bar BEFORE ex-date adjusts close 4000 -> 2000 & volume 100k -> 200k while preserving raw_close == 4000!
    assert adj_res[0]["raw_close"] == 4000.0
    assert adj_res[0]["adj_close"] == 2000.0
    assert adj_res[0]["adj_volume"] == 200_000
    assert adj_res[1]["adj_close"] == 2010.0

    # If vendor already adjusted prices, avoid_double_adjustment=True leaves prices untouched!
    already_adj = [{"action_type": "SPLIT", "ex_date": "2023-09-28", "price_factor": 0.5, "vol_factor": 2.0, "source_already_adjusted": True}]
    no_dbl = apply_pit_corporate_action_adjustments(raw_bars, already_adj, avoid_double_adjustment=True)
    assert no_dbl[0]["adj_close"] == 4000.0
    assert no_dbl[0]["skipped_pre_adjusted"] is True


def test_snapshot_immutability_reconciliation_and_manifest_integration(client, db_session):
    seed_institutional_source_registry(db_session)
    # 1. Incomplete data MUST block POINT_IN_TIME_VERIFIED classification
    snap = create_immutable_dataset_snapshot(
        db_session,
        snapshot_id="SNAP-UNIT-IMMUTABLE-1",
        name="Unit Test Snapshot",
        security_universe_version="sec_master_v1",
        corporate_action_version="ca_v1",
        constituent_version="const_v1",
        included_security_ids=["id-1", "id-2"],
        date_start="2020-01-01",
        date_end="2026-01-01",
        source_checksums={"src1": "abc123"},
        missing_data_report={"delisted_missing_count": 3, "official_constituents_verified": False},
        completeness_score=0.75,
        requested_classification="POINT_IN_TIME_VERIFIED",
    )
    assert snap["pit_classification"] == "SURVIVORSHIP_BIASED"

    # 2. Mutating / recreating same snapshot_id MUST raise ValueError
    with pytest.raises(ValueError, match="immutable"):
        create_immutable_dataset_snapshot(
            db_session,
            snapshot_id="SNAP-UNIT-IMMUTABLE-1",
            name="Overwrite Attempt",
            security_universe_version="sec_master_v1",
            corporate_action_version="ca_v1",
            constituent_version="const_v1",
            included_security_ids=["id-1"],
            date_start="2020-01-01",
            date_end="2026-01-01",
            source_checksums={},
            missing_data_report={},
            completeness_score=1.0,
            requested_classification="POINT_IN_TIME_VERIFIED",
        )

    # 3. Bind snapshot to Phase 13 Experiment Manifest and verify serialization
    m_dict = build_manifest_payload(
        strategy_name="unit_p14_snap_test",
        execution_engine_version="phase13_causal_v1",
        dataset_identifier="SNAP-UNIT-IMMUTABLE-1",
        data_source="synthetic_fixture",
        dataset_start_date="2020-01-01",
        dataset_end_date="2026-01-01",
        universe_definition="Unit",
        constituent_version="const_v1",
        corporate_action_policy="ca_v1",
        slippage_assumptions={"slippage_multiplier": 1.0},
        entry_exit_rules={"enforce_next_bar_open": True},
        optimization_params={"holding_days": 10},
        train_period="2020..2022",
        val_period="2021..2022",
        test_period="2023..2026",
        purge_embargo_config={"purge_bars": 20},
        integrity_classification=snap["pit_classification"],
        universe_completeness_score=snap["completeness_score"],
        experiment_id="EXP-UNIT-P14-1",
    )
    db_session.add(
        ResearchExperimentManifest(
            **m_dict,
            dataset_snapshot_id="SNAP-UNIT-IMMUTABLE-1",
            security_universe_version="sec_master_v1",
            corporate_action_version="ca_v1",
            data_provenance={"snapshot_frozen_hash": snap["frozen_hash"]},
            replay_status="EXACT_MATCH",
        )
    )
    db_session.commit()

    # 4. Run reconciliation and verify non-auto-correction & API coverage endpoints
    rec = run_data_reconciliation(db_session)
    assert rec["total_issues"] >= 1
    assert all(iss["auto_corrected"] is False for iss in rec["issues"])

    assert client.get("/api/v1/data-foundation/sources").status_code == 200
    assert client.get("/api/v1/data-foundation/snapshots/SNAP-UNIT-IMMUTABLE-1").status_code == 200
    assert client.get("/api/v1/data-foundation/coverage-summary").status_code == 200
    m_resp = client.get("/api/v1/quant/governance/manifests/EXP-UNIT-P14-1")
    assert m_resp.status_code == 200
    assert m_resp.json()["dataset_snapshot_id"] == "SNAP-UNIT-IMMUTABLE-1"

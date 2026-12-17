"""Phase 16A Deterministic Verification Tests covering Evaluation, Procurement, Hardening, Benchmarks & Samples."""

import pytest

from app.core.config import Settings
from app.core.security import create_access_token, hash_password
from app.db.models import User
from app.market_data.institutional.coverage_benchmark import BENCHMARK_UNIVERSE, run_provider_coverage_benchmark
from app.market_data.institutional.delisted_recovery import evaluate_v2_snapshot_readiness
from app.market_data.institutional.licensed_adapters import (
    AdapterState,
    EodhdIndiaHistoricalAdapter,
    ProviderAuthError,
    ProviderRateLimitError,
    SlidingWindowRateLimiter,
    ZerodhaKiteHistoricalAdapter,
    map_to_adapter_state,
    redact_credentials,
    record_provider_request,
    sync_provider_onboarding_status,
)
from app.market_data.institutional.multi_source_reconciliation import (
    MultiSourceToleranceConfig,
    reconcile_multi_source_records,
)
from app.market_data.institutional.procurement_registry import (
    PROCUREMENT_WORKFLOW_STATES,
    list_procurement_records,
    seed_default_procurement_records,
    upsert_procurement_record,
)
from app.market_data.institutional.provider_comparison import build_provider_comparison_report, sync_provider_evaluations
from app.market_data.institutional.sample_validation import validate_sample_payload
from app.market_data.institutional.security_master import sync_security_master
from app.market_data.institutional.snapshots import create_immutable_dataset_snapshot


def test_provider_evaluation_guardrails_and_evidence_classification(db_session):
    sync_provider_evaluations(db_session)
    report = build_provider_comparison_report(db_session)
    assert report["total_providers_evaluated"] == 6
    by_id = {p["provider_id"]: p for p in report["providers"]}

    # Kite Connect INR 500/mo must not be confused with delisted or PIT index support
    kite = by_id["zerodha_kite_connect"]
    assert kite["published_pricing"]["has_public_pricing"] is True
    assert kite["delisted_coverage"]["status"] == "NOT_SUPPORTED"
    assert kite["index_constituent_coverage"]["status"] == "NOT_SUPPORTED"

    # TrueData Velocity desktop pricing separated from commercial API
    td = by_id["truedata"]
    assert td["published_pricing"]["has_public_pricing"] is False
    assert td["delisted_coverage"]["status"] == "REQUIRES_VENDOR_CONFIRMATION"

    # EODHD must never be classified as official exchange feed
    eod = by_id["eodhd"]
    assert "NOT an official" in eod["evaluation_notes"]
    assert eod["index_constituent_coverage"]["status"] == "NOT_SUPPORTED"

    # CMIE evaluated as supplementary research source
    cmie = by_id["cmie_prowessdx"]
    assert "supplementary" in cmie["evaluation_notes"].lower()
    assert cmie["delisted_coverage"]["status"] == "VERIFIED"


def test_procurement_workflow_secret_rejection_and_manual_quote(db_session):
    seeded = seed_default_procurement_records(db_session)
    assert len(seeded) == 6
    assert all(r["contact_status"] == "NOT_CONTACTED" for r in seeded)
    assert all(r["quotation_received"] is False for r in seeded)

    # Reject API secrets in procurement payloads
    with pytest.raises(ValueError, match="MUST NOT store credentials"):
        upsert_procurement_record(
            db_session,
            {
                "provider_id": "eodhd",
                "provider_name": "EODHD",
                "contact_status": "INFORMATION_REQUESTED",
                "api_key": "should_never_be_stored",
            },
        )

    # Reject invalid workflow enum
    with pytest.raises(ValueError, match="Invalid procurement contact_status"):
        upsert_procurement_record(
            db_session,
            {"provider_id": "eodhd", "provider_name": "EODHD", "contact_status": "FAKE_STATUS"},
        )

    # Valid manual quote progression
    updated = upsert_procurement_record(
        db_session,
        {
            "procurement_code": "PROC-EODHD-01",
            "provider_id": "eodhd",
            "provider_name": "EOD Historical Data (EODHD)",
            "contact_status": "QUOTATION_RECEIVED",
            "inquiry_date": "2026-12-16",
            "quotation_received": True,
            "cost_currency": "USD",
            "monthly_recurring_cost": 99.99,
            "annual_cost": 999.0,
            "approval_status": "AWAITING_OWNER_DECISION",
        },
    )
    assert updated["contact_status"] == "QUOTATION_RECEIVED"
    assert updated["quotation_received"] is True
    assert list_procurement_records(db_session)["status_counts"]["QUOTATION_RECEIVED"] == 1


def test_adapter_hardening_8_states_redaction_and_pagination_cycle(db_session):
    secret_settings = Settings(
        SECRET_KEY="x" * 64,
        KITE_API_KEY="kite_secret_abc123",
        KITE_ACCESS_TOKEN="kite_tok_supersecret99",
        EODHD_API_TOKEN="eodhd_live_secret_token_42",
    )
    scrubbed = redact_credentials(
        "Failed request https://eodhd.com/api/eod/TCS.NSE?api_token=eodhd_live_secret_token_42 token=kite_tok_supersecret99",
        secret_settings,
    )
    assert "eodhd_live_secret_token_42" not in scrubbed
    assert "kite_tok_supersecret99" not in scrubbed
    assert "[REDACTED]" in scrubbed

    log = record_provider_request(
        db_session,
        provider_id="eodhd_india_delisted",
        interface="fetch_historical_daily_ohlcv",
        symbol="TCS",
        status_code=401,
        outcome="AUTH_ERROR",
        error_detail="Rejected api_token=eodhd_live_secret_token_42",
    )
    assert "eodhd_live_secret_token_42" not in (log["error_detail"] or "")

    # 8-state mapping & HTTP/credentials alone never grants INGESTION_APPROVED
    assert map_to_adapter_state("MISSING_CREDENTIALS", False) == AdapterState.MISSING_CREDENTIALS
    assert map_to_adapter_state("AUTH_FAILED", False) == AdapterState.AUTHENTICATION_FAILED
    assert map_to_adapter_state("LICENSE_UNVERIFIED", False) == AdapterState.LICENSE_UNVERIFIED
    assert map_to_adapter_state("CONNECTED", license_verified=True, sample_validated=False) == AdapterState.CONNECTION_VERIFIED
    assert map_to_adapter_state("CONNECTED", license_verified=True, sample_validated=True) == AdapterState.INGESTION_APPROVED

    cap = ZerodhaKiteHistoricalAdapter(secret_settings).get_capability_profile()
    assert cap["http_ok_proves_license"] is False
    assert cap["payload_checksum_algo"] == "SHA-256"

    # Duplicate pagination cursor loop protection + rate limit
    class ActiveDummy(EodhdIndiaHistoricalAdapter):
        def check_credentials_and_license(self):
            return True, "CONNECTED", "ok"

    ad = ActiveDummy(secret_settings, rate_limiter=SlidingWindowRateLimiter(50, sleep_fn=lambda _: None), sleep_fn=lambda _: None)
    with pytest.raises(Exception, match="Duplicate pagination cursor"):
        ad.fetch_paginated(lambda c: ([{"symbol": "TCS"}], "loop_cursor"))


def test_sample_file_validation_schema_ohlc_isin_and_disclaimer(db_session, tmp_path):
    # 1. Valid vendor CSV sample -> ACCEPTED_SAMPLE_ONLY (never full archive verified!)
    good_csv = (
        "symbol,exchange,isin,bar_date,open,high,low,close,volume\n"
        "RELIANCE,NSE,INE002A01018,2026-12-01,1280,1295,1275,1290,1500000\n"
        "RELIANCE,NSE,INE002A01018,2026-12-02,1290,1300,1285,1298,1200000\n"
    ).encode("utf-8")
    ok_res = validate_sample_payload(
        db_session,
        provider_id="nse_data_analytics",
        original_filename="nse_sample_2d.csv",
        raw_bytes=good_csv,
        acquisition_date="2026-12-16",
        license_or_sample_authorization="NSE Evaluation Sample Authorization Ref#01",
        schema_name="NSE_BHAVCOPY",
        expected_exchange="NSE",
        archive_dir=tmp_path,
    )
    assert ok_res["validation_status"] == "ACCEPTED_SAMPLE_ONLY"
    assert ok_res["sample_only_disclaimer"] == "SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE"
    assert len(ok_res["sha256_checksum"]) == 64

    # 2. Unknown schema rejected
    bad_schema = validate_sample_payload(
        db_session,
        provider_id="unknown_vendor",
        original_filename="custom.csv",
        raw_bytes=good_csv,
        acquisition_date="2026-12-16",
        license_or_sample_authorization="Sample Ref#02",
        schema_name="UNDOCUMENTED_SCHEMA",
        archive_dir=tmp_path,
    )
    assert bad_schema["validation_status"] == "REJECTED_SCHEMA"

    # 3. Bad OHLC, bad ISIN, duplicate & CA jump > 25% rejected
    bad_csv = (
        "symbol,exchange,isin,bar_date,open,high,low,close,volume\n"
        "INFY,NSE,BAD_ISIN,2026-12-01,1500,1490,1510,1505,-10\n"
        "INFY,NSE,INE009A01021,2026-12-01,1500,1520,1490,1510,100\n"
    ).encode("utf-8")
    bad_int = validate_sample_payload(
        db_session,
        provider_id="nse_data_analytics",
        original_filename="nse_corrupt_ohlc.csv",
        raw_bytes=bad_csv,
        acquisition_date="2026-12-16",
        license_or_sample_authorization="Sample Ref#03",
        schema_name="NSE_BHAVCOPY",
        archive_dir=tmp_path,
    )
    assert bad_int["validation_status"] == "REJECTED_INTEGRITY"
    assert bad_int["checks_summary"]["ohlc_relationships_valid"] is False
    assert bad_int["checks_summary"]["isin_valid"] is False


def test_coverage_benchmark_categories_reconciliation_v2_and_api_rbac(client, db_session):
    sync_security_master(db_session)
    sync_provider_onboarding_status(db_session)
    sync_provider_evaluations(db_session)
    seed_default_procurement_records(db_session)

    # Benchmark universe covers A..J and all 17 priority entities
    categories = {s.category for s in BENCHMARK_UNIVERSE}
    assert categories == {"A", "B", "C", "D", "E", "F", "G", "H", "I", "J"}
    priority_17 = {s.symbol for s in BENCHMARK_UNIVERSE if s.priority_17}
    assert len(priority_17) == 17

    # Unlicensed NSE benchmark must show 0.0% across all categories (never fake verified)
    nse_bmk = run_provider_coverage_benchmark(db_session, provider_id="nse_data_analytics", persist=True)
    for k in ("active_securities_pct", "delisted_securities_pct", "historical_constituents_pct", "bse_securities_pct"):
        assert nse_bmk["category_scores"][k] == 0.0

    # V2 12-gate readiness stays BLOCKED_UNLICENSED
    v2 = evaluate_v2_snapshot_readiness(db_session)
    assert v2["status"] == "BLOCKED_UNLICENSED"
    assert len(v2["mandatory_gates"]) == 12
    assert any(g["status"] == "BLOCKED" for g in v2["mandatory_gates"])

    # Snapshot PIT guard still compatible with manifests
    snap = create_immutable_dataset_snapshot(
        db_session,
        snapshot_id="SNAP-TEST-P16A",
        name="P16A compatibility snapshot",
        security_universe_version="u_v2",
        corporate_action_version="ca_v1",
        constituent_version="c_v1",
        included_security_ids=["SEC-1"],
        date_start="2020-01-01",
        date_end="2026-12-11",
        source_checksums={"test": "abc"},
        missing_data_report={"delisted_missing_count": 12, "official_constituents_verified": False},
        completeness_score=0.5,
        requested_classification="POINT_IN_TIME_VERIFIED",
    )
    assert snap["pit_classification"] == "SURVIVORSHIP_BIASED"

    # Multi-source reconciliation does not pick price winner
    recon = reconcile_multi_source_records(
        db_session,
        "yahoo_finance_delayed",
        [{"exchange": "NSE", "symbol": "TCS", "bar_date": "2026-12-01", "open": 4000, "high": 4050, "low": 3990, "close": 4020, "volume": 1000}],
        "nse_cm_bhavcopy_official",
        [{"exchange": "NSE", "symbol": "TCS", "bar_date": "2026-12-01", "open": 4000, "high": 4050, "low": 3990, "close": 4120, "volume": 1000}],
        MultiSourceToleranceConfig(),
    )
    assert recon["discrepancies"][0]["reconciliation_decision"] == "MANUAL_REVIEW_REQUIRED"

    # RBAC API checks on new Phase 16A endpoints
    viewer = User(email="p16a_viewer@aegisquant.in", full_name="Viewer", hashed_password=hash_password("Secret123!"), role="viewer", is_active=True)
    analyst = User(email="p16a_analyst@aegisquant.in", full_name="Analyst", hashed_password=hash_password("Secret123!"), role="analyst", is_active=True)
    db_session.add_all([viewer, analyst])
    db_session.commit()
    tv = create_access_token(str(viewer.id), role="viewer")
    ta = create_access_token(str(analyst.id), role="analyst")

    assert client.get("/api/v1/data-foundation/providers/evaluation").status_code == 200
    assert client.get("/api/v1/data-foundation/providers/comparison").status_code == 200
    assert client.get("/api/v1/data-foundation/providers/capabilities").status_code == 200
    assert client.get("/api/v1/data-foundation/procurement").status_code == 200
    assert client.get("/api/v1/data-foundation/coverage-benchmark").status_code == 200
    assert client.get("/api/v1/data-foundation/sample-validation").status_code == 200
    assert client.get("/api/v1/data-foundation/v2-readiness").status_code == 200

    # Viewer blocked (403) on POST writes; analyst succeeds (200)
    assert client.post("/api/v1/data-foundation/coverage-benchmark/run", json={"provider_id": "yahoo_finance_delayed"}, headers={"Authorization": f"Bearer {tv}"}).status_code == 403
    assert client.post("/api/v1/data-foundation/coverage-benchmark/run", json={"provider_id": "yahoo_finance_delayed"}, headers={"Authorization": f"Bearer {ta}"}).status_code == 200
    assert client.post(
        "/api/v1/data-foundation/procurement",
        json={"provider_id": "eodhd", "provider_name": "EODHD", "contact_status": "INFORMATION_REQUESTED"},
        headers={"Authorization": f"Bearer {ta}"},
    ).status_code == 200

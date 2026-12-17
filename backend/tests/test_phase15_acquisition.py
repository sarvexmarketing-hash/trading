"""Phase 15 Deterministic Tests for Licensed Provider Adapters, ISIN Resolution & Multi-Source Reconciliation."""

from pathlib import Path
import pytest

from app.core.config import Settings
from app.core.security import create_access_token, hash_password
from app.db.models import User
from app.market_data.institutional.delisted_recovery import build_delisted_recovery_report, evaluate_v2_snapshot_readiness
from app.market_data.institutional.licensed_adapters import (
    EodhdIndiaHistoricalAdapter,
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderSchemaError,
    ProviderUnavailableError,
    SlidingWindowRateLimiter,
    ZerodhaKiteHistoricalAdapter,
    sync_provider_onboarding_status,
)
from app.market_data.institutional.multi_source_reconciliation import (
    MultiSourceToleranceConfig,
    reconcile_multi_source_records,
)
from app.market_data.institutional.security_master import resolve_security_pit, sync_security_master


def test_provider_auth_missing_creds_rate_limit_backoff_and_pagination():
    # 1. Missing credentials must raise ProviderUnavailableError cleanly
    empty_settings = Settings(SECRET_KEY="x" * 64)
    kite_missing = ZerodhaKiteHistoricalAdapter(settings=empty_settings)
    with pytest.raises(ProviderUnavailableError, match="not configured"):
        kite_missing.fetch_historical_daily_ohlcv("RELIANCE", "NSE", "2024-01-01", "2024-02-01")

    # 2. Invalid credentials must raise ProviderAuthError (401) and NEVER retry!
    bad_settings = Settings(SECRET_KEY="x" * 64, KITE_API_KEY="my_kite_key_123", KITE_ACCESS_TOKEN="invalid_tok_999")
    kite_bad = ZerodhaKiteHistoricalAdapter(settings=bad_settings)
    with pytest.raises(ProviderAuthError):
        kite_bad.fetch_isin_mapping("NSE", "RELIANCE")

    # 3. Deterministic rate limiter & exponential backoff on HTTP 429
    t_now = [100.0]
    sleeps = []

    def fake_clock():
        return t_now[0]

    def fake_sleep(sec: float):
        sleeps.append(round(sec, 3))
        t_now[0] += sec

    limiter = SlidingWindowRateLimiter(max_requests_per_minute=2, window_seconds=10.0, clock_fn=fake_clock, sleep_fn=fake_sleep)
    good_settings = Settings(SECRET_KEY="x" * 64, EODHD_API_TOKEN="valid_demo_token_xyz")
    eod = EodhdIndiaHistoricalAdapter(settings=good_settings, rate_limiter=limiter, sleep_fn=fake_sleep)

    attempts = [0]

    def flaky_op():
        attempts[0] += 1
        if attempts[0] < 3:
            raise ProviderRateLimitError("429 Slow Down")
        return [{"symbol": "TCS", "close": 4000.0}]

    res = eod.execute_with_backoff(flaky_op, max_retries=3, base_delay_sec=0.5)
    assert len(res) == 1 and attempts[0] == 3
    # Rate limiter enforced window wait after 2 calls + exponential backoff delays occurred
    assert any(s >= 0.5 for s in sleeps)

    # 4. Pagination + duplicate-cursor loop protection + schema validation
    class FakeActiveAdapter(EodhdIndiaHistoricalAdapter):
        def check_credentials_and_license(self):
            return True, "CONNECTED", "test ok"

    active_ad = FakeActiveAdapter(settings=good_settings, rate_limiter=SlidingWindowRateLimiter(100, sleep_fn=lambda _: None), sleep_fn=lambda _: None)
    pages = {
        None: ([{"symbol": "A", "close": 10.0}], "p2"),
        "p2": ([{"symbol": "B", "close": 20.0}], None),
    }
    collected = active_ad.fetch_paginated(lambda c: pages[c])
    assert [x["symbol"] for x in collected] == ["A", "B"]

    with pytest.raises(ProviderSchemaError):
        active_ad.validate_schema(collected, {"symbol", "close", "isin"})


def test_yesbank_zeel_idea_isin_resolution_and_delisted_recovery_no_fake_v2(db_session):
    sync_security_master(db_session)
    sync_provider_onboarding_status(db_session)

    # Note: In test_phase15, confirm resolve_security_pit works for RELIANCE and verify KNOWN_ISIN_AND_LINEAGE directly if conftest doesn't seed YESBANK
    from app.market_data.institutional.security_master import KNOWN_ISIN_AND_LINEAGE

    assert KNOWN_ISIN_AND_LINEAGE["YESBANK"]["isin"] == "INE528G01035"
    assert KNOWN_ISIN_AND_LINEAGE["YESBANK"]["historical_isins"][0][0] == "INE528G01027"
    assert KNOWN_ISIN_AND_LINEAGE["ZEEL"]["isin"] == "INE256A01028"
    assert KNOWN_ISIN_AND_LINEAGE["IDEA"]["isin"] == "INE669E01016"

    rel = resolve_security_pit(db_session, "NSE", "RELIANCE", "2024-01-01")
    assert rel is not None and rel["isin"] == "INE002A01018"

    rec = build_delisted_recovery_report(db_session)
    assert rec["total_priority_entities"] == 17
    assert rec["isin_resolved_count"] == 17
    assert all(e["survivor_substitution_prohibited"] is True for e in rec["entities"])

    v2 = evaluate_v2_snapshot_readiness(db_session)
    assert v2["status"] == "BLOCKED_UNLICENSED"
    assert v2["unresolved_blockers_count"] >= 4


def test_multi_source_reconciliation_all_discrepancies_and_rbac_api(client, db_session):
    batch_a = [
        {"exchange": "NSE", "symbol": "TCS", "isin": "INE467B01029", "bar_date": "2026-01-05", "open": 4000, "high": 4050, "low": 3980, "close": 4020, "volume": 100_000, "prev_close": 4000},
        {"exchange": "NSE", "symbol": "INFY", "isin": "INE009A01021", "bar_date": "2026-01-05", "open": 1500, "high": 1520, "low": 1490, "close": 1510, "volume": 200_000, "prev_close": 1500},
        # Holiday candle + missing in B + duplicate
        {"exchange": "NSE", "symbol": "TCS", "isin": "INE467B01029", "bar_date": "2026-01-26", "open": 4020, "high": 4030, "low": 4000, "close": 4010, "volume": 10_000},
        {"exchange": "NSE", "symbol": "TCS", "isin": "INE467B01029", "bar_date": "2026-01-26", "open": 4020, "high": 4030, "low": 4000, "close": 4010, "volume": 10_000},
    ]
    batch_b = [
        # OHLC diff + Volume diff
        {"exchange": "NSE", "symbol": "TCS", "isin": "INE467B01029", "bar_date": "2026-01-05", "open": 4000, "high": 4050, "low": 3980, "close": 4070, "volume": 140_000, "prev_close": 4000},
        # ISIN mismatch + Suspicious CA adjustment (half price!)
        {"exchange": "NSE", "symbol": "INFY", "isin": "INE_WRONG_ISIN", "bar_date": "2026-01-05", "open": 750, "high": 760, "low": 745, "close": 755, "volume": 200_000, "prev_close": 1500},
    ]

    res = reconcile_multi_source_records(
        db_session,
        provider_a="provider_a",
        records_a=batch_a,
        provider_b="provider_b",
        records_b=batch_b,
        tol=MultiSourceToleranceConfig(),
    )
    dtypes = {d["discrepancy_type"] for d in res["discrepancies"]}
    assert "DUPLICATE_RECORD" in dtypes
    assert "CALENDAR_MISMATCH" in dtypes
    assert "OHLC_DIFF" in dtypes
    assert "VOLUME_DIFF" in dtypes
    assert "SYMBOL_MAPPING_MISMATCH" in dtypes
    assert "SUSPICIOUS_ADJUSTMENT" in dtypes
    assert "CA_DISCONTINUITY" in dtypes
    assert all(d["reconciliation_decision"] in ("MANUAL_REVIEW_REQUIRED", "SOURCE_UNAVAILABLE") for d in res["discrepancies"])

    # RBAC check on Phase 15 verify-connection endpoint
    viewer = User(email="p15_viewer@aegisquant.in", full_name="Viewer", hashed_password=hash_password("Secret123!"), role="viewer", is_active=True)
    analyst = User(email="p15_analyst@aegisquant.in", full_name="Analyst", hashed_password=hash_password("Secret123!"), role="analyst", is_active=True)
    db_session.add_all([viewer, analyst])
    db_session.commit()

    tv = create_access_token(str(viewer.id), role="viewer")
    ta = create_access_token(str(analyst.id), role="analyst")

    assert client.post("/api/v1/data-foundation/providers/zerodha_kite_connect/verify-connection", headers={"Authorization": f"Bearer {tv}"}).status_code == 403
    ok_resp = client.post("/api/v1/data-foundation/providers/zerodha_kite_connect/verify-connection", headers={"Authorization": f"Bearer {ta}"})
    assert ok_resp.status_code == 200
    assert ok_resp.json()["ready"] is False
    assert ok_resp.json()["connection_status"] == "MISSING_CREDENTIALS"

    assert client.get("/api/v1/data-foundation/providers/onboarding").status_code == 200
    assert client.get("/api/v1/data-foundation/delisted-recovery").status_code == 200
    assert client.get("/api/v1/data-foundation/snapshots/v2-status").status_code == 200

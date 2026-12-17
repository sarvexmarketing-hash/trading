"""Phase 16B Deterministic Tests covering All 6 Providers, Encrypted Vault, Job Resumption, Recovery & RBAC APIs."""

import json
import httpx
import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.core.security import create_access_token, hash_password
from app.db.models import DataAcquisitionJob, ProviderCredentialVault, UnifiedCorporateFundamental, UnifiedMarketBar, User
from app.market_data.institutional.acquisition_engine import (
    cancel_acquisition_job,
    execute_acquisition_job,
    ProviderOrchestrator,
    refresh_delisted_recovery_statuses,
    start_acquisition_job,
    verify_provider_connection_v2,
)
from app.market_data.institutional.credential_vault import (
    approve_provider_license,
    configure_provider_credentials,
    decrypt_secrets_dict,
    get_effective_credentials,
)
from app.market_data.institutional.institutional_bridge import resolve_research_series_with_provenance
from app.market_data.institutional.provider_adapters_v2 import (
    BseIndiaAdapter,
    CmieProwessdxAdapter,
    EodhdAdapter,
    NseDataAnalyticsAdapter,
    TrueDataAdapter,
    ZerodhaKiteAdapter,
)
from app.market_data.institutional.security_master import sync_security_master


def test_fernet_encryption_credential_redaction_and_license_gate(db_session):
    res = configure_provider_credentials(
        db_session,
        "zerodha_kite_connect",
        {"KITE_API_KEY": "kite_live_key_987654", "KITE_ACCESS_TOKEN": "kite_secret_token_445566"},
        actor_email="admin@aegisquant.in",
    )
    assert res["provider_state"] == "LICENSE_PENDING"
    assert "kite_secret_token_445566" not in json.dumps(res)
    assert "kite_live_key_987654" not in json.dumps(res)

    vault = db_session.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == "zerodha_kite_connect")).scalar_one()
    assert vault.encrypted_payload is not None
    assert "kite_secret_token_445566" not in vault.encrypted_payload
    dec = decrypt_secrets_dict(vault.encrypted_payload)
    assert dec["KITE_ACCESS_TOKEN"] == "kite_secret_token_445566"

    # License denial blocks acquisition even with credentials present
    elig = ProviderOrchestrator.evaluate_provider_eligibility(db_session, "zerodha_kite_connect", "HISTORICAL_OHLCV")
    assert elig["eligible"] is False
    assert elig["reason_code"] == "LICENSE_BLOCKED"

    # Reject short/empty evidence
    with pytest.raises(ValueError, match="Written license evidence"):
        approve_provider_license(db_session, "zerodha_kite_connect", "no", approved_by="admin@aegisquant.in")

    # Approve license with explicit written ref -> INGESTION_ENABLED with sample_validated=True
    approved = approve_provider_license(db_session, "zerodha_kite_connect", "KITE-CON-2026-INV01", approved_by="admin@aegisquant.in", sample_validated=True)
    assert approved["license_approved"] is True
    assert approved["provider_state"] == "INGESTION_ENABLED"


def test_all_six_provider_adapters_mocked_and_drop_archives(db_session, tmp_path):
    sync_security_master(db_session)

    # 1. NSE Data & Analytics authorized CSV drop + unsupported intraday check
    nse_dir = tmp_path / "nse_drop"
    nse_dir.mkdir()
    (nse_dir / "cm_bhavcopy_20261201.csv").write_text(
        "SYMBOL,ISIN,TRADDT,OPNPRIC,HGHPRIC,LWPRIC,CLSPRIC,TTLTRADGVOL\n"
        "RELIANCE,INE002A01018,2026-12-01,1280,1300,1275,1292,1500000\n"
        "DHFL,INE202B01012,2021-06-10,16.5,17.0,16.0,16.2,900000\n"
    )
    nse_cfg = Settings(SECRET_KEY="k" * 64, NSE_AUTHORIZED_DROP_DIR=str(nse_dir))
    nse = NseDataAnalyticsAdapter(db=db_session, settings=nse_cfg)
    assert nse.authenticate()["authenticated"] is True
    nse_bars = nse.get_historical_ohlcv("RELIANCE", "NSE", "2026-12-01", "2026-12-02")
    assert nse_bars["status"] == "OK" and len(nse_bars["records"]) == 1 and nse_bars["records"][0]["close"] == 1292.0
    assert nse.get_intraday_data("RELIANCE", "NSE", "5m", "2026-12-01", "2026-12-02")["status"] == "NOT_SUPPORTED"

    # 2. BSE India independent CSV drop + refuses NSE requests
    bse_dir = tmp_path / "bse_drop"
    bse_dir.mkdir()
    (bse_dir / "bse_eq_20261201.csv").write_text("SC_CODE,SYMBOL,ISIN,TRD_DT,OPEN,HIGH,LOW,CLOSE,VOLUME\n500325,RELIANCE,INE002A01018,2026-12-01,1281,1301,1274,1291,200000\n")
    bse = BseIndiaAdapter(db=db_session, settings=Settings(SECRET_KEY="k" * 64, BSE_AUTHORIZED_DROP_DIR=str(bse_dir)))
    assert bse.authenticate()["authenticated"] is True
    assert bse.get_historical_ohlcv("RELIANCE", "NSE", "2026-12-01", "2026-12-02")["status"] == "NOT_SUPPORTED"
    assert len(bse.get_historical_ohlcv("RELIANCE", "BSE", "2026-12-01", "2026-12-02")["records"]) == 1

    # 3. Zerodha Kite mocked OAuth + Intraday + delisted=NOT_SUPPORTED
    def kite_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/user/profile":
            return httpx.Response(200, json={"status": "success", "data": {"user_id": "AB1234"}})
        if "/instruments/historical/" in request.url.path:
            return httpx.Response(200, json={"status": "success", "data": {"candles": [["2026-12-01T09:15:00+0530", 4000, 4050, 3990, 4025, 12000]]}})
        return httpx.Response(404)

    kite = ZerodhaKiteAdapter(
        db=db_session,
        settings=Settings(SECRET_KEY="k" * 64, KITE_API_KEY="kite_key_12345", KITE_ACCESS_TOKEN="kite_tok_12345"),
        http_client=httpx.Client(transport=httpx.MockTransport(kite_handler)),
    )
    assert kite.authenticate()["authenticated"] is True
    assert kite.get_intraday_data("TCS", "NSE", "15m", "2026-12-01", "2026-12-02")["records"][0]["close"] == 4025.0
    assert kite.get_delisted_instruments("NSE")["status"] == "NOT_SUPPORTED"
    assert kite.get_index_constituents("NIFTY 50")["status"] == "NOT_SUPPORTED"

    # 4. TrueData mocked bearer API + unsupported index constituents
    def td_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/token":
            return httpx.Response(200, json={"access_token": "td_bearer_999"})
        if request.url.path == "/getbars":
            return httpx.Response(200, json={"Records": [["2026-12-01T10:00:00", 1500, 1515, 1495, 1510, 8000]]})
        return httpx.Response(401)

    td = TrueDataAdapter(
        db=db_session,
        settings=Settings(SECRET_KEY="k" * 64, TRUEDATA_API_USER="td_user", TRUEDATA_API_PASSWORD="td_password_1"),
        http_client=httpx.Client(transport=httpx.MockTransport(td_handler)),
    )
    assert td.authenticate()["authenticated"] is True
    assert len(td.get_intraday_data("INFY", "NSE", "5m", "2026-12-01", "2026-12-02")["records"]) == 1
    assert td.get_index_constituents("NIFTY 50")["status"] == "NOT_SUPPORTED"

    # 5. EODHD mocked delisted=1 + fundamentals + splits/dividends + official flag check
    def eod_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/user":
            return httpx.Response(200, json={"name": "test", "apiRequests": 5})
        if request.url.path == "/api/exchange-symbol-list/NSE" and request.url.params.get("delisted") == "1":
            return httpx.Response(200, json=[{"Code": "DHFL", "Isin": "INE202B01012", "Name": "DHFL Ltd"}])
        if request.url.path == "/api/eod/DHFL.NSE":
            return httpx.Response(200, json=[{"date": "2021-06-10", "open": 16.5, "high": 17.0, "low": 16.0, "close": 16.2, "volume": 900000}])
        return httpx.Response(200, json=[])

    eod = EodhdAdapter(
        db=db_session,
        settings=Settings(SECRET_KEY="k" * 64, EODHD_API_TOKEN="eod_tok_123456"),
        http_client=httpx.Client(transport=httpx.MockTransport(eod_handler)),
    )
    assert eod.is_official_exchange is False
    assert eod.get_delisted_instruments("NSE")["records"][0]["symbol"] == "DHFL"
    assert len(eod.get_historical_ohlcv("DHFL", "NSE", "2021-06-01", "2021-06-30")["records"]) == 1

    # 6. CMIE Prowessdx delimited .txt export + fundamentals + intraday NOT_SUPPORTED
    cmie_dir = tmp_path / "cmie_drop"
    cmie_dir.mkdir()
    (cmie_dir / "prowess_extract.txt").write_text(
        "symbol\tisin\tbar_date\tclose\tvolume\tyear\ttotal_income\tpat\n"
        "DHFL\tINE202B01012\t2021-06-10\t16.2\t900000\t2021\t12000\t-1500\n"
    )
    cmie = CmieProwessdxAdapter(db=db_session, settings=Settings(SECRET_KEY="k" * 64, CMIE_ARCHIVE_DIR=str(cmie_dir)))
    assert cmie.authenticate()["authenticated"] is True
    assert len(cmie.get_fundamentals("DHFL", "NSE")["records"]) == 2
    assert cmie.get_intraday_data("DHFL", "NSE", "15m", "2021-06-01", "2021-06-30")["status"] == "NOT_SUPPORTED"


def test_acquisition_job_interruption_resumption_dedup_invalid_ohlcv_and_bridge(db_session, tmp_path):
    sync_security_master(db_session)
    drop = tmp_path / "nse_acq"
    drop.mkdir()
    # Includes 1 invalid OHLC bar (low > high), 1 Republic Day holiday bar (2026-01-26), 1 valid DHFL + 1 valid RELIANCE
    (drop / "batch.csv").write_text(
        "SYMBOL,ISIN,BAR_DATE,OPEN,HIGH,LOW,CLOSE,VOLUME\n"
        "DHFL,INE202B01012,2021-06-10,16.5,17.0,16.0,16.2,900000\n"
        "RELIANCE,INE002A01018,2026-01-26,1200,1210,1190,1205,1000\n"
        "RELIANCE,INE002A01018,2026-12-01,1280,1270,1290,1285,1000\n"
        "RELIANCE,INE002A01018,2026-12-02,1285,1305,1280,1298,1500000\n"
    )
    configure_provider_credentials(db_session, "nse_data_analytics", {"NSE_AUTHORIZED_DROP_DIR": str(drop)}, actor_email="admin")
    approve_provider_license(db_session, "nse_data_analytics", "NSE-REF-2026-009", approved_by="admin", sample_validated=True)
    nse = NseDataAnalyticsAdapter(db=db_session, settings=Settings(SECRET_KEY="k" * 64, NSE_AUTHORIZED_DROP_DIR=str(drop)))

    # 1. Start job queued, simulate interruption after 1 symbol (DHFL), then resume cleanly
    job = start_acquisition_job(
        db_session,
        provider_id="nse_data_analytics",
        dataset_type="HISTORICAL_OHLCV",
        symbols=["DHFL", "RELIANCE"],
        exchanges=["NSE"],
        timeframe="1d",
        date_start="2021-01-01",
        date_end="2026-12-10",
        execute_now=False,
        adapter_override=nse,
    )
    assert job["status"] == "QUEUED"
    interrupted = execute_acquisition_job(db_session, job["job_id"], adapter_override=nse, interrupt_after_symbols=1)
    assert interrupted["status"] == "INTERRUPTED"
    assert interrupted["checkpoint_state"]["completed_symbols"] == ["DHFL"]

    resumed = execute_acquisition_job(db_session, job["job_id"], adapter_override=nse)
    assert resumed["status"] == "COMPLETED"
    # Invalid OHLC + Republic Day holiday dropped cleanly -> only 1 DHFL + 1 RELIANCE valid bar stored!
    assert resumed["records_acquired"] == 2
    assert len(resumed["raw_archive_ids"]) >= 2

    # 2. Idempotent re-run skips duplicates cleanly
    dup_job = start_acquisition_job(
        db_session,
        provider_id="nse_data_analytics",
        dataset_type="HISTORICAL_OHLCV",
        symbols=["DHFL", "RELIANCE"],
        exchanges=["NSE"],
        timeframe="1d",
        date_start="2021-01-01",
        date_end="2026-12-10",
        execute_now=True,
        adapter_override=nse,
    )
    assert dup_job["records_acquired"] == 0
    assert dup_job["records_skipped_duplicate"] == 2

    # 3. Delisted recovery recognizes genuine recovered DHFL bar
    rec = refresh_delisted_recovery_statuses(db_session)
    dhfl_rec = next(e for e in rec["entities"] if e["symbol"] == "DHFL")
    assert dhfl_rec["recovery_status"] == "VERIFIED_PARTIAL"
    assert dhfl_rec["recovered_bars_count"] == 1

    # 4. Research bridge uses licensed UnifiedMarketBar with explicit provenance
    series = resolve_research_series_with_provenance(db_session, "DHFL", "NSE", "1d")
    assert series["source_provider"] == "nse_data_analytics"
    assert series["coverage_status"] == "LICENSED_UNIFIED_STORE"
    assert series["bar_count"] == 1


def test_phase16b_api_rbac_job_cancel_and_no_secret_exposure(client, db_session):
    viewer = User(email="p16b_viewer@aegisquant.in", full_name="Viewer", hashed_password=hash_password("Secret123!"), role="viewer", is_active=True)
    analyst = User(email="p16b_analyst@aegisquant.in", full_name="Analyst", hashed_password=hash_password("Secret123!"), role="analyst", is_active=True)
    db_session.add_all([viewer, analyst])
    db_session.commit()
    tv = create_access_token(str(viewer.id), role="viewer")
    ta = create_access_token(str(analyst.id), role="analyst")

    # Viewer blocked (403) on write operations
    assert client.post(
        "/api/v1/data-foundation/providers/eodhd/configure",
        json={"credentials": {"EODHD_API_TOKEN": "super_secret_token_999"}},
        headers={"Authorization": f"Bearer {tv}"},
    ).status_code == 403

    # Analyst configures EODHD secret -> NEVER returned plaintext in configure or GET /providers
    cfg_resp = client.post(
        "/api/v1/data-foundation/providers/eodhd/configure",
        json={"credentials": {"EODHD_API_TOKEN": "super_secret_token_999"}},
        headers={"Authorization": f"Bearer {ta}"},
    )
    assert cfg_resp.status_code == 200
    assert "super_secret_token_999" not in cfg_resp.text

    for endpoint in (
        "/api/v1/data-foundation/providers",
        "/api/v1/data-foundation/providers/health",
        "/api/v1/data-foundation/acquisition/jobs",
        "/api/v1/data-foundation/coverage",
        "/api/v1/data-foundation/readiness",
    ):
        r = client.get(endpoint)
        assert r.status_code == 200
        assert "super_secret_token_999" not in r.text

    # Test sample endpoint validation + advances state
    s_resp = client.post(
        "/api/v1/data-foundation/providers/eodhd/test-sample",
        json={
            "filename": "eodhd_sample.csv",
            "schema_name": "EODHD_EOD_SAMPLE",
            "license_or_sample_authorization": "EODHD Sample Ref#11",
            "content": "symbol,exchange,isin,date,open,high,low,close,volume\nTCS,NSE,INE467B01029,2026-12-01,4000,4050,3990,4020,500000\n",
        },
        headers={"Authorization": f"Bearer {ta}"},
    )
    assert s_resp.status_code == 200
    assert s_resp.json()["sample"]["validation_status"] == "ACCEPTED_SAMPLE_ONLY"

    # Queued job cancellation works cleanly + BLOCKED_UNLICENSED when license not approved
    start_resp = client.post(
        "/api/v1/data-foundation/acquisition/start",
        json={"provider_id": "eodhd", "dataset_type": "HISTORICAL_OHLCV", "symbols": ["TCS"], "run_in_background": False},
        headers={"Authorization": f"Bearer {ta}"},
    )
    assert start_resp.status_code == 200
    assert start_resp.json()["job"]["status"] == "BLOCKED_UNLICENSED"

    # Cancellation of a manually queued job
    q_job = DataAcquisitionJob(
        job_id="ACQ-CANCEL-TEST",
        provider_id="eodhd",
        dataset_type="HISTORICAL_OHLCV",
        status="QUEUED",
        symbols=["TCS"],
        exchanges=["NSE"],
        timeframe="1d",
        date_start="2026-01-01",
        date_end="2026-12-01",
    )
    db_session.add(q_job)
    db_session.commit()
    c_resp = client.post("/api/v1/data-foundation/acquisition/jobs/ACQ-CANCEL-TEST/cancel", headers={"Authorization": f"Bearer {ta}"})
    assert c_resp.status_code == 200
    assert c_resp.json()["job"]["status"] == "CANCELLED"

"""Phase 17A Deterministic Tests: 8-Stage Onboarding, Credential Rotation/Deletion,
Licence Verification, RBAC Gates, Sample Validation, Backfill, Resume & 15-State Dataset Approval."""

import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import delete, select

from app.core.config import Settings
from app.core.security import create_access_token, hash_password
from app.db.models import (
    DataAcquisitionJob,
    HistoricalCandle,
    InstitutionalDatasetApproval,
    ProviderCredentialVault,
    ProviderLicenseEvidence,
    SampleDataValidationRun,
    UnifiedMarketBar,
    User,
)
from app.market_data.institutional.acquisition_engine import (
    cancel_acquisition_job,
    execute_acquisition_job,
    start_acquisition_job,
)
from app.market_data.institutional.credential_vault import (
    configure_provider_credentials,
    decrypt_secrets_dict,
    delete_provider_credentials,
)
from app.market_data.institutional.institutional_bridge import get_research_dataset_manifest_context
from app.market_data.institutional.onboarding_workflow import (
    DATASET_LIFECYCLE_STATES,
    approve_or_reject_dataset,
    approve_provider_license_stage5,
    build_kite_oauth_login_url,
    get_dataset_readiness_detail,
    get_onboarding_providers_overview,
    get_provider_requirements,
    list_institutional_datasets,
    submit_license_evidence,
    verify_provider_connection_stage4,
)
from app.market_data.institutional.provider_adapters_v2 import NseDataAnalyticsAdapter
from app.market_data.institutional.security_master import sync_security_master


@pytest.fixture(autouse=True)
def _clean_phase17a_tables(db_session):
    """Isolate Phase 17A tests from prior test modules sharing the SQLite test DB."""
    for tbl in (
        InstitutionalDatasetApproval,
        ProviderLicenseEvidence,
        SampleDataValidationRun,
        DataAcquisitionJob,
        UnifiedMarketBar,
        ProviderCredentialVault,
    ):
        db_session.execute(delete(tbl))
    db_session.commit()


def _seed_rbac_users(db_session, prefix: str = "p17a"):
    viewer = User(
        email=f"{prefix}_viewer@aegisquant.in",
        full_name="Phase17A Viewer",
        hashed_password=hash_password("Secret123!"),
        role="viewer",
        is_active=True,
    )
    analyst = User(
        email=f"{prefix}_analyst@aegisquant.in",
        full_name="Phase17A Analyst",
        hashed_password=hash_password("Secret123!"),
        role="analyst",
        is_active=True,
    )
    admin = User(
        email=f"{prefix}_admin@aegisquant.in",
        full_name="Phase17A Owner Admin",
        hashed_password=hash_password("Secret123!"),
        role="admin",
        is_active=True,
    )
    db_session.add_all([viewer, analyst, admin])
    db_session.commit()
    return {
        "viewer": create_access_token(str(viewer.id), role="viewer"),
        "analyst": create_access_token(str(analyst.id), role="analyst"),
        "admin": create_access_token(str(admin.id), role="admin"),
    }


def test_onboarding_overview_requirements_and_kite_oauth_url(client, db_session):
    overview = get_onboarding_providers_overview(db_session)
    assert overview["total_providers"] == 6
    ids = {p["provider_id"] for p in overview["providers"]}
    assert ids == {
        "nse_data_analytics",
        "bse_india",
        "zerodha_kite_connect",
        "truedata",
        "eodhd",
        "cmie_prowessdx",
    }
    for p in overview["providers"]:
        assert len(p["stages"]) == 8
        assert p["vault"]["license_approved"] is False

    resp = client.get("/api/v1/data-foundation/onboarding/providers")
    assert resp.status_code == 200
    assert resp.json()["total_providers"] == 6

    req_resp = client.get("/api/v1/data-foundation/onboarding/zerodha_kite_connect/requirements")
    assert req_resp.status_code == 200
    req_data = req_resp.json()
    assert req_data["provider_id"] == "zerodha_kite_connect"
    assert len(req_data["requirements_checklist"]) >= 3

    oauth_url = build_kite_oauth_login_url("kite_pub_key_123")
    assert oauth_url.startswith("https://kite.trade/connect/login")
    assert "api_key=kite_pub_key_123" in oauth_url


def test_credential_encryption_rotation_deletion_and_no_secret_leakage(client, db_session):
    tokens = _seed_rbac_users(db_session, prefix="rot")

    # Viewer blocked on credential configure
    v_resp = client.post(
        "/api/v1/data-foundation/onboarding/zerodha_kite_connect/configure",
        json={"credentials": {"KITE_API_KEY": "kite_key_1", "KITE_API_SECRET": "kite_secret_alpha"}},
        headers={"Authorization": f"Bearer {tokens['viewer']}"},
    )
    assert v_resp.status_code == 403

    # Analyst configures initial Kite secrets + receives OAuth URL
    c1 = client.post(
        "/api/v1/data-foundation/onboarding/zerodha_kite_connect/configure",
        json={"credentials": {"KITE_API_KEY": "kite_key_1", "KITE_API_SECRET": "kite_secret_alpha"}},
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert c1.status_code == 200
    body1 = c1.json()
    assert "kite_secret_alpha" not in json.dumps(body1)
    assert "kite_oauth_login_url" in body1
    assert "api_key=kite_key_1" in body1["kite_oauth_login_url"]

    # Rotate credentials cleanly (replaces old payload with rotated set)
    c2 = client.post(
        "/api/v1/data-foundation/onboarding/zerodha_kite_connect/configure",
        json={
            "credentials": {"KITE_API_KEY": "kite_key_1", "KITE_ACCESS_TOKEN": "kite_tok_rotated_beta"},
            "rotate": True,
        },
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert c2.status_code == 200
    assert "kite_tok_rotated_beta" not in c2.text
    vault = db_session.execute(
        select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == "zerodha_kite_connect")
    ).scalar_one()
    dec = decrypt_secrets_dict(vault.encrypted_payload)
    assert dec["KITE_API_KEY"] == "kite_key_1"
    assert dec["KITE_ACCESS_TOKEN"] == "kite_tok_rotated_beta"
    assert "KITE_API_SECRET" not in dec

    # Never leaked on GET /onboarding/* or /onboarding/audit
    for ep in (
        "/api/v1/data-foundation/onboarding/providers",
        "/api/v1/data-foundation/onboarding/zerodha_kite_connect",
        "/api/v1/data-foundation/onboarding/audit",
    ):
        g = client.get(ep)
        assert g.status_code == 200
        assert "kite_tok_rotated_beta" not in g.text
        assert "kite_secret_alpha" not in g.text

    # Delete credentials cleanly resets to MISSING_CREDENTIALS & wipes payload
    del_resp = client.delete(
        "/api/v1/data-foundation/onboarding/zerodha_kite_connect/credentials",
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["vault"]["provider_state"] == "MISSING_CREDENTIALS"
    db_session.refresh(vault)
    assert vault.encrypted_payload is None
    assert vault.license_approved is False


def test_expired_token_fail_closed_and_auth_distinct_from_license(db_session, tmp_path):
    past = datetime.now(timezone.utc) - timedelta(hours=2)
    configure_provider_credentials(
        db_session,
        "zerodha_kite_connect",
        {"KITE_API_KEY": "k1", "KITE_ACCESS_TOKEN": "old_tok"},
        token_expires_at=past,
        actor_email="admin@aegisquant.in",
    )
    res_exp = verify_provider_connection_stage4(db_session, "zerodha_kite_connect")
    assert res_exp["connected"] is False
    assert res_exp["authenticated"] is False
    assert res_exp["state"] == "AUTHENTICATION_FAILED"
    assert "expired" in (res_exp["detail"] or "").lower()

    # Genuine local authorized archive check: authenticated does NOT mean licensed
    nse_dir = tmp_path / "nse_drop"
    nse_dir.mkdir()
    (nse_dir / "cm_20261201.csv").write_text(
        "SYMBOL,ISIN,TRADDT,OPNPRIC,HGHPRIC,LWPRIC,CLSPRIC,TTLTRADGVOL\n"
        "RELIANCE,INE002A01018,2026-12-01,1280,1300,1275,1292,1500000\n"
    )
    cfg = Settings(SECRET_KEY="k" * 64, NSE_AUTHORIZED_DROP_DIR=str(nse_dir))
    nse = NseDataAnalyticsAdapter(db=db_session, settings=cfg)
    configure_provider_credentials(
        db_session,
        "nse_data_analytics",
        {"NSE_AUTHORIZED_DROP_DIR": str(nse_dir)},
        actor_email="admin@aegisquant.in",
    )
    ver = verify_provider_connection_stage4(db_session, "nse_data_analytics", adapter_override=nse)
    assert ver["connected"] is True
    assert ver["authenticated"] is True
    assert ver["license_verified"] is False
    assert ver["account_subscription_status"] == "AUTH_ONLY_LICENSE_PENDING"


def test_license_evidence_upload_never_auto_approves_and_rbac_enforced(client, db_session):
    tokens = _seed_rbac_users(db_session, prefix="lic")

    configure_provider_credentials(
        db_session,
        "eodhd",
        {"EODHD_API_TOKEN": "demo_key_not_active"},
        actor_email="p17a_analyst@aegisquant.in",
    )

    # Analyst uploads formal licence evidence -> MUST remain PENDING_OWNER_APPROVAL
    up = client.post(
        "/api/v1/data-foundation/onboarding/eodhd/license-evidence",
        json={
            "product_name": "EODHD All-World Extended",
            "license_document_ref": "EODHD-INV-2026-9910",
            "effective_date": "2026-12-01",
            "expiry_date": "2027-12-01",
            "permitted_exchanges": ["NSE", "BSE"],
            "permitted_datasets": ["HISTORICAL_OHLCV", "DELISTED_SECURITIES"],
            "historical_data_rights": "PERMITTED_FOR_INTERNAL_RESEARCH",
            "internal_research_rights": "PERMITTED",
            "commercial_use_rights": "PROHIBITED",
            "derived_data_rights": "PERMITTED_INTERNAL",
            "storage_retention_terms": "LOCAL_RESEARCH_ARCHIVE",
            "redistribution_restrictions": "STRICTLY_PROHIBITED",
        },
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert up.status_code == 200
    ev = up.json()["evidence"]
    assert ev["review_status"] == "PENDING_OWNER_APPROVAL"

    # Analyst CANNOT approve licence (403)
    bad_approve = client.post(
        "/api/v1/data-foundation/onboarding/eodhd/approve-license",
        json={"evidence_id_or_ref": ev["evidence_id"], "decision": "APPROVED"},
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert bad_approve.status_code == 403

    # Admin CAN approve licence (200)
    ok_approve = client.post(
        "/api/v1/data-foundation/onboarding/eodhd/approve-license",
        json={"evidence_id_or_ref": ev["evidence_id"], "decision": "APPROVED", "notes": "Reviewed PDF invoice"},
        headers={"Authorization": f"Bearer {tokens['admin']}"},
    )
    assert ok_approve.status_code == 200
    assert ok_approve.json()["review_status"] == "APPROVED"
    assert ok_approve.json()["vault"]["license_approved"] is True

    # Expired licence evidence MUST fail approval (422)
    exp_ev = submit_license_evidence(
        db_session,
        "truedata",
        {
            "product_name": "TrueData API",
            "license_document_ref": "TD-EXPIRED-2024",
            "effective_date": "2024-01-01",
            "expiry_date": "2024-12-31",
        },
        submitted_by="p17a_analyst@aegisquant.in",
    )
    with pytest.raises(ValueError, match="expired"):
        approve_provider_license_stage5(db_session, "truedata", exp_ev["evidence_id"], approved_by="p17a_admin@aegisquant.in")


def test_sample_validation_backfill_resume_cancel_and_15_state_dataset_governance(client, db_session, tmp_path):
    sync_security_master(db_session)
    tokens = _seed_rbac_users(db_session, prefix="ds")

    # List datasets seeds all 7 default Phase 17A datasets across the 15-state lifecycle
    ds_resp = client.get("/api/v1/data-foundation/datasets")
    assert ds_resp.status_code == 200
    ds_data = ds_resp.json()
    assert ds_data["total_datasets"] == 7
    assert ds_data["lifecycle_states"] == list(DATASET_LIFECYCLE_STATES)
    assert len(DATASET_LIFECYCLE_STATES) == 15

    # Yahoo legacy dataset NEVER gets promoted to APPROVED_FOR_RESEARCH
    y_resp = client.post(
        "/api/v1/data-foundation/datasets/DS-YAHOO-NSE-10Y-V1/approve",
        json={"decision": "APPROVED_FOR_RESEARCH"},
        headers={"Authorization": f"Bearer {tokens['admin']}"},
    )
    assert y_resp.status_code == 422

    # Analyst blocked (403) on dataset approval/rejection
    a_blk = client.post(
        "/api/v1/data-foundation/datasets/DS-NSE-CM-BHAVCOPY-V2/approve",
        json={"decision": "REJECTED"},
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert a_blk.status_code == 403

    # Upload malformed sample -> explicitly REJECTED_SCHEMA
    bad_samp = client.post(
        "/api/v1/data-foundation/onboarding/nse_data_analytics/validate-sample",
        json={
            "filename": "bad_headers.csv",
            "schema_name": "NSE_BHAVCOPY",
            "license_or_sample_authorization": "NSE Sample Agreement #77",
            "content": "SYMBOL,FOO\nRELIANCE,123\n",
        },
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert bad_samp.status_code == 200
    assert bad_samp.json()["sample"]["validation_status"] == "REJECTED_SCHEMA"

    # Upload valid normalized NSE sample via onboarding endpoint -> ACCEPTED_SAMPLE_ONLY
    samp = client.post(
        "/api/v1/data-foundation/onboarding/nse_data_analytics/validate-sample",
        json={
            "filename": "nse_bhav_sample.csv",
            "schema_name": "NSE_BHAVCOPY",
            "license_or_sample_authorization": "NSE Sample Agreement #77",
            "content": "symbol,exchange,isin,bar_date,open,high,low,close,volume\nRELIANCE,NSE,INE002A01018,2026-12-01,1280,1300,1275,1292,1500000\n",
        },
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert samp.status_code == 200
    assert samp.json()["sample"]["validation_status"] == "ACCEPTED_SAMPLE_ONLY"

    # Attempt acquire WITHOUT approved licence -> cleanly BLOCKED_UNLICENSED
    acq_blk = client.post(
        "/api/v1/data-foundation/onboarding/nse_data_analytics/acquire",
        json={"provider_id": "nse_data_analytics", "dataset_type": "HISTORICAL_OHLCV", "symbols": ["RELIANCE"], "run_in_background": False},
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert acq_blk.status_code == 200
    assert acq_blk.json()["job"]["status"] == "BLOCKED_UNLICENSED"

    # Admin approves NSE licence + run mocked archive backfill + idempotent duplicate skip + interrupted job resume
    nse_dir = tmp_path / "nse_full"
    nse_dir.mkdir()
    (nse_dir / "cm_20261202.csv").write_text(
        "SYMBOL,ISIN,TRADDT,OPNPRIC,HGHPRIC,LWPRIC,CLSPRIC,TTLTRADGVOL\n"
        "RELIANCE,INE002A01018,2026-12-02,1290,1310,1288,1305,1800000\n"
        "TCS,INE467B01029,2026-12-02,4000,4050,3990,4025,950000\n"
    )
    cfg = Settings(SECRET_KEY="k" * 64, NSE_AUTHORIZED_DROP_DIR=str(nse_dir))
    nse = NseDataAnalyticsAdapter(db=db_session, settings=cfg)
    configure_provider_credentials(db_session, "nse_data_analytics", {"NSE_AUTHORIZED_DROP_DIR": str(nse_dir)}, actor_email="p17a_admin@aegisquant.in")
    ev = submit_license_evidence(
        db_session,
        "nse_data_analytics",
        {
            "product_name": "NSE CM Historical",
            "license_document_ref": "NSE-INV-2026-441",
            "effective_date": "2026-12-01",
            "expiry_date": "2027-12-01",
        },
        submitted_by="p17a_admin@aegisquant.in",
    )
    approve_provider_license_stage5(db_session, "nse_data_analytics", ev["evidence_id"], approved_by="p17a_admin@aegisquant.in")

    # Resumable interrupted job check: interrupt after 1 symbol, then resume to COMPLETED cleanly
    int_job = start_acquisition_job(
        db_session,
        provider_id="nse_data_analytics",
        dataset_type="HISTORICAL_OHLCV",
        symbols=["RELIANCE", "TCS"],
        exchanges=["NSE"],
        timeframe="1d",
        date_start="2026-12-01",
        date_end="2026-12-05",
        execute_now=False,
    )
    paused = execute_acquisition_job(db_session, int_job["job_id"], adapter_override=nse, interrupt_after_symbols=1)
    assert paused["status"] == "INTERRUPTED"
    assert paused["checkpoint_state"]["completed_symbols"] == ["RELIANCE"]

    resumed = execute_acquisition_job(db_session, int_job["job_id"], adapter_override=nse)
    assert resumed["status"] == "COMPLETED"
    assert resumed["records_acquired"] >= 2

    # Cancellation of a queued job via API
    q_job = start_acquisition_job(
        db_session,
        provider_id="nse_data_analytics",
        dataset_type="HISTORICAL_OHLCV",
        symbols=["TCS"],
        exchanges=["NSE"],
        timeframe="1d",
        date_start="2026-12-01",
        date_end="2026-12-05",
        execute_now=False,
    )
    c_resp = client.post(
        f"/api/v1/data-foundation/acquisition/jobs/{q_job['job_id']}/cancel",
        headers={"Authorization": f"Bearer {tokens['analyst']}"},
    )
    assert c_resp.status_code == 200
    assert c_resp.json()["job"]["status"] == "CANCELLED"

    # Duplicate backfill run skips duplicate bars cleanly
    dup = start_acquisition_job(
        db_session,
        provider_id="nse_data_analytics",
        dataset_type="HISTORICAL_OHLCV",
        symbols=["TCS"],
        exchanges=["NSE"],
        timeframe="1d",
        date_start="2026-12-01",
        date_end="2026-12-05",
        execute_now=True,
        adapter_override=nse,
    )
    assert dup["records_acquired"] == 0
    assert dup["records_skipped_duplicate"] >= 1

    # Dataset readiness reflects gates honestly (cannot promote DS-NSE-CM-BHAVCOPY-V2 while delisted/PIT/completeness remain partial)
    readiness = get_dataset_readiness_detail(db_session, "DS-NSE-CM-BHAVCOPY-V2")
    assert readiness["eligible_for_promotion"] is False
    with pytest.raises(ValueError, match="blockers remain"):
        approve_or_reject_dataset(db_session, "DS-NSE-CM-BHAVCOPY-V2", "APPROVED_FOR_RESEARCH", actor_email="p17a_admin@aegisquant.in")

    # Admin CAN reject/suspend a dataset + research manifest bridge exposes governance context cleanly
    rej = client.post(
        "/api/v1/data-foundation/datasets/DS-TRUEDATA-INTRADAY-V2/approve",
        json={"decision": "REJECTED", "notes": "Awaiting commercial subscription confirmation"},
        headers={"Authorization": f"Bearer {tokens['admin']}"},
    )
    assert rej.status_code == 200
    assert rej.json()["dataset"]["lifecycle_state"] == "REJECTED"

    manifest_ctx = get_research_dataset_manifest_context(db_session, "DS-NSE-CM-BHAVCOPY-V2")
    assert manifest_ctx["dataset_id"] == "DS-NSE-CM-BHAVCOPY-V2"
    assert manifest_ctx["approved_for_research"] is False
    assert "snapshot_classification" in manifest_ctx

    audit_resp = client.get("/api/v1/data-foundation/onboarding/audit")
    assert audit_resp.status_code == 200
    assert audit_resp.json()["total_events"] >= 1

"""Phase 16B Module 1: Fernet-Encrypted Provider Credential Vault & 12-State Lifecycle."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import hashlib
import json
from typing import Any, Dict, List, Optional

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import asc, select
from sqlalchemy.orm import Session

from app.core.audit import record_audit_event
from app.core.config import Settings, get_settings
from app.db.models import ProviderCredentialVault, ProviderOnboardingRecord

PROVIDER_LIFECYCLE_STATES = (
    "NOT_CONFIGURED",
    "MISSING_CREDENTIALS",
    "AUTHENTICATION_FAILED",
    "AUTHENTICATED",
    "LICENSE_PENDING",
    "LICENSE_VERIFIED",
    "CONNECTION_VERIFIED",
    "SAMPLE_PENDING",
    "SAMPLE_VALIDATED",
    "INGESTION_ENABLED",
    "INGESTION_FAILED",
    "SUSPENDED",
)

CANONICAL_PROVIDER_MAP = {
    "nse_data_analytics": "nse_data_analytics",
    "nse_cm_bhavcopy_official": "nse_data_analytics",
    "bse_india": "bse_india",
    "bse_eq_bhavcopy_official": "bse_india",
    "zerodha_kite_connect": "zerodha_kite_connect",
    "truedata": "truedata",
    "truedata_market_api": "truedata",
    "eodhd": "eodhd",
    "eodhd_india_delisted": "eodhd",
    "cmie_prowessdx": "cmie_prowessdx",
    "cmie_prowessdx_archive": "cmie_prowessdx",
}

PROVIDER_ENV_KEYS: Dict[str, List[str]] = {
    "nse_data_analytics": ["NSE_AUTHORIZED_DROP_DIR"],
    "bse_india": ["BSE_AUTHORIZED_DROP_DIR"],
    "zerodha_kite_connect": ["KITE_API_KEY", "KITE_ACCESS_TOKEN"],
    "truedata": ["TRUEDATA_API_USER", "TRUEDATA_API_PASSWORD"],
    "eodhd": ["EODHD_API_TOKEN"],
    "cmie_prowessdx": ["CMIE_ARCHIVE_DIR"],
}


def canonical_provider_id(provider_id: str) -> str:
    pid = (provider_id or "").strip().lower()
    return CANONICAL_PROVIDER_MAP.get(pid, pid)


def _derive_fernet(settings: Optional[Settings] = None) -> Fernet:
    cfg = settings or get_settings()
    digest = hashlib.sha256(cfg.SECRET_KEY.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_secrets_dict(secrets: Dict[str, str], settings: Optional[Settings] = None) -> str:
    f = _derive_fernet(settings)
    payload = json.dumps(secrets, sort_keys=True).encode("utf-8")
    return f.encrypt(payload).decode("utf-8")


def decrypt_secrets_dict(token_str: Optional[str], settings: Optional[Settings] = None) -> Dict[str, str]:
    if not token_str:
        return {}
    f = _derive_fernet(settings)
    try:
        raw = f.decrypt(token_str.encode("utf-8"))
        data = json.loads(raw.decode("utf-8"))
        return {str(k): str(v) for k, v in data.items() if v is not None}
    except (InvalidToken, ValueError, TypeError):
        return {}


def mask_secret_value(val: str) -> str:
    s = str(val or "").strip()
    if not s:
        return ""
    if "/" in s or "\\" in s:
        # Directory path, still mask tail segments beyond basename
        return f"dir:{s[:10]}...{s[-8:]}" if len(s) > 22 else f"dir:{s}"
    if len(s) <= 6:
        return "*" * len(s)
    return f"{s[:3]}****{s[-3:]}"


def get_effective_credentials(db: Optional[Session], provider_id: str, settings: Optional[Settings] = None) -> Dict[str, str]:
    """Internal-only secret resolver merging .env settings and encrypted vault (NEVER returned in API responses)."""
    cfg = settings or get_settings()
    cid = canonical_provider_id(provider_id)
    merged: Dict[str, str] = {}

    if db is not None:
        vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one_or_none()
        if vault and vault.encrypted_payload:
            merged.update(decrypt_secrets_dict(vault.encrypted_payload, cfg))

    env_map = {
        "NSE_AUTHORIZED_DROP_DIR": cfg.NSE_AUTHORIZED_DROP_DIR,
        "BSE_AUTHORIZED_DROP_DIR": cfg.BSE_AUTHORIZED_DROP_DIR,
        "KITE_API_KEY": cfg.KITE_API_KEY.get_secret_value() if cfg.KITE_API_KEY else None,
        "KITE_ACCESS_TOKEN": cfg.KITE_ACCESS_TOKEN.get_secret_value() if cfg.KITE_ACCESS_TOKEN else None,
        "TRUEDATA_API_USER": cfg.TRUEDATA_API_USER,
        "TRUEDATA_API_PASSWORD": cfg.TRUEDATA_API_PASSWORD.get_secret_value() if cfg.TRUEDATA_API_PASSWORD else None,
        "EODHD_API_TOKEN": cfg.EODHD_API_TOKEN.get_secret_value() if cfg.EODHD_API_TOKEN else None,
        "CMIE_ARCHIVE_DIR": cfg.CMIE_ARCHIVE_DIR,
    }
    for k in PROVIDER_ENV_KEYS.get(cid, []):
        ev = env_map.get(k)
        if ev and str(ev).strip():
            merged[k] = str(ev).strip()
    return merged


def seed_provider_vaults(db: Session, settings: Optional[Settings] = None) -> List[Dict[str, Any]]:
    cfg = settings or get_settings()
    for pid, req_keys in PROVIDER_ENV_KEYS.items():
        vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == pid)).scalar_one_or_none()
        env_creds = get_effective_credentials(None, pid, cfg)
        if vault is None:
            has_all = all(bool(env_creds.get(k)) for k in req_keys)
            masked = {k: mask_secret_value(v) for k, v in env_creds.items()}
            state = "LICENSE_PENDING" if has_all else "MISSING_CREDENTIALS"
            vault = ProviderCredentialVault(
                provider_id=pid,
                provider_state=state,
                configured_keys=sorted(env_creds.keys()),
                masked_preview=masked,
                encrypted_payload=encrypt_secrets_dict(env_creds, cfg) if env_creds else None,
                license_approved=False,
                sample_validated=False,
                last_error=None if has_all else f"Missing required credentials/drops: {', '.join(req_keys)}",
            )
            db.add(vault)
    db.commit()
    return list_vault_summaries(db)


def configure_provider_credentials(
    db: Session,
    provider_id: str,
    credentials: Dict[str, str],
    token_expires_at: Optional[datetime] = None,
    actor_email: str = "system",
    rotate: bool = False,
    settings: Optional[Settings] = None,
) -> Dict[str, Any]:
    cid = canonical_provider_id(provider_id)
    if cid not in PROVIDER_ENV_KEYS:
        raise ValueError(f"Unsupported provider '{provider_id}'.")

    clean_creds = {str(k).strip(): str(v).strip() for k, v in credentials.items() if v is not None and str(v).strip()}
    if not clean_creds:
        raise ValueError("At least one non-empty credential field must be supplied.")

    cfg = settings or get_settings()
    vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one_or_none()
    if rotate:
        existing_creds = dict(clean_creds)
    else:
        existing_creds = decrypt_secrets_dict(vault.encrypted_payload, cfg) if (vault and vault.encrypted_payload) else {}
        existing_creds.update(clean_creds)

    req_keys = PROVIDER_ENV_KEYS[cid]
    has_all = all(bool(existing_creds.get(k)) for k in req_keys)
    new_state = "LICENSE_PENDING" if has_all else "MISSING_CREDENTIALS"
    enc = encrypt_secrets_dict(existing_creds, cfg)
    masked = {k: mask_secret_value(v) for k, v in existing_creds.items()}

    if vault is None:
        vault = ProviderCredentialVault(
            provider_id=cid,
            provider_state=new_state,
            configured_keys=sorted(existing_creds.keys()),
            masked_preview=masked,
            encrypted_payload=enc,
            token_expires_at=token_expires_at,
            license_approved=False,
            last_error=None if has_all else f"Missing: {', '.join(k for k in req_keys if not existing_creds.get(k))}",
        )
        db.add(vault)
    else:
        vault.provider_state = new_state
        vault.configured_keys = sorted(existing_creds.keys())
        vault.masked_preview = masked
        vault.encrypted_payload = enc
        vault.token_expires_at = token_expires_at if rotate else (token_expires_at or vault.token_expires_at)
        if rotate:
            vault.last_verified_at = None
        vault.last_error = None if has_all else f"Missing: {', '.join(k for k in req_keys if not existing_creds.get(k))}"

    record_audit_event(
        db,
        action="PROVIDER_CREDENTIALS_ROTATED" if rotate else "PROVIDER_CREDENTIALS_CONFIGURED",
        entity_type="provider_credential_vault",
        entity_id=cid,
        details={"keys": sorted(clean_creds.keys()), "configured_by": actor_email, "state": new_state, "rotate": rotate},
    )
    db.commit()
    return serialize_vault_safe(vault)


def delete_provider_credentials(db: Session, provider_id: str, actor_email: str = "system") -> Dict[str, Any]:
    """Delete encrypted secrets at rest cleanly and reset vault back to MISSING_CREDENTIALS."""
    cid = canonical_provider_id(provider_id)
    if cid not in PROVIDER_ENV_KEYS:
        raise ValueError(f"Unsupported provider '{provider_id}'.")
    vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one_or_none()
    if vault is None:
        seed_provider_vaults(db)
        vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one()

    vault.encrypted_payload = None
    vault.configured_keys = []
    vault.masked_preview = {}
    vault.token_expires_at = None
    vault.last_verified_at = None
    vault.license_approved = False
    vault.provider_state = "MISSING_CREDENTIALS"
    vault.last_error = f"Credentials deleted by {actor_email}; re-configuration required."
    record_audit_event(
        db,
        action="PROVIDER_CREDENTIALS_DELETED",
        entity_type="provider_credential_vault",
        entity_id=cid,
        details={"deleted_by": actor_email},
    )
    db.commit()
    return serialize_vault_safe(vault)


def approve_provider_license(
    db: Session,
    provider_id: str,
    license_evidence_ref: str,
    approved_by: str,
    sample_validated: bool = False,
) -> Dict[str, Any]:
    cid = canonical_provider_id(provider_id)
    if cid not in PROVIDER_ENV_KEYS:
        raise ValueError(f"Unsupported provider '{provider_id}'.")
    ev = (license_evidence_ref or "").strip()
    if len(ev) < 5:
        raise ValueError("Written license evidence reference (contract/invoice/authorization ID) is required.")

    vault = db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == cid)).scalar_one_or_none()
    if vault is None or not vault.configured_keys:
        raise ValueError(f"Provider '{cid}' cannot receive license approval without configured credentials.")
    if vault.provider_state in ("NOT_CONFIGURED", "MISSING_CREDENTIALS", "AUTHENTICATION_FAILED", "SUSPENDED"):
        raise ValueError(f"Provider '{cid}' state '{vault.provider_state}' must be authenticated/configured before license approval.")

    vault.license_approved = True
    vault.license_evidence_ref = ev
    vault.license_approved_by = approved_by
    if sample_validated:
        vault.sample_validated = True
        vault.provider_state = "INGESTION_ENABLED"
    elif vault.provider_state == "CONNECTION_VERIFIED":
        vault.provider_state = "SAMPLE_VALIDATED" if vault.sample_validated else "LICENSE_VERIFIED"
    else:
        vault.provider_state = "LICENSE_VERIFIED"

    record_audit_event(
        db,
        action="PROVIDER_LICENSE_APPROVED",
        entity_type="provider_credential_vault",
        entity_id=cid,
        details={"approved_by": approved_by, "evidence_ref": ev, "state": vault.provider_state},
    )
    db.commit()
    return serialize_vault_safe(vault)


def serialize_vault_safe(v: ProviderCredentialVault) -> Dict[str, Any]:
    """Serialize vault metadata STRICTLY WITHOUT plaintext secrets or encrypted ciphertext."""
    return {
        "provider_id": v.provider_id,
        "provider_state": v.provider_state,
        "configured_keys": v.configured_keys or [],
        "masked_preview": v.masked_preview or {},
        "token_expires_at": v.token_expires_at.isoformat() if v.token_expires_at else None,
        "license_approved": v.license_approved,
        "license_evidence_ref": v.license_evidence_ref,
        "license_approved_by": v.license_approved_by,
        "sample_validated": v.sample_validated,
        "last_verified_at": v.last_verified_at.isoformat() if v.last_verified_at else None,
        "last_sync_at": v.last_sync_at.isoformat() if v.last_sync_at else None,
        "last_error": v.last_error,
        "updated_at": v.updated_at.isoformat() if v.updated_at else None,
    }


def list_vault_summaries(db: Session) -> List[Dict[str, Any]]:
    rows = db.execute(select(ProviderCredentialVault).order_by(asc(ProviderCredentialVault.provider_id))).scalars().all()
    if not rows:
        return seed_provider_vaults(db)
    return [serialize_vault_safe(r) for r in rows]

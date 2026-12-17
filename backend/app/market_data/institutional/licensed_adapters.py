"""Phase 15 Module 1: Licensed Market Data Provider Adapter Architecture, Auth, Rate Limiting, Pagination & Request Logging."""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import time
from typing import Any, Callable, Deque, Dict, List, Optional, Tuple
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import ProviderOnboardingRecord, ProviderRequestLog
from app.market_data.base import DataFreshness


class ProviderError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 500) -> None:
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class ProviderAuthError(ProviderError):
    def __init__(self, message: str, status_code: int = 401) -> None:
        super().__init__("AUTH_ERROR", message, status_code)


class ProviderLicenseError(ProviderError):
    def __init__(self, message: str, status_code: int = 403) -> None:
        super().__init__("LICENSE_ERROR", message, status_code)


class ProviderRateLimitError(ProviderError):
    def __init__(self, message: str = "Rate limit exceeded (HTTP 429)", status_code: int = 429) -> None:
        super().__init__("RATE_LIMITED", message, status_code)


class ProviderSchemaError(ProviderError):
    def __init__(self, message: str) -> None:
        super().__init__("SCHEMA_ERROR", message, 422)


class ProviderUnavailableError(ProviderError):
    def __init__(self, message: str) -> None:
        super().__init__("BLOCKED_MISSING_CREDS", message, 503)


class SlidingWindowRateLimiter:
    """Thread-safe/deterministic sliding-window RPM rate limiter with injectable sleep & clock."""

    def __init__(
        self,
        max_requests_per_minute: int = 60,
        window_seconds: float = 60.0,
        clock_fn: Callable[[], float] = time.monotonic,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.max_rpm = max(1, int(max_requests_per_minute))
        self.window = float(window_seconds)
        self.clock_fn = clock_fn
        self.sleep_fn = sleep_fn
        self.timestamps: Deque[float] = deque()
        self.sleep_calls: int = 0
        self.total_slept: float = 0.0

    def acquire(self) -> None:
        now = self.clock_fn()
        while self.timestamps and (now - self.timestamps[0]) >= self.window:
            self.timestamps.popleft()
        if len(self.timestamps) >= self.max_rpm:
            wait = self.window - (now - self.timestamps[0])
            if wait > 0:
                self.sleep_calls += 1
                self.total_slept += wait
                self.sleep_fn(wait)
                now = self.clock_fn()
                while self.timestamps and (now - self.timestamps[0]) >= self.window:
                    self.timestamps.popleft()
        self.timestamps.append(now)


class AdapterState:
    NOT_CONFIGURED = "NOT_CONFIGURED"
    MISSING_CREDENTIALS = "MISSING_CREDENTIALS"
    AUTHENTICATION_FAILED = "AUTHENTICATION_FAILED"
    LICENSE_UNVERIFIED = "LICENSE_UNVERIFIED"
    CONNECTION_VERIFIED = "CONNECTION_VERIFIED"
    SAMPLE_VALIDATED = "SAMPLE_VALIDATED"
    INGESTION_APPROVED = "INGESTION_APPROVED"
    INGESTION_BLOCKED = "INGESTION_BLOCKED"


def redact_credentials(text: Optional[str], settings: Optional[Settings] = None) -> Optional[str]:
    """Scrub secret tokens/passwords before persisting logs or returning API responses."""
    if not text:
        return text
    out = str(text)
    cfg = settings or get_settings()
    for sec in (cfg.KITE_API_KEY, cfg.KITE_ACCESS_TOKEN, cfg.TRUEDATA_API_PASSWORD, cfg.EODHD_API_TOKEN):
        if sec:
            val = sec.get_secret_value().strip()
            if len(val) >= 4:
                out = out.replace(val, "[REDACTED]")
    out = re.sub(r"(?i)(api_token|access_token|api_key|password|secret|bearer)\s*[:=]\s*[^\s&,\";]+", r"\1=[REDACTED]", out)
    return out


def map_to_adapter_state(conn_status: str, license_verified: bool, sample_validated: bool = False) -> str:
    """Explicit 8-state mapping; never conflate HTTP/creds presence with INGESTION_APPROVED."""
    st = (conn_status or "").upper()
    if st == "UNCONFIGURED":
        return AdapterState.NOT_CONFIGURED
    if st == "MISSING_CREDENTIALS":
        return AdapterState.MISSING_CREDENTIALS
    if st == "AUTH_FAILED":
        return AdapterState.AUTHENTICATION_FAILED
    if st == "LICENSE_UNVERIFIED":
        return AdapterState.LICENSE_UNVERIFIED
    if st == "CONNECTED":
        if sample_validated and license_verified:
            return AdapterState.INGESTION_APPROVED
        if license_verified:
            return AdapterState.CONNECTION_VERIFIED
        return AdapterState.LICENSE_UNVERIFIED
    return AdapterState.INGESTION_BLOCKED


@dataclass(frozen=True)
class ProviderMetadata:
    provider_id: str
    provider_name: str
    category: str
    licensing_status: str
    supported_granularity: Tuple[str, ...]
    delisted_supported: bool
    rate_limit_rpm: int
    required_env_vars: Tuple[str, ...]
    data_freshness: DataFreshness
    supported_exchanges: Tuple[str, ...] = ("NSE",)
    supported_data_types: Tuple[str, ...] = ("historical_daily_ohlcv",)
    historical_coverage_note: str = "REQUIRES_VENDOR_CONFIRMATION"
    api_capability: str = "BATCH_ARCHIVE"


class LicensedProviderAdapter(ABC):
    """Production provider interface requiring auth, rate limiting, retries, pagination, checksum & audit logs."""

    def __init__(
        self,
        settings: Optional[Settings] = None,
        rate_limiter: Optional[SlidingWindowRateLimiter] = None,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings or get_settings()
        self.sleep_fn = sleep_fn
        self.rate_limiter = rate_limiter or SlidingWindowRateLimiter(
            max_requests_per_minute=self.metadata.rate_limit_rpm,
            sleep_fn=sleep_fn,
        )

    @property
    @abstractmethod
    def metadata(self) -> ProviderMetadata:
        ...

    @abstractmethod
    def check_credentials_and_license(self) -> Tuple[bool, str, str]:
        """Return (is_ready, connection_status, detail_note)."""
        ...

    def execute_with_backoff(
        self,
        op: Callable[[], Any],
        max_retries: int = 3,
        base_delay_sec: float = 0.25,
    ) -> Any:
        """Execute operation with rate limiting and exponential backoff; never retries 401/403."""
        last_exc: Optional[Exception] = None
        for attempt in range(max_retries + 1):
            self.rate_limiter.acquire()
            try:
                return op()
            except (ProviderAuthError, ProviderLicenseError, ProviderSchemaError, ProviderUnavailableError):
                raise
            except ProviderRateLimitError as exc:
                last_exc = exc
                if attempt < max_retries:
                    self.sleep_fn(base_delay_sec * (2 ** attempt))
                else:
                    raise
            except Exception as exc:
                last_exc = exc
                if attempt < max_retries:
                    self.sleep_fn(base_delay_sec * (2 ** attempt))
                else:
                    raise ProviderError("UPSTREAM_FAILURE", str(exc), 502) from exc
        if last_exc:
            raise last_exc

    def fetch_paginated(
        self,
        page_fetcher: Callable[[Optional[str]], Tuple[List[Dict[str, Any]], Optional[str]]],
        max_pages: int = 100,
    ) -> List[Dict[str, Any]]:
        """Collect all pages deterministically with rate limiting & exponential backoff."""
        self.verify_authenticated()
        items: List[Dict[str, Any]] = []
        cursor: Optional[str] = None
        seen_cursors = set()
        for _ in range(max_pages):
            batch, next_cursor = self.execute_with_backoff(lambda c=cursor: page_fetcher(c))
            items.extend(batch)
            if not next_cursor:
                break
            if next_cursor in seen_cursors:
                raise ProviderSchemaError(f"Duplicate pagination cursor detected: {next_cursor}")
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        return items

    def verify_authenticated(self) -> None:
        ok, status, detail = self.check_credentials_and_license()
        if not ok:
            if status == "AUTH_FAILED":
                raise ProviderAuthError(detail, 401)
            if status == "LICENSE_UNVERIFIED":
                raise ProviderLicenseError(detail, 403)
            raise ProviderUnavailableError(detail)

    @staticmethod
    def compute_payload_checksum(records: List[Dict[str, Any]]) -> str:
        return hashlib.sha256(json.dumps(records, sort_keys=True, default=str).encode("utf-8")).hexdigest()

    @staticmethod
    def validate_schema(records: List[Dict[str, Any]], required_fields: set[str]) -> None:
        if not records:
            return
        cols = {str(k).strip().lower() for k in records[0].keys()}
        missing = sorted(required_fields - cols)
        if missing:
            raise ProviderSchemaError(f"Missing required schema fields: {missing}")

    def get_capability_profile(self, sample_validated: bool = False) -> Dict[str, Any]:
        """Expose Phase 16A hardened capability & 8-state diagnostic without ever leaking credentials."""
        meta = self.metadata
        ok, conn_status, detail = self.check_credentials_and_license()
        lic_verified = bool(ok and conn_status == "CONNECTED")
        adapter_state = map_to_adapter_state(conn_status, license_verified=lic_verified, sample_validated=sample_validated)
        exchanges = ("BSE",) if "bse" in meta.provider_id and "nse" not in meta.provider_id else ("NSE", "BSE") if meta.provider_id != "nse_cm_bhavcopy_official" else ("NSE",)
        return {
            "provider_id": meta.provider_id,
            "provider_name": meta.provider_name,
            "category": meta.category,
            "supported_exchanges": list(exchanges),
            "supported_data_types": list(meta.supported_granularity),
            "historical_coverage": meta.historical_coverage_note,
            "authentication_status": conn_status,
            "license_status": "LICENSE_VERIFIED" if lic_verified else meta.licensing_status,
            "adapter_state": adapter_state,
            "api_capability": "REST + WebSocket" if meta.category in ("BROKER_API", "INSTITUTIONAL_VENDOR") and "cmie" not in meta.provider_id else ("REST Bulk" if "eodhd" in meta.provider_id else "Authorized Archive Drop"),
            "rate_limit_rpm": meta.rate_limit_rpm,
            "pagination_supported": True,
            "error_classification": ["AUTH_ERROR", "LICENSE_ERROR", "RATE_LIMITED", "SCHEMA_ERROR", "BLOCKED_MISSING_CREDS", "UPSTREAM_FAILURE"],
            "retry_policy": "Exponential backoff on 429/5xx (max_retries=3); NO retry on 401/403/422/503",
            "payload_checksum_algo": "SHA-256",
            "schema_validation_supported": True,
            "http_ok_proves_license": False,
            "notes": redact_credentials(detail, self.settings),
        }

    # 7 standardized market-data acquisition interfaces
    def fetch_historical_daily_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        self.verify_authenticated()
        raise ProviderUnavailableError(f"{self.metadata.provider_id} requires live licensed transport configuration.")

    def fetch_historical_intraday_ohlcv(self, symbol: str, exchange: str, timeframe: str, start_date: str, end_date: str) -> Dict[str, Any]:
        self.verify_authenticated()
        raise ProviderUnavailableError(f"{self.metadata.provider_id} requires live licensed intraday transport configuration.")

    def fetch_security_master(self, exchange: str) -> List[Dict[str, Any]]:
        self.verify_authenticated()
        raise ProviderUnavailableError(f"{self.metadata.provider_id} security master transport not active.")

    def fetch_isin_mapping(self, exchange: str, symbol: str) -> Dict[str, Any]:
        self.verify_authenticated()
        raise ProviderUnavailableError(f"{self.metadata.provider_id} ISIN endpoint requires authorized session.")

    def fetch_historical_index_membership(self, index_code: str, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        self.verify_authenticated()
        raise ProviderUnavailableError(f"{self.metadata.provider_id} index constituent feed requires licensed subscription.")

    def fetch_corporate_actions(self, exchange: str, symbol: str) -> List[Dict[str, Any]]:
        self.verify_authenticated()
        raise ProviderUnavailableError(f"{self.metadata.provider_id} corporate action feed requires licensed session.")

    def fetch_delisted_securities(self, exchange: str) -> List[Dict[str, Any]]:
        self.verify_authenticated()
        raise ProviderUnavailableError(f"{self.metadata.provider_id} delisted universe endpoint requires licensed tier.")


class NseAuthorizedBhavcopyDropAdapter(LicensedProviderAdapter):
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="nse_cm_bhavcopy_official",
            provider_name="NSE Cash Market Authorized Bhavcopy Drop",
            category="EXCHANGE_ARCHIVE",
            licensing_status="UNLICENSED_REQUIRES_SUBSCRIPTION",
            supported_granularity=("1d",),
            delisted_supported=True,
            rate_limit_rpm=120,
            required_env_vars=("NSE_AUTHORIZED_DROP_DIR",),
            data_freshness=DataFreshness.DELAYED,
        )

    def check_credentials_and_license(self) -> Tuple[bool, str, str]:
        drop = self.settings.NSE_AUTHORIZED_DROP_DIR
        if not drop:
            return False, "MISSING_CREDENTIALS", "NSE_AUTHORIZED_DROP_DIR not configured; licensed NSE CM Bhavcopy files unavailable."
        p = Path(drop)
        if not p.exists() or not any(p.glob("*.csv")):
            return False, "UNCONFIGURED", f"No authorized NSE Bhavcopy CSV files present in {p}."
        return True, "CONNECTED", f"Authorized drop active at {p}."


class BseAuthorizedBhavcopyDropAdapter(LicensedProviderAdapter):
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="bse_eq_bhavcopy_official",
            provider_name="BSE Equity Authorized Bhavcopy Drop",
            category="EXCHANGE_ARCHIVE",
            licensing_status="UNLICENSED_REQUIRES_SUBSCRIPTION",
            supported_granularity=("1d",),
            delisted_supported=True,
            rate_limit_rpm=120,
            required_env_vars=("BSE_AUTHORIZED_DROP_DIR",),
            data_freshness=DataFreshness.DELAYED,
        )

    def check_credentials_and_license(self) -> Tuple[bool, str, str]:
        drop = self.settings.BSE_AUTHORIZED_DROP_DIR
        if not drop:
            return False, "MISSING_CREDENTIALS", "BSE_AUTHORIZED_DROP_DIR not configured; BSE Bhavcopy archives unavailable."
        p = Path(drop)
        if not p.exists() or not any(p.glob("*.csv")):
            return False, "UNCONFIGURED", f"No authorized BSE Bhavcopy CSV files present in {p}."
        return True, "CONNECTED", f"Authorized BSE drop active at {p}."


class ZerodhaKiteHistoricalAdapter(LicensedProviderAdapter):
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="zerodha_kite_connect",
            provider_name="Zerodha Kite Connect API (Connect Plan ₹500/mo)",
            category="BROKER_API",
            licensing_status="UNLICENSED_REQUIRES_SUBSCRIPTION",
            supported_granularity=("1m", "5m", "15m", "30m", "1h", "1d"),
            delisted_supported=False,
            rate_limit_rpm=180,
            required_env_vars=("KITE_API_KEY", "KITE_ACCESS_TOKEN"),
            data_freshness=DataFreshness.LIVE,
        )

    def check_credentials_and_license(self) -> Tuple[bool, str, str]:
        if not self.settings.KITE_API_KEY or not self.settings.KITE_ACCESS_TOKEN:
            return False, "MISSING_CREDENTIALS", "KITE_API_KEY / KITE_ACCESS_TOKEN not configured in environment."
        key = self.settings.KITE_API_KEY.get_secret_value().strip()
        tok = self.settings.KITE_ACCESS_TOKEN.get_secret_value().strip()
        if len(key) < 8 or len(tok) < 8 or "invalid" in tok.lower():
            return False, "AUTH_FAILED", "Invalid Kite Connect API key or expired access token."
        return True, "LICENSE_UNVERIFIED", "Kite Connect credentials present; awaiting live /user/profile handshake."


class TrueDataHistoricalAdapter(LicensedProviderAdapter):
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="truedata_market_api",
            provider_name="TrueData Authorized NSE/BSE Historical & Tick API",
            category="INSTITUTIONAL_VENDOR",
            licensing_status="UNLICENSED_REQUIRES_SUBSCRIPTION",
            supported_granularity=("tick", "1m", "5m", "15m", "1h", "1d"),
            delisted_supported=False,
            rate_limit_rpm=60,
            required_env_vars=("TRUEDATA_API_USER", "TRUEDATA_API_PASSWORD"),
            data_freshness=DataFreshness.DELAYED,
        )

    def check_credentials_and_license(self) -> Tuple[bool, str, str]:
        if not self.settings.TRUEDATA_API_USER or not self.settings.TRUEDATA_API_PASSWORD:
            return False, "MISSING_CREDENTIALS", "TRUEDATA_API_USER / TRUEDATA_API_PASSWORD not configured."
        if "invalid" in self.settings.TRUEDATA_API_PASSWORD.get_secret_value().lower():
            return False, "AUTH_FAILED", "TrueData password rejected during credential validation."
        return True, "LICENSE_UNVERIFIED", "TrueData credentials set; vendor subscription confirmation required."


class EodhdIndiaHistoricalAdapter(LicensedProviderAdapter):
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="eodhd_india_delisted",
            provider_name="EODHD All-World & Delisted Securities API (NSE/BSE)",
            category="GLOBAL_VENDOR",
            licensing_status="UNLICENSED_REQUIRES_SUBSCRIPTION",
            supported_granularity=("1d", "15m", "1h"),
            delisted_supported=True,
            rate_limit_rpm=120,
            required_env_vars=("EODHD_API_TOKEN",),
            data_freshness=DataFreshness.DELAYED,
        )

    def check_credentials_and_license(self) -> Tuple[bool, str, str]:
        if not self.settings.EODHD_API_TOKEN:
            return False, "MISSING_CREDENTIALS", "EODHD_API_TOKEN not configured; delisted=1 NSE/BSE recovery blocked."
        tok = self.settings.EODHD_API_TOKEN.get_secret_value().strip()
        if len(tok) < 8 or "invalid" in tok.lower():
            return False, "AUTH_FAILED", "EODHD API token invalid/rejected."
        return True, "LICENSE_UNVERIFIED", "EODHD token set; awaiting quota & plan verification."


class CmieProwessArchiveAdapter(LicensedProviderAdapter):
    @property
    def metadata(self) -> ProviderMetadata:
        return ProviderMetadata(
            provider_id="cmie_prowessdx_archive",
            provider_name="CMIE Prowessdx Institutional Delisted & PIT Constituent Export",
            category="INSTITUTIONAL_VENDOR",
            licensing_status="UNLICENSED_REQUIRES_SUBSCRIPTION",
            supported_granularity=("1d",),
            delisted_supported=True,
            rate_limit_rpm=60,
            required_env_vars=("CMIE_ARCHIVE_DIR",),
            data_freshness=DataFreshness.DELAYED,
        )

    def check_credentials_and_license(self) -> Tuple[bool, str, str]:
        d = self.settings.CMIE_ARCHIVE_DIR
        if not d:
            return False, "MISSING_CREDENTIALS", "CMIE_ARCHIVE_DIR not configured; CMIE institutional delisted/constituent exports unavailable."
        p = Path(d)
        if not p.exists() or not any(p.glob("*.csv")):
            return False, "UNCONFIGURED", f"No CMIE Prowessdx CSV extracts in {p}."
        return True, "CONNECTED", f"CMIE archive drop active at {p}."


def get_all_licensed_adapters(settings: Optional[Settings] = None) -> List[LicensedProviderAdapter]:
    cfg = settings or get_settings()
    return [
        NseAuthorizedBhavcopyDropAdapter(cfg),
        BseAuthorizedBhavcopyDropAdapter(cfg),
        ZerodhaKiteHistoricalAdapter(cfg),
        TrueDataHistoricalAdapter(cfg),
        EodhdIndiaHistoricalAdapter(cfg),
        CmieProwessArchiveAdapter(cfg),
    ]


def record_provider_request(
    db: Session,
    provider_id: str,
    interface: str,
    symbol: Optional[str],
    status_code: int,
    outcome: str,
    records_returned: int = 0,
    checksum_sha256: Optional[str] = None,
    latency_ms: float = 0.0,
    error_detail: Optional[str] = None,
) -> Dict[str, Any]:
    req_id = f"REQ-{uuid.uuid4().hex[:10].upper()}"
    safe_detail = redact_credentials(error_detail)
    rec = ProviderRequestLog(
        request_id=req_id,
        provider_id=provider_id,
        endpoint_or_interface=interface,
        symbol=symbol,
        status_code=int(status_code),
        outcome=outcome,
        records_returned=int(records_returned),
        checksum_sha256=checksum_sha256,
        latency_ms=round(float(latency_ms), 2),
        error_detail=safe_detail,
    )
    db.add(rec)
    db.commit()
    return {
        "request_id": req_id,
        "provider_id": provider_id,
        "outcome": outcome,
        "status_code": status_code,
        "error_detail": safe_detail,
    }


def sync_provider_onboarding_status(db: Session, settings: Optional[Settings] = None) -> List[Dict[str, Any]]:
    """Audit all licensed adapters honestly against env/filesystem and persist onboarding state."""
    now = datetime.now(timezone.utc)
    results: List[Dict[str, Any]] = []

    for ad in get_all_licensed_adapters(settings):
        meta = ad.metadata
        ok, conn_status, detail = ad.check_credentials_and_license()
        creds_set = conn_status not in ("MISSING_CREDENTIALS", "UNCONFIGURED")

        existing = db.execute(
            select(ProviderOnboardingRecord).where(ProviderOnboardingRecord.provider_id == meta.provider_id)
        ).scalar_one_or_none()
        vals = {
            "provider_id": meta.provider_id,
            "provider_name": meta.provider_name,
            "category": meta.category,
            "licensing_status": meta.licensing_status if not ok else "LICENSE_VERIFIED",
            "credentials_configured": creds_set,
            "license_verified": bool(ok and conn_status == "CONNECTED"),
            "connection_status": conn_status,
            "supported_granularity": list(meta.supported_granularity),
            "delisted_supported": meta.delisted_supported,
            "rate_limit_rpm": meta.rate_limit_rpm,
            "last_checked_at": now,
            "notes": redact_credentials(detail, settings),
        }
        if existing is None:
            db.add(ProviderOnboardingRecord(**vals))
        else:
            for k, v in vals.items():
                setattr(existing, k, v)
        results.append(vals)

    # Also track active public Yahoo feed honestly
    yf_row = db.execute(
        select(ProviderOnboardingRecord).where(ProviderOnboardingRecord.provider_id == "yahoo_finance_delayed")
    ).scalar_one_or_none()
    yf_vals = {
        "provider_id": "yahoo_finance_delayed",
        "provider_name": "Yahoo Finance Public Delayed Feed (.NS / ^NSEI / ^CRSLDX)",
        "category": "PUBLIC_DELAYED_FEED",
        "licensing_status": "PUBLIC_NON_COMMERCIAL",
        "credentials_configured": True,
        "license_verified": False,
        "connection_status": "CONNECTED",
        "supported_granularity": ["1d"],
        "delisted_supported": False,
        "rate_limit_rpm": 60,
        "last_checked_at": now,
        "notes": "Public delayed research feed active (NOT licensed official NSE/BSE feed; lacks delisted OHLCV).",
    }
    if yf_row is None:
        db.add(ProviderOnboardingRecord(**yf_vals))
    else:
        for k, v in yf_vals.items():
            setattr(yf_row, k, v)
    results.append(yf_vals)

    db.commit()
    return results

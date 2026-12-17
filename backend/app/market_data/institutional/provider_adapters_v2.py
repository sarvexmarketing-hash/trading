"""Phase 16B Module 2: Production 6-Provider Adapters implementing Common 15-Method Interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

import httpx
import pandas as pd
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import ProviderCredentialVault
from app.market_data.institutional.credential_vault import (
    canonical_provider_id,
    get_effective_credentials,
    PROVIDER_ENV_KEYS,
    seed_provider_vaults,
)
from app.market_data.institutional.licensed_adapters import (
    redact_credentials,
    record_provider_request,
    SlidingWindowRateLimiter,
)
from app.market_data.institutional.raw_vault import compute_bytes_sha256


class BaseInstitutionalProvider(ABC):
    """Unified 15-method institutional market data provider interface for all 6 Phase 16B sources."""

    provider_id: str = ""
    provider_name: str = ""
    is_official_exchange: bool = False
    supported_exchanges: tuple[str, ...] = ("NSE",)
    default_rpm: int = 60

    def __init__(
        self,
        db: Optional[Session] = None,
        settings: Optional[Settings] = None,
        http_client: Optional[httpx.Client] = None,
        rate_limiter: Optional[SlidingWindowRateLimiter] = None,
    ) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.http_client = http_client
        self.rate_limiter = rate_limiter or SlidingWindowRateLimiter(max_requests_per_minute=self.default_rpm)
        self._creds: Dict[str, str] = {}
        self._initialized = False

    def initialize(self) -> Dict[str, Any]:
        self._creds = get_effective_credentials(self.db, self.provider_id, self.settings)
        self._initialized = True
        return {"provider_id": self.provider_id, "initialized": True, "configured_keys": sorted(self._creds.keys())}

    def _ensure_init(self) -> None:
        if not self._initialized:
            self.initialize()

    def validate_configuration(self) -> Dict[str, Any]:
        self._ensure_init()
        req = PROVIDER_ENV_KEYS.get(self.provider_id, [])
        missing = [k for k in req if not self._creds.get(k)]
        if missing:
            return {
                "provider_id": self.provider_id,
                "valid": False,
                "state": "MISSING_CREDENTIALS",
                "missing_keys": missing,
                "detail": f"Missing required configuration: {', '.join(missing)}",
            }
        return {"provider_id": self.provider_id, "valid": True, "state": "LICENSE_PENDING", "missing_keys": [], "detail": "Configuration fields present."}

    @abstractmethod
    def authenticate(self) -> Dict[str, Any]:
        ...

    def verify_license(self) -> Dict[str, Any]:
        """Never confuse HTTP auth success with license approval; checks vault DB evidence."""
        if self.db is None:
            return {"provider_id": self.provider_id, "license_verified": False, "state": "LICENSE_PENDING", "detail": "No DB session to verify written license evidence."}
        seed_provider_vaults(self.db, self.settings)
        from sqlalchemy import select
        vault = self.db.execute(select(ProviderCredentialVault).where(ProviderCredentialVault.provider_id == self.provider_id)).scalar_one_or_none()
        if vault and vault.license_approved and vault.license_evidence_ref:
            return {
                "provider_id": self.provider_id,
                "license_verified": True,
                "state": vault.provider_state,
                "evidence_ref": vault.license_evidence_ref,
                "approved_by": vault.license_approved_by,
            }
        return {
            "provider_id": self.provider_id,
            "license_verified": False,
            "state": vault.provider_state if vault else "LICENSE_PENDING",
            "detail": "Written license approval required via /license/approve before automated acquisition.",
        }

    def health_check(self) -> Dict[str, Any]:
        cfg = self.validate_configuration()
        if not cfg["valid"]:
            return {"provider_id": self.provider_id, "healthy": False, "state": "MISSING_CREDENTIALS", "detail": cfg["detail"]}
        auth = self.authenticate()
        lic = self.verify_license()
        return {
            "provider_id": self.provider_id,
            "healthy": bool(auth.get("authenticated")),
            "state": lic["state"] if auth.get("authenticated") else auth.get("state", "AUTHENTICATION_FAILED"),
            "authenticated": bool(auth.get("authenticated")),
            "license_verified": bool(lic.get("license_verified")),
            "detail": redact_credentials(auth.get("detail") or cfg["detail"], self.settings),
        }

    def get_request_limits(self) -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "rate_limit_rpm": self.default_rpm, "remaining_window": max(0, self.default_rpm - len(self.rate_limiter.timestamps))}

    def get_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": f"Instruments endpoint not offered or requires authorization for {self.provider_id}."}

    def get_historical_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": f"Historical OHLCV not supported by {self.provider_id}."}

    def get_intraday_data(self, symbol: str, exchange: str, interval: str, start_date: str, end_date: str) -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": f"Intraday data is NOT_SUPPORTED on {self.provider_id}."}

    def get_corporate_actions(self, symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": f"Corporate actions endpoint NOT_SUPPORTED on {self.provider_id}."}

    def get_index_constituents(self, index_code: str, as_of_date: Optional[str] = None) -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": f"Historical index constituents NOT_SUPPORTED on {self.provider_id}."}

    def get_fundamentals(self, symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": f"Financial statements & fundamentals NOT_SUPPORTED on {self.provider_id}."}

    def get_delisted_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": f"Delisted security master NOT_SUPPORTED on {self.provider_id}."}

    @abstractmethod
    def normalize_response(self, raw_payload: Any, symbol_fallback: Optional[str] = None, exchange_fallback: str = "NSE") -> List[Dict[str, Any]]:
        ...

    @abstractmethod
    def get_data_coverage(self) -> Dict[str, Any]:
        ...

    def _log_request(self, interface: str, symbol: Optional[str], status_code: int, outcome: str, records: int = 0, checksum: Optional[str] = None, latency_ms: float = 0.0, detail: Optional[str] = None) -> None:
        if self.db is not None:
            record_provider_request(
                self.db,
                provider_id=self.provider_id,
                interface=interface,
                symbol=symbol,
                status_code=status_code,
                outcome=outcome,
                records_returned=records,
                checksum_sha256=checksum,
                latency_ms=latency_ms,
                error_detail=redact_credentials(detail, self.settings),
            )


class _AuthorizedCsvArchiveMixin:
    """Shared safe CSV/TXT archive scanner for NSE Bhavcopy, BSE Bhavcopy & CMIE Prowessdx drops."""

    def _scan_drop(self, path_str: Optional[str], globs: tuple[str, ...] = ("*.csv", "*.txt")) -> List[Path]:
        if not path_str:
            return []
        p = Path(path_str)
        if not p.exists() or not p.is_dir():
            return []
        files: List[Path] = []
        for g in globs:
            files.extend(sorted(p.glob(g)))
        return files


class NseDataAnalyticsAdapter(BaseInstitutionalProvider, _AuthorizedCsvArchiveMixin):
    """NSE Data & Analytics (UDiFF / CM Bhavcopy CSV drops + NSE Indices constituents)."""

    provider_id = "nse_data_analytics"
    provider_name = "NSE Data & Analytics Ltd / NSE Indices Ltd"
    is_official_exchange = True
    supported_exchanges = ("NSE",)
    default_rpm = 120

    def authenticate(self) -> Dict[str, Any]:
        cfg = self.validate_configuration()
        if not cfg["valid"]:
            return {"authenticated": False, "state": "MISSING_CREDENTIALS", "detail": cfg["detail"]}
        files = self._scan_drop(self._creds.get("NSE_AUTHORIZED_DROP_DIR"), ("*.csv",))
        if not files:
            return {"authenticated": False, "state": "NOT_CONFIGURED", "detail": f"Drop directory configured but contains 0 authorized NSE CSV files."}
        return {"authenticated": True, "state": "CONNECTION_VERIFIED", "detail": f"Authorized NSE archive drop verified ({len(files)} file(s))."}

    def get_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        if exchange.upper() != "NSE":
            return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": "NSE subscription covers NSE only."}
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        rows: List[Dict[str, Any]] = []
        for fp in self._scan_drop(self._creds.get("NSE_AUTHORIZED_DROP_DIR"), ("*.csv",)):
            df = pd.read_csv(fp)
            norm = self.normalize_response(df.to_dict(orient="records"), exchange_fallback="NSE")
            rows.extend(norm)
        seen = {}
        for r in rows:
            seen[(r["symbol"], r["isin"])] = {"symbol": r["symbol"], "isin": r["isin"], "exchange": "NSE"}
        return {"provider_id": self.provider_id, "status": "OK", "records": list(seen.values())}

    def get_historical_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        if exchange.upper() != "NSE":
            return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": "NSE does not serve BSE bars."}
        auth = self.authenticate()
        if not auth["authenticated"]:
            self._log_request("get_historical_ohlcv", symbol, 503, "BLOCKED_MISSING_CREDS", detail=auth["detail"])
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        out: List[Dict[str, Any]] = []
        files = self._scan_drop(self._creds.get("NSE_AUTHORIZED_DROP_DIR"), ("*.csv",))
        for fp in files:
            raw_bytes = fp.read_bytes()
            sha = compute_bytes_sha256(raw_bytes)
            df = pd.read_csv(io.BytesIO(raw_bytes))
            for rec in self.normalize_response(df.to_dict(orient="records"), symbol_fallback=symbol, exchange_fallback="NSE"):
                if rec["symbol"] == symbol.upper() and start_date <= rec["bar_date"] <= end_date:
                    rec["raw_archive_sha256"] = sha
                    rec["raw_filename"] = fp.name
                    out.append(rec)
        self._log_request("get_historical_ohlcv", symbol, 200, "SUCCESS", records=len(out))
        return {"provider_id": self.provider_id, "status": "OK", "records": out}

    def get_delisted_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        return self.get_instruments("NSE")

    def get_corporate_actions(self, symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        return {"provider_id": self.provider_id, "status": "REQUIRES_VENDOR_CONFIRMATION", "records": [], "detail": "Requires dedicated NSE corporate-action CSV drop."}

    def get_index_constituents(self, index_code: str, as_of_date: Optional[str] = None) -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "REQUIRES_VENDOR_CONFIRMATION", "records": [], "detail": "Historical index constituents require separate NSE Indices Ltd license & constituent CSV archive."}

    def normalize_response(self, raw_payload: Any, symbol_fallback: Optional[str] = None, exchange_fallback: str = "NSE") -> List[Dict[str, Any]]:
        records = raw_payload if isinstance(raw_payload, list) else []
        out: List[Dict[str, Any]] = []
        for r in records:
            m = {str(k).strip().lower(): v for k, v in r.items()}
            sym = str(m.get("symbol") or m.get("tckrsymb") or symbol_fallback or "").strip().upper()
            dt = str(m.get("bar_date") or m.get("traddt") or m.get("timestamp") or m.get("date") or "")[:10]
            if not sym or not dt:
                continue
            out.append({
                "provider_id": self.provider_id,
                "original_source": "nse_cm_bhavcopy_udiff",
                "original_symbol": sym,
                "symbol": sym,
                "isin": str(m.get("isin") or "").strip().upper() or None,
                "exchange": "NSE",
                "bar_date": dt,
                "open": float(m.get("open") or m.get("opnpric") or 0),
                "high": float(m.get("high") or m.get("hghpric") or 0),
                "low": float(m.get("low") or m.get("lwpric") or 0),
                "close": float(m.get("close") or m.get("clspric") or 0),
                "volume": int(float(m.get("volume") or m.get("ttltradgvol") or 0)),
                "is_adjusted": False,
                "adjustment_methodology": "UNADJUSTED_RAW_BHAVCOPY",
            })
        return out

    def get_data_coverage(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "exchanges": ["NSE"],
            "supports_eod": True,
            "supports_intraday": False,
            "supports_delisted": True,
            "supports_index_constituents": True,
            "supports_corporate_actions": True,
            "supports_fundamentals": False,
            "delivery_mechanism": "Authorized NSE SFTP / Portal Archive CSV Drop",
        }


class BseIndiaAdapter(BaseInstitutionalProvider, _AuthorizedCsvArchiveMixin):
    """BSE Limited Equity Historical Bhavcopy & Scrip Integration (independent from NSE)."""

    provider_id = "bse_india"
    provider_name = "BSE Limited / Asia Index Pvt. Ltd."
    is_official_exchange = True
    supported_exchanges = ("BSE",)
    default_rpm = 120

    def authenticate(self) -> Dict[str, Any]:
        cfg = self.validate_configuration()
        if not cfg["valid"]:
            return {"authenticated": False, "state": "MISSING_CREDENTIALS", "detail": cfg["detail"]}
        files = self._scan_drop(self._creds.get("BSE_AUTHORIZED_DROP_DIR"), ("*.csv",))
        if not files:
            return {"authenticated": False, "state": "NOT_CONFIGURED", "detail": "BSE drop directory contains 0 authorized CSV files."}
        return {"authenticated": True, "state": "CONNECTION_VERIFIED", "detail": f"Authorized BSE archive drop verified ({len(files)} file(s))."}

    def get_instruments(self, exchange: str = "BSE") -> Dict[str, Any]:
        if exchange.upper() != "BSE":
            return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": "BSE subscription covers BSE only."}
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        rows = []
        for fp in self._scan_drop(self._creds.get("BSE_AUTHORIZED_DROP_DIR"), ("*.csv",)):
            df = pd.read_csv(fp)
            rows.extend(self.normalize_response(df.to_dict(orient="records"), exchange_fallback="BSE"))
        seen = {(r["symbol"], r["isin"]): {"symbol": r["symbol"], "isin": r["isin"], "exchange": "BSE"} for r in rows}
        return {"provider_id": self.provider_id, "status": "OK", "records": list(seen.values())}

    def get_historical_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        if exchange.upper() != "BSE":
            return {"provider_id": self.provider_id, "status": "NOT_SUPPORTED", "records": [], "detail": "BSE does not cover NSE."}
        auth = self.authenticate()
        if not auth["authenticated"]:
            self._log_request("get_historical_ohlcv", symbol, 503, "BLOCKED_MISSING_CREDS", detail=auth["detail"])
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        out = []
        for fp in self._scan_drop(self._creds.get("BSE_AUTHORIZED_DROP_DIR"), ("*.csv",)):
            raw_bytes = fp.read_bytes()
            sha = compute_bytes_sha256(raw_bytes)
            df = pd.read_csv(io.BytesIO(raw_bytes))
            for rec in self.normalize_response(df.to_dict(orient="records"), symbol_fallback=symbol, exchange_fallback="BSE"):
                if rec["symbol"] == symbol.upper() and start_date <= rec["bar_date"] <= end_date:
                    rec["raw_archive_sha256"] = sha
                    rec["raw_filename"] = fp.name
                    out.append(rec)
        self._log_request("get_historical_ohlcv", symbol, 200, "SUCCESS", records=len(out))
        return {"provider_id": self.provider_id, "status": "OK", "records": out}

    def get_delisted_instruments(self, exchange: str = "BSE") -> Dict[str, Any]:
        return self.get_instruments("BSE")

    def get_index_constituents(self, index_code: str, as_of_date: Optional[str] = None) -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "REQUIRES_VENDOR_CONFIRMATION", "records": [], "detail": "SENSEX / BSE index constituent archives require separate Asia Index agreement."}

    def normalize_response(self, raw_payload: Any, symbol_fallback: Optional[str] = None, exchange_fallback: str = "BSE") -> List[Dict[str, Any]]:
        records = raw_payload if isinstance(raw_payload, list) else []
        out = []
        for r in records:
            m = {str(k).strip().lower(): v for k, v in r.items()}
            sym = str(m.get("symbol") or m.get("sc_name") or m.get("sc_code") or symbol_fallback or "").strip().upper()
            dt = str(m.get("bar_date") or m.get("trd_dt") or m.get("date") or "")[:10]
            if not sym or not dt:
                continue
            out.append({
                "provider_id": self.provider_id,
                "original_source": "bse_eq_bhavcopy",
                "original_symbol": sym,
                "symbol": sym,
                "isin": str(m.get("isin") or "").strip().upper() or None,
                "exchange": "BSE",
                "bar_date": dt,
                "open": float(m.get("open") or 0),
                "high": float(m.get("high") or 0),
                "low": float(m.get("low") or 0),
                "close": float(m.get("close") or 0),
                "volume": int(float(m.get("volume") or m.get("no_of_shrs") or 0)),
                "is_adjusted": False,
                "adjustment_methodology": "UNADJUSTED_RAW_BSE_BHAVCOPY",
            })
        return out

    def get_data_coverage(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "exchanges": ["BSE"],
            "supports_eod": True,
            "supports_intraday": False,
            "supports_delisted": True,
            "supports_index_constituents": True,
            "supports_corporate_actions": True,
            "supports_fundamentals": False,
            "delivery_mechanism": "Authorized BSE Datafeed SFTP / CSV Archive Drop",
        }


class ZerodhaKiteAdapter(BaseInstitutionalProvider):
    """Zerodha Kite Connect v3 OAuth + REST Historical Candles + Instruments (Active Only, 3 req/s)."""

    provider_id = "zerodha_kite_connect"
    provider_name = "Zerodha Broking Ltd (Kite Connect v3)"
    is_official_exchange = False
    supported_exchanges = ("NSE", "BSE")
    default_rpm = 180  # 3 req/s historical ceiling

    BASE_URL = "https://api.kite.trade"

    def _headers(self) -> Dict[str, str]:
        return {
            "X-Kite-Version": "3",
            "Authorization": f"token {self._creds.get('KITE_API_KEY', '')}:{self._creds.get('KITE_ACCESS_TOKEN', '')}",
        }

    def authenticate(self) -> Dict[str, Any]:
        cfg = self.validate_configuration()
        if not cfg["valid"]:
            return {"authenticated": False, "state": "MISSING_CREDENTIALS", "detail": cfg["detail"]}
        t0 = time.monotonic()
        self.rate_limiter.acquire()
        client = self.http_client or httpx.Client(timeout=10.0)
        try:
            resp = client.get(f"{self.BASE_URL}/user/profile", headers=self._headers())
            lat = (time.monotonic() - t0) * 1000.0
            if resp.status_code == 200:
                self._log_request("authenticate", None, 200, "SUCCESS", latency_ms=lat)
                return {"authenticated": True, "state": "AUTHENTICATED", "detail": "Kite OAuth /user/profile handshake succeeded (license approval & sample still required)."}
            self._log_request("authenticate", None, resp.status_code, "AUTH_ERROR", latency_ms=lat, detail=f"HTTP {resp.status_code}")
            return {"authenticated": False, "state": "AUTHENTICATION_FAILED", "detail": f"Kite rejected credentials (HTTP {resp.status_code})."}
        except Exception as exc:
            lat = (time.monotonic() - t0) * 1000.0
            self._log_request("authenticate", None, 502, "UPSTREAM_FAILURE", latency_ms=lat, detail=str(exc))
            return {"authenticated": False, "state": "AUTHENTICATION_FAILED", "detail": redact_credentials(f"Kite handshake failed: {exc}", self.settings)}
        finally:
            if self.http_client is None:
                client.close()

    def get_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        client = self.http_client or httpx.Client(timeout=15.0)
        try:
            self.rate_limiter.acquire()
            resp = client.get(f"{self.BASE_URL}/instruments/{exchange.upper()}", headers=self._headers())
            if resp.status_code != 200:
                return {"provider_id": self.provider_id, "status": "UPSTREAM_FAILURE", "records": [], "detail": f"HTTP {resp.status_code}"}
            df = pd.read_csv(io.StringIO(resp.text))
            recs = [{"symbol": str(r.get("tradingsymbol", "")).upper(), "instrument_token": r.get("instrument_token"), "exchange": exchange.upper()} for _, r in df.iterrows()]
            return {"provider_id": self.provider_id, "status": "OK", "records": recs}
        finally:
            if self.http_client is None:
                client.close()

    def _fetch_kite_candles(self, symbol: str, exchange: str, interval: str, start_date: str, end_date: str, token: Optional[str] = None) -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        inst_token = token or symbol
        client = self.http_client or httpx.Client(timeout=15.0)
        try:
            self.rate_limiter.acquire()
            url = f"{self.BASE_URL}/instruments/historical/{inst_token}/{interval}"
            resp = client.get(url, params={"from": start_date, "to": end_date}, headers=self._headers())
            if resp.status_code == 429:
                self._log_request(f"historical:{interval}", symbol, 429, "RATE_LIMITED")
                return {"provider_id": self.provider_id, "status": "RATE_LIMITED", "records": [], "detail": "Kite 3 req/s rate limit triggered."}
            if resp.status_code != 200:
                self._log_request(f"historical:{interval}", symbol, resp.status_code, "AUTH_ERROR")
                return {"provider_id": self.provider_id, "status": "FAILED", "records": [], "detail": f"HTTP {resp.status_code}"}
            candles = (resp.json().get("data") or {}).get("candles") or []
            norm = self.normalize_response(candles, symbol_fallback=symbol, exchange_fallback=exchange)
            self._log_request(f"historical:{interval}", symbol, 200, "SUCCESS", records=len(norm))
            return {"provider_id": self.provider_id, "status": "OK", "records": norm}
        finally:
            if self.http_client is None:
                client.close()

    def get_historical_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        return self._fetch_kite_candles(symbol, exchange, "day", start_date, end_date)

    def get_intraday_data(self, symbol: str, exchange: str, interval: str, start_date: str, end_date: str) -> Dict[str, Any]:
        kite_map = {"1m": "minute", "5m": "5minute", "15m": "15minute", "30m": "30minute", "1h": "60minute"}
        return self._fetch_kite_candles(symbol, exchange, kite_map.get(interval, interval), start_date, end_date)

    def normalize_response(self, raw_payload: Any, symbol_fallback: Optional[str] = None, exchange_fallback: str = "NSE") -> List[Dict[str, Any]]:
        out = []
        for row in (raw_payload if isinstance(raw_payload, list) else []):
            if isinstance(row, list) and len(row) >= 6:
                ts = str(row[0])
                out.append({
                    "provider_id": self.provider_id,
                    "original_source": "zerodha_kite_connect_v3",
                    "original_symbol": (symbol_fallback or "").upper(),
                    "symbol": (symbol_fallback or "").upper(),
                    "isin": None,
                    "exchange": exchange_fallback.upper(),
                    "bar_date": ts[:10],
                    "timestamp": ts,
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                    "volume": int(row[5]),
                    "is_adjusted": True,
                    "adjustment_methodology": "KITE_CHART_ADJUSTED",
                })
        return out

    def get_data_coverage(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "exchanges": ["NSE", "BSE"],
            "supports_eod": True,
            "supports_intraday": True,
            "supports_delisted": False,
            "supports_index_constituents": False,
            "supports_corporate_actions": False,
            "supports_fundamentals": False,
            "delivery_mechanism": "Kite Connect v3 OAuth2 REST + WebSocket (3 req/s hist)",
        }


class TrueDataAdapter(BaseInstitutionalProvider):
    """TrueData Commercial Market Data API (REST History + Auth; strictly separated from Velocity Desktop)."""

    provider_id = "truedata"
    provider_name = "TrueData Financial Information Pvt. Ltd."
    is_official_exchange = False
    supported_exchanges = ("NSE", "BSE")
    default_rpm = 300

    AUTH_URL = "https://auth.truedata.in/token"
    HIST_URL = "https://history.truedata.in"

    def authenticate(self) -> Dict[str, Any]:
        cfg = self.validate_configuration()
        if not cfg["valid"]:
            return {"authenticated": False, "state": "MISSING_CREDENTIALS", "detail": cfg["detail"]}
        client = self.http_client or httpx.Client(timeout=10.0)
        try:
            self.rate_limiter.acquire()
            resp = client.post(
                self.AUTH_URL,
                data={
                    "username": self._creds.get("TRUEDATA_API_USER", ""),
                    "password": self._creds.get("TRUEDATA_API_PASSWORD", ""),
                    "grant_type": "password",
                },
            )
            if resp.status_code == 200 and resp.json().get("access_token"):
                self._creds["_bearer"] = resp.json()["access_token"]
                self._log_request("authenticate", None, 200, "SUCCESS")
                return {"authenticated": True, "state": "AUTHENTICATED", "detail": "TrueData API OAuth token acquired."}
            self._log_request("authenticate", None, resp.status_code, "AUTH_ERROR")
            return {"authenticated": False, "state": "AUTHENTICATION_FAILED", "detail": f"TrueData auth rejected (HTTP {resp.status_code})."}
        except Exception as exc:
            self._log_request("authenticate", None, 502, "UPSTREAM_FAILURE", detail=str(exc))
            return {"authenticated": False, "state": "AUTHENTICATION_FAILED", "detail": redact_credentials(f"TrueData auth failed: {exc}", self.settings)}
        finally:
            if self.http_client is None:
                client.close()

    def _fetch_td(self, symbol: str, exchange: str, interval: str, start_date: str, end_date: str) -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        client = self.http_client or httpx.Client(timeout=15.0)
        try:
            self.rate_limiter.acquire()
            resp = client.get(
                f"{self.HIST_URL}/getbars",
                params={"symbol": symbol.upper(), "from": start_date, "to": end_date, "interval": interval, "response": "json"},
                headers={"Authorization": f"Bearer {self._creds.get('_bearer', '')}"},
            )
            if resp.status_code != 200:
                return {"provider_id": self.provider_id, "status": "FAILED", "records": [], "detail": f"HTTP {resp.status_code}"}
            records = (resp.json().get("Records") or [])
            norm = self.normalize_response(records, symbol_fallback=symbol, exchange_fallback=exchange)
            self._log_request(f"getbars:{interval}", symbol, 200, "SUCCESS", records=len(norm))
            return {"provider_id": self.provider_id, "status": "OK", "records": norm}
        finally:
            if self.http_client is None:
                client.close()

    def get_historical_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        return self._fetch_td(symbol, exchange, "eod", start_date, end_date)

    def get_intraday_data(self, symbol: str, exchange: str, interval: str, start_date: str, end_date: str) -> Dict[str, Any]:
        return self._fetch_td(symbol, exchange, interval, start_date, end_date)

    def get_delisted_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        return {"provider_id": self.provider_id, "status": "REQUIRES_VENDOR_CONFIRMATION", "records": [], "detail": "Delisted security completeness unverified on TrueData REST API."}

    def normalize_response(self, raw_payload: Any, symbol_fallback: Optional[str] = None, exchange_fallback: str = "NSE") -> List[Dict[str, Any]]:
        out = []
        for row in (raw_payload if isinstance(raw_payload, list) else []):
            if isinstance(row, list) and len(row) >= 6:
                ts = str(row[0])
                out.append({
                    "provider_id": self.provider_id,
                    "original_source": "truedata_market_api",
                    "original_symbol": (symbol_fallback or "").upper(),
                    "symbol": (symbol_fallback or "").upper(),
                    "isin": None,
                    "exchange": exchange_fallback.upper(),
                    "bar_date": ts[:10],
                    "timestamp": ts,
                    "open": float(row[1]),
                    "high": float(row[2]),
                    "low": float(row[3]),
                    "close": float(row[4]),
                    "volume": int(row[5]),
                    "is_adjusted": False,
                    "adjustment_methodology": "TRUEDATA_API",
                })
        return out

    def get_data_coverage(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "exchanges": ["NSE", "BSE"],
            "supports_eod": True,
            "supports_intraday": True,
            "supports_delisted": False,
            "supports_index_constituents": False,
            "supports_corporate_actions": False,
            "supports_fundamentals": False,
            "delivery_mechanism": "TrueData REST + WebSocket API (excludes Velocity desktop)",
        }


class EodhdAdapter(BaseInstitutionalProvider):
    """EODHD All-World REST API (EOD, Intraday, delisted=1, Splits/Dividends, Fundamentals; NOT official exchange)."""

    provider_id = "eodhd"
    provider_name = "EOD Historical Data (EODHD)"
    is_official_exchange = False
    supported_exchanges = ("NSE", "BSE")
    default_rpm = 120

    BASE_URL = "https://eodhd.com/api"

    def authenticate(self) -> Dict[str, Any]:
        cfg = self.validate_configuration()
        if not cfg["valid"]:
            return {"authenticated": False, "state": "MISSING_CREDENTIALS", "detail": cfg["detail"]}
        client = self.http_client or httpx.Client(timeout=10.0)
        try:
            self.rate_limiter.acquire()
            resp = client.get(f"{self.BASE_URL}/user", params={"api_token": self._creds["EODHD_API_TOKEN"], "fmt": "json"})
            if resp.status_code == 200:
                self._log_request("authenticate", None, 200, "SUCCESS")
                return {"authenticated": True, "state": "AUTHENTICATED", "detail": "EODHD /api/user verified (third-party vendor, not official exchange)."}
            self._log_request("authenticate", None, resp.status_code, "AUTH_ERROR")
            return {"authenticated": False, "state": "AUTHENTICATION_FAILED", "detail": f"EODHD token rejected (HTTP {resp.status_code})."}
        except Exception as exc:
            self._log_request("authenticate", None, 502, "UPSTREAM_FAILURE", detail=str(exc))
            return {"authenticated": False, "state": "AUTHENTICATION_FAILED", "detail": redact_credentials(f"EODHD user probe failed: {exc}", self.settings)}
        finally:
            if self.http_client is None:
                client.close()

    def _query(self, path: str, params: Optional[Dict[str, Any]] = None) -> httpx.Response:
        client = self.http_client or httpx.Client(timeout=15.0)
        try:
            self.rate_limiter.acquire()
            p = dict(params or {})
            p["api_token"] = self._creds.get("EODHD_API_TOKEN", "")
            p.setdefault("fmt", "json")
            return client.get(f"{self.BASE_URL}{path}", params=p)
        finally:
            if self.http_client is None:
                client.close()

    def get_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        resp = self._query(f"/exchange-symbol-list/{exchange.upper()}")
        if resp.status_code != 200:
            return {"provider_id": self.provider_id, "status": "FAILED", "records": [], "detail": f"HTTP {resp.status_code}"}
        recs = [{"symbol": r.get("Code"), "isin": r.get("Isin"), "exchange": exchange.upper(), "name": r.get("Name")} for r in resp.json()]
        return {"provider_id": self.provider_id, "status": "OK", "records": recs}

    def get_delisted_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        resp = self._query(f"/exchange-symbol-list/{exchange.upper()}", {"delisted": 1})
        if resp.status_code != 200:
            return {"provider_id": self.provider_id, "status": "FAILED", "records": [], "detail": f"HTTP {resp.status_code}"}
        recs = [{"symbol": r.get("Code"), "isin": r.get("Isin"), "exchange": exchange.upper(), "name": r.get("Name"), "delisted": True} for r in resp.json()]
        return {"provider_id": self.provider_id, "status": "OK", "records": recs}

    def get_historical_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        resp = self._query(f"/eod/{symbol.upper()}.{exchange.upper()}", {"from": start_date, "to": end_date})
        if resp.status_code != 200:
            self._log_request("get_historical_ohlcv", symbol, resp.status_code, "FAILED")
            return {"provider_id": self.provider_id, "status": "FAILED", "records": [], "detail": f"HTTP {resp.status_code}"}
        norm = self.normalize_response(resp.json(), symbol_fallback=symbol, exchange_fallback=exchange)
        self._log_request("get_historical_ohlcv", symbol, 200, "SUCCESS", records=len(norm))
        return {"provider_id": self.provider_id, "status": "OK", "records": norm}

    def get_intraday_data(self, symbol: str, exchange: str, interval: str, start_date: str, end_date: str) -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        resp = self._query(f"/intraday/{symbol.upper()}.{exchange.upper()}", {"interval": interval})
        if resp.status_code != 200:
            return {"provider_id": self.provider_id, "status": "FAILED", "records": [], "detail": f"HTTP {resp.status_code}"}
        return {"provider_id": self.provider_id, "status": "OK", "records": self.normalize_response(resp.json(), symbol, exchange)}

    def get_corporate_actions(self, symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        splits = self._query(f"/splits/{symbol.upper()}.{exchange.upper()}")
        divs = self._query(f"/div/{symbol.upper()}.{exchange.upper()}")
        actions = []
        if splits.status_code == 200 and isinstance(splits.json(), list):
            for s in splits.json():
                actions.append({"symbol": symbol.upper(), "action_type": "SPLIT", "ex_date": s.get("date"), "ratio_or_amount": str(s.get("split"))})
        if divs.status_code == 200 and isinstance(divs.json(), list):
            for d in divs.json():
                actions.append({"symbol": symbol.upper(), "action_type": "DIVIDEND", "ex_date": d.get("date"), "ratio_or_amount": str(d.get("value"))})
        return {"provider_id": self.provider_id, "status": "OK", "records": actions}

    def get_fundamentals(self, symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        resp = self._query(f"/fundamentals/{symbol.upper()}.{exchange.upper()}")
        if resp.status_code != 200:
            return {"provider_id": self.provider_id, "status": "FAILED", "records": [], "detail": f"HTTP {resp.status_code}"}
        data = resp.json()
        hl = data.get("Highlights") or {}
        recs = [{"metric_name": k, "metric_value": float(v), "fiscal_period": "LATEST"} for k, v in hl.items() if isinstance(v, (int, float))]
        return {"provider_id": self.provider_id, "status": "OK", "records": recs}

    def normalize_response(self, raw_payload: Any, symbol_fallback: Optional[str] = None, exchange_fallback: str = "NSE") -> List[Dict[str, Any]]:
        out = []
        for r in (raw_payload if isinstance(raw_payload, list) else []):
            dt = str(r.get("date") or r.get("datetime") or "")[:10]
            if not dt:
                continue
            out.append({
                "provider_id": self.provider_id,
                "original_source": "eodhd_rest_api",
                "original_symbol": f"{(symbol_fallback or '').upper()}.{exchange_fallback.upper()}",
                "symbol": (symbol_fallback or "").upper(),
                "isin": None,
                "exchange": exchange_fallback.upper(),
                "bar_date": dt,
                "timestamp": str(r.get("datetime") or dt),
                "open": float(r.get("open") or 0),
                "high": float(r.get("high") or 0),
                "low": float(r.get("low") or 0),
                "close": float(r.get("close") or 0),
                "volume": int(float(r.get("volume") or 0)),
                "is_adjusted": False,
                "adjustment_methodology": "EODHD_UNADJUSTED_CLOSE",
            })
        return out

    def get_data_coverage(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "exchanges": ["NSE", "BSE"],
            "supports_eod": True,
            "supports_intraday": True,
            "supports_delisted": True,
            "supports_index_constituents": False,
            "supports_corporate_actions": True,
            "supports_fundamentals": True,
            "delivery_mechanism": "EODHD REST API (non-US ~6-7y depth; NOT an official exchange feed)",
        }


class CmieProwessdxAdapter(BaseInstitutionalProvider, _AuthorizedCsvArchiveMixin):
    """CMIE Prowessdx Delimited Text / CSV Export Integration (File Export Only — NO Invented REST API)."""

    provider_id = "cmie_prowessdx"
    provider_name = "CMIE Prowessdx"
    is_official_exchange = False
    supported_exchanges = ("NSE", "BSE")
    default_rpm = 60

    def authenticate(self) -> Dict[str, Any]:
        cfg = self.validate_configuration()
        if not cfg["valid"]:
            return {"authenticated": False, "state": "MISSING_CREDENTIALS", "detail": cfg["detail"]}
        files = self._scan_drop(self._creds.get("CMIE_ARCHIVE_DIR"), ("*.csv", "*.txt"))
        if not files:
            return {"authenticated": False, "state": "NOT_CONFIGURED", "detail": "CMIE archive directory contains 0 .txt/.csv Prowessdx extracts."}
        return {"authenticated": True, "state": "CONNECTION_VERIFIED", "detail": f"CMIE Prowessdx export drop verified ({len(files)} file(s))."}

    def _read_cmie_files(self) -> List[Dict[str, Any]]:
        rows: List[Dict[str, Any]] = []
        for fp in self._scan_drop(self._creds.get("CMIE_ARCHIVE_DIR"), ("*.csv", "*.txt")):
            sep = "\t" if fp.suffix.lower() == ".txt" else ","
            df = pd.read_csv(fp, sep=sep)
            rows.extend(df.to_dict(orient="records"))
        return rows

    def get_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        raw = self._read_cmie_files()
        seen = {}
        for r in raw:
            m = {str(k).strip().lower(): v for k, v in r.items()}
            sym = str(m.get("symbol") or m.get("nse_symbol") or m.get("co_code") or "").strip().upper()
            if sym:
                seen[sym] = {"symbol": sym, "isin": m.get("isin"), "co_code": m.get("co_code"), "exchange": exchange.upper()}
        return {"provider_id": self.provider_id, "status": "OK", "records": list(seen.values())}

    def get_delisted_instruments(self, exchange: str = "NSE") -> Dict[str, Any]:
        return self.get_instruments(exchange)

    def get_historical_ohlcv(self, symbol: str, exchange: str, start_date: str, end_date: str) -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        raw = self._read_cmie_files()
        norm = [r for r in self.normalize_response(raw, symbol, exchange) if r["symbol"] == symbol.upper() and start_date <= r["bar_date"] <= end_date]
        return {"provider_id": self.provider_id, "status": "OK", "records": norm}

    def get_fundamentals(self, symbol: str, exchange: str = "NSE") -> Dict[str, Any]:
        auth = self.authenticate()
        if not auth["authenticated"]:
            return {"provider_id": self.provider_id, "status": auth["state"], "records": [], "detail": auth["detail"]}
        out = []
        for r in self._read_cmie_files():
            m = {str(k).strip().lower(): v for k, v in r.items()}
            sym = str(m.get("symbol") or m.get("co_name") or "").strip().upper()
            if sym != symbol.upper():
                continue
            for metric in ("total_income", "pat", "net_worth", "total_assets", "market_cap"):
                if metric in m and pd.notna(m[metric]):
                    out.append({"symbol": sym, "isin": m.get("isin"), "fiscal_period": str(m.get("year") or m.get("bar_date") or "ANNUAL"), "metric_name": metric, "metric_value": float(m[metric])})
        return {"provider_id": self.provider_id, "status": "OK", "records": out}

    def normalize_response(self, raw_payload: Any, symbol_fallback: Optional[str] = None, exchange_fallback: str = "NSE") -> List[Dict[str, Any]]:
        out = []
        for r in (raw_payload if isinstance(raw_payload, list) else []):
            m = {str(k).strip().lower(): v for k, v in r.items()}
            sym = str(m.get("symbol") or m.get("nse_symbol") or symbol_fallback or "").strip().upper()
            dt = str(m.get("bar_date") or m.get("date") or m.get("co_stkdate") or "")[:10]
            if not sym or not dt or m.get("close") is None:
                continue
            c = float(m.get("close"))
            out.append({
                "provider_id": self.provider_id,
                "original_source": "cmie_prowessdx_export",
                "original_symbol": sym,
                "symbol": sym,
                "isin": str(m.get("isin") or "").strip().upper() or None,
                "exchange": exchange_fallback.upper(),
                "bar_date": dt,
                "open": float(m.get("open") or c),
                "high": float(m.get("high") or c),
                "low": float(m.get("low") or c),
                "close": c,
                "volume": int(float(m.get("volume") or 0)),
                "is_adjusted": False,
                "adjustment_methodology": "CMIE_UNADJUSTED_EXPORT",
            })
        return out

    def get_data_coverage(self) -> Dict[str, Any]:
        return {
            "provider_id": self.provider_id,
            "exchanges": ["NSE", "BSE"],
            "supports_eod": True,
            "supports_intraday": False,
            "supports_delisted": True,
            "supports_index_constituents": True,
            "supports_corporate_actions": True,
            "supports_fundamentals": True,
            "delivery_mechanism": "CMIE Prowessdx Delimited .TXT / CSV Batch Extraction Wizard (no public REST API)",
        }


def get_institutional_adapter(provider_id: str, db: Optional[Session] = None, settings: Optional[Settings] = None, http_client: Optional[httpx.Client] = None) -> BaseInstitutionalProvider:
    cid = canonical_provider_id(provider_id)
    mapping = {
        "nse_data_analytics": NseDataAnalyticsAdapter,
        "bse_india": BseIndiaAdapter,
        "zerodha_kite_connect": ZerodhaKiteAdapter,
        "truedata": TrueDataAdapter,
        "eodhd": EodhdAdapter,
        "cmie_prowessdx": CmieProwessdxAdapter,
    }
    cls = mapping.get(cid)
    if cls is None:
        raise ValueError(f"Unknown provider '{provider_id}'.")
    return cls(db=db, settings=settings, http_client=http_client)


def get_all_v2_adapters(db: Optional[Session] = None, settings: Optional[Settings] = None) -> List[BaseInstitutionalProvider]:
    return [get_institutional_adapter(pid, db=db, settings=settings) for pid in ("nse_data_analytics", "bse_india", "zerodha_kite_connect", "truedata", "eodhd", "cmie_prowessdx")]

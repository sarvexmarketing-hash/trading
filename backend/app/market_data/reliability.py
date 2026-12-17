"""Data Reliability, Retry Handling, Consistency Checks & Provider Health Monitoring."""

from dataclasses import dataclass, field
from datetime import datetime
import time
from typing import Callable, Dict, List, Optional, TypeVar

from app.core.logging import get_logger
from app.market_data.base import CandleDTO, DataFreshness
from app.market_data.calendar import UTC, get_market_status
from app.market_data.validator import ValidationReport

logger = get_logger(__name__)
T = TypeVar("T")


@dataclass
class ProviderHealthState:
    provider_name: str
    status: str = "UNKNOWN"  # HEALTHY | DEGRADED | UNAVAILABLE | UNKNOWN
    total_requests: int = 0
    total_failures: int = 0
    consecutive_failures: int = 0
    avg_latency_ms: float = 0.0
    last_success_at: Optional[datetime] = None
    last_failure_at: Optional[datetime] = None
    last_error: Optional[str] = None


@dataclass
class DataAlert:
    severity: str  # INFO | WARNING | CRITICAL
    category: str  # STALE_DATA | MISSING_CANDLES | PROVIDER_FAILURE | CONSISTENCY
    symbol: str
    message: str
    timestamp: datetime = field(default_factory=lambda: datetime.now(UTC))


class ProviderMonitor:
    def __init__(self) -> None:
        self._health: Dict[str, ProviderHealthState] = {}
        self._alerts: List[DataAlert] = []

    def execute_with_retry(
        self,
        provider_name: str,
        fn: Callable[[], T],
        max_retries: int = 2,
        backoff_seconds: float = 0.4,
    ) -> T:
        state = self._health.setdefault(provider_name, ProviderHealthState(provider_name=provider_name))
        last_exc: Exception | None = None

        for attempt in range(max_retries + 1):
            state.total_requests += 1
            t0 = time.monotonic()
            try:
                result = fn()
                latency_ms = (time.monotonic() - t0) * 1000.0
                n = max(1, state.total_requests - state.total_failures)
                state.avg_latency_ms = round(((state.avg_latency_ms * (n - 1)) + latency_ms) / n, 1)
                state.consecutive_failures = 0
                state.last_success_at = datetime.now(UTC)
                state.status = "HEALTHY"
                return result
            except Exception as exc:
                last_exc = exc
                state.total_failures += 1
                state.consecutive_failures += 1
                state.last_failure_at = datetime.now(UTC)
                state.last_error = str(exc)
                state.status = "UNAVAILABLE" if state.consecutive_failures >= 3 else "DEGRADED"
                if attempt < max_retries:
                    time.sleep(backoff_seconds * (2 ** attempt))

        self.add_alert(
            DataAlert(
                severity="CRITICAL",
                category="PROVIDER_FAILURE",
                symbol="SYSTEM",
                message=f"Provider '{provider_name}' failed after {max_retries + 1} attempts: {last_exc}",
            )
        )
        assert last_exc is not None
        raise last_exc

    def add_alert(self, alert: DataAlert) -> None:
        self._alerts.append(alert)
        if len(self._alerts) > 200:
            self._alerts = self._alerts[-200:]

    def run_consistency_checks(
        self,
        symbol: str,
        candles: List[CandleDTO],
        report: ValidationReport,
        freshness: DataFreshness,
    ) -> List[DataAlert]:
        new_alerts: List[DataAlert] = []
        if freshness == DataFreshness.STALE:
            new_alerts.append(
                DataAlert(
                    severity="WARNING",
                    category="STALE_DATA",
                    symbol=symbol,
                    message=f"{symbol} market data exceeds freshness threshold (marked STALE).",
                )
            )
        elif freshness == DataFreshness.UNAVAILABLE:
            new_alerts.append(
                DataAlert(
                    severity="CRITICAL",
                    category="PROVIDER_FAILURE",
                    symbol=symbol,
                    message=f"{symbol} real market data is UNAVAILABLE from configured provider.",
                )
            )

        if report.missing_timestamps:
            new_alerts.append(
                DataAlert(
                    severity="WARNING",
                    category="MISSING_CANDLES",
                    symbol=symbol,
                    message=f"{symbol} has {len(report.missing_timestamps)} missing expected trading slot(s).",
                )
            )

        # Single-bar extreme price spike (> 25% move without split) & monotonicity check
        for i in range(1, len(candles)):
            if candles[i].timestamp <= candles[i - 1].timestamp:
                new_alerts.append(
                    DataAlert(
                        severity="CRITICAL",
                        category="CONSISTENCY",
                        symbol=symbol,
                        message=f"{symbol} non-monotonic candle timestamp detected at {candles[i].timestamp}.",
                    )
                )
                break
            prev_c = candles[i - 1].close
            curr_c = candles[i].close
            if prev_c > 0 and abs(curr_c - prev_c) / prev_c > 0.25:
                new_alerts.append(
                    DataAlert(
                        severity="WARNING",
                        category="CONSISTENCY",
                        symbol=symbol,
                        message=f"{symbol} single-bar jump >25% ({prev_c} -> {curr_c}) on {candles[i].timestamp.date()}; verify corporate action adjustment.",
                    )
                )

        for a in new_alerts:
            self.add_alert(a)
        return new_alerts

    def summary(self) -> Dict[str, object]:
        return {
            "market_session_nse": get_market_status(exchange="NSE").value,
            "market_session_bse": get_market_status(exchange="BSE").value,
            "providers": [
                {
                    "provider_name": s.provider_name,
                    "status": s.status,
                    "total_requests": s.total_requests,
                    "total_failures": s.total_failures,
                    "consecutive_failures": s.consecutive_failures,
                    "avg_latency_ms": s.avg_latency_ms,
                    "last_success_at": s.last_success_at.isoformat() if s.last_success_at else None,
                    "last_failure_at": s.last_failure_at.isoformat() if s.last_failure_at else None,
                    "last_error": s.last_error,
                }
                for s in self._health.values()
            ],
            "alerts": [
                {
                    "severity": a.severity,
                    "category": a.category,
                    "symbol": a.symbol,
                    "message": a.message,
                    "timestamp": a.timestamp.isoformat(),
                }
                for a in reversed(self._alerts[-40:])
            ],
        }

    def persist_health_snapshot(self, db, user_id=None) -> int:
        """Persist current provider health logs & emit STALE_MARKET_DATA / PROVIDER_OUTAGE alerts."""
        from app.alerts.service import emit_alert
        from app.db.models import MarketDataHealthLog

        written = 0
        for s in self._health.values():
            db.add(
                MarketDataHealthLog(
                    provider_name=s.provider_name,
                    status=s.status,
                    latency_ms=s.avg_latency_ms,
                    consecutive_failures=s.consecutive_failures,
                    error_message=s.last_error[:490] if s.last_error else None,
                )
            )
            written += 1
            if s.status == "UNAVAILABLE":
                emit_alert(
                    db,
                    alert_type="PROVIDER_OUTAGE",
                    title=f"Market Data Outage: {s.provider_name}",
                    message=s.last_error or f"{s.provider_name} consecutive failures: {s.consecutive_failures}",
                    severity="CRITICAL",
                    user_id=user_id,
                    commit=False,
                )
        for a in self._alerts[-10:]:
            if a.category == "STALE_DATA":
                emit_alert(
                    db,
                    alert_type="STALE_MARKET_DATA",
                    title=f"Stale Market Data: {a.symbol}",
                    message=a.message,
                    severity="WARNING",
                    symbol=a.symbol,
                    user_id=user_id,
                    commit=False,
                )
        if written:
            db.commit()
        return written


_monitor_instance: Optional[ProviderMonitor] = None


def get_provider_monitor() -> ProviderMonitor:
    global _monitor_instance
    if _monitor_instance is None:
        _monitor_instance = ProviderMonitor()
    return _monitor_instance

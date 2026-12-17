"""Deterministic, realistic synthetic DEMO market data provider.

Clearly labels all returned data as DEMO so the platform never pretends
demonstration fixtures are live exchange prices.
"""

from datetime import datetime, time, timedelta
import hashlib
from typing import List

import numpy as np

from app.market_data.base import (
    CandleDTO,
    DataFreshness,
    MarketDataProvider,
    SnapshotDTO,
)
from app.market_data.calendar import IST, UTC, get_market_status, is_trading_day, normalize_utc
from app.market_data.universe import get_instrument_spec


class DemoMarketDataProvider(MarketDataProvider):
    @property
    def provider_name(self) -> str:
        return "demo_nse_fixture"

    @property
    def default_freshness(self) -> DataFreshness:
        return DataFreshness.DEMO

    def _seed_for(self, symbol: str, exchange: str, timeframe: str) -> int:
        digest = hashlib.sha256(f"{exchange}:{symbol}:{timeframe}".encode()).hexdigest()
        return int(digest[:8], 16)

    def _generate_slots(self, timeframe: str, start: datetime, end: datetime, exchange: str) -> List[datetime]:
        start_utc = normalize_utc(start)
        end_utc = normalize_utc(end)
        slots: List[datetime] = []

        if timeframe == "1d":
            cur = start_utc.astimezone(IST).date()
            end_d = end_utc.astimezone(IST).date()
            while cur <= end_d:
                if is_trading_day(cur, exchange):
                    dt_ist = datetime.combine(cur, time(15, 30), tzinfo=IST)
                    slots.append(dt_ist.astimezone(UTC))
                cur += timedelta(days=1)
        elif timeframe == "1wk":
            cur = start_utc.astimezone(IST).date()
            end_d = end_utc.astimezone(IST).date()
            while cur <= end_d:
                if cur.weekday() == 4 and is_trading_day(cur, exchange):
                    dt_ist = datetime.combine(cur, time(15, 30), tzinfo=IST)
                    slots.append(dt_ist.astimezone(UTC))
                cur += timedelta(days=1)
        else:
            step_minutes = {"1m": 1, "5m": 5, "15m": 15, "30m": 30, "1h": 60}[timeframe]
            cur_date = start_utc.astimezone(IST).date()
            end_d = end_utc.astimezone(IST).date()
            while cur_date <= end_d:
                if is_trading_day(cur_date, exchange):
                    t_cursor = datetime.combine(cur_date, time(9, 15), tzinfo=IST)
                    t_close = datetime.combine(cur_date, time(15, 30), tzinfo=IST)
                    while t_cursor <= t_close:
                        t_utc = t_cursor.astimezone(UTC)
                        if start_utc <= t_utc <= end_utc:
                            slots.append(t_utc)
                        t_cursor += timedelta(minutes=step_minutes)
                cur_date += timedelta(days=1)
        return slots

    def fetch_candles(
        self,
        symbol: str,
        exchange: str,
        timeframe: str,
        start: datetime,
        end: datetime,
    ) -> List[CandleDTO]:
        spec = get_instrument_spec(symbol, exchange)
        base_price = spec.base_price if spec else 1000.0
        annual_vol = spec.annual_vol if spec else 0.24

        slots = self._generate_slots(timeframe, start, end, exchange)
        if not slots:
            return []

        rng = np.random.default_rng(self._seed_for(symbol.upper(), exchange.upper(), timeframe))
        bars_per_year = {
            "1m": 252 * 375,
            "5m": 252 * 75,
            "15m": 252 * 25,
            "30m": 252 * 13,
            "1h": 252 * 7,
            "1d": 252,
            "1wk": 52,
        }.get(timeframe, 252)

        step_vol = annual_vol / np.sqrt(bars_per_year)
        # Regime-switching drift + mean-reverting + momentum structure so ML & indicators see genuine signal structure
        n = len(slots)
        regimes = np.zeros(n)
        regime = 1.0
        for i in range(n):
            if rng.random() < 0.03:
                regime = rng.choice([-1.0, 0.3, 1.2])
            regimes[i] = regime

        # Build returns with realistic autocorrelation + volatility clustering
        shocks = rng.normal(0.0, step_vol, size=n)
        vol_cluster = np.ones(n)
        returns = np.zeros(n)
        for i in range(n):
            if i > 0:
                vol_cluster[i] = 0.85 * vol_cluster[i - 1] + 0.15 * (1.0 + 2.0 * abs(returns[i - 1]) / max(step_vol, 1e-6))
            drift = 0.00025 * regimes[i] if timeframe in ("1d", "1wk") else 0.00003 * regimes[i]
            momentum = 0.12 * returns[i - 1] if i > 0 else 0.0
            returns[i] = drift + momentum + shocks[i] * np.clip(vol_cluster[i], 0.7, 2.2)

        # Anchor final bar near base_price
        raw_prices = np.exp(np.cumsum(returns))
        scale = base_price / raw_prices[-1]
        closes = raw_prices * scale

        candles: List[CandleDTO] = []
        base_vol = 2_400_000 if (spec and spec.instrument_type == "EQUITY") else 0
        for i, ts in enumerate(slots):
            c = float(closes[i])
            prev_c = float(closes[i - 1]) if i > 0 else c * (1.0 - float(returns[0]))
            gap = float(rng.normal(0.0, step_vol * 0.25))
            o = max(0.05, prev_c * (1.0 + gap))
            spread = abs(float(rng.normal(0.0, step_vol * 0.7))) + abs(c - o) / max(o, 1e-6) * 0.3
            h = max(o, c) * (1.0 + spread * float(rng.uniform(0.3, 1.0)))
            l = max(0.05, min(o, c) * (1.0 - spread * float(rng.uniform(0.3, 1.0))))
            vwap = (h + l + c) / 3.0
            vol_mult = float(np.clip(1.0 + 1.8 * abs(returns[i]) / max(step_vol, 1e-6) + rng.exponential(0.3), 0.4, 4.5))
            vol = int(base_vol * vol_mult) if base_vol > 0 else int(1_000_000 * vol_mult)

            candles.append(
                CandleDTO(
                    symbol=symbol.upper(),
                    exchange=exchange.upper(),
                    timeframe=timeframe,
                    timestamp=ts,
                    open=round(o, 2),
                    high=round(h, 2),
                    low=round(l, 2),
                    close=round(c, 2),
                    volume=vol,
                    vwap=round(vwap, 2),
                    data_source=self.provider_name,
                    adjusted_close=round(c, 2),
                    is_adjusted=True,
                )
            )
        return candles

    def fetch_snapshot(self, symbol: str, exchange: str) -> SnapshotDTO:
        end = datetime.now(UTC)
        start = end - timedelta(days=10)
        candles = self.fetch_candles(symbol, exchange, "1d", start, end)
        last = candles[-1]
        prev = candles[-2] if len(candles) >= 2 else last
        change = round(last.close - prev.close, 2)
        change_pct = round((change / prev.close) * 100.0, 2) if prev.close else 0.0

        return SnapshotDTO(
            symbol=symbol.upper(),
            exchange=exchange.upper(),
            timestamp=last.timestamp,
            last_price=last.close,
            prev_close=prev.close,
            change=change,
            change_pct=change_pct,
            volume=last.volume,
            vwap=last.vwap,
            market_status=get_market_status(exchange=exchange),
            data_freshness=DataFreshness.DEMO,
            data_source=self.provider_name,
        )

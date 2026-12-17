"""Independent Risk Management Engine.

Hard risk constraints can never be overridden by ML predictions or bullish signals.
"""

from dataclasses import dataclass, field
import math
from typing import Dict, List, Optional


@dataclass
class RiskPolicy:
    max_risk_per_trade_pct: float = 1.5
    max_position_pct: float = 15.0
    max_total_exposure_pct: float = 80.0
    max_daily_loss_pct: float = 3.0
    max_drawdown_pct: float = 12.0
    min_risk_reward: float = 1.5
    max_sector_concentration_pct: float = 35.0
    atr_stop_multiplier: float = 2.0
    max_consecutive_losses: int = 3
    max_correlated_positions: int = 3
    disable_low_vol_signals: bool = True
    disable_midcap_signals: bool = True
    circuit_breaker_active: bool = False
    allow_stale_data_signals: bool = False


@dataclass
class PortfolioState:
    total_equity: float
    cash_balance: float
    current_exposure: float
    daily_pnl: float
    peak_equity: float
    sector_exposures: Dict[str, float]
    open_symbols: List[str]
    consecutive_losses: int = 0
    symbol_returns_map: Optional[Dict[str, List[float]]] = None


@dataclass
class RiskEvaluation:
    approved: bool
    rejection_reasons: List[str]
    recommended_quantity: int
    recommended_capital: float
    position_pct: float
    volatility_multiplier: float
    atr_stop_distance: float
    risk_reward_ratio: float
    correlated_symbols: List[str] = field(default_factory=list)
    regime_safety_blocked: bool = False


def _pearson_corr(a: List[float], b: List[float]) -> Optional[float]:
    n = min(len(a), len(b))
    if n < 10:
        return None
    xa = a[-n:]
    xb = b[-n:]
    ma = sum(xa) / n
    mb = sum(xb) / n
    num = sum((u - ma) * (v - mb) for u, v in zip(xa, xb))
    da = math.sqrt(sum((u - ma) ** 2 for u in xa))
    db = math.sqrt(sum((v - mb) ** 2 for v in xb))
    if da <= 1e-12 or db <= 1e-12:
        return None
    return max(-1.0, min(1.0, num / (da * db)))


class RiskEngine:
    def __init__(self, policy: RiskPolicy | None = None) -> None:
        self.policy = policy or RiskPolicy()

    def calculate_atr_stop(
        self,
        entry_price: float,
        atr_14: float,
        side: str = "BUY",
        forecast_vol_pct: float | None = None,
    ) -> float:
        # Blend realized ATR with GARCH/EWMA volatility forecast scaling when available
        vol_scale = 1.0
        if forecast_vol_pct is not None and forecast_vol_pct > 0:
            vol_scale = max(0.8, min(1.35, forecast_vol_pct / 22.0))
        stop_dist = max(atr_14 * self.policy.atr_stop_multiplier * vol_scale, entry_price * 0.01)
        if side.upper() in ("BUY", "LONG", "UP"):
            return round(max(0.05, entry_price - stop_dist), 2)
        return round(entry_price + stop_dist, 2)

    def calculate_position_size(
        self,
        total_equity: float,
        entry_price: float,
        stop_loss: float,
        annual_volatility_pct: float = 22.0,
    ) -> tuple[int, float, float]:
        """Volatility-adjusted fixed-fractional position sizing."""
        if total_equity <= 0 or entry_price <= 0:
            return 0, 0.0, 0.0

        risk_per_share = abs(entry_price - stop_loss)
        if risk_per_share <= 1e-6:
            return 0, 0.0, 0.0

        # Volatility scaling: reduce exposure smoothly when annualized vol > 25%
        vol_mult = 1.0
        if annual_volatility_pct > 25.0:
            vol_mult = max(0.35, min(1.0, 25.0 / annual_volatility_pct))

        max_risk_inr = total_equity * (self.policy.max_risk_per_trade_pct / 100.0) * vol_mult
        qty_by_risk = int(max_risk_inr // risk_per_share)

        max_pos_inr = total_equity * (self.policy.max_position_pct / 100.0) * vol_mult
        qty_by_cap = int(max_pos_inr // entry_price)

        qty = max(0, min(qty_by_risk, qty_by_cap))
        return qty, round(qty * entry_price, 2), round(vol_mult, 4)

    def evaluate_trade_or_signal(
        self,
        portfolio: PortfolioState,
        symbol: str,
        sector: str,
        side: str,
        entry_price: float,
        stop_loss: float,
        target_1: float,
        atr_14: float,
        annual_volatility_pct: float,
        data_freshness: str,
        requested_quantity: Optional[int] = None,
        market_regime: Optional[str] = None,
        index_membership: Optional[str] = None,
        candidate_returns: Optional[List[float]] = None,
        forecast_volatility_pct: Optional[float] = None,
    ) -> RiskEvaluation:
        reasons: List[str] = []
        correlated_symbols: List[str] = []
        regime_safety_blocked = False
        side_u = side.upper()

        if self.policy.circuit_breaker_active:
            reasons.append("Risk circuit breaker is ACTIVE; all new risk entries are halted.")

        if data_freshness in ("STALE", "UNAVAILABLE") and not self.policy.allow_stale_data_signals:
            reasons.append(f"Market data is {data_freshness}; risk engine blocks signal/order execution.")

        # Phase 9 Regime & Mid-cap Safety Preservation (BUY entries / active signals)
        if side_u == "BUY":
            if self.policy.disable_low_vol_signals and market_regime and "LOW_VOL" in market_regime.upper():
                regime_safety_blocked = True
                reasons.append("Phase 9 safety gate: active BUY disabled in LOW_VOLATILITY regime until validated.")
            if self.policy.disable_midcap_signals and index_membership and "MIDCAP" in index_membership.upper():
                regime_safety_blocked = True
                reasons.append(f"Phase 9 safety gate: active BUY disabled for MIDCAP cohort ({index_membership}).")

        # Drawdown & Capital Preservation Check
        dd_pct = 0.0
        if portfolio.peak_equity > 0:
            dd_pct = ((portfolio.peak_equity - portfolio.total_equity) / portfolio.peak_equity) * 100.0
            if dd_pct >= self.policy.max_drawdown_pct:
                reasons.append(
                    f"Portfolio drawdown {dd_pct:.2f}% breaches max allowed {self.policy.max_drawdown_pct:.2f}%."
                )

        # Daily loss check
        if portfolio.total_equity > 0 and portfolio.daily_pnl < 0:
            daily_loss_pct = (abs(portfolio.daily_pnl) / portfolio.total_equity) * 100.0
            if daily_loss_pct >= self.policy.max_daily_loss_pct:
                reasons.append(
                    f"Daily loss {daily_loss_pct:.2f}% breaches max daily loss {self.policy.max_daily_loss_pct:.2f}%."
                )

        # Consecutive loss protection
        if side_u == "BUY" and portfolio.consecutive_losses >= self.policy.max_consecutive_losses:
            reasons.append(
                f"Consecutive loss guard triggered ({portfolio.consecutive_losses} >= {self.policy.max_consecutive_losses} losses); BUY entries paused."
            )

        # Risk/reward check
        risk_dist = abs(entry_price - stop_loss)
        reward_dist = abs(target_1 - entry_price)
        rr = round(reward_dist / risk_dist, 2) if risk_dist > 1e-6 else 0.0
        if rr < self.policy.min_risk_reward:
            reasons.append(
                f"Risk/Reward ratio {rr:.2f} is below minimum required {self.policy.min_risk_reward:.2f}."
            )

        eff_vol = max(annual_volatility_pct, forecast_volatility_pct or 0.0)
        rec_qty, rec_cap, vol_mult = self.calculate_position_size(
            portfolio.total_equity,
            entry_price,
            stop_loss,
            eff_vol,
        )

        # Capital preservation: cut recommended size by 50% when drawdown > 75% of limit
        if dd_pct > 0 and dd_pct >= (0.75 * self.policy.max_drawdown_pct):
            rec_qty = max(0, rec_qty // 2)
            rec_cap = round(rec_qty * entry_price, 2)

        # Correlation-aware exposure control
        if side_u == "BUY" and candidate_returns and portfolio.symbol_returns_map:
            for held_sym, held_rets in portfolio.symbol_returns_map.items():
                if held_sym == symbol or held_sym not in portfolio.open_symbols:
                    continue
                corr = _pearson_corr(candidate_returns[-30:], held_rets[-30:])
                if corr is not None and corr >= 0.80:
                    correlated_symbols.append(f"{held_sym}({corr:.2f})")
            if len(correlated_symbols) >= self.policy.max_correlated_positions:
                reasons.append(
                    f"Correlation guard: {len(correlated_symbols)} held positions have >=0.80 correlation "
                    f"({', '.join(correlated_symbols)}; limit {self.policy.max_correlated_positions})."
                )

        check_qty = requested_quantity if requested_quantity is not None else rec_qty
        order_value = check_qty * entry_price

        if side_u == "BUY":
            if order_value > portfolio.cash_balance:
                reasons.append(
                    f"Order value INR {order_value:,.2f} exceeds available cash INR {portfolio.cash_balance:,.2f}."
                )

            if portfolio.total_equity > 0:
                new_total_exp_pct = ((portfolio.current_exposure + order_value) / portfolio.total_equity) * 100.0
                if new_total_exp_pct > self.policy.max_total_exposure_pct:
                    reasons.append(
                        f"Total exposure {new_total_exp_pct:.1f}% exceeds cap {self.policy.max_total_exposure_pct:.1f}%."
                    )

                new_pos_pct = (order_value / portfolio.total_equity) * 100.0
                if new_pos_pct > self.policy.max_position_pct:
                    reasons.append(
                        f"Position size {new_pos_pct:.1f}% exceeds max single-position {self.policy.max_position_pct:.1f}%."
                    )

                sector_exp = portfolio.sector_exposures.get(sector, 0.0) + order_value
                sector_pct = (sector_exp / portfolio.total_equity) * 100.0
                if sector_pct > self.policy.max_sector_concentration_pct:
                    reasons.append(
                        f"Sector '{sector}' concentration {sector_pct:.1f}% exceeds cap {self.policy.max_sector_concentration_pct:.1f}%."
                    )

        pos_pct = round((order_value / portfolio.total_equity) * 100.0, 2) if portfolio.total_equity > 0 else 0.0
        return RiskEvaluation(
            approved=len(reasons) == 0,
            rejection_reasons=reasons,
            recommended_quantity=rec_qty,
            recommended_capital=rec_cap,
            position_pct=pos_pct,
            volatility_multiplier=vol_mult,
            atr_stop_distance=round(atr_14 * self.policy.atr_stop_multiplier, 2),
            risk_reward_ratio=rr,
            correlated_symbols=correlated_symbols,
            regime_safety_blocked=regime_safety_blocked,
        )

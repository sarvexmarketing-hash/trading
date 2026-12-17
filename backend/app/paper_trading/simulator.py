"""Configurable Institutional Execution Simulator for NSE/BSE Paper Trading."""

from dataclasses import asdict, dataclass
from datetime import datetime
import math
from typing import Literal, Optional

from app.core.config import get_settings
from app.market_data.base import MarketStatus
from app.market_data.calendar import UTC, get_market_status


def _cfg():
    return get_settings()


@dataclass
class ExecutionAssumptions:
    """Explicit, configurable market-microstructure assumptions."""

    spread_bps: float = 3.0
    base_slippage_bps: float = 4.0
    impact_coeff_bps: float = 12.0
    max_participation_rate: float = 0.05
    enforce_market_session: bool = True
    fail_on_zero_volume: bool = True
    brokerage_pct: float = 0.0003
    brokerage_cap_inr: float = 20.0
    stt_pct: float = 0.001
    exchange_txn_pct: float = 0.0000325
    sebi_fee_pct: float = 0.000001
    stamp_duty_buy_pct: float = 0.00015
    gst_pct: float = 0.18

    @classmethod
    def from_settings(cls) -> "ExecutionAssumptions":
        s = _cfg()
        return cls(
            spread_bps=s.SIM_SPREAD_BPS,
            base_slippage_bps=s.SIM_BASE_SLIPPAGE_BPS,
            impact_coeff_bps=s.SIM_IMPACT_COEFF_BPS,
            max_participation_rate=s.SIM_MAX_PARTICIPATION_RATE,
            enforce_market_session=s.SIM_ENFORCE_MARKET_SESSION,
        )

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SimulationResult:
    outcome: Literal["FILLED", "PARTIAL", "OPEN", "FAILED", "REJECTED"]
    fill_quantity: int
    remaining_quantity: int
    reference_price: float
    fill_price: float
    spread_bps: float
    impact_bps: float
    slippage_bps: float
    brokerage_inr: float
    statutory_charges_inr: float
    total_charges_inr: float
    session_status: str
    is_partial: bool
    reason: Optional[str] = None


class ExecutionSimulator:
    """Simulates realistic NSE/BSE execution with session checks, liquidity limits, impact, and Indian charges."""

    def __init__(self, assumptions: ExecutionAssumptions | None = None) -> None:
        self.assumptions = assumptions or ExecutionAssumptions.from_settings()

    def compute_indian_charges(self, trade_value: float, side: str) -> tuple[float, float, float]:
        """Return (brokerage_inr, statutory_charges_inr, total_charges_inr)."""
        if trade_value <= 0:
            return 0.0, 0.0, 0.0
        a = self.assumptions
        brokerage = min(a.brokerage_cap_inr, trade_value * a.brokerage_pct)
        exch = trade_value * a.exchange_txn_pct
        sebi = trade_value * a.sebi_fee_pct
        stt = trade_value * a.stt_pct
        stamp = trade_value * a.stamp_duty_buy_pct if side.upper() == "BUY" else 0.0
        gst = (brokerage + exch + sebi) * a.gst_pct
        statutory = exch + sebi + stt + stamp + gst
        total = brokerage + statutory
        return round(brokerage, 2), round(statutory, 2), round(total, 2)

    def simulate_execution(
        self,
        side: str,
        order_type: str,
        remaining_quantity: int,
        reference_price: Optional[float],
        data_freshness: str,
        exchange: str = "NSE",
        limit_price: Optional[float] = None,
        trigger_price: Optional[float] = None,
        bar_high: Optional[float] = None,
        bar_low: Optional[float] = None,
        available_volume: Optional[int] = None,
        sim_time: Optional[datetime] = None,
        enforce_session: Optional[bool] = None,
    ) -> SimulationResult:
        """Evaluate whether and how an order fills under current market data and session conditions."""
        order_type_u = order_type.upper()
        side_u = side.upper()
        check_time = sim_time or datetime.now(UTC)
        mkt_status = get_market_status(check_time, exchange=exchange)

        # 1. Valid market data check
        if reference_price is None or reference_price <= 0:
            return SimulationResult(
                outcome="FAILED",
                fill_quantity=0,
                remaining_quantity=remaining_quantity,
                reference_price=0.0,
                fill_price=0.0,
                spread_bps=0.0,
                impact_bps=0.0,
                slippage_bps=0.0,
                brokerage_inr=0.0,
                statutory_charges_inr=0.0,
                total_charges_inr=0.0,
                session_status=mkt_status.value,
                is_partial=False,
                reason="Market price unavailable; simulated execution failed.",
            )

        if data_freshness in ("STALE", "UNAVAILABLE"):
            return SimulationResult(
                outcome="REJECTED",
                fill_quantity=0,
                remaining_quantity=remaining_quantity,
                reference_price=float(reference_price),
                fill_price=0.0,
                spread_bps=0.0,
                impact_bps=0.0,
                slippage_bps=0.0,
                brokerage_inr=0.0,
                statutory_charges_inr=0.0,
                total_charges_inr=0.0,
                session_status=mkt_status.value,
                is_partial=False,
                reason=f"Execution blocked: market data freshness is {data_freshness}.",
            )

        # 2. Exchange session & holiday validation
        session_strict = self.assumptions.enforce_market_session if enforce_session is None else enforce_session
        if session_strict:
            if mkt_status == MarketStatus.HOLIDAY:
                return SimulationResult(
                    outcome="REJECTED",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=float(reference_price),
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason=f"Exchange holiday on {check_time.date().isoformat()}: NSE/BSE closed.",
                )
            if mkt_status != MarketStatus.OPEN:
                return SimulationResult(
                    outcome="OPEN",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=float(reference_price),
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason=f"Order queued as OPEN: market session is {mkt_status.value}.",
                )

        # 3. Order type trigger rules (LIMIT, STOP_LOSS, TARGET)
        ref = float(reference_price)
        eff_high = float(bar_high) if bar_high is not None else ref
        eff_low = float(bar_low) if bar_low is not None else ref

        if order_type_u == "LIMIT":
            if limit_price is None or limit_price <= 0:
                return SimulationResult(
                    outcome="REJECTED",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason="LIMIT order requires positive limit_price.",
                )
            if side_u == "BUY" and eff_low > limit_price:
                return SimulationResult(
                    outcome="OPEN",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason=f"LIMIT BUY waiting: low INR {eff_low:.2f} > limit INR {limit_price:.2f}.",
                )
            if side_u == "SELL" and eff_high < limit_price:
                return SimulationResult(
                    outcome="OPEN",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason=f"LIMIT SELL waiting: high INR {eff_high:.2f} < limit INR {limit_price:.2f}.",
                )

        elif order_type_u == "STOP_LOSS":
            trig = trigger_price or limit_price
            if trig is None or trig <= 0:
                return SimulationResult(
                    outcome="REJECTED",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason="STOP_LOSS order requires positive trigger_price.",
                )
            triggered = (eff_low <= trig) if side_u == "SELL" else (eff_high >= trig)
            if not triggered:
                return SimulationResult(
                    outcome="OPEN",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason=f"STOP_LOSS {side_u} resting at trigger INR {trig:.2f}.",
                )
            ref = min(ref, trig) if side_u == "SELL" else max(ref, trig)

        elif order_type_u == "TARGET":
            trig = trigger_price or limit_price
            if trig is None or trig <= 0:
                return SimulationResult(
                    outcome="REJECTED",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason="TARGET order requires positive trigger_price.",
                )
            triggered = (eff_high >= trig) if side_u == "SELL" else (eff_low <= trig)
            if not triggered:
                return SimulationResult(
                    outcome="OPEN",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason=f"TARGET {side_u} resting at trigger INR {trig:.2f}.",
                )
            ref = max(ref, trig) if side_u == "SELL" else min(ref, trig)

        # 4. Liquidity & Partial-Fill check
        if available_volume is not None:
            if available_volume <= 0 and self.assumptions.fail_on_zero_volume:
                return SimulationResult(
                    outcome="FAILED",
                    fill_quantity=0,
                    remaining_quantity=remaining_quantity,
                    reference_price=ref,
                    fill_price=0.0,
                    spread_bps=0.0,
                    impact_bps=0.0,
                    slippage_bps=0.0,
                    brokerage_inr=0.0,
                    statutory_charges_inr=0.0,
                    total_charges_inr=0.0,
                    session_status=mkt_status.value,
                    is_partial=False,
                    reason="Zero market volume: simulated execution failed due to missing liquidity.",
                )
            max_fillable = max(1, int(math.floor(available_volume * self.assumptions.max_participation_rate)))
            fill_qty = min(remaining_quantity, max_fillable)
        else:
            fill_qty = remaining_quantity

        new_remaining = max(0, remaining_quantity - fill_qty)
        is_partial = new_remaining > 0
        outcome: Literal["FILLED", "PARTIAL"] = "PARTIAL" if is_partial else "FILLED"

        # 5. Spread + Square-root market impact + slippage
        vol_denom = max(1, available_volume or (fill_qty * 40))
        participation = min(1.0, fill_qty / vol_denom)
        half_spread = self.assumptions.spread_bps / 2.0
        impact_bps = round(self.assumptions.impact_coeff_bps * math.sqrt(participation), 2)
        total_slippage_bps = round(self.assumptions.base_slippage_bps + half_spread + impact_bps, 2)

        slip_frac = total_slippage_bps / 10000.0
        if side_u == "BUY":
            fill_price = ref * (1.0 + slip_frac)
            if order_type_u == "LIMIT" and limit_price is not None:
                fill_price = min(fill_price, float(limit_price))
        else:
            fill_price = max(0.05, ref * (1.0 - slip_frac))
            if order_type_u == "LIMIT" and limit_price is not None:
                fill_price = max(fill_price, float(limit_price))
        fill_price = round(fill_price, 2)

        # 6. Indian brokerage & statutory charges
        trade_value = fill_price * fill_qty
        brokerage_inr, statutory_inr, total_charges_inr = self.compute_indian_charges(trade_value, side_u)

        return SimulationResult(
            outcome=outcome,
            fill_quantity=fill_qty,
            remaining_quantity=new_remaining,
            reference_price=round(ref, 2),
            fill_price=fill_price,
            spread_bps=round(self.assumptions.spread_bps, 2),
            impact_bps=impact_bps,
            slippage_bps=total_slippage_bps,
            brokerage_inr=brokerage_inr,
            statutory_charges_inr=statutory_inr,
            total_charges_inr=total_charges_inr,
            session_status=mkt_status.value,
            is_partial=is_partial,
            reason=(
                f"Partial fill ({fill_qty}/{remaining_quantity}) capped by {self.assumptions.max_participation_rate*100:.1f}% ADV liquidity limit."
                if is_partial
                else None
            ),
        )

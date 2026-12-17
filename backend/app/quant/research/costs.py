"""Phase 3: Configurable Indian Transaction Cost Optimization & Attribution Engine."""

from dataclasses import asdict, dataclass
import math
from typing import Dict, List, Literal


@dataclass(frozen=True)
class IndianSegmentCostConfig:
    segment: Literal["DELIVERY", "INTRADAY"] = "DELIVERY"
    brokerage_pct: float = 0.0003          # 0.03% (intraday capped ₹20; delivery zero/0.03% modeled conservatively)
    brokerage_cap_inr: float = 20.0
    stt_buy_pct: float = 0.001             # Delivery: 0.1% on buy & sell; Intraday: 0% on buy
    stt_sell_pct: float = 0.001            # Delivery: 0.1% on sell; Intraday: 0.025% on sell
    exchange_txn_pct: float = 0.0000325    # NSE cash segment 0.00325%
    sebi_fee_pct: float = 0.000001         # 0.0001%
    stamp_duty_buy_pct: float = 0.00015    # Delivery: 0.015%; Intraday: 0.003%
    gst_pct: float = 0.18                  # 18% on brokerage + exchange + sebi
    dp_charge_per_sell_inr: float = 15.93  # CDSL/NSDL DP charge per delivery sell script (~₹13.5 + 18% GST)

    @classmethod
    def delivery_standard(cls) -> "IndianSegmentCostConfig":
        return cls(
            segment="DELIVERY",
            brokerage_pct=0.0003,
            brokerage_cap_inr=20.0,
            stt_buy_pct=0.001,
            stt_sell_pct=0.001,
            exchange_txn_pct=0.0000325,
            sebi_fee_pct=0.000001,
            stamp_duty_buy_pct=0.00015,
            gst_pct=0.18,
            dp_charge_per_sell_inr=15.93,
        )

    @classmethod
    def delivery_zero_brokerage(cls) -> "IndianSegmentCostConfig":
        """Indian discount broker delivery schedule (₹0 brokerage, full statutory + DP charges)."""
        return cls(
            segment="DELIVERY",
            brokerage_pct=0.0,
            brokerage_cap_inr=0.0,
            stt_buy_pct=0.001,
            stt_sell_pct=0.001,
            exchange_txn_pct=0.0000325,
            sebi_fee_pct=0.000001,
            stamp_duty_buy_pct=0.00015,
            gst_pct=0.18,
            dp_charge_per_sell_inr=15.93,
        )

    @classmethod
    def intraday_mis(cls) -> "IndianSegmentCostConfig":
        return cls(
            segment="INTRADAY",
            brokerage_pct=0.0003,
            brokerage_cap_inr=20.0,
            stt_buy_pct=0.0,
            stt_sell_pct=0.00025,
            exchange_txn_pct=0.0000325,
            sebi_fee_pct=0.000001,
            stamp_duty_buy_pct=0.00003,
            gst_pct=0.18,
            dp_charge_per_sell_inr=0.0,
        )


LIQUIDITY_SPREAD_IMPACT_MAP: Dict[str, Dict[str, float]] = {
    "NIFTY 50": {"spread_bps": 2.5, "base_slippage_bps": 3.0, "impact_coeff_bps": 10.0},
    "NIFTY NEXT 50": {"spread_bps": 4.0, "base_slippage_bps": 4.0, "impact_coeff_bps": 14.0},
    "NIFTY MIDCAP": {"spread_bps": 6.5, "base_slippage_bps": 5.0, "impact_coeff_bps": 20.0},
    "SMALLCAP LIQUID": {"spread_bps": 10.0, "base_slippage_bps": 6.5, "impact_coeff_bps": 28.0},
}


def resolve_cap_tier(index_membership: str | None) -> str:
    m = (index_membership or "").upper()
    if "SMALLCAP" in m:
        return "SMALLCAP LIQUID"
    if "MIDCAP" in m:
        return "NIFTY MIDCAP"
    if "NEXT 50" in m:
        return "NIFTY NEXT 50"
    return "NIFTY 50"


def compute_leg_cost_breakdown(
    trade_value_inr: float,
    side: Literal["BUY", "SELL"],
    cfg: IndianSegmentCostConfig,
    cap_tier: str = "NIFTY 50",
    participation_rate: float = 0.005,
    include_dp_charge: bool = True,
) -> Dict[str, float]:
    """Exact itemized INR & bps cost attribution for one trade leg."""
    if trade_value_inr <= 0:
        return {
            "brokerage_inr": 0.0,
            "stt_inr": 0.0,
            "exchange_txn_inr": 0.0,
            "sebi_inr": 0.0,
            "stamp_duty_inr": 0.0,
            "gst_inr": 0.0,
            "dp_charge_inr": 0.0,
            "statutory_inr": 0.0,
            "slippage_inr": 0.0,
            "total_friction_inr": 0.0,
            "total_friction_bps": 0.0,
        }

    liq = LIQUIDITY_SPREAD_IMPACT_MAP.get(cap_tier, LIQUIDITY_SPREAD_IMPACT_MAP["NIFTY 50"])
    brokerage = min(cfg.brokerage_cap_inr, trade_value_inr * cfg.brokerage_pct) if cfg.brokerage_cap_inr > 0 else 0.0
    stt = trade_value_inr * (cfg.stt_buy_pct if side == "BUY" else cfg.stt_sell_pct)
    exch = trade_value_inr * cfg.exchange_txn_pct
    sebi = trade_value_inr * cfg.sebi_fee_pct
    stamp = trade_value_inr * cfg.stamp_duty_buy_pct if side == "BUY" else 0.0
    gst = (brokerage + exch + sebi) * cfg.gst_pct
    dp = cfg.dp_charge_per_sell_inr if (side == "SELL" and include_dp_charge and cfg.segment == "DELIVERY") else 0.0

    half_spread = liq["spread_bps"] / 2.0
    impact = liq["impact_coeff_bps"] * math.sqrt(max(0.0001, min(1.0, participation_rate)))
    slip_bps = liq["base_slippage_bps"] + half_spread + impact
    slip_inr = trade_value_inr * (slip_bps / 10000.0)

    statutory = stt + exch + sebi + stamp + gst + dp
    total_friction = brokerage + statutory + slip_inr
    return {
        "brokerage_inr": round(brokerage, 2),
        "stt_inr": round(stt, 2),
        "exchange_txn_inr": round(exch, 2),
        "sebi_inr": round(sebi, 2),
        "stamp_duty_inr": round(stamp, 2),
        "gst_inr": round(gst, 2),
        "dp_charge_inr": round(dp, 2),
        "statutory_inr": round(statutory, 2),
        "slippage_inr": round(slip_inr, 2),
        "slippage_bps": round(slip_bps, 2),
        "total_friction_inr": round(total_friction, 2),
        "total_friction_bps": round((total_friction / trade_value_inr) * 10000.0, 2),
    }


def compute_cost_attribution_matrix(
    notional_inr: float = 150_000.0,
    participation_rate: float = 0.005,
) -> Dict[str, object]:
    """Compute breakeven minimum gross edge across segments, liquidity tiers, and holding horizons."""
    configs = [
        ("DELIVERY_STD", IndianSegmentCostConfig.delivery_standard()),
        ("DELIVERY_ZERO_BROK", IndianSegmentCostConfig.delivery_zero_brokerage()),
        ("INTRADAY_MIS", IndianSegmentCostConfig.intraday_mis()),
    ]
    rows: List[dict] = []
    for seg_label, cfg in configs:
        for tier in LIQUIDITY_SPREAD_IMPACT_MAP:
            buy_leg = compute_leg_cost_breakdown(notional_inr, "BUY", cfg, tier, participation_rate)
            sell_leg = compute_leg_cost_breakdown(notional_inr, "SELL", cfg, tier, participation_rate)
            rt_inr = round(buy_leg["total_friction_inr"] + sell_leg["total_friction_inr"], 2)
            rt_bps = round((rt_inr / notional_inr) * 10000.0, 2)
            rt_pct = round((rt_inr / notional_inr) * 100.0, 4)

            horizon_breakeven = {}
            for hd in (1, 2, 3, 5, 10, 15, 20):
                # Required daily edge bps & annualized drag (252 trading days / holding_days)
                annual_turns = 252.0 / hd
                horizon_breakeven[f"{hd}d"] = {
                    "min_edge_per_trade_pct": rt_pct,
                    "required_daily_edge_bps": round(rt_bps / hd, 2),
                    "annual_cost_drag_100pct_alloc_pct": round(rt_pct * annual_turns, 1),
                }

            rows.append(
                {
                    "segment": seg_label,
                    "cap_tier": tier,
                    "notional_inr": notional_inr,
                    "buy_cost_inr": buy_leg["total_friction_inr"],
                    "sell_cost_inr": sell_leg["total_friction_inr"],
                    "round_trip_cost_inr": rt_inr,
                    "round_trip_bps": rt_bps,
                    "round_trip_pct": rt_pct,
                    "statutory_plus_brok_bps": round(
                        ((buy_leg["brokerage_inr"] + buy_leg["statutory_inr"] + sell_leg["brokerage_inr"] + sell_leg["statutory_inr"]) / notional_inr) * 10000.0,
                        2,
                    ),
                    "slippage_rt_bps": round(buy_leg["slippage_bps"] + sell_leg["slippage_bps"], 2),
                    "holding_breakeven": horizon_breakeven,
                }
            )

    return {
        "notional_inr": notional_inr,
        "participation_rate": participation_rate,
        "segments_documented": {
            "DELIVERY_STD": asdict(IndianSegmentCostConfig.delivery_standard()),
            "DELIVERY_ZERO_BROK": asdict(IndianSegmentCostConfig.delivery_zero_brokerage()),
            "INTRADAY_MIS": asdict(IndianSegmentCostConfig.intraday_mis()),
        },
        "matrix": rows,
    }

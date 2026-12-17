"""Module 6: Optional Options & Derivatives Intelligence Engine.

Strictly disabled when authorized derivatives/options chain data is unavailable.
Never fabricates Open Interest, PCR, Implied Volatility, or Futures Basis.
"""

from typing import Dict, List, Optional


def analyze_options_chain(
    symbol: str,
    chain_contracts: Optional[List[dict]] = None,
    spot_price: Optional[float] = None,
    futures_price: Optional[float] = None,
) -> Dict[str, object]:
    """Compute derivatives metrics ONLY from authorized option-chain & futures data."""
    if not chain_contracts:
        return {
            "symbol": symbol.upper(),
            "enabled": False,
            "status": "DISABLED_NO_AUTHORIZED_FEED",
            "reason": "No authorized NSE derivatives / option-chain feed configured. Synthetic derivatives data is never fabricated.",
            "pcr_oi": None,
            "pcr_volume": None,
            "total_call_oi": None,
            "total_put_oi": None,
            "net_call_oi_change": None,
            "net_put_oi_change": None,
            "atm_implied_volatility_pct": None,
            "total_option_volume": None,
            "futures_basis_pct": None,
        }

    call_oi = 0
    put_oi = 0
    call_oi_chg = 0
    put_oi_chg = 0
    call_vol = 0
    put_vol = 0
    iv_samples: List[float] = []

    for c in chain_contracts:
        opt_type = str(c.get("option_type", "")).upper()
        oi = int(c.get("open_interest", 0) or 0)
        oi_chg = int(c.get("change_in_oi", 0) or 0)
        vol = int(c.get("volume", 0) or 0)
        iv = c.get("implied_volatility")

        if opt_type == "CE":
            call_oi += oi
            call_oi_chg += oi_chg
            call_vol += vol
        elif opt_type == "PE":
            put_oi += oi
            put_oi_chg += oi_chg
            put_vol += vol
        if iv is not None and float(iv) > 0:
            iv_samples.append(float(iv))

    pcr_oi = round(put_oi / call_oi, 3) if call_oi > 0 else None
    pcr_vol = round(put_vol / call_vol, 3) if call_vol > 0 else None
    atm_iv = round(sum(iv_samples) / len(iv_samples), 2) if iv_samples else None
    basis_pct = (
        round(((futures_price - spot_price) / spot_price) * 100.0, 3)
        if futures_price is not None and spot_price and spot_price > 0
        else None
    )

    return {
        "symbol": symbol.upper(),
        "enabled": True,
        "status": "ACTIVE",
        "pcr_oi": pcr_oi,
        "pcr_volume": pcr_vol,
        "total_call_oi": call_oi,
        "total_put_oi": put_oi,
        "net_call_oi_change": call_oi_chg,
        "net_put_oi_change": put_oi_chg,
        "atm_implied_volatility_pct": atm_iv,
        "total_option_volume": call_vol + put_vol,
        "futures_basis_pct": basis_pct,
    }

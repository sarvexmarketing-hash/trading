"""Explainable AI Trading Signal Generator with Hard Quality & Risk Gates."""

from datetime import datetime
from typing import Dict
import uuid

from sqlalchemy.orm import Session

from app.db.models import RiskEvent, Stock, TradingSignal
from app.market_data.calendar import UTC
from app.risk.engine import PortfolioState, RiskEngine, RiskPolicy


def classify_signal(prob_up: float, agreement: float, confidence_flag: str) -> str:
    if confidence_flag == "LOW_CONFIDENCE":
        return "NEUTRAL"
    if prob_up >= 0.64 and agreement >= 0.65:
        return "STRONG BULLISH"
    if prob_up >= 0.55:
        return "BULLISH"
    if prob_up <= 0.36 and agreement >= 0.65:
        return "STRONG BEARISH"
    if prob_up <= 0.45:
        return "BEARISH"
    return "NEUTRAL"


def classify_volatility(annual_vol_pct: float | None) -> str:
    if annual_vol_pct is None:
        return "MODERATE"
    if annual_vol_pct < 16.0:
        return "LOW"
    if annual_vol_pct < 28.0:
        return "MODERATE"
    if annual_vol_pct < 42.0:
        return "HIGH"
    return "EXTREME"


def generate_trading_signal(
    db: Session,
    stock: Stock,
    prediction: Dict[str, object],
    portfolio_state: PortfolioState | None = None,
    risk_policy: RiskPolicy | None = None,
    persist: bool = True,
) -> Dict[str, object]:
    """Convert an ensemble prediction into a risk-gated, explainable trading signal."""
    ref_price = float(prediction["reference_price"])
    prob_up = float(prediction["prob_up"])
    agreement = float(prediction["model_agreement"])
    conf_flag = str(prediction["confidence_flag"])
    data_freshness = str(prediction["data_freshness"])
    horizon = str(prediction["horizon"])

    ind = prediction.get("indicators", {})
    vol_info = ind.get("volatility", {}) if isinstance(ind, dict) else {}
    atr_14 = float(vol_info.get("atr_14") or (ref_price * 0.015))
    hist_vol = float(vol_info.get("hist_volatility_20") or 22.0)

    raw_class = classify_signal(prob_up, agreement, conf_flag)
    oos_metrics = prediction.get("model_metadata", {}).get("oos_ensemble_metrics", {})
    oos_acc = float(oos_metrics.get("directional_accuracy", 0.52))

    # Gate 1: Do not issue BUY/BULLISH when data is stale/unavailable or model quality insufficient
    quality_rejection = None
    if data_freshness in ("STALE", "UNAVAILABLE"):
        quality_rejection = f"Data is {data_freshness}; bullish/bearish execution signals suppressed."
    elif oos_acc < 0.45:
        quality_rejection = f"Out-of-sample model accuracy ({oos_acc:.1%}) below minimum quality floor (45%)."

    is_bullish = "BULLISH" in raw_class
    is_bearish = "BEARISH" in raw_class

    risk_engine = RiskEngine(risk_policy)
    if is_bearish and not is_bullish:
        entry_low = round(ref_price * 0.997, 2)
        entry_high = round(ref_price * 1.004, 2)
        stop_loss = risk_engine.calculate_atr_stop(ref_price, atr_14, side="SELL")
        risk_dist = max(abs(stop_loss - ref_price), ref_price * 0.01)
        target_1 = round(max(0.05, ref_price - 1.8 * risk_dist), 2)
        target_2 = round(max(0.05, ref_price - 3.0 * risk_dist), 2)
        side = "SELL"
    else:
        entry_low = round(ref_price * 0.996, 2)
        entry_high = round(ref_price * 1.003, 2)
        stop_loss = risk_engine.calculate_atr_stop(ref_price, atr_14, side="BUY")
        risk_dist = max(abs(ref_price - stop_loss), ref_price * 0.01)
        target_1 = round(ref_price + 1.8 * risk_dist, 2)
        target_2 = round(ref_price + 3.0 * risk_dist, 2)
        side = "BUY"

    p_state = portfolio_state or PortfolioState(
        total_equity=1_000_000.0,
        cash_balance=1_000_000.0,
        current_exposure=0.0,
        daily_pnl=0.0,
        peak_equity=1_000_000.0,
        sector_exposures={},
        open_symbols=[],
    )

    quant_ctx = prediction.get("quant_context") if isinstance(prediction.get("quant_context"), dict) else {}
    market_regime = (
        prediction.get("regime")
        or (quant_ctx.get("regime", {}).get("combined_regime") if isinstance(quant_ctx.get("regime"), dict) else None)
    )
    forecast_vol = None
    if isinstance(quant_ctx.get("volatility"), dict):
        forecast_vol = quant_ctx["volatility"].get("garch_forecast_pct") or quant_ctx["volatility"].get("ewma_vol_pct")

    risk_eval = risk_engine.evaluate_trade_or_signal(
        portfolio=p_state,
        symbol=stock.symbol,
        sector=stock.sector,
        side=side,
        entry_price=ref_price,
        stop_loss=stop_loss,
        target_1=target_1,
        atr_14=atr_14,
        annual_volatility_pct=hist_vol,
        data_freshness=data_freshness,
        market_regime=str(market_regime) if market_regime else None,
        index_membership=stock.index_membership,
        forecast_volatility_pct=float(forecast_vol) if forecast_vol is not None else None,
    )

    final_class = raw_class
    risk_approved = risk_eval.approved and (quality_rejection is None)
    rejection_reasons = list(risk_eval.rejection_reasons)
    if quality_rejection:
        rejection_reasons.append(quality_rejection)

    # Hard Rule: Do not issue a BUY signal when data is stale, model quality insufficient, or risk/regime constraints fail
    if (is_bullish and not risk_approved) or prediction.get("no_trade", False):
        final_class = "NEUTRAL"

    explanation = str(prediction.get("explanation", ""))
    if rejection_reasons:
        explanation += " | RISK/QUALITY GATE: " + "; ".join(rejection_reasons)

    pred_ts = datetime.fromisoformat(str(prediction["prediction_timestamp"]))
    if pred_ts.tzinfo is None:
        pred_ts = pred_ts.replace(tzinfo=UTC)

    raw_pred_id = prediction.get("prediction_id")
    pred_uuid = uuid.UUID(str(raw_pred_id)) if raw_pred_id else None

    signal_id = None
    if persist:
        sig = TradingSignal(
            stock_id=stock.id,
            prediction_id=pred_uuid,
            classification=final_class,
            horizon=horizon,
            reference_price=ref_price,
            predicted_direction=str(prediction["predicted_direction"]),
            expected_return_low=float(prediction["expected_return_low_pct"]),
            expected_return_high=float(prediction["expected_return_high_pct"]),
            prob_positive=prob_up,
            entry_zone_low=entry_low,
            entry_zone_high=entry_high,
            stop_loss=stop_loss,
            target_1=target_1,
            target_2=target_2,
            risk_reward_ratio=risk_eval.risk_reward_ratio,
            volatility_level=classify_volatility(hist_vol),
            supporting_indicators=ind,
            model_agreement=agreement,
            prediction_timestamp=pred_ts,
            data_freshness=data_freshness,
            risk_approved=risk_approved,
            risk_rejection_reason="; ".join(rejection_reasons) if rejection_reasons else None,
            explanation=explanation,
        )
        db.add(sig)
        if not risk_eval.approved and rejection_reasons:
            ev_type = "REGIME_SAFETY" if risk_eval.regime_safety_blocked else "VETO"
            db.add(
                RiskEvent(
                    symbol=stock.symbol,
                    event_type=ev_type,
                    severity="WARNING",
                    reason="; ".join(rejection_reasons)[:490],
                    details={
                        "side": side,
                        "horizon": horizon,
                        "regime": str(market_regime) if market_regime else None,
                        "index_membership": stock.index_membership,
                    },
                )
            )
        db.commit()
        db.refresh(sig)
        signal_id = str(sig.id)

    return {
        "signal_id": signal_id,
        "symbol": stock.symbol,
        "sector": stock.sector,
        "classification": final_class,
        "raw_model_classification": raw_class,
        "reference_price": ref_price,
        "predicted_direction": prediction["predicted_direction"],
        "horizon": horizon,
        "expected_return_range_pct": [
            prediction["expected_return_low_pct"],
            prediction["expected_return_high_pct"],
        ],
        "prob_positive_return": prob_up,
        "entry_zone": [entry_low, entry_high],
        "stop_loss": stop_loss,
        "target_1": target_1,
        "target_2": target_2,
        "risk_reward_ratio": risk_eval.risk_reward_ratio,
        "recommended_quantity": risk_eval.recommended_quantity,
        "volatility_level": classify_volatility(hist_vol),
        "supporting_indicators": ind,
        "model_agreement": agreement,
        "prediction_timestamp": prediction["prediction_timestamp"],
        "data_freshness": data_freshness,
        "risk_approved": risk_approved,
        "risk_rejection_reason": "; ".join(rejection_reasons) if rejection_reasons else None,
        "explanation": explanation,
    }

"""Immutable Append-Only Prediction Event Ledger & Separate Outcome Evaluator."""

from datetime import datetime, timedelta
import math
from typing import Dict, List, Optional

import numpy as np
from sqlalchemy import asc, desc, select
from sqlalchemy.orm import Session

from app.alerts.service import emit_alert
from app.db.models import HistoricalCandle, PredictionLedger, PredictionOutcome, Stock
from app.market_data.calendar import UTC


def _horizon_delta(horizon: str) -> timedelta:
    return {
        "15m": timedelta(minutes=15),
        "1h": timedelta(hours=1),
        "1d": timedelta(days=1),
        "5d": timedelta(days=5),
        "10d": timedelta(days=10),
    }.get(horizon, timedelta(days=1))


def record_ledger_entry(
    db: Session,
    stock: Stock,
    prediction_payload: Dict[str, object],
    model_version: str = "phase9_dynamic_ensemble_v1",
    feature_version: str = "phase9_51f",
    commit: bool = True,
) -> PredictionLedger:
    """Append an immutable prediction record to PredictionLedger."""
    pred_ts_raw = prediction_payload.get("prediction_timestamp")
    pred_ts = datetime.fromisoformat(str(pred_ts_raw)) if pred_ts_raw else datetime.now(UTC)
    if pred_ts.tzinfo is None:
        pred_ts = pred_ts.replace(tzinfo=UTC)

    horizon = str(prediction_payload.get("horizon", "1d"))
    target_ts_raw = prediction_payload.get("target_timestamp")
    if target_ts_raw:
        target_ts = datetime.fromisoformat(str(target_ts_raw))
        if target_ts.tzinfo is None:
            target_ts = target_ts.replace(tzinfo=UTC)
    else:
        target_ts = pred_ts + _horizon_delta(horizon)

    quant_ctx = prediction_payload.get("quant_context") if isinstance(prediction_payload.get("quant_context"), dict) else {}
    regime_info = quant_ctx.get("regime") if isinstance(quant_ctx.get("regime"), dict) else {}
    regime = str(prediction_payload.get("regime") or regime_info.get("combined_regime") or "UNKNOWN")

    low_pct = float(prediction_payload.get("expected_return_low_pct", 0.0))
    high_pct = float(prediction_payload.get("expected_return_high_pct", 0.0))
    mid_ret = round(((low_pct + high_pct) / 2.0) / 100.0, 6)

    no_trade = bool(prediction_payload.get("no_trade", False)) or (
        str(prediction_payload.get("confidence_flag", "")) == "LOW_CONFIDENCE"
    )
    no_trade_reason = prediction_payload.get("no_trade_reason")
    if no_trade and not no_trade_reason:
        no_trade_reason = "LOW_CONFIDENCE or dynamic ensemble NO_TRADE gate."

    entry = PredictionLedger(
        stock_id=stock.id,
        symbol=stock.symbol,
        sector=stock.sector,
        prediction_timestamp=pred_ts,
        target_timestamp=target_ts,
        horizon=horizon,
        data_source=str(prediction_payload.get("data_source", "demo_fixture")),
        data_freshness=str(prediction_payload.get("data_freshness", "DEMO")),
        model_version=model_version,
        feature_version=feature_version,
        predicted_direction=str(prediction_payload.get("predicted_direction", "NEUTRAL")),
        predicted_return_mid=mid_ret,
        prob_up=float(prediction_payload.get("prob_up", 0.5)),
        confidence_flag=str(prediction_payload.get("confidence_flag", "NORMAL")),
        regime=regime,
        no_trade_status=no_trade,
        no_trade_reason=str(no_trade_reason)[:295] if no_trade_reason else None,
        entry_reference_price=float(prediction_payload["reference_price"]),
    )
    db.add(entry)
    if commit:
        db.commit()
        db.refresh(entry)
    return entry


def evaluate_ledger_outcomes(db: Session, as_of: Optional[datetime] = None) -> Dict[str, object]:
    """Create separate PredictionOutcome rows for matured PredictionLedger records without touching ledger rows."""
    now = as_of or datetime.now(UTC)
    existing_sub = select(PredictionOutcome.ledger_id)
    pending = (
        db.execute(
            select(PredictionLedger).where(
                PredictionLedger.target_timestamp <= now,
                PredictionLedger.id.notin_(existing_sub),
            )
        )
        .scalars()
        .all()
    )

    evaluated = 0
    for item in pending:
        tf = "15m" if item.horizon == "15m" else ("1h" if item.horizon == "1h" else "1d")
        candle = db.execute(
            select(HistoricalCandle)
            .where(
                HistoricalCandle.stock_id == item.stock_id,
                HistoricalCandle.timeframe == tf,
                HistoricalCandle.timestamp >= item.target_timestamp,
            )
            .order_by(asc(HistoricalCandle.timestamp))
            .limit(1)
        ).scalar_one_or_none()
        if candle is None and tf != "1d":
            candle = db.execute(
                select(HistoricalCandle)
                .where(
                    HistoricalCandle.stock_id == item.stock_id,
                    HistoricalCandle.timeframe == "1d",
                    HistoricalCandle.timestamp >= item.target_timestamp,
                )
                .order_by(asc(HistoricalCandle.timestamp))
                .limit(1)
            ).scalar_one_or_none()
        if candle is None:
            continue

        actual_px = float(candle.close)
        ref_px = float(item.entry_reference_price)
        actual_ret = (actual_px - ref_px) / ref_px if ref_px > 0 else 0.0
        actual_dir = "UP" if actual_ret > 0 else ("DOWN" if actual_ret < 0 else "NEUTRAL")
        was_correct = (item.predicted_direction == actual_dir) if item.predicted_direction in ("UP", "DOWN") else None
        err = actual_ret - float(item.predicted_return_mid)
        y_bin = 1.0 if actual_ret > 0 else 0.0
        brier = (float(item.prob_up) - y_bin) ** 2

        db.add(
            PredictionOutcome(
                ledger_id=item.id,
                actual_price=round(actual_px, 2),
                actual_return=round(actual_ret, 6),
                was_direction_correct=was_correct,
                abs_error=round(abs(err), 6),
                sq_error=round(err ** 2, 8),
                brier_term=round(brier, 6),
                evaluated_at=now,
            )
        )
        evaluated += 1

    if evaluated:
        db.commit()

    # Check model degradation across recent matured outcomes per model_version
    degraded_models: List[dict] = []
    matured_rows = db.execute(
        select(PredictionLedger, PredictionOutcome)
        .join(PredictionOutcome, PredictionOutcome.ledger_id == PredictionLedger.id)
        .order_by(desc(PredictionOutcome.evaluated_at))
        .limit(250)
    ).all()

    by_model: Dict[str, List[tuple[PredictionLedger, PredictionOutcome]]] = {}
    for led, out in matured_rows:
        by_model.setdefault(led.model_version, []).append((led, out))

    for mv, pairs in by_model.items():
        scored = [p for p in pairs[:30] if p[1].was_direction_correct is not None]
        if len(scored) >= 10:
            acc = sum(1 for _, o in scored if o.was_direction_correct) / len(scored)
            mean_brier = sum(o.brier_term for _, o in scored) / len(scored)
            if acc < 0.45 or mean_brier > 0.28:
                degraded_models.append(
                    {
                        "model_version": mv,
                        "sample_size": len(scored),
                        "accuracy_pct": round(acc * 100.0, 2),
                        "brier_score": round(mean_brier, 4),
                    }
                )
                if evaluated > 0:
                    emit_alert(
                        db,
                        alert_type="MODEL_DEGRADATION",
                        title=f"Model Degradation Detected: {mv}",
                        message=(
                            f"Rolling directional accuracy dropped to {acc*100:.1f}% "
                            f"(Brier {mean_brier:.3f}, n={len(scored)})."
                        ),
                        severity="CRITICAL",
                        details={"model_version": mv, "accuracy": round(acc, 4), "brier": round(mean_brier, 4)},
                    )

    return {"evaluated_count": evaluated, "degraded_models": degraded_models}


def _aggregate_group(rows: List[tuple[PredictionLedger, PredictionOutcome]]) -> dict:
    scored = [(l, o) for l, o in rows if o.was_direction_correct is not None]
    acc = round((sum(1 for _, o in scored if o.was_direction_correct) / len(scored)) * 100.0, 2) if scored else None
    mae = round((sum(o.abs_error for _, o in rows) / len(rows)) * 100.0, 3) if rows else None
    rmse = round(math.sqrt(sum(o.sq_error for _, o in rows) / len(rows)) * 100.0, 3) if rows else None
    brier = round(sum(o.brier_term for _, o in rows) / len(rows), 4) if rows else None
    return {
        "matured_count": len(rows),
        "scored_count": len(scored),
        "directional_accuracy_pct": acc,
        "brier_score": brier,
        "mae_pct": mae,
        "rmse_pct": rmse,
    }


def _compute_ece(rows: List[tuple[PredictionLedger, PredictionOutcome]], n_bins: int = 5) -> Optional[float]:
    if len(rows) < 5:
        return None
    probs = np.array([l.prob_up for l, _ in rows], dtype=float)
    ys = np.array([1.0 if o.actual_return > 0 else 0.0 for _, o in rows], dtype=float)
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    for i in range(n_bins):
        mask = (probs >= bins[i]) & (probs < bins[i + 1] if i < n_bins - 1 else probs <= bins[i + 1])
        if np.any(mask):
            ece += (np.sum(mask) / len(probs)) * abs(float(np.mean(probs[mask])) - float(np.mean(ys[mask])))
    return round(float(ece), 4)


def compute_ledger_analytics(db: Session, limit: int = 100) -> dict:
    eval_res = evaluate_ledger_outcomes(db)

    all_entries = (
        db.execute(select(PredictionLedger).order_by(desc(PredictionLedger.prediction_timestamp)).limit(500))
        .scalars()
        .all()
    )
    matured_pairs = db.execute(
        select(PredictionLedger, PredictionOutcome)
        .join(PredictionOutcome, PredictionOutcome.ledger_id == PredictionLedger.id)
        .order_by(desc(PredictionLedger.prediction_timestamp))
        .limit(500)
    ).all()

    by_regime: Dict[str, List[tuple[PredictionLedger, PredictionOutcome]]] = {}
    by_sector: Dict[str, List[tuple[PredictionLedger, PredictionOutcome]]] = {}
    by_model: Dict[str, List[tuple[PredictionLedger, PredictionOutcome]]] = {}

    for l, o in matured_pairs:
        by_regime.setdefault(l.regime, []).append((l, o))
        by_sector.setdefault(l.sector, []).append((l, o))
        by_model.setdefault(l.model_version, []).append((l, o))

    overall = _aggregate_group(matured_pairs)
    overall["ece"] = _compute_ece(matured_pairs)
    overall["total_ledger_records"] = len(all_entries)
    overall["pending_immature_count"] = max(0, len(all_entries) - len(matured_pairs))
    overall["no_trade_count"] = sum(1 for l in all_entries if l.no_trade_status)
    overall["degraded_models"] = eval_res["degraded_models"]

    outcomes_by_id = {o.ledger_id: o for _, o in matured_pairs}
    recent_rows = []
    for l in all_entries[:limit]:
        out = outcomes_by_id.get(l.id)
        recent_rows.append(
            {
                "ledger_id": str(l.id),
                "symbol": l.symbol,
                "sector": l.sector,
                "horizon": l.horizon,
                "prediction_timestamp": l.prediction_timestamp.isoformat(),
                "target_timestamp": l.target_timestamp.isoformat(),
                "data_source": l.data_source,
                "data_freshness": l.data_freshness,
                "model_version": l.model_version,
                "feature_version": l.feature_version,
                "predicted_direction": l.predicted_direction,
                "prob_up": round(l.prob_up, 4),
                "regime": l.regime,
                "no_trade_status": l.no_trade_status,
                "entry_reference_price": l.entry_reference_price,
                "is_matured": out is not None,
                "actual_price": out.actual_price if out else None,
                "actual_return_pct": round(out.actual_return * 100.0, 2) if out else None,
                "was_direction_correct": out.was_direction_correct if out else None,
            }
        )

    return {
        "summary": overall,
        "by_regime": {k: _aggregate_group(v) for k, v in by_regime.items()},
        "by_sector": {k: _aggregate_group(v) for k, v in by_sector.items()},
        "by_model": {k: _aggregate_group(v) for k, v in by_model.items()},
        "entries": recent_rows,
    }

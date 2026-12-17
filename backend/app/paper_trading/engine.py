"""Simulated Paper Trading Engine with Execution Simulator, Risk Enforcement, Snapshots & Alerts."""

from datetime import datetime
from decimal import Decimal
from typing import Dict, List, Optional
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.alerts.service import emit_alert
from app.core.audit import record_audit_event
from app.db.models import (
    HistoricalCandle,
    MarketSnapshot,
    PaperExecution,
    PaperOrder,
    PaperPosition,
    Portfolio,
    PortfolioSnapshot,
    RiskEvent,
    RiskSetting,
    Stock,
    Transaction,
)
from app.market_data.calendar import UTC
from app.paper_trading.simulator import ExecutionAssumptions, ExecutionSimulator
from app.risk.engine import PortfolioState, RiskEngine, RiskPolicy


def get_or_create_portfolio(db: Session, user_id) -> Portfolio:
    pf = db.execute(select(Portfolio).where(Portfolio.user_id == user_id).limit(1)).scalar_one_or_none()
    if pf is None:
        pf = Portfolio(
            user_id=user_id,
            name="Primary Paper Portfolio (INR)",
            currency="INR",
            initial_cash=Decimal("1000000.00"),
            cash_balance=Decimal("1000000.00"),
            available_margin=Decimal("1000000.00"),
            realized_pnl=Decimal("0.00"),
            daily_realized_pnl=Decimal("0.00"),
            peak_equity=Decimal("1000000.00"),
            consecutive_losses=0,
            is_paper=True,
        )
        db.add(pf)
        db.commit()
        db.refresh(pf)
    return pf


def get_user_risk_policy(db: Session, user_id) -> RiskPolicy:
    rs = db.execute(select(RiskSetting).where(RiskSetting.user_id == user_id)).scalar_one_or_none()
    if rs is None:
        rs = RiskSetting(user_id=user_id)
        db.add(rs)
        db.commit()
        db.refresh(rs)
    return RiskPolicy(
        max_risk_per_trade_pct=rs.max_risk_per_trade_pct,
        max_position_pct=rs.max_position_pct,
        max_total_exposure_pct=rs.max_total_exposure_pct,
        max_daily_loss_pct=rs.max_daily_loss_pct,
        max_drawdown_pct=rs.max_drawdown_pct,
        min_risk_reward=rs.min_risk_reward,
        max_sector_concentration_pct=rs.max_sector_concentration_pct,
        atr_stop_multiplier=rs.atr_stop_multiplier,
        max_consecutive_losses=rs.max_consecutive_losses,
        max_correlated_positions=rs.max_correlated_positions,
        disable_low_vol_signals=rs.disable_low_vol_signals,
        disable_midcap_signals=rs.disable_midcap_signals,
        circuit_breaker_active=rs.circuit_breaker_active,
        allow_stale_data_signals=rs.allow_stale_data_signals,
    )


def _recent_daily_returns(db: Session, stock_id: int, limit: int = 35) -> List[float]:
    rows = (
        db.execute(
            select(HistoricalCandle.close)
            .where(HistoricalCandle.stock_id == stock_id, HistoricalCandle.timeframe == "1d")
            .order_by(desc(HistoricalCandle.timestamp))
            .limit(limit)
        )
        .scalars()
        .all()
    )
    closes = list(reversed([float(c) for c in rows if c and c > 0]))
    if len(closes) < 5:
        return []
    return [(closes[i] / closes[i - 1]) - 1.0 for i in range(1, len(closes))]


def compute_portfolio_summary(db: Session, portfolio: Portfolio) -> Dict[str, object]:
    positions = db.execute(
        select(PaperPosition).where(PaperPosition.portfolio_id == portfolio.id)
    ).scalars().all()

    pos_items: List[dict] = []
    market_value = 0.0
    unrealized_pnl = 0.0
    sector_exposures: Dict[str, float] = {}
    open_symbols: List[str] = []

    for pos in positions:
        if pos.quantity <= 0:
            continue
        stock = db.get(Stock, pos.stock_id)
        snap = db.execute(
            select(MarketSnapshot)
            .where(MarketSnapshot.stock_id == pos.stock_id)
            .order_by(desc(MarketSnapshot.timestamp))
            .limit(1)
        ).scalar_one_or_none()
        ltp = float(snap.last_price) if snap else pos.avg_entry_price
        val = ltp * pos.quantity
        upnl = (ltp - pos.avg_entry_price) * pos.quantity
        upnl_pct = ((ltp - pos.avg_entry_price) / pos.avg_entry_price) * 100.0 if pos.avg_entry_price else 0.0

        market_value += val
        unrealized_pnl += upnl
        if stock:
            open_symbols.append(stock.symbol)
            sector_exposures[stock.sector] = sector_exposures.get(stock.sector, 0.0) + val

        pos_items.append(
            {
                "position_id": str(pos.id),
                "symbol": stock.symbol if stock else str(pos.stock_id),
                "sector": stock.sector if stock else "General",
                "quantity": pos.quantity,
                "avg_entry_price": round(pos.avg_entry_price, 2),
                "current_price": round(ltp, 2),
                "market_value": round(val, 2),
                "unrealized_pnl": round(upnl, 2),
                "unrealized_pnl_pct": round(upnl_pct, 2),
                "stop_loss": pos.stop_loss,
                "target_price": pos.target_price,
                "data_freshness": snap.data_freshness if snap else "DEMO",
            }
        )

    cash = float(portfolio.cash_balance)
    total_equity = cash + market_value
    init_cash = float(portfolio.initial_cash)
    peak_eq = max(float(portfolio.peak_equity or init_cash), total_equity, init_cash)
    drawdown_pct = ((peak_eq - total_equity) / peak_eq) * 100.0 if peak_eq > 0 else 0.0
    total_pnl = total_equity - init_cash
    total_pnl_pct = (total_pnl / init_cash) * 100.0 if init_cash else 0.0
    daily_pnl = float(portfolio.daily_realized_pnl or 0.0) + unrealized_pnl

    return {
        "portfolio_id": str(portfolio.id),
        "name": portfolio.name,
        "is_paper": True,
        "currency": portfolio.currency,
        "initial_cash": round(init_cash, 2),
        "cash_balance": round(cash, 2),
        "available_margin": round(float(portfolio.available_margin or cash), 2),
        "invested_market_value": round(market_value, 2),
        "total_equity": round(total_equity, 2),
        "peak_equity": round(peak_eq, 2),
        "drawdown_pct": round(drawdown_pct, 2),
        "realized_pnl": round(float(portfolio.realized_pnl), 2),
        "daily_realized_pnl": round(float(portfolio.daily_realized_pnl or 0.0), 2),
        "daily_pnl": round(daily_pnl, 2),
        "unrealized_pnl": round(unrealized_pnl, 2),
        "total_pnl": round(total_pnl, 2),
        "total_pnl_pct": round(total_pnl_pct, 2),
        "consecutive_losses": int(portfolio.consecutive_losses or 0),
        "exposure_pct": round((market_value / total_equity) * 100.0, 2) if total_equity else 0.0,
        "sector_exposures": {k: round(v, 2) for k, v in sector_exposures.items()},
        "open_symbols": open_symbols,
        "positions": pos_items,
    }


def record_portfolio_snapshot(
    db: Session,
    portfolio: Portfolio,
    sim_time: Optional[datetime] = None,
    commit: bool = True,
) -> PortfolioSnapshot:
    summary = compute_portfolio_summary(db, portfolio)
    total_eq = float(summary["total_equity"])
    prev_peak = float(portfolio.peak_equity or portfolio.initial_cash)
    if total_eq > prev_peak:
        portfolio.peak_equity = Decimal(str(round(total_eq, 2)))
        peak = total_eq
    else:
        peak = prev_peak
    dd_pct = ((peak - total_eq) / peak) * 100.0 if peak > 0 else 0.0

    snap = PortfolioSnapshot(
        portfolio_id=portfolio.id,
        timestamp=sim_time or datetime.now(UTC),
        total_equity=total_eq,
        cash_balance=float(summary["cash_balance"]),
        invested_value=float(summary["invested_market_value"]),
        realized_pnl=float(summary["realized_pnl"]),
        unrealized_pnl=float(summary["unrealized_pnl"]),
        daily_pnl=float(summary["daily_pnl"]),
        drawdown_pct=round(dd_pct, 2),
        exposure_pct=float(summary["exposure_pct"]),
    )
    db.add(snap)
    if commit:
        db.commit()
        db.refresh(snap)
    return snap


def _apply_fill(
    db: Session,
    portfolio: Portfolio,
    order: PaperOrder,
    stock: Stock,
    fill_qty: int,
    ref_price: float,
    fill_px: float,
    spread_bps: float,
    impact_bps: float,
    slippage_bps: float,
    brokerage_inr: float,
    statutory_inr: float,
    total_charges_inr: float,
    is_partial: bool,
    sim_time: datetime,
    user_id,
    ip_address: Optional[str] = None,
) -> Decimal:
    """Apply fill accounting to portfolio cash, margin, positions, executions, transactions, and alerts."""
    side_u = order.side.upper()
    gross_val = Decimal(str(round(fill_px * fill_qty, 2)))
    charges_dec = Decimal(str(total_charges_inr))

    existing_pos = db.execute(
        select(PaperPosition).where(
            PaperPosition.portfolio_id == portfolio.id,
            PaperPosition.stock_id == stock.id,
        )
    ).scalar_one_or_none()

    realized = Decimal("0.00")
    if side_u == "BUY":
        total_debit = gross_val + charges_dec
        if total_debit > portfolio.cash_balance:
            raise ValueError("Insufficient cash balance including estimated transaction charges.")
        portfolio.cash_balance -= total_debit
        portfolio.available_margin = portfolio.cash_balance

        if existing_pos is None:
            db.add(
                PaperPosition(
                    portfolio_id=portfolio.id,
                    stock_id=stock.id,
                    quantity=fill_qty,
                    avg_entry_price=fill_px,
                    stop_loss=order.stop_loss,
                    target_price=order.target_price,
                )
            )
        else:
            new_qty = existing_pos.quantity + fill_qty
            existing_pos.avg_entry_price = round(
                ((existing_pos.avg_entry_price * existing_pos.quantity) + (fill_px * fill_qty)) / new_qty,
                2,
            )
            existing_pos.quantity = new_qty
            existing_pos.stop_loss = order.stop_loss or existing_pos.stop_loss
            existing_pos.target_price = order.target_price or existing_pos.target_price
        net_amt = -total_debit
    else:
        if existing_pos is None or existing_pos.quantity < fill_qty:
            held = existing_pos.quantity if existing_pos else 0
            raise ValueError(f"Insufficient paper shares of {stock.symbol} to sell (held={held}, fill={fill_qty}).")
        net_credit = gross_val - charges_dec
        portfolio.cash_balance += net_credit
        portfolio.available_margin = portfolio.cash_balance
        realized_float = (fill_px - existing_pos.avg_entry_price) * fill_qty - float(charges_dec)
        realized = Decimal(str(round(realized_float, 2)))
        portfolio.realized_pnl += realized
        portfolio.daily_realized_pnl += realized
        if realized_float < 0:
            portfolio.consecutive_losses += 1
        elif realized_float > 0:
            portfolio.consecutive_losses = 0
        existing_pos.quantity -= fill_qty
        if existing_pos.quantity == 0:
            db.delete(existing_pos)
        net_amt = net_credit

    # Update order cumulative fills
    prev_filled = int(order.filled_quantity or 0)
    new_total_filled = prev_filled + fill_qty
    if order.filled_price and prev_filled > 0:
        order.filled_price = round(((order.filled_price * prev_filled) + (fill_px * fill_qty)) / new_total_filled, 2)
    else:
        order.filled_price = fill_px
    order.filled_quantity = new_total_filled
    order.remaining_quantity = max(0, order.quantity - new_total_filled)
    order.slippage_bps = slippage_bps
    order.charges = round(float(order.charges or 0.0) + total_charges_inr, 2)
    order.status = "PARTIAL" if order.remaining_quantity > 0 else "FILLED"
    order.filled_at = sim_time

    db.add(
        PaperExecution(
            order_id=order.id,
            portfolio_id=portfolio.id,
            stock_id=stock.id,
            side=side_u,
            fill_quantity=fill_qty,
            reference_price=ref_price,
            fill_price=fill_px,
            spread_bps=spread_bps,
            impact_bps=impact_bps,
            slippage_bps=slippage_bps,
            brokerage_inr=brokerage_inr,
            statutory_charges_inr=statutory_inr,
            total_charges_inr=total_charges_inr,
            realized_pnl_inr=float(realized),
            is_partial=is_partial,
            executed_at=sim_time,
        )
    )
    db.add(
        Transaction(
            portfolio_id=portfolio.id,
            order_id=order.id,
            stock_id=stock.id,
            txn_type=side_u,
            quantity=fill_qty,
            price=fill_px,
            gross_amount=gross_val,
            charges=charges_dec,
            net_amount=net_amt,
            realized_pnl=realized,
            created_at=sim_time,
        )
    )
    record_audit_event(
        db,
        action="PAPER_ORDER_PARTIAL_FILL" if order.status == "PARTIAL" else "PAPER_ORDER_FILLED",
        entity_type="PaperOrder",
        entity_id=str(order.id),
        user_id=user_id,
        ip_address=ip_address,
        details={
            "symbol": stock.symbol,
            "side": side_u,
            "fill_qty": fill_qty,
            "remaining_qty": order.remaining_quantity,
            "fill_price": fill_px,
            "charges": total_charges_inr,
        },
    )
    emit_alert(
        db,
        alert_type="NEW_PAPER_TRADE",
        title=f"Paper {side_u} {stock.symbol} ({order.status})",
        message=f"{side_u} {fill_qty} {stock.symbol} @ INR {fill_px:,.2f} (charges INR {total_charges_inr:,.2f})",
        severity="INFO",
        symbol=stock.symbol,
        user_id=user_id,
        details={"order_id": str(order.id), "fill_qty": fill_qty, "fill_price": fill_px},
        commit=False,
    )
    return realized


def place_paper_order(
    db: Session,
    user_id,
    symbol: str,
    side: str,
    quantity: int,
    order_type: str = "MARKET",
    limit_price: Optional[float] = None,
    stop_loss: Optional[float] = None,
    target_price: Optional[float] = None,
    trigger_price: Optional[float] = None,
    strategy_tag: Optional[str] = None,
    ip_address: Optional[str] = None,
    market_regime: Optional[str] = None,
    available_volume: Optional[int] = None,
    sim_time: Optional[datetime] = None,
    enforce_session: Optional[bool] = None,
    simulator: Optional[ExecutionSimulator] = None,
) -> Dict[str, object]:
    """Execute or queue a strictly simulated paper trading order with realistic market rules."""
    if quantity <= 0:
        raise ValueError("Order quantity must be positive.")

    side_u = side.upper()
    if side_u not in ("BUY", "SELL"):
        raise ValueError("Order side must be BUY or SELL.")

    ot = order_type.upper()
    if ot not in ("MARKET", "LIMIT", "STOP_LOSS", "TARGET"):
        raise ValueError(f"Unsupported order_type '{order_type}'. Use MARKET, LIMIT, STOP_LOSS, or TARGET.")

    stock = db.execute(select(Stock).where(Stock.symbol == symbol.upper()).limit(1)).scalar_one_or_none()
    if stock is None:
        raise ValueError(f"Unknown stock symbol '{symbol}'.")

    snap = db.execute(
        select(MarketSnapshot)
        .where(MarketSnapshot.stock_id == stock.id)
        .order_by(desc(MarketSnapshot.timestamp))
        .limit(1)
    ).scalar_one_or_none()
    if snap is None:
        raise ValueError(f"No market snapshot available for {stock.symbol} to price paper order.")

    ref_price = float(snap.last_price)
    freshness = snap.data_freshness
    portfolio = get_or_create_portfolio(db, user_id)
    summary = compute_portfolio_summary(db, portfolio)
    policy = get_user_risk_policy(db, user_id)
    risk_engine = RiskEngine(policy)
    exec_sim = simulator or ExecutionSimulator(ExecutionAssumptions())

    eff_sl = stop_loss if stop_loss else (round(ref_price * 0.97, 2) if side_u == "BUY" else round(ref_price * 1.03, 2))
    eff_tgt = target_price if target_price else (round(ref_price * 1.05, 2) if side_u == "BUY" else round(ref_price * 0.95, 2))

    # Gather correlation returns for open holdings if available
    sym_rets_map: Dict[str, List[float]] = {}
    for open_sym in summary["open_symbols"]:
        if open_sym != stock.symbol:
            s_row = db.execute(select(Stock).where(Stock.symbol == open_sym)).scalar_one_or_none()
            if s_row:
                rets = _recent_daily_returns(db, s_row.id)
                if rets:
                    sym_rets_map[open_sym] = rets
    cand_rets = _recent_daily_returns(db, stock.id)

    pf_state = PortfolioState(
        total_equity=float(summary["total_equity"]),
        cash_balance=float(summary["cash_balance"]),
        current_exposure=float(summary["invested_market_value"]),
        daily_pnl=float(summary["daily_pnl"]),
        peak_equity=float(summary["peak_equity"]),
        sector_exposures=summary["sector_exposures"],
        open_symbols=summary["open_symbols"],
        consecutive_losses=int(portfolio.consecutive_losses or 0),
        symbol_returns_map=sym_rets_map or None,
    )

    if side_u == "BUY":
        risk_eval = risk_engine.evaluate_trade_or_signal(
            portfolio=pf_state,
            symbol=stock.symbol,
            sector=stock.sector,
            side="BUY",
            entry_price=ref_price,
            stop_loss=eff_sl,
            target_1=eff_tgt,
            atr_14=ref_price * 0.015,
            annual_volatility_pct=22.0,
            data_freshness=freshness,
            requested_quantity=quantity,
            market_regime=market_regime,
            index_membership=stock.index_membership,
            candidate_returns=cand_rets or None,
        )
        if not risk_eval.approved:
            rej_reason = "; ".join(risk_eval.rejection_reasons)
            rejected = PaperOrder(
                portfolio_id=portfolio.id,
                stock_id=stock.id,
                side=side_u,
                order_type=ot,
                quantity=quantity,
                filled_quantity=0,
                remaining_quantity=0,
                limit_price=limit_price if ot == "LIMIT" else (trigger_price or limit_price),
                stop_loss=eff_sl,
                target_price=eff_tgt,
                status="REJECTED",
                rejection_reason=rej_reason,
                strategy_tag=strategy_tag,
                data_timestamp=snap.timestamp,
                data_freshness=freshness,
            )
            db.add(rejected)
            db.add(
                RiskEvent(
                    user_id=user_id,
                    portfolio_id=portfolio.id,
                    symbol=stock.symbol,
                    event_type="REGIME_SAFETY" if risk_eval.regime_safety_blocked else "VETO",
                    severity="WARNING",
                    reason=rej_reason[:490],
                    details={"side": side_u, "quantity": quantity, "regime": market_regime},
                )
            )
            emit_alert(
                db,
                alert_type="ORDER_REJECTED",
                title=f"Order Rejected: {side_u} {stock.symbol}",
                message=rej_reason,
                severity="WARNING",
                symbol=stock.symbol,
                user_id=user_id,
                details={"reasons": risk_eval.rejection_reasons},
                commit=False,
            )
            if any("drawdown" in r.lower() for r in risk_eval.rejection_reasons):
                emit_alert(
                    db,
                    alert_type="PORTFOLIO_DRAWDOWN",
                    title="Portfolio Drawdown Limit Breached",
                    message=rej_reason,
                    severity="CRITICAL",
                    symbol=stock.symbol,
                    user_id=user_id,
                    commit=False,
                )
            if any("daily loss" in r.lower() for r in risk_eval.rejection_reasons):
                emit_alert(
                    db,
                    alert_type="DAILY_LOSS_LIMIT",
                    title="Daily Loss Limit Breached",
                    message=rej_reason,
                    severity="CRITICAL",
                    symbol=stock.symbol,
                    user_id=user_id,
                    commit=False,
                )
            record_audit_event(
                db,
                action="PAPER_ORDER_REJECTED",
                entity_type="PaperOrder",
                entity_id=str(rejected.id),
                user_id=user_id,
                ip_address=ip_address,
                details={"symbol": stock.symbol, "reasons": risk_eval.rejection_reasons},
            )
            db.commit()
            return {
                "order_id": str(rejected.id),
                "status": "REJECTED",
                "rejection_reason": rejected.rejection_reason,
                "is_paper": True,
            }

    # Check if SELL has enough holdings
    existing_pos = db.execute(
        select(PaperPosition).where(
            PaperPosition.portfolio_id == portfolio.id,
            PaperPosition.stock_id == stock.id,
        )
    ).scalar_one_or_none()
    if side_u == "SELL" and (existing_pos is None or existing_pos.quantity < quantity):
        held = existing_pos.quantity if existing_pos else 0
        raise ValueError(f"Insufficient paper shares of {stock.symbol} to sell (held={held}, requested={quantity}).")

    # Session enforcement rule:
    # - Explicit enforce_session wins;
    # - Otherwise enforce session whenever sim_time is supplied or feed is non-DEMO (LIVE/DELAYED).
    session_enforce = (
        enforce_session
        if enforce_session is not None
        else (sim_time is not None or freshness != "DEMO")
    )
    now = sim_time or datetime.now(UTC)

    sim_res = exec_sim.simulate_execution(
        side=side_u,
        order_type=ot,
        remaining_quantity=quantity,
        reference_price=ref_price,
        data_freshness=freshness,
        exchange=stock.exchange,
        limit_price=limit_price,
        trigger_price=trigger_price,
        available_volume=available_volume,
        sim_time=now,
        enforce_session=session_enforce,
    )

    if sim_res.outcome in ("REJECTED", "FAILED"):
        rej_ord = PaperOrder(
            portfolio_id=portfolio.id,
            stock_id=stock.id,
            side=side_u,
            order_type=ot,
            quantity=quantity,
            filled_quantity=0,
            remaining_quantity=0,
            limit_price=limit_price or trigger_price,
            stop_loss=eff_sl,
            target_price=eff_tgt,
            status="REJECTED",
            rejection_reason=sim_res.reason,
            session_checked=sim_res.session_status,
            strategy_tag=strategy_tag,
            data_timestamp=snap.timestamp,
            data_freshness=freshness,
        )
        db.add(rej_ord)
        emit_alert(
            db,
            alert_type="ORDER_REJECTED",
            title=f"Order {sim_res.outcome}: {side_u} {stock.symbol}",
            message=sim_res.reason or "Execution blocked by simulator.",
            severity="WARNING",
            symbol=stock.symbol,
            user_id=user_id,
            commit=False,
        )
        db.commit()
        return {
            "order_id": str(rej_ord.id),
            "status": "REJECTED",
            "rejection_reason": sim_res.reason,
            "session_status": sim_res.session_status,
            "is_paper": True,
        }

    order = PaperOrder(
        portfolio_id=portfolio.id,
        stock_id=stock.id,
        side=side_u,
        order_type=ot,
        quantity=quantity,
        filled_quantity=0,
        remaining_quantity=quantity,
        limit_price=limit_price if ot == "LIMIT" else trigger_price,
        stop_loss=eff_sl,
        target_price=eff_tgt,
        status="OPEN",
        session_checked=sim_res.session_status,
        strategy_tag=strategy_tag,
        data_timestamp=snap.timestamp,
        data_freshness=freshness,
    )
    db.add(order)
    db.flush()

    if sim_res.outcome == "OPEN" or sim_res.fill_quantity == 0:
        db.commit()
        return {
            "order_id": str(order.id),
            "status": "OPEN",
            "symbol": stock.symbol,
            "side": side_u,
            "order_type": ot,
            "quantity": quantity,
            "filled_quantity": 0,
            "remaining_quantity": quantity,
            "limit_price": order.limit_price,
            "session_status": sim_res.session_status,
            "reason": sim_res.reason,
            "is_paper": True,
        }

    realized = _apply_fill(
        db=db,
        portfolio=portfolio,
        order=order,
        stock=stock,
        fill_qty=sim_res.fill_quantity,
        ref_price=sim_res.reference_price,
        fill_px=sim_res.fill_price,
        spread_bps=sim_res.spread_bps,
        impact_bps=sim_res.impact_bps,
        slippage_bps=sim_res.slippage_bps,
        brokerage_inr=sim_res.brokerage_inr,
        statutory_inr=sim_res.statutory_charges_inr,
        total_charges_inr=sim_res.total_charges_inr,
        is_partial=sim_res.is_partial,
        sim_time=now,
        user_id=user_id,
        ip_address=ip_address,
    )
    record_portfolio_snapshot(db, portfolio, sim_time=now, commit=False)
    db.commit()

    return {
        "order_id": str(order.id),
        "status": order.status,
        "symbol": stock.symbol,
        "side": side_u,
        "order_type": ot,
        "quantity": quantity,
        "filled_quantity": order.filled_quantity,
        "remaining_quantity": order.remaining_quantity,
        "filled_price": order.filled_price,
        "slippage_bps": sim_res.slippage_bps,
        "brokerage_inr": sim_res.brokerage_inr,
        "statutory_charges_inr": sim_res.statutory_charges_inr,
        "charges": sim_res.total_charges_inr,
        "realized_pnl": float(realized),
        "session_status": sim_res.session_status,
        "data_freshness": freshness,
        "is_paper": True,
    }


def cancel_paper_order(db: Session, user_id, order_id: str, ip_address: Optional[str] = None) -> Dict[str, object]:
    """Cancel an OPEN or PARTIAL simulated order cleanly."""
    portfolio = get_or_create_portfolio(db, user_id)
    oid = uuid.UUID(order_id)
    order = db.execute(
        select(PaperOrder).where(PaperOrder.id == oid, PaperOrder.portfolio_id == portfolio.id)
    ).scalar_one_or_none()
    if order is None:
        raise ValueError("Paper order not found.")
    if order.status not in ("OPEN", "PARTIAL"):
        raise ValueError(f"Only OPEN or PARTIAL orders can be cancelled (status={order.status}).")

    now = datetime.now(UTC)
    order.status = "CANCELLED"
    order.remaining_quantity = 0
    order.cancelled_at = now
    record_audit_event(
        db,
        action="PAPER_ORDER_CANCELLED",
        entity_type="PaperOrder",
        entity_id=str(order.id),
        user_id=user_id,
        ip_address=ip_address,
        details={"filled_before_cancel": order.filled_quantity},
    )
    db.commit()
    return {
        "order_id": str(order.id),
        "status": "CANCELLED",
        "filled_quantity": order.filled_quantity,
        "cancelled_at": now.isoformat(),
    }


def sweep_open_orders(
    db: Session,
    user_id,
    sim_time: Optional[datetime] = None,
    allow_after_hours: bool = False,
    available_volume: Optional[int] = None,
    simulator: Optional[ExecutionSimulator] = None,
) -> Dict[str, object]:
    """Evaluate open/partial orders and position SL/Target triggers against current market snapshots."""
    portfolio = get_or_create_portfolio(db, user_id)
    exec_sim = simulator or ExecutionSimulator(ExecutionAssumptions())
    now = sim_time or datetime.now(UTC)

    open_orders = db.execute(
        select(PaperOrder).where(
            PaperOrder.portfolio_id == portfolio.id,
            PaperOrder.status.in_(["OPEN", "PARTIAL"]),
        )
    ).scalars().all()

    matched_orders = 0
    sl_triggered = 0
    tgt_triggered = 0

    for ord_row in open_orders:
        stock = db.get(Stock, ord_row.stock_id)
        if stock is None:
            continue
        snap = db.execute(
            select(MarketSnapshot).where(MarketSnapshot.stock_id == stock.id).order_by(desc(MarketSnapshot.timestamp)).limit(1)
        ).scalar_one_or_none()
        if snap is None:
            continue
        rem = int(ord_row.remaining_quantity or (ord_row.quantity - int(ord_row.filled_quantity or 0)))
        if rem <= 0:
            ord_row.status = "FILLED"
            continue

        session_enforce = False if allow_after_hours else (snap.data_freshness != "DEMO" or sim_time is not None)
        sim_res = exec_sim.simulate_execution(
            side=ord_row.side,
            order_type=ord_row.order_type,
            remaining_quantity=rem,
            reference_price=float(snap.last_price),
            data_freshness=snap.data_freshness,
            exchange=stock.exchange,
            limit_price=ord_row.limit_price,
            trigger_price=ord_row.limit_price,
            available_volume=available_volume,
            sim_time=now,
            enforce_session=session_enforce,
        )
        if sim_res.outcome in ("FILLED", "PARTIAL") and sim_res.fill_quantity > 0:
            _apply_fill(
                db=db,
                portfolio=portfolio,
                order=ord_row,
                stock=stock,
                fill_qty=sim_res.fill_quantity,
                ref_price=sim_res.reference_price,
                fill_px=sim_res.fill_price,
                spread_bps=sim_res.spread_bps,
                impact_bps=sim_res.impact_bps,
                slippage_bps=sim_res.slippage_bps,
                brokerage_inr=sim_res.brokerage_inr,
                statutory_inr=sim_res.statutory_charges_inr,
                total_charges_inr=sim_res.total_charges_inr,
                is_partial=sim_res.is_partial,
                sim_time=now,
                user_id=user_id,
            )
            matched_orders += 1

    # Sweep active positions for Stop-Loss and Target exits
    positions = db.execute(
        select(PaperPosition).where(PaperPosition.portfolio_id == portfolio.id, PaperPosition.quantity > 0)
    ).scalars().all()
    for pos in positions:
        stock = db.get(Stock, pos.stock_id)
        if stock is None:
            continue
        snap = db.execute(
            select(MarketSnapshot).where(MarketSnapshot.stock_id == stock.id).order_by(desc(MarketSnapshot.timestamp)).limit(1)
        ).scalar_one_or_none()
        if snap is None or snap.data_freshness in ("STALE", "UNAVAILABLE"):
            continue
        ltp = float(snap.last_price)
        exit_type = None
        trig_px = None
        if pos.stop_loss and ltp <= pos.stop_loss:
            exit_type = "STOP_LOSS"
            trig_px = pos.stop_loss
            sl_triggered += 1
        elif pos.target_price and ltp >= pos.target_price:
            exit_type = "TARGET"
            trig_px = pos.target_price
            tgt_triggered += 1

        if exit_type and trig_px is not None:
            session_enforce = False if allow_after_hours else (snap.data_freshness != "DEMO" or sim_time is not None)
            sim_res = exec_sim.simulate_execution(
                side="SELL",
                order_type=exit_type,
                remaining_quantity=pos.quantity,
                reference_price=ltp,
                data_freshness=snap.data_freshness,
                exchange=stock.exchange,
                trigger_price=trig_px,
                available_volume=available_volume,
                sim_time=now,
                enforce_session=session_enforce,
            )
            if sim_res.outcome in ("FILLED", "PARTIAL") and sim_res.fill_quantity > 0:
                exit_ord = PaperOrder(
                    portfolio_id=portfolio.id,
                    stock_id=stock.id,
                    side="SELL",
                    order_type=exit_type,
                    quantity=pos.quantity,
                    filled_quantity=0,
                    remaining_quantity=pos.quantity,
                    limit_price=trig_px,
                    stop_loss=pos.stop_loss,
                    target_price=pos.target_price,
                    status="OPEN",
                    session_checked=sim_res.session_status,
                    strategy_tag=f"auto_{exit_type.lower()}",
                    data_timestamp=snap.timestamp,
                    data_freshness=snap.data_freshness,
                )
                db.add(exit_ord)
                db.flush()
                realized = _apply_fill(
                    db=db,
                    portfolio=portfolio,
                    order=exit_ord,
                    stock=stock,
                    fill_qty=sim_res.fill_quantity,
                    ref_price=sim_res.reference_price,
                    fill_px=sim_res.fill_price,
                    spread_bps=sim_res.spread_bps,
                    impact_bps=sim_res.impact_bps,
                    slippage_bps=sim_res.slippage_bps,
                    brokerage_inr=sim_res.brokerage_inr,
                    statutory_inr=sim_res.statutory_charges_inr,
                    total_charges_inr=sim_res.total_charges_inr,
                    is_partial=sim_res.is_partial,
                    sim_time=now,
                    user_id=user_id,
                )
                emit_alert(
                    db,
                    alert_type="STOP_LOSS_HIT" if exit_type == "STOP_LOSS" else "TARGET_REACHED",
                    title=f"{exit_type.replace('_', ' ')}: {stock.symbol}",
                    message=f"Exited {sim_res.fill_quantity} {stock.symbol} @ INR {sim_res.fill_price:,.2f} (realized INR {float(realized):+,.2f})",
                    severity="WARNING" if exit_type == "STOP_LOSS" else "INFO",
                    symbol=stock.symbol,
                    user_id=user_id,
                    commit=False,
                )

    record_portfolio_snapshot(db, portfolio, sim_time=now, commit=False)
    db.commit()
    return {
        "matched_open_orders": matched_orders,
        "stop_losses_triggered": sl_triggered,
        "targets_triggered": tgt_triggered,
        "swept_at": now.isoformat(),
    }

"""Realistic Event-Driven Backtesting Engine with Indian Market Transaction Costs & Walk-Forward Validation."""

from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Literal

import numpy as np
import pandas as pd

from app.indicators.engine import compute_indicators
from app.indicators.features import FEATURE_COLUMNS, build_feature_matrix
from app.ml.lstm_model import LSTMSequencePredictor
from app.ml.xgboost_model import GradientBoostingPredictor


@dataclass
class IndianCostModel:
    """Realistic NSE equity delivery/swing transaction charge model."""

    brokerage_pct: float = 0.0003        # 0.03%
    brokerage_cap_inr: float = 20.0
    stt_pct: float = 0.001               # 0.1% on buy & sell for delivery
    exchange_txn_pct: float = 0.0000325  # 0.00325% NSE
    sebi_fee_pct: float = 0.000001       # 0.0001%
    stamp_duty_buy_pct: float = 0.00015  # 0.015% on buy
    gst_pct: float = 0.18                # 18% on brokerage + exchange + sebi
    slippage_bps: float = 5.0            # 5 bps base slippage + market impact

    def compute_charges(self, trade_value: float, side: str) -> tuple[float, float]:
        brokerage = min(self.brokerage_cap_inr, trade_value * self.brokerage_pct)
        exch = trade_value * self.exchange_txn_pct
        sebi = trade_value * self.sebi_fee_pct
        stt = trade_value * self.stt_pct
        stamp = trade_value * self.stamp_duty_buy_pct if side.upper() == "BUY" else 0.0
        gst = (brokerage + exch + sebi) * self.gst_pct
        total_charges = brokerage + exch + sebi + stt + stamp + gst
        slippage = trade_value * (self.slippage_bps / 10000.0)
        return round(total_charges, 2), round(slippage, 2)


@dataclass
class BacktestConfig:
    strategy_name: Literal["technical", "xgboost", "lstm", "ensemble"] = "ensemble"
    initial_capital: float = 1_000_000.0
    position_size_pct: float = 0.25
    atr_stop_mult: float = 2.0
    atr_target_mult: float = 3.2
    slippage_bps: float = 5.0
    train_ratio: float = 0.60


def _generate_causal_signals(
    ohlcv_df: pd.DataFrame,
    strategy_name: str,
    train_ratio: float = 0.60,
) -> tuple[pd.DataFrame, int]:
    """Generate strictly out-of-sample, causal entry/exit signals (no look-ahead bias).

    Returns (enriched_df_with_signals, simulation_start_index).
    For ML strategies, models are trained ONLY on [0 : split_idx] and simulated strictly on [split_idx : end].
    """
    ind = compute_indicators(ohlcv_df)
    n = len(ind)
    if n < 120:
        raise ValueError(f"Need at least 120 bars for walk-forward backtesting, got {n}.")

    ind["signal"] = 0  # 1 = enter/hold long, -1 = exit

    if strategy_name == "technical":
        sim_start = 55
        bull = (ind["ema_9"] > ind["ema_20"]) & (ind["rsi_14"] > 48) & (ind["rsi_14"] < 72) & (ind["macd_hist"] > 0)
        bear = (ind["ema_9"] < ind["ema_20"]) | (ind["rsi_14"] > 78)
        ind.loc[bull, "signal"] = 1
        ind.loc[bear, "signal"] = -1
        return ind, sim_start

    # Walk-forward chronological split for ML strategies
    feat_df, y_dir, y_ret = build_feature_matrix(ohlcv_df, horizon_bars=1, include_targets=True)
    split = int(len(feat_df) * train_ratio)
    if split < 60 or len(feat_df) - split < 20:
        raise ValueError("Insufficient samples for chronological train/test walk-forward split.")

    X_tr, y_d_tr, y_r_tr = feat_df.iloc[:split], y_dir.iloc[:split], y_ret.iloc[:split]
    X_oos = feat_df.iloc[split:].copy()

    if strategy_name == "xgboost":
        model = GradientBoostingPredictor(FEATURE_COLUMNS)
        model.fit(X_tr, y_d_tr, y_r_tr)
        probs, _ = model.predict(X_oos)
    elif strategy_name == "lstm":
        model = LSTMSequencePredictor(FEATURE_COLUMNS, seq_len=15, epochs=12)
        model.fit(X_tr, y_d_tr, y_r_tr)
        probs, _ = model.predict(X_oos)
    else:
        # Ensemble of XGBoost + LSTM + technical filter (strictly trained on X_tr)
        xgb_m = GradientBoostingPredictor(FEATURE_COLUMNS)
        xgb_m.fit(X_tr, y_d_tr, y_r_tr)
        p1, _ = xgb_m.predict(X_oos)

        lstm_m = LSTMSequencePredictor(FEATURE_COLUMNS, seq_len=15, epochs=12)
        lstm_m.fit(X_tr, y_d_tr, y_r_tr)
        p2, _ = lstm_m.predict(X_oos)
        probs = 0.6 * p1 + 0.4 * p2

    # Map OOS probabilities back to indicator timestamps
    oos_map = dict(zip(X_oos["timestamp"], probs))
    oos_probs = ind["timestamp"].map(oos_map)

    ind.loc[oos_probs >= 0.54, "signal"] = 1
    ind.loc[oos_probs <= 0.46, "signal"] = -1

    first_oos_ts = X_oos["timestamp"].iloc[0]
    sim_start = int(ind.index[ind["timestamp"] >= first_oos_ts][0])
    return ind, sim_start


def run_backtest(ohlcv_df: pd.DataFrame, config: BacktestConfig) -> Dict[str, object]:
    """Execute bar-by-bar realistic simulation on out-of-sample bars."""
    ind, sim_start = _generate_causal_signals(ohlcv_df, config.strategy_name, config.train_ratio)
    cost_model = IndianCostModel(slippage_bps=config.slippage_bps)

    cash = float(config.initial_capital)
    position_qty = 0
    entry_price = 0.0
    entry_time: datetime | None = None
    entry_idx = 0
    entry_cost = 0.0
    entry_slippage = 0.0
    stop_loss = 0.0
    target_price = 0.0

    trades: List[dict] = []
    equity_curve: List[dict] = []

    # Simulate from sim_start to len(ind) - 2 so signal at bar t executes at bar t+1 open
    for t in range(sim_start, len(ind) - 1):
        bar = ind.iloc[t]
        next_bar = ind.iloc[t + 1]
        close_t = float(bar["close"])
        atr_t = float(bar["atr_14"]) if pd.notna(bar["atr_14"]) else close_t * 0.015

        # Mark-to-market equity at bar t close
        equity_t = cash + position_qty * close_t
        ts_val = bar["timestamp"].isoformat() if hasattr(bar["timestamp"], "isoformat") else str(bar["timestamp"])
        equity_curve.append({"timestamp": ts_val, "equity": round(equity_t, 2)})

        # Check Stop Loss / Target intra-bar on next_bar if in position
        if position_qty > 0:
            exited = False
            exit_px = 0.0
            exit_reason = ""

            if float(next_bar["low"]) <= stop_loss:
                exit_px = min(float(next_bar["open"]), stop_loss)
                exit_reason = "STOP_LOSS"
                exited = True
            elif float(next_bar["high"]) >= target_price:
                exit_px = max(float(next_bar["open"]), target_price)
                exit_reason = "TARGET"
                exited = True
            elif int(bar["signal"]) == -1:
                exit_px = float(next_bar["open"])
                exit_reason = "SIGNAL_EXIT"
                exited = True

            if exited:
                gross_exit = position_qty * exit_px
                exit_chg, exit_slip = cost_model.compute_charges(gross_exit, "SELL")
                net_proceeds = gross_exit - exit_chg - exit_slip
                cash += net_proceeds

                gross_pnl = (exit_px - entry_price) * position_qty
                total_txn_cost = entry_cost + exit_chg
                total_slip = entry_slippage + exit_slip
                net_pnl = gross_pnl - total_txn_cost - total_slip
                ret_pct = (net_pnl / (entry_price * position_qty)) * 100.0
                exit_ts = next_bar["timestamp"].isoformat() if hasattr(next_bar["timestamp"], "isoformat") else str(next_bar["timestamp"])

                trades.append(
                    {
                        "side": "LONG",
                        "entry_time": entry_time,
                        "exit_time": exit_ts,
                        "entry_price": round(entry_price, 2),
                        "exit_price": round(exit_px, 2),
                        "quantity": position_qty,
                        "gross_pnl": round(gross_pnl, 2),
                        "transaction_cost": round(total_txn_cost, 2),
                        "slippage_cost": round(total_slip, 2),
                        "net_pnl": round(net_pnl, 2),
                        "return_pct": round(ret_pct, 2),
                        "exit_reason": exit_reason,
                        "holding_bars": (t + 1) - entry_idx,
                    }
                )
                position_qty = 0
                continue

        # Entry execution on next_bar open if flat and signal == 1
        if position_qty == 0 and int(bar["signal"]) == 1:
            exec_open = float(next_bar["open"])
            alloc = cash * config.position_size_pct
            qty = int(alloc // (exec_open * 1.003))
            if qty > 0:
                trade_val = qty * exec_open
                chg, slip = cost_model.compute_charges(trade_val, "BUY")
                if trade_val + chg + slip <= cash:
                    cash -= trade_val + chg + slip
                    position_qty = qty
                    entry_price = exec_open
                    entry_time = next_bar["timestamp"].isoformat() if hasattr(next_bar["timestamp"], "isoformat") else str(next_bar["timestamp"])
                    entry_idx = t + 1
                    entry_cost = chg
                    entry_slippage = slip
                    stop_loss = max(0.05, exec_open - config.atr_stop_mult * atr_t)
                    target_price = exec_open + config.atr_target_mult * atr_t

    # Close any open position at final bar close
    last_bar = ind.iloc[-1]
    last_close = float(last_bar["close"])
    if position_qty > 0:
        gross_exit = position_qty * last_close
        exit_chg, exit_slip = cost_model.compute_charges(gross_exit, "SELL")
        cash += gross_exit - exit_chg - exit_slip
        gross_pnl = (last_close - entry_price) * position_qty
        total_txn_cost = entry_cost + exit_chg
        total_slip = entry_slippage + exit_slip
        net_pnl = gross_pnl - total_txn_cost - total_slip
        ret_pct = (net_pnl / (entry_price * position_qty)) * 100.0
        exit_ts = last_bar["timestamp"].isoformat() if hasattr(last_bar["timestamp"], "isoformat") else str(last_bar["timestamp"])
        trades.append(
            {
                "side": "LONG",
                "entry_time": entry_time,
                "exit_time": exit_ts,
                "entry_price": round(entry_price, 2),
                "exit_price": round(last_close, 2),
                "quantity": position_qty,
                "gross_pnl": round(gross_pnl, 2),
                "transaction_cost": round(total_txn_cost, 2),
                "slippage_cost": round(total_slip, 2),
                "net_pnl": round(net_pnl, 2),
                "return_pct": round(ret_pct, 2),
                "exit_reason": "END_OF_TEST",
                "holding_bars": (len(ind) - 1) - entry_idx,
            }
        )
        position_qty = 0

    final_ts = last_bar["timestamp"].isoformat() if hasattr(last_bar["timestamp"], "isoformat") else str(last_bar["timestamp"])
    equity_curve.append({"timestamp": final_ts, "equity": round(cash, 2)})

    # Compute analytics
    eq_series = pd.Series([pt["equity"] for pt in equity_curve], dtype=float)
    total_return_pct = ((cash - config.initial_capital) / config.initial_capital) * 100.0

    start_dt = pd.to_datetime(ind.iloc[sim_start]["timestamp"])
    end_dt = pd.to_datetime(last_bar["timestamp"])
    years = max((end_dt - start_dt).days / 365.25, 1 / 252.0)
    cagr_pct = (((cash / config.initial_capital) ** (1.0 / years)) - 1.0) * 100.0 if cash > 0 else -100.0

    roll_max = eq_series.cummax()
    drawdowns = ((roll_max - eq_series) / roll_max.replace(0.0, np.nan)).fillna(0.0)
    max_dd_pct = float(drawdowns.max() * 100.0)

    bar_rets = eq_series.pct_change().dropna()
    sharpe = float((bar_rets.mean() / bar_rets.std()) * np.sqrt(252.0)) if len(bar_rets) > 1 and bar_rets.std() > 1e-8 else 0.0
    downside = bar_rets[bar_rets < 0]
    down_std = float(downside.std()) if len(downside) > 1 else 0.0
    sortino = float((bar_rets.mean() / down_std) * np.sqrt(252.0)) if down_std > 1e-8 else 0.0

    wins = [tr for tr in trades if tr["net_pnl"] > 0]
    losses = [tr for tr in trades if tr["net_pnl"] <= 0]
    win_rate_pct = (len(wins) / len(trades) * 100.0) if trades else 0.0
    gross_wins = sum(tr["net_pnl"] for tr in wins)
    gross_losses = abs(sum(tr["net_pnl"] for tr in losses))
    profit_factor = (gross_wins / gross_losses) if gross_losses > 1e-6 else (float("inf") if gross_wins > 0 else 0.0)
    if profit_factor == float("inf"):
        profit_factor = 99.0

    avg_win_pct = float(np.mean([tr["return_pct"] for tr in wins])) if wins else 0.0
    avg_loss_pct = float(np.mean([tr["return_pct"] for tr in losses])) if losses else 0.0
    avg_hold = float(np.mean([tr["holding_bars"] for tr in trades])) if trades else 0.0
    total_costs = sum(tr["transaction_cost"] + tr["slippage_cost"] for tr in trades)

    return {
        "strategy_name": config.strategy_name,
        "start_date": start_dt.isoformat(),
        "end_date": end_dt.isoformat(),
        "initial_capital": round(config.initial_capital, 2),
        "final_capital": round(cash, 2),
        "total_return_pct": round(total_return_pct, 2),
        "cagr_pct": round(cagr_pct, 2),
        "win_rate_pct": round(win_rate_pct, 2),
        "profit_factor": round(profit_factor, 2),
        "max_drawdown_pct": round(max_dd_pct, 2),
        "sharpe_ratio": round(sharpe, 2),
        "sortino_ratio": round(sortino, 2),
        "avg_win_pct": round(avg_win_pct, 2),
        "avg_loss_pct": round(avg_loss_pct, 2),
        "num_trades": len(trades),
        "avg_holding_bars": round(avg_hold, 1),
        "total_costs_inr": round(total_costs, 2),
        "equity_curve": equity_curve,
        "trades": trades,
    }

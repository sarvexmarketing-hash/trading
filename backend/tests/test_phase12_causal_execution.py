"""Phase 12 Adversarial Synthetic Execution Tests.

All datasets here are strictly labeled SYNTHETIC_ADVERSARIAL_FIXTURE (never presented as real NSE data).
"""

from datetime import datetime, timedelta
from unittest.mock import patch

import numpy as np
import pandas as pd

from app.market_data.calendar import UTC
from app.quant.research.causal_engine import CausalExecutionConfig, run_causal_simulation


def _make_adversarial_frame(rows: list[dict], freshness: str = "DELAYED") -> pd.DataFrame:
    """Build deterministic causal-feature-populated fixture DataFrame."""
    df = pd.DataFrame(rows)
    df["data_source"] = "SYNTHETIC_ADVERSARIAL_FIXTURE"
    df["data_freshness"] = freshness
    df["prev_close"] = df["close"].shift(1).fillna(df["close"])
    df["sma_20"] = df["close"] * 0.99
    df["sma_50"] = df["close"] * 0.95
    df["sma_100"] = df["close"] * 0.90
    df["sma_200"] = df["close"] * 0.85
    df["ema_20"] = df["close"] * 0.99
    df["ema_50"] = df["close"] * 0.96
    df["rsi_14"] = 58.0
    df["trend_strength"] = 28.0
    df["atr_14"] = 20.0
    df["relative_volume"] = 1.5
    df["ret_1d"] = df["close"].pct_change().fillna(0.0)
    df["ret_5d"] = 0.03
    df["ret_20d"] = 0.08
    df["ret_60d"] = 0.15
    df["rs_20d"] = 0.04
    df["bb_upper"] = df["close"] * 1.05
    df["bb_lower"] = df["close"] * 0.95
    df["bb_width"] = 0.10
    df["bb_pctb"] = 0.80
    df["bb_width_q30"] = 0.12
    df["sma_100_slope"] = 1.0
    df["high_20_prev"] = df["high"] * 0.99
    df["ewma_vol_pct"] = 22.0
    df["primary_regime"] = "STRONG_BULLISH"
    df["vol_regime"] = "NORMAL_VOLATILITY"
    df["regime"] = "STRONG_BULLISH_NORMAL_VOLATILITY"
    df["ml_prob_15d"] = 0.70
    return df


def _seq_dates(start_iso: str, n: int) -> list[datetime]:
    base = datetime.fromisoformat(start_iso).replace(tzinfo=UTC)
    dates = []
    cur = base
    while len(dates) < n:
        if cur.weekday() < 5:
            dates.append(cur)
        cur += timedelta(days=1)
    return dates


def test_next_bar_open_entry_and_overnight_gap_stop():
    dates = _seq_dates("2026-02-02", 6)
    rows = [
        {"timestamp": dates[0], "open": 995.0, "high": 1005.0, "low": 990.0, "close": 1000.0, "volume": 500_000},
        # Entry occurs STRICTLY on dates[1] open=1010.0 (NOT dates[0] close=1000.0!)
        # stop_loss will be ~1010 - 2.0*20 = 970.0
        {"timestamp": dates[1], "open": 1010.0, "high": 1020.0, "low": 1005.0, "close": 1012.0, "volume": 500_000},
        # dates[2]: severe overnight gap down to open=910.0 (way below SL ~970.0!) -> must fill near 910, NOT 970!
        {"timestamp": dates[2], "open": 910.0, "high": 980.0, "low": 905.0, "close": 950.0, "volume": 500_000},
    ]
    df = _make_adversarial_frame(rows)
    frames = {"ADV_GAP": ("Energy", "NIFTY 50", "NIFTY 50", df)}

    res, trades = run_causal_simulation(
        "momentum_continuation",
        frames,
        dates[0],
        dates[2],
        holding_days=10,
        atr_stop_mult=2.0,
        exec_cfg=CausalExecutionConfig(enforce_circuit_limit_pct=0.50),
    )
    assert len(trades) == 1
    t = trades[0]
    assert t["entry_date"] == "2026-02-03"  # Next-bar entry verified!
    assert t["entry_price"] >= 1010.0
    assert t["exit_reason"] == "STOP_LOSS_GAP"
    assert t["exit_price"] <= 910.0  # Conservative gap fill at open (910), NOT stop (970)!
    assert res["diagnostics"]["gap_down_sl_events"] == 1
    assert res["diagnostics"]["gap_down_extra_loss_inr"] > 0


def test_same_bar_stop_and_target_collision_takes_conservative_stop():
    dates = _seq_dates("2026-02-02", 4)
    rows = [
        {"timestamp": dates[0], "open": 1000.0, "high": 1005.0, "low": 995.0, "close": 1000.0, "volume": 500_000},
        {"timestamp": dates[1], "open": 1000.0, "high": 1010.0, "low": 995.0, "close": 1005.0, "volume": 500_000},
        # Both tgt1 (~1072) AND stop_loss (~960) touched on dates[2] -> MUST execute STOP_LOSS (zero partial booking!)
        {"timestamp": dates[2], "open": 1000.0, "high": 1150.0, "low": 900.0, "close": 1140.0, "volume": 500_000},
    ]
    df = _make_adversarial_frame(rows)
    frames = {"ADV_COL": ("Banking", "NIFTY 50", "NIFTY 50", df)}

    res, trades = run_causal_simulation(
        "momentum_continuation",
        frames,
        dates[0],
        dates[2],
        holding_days=10,
        exit_mode="PARTIAL_BOOKING",
        atr_stop_mult=2.0,
    )
    assert len(trades) == 1
    assert trades[0]["exit_reason"] == "STOP_LOSS"
    assert trades[0]["net_pnl_inr"] < 0
    assert res["diagnostics"]["same_bar_collision_stops"] == 1


def test_trailing_stop_not_updated_on_same_bar_high_before_low():
    dates = _seq_dates("2026-02-02", 4)
    rows = [
        {"timestamp": dates[0], "open": 1000.0, "high": 1005.0, "low": 995.0, "close": 1000.0, "volume": 500_000},
        # Entry on dates[1] open=1000 (initial SL = 960). high=1010 raises next-day trail to 1010-40=970 at EOD.
        {"timestamp": dates[1], "open": 1000.0, "high": 1010.0, "low": 990.0, "close": 1005.0, "volume": 500_000},
        # On dates[2], massive spike high=1200 AND low=980!
        # Legacy lookahead would update trail from 1200-40=1160 BEFORE checking low=980 -> false SL @ 1160!
        # Strict causal checks low=980 against PRIOR SL (970) -> NO FALSE STOP ON DATES[2]; trail only updates EOD for dates[3]!
        {"timestamp": dates[2], "open": 1005.0, "high": 1200.0, "low": 980.0, "close": 1190.0, "volume": 500_000},
    ]
    df = _make_adversarial_frame(rows)
    frames = {"ADV_TRAIL": ("IT", "NIFTY 50", "NIFTY 50", df)}

    _, trades = run_causal_simulation(
        "momentum_continuation",
        frames,
        dates[0],
        dates[2],
        holding_days=10,
        exit_mode="ATR_TRAILING",
        atr_stop_mult=2.0,
    )
    # Must NOT have falsely stopped out on dates[2] because prior SL was 970 < low 980!
    assert len(trades) == 0


def test_holiday_zero_vol_partial_fill_circuit_stale_and_missing_candle():
    # Include 2026-01-26 (Republic Day NSE holiday) + zero volume + low volume partial fill + stale data
    d_sig = datetime(2026, 1, 23, tzinfo=UTC)      # Friday signal
    d_hol = datetime(2026, 1, 26, tzinfo=UTC)      # Holiday (must skip!)
    d_zero = datetime(2026, 1, 27, tzinfo=UTC)     # Zero volume (must block!)
    d_part = datetime(2026, 1, 28, tzinfo=UTC)     # Low volume 1000 shares (5% = max 50 shares -> partial fill!)
    d_circuit = datetime(2026, 1, 29, tzinfo=UTC)  # +20% upper circuit gap (must block!)
    d_stale = datetime(2026, 1, 30, tzinfo=UTC)    # STALE snapshot (must block!)

    rows = [
        {"timestamp": d_sig, "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 100_000},
        {"timestamp": d_hol, "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 100_000},
        {"timestamp": d_zero, "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 0},
        {"timestamp": d_part, "open": 500.0, "high": 510.0, "low": 495.0, "close": 505.0, "volume": 1000},
        {"timestamp": d_circuit, "open": 620.0, "high": 620.0, "low": 620.0, "close": 620.0, "volume": 10_000},
    ]
    df = _make_adversarial_frame(rows)
    frames = {"ADV_GUARDS": ("Pharma", "NIFTY 50", "NIFTY 50", df)}
    res, _ = run_causal_simulation(
        "momentum_continuation",
        frames,
        d_sig,
        d_circuit,
        holding_days=5,
        exec_cfg=CausalExecutionConfig(max_participation_rate=0.05),
    )
    assert res["diagnostics"]["holiday_skips"] == 1
    assert res["diagnostics"]["zero_vol_blocks"] >= 1

    # Explicit partial fill & circuit test when entering on d_part (volume 1000 -> 5% cap = 50 shares)
    df_part = _make_adversarial_frame(
        [
            {"timestamp": datetime(2026, 2, 2, tzinfo=UTC), "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 100_000},
            {"timestamp": datetime(2026, 2, 3, tzinfo=UTC), "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 1000},
            {"timestamp": datetime(2026, 2, 4, tzinfo=UTC), "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 100_000},
        ]
    )
    res_p, tr_p = run_causal_simulation(
        "momentum_continuation",
        {"ADV_PART": ("Pharma", "NIFTY 50", "NIFTY 50", df_part)},
        datetime(2026, 2, 2, tzinfo=UTC),
        datetime(2026, 2, 4, tzinfo=UTC),
        holding_days=1,
        exec_cfg=CausalExecutionConfig(max_participation_rate=0.05),
    )
    assert res_p["diagnostics"]["partial_fills"] >= 1
    assert tr_p[0]["quantity"] == 50  # Capped cleanly at 5% of 1000 bar volume!

    # Stale data block
    df_stale = _make_adversarial_frame(
        [
            {"timestamp": datetime(2026, 2, 2, tzinfo=UTC), "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 100_000},
            {"timestamp": d_stale, "open": 500.0, "high": 505.0, "low": 495.0, "close": 500.0, "volume": 100_000},
        ],
        freshness="STALE",
    )
    res_s, tr_s = run_causal_simulation(
        "momentum_continuation",
        {"ADV_STALE": ("Pharma", "NIFTY 50", "NIFTY 50", df_stale)},
        datetime(2026, 2, 2, tzinfo=UTC),
        d_stale,
    )
    assert len(tr_s) == 0


def test_target_gap_up_and_partial_booking_then_next_bar_stop():
    dates = _seq_dates("2026-02-02", 5)
    rows = [
        {"timestamp": dates[0], "open": 1000.0, "high": 1005.0, "low": 995.0, "close": 1000.0, "volume": 500_000},
        # Enter on dates[1] open=1000 (~SL=960, tgt1=~1072)
        {"timestamp": dates[1], "open": 1000.0, "high": 1010.0, "low": 990.0, "close": 1005.0, "volume": 500_000},
        # Gap-up on dates[2] to open=1100 (above tgt1=1072, low=1090 > SL) -> Partial books 50% @ 1100!
        {"timestamp": dates[2], "open": 1100.0, "high": 1110.0, "low": 1090.0, "close": 1100.0, "volume": 500_000},
        # dates[3] drops below breakeven trail -> exits remaining 50%!
        {"timestamp": dates[3], "open": 1065.0, "high": 1068.0, "low": 980.0, "close": 990.0, "volume": 500_000},
    ]
    df = _make_adversarial_frame(rows)
    res, trades = run_causal_simulation(
        "momentum_continuation",
        {"ADV_TGAP": ("Metals", "NIFTY 50", "NIFTY 50", df)},
        dates[0],
        dates[3],
        holding_days=10,
        exit_mode="PARTIAL_BOOKING",
        atr_stop_mult=2.0,
    )
    assert res["diagnostics"]["gap_up_target_events"] == 1
    assert res["diagnostics"]["gap_down_sl_events"] == 1
    assert len(trades) == 1
    assert trades[0]["exit_reason"] == "STOP_LOSS_GAP"


def test_missing_candle_skips_cleanly_and_purged_frame_no_future_leak():
    from datetime import timedelta
    from app.quant.research.causal_engine import prepare_causal_symbol_frame

    dates = _seq_dates("2023-01-02", 260)
    rng = np.random.default_rng(7)
    close_vals = 1000.0 + np.cumsum(rng.normal(0.5, 8.0, size=len(dates)))
    base_df = pd.DataFrame(
        {
            "timestamp": dates,
            "open": close_vals - 2.0,
            "high": close_vals + 6.0,
            "low": close_vals - 6.0,
            "close": close_vals,
            "volume": np.full(len(dates), 400_000),
            "symbol": "ADV_LEAK",
            "sector": "IT",
            "index_membership": "NIFTY 50",
            "data_freshness": "DELAYED",
        }
    )
    nifty_map = {d: float(18000 + i * 5) for i, d in enumerate(dates)}
    dev_cutoff = dates[180]

    f1 = prepare_causal_symbol_frame(base_df.copy(), nifty_map, dev_cutoff_date=dev_cutoff, purge_bars=20)
    # Mutate all prices AFTER dev_cutoff drastically -> causal prefix up to dev_cutoff must remain bit-for-bit identical!
    mutated_df = base_df.copy()
    mutated_df.loc[mutated_df["timestamp"] > dev_cutoff, ["open", "high", "low", "close"]] *= 3.5
    f2 = prepare_causal_symbol_frame(mutated_df, nifty_map, dev_cutoff_date=dev_cutoff, purge_bars=20)

    prefix_mask = f1["timestamp"] <= dev_cutoff
    assert list(f1.loc[prefix_mask, "regime"]) == list(f2.loc[prefix_mask, "regime"])
    np.testing.assert_allclose(
        f1.loc[prefix_mask, "ml_prob_15d"].values,
        f2.loc[prefix_mask, "ml_prob_15d"].values,
        rtol=0.0,
        atol=1e-12,
    )

    # Verify missing intermediate candle on an open position increments missing_bar_skips cleanly
    sim_dates = _seq_dates("2026-03-02", 5)
    sim_rows = [
        {"timestamp": sim_dates[0], "open": 1000.0, "high": 1004.0, "low": 996.0, "close": 1000.0, "volume": 500_000},
        {"timestamp": sim_dates[1], "open": 1000.0, "high": 1006.0, "low": 996.0, "close": 1002.0, "volume": 500_000},
        # sim_dates[2] intentionally omitted for ADV_MISS while PEER_OK trades on sim_dates[2]
        {"timestamp": sim_dates[3], "open": 1004.0, "high": 1008.0, "low": 999.0, "close": 1005.0, "volume": 500_000},
    ]
    peer_rows = [
        {"timestamp": d, "open": 500.0, "high": 501.0, "low": 499.0, "close": 500.0, "volume": 500_000}
        for d in sim_dates[:4]
    ]
    sim_df = _make_adversarial_frame(sim_rows)
    peer_df = _make_adversarial_frame(peer_rows)
    # Give PEER_OK weaker momentum so ADV_MISS still scores >= peer and holds across sim_dates[2]
    peer_df["ret_60d"] = -0.10
    peer_df["ret_20d"] = -0.05
    peer_df["rsi_14"] = 35.0
    res_miss, trades_miss = run_causal_simulation(
        "momentum_continuation",
        {
            "ADV_MISS": ("IT", "NIFTY 50", "NIFTY 50", sim_df),
            "PEER_OK": ("IT", "NIFTY 50", "NIFTY 50", peer_df),
        },
        sim_dates[0],
        sim_dates[3],
        holding_days=5,
        exit_mode="TIME_EXIT",
    )
    assert res_miss["diagnostics"]["missing_bar_skips"] >= 1
    assert isinstance(trades_miss, list)


def test_phase12_integrity_api_endpoint(client, db_session):
    from app.db.models import HistoricalConstituent

    db_session.add(
        HistoricalConstituent(
            symbol="DHFL_TEST",
            company_name="DHFL Test Co",
            index_name="NIFTY MIDCAP",
            sector="Financial Services",
            status="DELISTED",
            effective_from="2006-01-01",
            effective_to="2021-06-14",
            alias_or_successor=None,
            vendor_data_available=False,
            bars_available=0,
            notes="Adversarial unit test constituent",
        )
    )
    db_session.commit()

    resp = client.get("/api/v1/quant/research/phase12-integrity")
    assert resp.status_code == 200
    body = resp.json()
    assert body["execution_engine_version"] == "phase12_causal_v1"
    assert body["allow_live_execution"] is False
    assert isinstance(body["bias_warnings"], list) and len(body["bias_warnings"]) >= 1
    assert body["survivorship_audit"]["summary"]["survivorship_status"] == "SURVIVORSHIP_BIASED_PARTIAL_PIT"
    assert any(c["symbol"] == "DHFL_TEST" for c in body["survivorship_audit"]["constituents"])



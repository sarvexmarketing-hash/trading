"""Phase 6 Universe Expansion & 10-Year Historical NSE Ingestion + Data Audit Script."""

from __future__ import annotations

import json
from pathlib import Path
from sqlalchemy import asc, func, select

import app  # OpenMP safe import order
from app.db.models import Exchange, HistoricalCandle, Stock
from app.db.session import SessionLocal
from app.market_data.ingestion import ingest_stock_history, seed_exchanges_and_instruments
from app.market_data.providers.yahoo_nse import EQUITY_ALIAS_MAP, YahooDelayedProvider


def main():
    db = SessionLocal()
    provider = YahooDelayedProvider()
    try:
        added = seed_exchanges_and_instruments(db)
        print(f"Seeded universe check: {added}")

        rows = db.execute(
            select(Stock, Exchange)
            .join(Exchange, Stock.exchange_id == Exchange.id)
            .where(Exchange.code == "NSE", Stock.is_active == True)  # noqa: E712
            .order_by(Stock.symbol.asc())
        ).all()

        audit_rows = []
        for stk, exch in rows:
            try:
                inserted, report = ingest_stock_history(
                    db=db,
                    stock=stk,
                    exchange_code="NSE",
                    timeframe="1d",
                    lookback_days=3650,
                    provider_name="yahoo_delayed",
                )
                cnt, min_ts, max_ts, avg_vol = db.execute(
                    select(
                        func.count(HistoricalCandle.timestamp),
                        func.min(HistoricalCandle.timestamp),
                        func.max(HistoricalCandle.timestamp),
                        func.avg(HistoricalCandle.volume),
                    ).where(
                        HistoricalCandle.stock_id == stk.id,
                        HistoricalCandle.timeframe == "1d",
                        HistoricalCandle.data_source == "yahoo_finance_delayed",
                    )
                ).one()
                last_close = db.execute(
                    select(HistoricalCandle.close)
                    .where(HistoricalCandle.stock_id == stk.id, HistoricalCandle.timeframe == "1d")
                    .order_by(asc(HistoricalCandle.timestamp))
                ).scalars().all()
                adv_cr = round(((float(avg_vol or 0) * float(last_close[-1] if last_close else 0)) / 1e7), 2)
                audit_rows.append(
                    {
                        "symbol": stk.symbol,
                        "yahoo_ticker": provider._to_yahoo_symbol(stk.symbol, "NSE"),
                        "alias_remapped": EQUITY_ALIAS_MAP.get(stk.symbol),
                        "instrument_type": stk.instrument_type,
                        "sector": stk.sector,
                        "cap_tier": stk.index_membership,
                        "candles_1d": int(cnt or 0),
                        "start_date": min_ts.date().isoformat() if min_ts else None,
                        "end_date": max_ts.date().isoformat() if max_ts else None,
                        "newly_inserted": inserted,
                        "missing_slots_detected": len(report.missing_timestamps),
                        "avg_turnover_cr": adv_cr,
                        "status": "OK" if (cnt or 0) >= 500 else "SHORT_HISTORY",
                    }
                )
                print(f"{stk.symbol:14s} | bars={int(cnt or 0):4d} | new={inserted:4d} | ADV=₹{adv_cr:.1f}Cr | {min_ts.date() if min_ts else 'N/A'} -> {max_ts.date() if max_ts else 'N/A'}")
            except Exception as exc:
                sym_label = stk.symbol
                db.rollback()
                audit_rows.append(
                    {
                        "symbol": sym_label,
                        "candles_1d": 0,
                        "status": f"FAILED: {exc}",
                    }
                )
                print(f"{sym_label:14s} | FAILED: {exc}")

        Path("/tmp/phase11_universe_audit.json").write_text(json.dumps(audit_rows, indent=2))
        print("Saved /tmp/phase11_universe_audit.json")
    finally:
        db.close()


if __name__ == "__main__":
    main()

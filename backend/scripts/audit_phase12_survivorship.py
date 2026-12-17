"""Phase 12 Step 2: Probe Yahoo Finance for Historical NSE Constituents & Persist Survivorship Audit."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import app  # noqa: E402, F401
from sqlalchemy import delete, func, select

from app.db.models import Exchange, HistoricalCandle, HistoricalConstituent, Stock
from app.db.session import SessionLocal
from app.quant.research.survivorship import (
    HISTORICAL_NSE_EVENTS,
    probe_yahoo_symbol_history,
    summarize_survivorship_status,
)


def main() -> None:
    print("== Phase 12 Survivorship & Historical Constituent Probe ==")
    probe_rows = []
    for spec in HISTORICAL_NSE_EVENTS:
        res = probe_yahoo_symbol_history(spec.symbol, period="10y")
        row = {
            "symbol": spec.symbol,
            "company_name": spec.company_name,
            "index_name": spec.index_name,
            "sector": spec.sector,
            "status": spec.status,
            "effective_from": spec.effective_from,
            "effective_to": spec.effective_to,
            "alias_or_successor": spec.alias_or_successor,
            "vendor_data_available": res["vendor_data_available"],
            "bars_available": res["bars_available"],
            "first_bar": res["first_bar"],
            "last_bar": res["last_bar"],
            "notes": spec.notes + (f" [Vendor: {res['first_bar']}..{res['last_bar']}]" if res["first_bar"] else f" [Vendor unavailable: {res['error']}]"),
        }
        probe_rows.append(row)
        print(f"  {spec.symbol:<12} {spec.status:<9} avail={str(res['vendor_data_available']):<5} bars={res['bars_available']:<5} range={res['first_bar']}..{res['last_bar']}")

    with SessionLocal() as db:
        # Clear only prior Phase 12 constituent audit table and insert fresh probe results
        db.execute(delete(HistoricalConstituent))
        for r in probe_rows:
            db.add(
                HistoricalConstituent(
                    symbol=r["symbol"],
                    company_name=r["company_name"],
                    index_name=r["index_name"],
                    sector=r["sector"],
                    status=r["status"],
                    effective_from=r["effective_from"],
                    effective_to=r["effective_to"],
                    alias_or_successor=r["alias_or_successor"],
                    vendor_data_available=r["vendor_data_available"],
                    bars_available=r["bars_available"],
                    notes=r["notes"][:400],
                )
            )
        db.commit()

        # Also inspect active DB equity history spans for partial-history / late-IPO audit
        stocks = (
            db.execute(
                select(Stock)
                .join(Exchange, Stock.exchange_id == Exchange.id)
                .where(Exchange.code == "NSE", Stock.instrument_type == "EQUITY", Stock.is_active == True)  # noqa: E712
                .order_by(Stock.symbol.asc())
            )
            .scalars()
            .all()
        )
        active_spans = {}
        for st in stocks:
            agg = db.execute(
                select(
                    func.count(HistoricalCandle.timestamp),
                    func.min(HistoricalCandle.timestamp),
                    func.max(HistoricalCandle.timestamp),
                ).where(HistoricalCandle.stock_id == st.id, HistoricalCandle.timeframe == "1d")
            ).one()
            cnt, mn, mx = agg
            active_spans[st.symbol] = (
                int(cnt or 0),
                mn.date().isoformat() if mn else None,
                mx.date().isoformat() if mx else None,
            )

    summary = summarize_survivorship_status(probe_rows, active_spans)
    out_payload = {"summary": summary, "events": probe_rows, "active_universe_spans": active_spans}
    with open("/tmp/phase12_survivorship_audit.json", "w") as f:
        json.dump(out_payload, f, indent=2)
    print("\nSummary:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

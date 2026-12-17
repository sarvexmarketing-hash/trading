"""Market-Wide NSE Stock Scanner Endpoint."""

from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.scanner.service import SCANNER_CATEGORIES, scan_nse_universe

router = APIRouter(prefix="/scanner", tags=["Market Scanner"])


@router.get("")
def get_market_scanner(
    category: Optional[str] = Query(default=None),
    sector: Optional[str] = Query(default=None),
    exchange: str = Query(default="NSE"),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    res = scan_nse_universe(db, category=category, sector=sector, exchange=exchange, limit=limit)
    res["available_categories"] = list(SCANNER_CATEGORIES)
    return res

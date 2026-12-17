"""News & Sentiment Intelligence Endpoints."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.news.service import get_news_intelligence, ingest_authorized_rss_news

router = APIRouter(prefix="/news", tags=["News & Sentiment"])


@router.get("")
def get_news(
    symbol: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    db: Session = Depends(get_db),
):
    return get_news_intelligence(db, symbol=symbol, limit=limit)


@router.post("/refresh-rss")
def refresh_rss_news(db: Session = Depends(get_db)):
    return ingest_authorized_rss_news(db)

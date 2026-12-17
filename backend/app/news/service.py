"""Module 5: News & Event Intelligence Service (Authorized RSS + Event Detection + Point-in-Time Guard)."""

from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
import re
from typing import Dict, List, Optional
import xml.etree.ElementTree as ET

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.logging import get_logger
from app.db.models import NewsArticle, SentimentScore, Stock
from app.market_data.calendar import UTC, normalize_utc
from app.ml.sentiment_model import FinancialSentimentAnalyzer

logger = get_logger(__name__)

# Authorized public Indian financial RSS feeds (clearly labeled 'RSS', never 'DEMO')
AUTHORIZED_RSS_FEEDS = [
    ("Economic Times Markets", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
    ("Economic Times Stocks", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
]

EVENT_PATTERNS = {
    "EARNINGS": re.compile(r"\b(q[1-4]|quarter|quarterly|results|profit|ebitda|revenue|earnings|eps|margin)\b", re.I),
    "CORPORATE_ACTION": re.compile(r"\b(dividend|split|bonus|buyback|merger|acquisition|demerger|rights issue)\b", re.I),
    "REGULATORY": re.compile(r"\b(sebi|rbi|regulator|penalty|investigation|approval|compliance|court)\b", re.I),
    "ORDER_WIN": re.compile(r"\b(order|contract|deal|award|backlog|project|mou)\b", re.I),
    "MACRO": re.compile(r"\b(gdp|inflation|cpi|repo|rate|fed|fiscal|rupee|fii|dii|nifty|sensex)\b", re.I),
}

DEMO_NEWS_ITEMS = [
    {
        "symbol": "RELIANCE",
        "title": "Reliance Retail and Jio Telecom expansion drives steady quarterly EBITDA margin growth",
        "summary": "Analysts highlight resilient telecom ARPU expansion and disciplined retail capex across metro and tier-2 markets.",
        "source": "Demo Market Wire",
        "category": "earnings",
        "hours_ago": 3,
    },
    {
        "symbol": "TCS",
        "title": "TCS wins multi-year cloud transformation order in European banking vertical",
        "summary": "Strong deal pipeline supports FY27 revenue visibility despite cautious discretionary IT spending.",
        "source": "Demo Market Wire",
        "category": "corporate",
        "hours_ago": 5,
    },
    {
        "symbol": "HDFCBANK",
        "title": "HDFC Bank deposit growth outpaces credit expansion as NIM stabilizes",
        "summary": "Improved liquidity coverage and steady retail asset quality support positive brokerage commentary.",
        "source": "Demo Market Wire",
        "category": "banking",
        "hours_ago": 7,
    },
    {
        "symbol": "TATAMOTORS",
        "title": "Tata Motors faces margin headwinds in overseas luxury unit amid softer European demand",
        "summary": "Brokerages note near-term wholesale volume slowdown and elevated input cost pressure.",
        "source": "Demo Market Wire",
        "category": "auto",
        "hours_ago": 9,
    },
    {
        "symbol": "INFY",
        "title": "Infosys raises lower end of constant-currency guidance after AI platform adoption surge",
        "summary": "Enterprise GenAI deployment deals accelerate across North American financial services clients.",
        "source": "Demo Market Wire",
        "category": "guidance",
        "hours_ago": 11,
    },
    {
        "symbol": "TATASTEEL",
        "title": "Tata Steel profitability pressured by weak global steel spreads and import competition",
        "summary": "Higher coking coal costs and sluggish export demand weigh on near-term earnings estimates.",
        "source": "Demo Market Wire",
        "category": "commodities",
        "hours_ago": 14,
    },
    {
        "symbol": "SUNPHARMA",
        "title": "Sun Pharma specialty dermatology portfolio posts robust US prescription growth",
        "summary": "Specialty segment margin expansion offsets pricing pressure in domestic generics.",
        "source": "Demo Market Wire",
        "category": "pharma",
        "hours_ago": 16,
    },
    {
        "symbol": "HAL",
        "title": "Hindustan Aeronautics secures defence manufacturing approval and record order backlog",
        "summary": "Multi-year indigenous aerospace contracts bolster long-term revenue visibility.",
        "source": "Demo Market Wire",
        "category": "defence",
        "hours_ago": 20,
    },
    {
        "symbol": "NIFTY50",
        "title": "RBI policy commentary signals balanced inflation outlook and steady liquidity support",
        "summary": "Macro stability and domestic institutional inflows underpin Indian equity benchmarks.",
        "source": "Demo Market Wire",
        "category": "macro",
        "hours_ago": 22,
    },
]


def classify_news_event(text: str) -> Dict[str, object]:
    matched_events = [evt for evt, pat in EVENT_PATTERNS.items() if pat.search(text)]
    primary_event = matched_events[0] if matched_events else "GENERAL"
    return {
        "event_type": primary_event,
        "is_earnings_event": "EARNINGS" in matched_events,
        "is_corporate_announcement": "CORPORATE_ACTION" in matched_events or "ORDER_WIN" in matched_events,
    }


def _map_stock_from_text(text: str, stocks: List[Stock]) -> Optional[Stock]:
    upper = text.upper()
    for stk in stocks:
        if re.search(rf"\b{re.escape(stk.symbol)}\b", upper):
            return stk
        short_name = stk.name.split()[0].upper()
        if len(short_name) >= 4 and re.search(rf"\b{re.escape(short_name)}\b", upper):
            return stk
    return None


def ingest_authorized_rss_news(db: Session, max_per_feed: int = 12) -> Dict[str, int]:
    """Ingest live financial news from authorized RSS feeds with strict timestamps & stock mapping."""
    analyzer = FinancialSentimentAnalyzer()
    stocks = db.execute(select(Stock).where(Stock.is_active == True)).scalars().all()  # noqa: E712
    inserted = 0
    errors = 0

    for source_name, feed_url in AUTHORIZED_RSS_FEEDS:
        try:
            resp = httpx.get(feed_url, timeout=6.0, follow_redirects=True)
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
            items = root.findall(".//item")[:max_per_feed]
            for item in items:
                title = (item.findtext("title") or "").strip()
                desc_txt = re.sub(r"<[^>]+>", "", (item.findtext("description") or "")).strip()
                link = (item.findtext("link") or "").strip()
                pub_raw = (item.findtext("pubDate") or "").strip()
                if not title or not link:
                    continue
                if db.execute(select(NewsArticle).where(NewsArticle.url == link)).scalar_one_or_none() is not None:
                    continue

                try:
                    pub_dt = normalize_utc(parsedate_to_datetime(pub_raw)) if pub_raw else datetime.now(UTC)
                except Exception:
                    pub_dt = datetime.now(UTC)

                full_txt = f"{title}. {desc_txt}"
                matched = _map_stock_from_text(full_txt, stocks)
                evt = classify_news_event(full_txt)
                art = NewsArticle(
                    title=title[:490],
                    summary=desc_txt[:1500] or title,
                    source=source_name,
                    url=link[:990],
                    published_at=pub_dt,
                    category=str(evt["event_type"]).lower(),
                    sector=matched.sector if matched else "Macro",
                    primary_stock_id=matched.id if matched else None,
                    is_verified_source=True,
                    data_label="RSS",
                )
                db.add(art)
                db.flush()

                res = analyzer.score_text(full_txt)
                db.add(
                    SentimentScore(
                        article_id=art.id,
                        stock_id=matched.id if matched else None,
                        model_name=res.model_name,
                        label=res.label,
                        positive_prob=res.positive_prob,
                        negative_prob=res.negative_prob,
                        neutral_prob=res.neutral_prob,
                        net_score=res.net_score,
                        impact_score=res.impact_score,
                    )
                )
                inserted += 1
        except Exception as exc:
            errors += 1
            logger.warning(f"RSS feed '{source_name}' ingestion failed: {exc}")

    if inserted > 0:
        db.commit()
    return {"inserted": inserted, "feed_errors": errors}


def seed_and_score_demo_news(db: Session) -> int:
    """Seed clearly marked DEMO news items and score with FinBERT/lexicon analyzer."""
    analyzer = FinancialSentimentAnalyzer()
    now = datetime.now(UTC)
    created = 0

    for idx, item in enumerate(DEMO_NEWS_ITEMS):
        url = f"demo://news/{item['symbol'].lower()}/{idx}"
        existing = db.execute(select(NewsArticle).where(NewsArticle.url == url)).scalar_one_or_none()
        if existing is not None:
            continue

        stock = db.execute(select(Stock).where(Stock.symbol == item["symbol"]).limit(1)).scalar_one_or_none()
        article = NewsArticle(
            title=item["title"],
            summary=item["summary"],
            source=item["source"],
            url=url,
            published_at=now - timedelta(hours=item["hours_ago"]),
            category=item["category"],
            sector=stock.sector if stock else "General",
            primary_stock_id=stock.id if stock else None,
            is_verified_source=False,
            data_label="DEMO",
        )
        db.add(article)
        db.flush()

        res = analyzer.score_text(f"{item['title']}. {item['summary']}")
        db.add(
            SentimentScore(
                article_id=article.id,
                stock_id=stock.id if stock else None,
                model_name=res.model_name,
                label=res.label,
                positive_prob=res.positive_prob,
                negative_prob=res.negative_prob,
                neutral_prob=res.neutral_prob,
                net_score=res.net_score,
                impact_score=res.impact_score,
            )
        )
        created += 1

    db.commit()
    return created


def get_point_in_time_sentiment(
    db: Session,
    stock_id: int,
    as_of: datetime,
    lookback_hours: int = 72,
) -> Dict[str, object]:
    """Strictly causal news sentiment: only considers articles with published_at <= as_of."""
    cutoff = as_of - timedelta(hours=lookback_hours)
    rows = db.execute(
        select(NewsArticle, SentimentScore)
        .join(SentimentScore, SentimentScore.article_id == NewsArticle.id)
        .where(
            NewsArticle.primary_stock_id == stock_id,
            NewsArticle.published_at <= as_of,
            NewsArticle.published_at >= cutoff,
        )
        .order_by(desc(NewsArticle.published_at))
    ).all()

    if not rows:
        return {"article_count": 0, "net_sentiment": 0.0, "has_earnings_event": False, "has_corporate_event": False}

    weights = [max(0.1, s.impact_score) for _, s in rows]
    weighted = sum(s.net_score * w for (_, s), w in zip(rows, weights)) / sum(weights)
    events = [classify_news_event(f"{a.title}. {a.summary}") for a, _ in rows]

    return {
        "article_count": len(rows),
        "net_sentiment": round(weighted, 4),
        "has_earnings_event": any(e["is_earnings_event"] for e in events),
        "has_corporate_event": any(e["is_corporate_announcement"] for e in events),
        "note": "Contextual risk/regime modifier only (never a standalone buy/sell instruction).",
    }


def get_news_intelligence(db: Session, symbol: str | None = None, limit: int = 30) -> Dict[str, object]:
    query = (
        select(NewsArticle, SentimentScore, Stock)
        .join(SentimentScore, SentimentScore.article_id == NewsArticle.id)
        .outerjoin(Stock, NewsArticle.primary_stock_id == Stock.id)
        .order_by(desc(NewsArticle.published_at))
        .limit(limit)
    )
    if symbol:
        query = query.where(Stock.symbol == symbol.upper())

    rows = db.execute(query).all()
    articles: List[dict] = []
    stock_agg: Dict[str, List[float]] = {}
    sector_agg: Dict[str, List[float]] = {}

    for art, sent, stk in rows:
        sym = stk.symbol if stk else "MARKET"
        sec = art.sector or (stk.sector if stk else "Macro")
        evt = classify_news_event(f"{art.title}. {art.summary}")
        stock_agg.setdefault(sym, []).append(sent.net_score)
        sector_agg.setdefault(sec, []).append(sent.net_score)
        articles.append(
            {
                "id": str(art.id),
                "symbol": sym,
                "sector": sec,
                "title": art.title,
                "summary": art.summary,
                "source": art.source,
                "published_at": art.published_at.isoformat(),
                "category": art.category,
                "event_type": evt["event_type"],
                "is_earnings_event": evt["is_earnings_event"],
                "is_corporate_announcement": evt["is_corporate_announcement"],
                "data_label": art.data_label,
                "sentiment_label": sent.label,
                "net_score": sent.net_score,
                "impact_score": sent.impact_score,
                "model_name": sent.model_name,
            }
        )

    stock_rankings = [
        {"symbol": sym, "avg_sentiment": round(sum(vals) / len(vals), 3), "articles": len(vals)}
        for sym, vals in stock_agg.items()
    ]
    most_positive = sorted(stock_rankings, key=lambda x: x["avg_sentiment"], reverse=True)[:5]
    most_negative = sorted(stock_rankings, key=lambda x: x["avg_sentiment"])[:5]
    sector_sentiment = [
        {"sector": sec, "avg_sentiment": round(sum(vals) / len(vals), 3), "articles": len(vals)}
        for sec, vals in sector_agg.items()
    ]
    high_impact = sorted(articles, key=lambda x: x["impact_score"], reverse=True)[:5]

    return {
        "articles": articles,
        "most_positive_stocks": most_positive,
        "most_negative_stocks": most_negative,
        "high_impact_news": high_impact,
        "sector_sentiment": sector_sentiment,
    }

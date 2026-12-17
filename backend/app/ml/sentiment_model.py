"""Model D: Financial Sentiment Analysis (FinBERT with calibrated financial lexicon fallback)."""

from dataclasses import dataclass
import math
import re
from typing import Dict, List

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)

BULLISH_TERMS: Dict[str, float] = {
    "surge": 0.8, "surged": 0.8, "beat": 0.75, "beats": 0.75, "outperform": 0.75,
    "upgrade": 0.7, "upgraded": 0.7, "rally": 0.7, "growth": 0.55, "profit": 0.55,
    "expansion": 0.6, "record": 0.6, "strong": 0.55, "bullish": 0.8, "buy": 0.5,
    "dividend": 0.45, "order": 0.45, "win": 0.5, "momentum": 0.45, "breakout": 0.65,
    "recovery": 0.55, "guidance": 0.35, "margin": 0.3, "approval": 0.6, "acquisition": 0.4,
    "accumulate": 0.55, "robust": 0.6, "resilient": 0.5,
}

BEARISH_TERMS: Dict[str, float] = {
    "slump": 0.8, "plunge": 0.85, "miss": 0.75, "missed": 0.75, "downgrade": 0.8,
    "downgraded": 0.8, "loss": 0.65, "losses": 0.7, "decline": 0.6, "weak": 0.6,
    "bearish": 0.8, "sell": 0.5, "warning": 0.7, "probe": 0.65, "penalty": 0.7,
    "default": 0.85, "headwind": 0.6, "headwinds": 0.6, "pressure": 0.45, "cut": 0.55,
    "slowdown": 0.65, "fraud": 0.9, "investigation": 0.7, "recall": 0.65, "debt": 0.4,
    "inflation": 0.35, "volatility": 0.3, "risk": 0.25, "layoff": 0.6, "layoffs": 0.6,
}

HIGH_IMPACT_KEYWORDS = {
    "rbi", "sebi", "earnings", "quarterly", "results", "guidance", "merger",
    "acquisition", "gdp", "inflation", "rate", "fed", "dividend", "buyback",
    "investigation", "order", "capex", "ipo", "regulator",
}


@dataclass
class SentimentResult:
    label: str  # positive | negative | neutral
    positive_prob: float
    negative_prob: float
    neutral_prob: float
    net_score: float  # [-1.0, 1.0]
    impact_score: float  # [0.0, 1.0]
    model_name: str


class FinancialSentimentAnalyzer:
    """Supports HuggingFace ProsusAI/finbert when enabled, or deterministic financial lexicon scorer."""

    def __init__(self) -> None:
        self._hf_pipeline = None
        self.model_name = "finbert-lexicon-v1"
        settings = get_settings()
        if settings.ENABLE_FINBERT_HF:
            try:
                from transformers import pipeline  # type: ignore

                self._hf_pipeline = pipeline(
                    "sentiment-analysis",
                    model="ProsusAI/finbert",
                    top_k=None,
                )
                self.model_name = "ProsusAI/finbert"
            except Exception as exc:
                logger.warning(f"FinBERT HF load skipped, using lexicon fallback: {exc}")

    def score_text(self, text: str) -> SentimentResult:
        if self._hf_pipeline is not None:
            try:
                outputs = self._hf_pipeline(text[:512])[0]
                probs = {item["label"].lower(): float(item["score"]) for item in outputs}
                p_pos = probs.get("positive", 0.0)
                p_neg = probs.get("negative", 0.0)
                p_neu = probs.get("neutral", 0.0)
                label = max(probs, key=probs.get)
                impact = self._estimate_impact(text, abs(p_pos - p_neg))
                return SentimentResult(
                    label=label,
                    positive_prob=round(p_pos, 4),
                    negative_prob=round(p_neg, 4),
                    neutral_prob=round(p_neu, 4),
                    net_score=round(p_pos - p_neg, 4),
                    impact_score=round(impact, 4),
                    model_name=self.model_name,
                )
            except Exception:
                pass

        tokens = re.findall(r"[a-z]+", text.lower())
        pos_score = sum(BULLISH_TERMS.get(tok, 0.0) for tok in tokens)
        neg_score = sum(BEARISH_TERMS.get(tok, 0.0) for tok in tokens)

        # Softmax over positive, negative, neutral logits
        raw_pos = 0.2 + pos_score * 1.4
        raw_neg = 0.2 + neg_score * 1.4
        raw_neu = 1.0 + 0.15 * abs(pos_score - neg_score)
        exps = [math.exp(raw_pos), math.exp(raw_neg), math.exp(raw_neu)]
        total = sum(exps)
        p_pos, p_neg, p_neu = exps[0] / total, exps[1] / total, exps[2] / total

        if p_pos >= p_neg and p_pos >= p_neu:
            label = "positive"
        elif p_neg >= p_pos and p_neg >= p_neu:
            label = "negative"
        else:
            label = "neutral"

        net = p_pos - p_neg
        impact = self._estimate_impact(text, abs(net))
        return SentimentResult(
            label=label,
            positive_prob=round(p_pos, 4),
            negative_prob=round(p_neg, 4),
            neutral_prob=round(p_neu, 4),
            net_score=round(net, 4),
            impact_score=round(impact, 4),
            model_name=self.model_name,
        )

    def _estimate_impact(self, text: str, polarity_strength: float) -> float:
        tokens = set(re.findall(r"[a-z]+", text.lower()))
        kw_hits = len(tokens.intersection(HIGH_IMPACT_KEYWORDS))
        base = 0.25 + min(0.45, kw_hits * 0.15) + 0.35 * min(1.0, polarity_strength * 1.4)
        return float(min(1.0, max(0.05, base)))

    def aggregate_stock_sentiment(self, scores: List[SentimentResult]) -> Dict[str, float]:
        if not scores:
            return {"net_sentiment": 0.0, "impact_weighted_sentiment": 0.0, "prob_up_adj": 0.5}
        weights = [max(0.1, s.impact_score) for s in scores]
        weighted = sum(s.net_score * w for s, w in zip(scores, weights)) / sum(weights)
        mean_net = sum(s.net_score for s in scores) / len(scores)
        prob_adj = 0.5 + 0.15 * weighted  # Bounded modest prior shift
        return {
            "net_sentiment": round(mean_net, 4),
            "impact_weighted_sentiment": round(weighted, 4),
            "prob_up_adj": round(min(0.75, max(0.25, prob_adj)), 4),
        }

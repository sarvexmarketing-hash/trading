"use client";

import React, { useEffect, useState } from "react";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import { Search } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST, formatNum, formatPct } from "@/lib/format";
import { CandlePoint } from "@/lib/types";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { StockChart } from "@/components/charts/StockChart";
import { Badge, Button, Card, CardHeader, FreshnessBadge } from "@/components/ui/primitives";

const TIMEFRAMES = ["5m", "15m", "30m", "1h", "1d", "1wk"];
const HORIZONS = ["15m", "1h", "1d", "5d", "10d"];

export default function StockAnalysisPage() {
  const params = useParams<{ symbol: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();

  const symbol = (params?.symbol || "RELIANCE").toUpperCase();
  const exchange = (searchParams.get("exchange") || "NSE").toUpperCase();

  const [querySymbol, setQuerySymbol] = useState(symbol);
  const [timeframe, setTimeframe] = useState("1d");
  const [horizon, setHorizon] = useState("1d");
  const [showBB, setShowBB] = useState(false);

  const [detail, setDetail] = useState<any>(null);
  const [candles, setCandles] = useState<CandlePoint[]>([]);
  const [prediction, setPrediction] = useState<any>(null);
  const [news, setNews] = useState<any[]>([]);
  const [loadingPred, setLoadingPred] = useState(false);

  useEffect(() => {
    setQuerySymbol(symbol);
    apiFetch<any>(`/stocks/${symbol}?exchange=${exchange}`).then(setDetail).catch(console.error);
    apiFetch<{ articles: any[] }>(`/news?symbol=${symbol}&limit=6`)
      .then((res) => setNews(res.articles))
      .catch(console.error);
  }, [symbol, exchange]);

  useEffect(() => {
    apiFetch<{ candles: CandlePoint[] }>(`/stocks/${symbol}/candles?exchange=${exchange}&timeframe=${timeframe}&limit=260`)
      .then((res) => setCandles(res.candles))
      .catch(console.error);
  }, [symbol, exchange, timeframe]);

  useEffect(() => {
    setLoadingPred(true);
    apiFetch<any>(`/predictions/${symbol}?exchange=${exchange}&horizon=${horizon}`)
      .then(setPrediction)
      .catch(console.error)
      .finally(() => setLoadingPred(false));
  }, [symbol, exchange, horizon]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    if (querySymbol.trim()) {
      router.push(`/stocks/${querySymbol.trim().toUpperCase()}?exchange=${exchange}`);
    }
  };

  const snap = detail?.snapshot;
  const ind = prediction?.indicators;

  return (
    <TerminalShell
      marketStatus={snap?.market_status || "CLOSED"}
      dataFreshness={snap?.data_freshness || "DEMO"}
    >
      <div className="space-y-5">
        {/* Header + Stock Search */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2.5">
              <h1 className="text-xl font-bold text-white">{symbol}</h1>
              <Badge variant="neutral">{exchange}</Badge>
              <Badge variant="accent">{detail?.sector || "Equities"}</Badge>
              {snap && <FreshnessBadge freshness={snap.data_freshness} />}
            </div>
            <p className="mt-0.5 text-xs text-terminal-muted">{detail?.name || "Loading instrument..."}</p>
          </div>

          <form onSubmit={handleSearch} className="flex items-center gap-2">
            <div className="relative">
              <Search className="absolute left-2.5 top-2 h-3.5 w-3.5 text-terminal-muted" />
              <input
                value={querySymbol}
                onChange={(e) => setQuerySymbol(e.target.value)}
                placeholder="Jump to symbol (e.g. TCS)..."
                className="rounded-md border border-terminal-border bg-terminal-surface pl-8 pr-3 py-1.5 text-xs text-white focus:border-blue-500 focus:outline-none"
              />
            </div>
            <Button type="submit" variant="secondary">Load</Button>
          </form>
        </div>

        {/* Price KPI Strip */}
        {snap && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Reference Price</div>
              <div className="mt-1 font-mono text-lg font-bold text-white">{formatINR(snap.last_price)}</div>
              <div className={`font-mono text-xs ${snap.change >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                {snap.change >= 0 ? "+" : ""}{formatNum(snap.change)} ({formatPct(snap.change_pct)})
              </div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">AI Forecast ({horizon})</div>
              <div className="mt-1 font-mono text-lg font-bold text-white">
                {prediction ? formatINR(prediction.forecast_price_mid) : "—"}
              </div>
              <div className="font-mono text-xs text-blue-400">
                P(Up): {prediction ? `${(prediction.prob_up * 100).toFixed(1)}%` : "—"}
              </div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Forecast Band</div>
              <div className="mt-1 font-mono text-sm font-semibold text-white">
                {prediction
                  ? `${formatINR(prediction.forecast_price_low, 0)} – ${formatINR(prediction.forecast_price_high, 0)}`
                  : "—"}
              </div>
              <div className="text-[11px] text-terminal-muted">Confidence: {prediction?.confidence_flag || "—"}</div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Support / Resistance</div>
              <div className="mt-1 font-mono text-sm font-semibold text-white">
                {ind?.levels?.support_level ? formatINR(ind.levels.support_level, 0) : "—"} /{" "}
                {ind?.levels?.resistance_level ? formatINR(ind.levels.resistance_level, 0) : "—"}
              </div>
              <div className="text-[11px] text-terminal-muted">Causal 20/50-bar bounds</div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Volatility (HV20 / ATR)</div>
              <div className="mt-1 font-mono text-sm font-semibold text-white">
                {ind?.volatility?.hist_volatility_20 ? `${ind.volatility.hist_volatility_20.toFixed(1)}%` : "—"}
              </div>
              <div className="font-mono text-[11px] text-terminal-muted">
                ATR(14): {ind?.volatility?.atr_14 ? formatINR(ind.volatility.atr_14) : "—"}
              </div>
            </Card>
          </div>
        )}

        {/* Interactive TradingView Lightweight Chart */}
        <Card>
          <CardHeader
            title="Interactive Price & Technical Overlay Chart"
            subtitle={`OHLCV + Volume + SMA20/SMA50 (${timeframe})`}
            action={
              <div className="flex flex-wrap items-center gap-2">
                <button
                  onClick={() => setShowBB(!showBB)}
                  className={`rounded border px-2 py-1 text-[11px] ${
                    showBB
                      ? "border-blue-500/50 bg-blue-600/20 text-blue-400"
                      : "border-terminal-border text-terminal-muted"
                  }`}
                >
                  Bollinger Bands
                </button>
                <div className="flex rounded border border-terminal-border bg-terminal-bg p-0.5">
                  {TIMEFRAMES.map((tf) => (
                    <button
                      key={tf}
                      onClick={() => setTimeframe(tf)}
                      className={`rounded px-2 py-0.5 font-mono text-[11px] ${
                        timeframe === tf ? "bg-blue-600 text-white" : "text-terminal-muted hover:text-white"
                      }`}
                    >
                      {tf}
                    </button>
                  ))}
                </div>
              </div>
            }
          />
          <div className="p-2">
            <StockChart candles={candles} showSMA={true} showBB={showBB} />
          </div>
        </Card>

        {/* AI Explanation + Model Component Breakdown + Indicators */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <Card className="lg:col-span-2">
            <CardHeader
              title="Multi-Model AI Prediction Breakdown"
              subtitle="Calibrated ensemble explanation & regime detection"
              action={
                <div className="flex gap-1">
                  {HORIZONS.map((h) => (
                    <button
                      key={h}
                      onClick={() => setHorizon(h)}
                      className={`rounded px-2 py-0.5 font-mono text-[11px] ${
                        horizon === h ? "bg-blue-600 text-white" : "bg-terminal-elevated text-terminal-muted"
                      }`}
                    >
                      {h}
                    </button>
                  ))}
                </div>
              }
            />
            <div className="p-4 space-y-4">
              {loadingPred ? (
                <div className="text-xs text-terminal-muted">Computing multi-model ensemble inference...</div>
              ) : prediction ? (
                <>
                  <div className="rounded border border-terminal-border bg-terminal-elevated/50 p-3 text-xs leading-relaxed text-terminal-text">
                    {prediction.explanation}
                  </div>
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    {["xgboost", "lstm", "transformer", "baseline"].map((mKey) => {
                      const comp = prediction.component_outputs?.[mKey];
                      if (!comp) return null;
                      return (
                        <div key={mKey} className="rounded border border-terminal-border p-3">
                          <div className="text-[10px] uppercase tracking-wider text-terminal-muted">{mKey}</div>
                          <div className="mt-1 font-mono text-sm font-semibold text-white">
                            P(up) {(comp.prob_up * 100).toFixed(1)}%
                          </div>
                          <div className="font-mono text-[11px] text-terminal-muted">
                            Exp {(comp.expected_return * 100).toFixed(2)}% · Wt {(comp.weight * 100).toFixed(0)}%
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </>
              ) : null}
            </div>
          </Card>

          <Card>
            <CardHeader title="Technical Indicators Snapshot" subtitle="Causal indicators at latest bar" />
            <div className="p-4 space-y-2.5 text-xs font-mono">
              <div className="flex justify-between"><span className="text-terminal-muted">RSI (14)</span><span>{ind?.momentum?.rsi_14?.toFixed(2) ?? "—"}</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">MACD / Signal</span><span>{ind?.momentum?.macd?.toFixed(2) ?? "—"} / {ind?.momentum?.macd_signal?.toFixed(2) ?? "—"}</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">Stochastic %K</span><span>{ind?.momentum?.stoch_k?.toFixed(2) ?? "—"}</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">ROC (10)</span><span>{ind?.momentum?.roc_10?.toFixed(2) ?? "—"}%</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">SMA 20 / 50</span><span>{formatNum(ind?.trend?.sma_20)} / {formatNum(ind?.trend?.sma_50)}</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">EMA 9 / 20</span><span>{formatNum(ind?.trend?.ema_9)} / {formatNum(ind?.trend?.ema_20)}</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">Trend Strength</span><span>{ind?.trend?.trend_strength?.toFixed(1) ?? "—"}</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">Relative Volume</span><span>{ind?.volume?.relative_volume?.toFixed(2) ?? "—"}x</span></div>
              <div className="flex justify-between"><span className="text-terminal-muted">VWAP</span><span>{formatINR(ind?.volume?.vwap)}</span></div>
            </div>
          </Card>
        </div>

        {/* Historical Predictions + Stock News */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="Historical Prediction Log" subtitle="Actual outcomes tracked only after horizon maturity" />
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                  <tr>
                    <th className="px-3 py-2">Issued</th>
                    <th className="px-3 py-2">Horizon</th>
                    <th className="px-3 py-2">Dir / Prob</th>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2 text-right">Actual Ret</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-terminal-border font-mono">
                  {(prediction?.historical_predictions || []).slice(0, 6).map((hp: any) => (
                    <tr key={hp.id}>
                      <td className="px-3 py-2 text-[11px]">{formatIST(hp.prediction_timestamp)}</td>
                      <td className="px-3 py-2">{hp.horizon}</td>
                      <td className="px-3 py-2">{hp.predicted_direction} ({(hp.prob_up * 100).toFixed(0)}%)</td>
                      <td className="px-3 py-2">
                        <Badge variant={hp.is_matured ? (hp.was_direction_correct ? "bull" : "bear") : "neutral"}>
                          {hp.is_matured ? (hp.was_direction_correct ? "HIT" : "MISS") : "PENDING"}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 text-right">
                        {hp.actual_return_pct !== null ? formatPct(hp.actual_return_pct) : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>

          <Card>
            <CardHeader title="FinBERT Financial News Sentiment" subtitle={`Headlines mapped to ${symbol}`} />
            <div className="divide-y divide-terminal-border">
              {news.length > 0 ? (
                news.map((n) => (
                  <div key={n.id} className="p-3.5">
                    <div className="flex items-center justify-between text-[10px]">
                      <span className="text-terminal-muted">{n.source} · {n.data_label}</span>
                      <Badge variant={n.sentiment_label === "positive" ? "bull" : n.sentiment_label === "negative" ? "bear" : "neutral"}>
                        {n.sentiment_label.toUpperCase()} ({n.net_score})
                      </Badge>
                    </div>
                    <div className="mt-1 text-xs font-medium text-white">{n.title}</div>
                    <p className="mt-0.5 text-[11px] text-terminal-muted">{n.summary}</p>
                  </div>
                ))
              ) : (
                <div className="p-6 text-center text-xs text-terminal-muted">No recent news articles mapped to {symbol}.</div>
              )}
            </div>
          </Card>
        </div>
      </div>
    </TerminalShell>
  );
}

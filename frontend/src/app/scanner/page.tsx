"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { formatINR, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Card, FreshnessBadge } from "@/components/ui/primitives";

const CATEGORY_LABELS: Record<string, string> = {
  ALL: "All Scanned Stocks",
  STRONG_BULLISH_MOMENTUM: "Strong Bullish Momentum",
  STRONG_BEARISH_MOMENTUM: "Strong Bearish Momentum",
  UNUSUAL_VOLUME: "Unusual Volume",
  BREAKOUT_CANDIDATE: "Breakout Candidates",
  BREAKDOWN_CANDIDATE: "Breakdown Candidates",
  TREND_REVERSAL: "Trend Reversals",
  HIGH_VOLATILITY: "High Volatility",
  LOW_VOLATILITY: "Low Volatility",
  MA_CROSSOVER: "MA Crossovers",
};

export default function ScannerPage() {
  const [data, setData] = useState<any>(null);
  const [reliability, setReliability] = useState<any>(null);
  const [category, setCategory] = useState("ALL");
  const [sector, setSector] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    const params = new URLSearchParams({ exchange: "NSE", limit: "50" });
    if (category !== "ALL") params.set("category", category);
    if (sector.trim()) params.set("sector", sector.trim());

    Promise.all([
      apiFetch<any>(`/scanner?${params.toString()}`),
      apiFetch<any>("/market/reliability"),
    ])
      .then(([scanRes, relRes]) => {
        setData(scanRes);
        setReliability(relRes);
      })
      .catch((err) => setError(err?.message || "Failed to load scanner data."))
      .finally(() => setLoading(false));
  }, [category, sector]);

  const items = data?.items || [];

  return (
    <TerminalShell
      marketStatus={reliability?.market_session_nse || "CLOSED"}
      dataFreshness={items[0]?.data_freshness || "DELAYED"}
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">NSE Market-Wide Quantitative Scanner</h1>
            <p className="text-xs text-terminal-muted">
              Ranks NSE equities using causal momentum, unusual volume, breakouts, reversals, volatility & MA crossovers
            </p>
          </div>
          <div className="flex items-center gap-2">
            <input
              value={sector}
              onChange={(e) => setSector(e.target.value)}
              placeholder="Filter sector (e.g. Banking, IT)..."
              className="rounded-md border border-terminal-border bg-terminal-surface px-3 py-1.5 text-xs text-white placeholder:text-terminal-muted"
            />
          </div>
        </div>

        {error && (
          <Card className="border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{error}</Card>
        )}

        {/* Category Pill Strip */}
        <div className="flex flex-wrap gap-1.5">
          {Object.entries(CATEGORY_LABELS).map(([key, label]) => {
            const count = key === "ALL" ? data?.scanned_count : data?.category_counts?.[key];
            return (
              <button
                key={key}
                onClick={() => setCategory(key)}
                className={`rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors ${
                  category === key
                    ? "border-blue-500 bg-blue-600/20 text-blue-400"
                    : "border-terminal-border bg-terminal-surface text-terminal-muted hover:text-white"
                }`}
              >
                {label} {count !== undefined ? `(${count})` : ""}
              </button>
            );
          })}
        </div>

        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-terminal-border bg-terminal-elevated/60 text-[11px] uppercase tracking-wider text-terminal-muted">
                <tr>
                  <th className="px-3 py-3">Symbol</th>
                  <th className="px-3 py-3 text-right">Close</th>
                  <th className="px-3 py-3 text-right">1D %</th>
                  <th className="px-3 py-3 text-right">RSI(14)</th>
                  <th className="px-3 py-3 text-right">Rel Vol</th>
                  <th className="px-3 py-3 text-right">HV20 %</th>
                  <th className="px-3 py-3 text-right">Rank Score</th>
                  <th className="px-3 py-3">Detected Signals</th>
                  <th className="px-3 py-3 text-center">Freshness</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-terminal-border font-mono">
                {loading ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-8 text-center font-sans text-terminal-muted">
                      Scanning NSE equities & computing causal indicators...
                    </td>
                  </tr>
                ) : items.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="px-4 py-8 text-center font-sans text-terminal-muted">
                      No stocks matched the selected scanner filter.
                    </td>
                  </tr>
                ) : (
                  items.map((item: any) => (
                    <tr key={item.symbol} className="hover:bg-terminal-elevated/40">
                      <td className="px-3 py-2.5 font-sans">
                        <Link href={`/stocks/${item.symbol}`} className="font-semibold text-white hover:text-blue-400">
                          {item.symbol}
                        </Link>
                        <div className="text-[10px] text-terminal-muted">{item.sector}</div>
                      </td>
                      <td className="px-3 py-2.5 text-right text-white">{formatINR(item.close)}</td>
                      <td className={`px-3 py-2.5 text-right ${item.change_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                        {formatPct(item.change_pct)}
                      </td>
                      <td className="px-3 py-2.5 text-right">{item.rsi_14}</td>
                      <td className={`px-3 py-2.5 text-right ${item.relative_volume >= 1.75 ? "text-amber-400 font-bold" : "text-terminal-muted"}`}>
                        {item.relative_volume}x
                      </td>
                      <td className="px-3 py-2.5 text-right">{item.hist_volatility_20}%</td>
                      <td className={`px-3 py-2.5 text-right font-bold ${item.composite_score >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                        {item.composite_score > 0 ? `+${item.composite_score}` : item.composite_score}
                      </td>
                      <td className="px-3 py-2.5 font-sans">
                        <div className="flex flex-wrap gap-1">
                          {(item.tags || []).slice(0, 3).map((t: string) => (
                            <Badge
                              key={t}
                              variant={
                                t.includes("BULLISH") || t === "BREAKOUT_CANDIDATE"
                                  ? "bull"
                                  : t.includes("BEARISH") || t === "BREAKDOWN_CANDIDATE"
                                  ? "bear"
                                  : "accent"
                              }
                            >
                              {t.replaceAll("_", " ")}
                            </Badge>
                          ))}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-center">
                        <FreshnessBadge freshness={item.data_freshness} />
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </TerminalShell>
  );
}

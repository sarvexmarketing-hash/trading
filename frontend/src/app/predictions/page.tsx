"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Card, FreshnessBadge } from "@/components/ui/primitives";

const HORIZONS = [
  { key: "15m", label: "Next 15m" },
  { key: "1h", label: "Next 1h" },
  { key: "1d", label: "Next Session" },
  { key: "5d", label: "5 Sessions" },
  { key: "10d", label: "10 Sessions" },
];

export default function PredictionsPage() {
  const [horizon, setHorizon] = useState("1d");
  const [items, setItems] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    apiFetch<{ predictions: any[] }>(`/predictions/market?horizon=${horizon}&limit=12`)
      .then((res) => setItems(res.predictions))
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [horizon]);

  return (
    <TerminalShell dataFreshness={items[0]?.data_freshness || "DEMO"}>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">AI Multi-Model Predictions</h1>
            <p className="text-xs text-terminal-muted">
              Calibrated directional probabilities & expected return bands (XGBoost + GRU/LSTM + Temporal Transformer + FinBERT + Baselines)
            </p>
          </div>
          <div className="flex items-center gap-1 rounded-md border border-terminal-border bg-terminal-surface p-1">
            {HORIZONS.map((h) => (
              <button
                key={h.key}
                onClick={() => setHorizon(h.key)}
                className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  horizon === h.key
                    ? "bg-blue-600 text-white"
                    : "text-terminal-muted hover:text-white"
                }`}
              >
                {h.label}
              </button>
            ))}
          </div>
        </div>

        {loading ? (
          <Card className="p-8 text-center text-xs text-terminal-muted">
            Running calibrated ensemble predictions for horizon {horizon}...
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
            {items.map((p) => (
              <Card key={p.prediction_id || p.symbol} className="p-4 flex flex-col justify-between space-y-3">
                <div>
                  <div className="flex items-start justify-between">
                    <div>
                      <Link href={`/stocks/${p.symbol}`} className="text-sm font-bold text-white hover:text-blue-400">
                        {p.symbol}
                      </Link>
                      <div className="text-[11px] text-terminal-muted">{p.name} · {p.sector}</div>
                    </div>
                    <Badge
                      variant={
                        p.predicted_direction === "UP"
                          ? "bull"
                          : p.predicted_direction === "DOWN"
                          ? "bear"
                          : "neutral"
                      }
                    >
                      {p.predicted_direction} ({(p.prob_up * 100).toFixed(1)}%)
                    </Badge>
                  </div>

                  <div className="mt-3 grid grid-cols-3 gap-2 rounded border border-terminal-border bg-terminal-elevated/50 p-2.5 font-mono text-xs">
                    <div>
                      <div className="text-[10px] text-terminal-muted">Ref Price</div>
                      <div className="text-white">{formatINR(p.reference_price)}</div>
                    </div>
                    <div>
                      <div className="text-[10px] text-terminal-muted">Exp Range</div>
                      <div className="text-white">
                        {formatPct(p.expected_return_low_pct, false)}..{formatPct(p.expected_return_high_pct)}
                      </div>
                    </div>
                    <div>
                      <div className="text-[10px] text-terminal-muted">Agreement</div>
                      <div className="text-blue-400">{(p.model_agreement * 100).toFixed(0)}%</div>
                    </div>
                  </div>

                  <p className="mt-2.5 text-[11px] leading-relaxed text-terminal-muted">
                    {p.explanation}
                  </p>
                </div>

                <div className="flex items-center justify-between border-t border-terminal-border pt-2.5 text-[10px] text-terminal-muted">
                  <span>{formatIST(p.prediction_timestamp)}</span>
                  <div className="flex items-center gap-1.5">
                    <Badge variant={p.confidence_flag === "LOW_CONFIDENCE" ? "warn" : "neutral"}>
                      {p.confidence_flag}
                    </Badge>
                    <FreshnessBadge freshness={p.data_freshness} />
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </div>
    </TerminalShell>
  );
}

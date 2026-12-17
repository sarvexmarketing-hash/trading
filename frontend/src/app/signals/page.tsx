"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST, formatPct } from "@/lib/format";
import { TradingSignalItem } from "@/lib/types";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Button, Card, FreshnessBadge, SignalBadge } from "@/components/ui/primitives";

const QUICK_SYMBOLS = ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "TATAMOTORS", "HAL", "NIFTY50"];

export default function SignalsPage() {
  const [horizon, setHorizon] = useState("1d");
  const [signals, setSignals] = useState<TradingSignalItem[]>([]);
  const [selectedSymbol, setSelectedSymbol] = useState("RELIANCE");
  const [generating, setGenerating] = useState(false);

  const loadSignals = () => {
    apiFetch<{ signals: TradingSignalItem[] }>(`/signals?horizon=${horizon}&limit=25`)
      .then((res) => setSignals(res.signals))
      .catch(console.error);
  };

  useEffect(() => {
    loadSignals();
  }, [horizon]);

  const handleGenerate = async () => {
    setGenerating(true);
    try {
      await apiFetch(`/signals/generate/${selectedSymbol}?horizon=${horizon}`, { method: "POST" });
      loadSignals();
    } catch (e) {
      console.error(e);
    } finally {
      setGenerating(false);
    }
  };

  return (
    <TerminalShell dataFreshness={signals[0]?.data_freshness || "DEMO"}>
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">AI Trading Signals</h1>
            <p className="text-xs text-terminal-muted">
              5-tier risk-gated signals with entry zones, ATR stop losses, dual targets, and model agreement
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedSymbol}
              onChange={(e) => setSelectedSymbol(e.target.value)}
              className="rounded-md border border-terminal-border bg-terminal-surface px-2.5 py-1.5 text-xs text-white"
            >
              {QUICK_SYMBOLS.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <select
              value={horizon}
              onChange={(e) => setHorizon(e.target.value)}
              className="rounded-md border border-terminal-border bg-terminal-surface px-2.5 py-1.5 text-xs text-white"
            >
              <option value="15m">15m</option>
              <option value="1h">1h</option>
              <option value="1d">Next Session (1d)</option>
              <option value="5d">5 Sessions</option>
              <option value="10d">10 Sessions</option>
            </select>
            <Button onClick={handleGenerate} disabled={generating}>
              {generating ? "Generating..." : "Generate Signal"}
            </Button>
          </div>
        </div>

        <div className="space-y-3">
          {signals.length === 0 ? (
            <Card className="p-8 text-center text-xs text-terminal-muted">
              No trading signals stored for {horizon} yet. Click &ldquo;Generate Signal&rdquo; above to compute one.
            </Card>
          ) : (
            signals.map((sig, idx) => (
              <Card key={sig.signal_id || idx} className="p-4">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex items-center gap-2.5">
                      <Link href={`/stocks/${sig.symbol}`} className="text-base font-bold text-white hover:text-blue-400">
                        {sig.symbol}
                      </Link>
                      <SignalBadge classification={sig.classification} />
                      <Badge variant={sig.risk_approved ? "bull" : "bear"}>
                        {sig.risk_approved ? "RISK APPROVED" : "RISK VETOED"}
                      </Badge>
                      <FreshnessBadge freshness={sig.data_freshness} />
                    </div>
                    <div className="mt-1 text-[11px] text-terminal-muted">
                      Horizon: <span className="font-mono text-white">{sig.horizon}</span> · Issued:{" "}
                      {formatIST(sig.prediction_timestamp)} · Volatility: {sig.volatility_level}
                    </div>
                  </div>
                  <div className="text-right font-mono">
                    <div className="text-xs text-terminal-muted">Prob. Positive Return</div>
                    <div className="text-base font-bold text-blue-400">
                      {(sig.prob_positive_return * 100).toFixed(1)}%
                    </div>
                  </div>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2.5 rounded border border-terminal-border bg-terminal-elevated/50 p-3 font-mono text-xs sm:grid-cols-6">
                  <div>
                    <div className="text-[10px] text-terminal-muted">Ref Price</div>
                    <div className="text-white">{formatINR(sig.reference_price)}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-terminal-muted">Entry Zone</div>
                    <div className="text-white">
                      {formatNumOrINR(sig.entry_zone[0])} – {formatNumOrINR(sig.entry_zone[1])}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-terminal-muted">Stop Loss (ATR)</div>
                    <div className="text-red-400">{formatINR(sig.stop_loss)}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-terminal-muted">Target 1 / Target 2</div>
                    <div className="text-emerald-400">
                      {formatINR(sig.target_1, 0)} / {formatINR(sig.target_2, 0)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[10px] text-terminal-muted">Risk / Reward</div>
                    <div className="text-white">1 : {sig.risk_reward_ratio}</div>
                  </div>
                  <div>
                    <div className="text-[10px] text-terminal-muted">Exp. Return Band</div>
                    <div className="text-white">
                      {formatPct(sig.expected_return_range_pct[0], false)}..{formatPct(sig.expected_return_range_pct[1])}
                    </div>
                  </div>
                </div>

                <p className="mt-2.5 text-xs leading-relaxed text-terminal-muted">{sig.explanation}</p>
                {sig.risk_rejection_reason && (
                  <p className="mt-1.5 text-xs font-medium text-red-400">
                    Risk Gate Notice: {sig.risk_rejection_reason}
                  </p>
                )}
              </Card>
            ))
          )}
        </div>
      </div>
    </TerminalShell>
  );
}

function formatNumOrINR(v: number) {
  return `₹${v.toFixed(1)}`;
}

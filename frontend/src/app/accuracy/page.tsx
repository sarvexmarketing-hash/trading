"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Button, Card, CardHeader, FreshnessBadge } from "@/components/ui/primitives";

export default function AccuracyDashboardPage() {
  const [data, setData] = useState<any>(null);
  const [wfSymbol, setWfSymbol] = useState("RELIANCE");
  const [wfHorizon, setWfHorizon] = useState("1d");
  const [wfResult, setWfResult] = useState<any>(null);
  const [runningWf, setRunningWf] = useState(false);
  const [wfError, setWfError] = useState<string | null>(null);

  const loadDashboard = () => {
    apiFetch<any>("/models/accuracy-dashboard").then(setData).catch(console.error);
  };

  useEffect(() => {
    loadDashboard();
  }, []);

  const runWalkForward = async () => {
    setRunningWf(true);
    setWfError(null);
    try {
      const res = await apiFetch<any>("/models/walk-forward", {
        method: "POST",
        body: JSON.stringify({ symbol: wfSymbol, timeframe: "1d", horizon: wfHorizon, n_folds: 3 }),
      });
      setWfResult(res);
    } catch (err: any) {
      setWfError(err.message);
    } finally {
      setRunningWf(false);
    }
  };

  const s = data?.summary;

  return (
    <TerminalShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">Historical Accuracy & Validation Dashboard</h1>
            <p className="text-xs text-terminal-muted">
              Realized accuracy strictly excludes immature predictions · Walk-forward OOS validation vs statistical baselines
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              value={wfSymbol}
              onChange={(e) => setWfSymbol(e.target.value)}
              className="rounded border border-terminal-border bg-terminal-surface px-2.5 py-1.5 text-xs text-white"
            >
              {["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "SBIN", "NIFTY50"].map((sym) => (
                <option key={sym} value={sym}>{sym}</option>
              ))}
            </select>
            <select
              value={wfHorizon}
              onChange={(e) => setWfHorizon(e.target.value)}
              className="rounded border border-terminal-border bg-terminal-surface px-2.5 py-1.5 text-xs text-white"
            >
              <option value="1d">1d Horizon</option>
              <option value="5d">5d Horizon</option>
              <option value="10d">10d Horizon</option>
            </select>
            <Button onClick={runWalkForward} disabled={runningWf}>
              {runningWf ? "Validating..." : "Run Walk-Forward Validation"}
            </Button>
          </div>
        </div>

        {/* Top Matured Accuracy KPIs */}
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <Card className="p-3.5">
            <div className="text-[10px] uppercase text-terminal-muted">Matured Accuracy</div>
            <div className="mt-1 font-mono text-xl font-bold text-white">
              {s?.overall_accuracy_pct !== null && s?.overall_accuracy_pct !== undefined
                ? `${s.overall_accuracy_pct}%`
                : "Pending"}
            </div>
            <div className="text-[11px] text-terminal-muted">
              {s?.matured_count ?? 0} matured · {s?.pending_excluded_count ?? 0} excluded
            </div>
          </Card>
          <Card className="p-3.5">
            <div className="text-[10px] uppercase text-terminal-muted">Bullish Success Rate</div>
            <div className="mt-1 font-mono text-xl font-bold text-emerald-400">
              {s?.bullish_success_rate_pct !== null && s?.bullish_success_rate_pct !== undefined
                ? `${s.bullish_success_rate_pct}%`
                : "—"}
            </div>
            <div className="text-[11px] text-terminal-muted">{s?.bullish_count ?? 0} UP forecasts</div>
          </Card>
          <Card className="p-3.5">
            <div className="text-[10px] uppercase text-terminal-muted">Bearish Success Rate</div>
            <div className="mt-1 font-mono text-xl font-bold text-red-400">
              {s?.bearish_success_rate_pct !== null && s?.bearish_success_rate_pct !== undefined
                ? `${s.bearish_success_rate_pct}%`
                : "—"}
            </div>
            <div className="text-[11px] text-terminal-muted">{s?.bearish_count ?? 0} DOWN forecasts</div>
          </Card>
          <Card className="p-3.5">
            <div className="text-[10px] uppercase text-terminal-muted">Return Error (MAE)</div>
            <div className="mt-1 font-mono text-xl font-bold text-white">
              {s?.mae_pct !== null && s?.mae_pct !== undefined ? `${s.mae_pct}%` : "—"}
            </div>
          </Card>
          <Card className="p-3.5">
            <div className="text-[10px] uppercase text-terminal-muted">Return Error (RMSE)</div>
            <div className="mt-1 font-mono text-xl font-bold text-white">
              {s?.rmse_pct !== null && s?.rmse_pct !== undefined ? `${s.rmse_pct}%` : "—"}
            </div>
          </Card>
        </div>

        {wfError && (
          <Card className="border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">{wfError}</Card>
        )}

        {/* Walk-Forward Live Validation Result */}
        {wfResult && (
          <Card>
            <CardHeader
              title={`Walk-Forward OOS Evaluation: ${wfResult.symbol} (${wfResult.horizon})`}
              subtitle={`Source: ${wfResult.data_source} · Real Data: ${wfResult.is_real_market_data ? "YES" : "NO (DEMO)"} · OOS Samples: ${wfResult.oos_evaluated_samples} · Base Rate UP: ${(wfResult.oos_positive_base_rate * 100).toFixed(1)}%`}
            />
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                  <tr>
                    <th className="px-3 py-2">Model</th>
                    <th className="px-3 py-2 text-right">Dir Acc</th>
                    <th className="px-3 py-2 text-right">F1</th>
                    <th className="px-3 py-2 text-right">Brier</th>
                    <th className="px-3 py-2 text-right">ECE</th>
                    <th className="px-3 py-2 text-right">MAE</th>
                    <th className="px-3 py-2 text-right">OOS Net Ret</th>
                    <th className="px-3 py-2 text-center">vs Baselines</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-terminal-border font-mono">
                  {Object.entries(wfResult.models).map(([name, m]: [string, any]) => (
                    <tr key={name}>
                      <td className="px-3 py-2 font-sans font-semibold text-white">{name}</td>
                      <td className="px-3 py-2 text-right">{(m.directional_accuracy * 100).toFixed(1)}%</td>
                      <td className="px-3 py-2 text-right">{m.f1_score}</td>
                      <td className="px-3 py-2 text-right">{m.brier_score}</td>
                      <td className="px-3 py-2 text-right">{m.ece}</td>
                      <td className="px-3 py-2 text-right">{(m.mae * 100).toFixed(2)}%</td>
                      <td className={`px-3 py-2 text-right ${m.oos_net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                        {formatPct(m.oos_net_return_pct)}
                      </td>
                      <td className="px-3 py-2 text-center">
                        <Badge variant={m.beats_baselines ? "bull" : "neutral"}>
                          {m.beats_baselines ? "OUTPERFORMS" : "AT/BELOW BASELINE"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}

        {/* Confidence Calibration & Regime Breakdown */}
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <Card>
            <CardHeader title="Confidence Calibration (Matured Predictions)" subtitle="Average predicted P(up) vs empirical win rate" />
            <div className="h-64 p-4">
              {data?.confidence_calibration?.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.confidence_calibration}>
                    <CartesianGrid stroke="#1e2633" strokeDasharray="3 3" />
                    <XAxis dataKey="bucket" stroke="#8b95a5" fontSize={11} />
                    <YAxis stroke="#8b95a5" fontSize={11} domain={[0, 100]} />
                    <Tooltip contentStyle={{ backgroundColor: "#0d1117", borderColor: "#1e2633", fontSize: "11px" }} />
                    <Bar dataKey="avg_predicted_prob_pct" name="Predicted Prob %" fill="#3b82f6" />
                    <Bar dataKey="actual_up_rate_pct" name="Actual UP %" fill="#10b981" />
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="flex h-full items-center justify-center text-xs text-terminal-muted">
                  Awaiting matured predictions to populate calibration buckets.
                </div>
              )}
            </div>
          </Card>

          <Card>
            <CardHeader title="Performance by Market Regime" subtitle="Matured directional accuracy grouped by Transformer regime" />
            <div className="p-4 space-y-3">
              {data?.performance_by_regime?.length > 0 ? (
                data.performance_by_regime.map((r: any) => (
                  <div key={r.regime} className="flex items-center justify-between rounded border border-terminal-border p-3 text-xs">
                    <div>
                      <div className="font-semibold text-white">{r.regime}</div>
                      <div className="text-[11px] text-terminal-muted">{r.matured_count} matured predictions</div>
                    </div>
                    <div className="font-mono text-base font-bold text-blue-400">{r.accuracy_pct}%</div>
                  </div>
                ))
              ) : (
                <div className="py-12 text-center text-xs text-terminal-muted">
                  No matured regime-tagged predictions yet.
                </div>
              )}
            </div>
          </Card>
        </div>

        {/* Prediction History */}
        <Card>
          <CardHeader title="Prediction History & Maturity Status" />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                <tr>
                  <th className="px-3 py-2">Symbol</th>
                  <th className="px-3 py-2">Horizon</th>
                  <th className="px-3 py-2">Issued</th>
                  <th className="px-3 py-2">Dir / P(up)</th>
                  <th className="px-3 py-2">Regime</th>
                  <th className="px-3 py-2">Freshness</th>
                  <th className="px-3 py-2 text-right">Actual Ret</th>
                  <th className="px-3 py-2 text-center">Maturity</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-terminal-border font-mono">
                {(data?.prediction_history || []).map((p: any) => (
                  <tr key={p.id}>
                    <td className="px-3 py-2 font-sans font-semibold text-white">
                      <Link href={`/stocks/${p.symbol}`} className="hover:text-blue-400">{p.symbol}</Link>
                    </td>
                    <td className="px-3 py-2">{p.horizon}</td>
                    <td className="px-3 py-2 text-[11px]">{formatIST(p.prediction_timestamp)}</td>
                    <td className="px-3 py-2">{p.predicted_direction} ({(p.prob_up * 100).toFixed(1)}%)</td>
                    <td className="px-3 py-2 text-[11px]">{p.regime}</td>
                    <td className="px-3 py-2"><FreshnessBadge freshness={p.data_freshness} /></td>
                    <td className="px-3 py-2 text-right">
                      {p.actual_return_pct !== null ? formatPct(p.actual_return_pct) : "—"}
                    </td>
                    <td className="px-3 py-2 text-center">
                      <Badge variant={p.is_matured ? (p.was_direction_correct ? "bull" : "bear") : "neutral"}>
                        {p.is_matured ? (p.was_direction_correct ? "MATURED · HIT" : "MATURED · MISS") : "PENDING"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      </div>
    </TerminalShell>
  );
}

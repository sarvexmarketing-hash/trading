"use client";

import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import { formatIST, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Button, Card, CardHeader } from "@/components/ui/primitives";

export default function ModelsPerformancePage() {
  const [data, setData] = useState<any>(null);
  const [ledger, setLedger] = useState<any>(null);
  const [evaluating, setEvaluating] = useState(false);

  const loadPerf = () => {
    apiFetch<any>("/models/performance").then(setData).catch(console.error);
    apiFetch<any>("/models/ledger?limit=25").then(setLedger).catch(() => {});
  };

  useEffect(() => {
    loadPerf();
  }, []);

  const handleEvaluateMaturity = async () => {
    setEvaluating(true);
    try {
      await apiFetch("/models/evaluate-maturity", { method: "POST" });
      loadPerf();
    } finally {
      setEvaluating(false);
    }
  };

  return (
    <TerminalShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">AI Model Performance & Drift Center</h1>
            <p className="text-xs text-terminal-muted">
              Out-of-sample evaluation vs statistical baselines, probability calibration (ECE/Brier), and PSI feature drift
            </p>
          </div>
          <Button onClick={handleEvaluateMaturity} disabled={evaluating}>
            {evaluating ? "Evaluating..." : "Grade Matured Predictions"}
          </Button>
        </div>

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Card className="p-4">
            <div className="text-[10px] uppercase text-terminal-muted">Matured Prediction Accuracy</div>
            <div className="mt-1 font-mono text-2xl font-bold text-white">
              {data?.matured_summary?.realized_directional_accuracy_pct !== null &&
              data?.matured_summary?.realized_directional_accuracy_pct !== undefined
                ? `${data.matured_summary.realized_directional_accuracy_pct}%`
                : "Pending Maturity"}
            </div>
            <div className="mt-1 text-[11px] text-terminal-muted">
              Strictly computed only on matured forecasts
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-[10px] uppercase text-terminal-muted">Matured Forecasts</div>
            <div className="mt-1 font-mono text-2xl font-bold text-emerald-400">
              {data?.matured_summary?.matured_count ?? 0}
            </div>
          </Card>
          <Card className="p-4">
            <div className="text-[10px] uppercase text-terminal-muted">Pending (Not Scored)</div>
            <div className="mt-1 font-mono text-2xl font-bold text-blue-400">
              {data?.matured_summary?.pending_count ?? 0}
            </div>
          </Card>
        </div>

        <Card>
          <CardHeader title="Registered Model Versions (Validation vs Out-of-Sample Test)" />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                <tr>
                  <th className="px-3 py-2.5">Model / Family</th>
                  <th className="px-3 py-2.5">Version</th>
                  <th className="px-3 py-2.5">Horizon</th>
                  <th className="px-3 py-2.5 text-right">OOS Dir Acc</th>
                  <th className="px-3 py-2.5 text-right">ROC-AUC</th>
                  <th className="px-3 py-2.5 text-right">Brier / ECE</th>
                  <th className="px-3 py-2.5 text-right">Drift (RSI PSI)</th>
                  <th className="px-3 py-2.5 text-center">vs Baseline</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-terminal-border font-mono">
                {(data?.models || []).map((m: any, i: number) => (
                  <tr key={i}>
                    <td className="px-3 py-2.5 font-sans">
                      <div className="font-semibold text-white">{m.model_name}</div>
                      <div className="text-[10px] uppercase text-terminal-muted">{m.family}</div>
                    </td>
                    <td className="px-3 py-2.5 text-[11px]">{m.version}</td>
                    <td className="px-3 py-2.5">{m.horizon}</td>
                    <td className="px-3 py-2.5 text-right">
                      {m.oos_metrics?.directional_accuracy !== undefined
                        ? `${(m.oos_metrics.directional_accuracy * 100).toFixed(1)}%`
                        : "—"}
                    </td>
                    <td className="px-3 py-2.5 text-right">{m.oos_metrics?.roc_auc ?? "—"}</td>
                    <td className="px-3 py-2.5 text-right">
                      {m.oos_metrics?.brier_score ?? "—"} / {m.oos_metrics?.ece ?? "—"}
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <span className={(m.drift_metrics?.rsi_psi ?? 0) > 0.25 ? "text-amber-400" : "text-emerald-400"}>
                        {m.drift_metrics?.rsi_psi ?? 0}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-center">
                      <Badge variant={m.beats_baseline ? "bull" : "warn"}>
                        {m.beats_baseline ? "BEATS BASELINE" : "BELOW BASELINE"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        <Card>
          <CardHeader title="Historical Predictions vs Actual Outcomes" />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                <tr>
                  <th className="px-3 py-2">Symbol</th>
                  <th className="px-3 py-2">Horizon</th>
                  <th className="px-3 py-2">Issued</th>
                  <th className="px-3 py-2">Pred Dir</th>
                  <th className="px-3 py-2 text-right">P(Up)</th>
                  <th className="px-3 py-2 text-right">Actual Ret</th>
                  <th className="px-3 py-2 text-center">Outcome</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-terminal-border font-mono">
                {(data?.recent_predictions || []).slice(0, 15).map((p: any) => (
                  <tr key={p.id}>
                    <td className="px-3 py-2 font-sans font-semibold text-white">{p.symbol}</td>
                    <td className="px-3 py-2">{p.horizon}</td>
                    <td className="px-3 py-2 text-[11px]">{formatIST(p.prediction_timestamp)}</td>
                    <td className="px-3 py-2">{p.predicted_direction}</td>
                    <td className="px-3 py-2 text-right">{(p.prob_up * 100).toFixed(1)}%</td>
                    <td className="px-3 py-2 text-right">
                      {p.actual_return_pct !== null ? formatPct(p.actual_return_pct) : "—"}
                    </td>
                    <td className="px-3 py-2 text-center">
                      <Badge variant={p.is_matured ? (p.was_direction_correct ? "bull" : "bear") : "neutral"}>
                        {p.is_matured ? (p.was_direction_correct ? "CORRECT" : "INCORRECT") : "PENDING"}
                      </Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>

        {/* Immutable Prediction Event Ledger */}
        {ledger && (
          <Card>
            <CardHeader
              title="Immutable Prediction Event Ledger & Outcome Monitoring"
              subtitle={`Total: ${ledger.summary.total_ledger_records} · Matured: ${ledger.summary.matured_count} · Pending: ${ledger.summary.pending_immature_count} · NO_TRADE: ${ledger.summary.no_trade_count} · Brier: ${ledger.summary.brier_score ?? "—"} · MAE: ${ledger.summary.mae_pct ?? "—"}%`}
            />
            {ledger.summary.degraded_models?.length > 0 && (
              <div className="mx-4 mt-3 rounded border border-red-500/40 bg-red-500/10 p-3 text-xs text-red-300">
                Model Degradation Alert:{" "}
                {ledger.summary.degraded_models
                  .map((d: any) => `${d.model_version} (${d.accuracy_pct}% acc, Brier ${d.brier_score})`)
                  .join(", ")}
              </div>
            )}
            <div className="overflow-x-auto p-0 pt-2">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                  <tr>
                    <th className="px-3 py-2">Symbol</th>
                    <th className="px-3 py-2">Regime / Sector</th>
                    <th className="px-3 py-2">Source</th>
                    <th className="px-3 py-2">Horizon</th>
                    <th className="px-3 py-2">Pred / P(Up)</th>
                    <th className="px-3 py-2">NO_TRADE</th>
                    <th className="px-3 py-2 text-center">Outcome</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-terminal-border font-mono">
                  {(ledger.entries || []).slice(0, 15).map((row: any) => (
                    <tr key={row.ledger_id}>
                      <td className="px-3 py-2 font-sans font-semibold text-white">{row.symbol}</td>
                      <td className="px-3 py-2 font-sans text-[11px] text-terminal-muted">
                        {row.regime} · {row.sector}
                      </td>
                      <td className="px-3 py-2 text-[11px]">{row.data_source} ({row.data_freshness})</td>
                      <td className="px-3 py-2">{row.horizon}</td>
                      <td className="px-3 py-2">
                        {row.predicted_direction} ({(row.prob_up * 100).toFixed(1)}%)
                      </td>
                      <td className="px-3 py-2">
                        <Badge variant={row.no_trade_status ? "warn" : "neutral"}>
                          {row.no_trade_status ? "NO_TRADE" : "ACTIVE"}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 text-center">
                        <Badge variant={row.is_matured ? (row.was_direction_correct ? "bull" : "bear") : "neutral"}>
                          {row.is_matured ? `${row.actual_return_pct}%` : "PENDING"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}
      </div>
    </TerminalShell>
  );
}

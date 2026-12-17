"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Button, Card, CardHeader } from "@/components/ui/primitives";

const PREF_LABELS: [string, string][] = [
  ["on_paper_trade", "New Paper Trade Executions"],
  ["on_order_rejection", "Order Rejections"],
  ["on_stop_loss_target", "Stop-Loss & Target Triggers"],
  ["on_risk_breach", "Daily Loss / Drawdown / Risk Violations"],
  ["on_stale_data", "Stale Market Data Warnings"],
  ["on_provider_outage", "Market Data Provider Outages"],
  ["on_model_degradation", "Model Degradation Alerts"],
];

export default function AlertsHealthPage() {
  const [alerts, setAlerts] = useState<any[]>([]);
  const [prefs, setPrefs] = useState<any>(null);
  const [health, setHealth] = useState<any>(null);
  const [authError, setAuthError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const loadAll = () => {
    apiFetch<any>("/market/reliability").then(setHealth).catch(() => {});
    apiFetch<{ alerts: any[] }>("/alerts?limit=60")
      .then((r) => {
        setAlerts(r.alerts);
        setAuthError(null);
      })
      .catch((err) => setAuthError(err.message));
    apiFetch<any>("/alerts/preferences").then(setPrefs).catch(() => {});
  };

  useEffect(() => {
    loadAll();
  }, []);

  const markAllRead = async () => {
    await apiFetch("/alerts/read", { method: "POST" }).catch(() => {});
    loadAll();
  };

  const togglePref = async (key: string) => {
    if (!prefs) return;
    const next = { ...prefs, [key]: !prefs[key] };
    setPrefs(next);
    setSaving(true);
    try {
      await apiFetch("/alerts/preferences", {
        method: "PUT",
        body: JSON.stringify(next),
      });
    } finally {
      setSaving(false);
    }
  };

  return (
    <TerminalShell marketStatus={health?.market_session_nse || "CLOSED"}>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">Institutional Alerts & Market Data Health</h1>
            <p className="text-xs text-terminal-muted">
              Execution alerts, risk threshold breaches, model degradation warnings, and live provider reliability
            </p>
          </div>
          {!authError && (
            <Button onClick={markAllRead} variant="secondary">
              Mark All Read
            </Button>
          )}
        </div>

        {/* Provider Health Table */}
        <Card>
          <CardHeader
            title="Market Data Provider Health Monitor"
            subtitle={`NSE Session: ${health?.market_session_nse || "—"} · BSE Session: ${health?.market_session_bse || "—"}`}
          />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                <tr>
                  <th className="px-4 py-2">Provider</th>
                  <th className="px-4 py-2">Status</th>
                  <th className="px-4 py-2 text-right">Requests / Failures</th>
                  <th className="px-4 py-2 text-right">Avg Latency</th>
                  <th className="px-4 py-2">Last Success / Error</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-terminal-border font-mono">
                {(health?.providers || []).map((p: any) => (
                  <tr key={p.provider_name}>
                    <td className="px-4 py-2.5 font-sans font-semibold text-white">{p.provider_name}</td>
                    <td className="px-4 py-2.5">
                      <Badge variant={p.status === "HEALTHY" ? "bull" : p.status === "UNAVAILABLE" ? "bear" : "warn"}>
                        {p.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-2.5 text-right">
                      {p.total_requests} / <span className={p.total_failures > 0 ? "text-red-400" : ""}>{p.total_failures}</span>
                    </td>
                    <td className="px-4 py-2.5 text-right">{p.avg_latency_ms} ms</td>
                    <td className="px-4 py-2.5 font-sans text-[11px] text-terminal-muted">
                      {p.last_error ? <span className="text-red-400">{p.last_error}</span> : p.last_success_at ? formatIST(p.last_success_at) : "—"}
                    </td>
                  </tr>
                ))}
                {(health?.providers || []).length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-6 text-center font-sans text-terminal-muted">
                      No provider telemetry recorded in current worker process yet.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>

        {authError ? (
          <Card className="p-6 text-xs text-terminal-muted">
            {authError}. Please <Link href="/login" className="text-blue-400 underline">Sign In</Link> to inspect alerts and preferences.
          </Card>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
            {/* Notification Preferences */}
            <Card>
              <CardHeader title="Notification Preferences" subtitle={saving ? "Saving..." : "Server-persisted rules"} />
              <div className="divide-y divide-terminal-border p-4 text-xs">
                {PREF_LABELS.map(([key, label]) => (
                  <label key={key} className="flex cursor-pointer items-center justify-between py-2.5">
                    <span className="text-terminal-text">{label}</span>
                    <input
                      type="checkbox"
                      checked={Boolean(prefs?.[key])}
                      onChange={() => togglePref(key)}
                      className="h-4 w-4 accent-blue-500"
                    />
                  </label>
                ))}
              </div>
            </Card>

            {/* Alert History */}
            <Card className="lg:col-span-2">
              <CardHeader title="Alert History" subtitle="Trades, vetoes, stop-losses, stale feeds & model degradation" />
              <div className="divide-y divide-terminal-border">
                {alerts.map((a) => (
                  <div key={a.id} className={`flex items-start justify-between gap-3 px-4 py-3 text-xs ${a.is_read ? "opacity-65" : ""}`}>
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant={a.severity === "CRITICAL" ? "bear" : a.severity === "WARNING" ? "warn" : "bull"}>
                          {a.alert_type}
                        </Badge>
                        {a.symbol && <span className="font-mono font-semibold text-white">{a.symbol}</span>}
                        <span className="font-medium text-white">{a.title}</span>
                      </div>
                      <div className="text-[11px] text-terminal-muted">{a.message}</div>
                    </div>
                    <div className="shrink-0 font-mono text-[10px] text-terminal-muted">{formatIST(a.created_at)}</div>
                  </div>
                ))}
                {alerts.length === 0 && (
                  <div className="p-6 text-center text-xs text-terminal-muted">No alerts recorded yet.</div>
                )}
              </div>
            </Card>
          </div>
        )}
      </div>
    </TerminalShell>
  );
}

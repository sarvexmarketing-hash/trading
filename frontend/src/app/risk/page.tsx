"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Card, CardHeader } from "@/components/ui/primitives";

export default function RiskAnalyticsPage() {
  const [risk, setRisk] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<any>("/risk/analytics")
      .then(setRisk)
      .catch((err) => setError(err.message));
  }, []);

  return (
    <TerminalShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">Independent Risk & Regime Safety Monitor</h1>
            <p className="text-xs text-terminal-muted">
              Hard exposure limits, consecutive-loss guard, Phase 9 regime safety gates & logged risk vetoes
            </p>
          </div>
          {risk && (
            <div className="flex items-center gap-2">
              <Badge variant={risk.policy.disable_low_vol_signals ? "warn" : "neutral"}>
                LOW_VOL ML: {risk.policy.disable_low_vol_signals ? "DISABLED" : "ENABLED"}
              </Badge>
              <Badge variant={risk.policy.disable_midcap_signals ? "warn" : "neutral"}>
                MIDCAP ML: {risk.policy.disable_midcap_signals ? "DISABLED" : "ENABLED"}
              </Badge>
              <Badge variant={risk.circuit_breaker_active ? "bear" : "bull"}>
                CIRCUIT BREAKER: {risk.circuit_breaker_active ? "TRIGGERED" : "ARMED / NORMAL"}
              </Badge>
            </div>
          )}
        </div>

        {error ? (
          <Card className="p-6 text-xs text-terminal-muted">
            {error}. Please <Link href="/login" className="text-blue-400 underline">Sign In</Link> to inspect risk analytics.
          </Card>
        ) : risk ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Portfolio Exposure</div>
                <div className="mt-1 font-mono text-xl font-bold text-white">{risk.exposure_pct}%</div>
                <div className="text-[11px] text-terminal-muted">Max Cap: {risk.max_total_exposure_pct}%</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Current Drawdown</div>
                <div className="mt-1 font-mono text-xl font-bold text-amber-400">{risk.current_drawdown_pct}%</div>
                <div className="text-[11px] text-terminal-muted">Max Allowed: {risk.max_drawdown_pct}%</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Consecutive Losses</div>
                <div className="mt-1 font-mono text-xl font-bold text-white">{risk.consecutive_losses}</div>
                <div className="text-[11px] text-terminal-muted">Pause Guard: {risk.max_consecutive_losses}</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Max Risk / Trade</div>
                <div className="mt-1 font-mono text-xl font-bold text-white">{risk.policy.max_risk_per_trade_pct}%</div>
                <div className="text-[11px] text-terminal-muted">ATR Mult: {risk.policy.atr_stop_multiplier}x</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Min Risk/Reward Gate</div>
                <div className="mt-1 font-mono text-xl font-bold text-blue-400">1 : {risk.policy.min_risk_reward}</div>
                <div className="text-[11px] text-terminal-muted">Max Corr Pos: {risk.policy.max_correlated_positions}</div>
              </Card>
            </div>

            <Card>
              <CardHeader title="Sector Concentration Monitor" />
              <div className="p-4 space-y-3">
                {risk.sector_concentration.length === 0 ? (
                  <div className="text-xs text-terminal-muted">No open sector exposure currently held.</div>
                ) : (
                  risk.sector_concentration.map((sec: any) => (
                    <div key={sec.sector} className="space-y-1">
                      <div className="flex justify-between text-xs">
                        <span className="font-medium text-white">{sec.sector}</span>
                        <span className="font-mono text-terminal-muted">
                          {formatINR(sec.value_inr)} ({sec.allocation_pct}% / {sec.limit_pct}% cap)
                        </span>
                      </div>
                      <div className="h-2 w-full rounded bg-terminal-elevated overflow-hidden">
                        <div
                          className={`h-full ${sec.allocation_pct > sec.limit_pct ? "bg-red-500" : "bg-blue-500"}`}
                          style={{ width: `${Math.min(100, (sec.allocation_pct / sec.limit_pct) * 100)}%` }}
                        />
                      </div>
                    </div>
                  ))
                )}
              </div>
            </Card>

            <Card>
              <CardHeader title="Risk Veto & Regime Safety Audit Log" subtitle="Immutable server-enforced trade/signal rejections" />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-4 py-2">Time</th>
                      <th className="px-4 py-2">Symbol</th>
                      <th className="px-4 py-2">Event Type</th>
                      <th className="px-4 py-2">Rejection Reason</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {(risk.recent_risk_events || []).map((ev: any) => (
                      <tr key={ev.id}>
                        <td className="px-4 py-2 font-mono text-[11px] text-terminal-muted">{formatIST(ev.created_at)}</td>
                        <td className="px-4 py-2 font-semibold text-white">{ev.symbol}</td>
                        <td className="px-4 py-2">
                          <Badge variant="bear">{ev.event_type}</Badge>
                        </td>
                        <td className="px-4 py-2 text-terminal-text">{ev.reason}</td>
                      </tr>
                    ))}
                    {(risk.recent_risk_events || []).length === 0 && (
                      <tr>
                        <td colSpan={4} className="px-4 py-6 text-center text-terminal-muted">
                          No risk vetoes logged yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        ) : (
          <Card className="p-8 text-center text-xs text-terminal-muted">Loading risk analytics...</Card>
        )}
      </div>
    </TerminalShell>
  );
}

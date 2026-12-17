"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Button, Card, CardHeader } from "@/components/ui/primitives";

export default function SettingsPage() {
  const [form, setForm] = useState<any>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);
  const [errMsg, setErrMsg] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<any>("/settings/risk")
      .then(setForm)
      .catch((err) => setErrMsg(err.message));
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavedMsg(null);
    setErrMsg(null);
    try {
      const updated = await apiFetch<any>("/settings/risk", {
        method: "PUT",
        body: JSON.stringify(form),
      });
      setForm(updated);
      setSavedMsg("Risk management policy updated & audit logged.");
    } catch (err: any) {
      setErrMsg(err.message);
    }
  };

  return (
    <TerminalShell>
      <div className="max-w-2xl space-y-5">
        <div>
          <h1 className="text-lg font-semibold text-white">Risk & Execution Settings</h1>
          <p className="text-xs text-terminal-muted">
            Configure hard portfolio constraints enforced independently of ML predictions
          </p>
        </div>

        {errMsg && !form ? (
          <Card className="p-6 text-xs text-terminal-muted">
            {errMsg}. Please <Link href="/login" className="text-blue-400 underline">Sign In</Link> to manage risk settings.
          </Card>
        ) : form ? (
          <Card>
            <CardHeader title="Portfolio Risk Policy Parameters" />
            <form onSubmit={handleSave} className="p-4 space-y-4 text-xs">
              <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
                {[
                  ["max_risk_per_trade_pct", "Max Risk Per Trade (%)"],
                  ["max_position_pct", "Max Single Position (%)"],
                  ["max_total_exposure_pct", "Max Total Exposure (%)"],
                  ["max_daily_loss_pct", "Max Daily Loss (%)"],
                  ["max_drawdown_pct", "Max Portfolio Drawdown (%)"],
                  ["min_risk_reward", "Min Risk/Reward Ratio"],
                  ["max_sector_concentration_pct", "Max Sector Concentration (%)"],
                  ["atr_stop_multiplier", "ATR Stop Multiplier"],
                  ["max_consecutive_losses", "Max Consecutive Losses Guard"],
                  ["max_correlated_positions", "Max Correlated Positions (>=0.80)"],
                ].map(([key, label]) => (
                  <div key={key}>
                    <label className="block text-[11px] text-terminal-muted mb-1">{label}</label>
                    <input
                      type="number"
                      step={key.startsWith("max_c") ? "1" : "0.1"}
                      value={form[key] ?? 0}
                      onChange={(e) => setForm({ ...form, [key]: Number(e.target.value) })}
                      className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
                    />
                  </div>
                ))}
              </div>

              <div className="space-y-2">
                <div className="flex items-center justify-between rounded border border-terminal-border bg-terminal-elevated/50 p-3">
                  <div>
                    <div className="font-medium text-white">Disable Active ML in LOW_VOLATILITY Regime</div>
                    <div className="text-[11px] text-terminal-muted">Preserves Phase 9 audit safety gate against low-volatility signal noise</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={Boolean(form.disable_low_vol_signals)}
                    onChange={(e) => setForm({ ...form, disable_low_vol_signals: e.target.checked })}
                    className="h-4 w-4 accent-amber-500"
                  />
                </div>
                <div className="flex items-center justify-between rounded border border-terminal-border bg-terminal-elevated/50 p-3">
                  <div>
                    <div className="font-medium text-white">Disable Active ML on MIDCAP Cohort</div>
                    <div className="text-[11px] text-terminal-muted">Blocks unvalidated mid-cap entries until separate out-of-sample validation</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={Boolean(form.disable_midcap_signals)}
                    onChange={(e) => setForm({ ...form, disable_midcap_signals: e.target.checked })}
                    className="h-4 w-4 accent-amber-500"
                  />
                </div>
                <div className="flex items-center justify-between rounded border border-terminal-border bg-terminal-elevated/50 p-3">
                  <div>
                    <div className="font-medium text-white">Emergency Circuit Breaker</div>
                    <div className="text-[11px] text-terminal-muted">Immediately halts all new BUY signals and paper orders</div>
                  </div>
                  <input
                    type="checkbox"
                    checked={Boolean(form.circuit_breaker_active)}
                    onChange={(e) => setForm({ ...form, circuit_breaker_active: e.target.checked })}
                    className="h-4 w-4 accent-red-500"
                  />
                </div>
              </div>

              {savedMsg && <p className="text-emerald-400">{savedMsg}</p>}
              {errMsg && <p className="text-red-400">{errMsg}</p>}

              <Button type="submit">Save Risk Policy</Button>
            </form>
          </Card>
        ) : (
          <Card className="p-6 text-xs text-terminal-muted">Loading settings...</Card>
        )}
      </div>
    </TerminalShell>
  );
}

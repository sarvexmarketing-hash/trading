"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Area, AreaChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Button, Card, CardHeader } from "@/components/ui/primitives";

export default function BacktestingPage() {
  const [symbol, setSymbol] = useState("RELIANCE");
  const [strategy, setStrategy] = useState<"ensemble" | "xgboost" | "lstm" | "technical">("ensemble");
  const [capital, setCapital] = useState(1000000);
  const [slippage, setSlippage] = useState(5);

  const [runs, setRuns] = useState<any[]>([]);
  const [activeRun, setActiveRun] = useState<any>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadRuns = () => {
    apiFetch<{ runs: any[] }>("/backtests")
      .then((res) => {
        setRuns(res.runs);
        if (res.runs.length > 0 && !activeRun) {
          setActiveRun(res.runs[0]);
        }
      })
      .catch(console.error);
  };

  useEffect(() => {
    loadRuns();
  }, []);

  const handleRun = async (e: React.FormEvent) => {
    e.preventDefault();
    setRunning(true);
    setError(null);
    try {
      const res = await apiFetch<any>("/backtests/run", {
        method: "POST",
        body: JSON.stringify({
          symbol,
          strategy_name: strategy,
          initial_capital: Number(capital),
          slippage_bps: Number(slippage),
        }),
      });
      setActiveRun(res);
      loadRuns();
    } catch (err: any) {
      setError(err.message);
    } finally {
      setRunning(false);
    }
  };

  return (
    <TerminalShell>
      <div className="space-y-5">
        <div>
          <h1 className="text-lg font-semibold text-white">Walk-Forward Strategy Backtesting</h1>
          <p className="text-xs text-terminal-muted">
            Strict out-of-sample chronological simulation net of NSE brokerage, STT, GST, stamp duty & slippage
          </p>
        </div>

        <Card className="p-4">
          <form onSubmit={handleRun} className="grid grid-cols-1 gap-3 sm:grid-cols-5 items-end text-xs">
            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Symbol</label>
              <select
                value={symbol}
                onChange={(e) => setSymbol(e.target.value)}
                className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 text-white"
              >
                {["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "TATAMOTORS", "HAL", "NIFTY50"].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Strategy</label>
              <select
                value={strategy}
                onChange={(e) => setStrategy(e.target.value as any)}
                className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 text-white"
              >
                <option value="ensemble">AI Ensemble (XGB + LSTM)</option>
                <option value="xgboost">XGBoost + LightGBM</option>
                <option value="lstm">PyTorch GRU/LSTM</option>
                <option value="technical">Technical Indicators</option>
              </select>
            </div>
            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Initial Capital (INR)</label>
              <input
                type="number"
                value={capital}
                onChange={(e) => setCapital(Number(e.target.value))}
                className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
              />
            </div>
            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Slippage (bps)</label>
              <input
                type="number"
                value={slippage}
                onChange={(e) => setSlippage(Number(e.target.value))}
                className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
              />
            </div>
            <Button type="submit" disabled={running} className="py-2">
              {running ? "Simulating..." : "Run Walk-Forward Test"}
            </Button>
          </form>
          {error && (
            <p className="mt-2.5 text-xs text-red-400">
              {error} {error.includes("Authentication") && <Link href="/login" className="underline">Sign In</Link>}
            </p>
          )}
        </Card>

        {activeRun && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
              <Card className="p-3">
                <div className="text-[10px] uppercase text-terminal-muted">Net Return / CAGR</div>
                <div className={`mt-1 font-mono text-base font-bold ${activeRun.total_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {formatPct(activeRun.total_return_pct)}
                </div>
                <div className="font-mono text-[11px] text-terminal-muted">CAGR: {formatPct(activeRun.cagr_pct)}</div>
              </Card>
              <Card className="p-3">
                <div className="text-[10px] uppercase text-terminal-muted">Sharpe / Sortino</div>
                <div className="mt-1 font-mono text-base font-bold text-white">{activeRun.sharpe_ratio}</div>
                <div className="font-mono text-[11px] text-terminal-muted">Sortino: {activeRun.sortino_ratio}</div>
              </Card>
              <Card className="p-3">
                <div className="text-[10px] uppercase text-terminal-muted">Max Drawdown</div>
                <div className="mt-1 font-mono text-base font-bold text-red-400">-{activeRun.max_drawdown_pct}%</div>
                <div className="font-mono text-[11px] text-terminal-muted">Profit Factor: {activeRun.profit_factor}</div>
              </Card>
              <Card className="p-3">
                <div className="text-[10px] uppercase text-terminal-muted">Win Rate / Trades</div>
                <div className="mt-1 font-mono text-base font-bold text-white">{activeRun.win_rate_pct}%</div>
                <div className="font-mono text-[11px] text-terminal-muted">{activeRun.num_trades} trades</div>
              </Card>
              <Card className="p-3">
                <div className="text-[10px] uppercase text-terminal-muted">Avg Win / Loss</div>
                <div className="mt-1 font-mono text-xs text-emerald-400">+{activeRun.avg_win_pct}%</div>
                <div className="font-mono text-xs text-red-400">{activeRun.avg_loss_pct}%</div>
              </Card>
              <Card className="p-3">
                <div className="text-[10px] uppercase text-terminal-muted">Txn + Slippage Costs</div>
                <div className="mt-1 font-mono text-base font-bold text-amber-400">{formatINR(activeRun.total_costs_inr)}</div>
                <div className="font-mono text-[11px] text-terminal-muted">Avg hold: {activeRun.avg_holding_bars} bars</div>
              </Card>
            </div>

            <Card>
              <CardHeader
                title={`Out-of-Sample Equity Curve: ${activeRun.symbol} (${activeRun.strategy_name.toUpperCase()})`}
                subtitle={`Final Equity: ${formatINR(activeRun.final_capital)}`}
              />
              <div className="h-72 p-4">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={activeRun.equity_curve || []}>
                    <defs>
                      <linearGradient id="eqGrad" x1="0" y1="0" x2="0" y2="1">
                        <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                        <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                      </linearGradient>
                    </defs>
                    <XAxis
                      dataKey="timestamp"
                      tickFormatter={(v) => new Date(v).toLocaleDateString("en-IN", { day: "2-digit", month: "short" })}
                      stroke="#4b5563"
                      fontSize={10}
                      minTickGap={25}
                    />
                    <YAxis domain={["auto", "auto"]} stroke="#4b5563" fontSize={10} width={72} />
                    <Tooltip
                      contentStyle={{ backgroundColor: "#0d1117", borderColor: "#1e2633", fontSize: "11px" }}
                      labelFormatter={(v) => formatIST(String(v))}
                      formatter={(val: any) => [formatINR(Number(val)), "Equity"]}
                    />
                    <Area type="monotone" dataKey="equity" stroke="#10b981" strokeWidth={2} fill="url(#eqGrad)" />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </>
        )}

        <Card>
          <CardHeader title="Recent Backtest Runs" />
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                <tr>
                  <th className="px-3 py-2">Symbol</th>
                  <th className="px-3 py-2">Strategy</th>
                  <th className="px-3 py-2 text-right">Return</th>
                  <th className="px-3 py-2 text-right">Sharpe</th>
                  <th className="px-3 py-2 text-right">Max DD</th>
                  <th className="px-3 py-2 text-right">Trades</th>
                  <th className="px-3 py-2 text-right">Costs</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-terminal-border font-mono">
                {runs.map((r) => (
                  <tr
                    key={r.id}
                    onClick={() => setActiveRun(r)}
                    className="cursor-pointer hover:bg-terminal-elevated/50"
                  >
                    <td className="px-3 py-2 font-sans font-semibold text-white">{r.symbol}</td>
                    <td className="px-3 py-2"><Badge variant="accent">{r.strategy_name}</Badge></td>
                    <td className={`px-3 py-2 text-right ${r.total_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                      {formatPct(r.total_return_pct)}
                    </td>
                    <td className="px-3 py-2 text-right">{r.sharpe_ratio}</td>
                    <td className="px-3 py-2 text-right text-red-400">-{r.max_drawdown_pct}%</td>
                    <td className="px-3 py-2 text-right">{r.num_trades}</td>
                    <td className="px-3 py-2 text-right text-amber-400">{formatINR(r.total_costs_inr)}</td>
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

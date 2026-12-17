"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { formatINR, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Card, CardHeader, FreshnessBadge } from "@/components/ui/primitives";

export default function PortfolioPage() {
  const [portfolio, setPortfolio] = useState<any>(null);
  const [snapshots, setSnapshots] = useState<any[]>([]);
  const [strategies, setStrategies] = useState<any>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiFetch<any>("/portfolio")
      .then(setPortfolio)
      .catch((err) => setError(err.message));
    apiFetch<{ snapshots: any[] }>("/paper-trading/equity-curve")
      .then((r) => setSnapshots(r.snapshots))
      .catch(() => {});
    apiFetch<any>("/paper-trading/strategies")
      .then(setStrategies)
      .catch(() => {});
  }, []);

  return (
    <TerminalShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">Simulated Paper Portfolio & Strategy Leaderboard</h1>
            <p className="text-xs text-terminal-muted">
              Mark-to-market virtual capital, equity curve, drawdown monitor, and benchmarked strategy telemetry
            </p>
          </div>
          <Badge variant="warn">PAPER PORTFOLIO · NO REAL CAPITAL</Badge>
        </div>

        {error ? (
          <Card className="p-6 text-xs text-terminal-muted">
            {error}. Please <Link href="/login" className="text-blue-400 underline">Sign In</Link> to access your portfolio.
          </Card>
        ) : portfolio ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-6">
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Total Equity</div>
                <div className="mt-1 font-mono text-lg font-bold text-white">{formatINR(portfolio.total_equity)}</div>
                <div className={`font-mono text-xs ${portfolio.total_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {formatPct(portfolio.total_pnl_pct)}
                </div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Cash / Margin</div>
                <div className="mt-1 font-mono text-lg font-bold text-white">{formatINR(portfolio.cash_balance)}</div>
                <div className="text-[11px] text-terminal-muted">Initial: {formatINR(portfolio.initial_cash, 0)}</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Invested Value</div>
                <div className="mt-1 font-mono text-lg font-bold text-white">{formatINR(portfolio.invested_market_value)}</div>
                <div className="text-[11px] text-terminal-muted">Exposure: {portfolio.exposure_pct}%</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Daily P&L</div>
                <div className={`mt-1 font-mono text-lg font-bold ${portfolio.daily_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {formatINR(portfolio.daily_pnl)}
                </div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Realized P&L</div>
                <div className={`mt-1 font-mono text-lg font-bold ${portfolio.realized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {formatINR(portfolio.realized_pnl)}
                </div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Drawdown</div>
                <div className="mt-1 font-mono text-lg font-bold text-amber-400">{portfolio.drawdown_pct}%</div>
                <div className="text-[11px] text-terminal-muted">Loss streak: {portfolio.consecutive_losses}</div>
              </Card>
            </div>

            {/* Equity Curve & Drawdown Charts */}
            {snapshots.length > 0 && (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader title="Simulated Portfolio Equity Curve (INR)" />
                  <div className="h-56 p-3">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={snapshots}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="timestamp" hide />
                        <YAxis domain={["auto", "auto"]} tick={{ fontSize: 10, fill: "#94a3b8" }} width={65} />
                        <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 11 }} />
                        <Area type="monotone" dataKey="total_equity" stroke="#3b82f6" fill="#3b82f6" fillOpacity={0.18} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </Card>
                <Card>
                  <CardHeader title="Portfolio Drawdown (%)" />
                  <div className="h-56 p-3">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={snapshots}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                        <XAxis dataKey="timestamp" hide />
                        <YAxis tick={{ fontSize: 10, fill: "#94a3b8" }} width={45} />
                        <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 11 }} />
                        <Area type="monotone" dataKey="drawdown_pct" stroke="#ef4444" fill="#ef4444" fillOpacity={0.2} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </Card>
              </div>
            )}

            <Card>
              <CardHeader
                title="Open Paper Positions"
                action={
                  <Link href="/paper-trading" className="text-xs text-blue-400 hover:underline">
                    Place Order →
                  </Link>
                }
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-4 py-2.5">Symbol</th>
                      <th className="px-4 py-2.5">Sector</th>
                      <th className="px-4 py-2.5 text-right">Qty</th>
                      <th className="px-4 py-2.5 text-right">Avg Entry</th>
                      <th className="px-4 py-2.5 text-right">Current Ref</th>
                      <th className="px-4 py-2.5 text-right">SL / Target</th>
                      <th className="px-4 py-2.5 text-right">Unrealized P&L</th>
                      <th className="px-4 py-2.5 text-center">Freshness</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border font-mono">
                    {portfolio.positions.length === 0 ? (
                      <tr>
                        <td colSpan={8} className="px-4 py-8 text-center font-sans text-terminal-muted">
                          No open paper positions. Go to Paper Trading to simulate an execution.
                        </td>
                      </tr>
                    ) : (
                      portfolio.positions.map((pos: any) => (
                        <tr key={pos.position_id} className="hover:bg-terminal-elevated/30">
                          <td className="px-4 py-2.5 font-sans font-semibold text-white">
                            <Link href={`/stocks?symbol=${pos.symbol}`} className="hover:text-blue-400">
                              {pos.symbol}
                            </Link>
                          </td>
                          <td className="px-4 py-2.5 font-sans text-terminal-muted">{pos.sector}</td>
                          <td className="px-4 py-2.5 text-right">{pos.quantity}</td>
                          <td className="px-4 py-2.5 text-right">{formatINR(pos.avg_entry_price)}</td>
                          <td className="px-4 py-2.5 text-right">{formatINR(pos.current_price)}</td>
                          <td className="px-4 py-2.5 text-right text-[11px] text-terminal-muted">
                            {pos.stop_loss ? formatINR(pos.stop_loss) : "—"} / {pos.target_price ? formatINR(pos.target_price) : "—"}
                          </td>
                          <td className={`px-4 py-2.5 text-right ${pos.unrealized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                            {formatINR(pos.unrealized_pnl)} ({formatPct(pos.unrealized_pnl_pct)})
                          </td>
                          <td className="px-4 py-2.5 text-center">
                            <FreshnessBadge freshness={pos.data_freshness} />
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </Card>

            {/* Strategy Leaderboard */}
            <Card>
              <CardHeader
                title="Strategy Leaderboard (Net of Indian Costs vs Passive Benchmark)"
                subtitle="Evaluates dynamic ensemble, regime-aware, sector rotation, volatility-aware & utility selection"
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-4 py-2">Strategy</th>
                      <th className="px-4 py-2">Period</th>
                      <th className="px-4 py-2 text-right">Signals (Acc/Rej)</th>
                      <th className="px-4 py-2 text-right">Trades</th>
                      <th className="px-4 py-2 text-right">Win Rate</th>
                      <th className="px-4 py-2 text-right">Sharpe / Sortino</th>
                      <th className="px-4 py-2 text-right">Max DD</th>
                      <th className="px-4 py-2 text-right">Gross / Net</th>
                      <th className="px-4 py-2 text-right">vs Benchmark</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border font-mono">
                    {(strategies?.validated_strategies || []).map((st: any) => (
                      <tr key={`${st.strategy_name}_${st.period_label}`}>
                        <td className="px-4 py-2.5 font-sans font-semibold text-white">{st.strategy_name}</td>
                        <td className="px-4 py-2.5 text-[11px] text-terminal-muted">{st.period_label}</td>
                        <td className="px-4 py-2.5 text-right">
                          {st.total_signals} ({st.accepted_signals}/{st.rejected_signals})
                        </td>
                        <td className="px-4 py-2.5 text-right">{st.executed_trades}</td>
                        <td className="px-4 py-2.5 text-right">{st.win_rate_pct}%</td>
                        <td className="px-4 py-2.5 text-right">{st.sharpe_ratio} / {st.sortino_ratio}</td>
                        <td className="px-4 py-2.5 text-right text-amber-400">{st.max_drawdown_pct}%</td>
                        <td className={`px-4 py-2.5 text-right ${st.net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {st.gross_return_pct}% / {st.net_return_pct}%
                        </td>
                        <td className={`px-4 py-2.5 text-right ${st.excess_vs_benchmark_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {st.excess_vs_benchmark_pct >= 0 ? "+" : ""}{st.excess_vs_benchmark_pct}%
                        </td>
                      </tr>
                    ))}
                    {(strategies?.validated_strategies || []).length === 0 && (
                      <tr>
                        <td colSpan={9} className="px-4 py-6 text-center font-sans text-terminal-muted">
                          No historical validated strategy benchmarks recorded yet.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </Card>
          </>
        ) : (
          <Card className="p-8 text-center text-xs text-terminal-muted">Loading portfolio...</Card>
        )}
      </div>
    </TerminalShell>
  );
}

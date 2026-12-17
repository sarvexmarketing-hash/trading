"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Button, Card, CardHeader } from "@/components/ui/primitives";

const SYMBOLS = ["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "ITC", "SBIN", "TATAMOTORS", "HAL"];

export default function PaperTradingPage() {
  const [symbol, setSymbol] = useState("RELIANCE");
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [orderType, setOrderType] = useState<"MARKET" | "LIMIT" | "STOP_LOSS" | "TARGET">("MARKET");
  const [quantity, setQuantity] = useState(10);
  const [limitPrice, setLimitPrice] = useState("");
  const [triggerPrice, setTriggerPrice] = useState("");
  const [stopLoss, setStopLoss] = useState("");
  const [targetPrice, setTargetPrice] = useState("");

  const [portfolio, setPortfolio] = useState<any>(null);
  const [orders, setOrders] = useState<any[]>([]);
  const [executions, setExecutions] = useState<any[]>([]);
  const [txns, setTxns] = useState<any[]>([]);
  const [activeTab, setActiveTab] = useState<"executions" | "transactions">("executions");
  const [feedback, setFeedback] = useState<{ type: "ok" | "err"; msg: string } | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const loadData = () => {
    apiFetch<any>("/portfolio").then(setPortfolio).catch(() => {});
    apiFetch<{ orders: any[] }>("/paper-trading/orders").then((r) => setOrders(r.orders)).catch(() => {});
    apiFetch<{ executions: any[] }>("/paper-trading/executions").then((r) => setExecutions(r.executions)).catch(() => {});
    apiFetch<{ transactions: any[] }>("/paper-trading/transactions").then((r) => setTxns(r.transactions)).catch(() => {});
  };

  useEffect(() => {
    loadData();
  }, []);

  const submitOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setFeedback(null);
    try {
      const res = await apiFetch<any>("/paper-trading/orders", {
        method: "POST",
        body: JSON.stringify({
          symbol,
          side,
          order_type: orderType,
          quantity: Number(quantity),
          limit_price: orderType === "LIMIT" && limitPrice ? Number(limitPrice) : null,
          trigger_price: (orderType === "STOP_LOSS" || orderType === "TARGET") && triggerPrice ? Number(triggerPrice) : null,
          stop_loss: stopLoss ? Number(stopLoss) : null,
          target_price: targetPrice ? Number(targetPrice) : null,
          strategy_tag: "terminal_manual",
        }),
      });
      if (res.status === "REJECTED") {
        setFeedback({ type: "err", msg: `Order Rejected: ${res.rejection_reason}` });
      } else if (res.status === "OPEN") {
        setFeedback({
          type: "ok",
          msg: `Order Queued (OPEN): ${side} ${quantity} ${symbol} · ${res.reason || `Session: ${res.session_status}`}`,
        });
      } else {
        setFeedback({
          type: "ok",
          msg: `Simulated ${res.status}: ${side} ${res.filled_quantity || quantity} ${symbol} @ ${
            res.filled_price ? formatINR(res.filled_price) : "OPEN"
          } (Slippage ${res.slippage_bps ?? 0} bps, Charges ${formatINR(res.charges ?? 0)})`,
        });
      }
      loadData();
    } catch (err: any) {
      setFeedback({ type: "err", msg: err.message });
    } finally {
      setSubmitting(false);
    }
  };

  const handleCancel = async (orderId: string) => {
    try {
      await apiFetch(`/paper-trading/orders/${orderId}/cancel`, { method: "POST" });
      loadData();
    } catch (err: any) {
      setFeedback({ type: "err", msg: err.message });
    }
  };

  const handleSweep = async () => {
    try {
      const res = await apiFetch<any>("/paper-trading/sweep?allow_after_hours=true", { method: "POST" });
      setFeedback({
        type: "ok",
        msg: `Swept open book: ${res.matched_open_orders} orders matched, ${res.stop_losses_triggered} SL exits, ${res.targets_triggered} targets hit.`,
      });
      loadData();
    } catch (err: any) {
      setFeedback({ type: "err", msg: err.message });
    }
  };

  return (
    <TerminalShell>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">Institutional Paper Trading Desk</h1>
            <p className="text-xs text-terminal-muted">
              Event-driven simulator with spread, Almgren-Chriss impact, session checks, Indian statutory charges & hard risk vetoes
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Button variant="secondary" onClick={handleSweep}>
              Sweep Open Orders & SL/Targets
            </Button>
            <Badge variant="warn">SIMULATED ONLY · ALLOW_LIVE_EXECUTION=FALSE</Badge>
          </div>
        </div>

        {/* Live Account Ribbon */}
        {portfolio && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Total Equity</div>
              <div className="mt-1 font-mono text-base font-bold text-white">{formatINR(portfolio.total_equity)}</div>
              <div className={`font-mono text-[11px] ${portfolio.total_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                {formatPct(portfolio.total_pnl_pct)}
              </div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Cash / Margin</div>
              <div className="mt-1 font-mono text-base font-bold text-white">{formatINR(portfolio.cash_balance)}</div>
              <div className="font-mono text-[11px] text-terminal-muted">Exposure: {portfolio.exposure_pct}%</div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Daily P&L</div>
              <div className={`mt-1 font-mono text-base font-bold ${portfolio.daily_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                {formatINR(portfolio.daily_pnl)}
              </div>
              <div className="font-mono text-[11px] text-terminal-muted">Drawdown: {portfolio.drawdown_pct}%</div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Realized P&L</div>
              <div className={`mt-1 font-mono text-base font-bold ${portfolio.realized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                {formatINR(portfolio.realized_pnl)}
              </div>
            </Card>
            <Card className="p-3">
              <div className="text-[10px] uppercase text-terminal-muted">Loss Streak</div>
              <div className="mt-1 font-mono text-base font-bold text-amber-400">{portfolio.consecutive_losses}</div>
              <div className="text-[11px] text-terminal-muted">Open Positions: {portfolio.positions.length}</div>
            </Card>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {/* Order Ticket */}
          <Card>
            <CardHeader title="Simulated Order Ticket" subtitle="Server-side risk & session gated" />
            <form onSubmit={submitOrder} className="p-4 space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setSide("BUY")}
                  className={`rounded py-2 font-semibold border ${
                    side === "BUY"
                      ? "bg-emerald-600/20 border-emerald-500 text-emerald-400"
                      : "bg-terminal-elevated border-terminal-border text-terminal-muted"
                  }`}
                >
                  BUY (LONG)
                </button>
                <button
                  type="button"
                  onClick={() => setSide("SELL")}
                  className={`rounded py-2 font-semibold border ${
                    side === "SELL"
                      ? "bg-red-600/20 border-red-500 text-red-400"
                      : "bg-terminal-elevated border-terminal-border text-terminal-muted"
                  }`}
                >
                  SELL (EXIT)
                </button>
              </div>

              <div>
                <label className="block text-[11px] text-terminal-muted mb-1">Symbol (NSE)</label>
                <select
                  value={symbol}
                  onChange={(e) => setSymbol(e.target.value)}
                  className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 text-white"
                >
                  {SYMBOLS.map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
              </div>

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-terminal-muted mb-1">Order Type</label>
                  <select
                    value={orderType}
                    onChange={(e) => setOrderType(e.target.value as any)}
                    className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 text-white"
                  >
                    <option value="MARKET">MARKET</option>
                    <option value="LIMIT">LIMIT</option>
                    <option value="STOP_LOSS">STOP_LOSS</option>
                    <option value="TARGET">TARGET</option>
                  </select>
                </div>
                <div>
                  <label className="block text-[11px] text-terminal-muted mb-1">Quantity</label>
                  <input
                    type="number"
                    min={1}
                    value={quantity}
                    onChange={(e) => setQuantity(Number(e.target.value))}
                    className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
                  />
                </div>
              </div>

              {orderType === "LIMIT" && (
                <div>
                  <label className="block text-[11px] text-terminal-muted mb-1">Limit Price (INR)</label>
                  <input
                    type="number"
                    step="0.05"
                    value={limitPrice}
                    onChange={(e) => setLimitPrice(e.target.value)}
                    required
                    className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
                  />
                </div>
              )}

              {(orderType === "STOP_LOSS" || orderType === "TARGET") && (
                <div>
                  <label className="block text-[11px] text-terminal-muted mb-1">Trigger Price (INR)</label>
                  <input
                    type="number"
                    step="0.05"
                    value={triggerPrice}
                    onChange={(e) => setTriggerPrice(e.target.value)}
                    required
                    className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
                  />
                </div>
              )}

              <div className="grid grid-cols-2 gap-2">
                <div>
                  <label className="block text-[11px] text-terminal-muted mb-1">Stop Loss (Optional)</label>
                  <input
                    type="number"
                    step="0.05"
                    value={stopLoss}
                    onChange={(e) => setStopLoss(e.target.value)}
                    placeholder="Auto ATR/3%"
                    className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
                  />
                </div>
                <div>
                  <label className="block text-[11px] text-terminal-muted mb-1">Target (Optional)</label>
                  <input
                    type="number"
                    step="0.05"
                    value={targetPrice}
                    onChange={(e) => setTargetPrice(e.target.value)}
                    placeholder="Auto 5%"
                    className="w-full rounded border border-terminal-border bg-terminal-bg px-2.5 py-2 font-mono text-white"
                  />
                </div>
              </div>

              {feedback && (
                <div
                  className={`rounded border p-2.5 text-[11px] ${
                    feedback.type === "ok"
                      ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                      : "border-red-500/40 bg-red-500/10 text-red-300"
                  }`}
                >
                  {feedback.msg}
                  {feedback.msg.includes("Authentication") && (
                    <span> — <Link href="/login" className="underline">Sign In</Link></span>
                  )}
                </div>
              )}

              <Button type="submit" disabled={submitting} className="w-full py-2">
                {submitting ? "Routing Paper Order..." : `Submit Simulated ${side}`}
              </Button>
            </form>
          </Card>

          {/* Order Book + Executions / Transactions */}
          <div className="space-y-4 lg:col-span-2">
            <Card>
              <CardHeader title="Simulated Order Book" subtitle="Includes queued, partial, filled, cancelled & risk-rejected orders" />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-3 py-2">Time</th>
                      <th className="px-3 py-2">Symbol</th>
                      <th className="px-3 py-2">Side / Type</th>
                      <th className="px-3 py-2 text-right">Fill / Qty</th>
                      <th className="px-3 py-2 text-right">Fill / Limit</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border font-mono">
                    {orders.map((o) => (
                      <tr key={o.order_id}>
                        <td className="px-3 py-2 text-[11px]">{formatIST(o.created_at)}</td>
                        <td className="px-3 py-2 font-sans font-semibold text-white">{o.symbol}</td>
                        <td className={`px-3 py-2 ${o.side === "BUY" ? "text-emerald-400" : "text-red-400"}`}>
                          {o.side} · {o.order_type}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {o.filled_quantity ?? 0}/{o.quantity}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {o.filled_price ? formatINR(o.filled_price) : o.limit_price ? formatINR(o.limit_price) : "—"}
                        </td>
                        <td className="px-3 py-2">
                          <Badge
                            variant={
                              o.status === "FILLED"
                                ? "bull"
                                : o.status === "REJECTED"
                                ? "bear"
                                : o.status === "OPEN" || o.status === "PARTIAL"
                                ? "warn"
                                : "neutral"
                            }
                          >
                            {o.status}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-right">
                          {(o.status === "OPEN" || o.status === "PARTIAL") && (
                            <button
                              onClick={() => handleCancel(o.order_id)}
                              className="rounded border border-red-500/40 px-2 py-0.5 text-[10px] text-red-400 hover:bg-red-500/10"
                            >
                              Cancel
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                    {orders.length === 0 && (
                      <tr>
                        <td colSpan={7} className="px-3 py-6 text-center font-sans text-terminal-muted">
                          No paper orders yet (sign in to view or submit orders).
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card>
              <CardHeader
                title={activeTab === "executions" ? "Simulator Execution History" : "Transaction Ledger"}
                subtitle="Microstructure slippage, brokerage, STT, stamp duty & realized P&L"
                action={
                  <div className="flex gap-1.5 text-[11px]">
                    <button
                      onClick={() => setActiveTab("executions")}
                      className={`rounded px-2 py-1 ${activeTab === "executions" ? "bg-blue-600/20 text-blue-400" : "text-terminal-muted"}`}
                    >
                      Executions
                    </button>
                    <button
                      onClick={() => setActiveTab("transactions")}
                      className={`rounded px-2 py-1 ${activeTab === "transactions" ? "bg-blue-600/20 text-blue-400" : "text-terminal-muted"}`}
                    >
                      Transactions
                    </button>
                  </div>
                }
              />
              {activeTab === "executions" ? (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                      <tr>
                        <th className="px-3 py-2">Symbol</th>
                        <th className="px-3 py-2">Side</th>
                        <th className="px-3 py-2 text-right">Fill Qty @ Price</th>
                        <th className="px-3 py-2 text-right">Slippage</th>
                        <th className="px-3 py-2 text-right">Brok / Stat</th>
                        <th className="px-3 py-2 text-right">Realized P&L</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border font-mono">
                      {executions.map((ex) => (
                        <tr key={ex.execution_id}>
                          <td className="px-3 py-2 font-sans font-semibold text-white">
                            {ex.symbol} {ex.is_partial && <Badge variant="warn">PARTIAL</Badge>}
                          </td>
                          <td className={`px-3 py-2 ${ex.side === "BUY" ? "text-emerald-400" : "text-red-400"}`}>{ex.side}</td>
                          <td className="px-3 py-2 text-right">{ex.fill_quantity} @ {formatINR(ex.fill_price)}</td>
                          <td className="px-3 py-2 text-right text-amber-400">{ex.slippage_bps} bps</td>
                          <td className="px-3 py-2 text-right">{formatINR(ex.brokerage_inr)} / {formatINR(ex.statutory_charges_inr)}</td>
                          <td className={`px-3 py-2 text-right ${ex.realized_pnl_inr >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                            {formatINR(ex.realized_pnl_inr)}
                          </td>
                        </tr>
                      ))}
                      {executions.length === 0 && (
                        <tr>
                          <td colSpan={6} className="px-3 py-6 text-center font-sans text-terminal-muted">
                            No executions recorded yet.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                      <tr>
                        <th className="px-3 py-2">Symbol</th>
                        <th className="px-3 py-2">Type</th>
                        <th className="px-3 py-2 text-right">Qty @ Price</th>
                        <th className="px-3 py-2 text-right">Charges</th>
                        <th className="px-3 py-2 text-right">Realized P&L</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border font-mono">
                      {txns.map((t) => (
                        <tr key={t.id}>
                          <td className="px-3 py-2 font-sans font-semibold text-white">{t.symbol}</td>
                          <td className="px-3 py-2">{t.txn_type}</td>
                          <td className="px-3 py-2 text-right">{t.quantity} @ {formatINR(t.price)}</td>
                          <td className="px-3 py-2 text-right text-amber-400">{formatINR(t.charges)}</td>
                          <td className={`px-3 py-2 text-right ${t.realized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                            {formatINR(t.realized_pnl)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </div>
        </div>
      </div>
    </TerminalShell>
  );
}

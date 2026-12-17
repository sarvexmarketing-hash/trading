"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Activity,
  BarChart3,
  Bell,
  Brain,
  Briefcase,
  ChevronLeft,
  ChevronRight,
  Columns2,
  Cpu,
  History,
  LayoutDashboard,
  LogIn,
  LogOut,
  Newspaper,
  Radar,
  RefreshCw,
  Search,
  Settings,
  ShieldAlert,
  Square,
  TrendingUp,
} from "lucide-react";
import { apiFetch, getAuthToken, setAuthToken } from "@/lib/api";
import { formatINR, formatIST, formatNum, formatPct } from "@/lib/format";
import { CandlePoint, UserProfile } from "@/lib/types";
import { StockChart } from "@/components/charts/StockChart";
import { Badge, FreshnessBadge, SignalBadge } from "@/components/ui/primitives";

const RAIL_ITEMS = [
  { href: "/", label: "Terminal", icon: LayoutDashboard },
  { href: "/portfolio", label: "Portfolio", icon: Briefcase },
  { href: "/paper-trading", label: "Orders", icon: Activity },
  { href: "/scanner", label: "Scanner", icon: Radar },
  { href: "/predictions", label: "Predict", icon: Brain },
  { href: "/signals", label: "Signals", icon: TrendingUp },
  { href: "/quant", label: "Quant Lab", icon: Cpu },
  { href: "/backtesting", label: "Backtest", icon: History },
  { href: "/news", label: "News", icon: Newspaper },
  { href: "/models", label: "Models", icon: BarChart3 },
];

const BOTTOM_RAIL = [
  { href: "/risk", label: "Risk", icon: ShieldAlert },
  { href: "/alerts", label: "Alerts", icon: Bell },
  { href: "/settings", label: "Settings", icon: Settings },
];

const TIMEFRAMES = ["1m", "5m", "15m", "1h", "1d", "1wk"] as const;
const RANGES = [
  { label: "1d", count: 30 },
  { label: "1m", count: 45 },
  { label: "3m", count: 75 },
  { label: "6m", count: 140 },
  { label: "1y", count: 250 },
  { label: "5y", count: 600 },
];

export function TradingWorkstation({ initialSymbol = "RELIANCE" }: { initialSymbol?: string }) {
  const [symbol, setSymbol] = useState(initialSymbol);
  const [historyStack, setHistoryStack] = useState<string[]>([initialSymbol]);
  const [historyIdx, setHistoryIdx] = useState(0);

  const [watchlistMode, setWatchlistMode] = useState<"ALL" | "PORTFOLIO" | "INDICES">("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);

  const [centerTab, setCenterTab] = useState<"charts" | "signals" | "orders" | "quant">("charts");
  const [timeframe, setTimeframe] = useState<string>("1d");
  const [rangeCount, setRangeCount] = useState<number>(250);
  const [gridLayout, setGridLayout] = useState<"split3" | "single">("split3");
  const [showBB, setShowBB] = useState(true);
  const [showSMA, setShowSMA] = useState(true);

  const [rightNewsTab, setRightNewsTab] = useState<"summaries" | "news">("summaries");
  const [ticketSide, setTicketSide] = useState<"BUY" | "SELL" | null>(null);
  const [orderType, setOrderType] = useState<"MARKET" | "LIMIT" | "STOP_LOSS" | "TARGET">("MARKET");
  const [orderQty, setOrderQty] = useState<number>(10);
  const [orderLimit, setOrderLimit] = useState<string>("");
  const [orderSL, setOrderSL] = useState<string>("");
  const [orderTarget, setOrderTarget] = useState<string>("");
  const [orderBusy, setOrderBusy] = useState(false);
  const [orderMsg, setOrderMsg] = useState<{ ok: boolean; text: string } | null>(null);

  const [user, setUser] = useState<UserProfile | null>(null);
  const [unreadAlerts, setUnreadAlerts] = useState(0);
  const [portfolio, setPortfolio] = useState<any>(null);
  const [orders, setOrders] = useState<any[]>([]);
  const [stocks, setStocks] = useState<any[]>([]);
  const [overview, setOverview] = useState<any>(null);

  const [detail, setDetail] = useState<any>(null);
  const [primaryCandles, setPrimaryCandles] = useState<CandlePoint[]>([]);
  const [weeklyCandles, setWeeklyCandles] = useState<CandlePoint[]>([]);
  const [intradayCandles, setIntradayCandles] = useState<CandlePoint[]>([]);
  const [prediction, setPrediction] = useState<any>(null);
  const [newsItems, setNewsItems] = useState<any[]>([]);
  const [quantRegime, setQuantRegime] = useState<any>(null);
  const [clockIST, setClockIST] = useState("");

  // Live IST clock for bottom status strip
  useEffect(() => {
    const tick = () => {
      try {
        setClockIST(
          new Date().toLocaleTimeString("en-IN", {
            timeZone: "Asia/Kolkata",
            hour12: false,
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
          }) + " IST"
        );
      } catch {
        setClockIST("");
      }
    };
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);

  const loadAccountState = useCallback(() => {
    const token = getAuthToken();
    if (!token) {
      setUser(null);
      setPortfolio(null);
      setOrders([]);
      setUnreadAlerts(0);
      return;
    }
    apiFetch<UserProfile>("/auth/me")
      .then((u) => {
        setUser(u);
        apiFetch<any>("/portfolio").then(setPortfolio).catch(() => {});
        apiFetch<{ orders: any[] }>("/paper-trading/orders?limit=25").then((r) => setOrders(r.orders)).catch(() => {});
        apiFetch<{ unread_count: number }>("/alerts?unread_only=true&limit=25")
          .then((r) => setUnreadAlerts(r.unread_count || 0))
          .catch(() => {});
      })
      .catch(() => {
        setAuthToken(null);
        setUser(null);
      });
  }, []);

  useEffect(() => {
    loadAccountState();
    apiFetch<{ items: any[] }>("/stocks?exchange=NSE").then((r) => setStocks(r.items || [])).catch(() => {});
    apiFetch<any>("/market/overview").then(setOverview).catch(() => {});
    apiFetch<any>("/quant/regime").then(setQuantRegime).catch(() => {});
  }, [loadAccountState]);

  const loadSymbolData = useCallback(
    (sym: string, tf: string, limit: number) => {
      setOrderMsg(null);
      apiFetch<any>(`/stocks/${sym}?exchange=NSE`).then(setDetail).catch(() => {});
      apiFetch<{ candles: CandlePoint[] }>(`/stocks/${sym}/candles?exchange=NSE&timeframe=${tf}&limit=${limit}`)
        .then((r) => setPrimaryCandles(r.candles || []))
        .catch(() => setPrimaryCandles([]));
      apiFetch<{ candles: CandlePoint[] }>(`/stocks/${sym}/candles?exchange=NSE&timeframe=1wk&limit=160`)
        .then((r) => setWeeklyCandles(r.candles || []))
        .catch(() => setWeeklyCandles([]));
      apiFetch<{ candles: CandlePoint[] }>(`/stocks/${sym}/candles?exchange=NSE&timeframe=1h&limit=180`)
        .then((r) => setIntradayCandles(r.candles || []))
        .catch(() => setIntradayCandles([]));
      apiFetch<any>(`/predictions/${sym}?exchange=NSE&horizon=1d&refresh=false`)
        .then(setPrediction)
        .catch(() => setPrediction(null));
      apiFetch<{ articles: any[] }>(`/news?symbol=${sym}&limit=12`)
        .then((r) => setNewsItems(r.articles || []))
        .catch(() => setNewsItems([]));
    },
    []
  );

  useEffect(() => {
    loadSymbolData(symbol, timeframe, rangeCount);
  }, [symbol, timeframe, rangeCount, loadSymbolData]);

  const selectSymbol = (nextSym: string) => {
    const clean = nextSym.toUpperCase();
    if (clean === symbol) return;
    setSymbol(clean);
    setTicketSide(null);
    setOrderMsg(null);
    const trimmed = historyStack.slice(0, historyIdx + 1);
    trimmed.push(clean);
    setHistoryStack(trimmed);
    setHistoryIdx(trimmed.length - 1);
    setSearchOpen(false);
    setSearchQuery("");
  };

  const stepHistory = (dir: -1 | 1) => {
    const ni = historyIdx + dir;
    if (ni >= 0 && ni < historyStack.length) {
      setHistoryIdx(ni);
      setSymbol(historyStack[ni]);
    }
  };

  const heldPos = useMemo(() => {
    if (!portfolio?.positions) return null;
    return portfolio.positions.find((p: any) => p.symbol === symbol) || null;
  }, [portfolio, symbol]);

  const watchlistItems = useMemo(() => {
    if (watchlistMode === "PORTFOLIO" && portfolio?.positions) {
      const heldSet = new Set(portfolio.positions.map((p: any) => p.symbol));
      return stocks.filter((s) => heldSet.has(s.symbol));
    }
    if (watchlistMode === "INDICES") {
      return stocks.filter((s) => s.instrument_type === "INDEX");
    }
    return stocks;
  }, [stocks, watchlistMode, portfolio]);

  const filteredSearch = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return stocks.slice(0, 10);
    return stocks
      .filter((s) => s.symbol.toLowerCase().includes(q) || s.name.toLowerCase().includes(q))
      .slice(0, 10);
  }, [stocks, searchQuery]);

  const submitPaperOrder = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!ticketSide) return;
    setOrderBusy(true);
    setOrderMsg(null);
    try {
      const res = await apiFetch<any>("/paper-trading/orders", {
        method: "POST",
        body: JSON.stringify({
          symbol,
          side: ticketSide,
          order_type: orderType,
          quantity: Number(orderQty),
          limit_price: orderType === "LIMIT" && orderLimit ? Number(orderLimit) : null,
          trigger_price: (orderType === "STOP_LOSS" || orderType === "TARGET") && orderLimit ? Number(orderLimit) : null,
          stop_loss: orderSL ? Number(orderSL) : null,
          target_price: orderTarget ? Number(orderTarget) : null,
          strategy_tag: "workstation_ticket",
        }),
      });
      if (res.status === "REJECTED") {
        setOrderMsg({ ok: false, text: res.rejection_reason || "Rejected by server risk engine." });
      } else {
        setOrderMsg({
          ok: true,
          text: `${res.status}: ${ticketSide} ${res.filled_quantity ?? orderQty} ${symbol} @ ${
            res.filled_price ? formatINR(res.filled_price) : "QUEUED"
          }`,
        });
      }
      loadAccountState();
    } catch (err: any) {
      setOrderMsg({ ok: false, text: err.message });
    } finally {
      setOrderBusy(false);
    }
  };

  const closeHeldPosition = async () => {
    if (!heldPos) return;
    setOrderBusy(true);
    setOrderMsg(null);
    try {
      const res = await apiFetch<any>("/paper-trading/orders", {
        method: "POST",
        body: JSON.stringify({
          symbol,
          side: "SELL",
          order_type: "MARKET",
          quantity: Number(heldPos.quantity),
          strategy_tag: "workstation_close_pos",
        }),
      });
      setOrderMsg({
        ok: res.status !== "REJECTED",
        text:
          res.status === "REJECTED"
            ? res.rejection_reason
            : `Closed ${heldPos.quantity} ${symbol} (${res.status}) · Realized ${formatINR(res.realized_pnl ?? 0)}`,
      });
      loadAccountState();
    } catch (err: any) {
      setOrderMsg({ ok: false, text: err.message });
    } finally {
      setOrderBusy(false);
    }
  };

  const cancelOrder = async (orderId: string) => {
    await apiFetch(`/paper-trading/orders/${orderId}/cancel`, { method: "POST" }).catch(() => {});
    loadAccountState();
  };

  const sweepOrders = async () => {
    await apiFetch(`/paper-trading/sweep?allow_after_hours=true`, { method: "POST" }).catch(() => {});
    loadAccountState();
  };

  const snap = detail?.snapshot;
  const lastCandle = primaryCandles[primaryCandles.length - 1];
  const prevCandle = primaryCandles[primaryCandles.length - 2];
  const isUp = (snap?.change ?? 0) >= 0;
  const activeFreshness = snap?.data_freshness || overview?.data_freshness || "DEMO";
  const marketStatus = snap?.market_status || overview?.market_status || "CLOSED";
  const latestInd = prediction?.indicators;
  const currentRegime = prediction?.regime || quantRegime?.current?.primary_regime || "—";

  return (
    <div className="flex h-screen w-screen flex-col overflow-hidden bg-[#07090e] text-[#dce3ec] select-none">
      {/* 1. TOP GLOBAL WORKSTATION HEADER */}
      <header className="flex h-11 shrink-0 items-center justify-between border-b border-[#1a2230] bg-[#0b0f17] px-2.5">
        {/* Left: Symbol Search & History Nav */}
        <div className="flex items-center gap-2">
          <div className="relative w-64">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-[#64748b]" />
            <input
              type="text"
              value={searchQuery}
              onFocus={() => setSearchOpen(true)}
              onBlur={() => setTimeout(() => setSearchOpen(false), 180)}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setSearchOpen(true);
              }}
              placeholder="Enter Symbol or Company Name..."
              className="h-7 w-full rounded border border-[#1e2736] bg-[#131924] pl-8 pr-2.5 text-xs text-white placeholder-[#64748b] focus:border-blue-500 focus:outline-none"
            />
            {searchOpen && filteredSearch.length > 0 && (
              <div className="absolute left-0 top-8 z-50 max-h-72 w-80 overflow-y-auto rounded border border-[#243044] bg-[#0e141f] shadow-2xl">
                {filteredSearch.map((s) => (
                  <button
                    key={`${s.exchange}_${s.symbol}`}
                    type="button"
                    onMouseDown={() => selectSymbol(s.symbol)}
                    className="flex w-full items-center justify-between border-b border-[#17202e] px-3 py-2 text-left text-xs hover:bg-[#182233]"
                  >
                    <div>
                      <div className="font-semibold text-white">{s.symbol}</div>
                      <div className="text-[10px] text-[#8b95a5] truncate max-w-[165px]">{s.name}</div>
                    </div>
                    <div className="text-right font-mono">
                      <div className="text-white">{formatNum(s.last_price)}</div>
                      <div className={s.change_pct >= 0 ? "text-emerald-400" : "text-red-400"}>
                        {formatPct(s.change_pct)}
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="hidden sm:flex items-center gap-0.5 text-[#7c8798]">
            <button
              onClick={() => stepHistory(-1)}
              disabled={historyIdx <= 0}
              className="rounded p-1 hover:bg-[#17202e] disabled:opacity-30"
              title="Back"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <button
              onClick={() => stepHistory(1)}
              disabled={historyIdx >= historyStack.length - 1}
              className="rounded p-1 hover:bg-[#17202e] disabled:opacity-30"
              title="Forward"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Center Brand Identity */}
        <div className="hidden md:flex items-center gap-2">
          <span className="inline-block h-4 w-1 rounded-sm bg-rose-500" />
          <span className="text-xs font-semibold tracking-wider text-white">AEGISQUANT</span>
          <span className="rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[9px] text-amber-300">
            PAPER TERMINAL
          </span>
        </div>

        {/* Right: Net Liq, Daily P&L, Alerts, Auth */}
        <div className="flex items-center gap-4 text-xs">
          {portfolio ? (
            <div className="hidden lg:flex items-center gap-4 font-mono">
              <div className="text-right leading-tight">
                <div className="text-[9px] uppercase text-[#6e7b8f]">NET LIQ</div>
                <div className="text-xs font-semibold text-white">{formatINR(portfolio.total_equity, 0)}</div>
              </div>
              <div className="text-right leading-tight">
                <div className="text-[9px] uppercase text-[#6e7b8f]">DAILY P&L</div>
                <div className={`text-xs font-semibold ${portfolio.daily_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {formatINR(portfolio.daily_pnl)}
                </div>
              </div>
            </div>
          ) : (
            <div className="hidden lg:flex items-center gap-2 text-[11px] text-[#7c8798]">
              <span>NET LIQ:</span>
              <span className="font-mono text-white">₹10,00,000 (DEMO)</span>
            </div>
          )}

          <Link
            href="/alerts"
            className="relative rounded p-1.5 text-[#8b95a5] hover:bg-[#17202e] hover:text-white"
            title="Alerts & Provider Health"
          >
            <Bell className="h-4 w-4" />
            {unreadAlerts > 0 && (
              <span className="absolute -right-0.5 -top-0.5 flex h-3.5 min-w-[14px] items-center justify-center rounded-full bg-amber-500 px-1 font-mono text-[9px] font-bold text-black">
                {unreadAlerts}
              </span>
            )}
          </Link>

          {user ? (
            <div className="flex items-center gap-2">
              <span className="hidden sm:inline text-[11px] font-medium text-[#cbd5e1]">{user.full_name}</span>
              <button
                onClick={() => {
                  setAuthToken(null);
                  loadAccountState();
                }}
                className="rounded border border-[#222c3c] bg-[#131924] p-1 text-[#8b95a5] hover:text-white"
                title="Sign Out"
              >
                <LogOut className="h-3.5 w-3.5" />
              </button>
            </div>
          ) : (
            <Link
              href="/login"
              className="inline-flex items-center gap-1 rounded border border-blue-500/40 bg-blue-600/20 px-2.5 py-1 text-[11px] font-medium text-blue-300 hover:bg-blue-600/30"
            >
              <LogIn className="h-3 w-3" />
              <span>Sign In</span>
            </Link>
          )}
        </div>
      </header>

      {/* 2. MAIN FOUR-PANE WORKSPACE */}
      <div className="flex flex-1 min-h-0 overflow-hidden">
        {/* PANE 1: Far-Left Vertical Icon Rail */}
        <aside className="flex w-14 shrink-0 flex-col justify-between border-r border-[#1a2230] bg-[#0b0f17] py-2">
          <div className="flex flex-col items-center gap-1 overflow-y-auto">
            {RAIL_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = item.href === "/";
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex w-12 flex-col items-center justify-center rounded py-1.5 text-[9px] transition-colors ${
                    isActive
                      ? "bg-blue-600/20 text-blue-400"
                      : "text-[#7d8899] hover:bg-[#151c28] hover:text-white"
                  }`}
                >
                  <Icon className="h-4 w-4 mb-0.5" />
                  <span className="truncate max-w-[46px]">{item.label}</span>
                </Link>
              );
            })}
          </div>
          <div className="flex flex-col items-center gap-1 border-t border-[#1a2230] pt-2">
            {BOTTOM_RAIL.map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className="flex w-12 flex-col items-center justify-center rounded py-1.5 text-[9px] text-[#7d8899] hover:bg-[#151c28] hover:text-white"
                >
                  <Icon className="h-4 w-4 mb-0.5" />
                  <span>{item.label}</span>
                </Link>
              );
            })}
          </div>
        </aside>

        {/* PANE 2: Left Watchlist / Portfolio Dock */}
        <aside className="hidden md:flex w-56 shrink-0 flex-col border-r border-[#1a2230] bg-[#090d14]">
          <div className="flex h-9 items-center justify-between border-b border-[#1a2230] px-2.5">
            <select
              value={watchlistMode}
              onChange={(e) => setWatchlistMode(e.target.value as any)}
              className="w-full bg-transparent text-xs font-medium text-white focus:outline-none"
            >
              <option value="ALL" className="bg-[#0b0f17]">NSE Equities & Indices</option>
              <option value="PORTFOLIO" className="bg-[#0b0f17]">Paper Portfolio ({portfolio?.positions?.length || 0})</option>
              <option value="INDICES" className="bg-[#0b0f17]">Benchmarks & Sector Idx</option>
            </select>
          </div>
          <div className="flex items-center justify-between border-b border-[#141a24] px-2.5 py-1 text-[9px] uppercase tracking-wider text-[#667387]">
            <span>Financial Instrument</span>
            <span>Last / Chg %</span>
          </div>
          <div className="flex-1 overflow-y-auto divide-y divide-[#131924]">
            {watchlistItems.map((item) => {
              const selected = item.symbol === symbol;
              const up = (item.change_pct ?? 0) >= 0;
              return (
                <button
                  key={`${item.exchange}_${item.symbol}`}
                  onClick={() => selectSymbol(item.symbol)}
                  className={`flex w-full items-center justify-between px-2.5 py-2 text-left transition-colors ${
                    selected ? "bg-[#162033] border-l-2 border-l-blue-500" : "hover:bg-[#111722]"
                  }`}
                >
                  <div className="min-w-0 pr-2">
                    <div className="flex items-center gap-1">
                      <span className="font-mono text-xs font-semibold text-white">{item.symbol}</span>
                      {item.instrument_type === "INDEX" && (
                        <span className="rounded bg-[#1b2434] px-1 text-[8px] text-blue-300">IDX</span>
                      )}
                    </div>
                    <div className="truncate text-[10px] text-[#738094]">{item.name}</div>
                  </div>
                  <div className="text-right font-mono shrink-0">
                    <div className="text-xs font-medium text-white tabular-nums">{formatNum(item.last_price)}</div>
                    <div className={`text-[10px] tabular-nums ${up ? "text-emerald-400" : "text-red-400"}`}>
                      {formatPct(item.change_pct)}
                    </div>
                  </div>
                </button>
              );
            })}
            {watchlistItems.length === 0 && (
              <div className="p-4 text-center text-[11px] text-[#6e7b8f]">No instruments in this list.</div>
            )}
          </div>
        </aside>

        {/* PANE 3: Center Main Chart / Workstation Canvas */}
        <main className="flex flex-1 min-w-0 flex-col bg-[#07090e]">
          {/* Sub-navigation Tabs */}
          <div className="flex h-9 shrink-0 items-center justify-between border-b border-[#1a2230] bg-[#0b0f17] px-3">
            <div className="flex items-center gap-1 text-xs">
              {[
                { key: "charts", label: "Charts" },
                { key: "signals", label: "AI Prediction & Signal" },
                { key: "orders", label: "Paper Order Book" },
                { key: "quant", label: "Quant & Sector" },
              ].map((t) => (
                <button
                  key={t.key}
                  onClick={() => setCenterTab(t.key as any)}
                  className={`border-b-2 px-3 py-1.5 text-xs font-medium transition-colors ${
                    centerTab === t.key
                      ? "border-blue-500 text-white"
                      : "border-transparent text-[#7d8899] hover:text-white"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>
            <div className="hidden xl:flex items-center gap-2 text-[10px] text-[#7c8798]">
              <span>NIFTY 50:</span>
              {overview?.indices?.[0] && (
                <span className={`font-mono ${overview.indices[0].change_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                  {formatNum(overview.indices[0].last_price)} ({formatPct(overview.indices[0].change_pct)})
                </span>
              )}
            </div>
          </div>

          {centerTab === "charts" ? (
            <>
              {/* Chart Controls Toolbar */}
              <div className="flex h-9 shrink-0 items-center justify-between border-b border-[#1a2230] bg-[#0a0e15] px-3 text-[11px]">
                <div className="flex items-center gap-1">
                  {TIMEFRAMES.map((tf) => (
                    <button
                      key={tf}
                      onClick={() => setTimeframe(tf)}
                      className={`rounded px-2 py-0.5 font-mono ${
                        timeframe === tf
                          ? "bg-blue-600/25 text-blue-300 border border-blue-500/40"
                          : "text-[#8b95a5] hover:bg-[#151c28]"
                      }`}
                    >
                      {tf}
                    </button>
                  ))}
                  <span className="mx-1.5 h-4 w-px bg-[#1e2633]" />
                  <button
                    onClick={() => setShowBB((v) => !v)}
                    className={`rounded px-2 py-0.5 ${showBB ? "bg-[#1a2436] text-blue-300" : "text-[#6e7b8f]"}`}
                  >
                    BB 20
                  </button>
                  <button
                    onClick={() => setShowSMA((v) => !v)}
                    className={`rounded px-2 py-0.5 ${showSMA ? "bg-[#1a2436] text-amber-300" : "text-[#6e7b8f]"}`}
                  >
                    SMA 20/50
                  </button>
                </div>

                <div className="flex items-center gap-2">
                  <div className="hidden sm:flex items-center gap-1 rounded border border-[#1d2636] bg-[#0e141f] p-0.5">
                    <button
                      onClick={() => setGridLayout("split3")}
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 ${
                        gridLayout === "split3" ? "bg-[#1f2c42] text-white" : "text-[#7d8899]"
                      }`}
                      title="3-Chart Workstation Grid"
                    >
                      <Columns2 className="h-3 w-3" />
                      <span>Multi Grid</span>
                    </button>
                    <button
                      onClick={() => setGridLayout("single")}
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 ${
                        gridLayout === "single" ? "bg-[#1f2c42] text-white" : "text-[#7d8899]"
                      }`}
                      title="Single Chart"
                    >
                      <Square className="h-3 w-3" />
                      <span>Single</span>
                    </button>
                  </div>
                  <button
                    onClick={() => loadSymbolData(symbol, timeframe, rangeCount)}
                    className="rounded p-1 text-[#8b95a5] hover:bg-[#151c28] hover:text-white"
                    title="Refresh Charts"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>

              {/* Multi-Chart Canvas */}
              <div
                className={`flex-1 min-h-0 p-1.5 gap-1.5 ${
                  gridLayout === "split3" ? "grid grid-cols-1 xl:grid-cols-12 grid-rows-2" : "flex flex-col"
                }`}
              >
                {/* Left Tall Primary Chart */}
                <div
                  className={`${
                    gridLayout === "split3" ? "xl:col-span-7 xl:row-span-2" : "flex-1"
                  } relative flex flex-col rounded border border-[#1a2230] bg-[#090c12] overflow-hidden min-h-[260px]`}
                >
                  <div className="flex items-center justify-between border-b border-[#141a24] px-2.5 py-1 text-[10px] font-mono">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-white">
                        {symbol} · {detail?.exchange || "NSE"} · {timeframe}
                      </span>
                      {lastCandle && (
                        <span className="text-[#8b95a5]">
                          O <b className="text-white">{formatNum(lastCandle.open)}</b> H{" "}
                          <b className="text-emerald-400">{formatNum(lastCandle.high)}</b> L{" "}
                          <b className="text-red-400">{formatNum(lastCandle.low)}</b> C{" "}
                          <b className={isUp ? "text-emerald-400" : "text-red-400"}>{formatNum(lastCandle.close)}</b>
                        </span>
                      )}
                    </div>
                    <FreshnessBadge freshness={activeFreshness} />
                  </div>
                  <div className="flex-1 min-h-0">
                    {primaryCandles.length > 0 ? (
                      <StockChart
                        candles={primaryCandles}
                        fillParent
                        mode="candles"
                        showSMA={showSMA}
                        showBB={showBB}
                        positionPrice={heldPos?.avg_entry_price ?? null}
                        positionQty={heldPos?.quantity ?? null}
                        stopLossPrice={heldPos?.stop_loss ?? null}
                        targetPrice={heldPos?.target_price ?? null}
                      />
                    ) : (
                      <div className="flex h-full items-center justify-center text-xs text-[#6e7b8f]">
                        Loading {symbol} ({timeframe}) candles...
                      </div>
                    )}
                  </div>
                </div>

                {/* Top-Right Weekly Trend Chart */}
                {gridLayout === "split3" && (
                  <div className="xl:col-span-5 xl:row-span-1 relative hidden xl:flex flex-col rounded border border-[#1a2230] bg-[#090c12] overflow-hidden">
                    <div className="flex items-center justify-between border-b border-[#141a24] px-2.5 py-1 text-[10px] font-mono">
                      <span className="font-semibold text-white">{symbol} · WEEKLY STRUCTURE · 1wk</span>
                      <span className="text-[#8b95a5]">SMA 20 / SMA 50</span>
                    </div>
                    <div className="flex-1 min-h-0">
                      {weeklyCandles.length > 0 ? (
                        <StockChart candles={weeklyCandles} fillParent mode="candles" showSMA showBB={false} showVolume={false} />
                      ) : (
                        <div className="flex h-full items-center justify-center text-xs text-[#6e7b8f]">No weekly bars</div>
                      )}
                    </div>
                  </div>
                )}

                {/* Bottom-Right Area + BB Momentum Chart */}
                {gridLayout === "split3" && (
                  <div className="xl:col-span-5 xl:row-span-1 relative hidden xl:flex flex-col rounded border border-[#1a2230] bg-[#090c12] overflow-hidden">
                    <div className="flex items-center justify-between border-b border-[#141a24] px-2.5 py-1 text-[10px] font-mono">
                      <span className="font-semibold text-white">{symbol} · INTRADAY / MOMENTUM · 1h</span>
                      <span className="text-blue-400">BB 20 + Volume</span>
                    </div>
                    <div className="flex-1 min-h-0">
                      {(intradayCandles.length > 0 ? intradayCandles : primaryCandles).length > 0 ? (
                        <StockChart
                          candles={intradayCandles.length > 0 ? intradayCandles : primaryCandles}
                          fillParent
                          mode="area"
                          showSMA={false}
                          showBB
                          showVolume
                        />
                      ) : (
                        <div className="flex h-full items-center justify-center text-xs text-[#6e7b8f]">No intraday bars</div>
                      )}
                    </div>
                  </div>
                )}
              </div>

              {/* Bottom Range Strip */}
              <div className="flex h-7 shrink-0 items-center justify-between border-t border-[#1a2230] bg-[#0b0f17] px-3 text-[10px] font-mono text-[#7c8798]">
                <div className="flex items-center gap-1.5">
                  {RANGES.map((r) => (
                    <button
                      key={r.label}
                      onClick={() => setRangeCount(r.count)}
                      className={`rounded px-1.5 py-0.5 ${
                        rangeCount === r.count ? "bg-[#1a2436] text-white" : "hover:text-white"
                      }`}
                    >
                      {r.label}
                    </button>
                  ))}
                </div>
                <div>{clockIST} · NSE {marketStatus}</div>
              </div>
            </>
          ) : centerTab === "signals" ? (
            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-white">AI Ensemble Prediction & Signal Inspector · {symbol}</h2>
                  <p className="text-xs text-[#7c8798]">Calibrated out-of-sample ensemble with risk & Phase 9 regime safety checks</p>
                </div>
                <Link href={`/stocks/${symbol}`} className="text-xs text-blue-400 hover:underline">
                  Full Analysis Page →
                </Link>
              </div>
              {prediction ? (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                  <div className="rounded border border-[#1d2636] bg-[#0b0f17] p-4 space-y-2 text-xs">
                    <div className="text-[10px] uppercase text-[#7c8798]">Ensemble Direction (1D)</div>
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-xl font-bold text-white">
                        {prediction.predicted_direction} · {(prediction.prob_up * 100).toFixed(1)}%
                      </span>
                      <Badge variant={prediction.confidence_flag === "LOW_CONFIDENCE" ? "warn" : "bull"}>
                        {prediction.confidence_flag}
                      </Badge>
                    </div>
                    <div className="font-mono text-[11px] text-[#94a3b8]">
                      Expected Return: {prediction.expected_return_low_pct}% to {prediction.expected_return_high_pct}%
                    </div>
                    <div className="font-mono text-[11px] text-[#94a3b8]">
                      Model Agreement: {(prediction.model_agreement * 100).toFixed(0)}% · Regime: {currentRegime}
                    </div>
                  </div>
                  <div className="rounded border border-[#1d2636] bg-[#0b0f17] p-4 lg:col-span-2 text-xs space-y-2">
                    <div className="text-[10px] uppercase text-[#7c8798]">Explainability & Causal Drivers</div>
                    <p className="text-[#cbd5e1] leading-relaxed">{prediction.explanation}</p>
                  </div>
                </div>
              ) : (
                <div className="rounded border border-[#1d2636] bg-[#0b0f17] p-6 text-xs text-[#7c8798]">
                  Loading prediction model output...
                </div>
              )}
            </div>
          ) : centerTab === "orders" ? (
            <div className="flex-1 overflow-y-auto p-4 space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">Simulated Paper Order Book</h2>
                <div className="flex items-center gap-2">
                  <button
                    onClick={sweepOrders}
                    className="rounded border border-[#243044] bg-[#131924] px-2.5 py-1 text-xs text-white hover:bg-[#1a2436]"
                  >
                    Sweep Open & SL/Target
                  </button>
                  <Link href="/paper-trading" className="text-xs text-blue-400 hover:underline">
                    Full Desk →
                  </Link>
                </div>
              </div>
              <div className="rounded border border-[#1d2636] bg-[#0b0f17] overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="border-b border-[#1a2230] bg-[#101622] text-[10px] uppercase text-[#7c8798]">
                    <tr>
                      <th className="px-3 py-2">Symbol</th>
                      <th className="px-3 py-2">Side / Type</th>
                      <th className="px-3 py-2 text-right">Filled / Qty</th>
                      <th className="px-3 py-2 text-right">Fill Price</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#151d2b]">
                    {orders.map((o) => (
                      <tr key={o.order_id}>
                        <td className="px-3 py-2 font-sans font-semibold text-white">{o.symbol}</td>
                        <td className={`px-3 py-2 ${o.side === "BUY" ? "text-emerald-400" : "text-red-400"}`}>
                          {o.side} · {o.order_type}
                        </td>
                        <td className="px-3 py-2 text-right">{o.filled_quantity ?? 0}/{o.quantity}</td>
                        <td className="px-3 py-2 text-right">{o.filled_price ? formatINR(o.filled_price) : "—"}</td>
                        <td className="px-3 py-2">
                          <Badge variant={o.status === "FILLED" ? "bull" : o.status === "REJECTED" ? "bear" : "warn"}>
                            {o.status}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-right">
                          {(o.status === "OPEN" || o.status === "PARTIAL") && (
                            <button
                              onClick={() => cancelOrder(o.order_id)}
                              className="rounded border border-red-500/40 px-2 py-0.5 text-[10px] text-red-400"
                            >
                              Cancel
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                    {orders.length === 0 && (
                      <tr>
                        <td colSpan={6} className="px-3 py-6 text-center font-sans text-[#7c8798]">
                          Sign in to route and view simulated paper orders.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          ) : (
            <div className="flex-1 overflow-y-auto p-4 space-y-4">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">Sector Performance & Market Regime Overview</h2>
                <Link href="/quant" className="text-xs text-blue-400 hover:underline">
                  Open Quant Lab →
                </Link>
              </div>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                {(overview?.sector_performance || []).map((sec: any) => (
                  <div key={sec.sector} className="rounded border border-[#1d2636] bg-[#0b0f17] p-3 text-xs">
                    <div className="text-[#8b95a5]">{sec.sector}</div>
                    <div className={`mt-1 font-mono text-base font-bold ${sec.avg_change_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                      {formatPct(sec.avg_change_pct)}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </main>

        {/* PANE 4: Right Quote, Order Buttons, Stats, Position & News Dock */}
        <aside className="flex w-80 shrink-0 flex-col border-l border-[#1a2230] bg-[#090d14] overflow-y-auto">
          {/* Quote Header */}
          <div className="border-b border-[#161e2b] p-3">
            <div className="flex items-center justify-between">
              <div className="text-[10px] font-semibold uppercase tracking-wider text-[#7c8798] truncate max-w-[180px]">
                {detail?.name || symbol}
              </div>
              <FreshnessBadge freshness={activeFreshness} />
            </div>
            <div className="mt-1 flex items-baseline justify-between">
              <div>
                <div className="font-mono text-xs text-[#94a3b8]">{symbol} · NSE</div>
                <div className={`font-mono text-2xl font-bold tabular-nums ${isUp ? "text-emerald-400" : "text-red-400"}`}>
                  {snap ? formatNum(snap.last_price) : "—"}
                </div>
                <div className={`font-mono text-xs tabular-nums ${isUp ? "text-emerald-400" : "text-red-400"}`}>
                  {snap ? `${snap.change >= 0 ? "+" : ""}${formatNum(snap.change)} (${formatPct(snap.change_pct)})` : "—"}
                </div>
              </div>
              <div className="text-right font-mono text-[10px] text-[#7c8798] space-y-0.5">
                <div>PREV <span className="text-white">{snap ? formatNum(snap.prev_close) : "—"}</span></div>
                <div>VWAP <span className="text-white">{snap?.vwap ? formatNum(snap.vwap) : "—"}</span></div>
                <div className="text-[9px] text-amber-300/80">{snap?.data_source || "MARKET DB"}</div>
              </div>
            </div>

            {/* Buy Order / Sell Order Buttons */}
            <div className="mt-3 grid grid-cols-2 gap-2">
              <button
                onClick={() => setTicketSide(ticketSide === "BUY" ? null : "BUY")}
                className="rounded bg-[#1d4ed8] py-1.5 text-xs font-semibold text-white hover:bg-[#2563eb] transition-colors"
              >
                Buy Order
              </button>
              <button
                onClick={() => setTicketSide(ticketSide === "SELL" ? null : "SELL")}
                className="rounded bg-[#e11d48] py-1.5 text-xs font-semibold text-white hover:bg-[#f43f5e] transition-colors"
              >
                Sell Order
              </button>
            </div>

            {/* Collapsible Inline Paper Order Ticket */}
            {ticketSide && (
              <form onSubmit={submitPaperOrder} className="mt-2.5 space-y-2 rounded border border-[#243044] bg-[#0e141f] p-2.5 text-[11px]">
                <div className="flex items-center justify-between font-semibold">
                  <span className={ticketSide === "BUY" ? "text-blue-400" : "text-rose-400"}>
                    SIMULATED {ticketSide} · {symbol}
                  </span>
                  <button type="button" onClick={() => setTicketSide(null)} className="text-[#7c8798] hover:text-white">
                    ✕
                  </button>
                </div>
                <div className="grid grid-cols-2 gap-1.5">
                  <select
                    value={orderType}
                    onChange={(e) => setOrderType(e.target.value as any)}
                    className="rounded border border-[#243044] bg-[#090d14] px-2 py-1 text-white"
                  >
                    <option value="MARKET">MARKET</option>
                    <option value="LIMIT">LIMIT</option>
                    <option value="STOP_LOSS">STOP_LOSS</option>
                    <option value="TARGET">TARGET</option>
                  </select>
                  <input
                    type="number"
                    min={1}
                    value={orderQty}
                    onChange={(e) => setOrderQty(Number(e.target.value))}
                    className="rounded border border-[#243044] bg-[#090d14] px-2 py-1 font-mono text-white"
                    placeholder="Qty"
                  />
                </div>
                {orderType !== "MARKET" && (
                  <input
                    type="number"
                    step="0.05"
                    value={orderLimit}
                    onChange={(e) => setOrderLimit(e.target.value)}
                    required
                    placeholder={`${orderType} Price (INR)`}
                    className="w-full rounded border border-[#243044] bg-[#090d14] px-2 py-1 font-mono text-white"
                  />
                )}
                <div className="grid grid-cols-2 gap-1.5">
                  <input
                    type="number"
                    step="0.05"
                    value={orderSL}
                    onChange={(e) => setOrderSL(e.target.value)}
                    placeholder="Stop Loss"
                    className="rounded border border-[#243044] bg-[#090d14] px-2 py-1 font-mono text-white"
                  />
                  <input
                    type="number"
                    step="0.05"
                    value={orderTarget}
                    onChange={(e) => setOrderTarget(e.target.value)}
                    placeholder="Target"
                    className="rounded border border-[#243044] bg-[#090d14] px-2 py-1 font-mono text-white"
                  />
                </div>
                <button
                  type="submit"
                  disabled={orderBusy}
                  className={`w-full rounded py-1.5 font-semibold text-white ${
                    ticketSide === "BUY" ? "bg-blue-600 hover:bg-blue-500" : "bg-rose-600 hover:bg-rose-500"
                  }`}
                >
                  {orderBusy ? "Routing..." : user ? `Submit Paper ${ticketSide}` : "Sign In to Trade"}
                </button>
              </form>
            )}

            {orderMsg && (
              <div
                className={`mt-2 rounded border p-2 text-[10px] ${
                  orderMsg.ok
                    ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                    : "border-red-500/40 bg-red-500/10 text-red-300"
                }`}
              >
                {orderMsg.text}
                {!user && (
                  <span>
                    {" "}
                    · <Link href="/login" className="underline text-blue-300">Sign In</Link>
                  </span>
                )}
              </div>
            )}
          </div>

          {/* Compact 2-Column Market & AI Stats */}
          <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 border-b border-[#161e2b] px-3 py-2.5 text-[11px]">
            <div className="flex justify-between">
              <span className="text-[#738094]">Open</span>
              <span className="font-mono text-white">{lastCandle ? formatNum(lastCandle.open) : "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#738094]">Volume</span>
              <span className="font-mono text-white">{snap?.volume ? (snap.volume / 1e6).toFixed(2) + "M" : "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#738094]">Prior Close</span>
              <span className="font-mono text-white">{prevCandle ? formatNum(prevCandle.close) : "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#738094]">Hist Vol</span>
              <span className="font-mono text-white">
                {latestInd?.volatility?.hist_volatility_20 ? `${latestInd.volatility.hist_volatility_20.toFixed(1)}%` : "—"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#738094]">High</span>
              <span className="font-mono text-white">{lastCandle ? formatNum(lastCandle.high) : "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#738094]">RSI (14)</span>
              <span className="font-mono text-white">
                {latestInd?.momentum?.rsi_14 ? latestInd.momentum.rsi_14.toFixed(1) : "—"}
              </span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#738094]">Low</span>
              <span className="font-mono text-white">{lastCandle ? formatNum(lastCandle.low) : "—"}</span>
            </div>
            <div className="flex justify-between">
              <span className="text-[#738094]">AI P(Up)</span>
              <span className="font-mono text-blue-400">
                {prediction ? `${(prediction.prob_up * 100).toFixed(1)}%` : "—"}
              </span>
            </div>
          </div>

          {/* Paper Position Card (Exact IBKR Style) OR AI Signal Summary */}
          <div className="border-b border-[#161e2b] p-3 text-xs">
            {heldPos ? (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">Position (Paper)</span>
                  <span className="font-mono text-[10px] text-[#7c8798]">{symbol}</span>
                </div>
                <div className="grid grid-cols-4 gap-1 text-[10px]">
                  <div>
                    <div className="text-[#738094]">Shares</div>
                    <div className="font-mono font-semibold text-white">{heldPos.quantity}</div>
                  </div>
                  <div>
                    <div className="text-[#738094]">Mkt Val</div>
                    <div className="font-mono font-semibold text-white">{formatNum(heldPos.market_value, 0)}</div>
                  </div>
                  <div>
                    <div className="text-[#738094]">Unrlz P&L</div>
                    <div className={`font-mono font-semibold ${heldPos.unrealized_pnl >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                      {formatNum(heldPos.unrealized_pnl, 0)}
                    </div>
                  </div>
                  <div>
                    <div className="text-[#738094]">Return</div>
                    <div className={`font-mono font-semibold ${heldPos.unrealized_pnl_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                      {formatPct(heldPos.unrealized_pnl_pct)}
                    </div>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-2 text-[10px] pt-1 border-t border-[#161e2b]">
                  <div className="flex justify-between">
                    <span className="text-[#738094]">Avg Price</span>
                    <span className="font-mono text-white">{formatNum(heldPos.avg_entry_price)}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-[#738094]">SL / Tgt</span>
                    <span className="font-mono text-white">
                      {heldPos.stop_loss ? formatNum(heldPos.stop_loss, 0) : "—"} / {heldPos.target_price ? formatNum(heldPos.target_price, 0) : "—"}
                    </span>
                  </div>
                </div>
                <button
                  onClick={closeHeldPosition}
                  disabled={orderBusy}
                  className="mt-1 w-full rounded bg-[#b91c1c] py-1 text-[11px] font-semibold text-white hover:bg-[#dc2626]"
                >
                  Close Position
                </button>
              </div>
            ) : (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">AI Signal Summary</span>
                  {prediction && (
                    <SignalBadge
                      classification={
                        prediction.confidence_flag === "LOW_CONFIDENCE"
                          ? "NEUTRAL"
                          : prediction.prob_up >= 0.64
                          ? "STRONG BULLISH"
                          : prediction.prob_up >= 0.55
                          ? "BULLISH"
                          : prediction.prob_up <= 0.36
                          ? "STRONG BEARISH"
                          : prediction.prob_up <= 0.45
                          ? "BEARISH"
                          : "NEUTRAL"
                      }
                    />
                  )}
                </div>
                <div className="flex justify-between text-[10px]">
                  <span className="text-[#738094]">Market Regime</span>
                  <span className="font-mono text-amber-300">{currentRegime}</span>
                </div>
                <div className="flex justify-between text-[10px]">
                  <span className="text-[#738094]">Forecast Range (1D)</span>
                  <span className="font-mono text-white">
                    {prediction ? `${prediction.expected_return_low_pct}% .. ${prediction.expected_return_high_pct}%` : "—"}
                  </span>
                </div>
              </div>
            )}
          </div>

          {/* Bottom Tabbed Intelligence Summaries & News */}
          <div className="flex flex-1 min-h-[180px] flex-col">
            <div className="flex items-center gap-3 border-b border-[#161e2b] px-3 pt-2 text-[11px]">
              <button
                onClick={() => setRightNewsTab("summaries")}
                className={`border-b-2 pb-1.5 font-medium ${
                  rightNewsTab === "summaries" ? "border-blue-500 text-white" : "border-transparent text-[#7c8798]"
                }`}
              >
                ✦ AI Summary
              </button>
              <button
                onClick={() => setRightNewsTab("news")}
                className={`border-b-2 pb-1.5 font-medium ${
                  rightNewsTab === "news" ? "border-blue-500 text-white" : "border-transparent text-[#7c8798]"
                }`}
              >
                Latest News ({newsItems.length})
              </button>
            </div>

            <div className="flex-1 overflow-y-auto p-3 text-[11px] leading-relaxed text-[#b6c2d2] space-y-2.5">
              {rightNewsTab === "summaries" ? (
                <>
                  <div className="rounded border border-[#192334] bg-[#0d131d] p-2.5">
                    <div className="mb-1 flex items-center justify-between text-[10px] text-[#7c8798]">
                      <span>AEGISQUANT ENSEMBLE ANALYSIS</span>
                      <span>{detail?.sector || "EQUITY"}</span>
                    </div>
                    <p>{prediction?.explanation || `Select ${symbol} or open AI Predictions to compute fresh ensemble drivers.`}</p>
                  </div>
                  {newsItems[0] && (
                    <div className="rounded border border-[#192334] bg-[#0d131d] p-2.5">
                      <div className="mb-1 flex items-center justify-between text-[10px]">
                        <span className="text-[#7c8798]">{newsItems[0].source}</span>
                        <span className={newsItems[0].sentiment_label === "POSITIVE" ? "text-emerald-400" : newsItems[0].sentiment_label === "NEGATIVE" ? "text-red-400" : "text-slate-400"}>
                          {newsItems[0].sentiment_label}
                        </span>
                      </div>
                      <div className="font-medium text-white">{newsItems[0].title}</div>
                    </div>
                  )}
                </>
              ) : (
                newsItems.map((n, i) => (
                  <div key={i} className="border-b border-[#161e2b] pb-2">
                    <div className="flex items-center justify-between text-[10px] text-[#7c8798]">
                      <span>{n.source} · {formatIST(n.published_at)}</span>
                      <span className={n.sentiment_label === "POSITIVE" ? "text-emerald-400" : n.sentiment_label === "NEGATIVE" ? "text-red-400" : "text-slate-400"}>
                        {n.sentiment_label}
                      </span>
                    </div>
                    <div className="mt-0.5 text-white">{n.title}</div>
                  </div>
                ))
              )}
              {rightNewsTab === "news" && newsItems.length === 0 && (
                <div className="text-[#7c8798]">No recent news items matched for {symbol}.</div>
              )}
            </div>
          </div>
        </aside>
      </div>

      {/* 3. BOTTOM MICRO STATUS BAR */}
      <footer className="flex h-6 shrink-0 items-center justify-between border-t border-[#1a2230] bg-[#0a0d13] px-3 text-[10px] font-mono text-[#7c8798]">
        <div className="flex items-center gap-2">
          <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
          <span className="text-emerald-400/90">NORMAL OPERATIONS</span>
          <span>·</span>
          <span>PAPER EXECUTION ONLY (NO REAL BROKER CONNECTED)</span>
        </div>
        <div className="hidden sm:flex items-center gap-3">
          <span>MARKET DATA: {activeFreshness}</span>
          <span>SESSION: {marketStatus}</span>
          <span>{clockIST}</span>
        </div>
      </footer>
    </div>
  );
}

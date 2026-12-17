"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  Brain,
  Briefcase,
  CandlestickChart,
  Cpu,
  History,
  LayoutDashboard,
  LogIn,
  LogOut,
  Menu,
  Newspaper,
  Radar,
  Settings,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import { apiFetch, getAuthToken, setAuthToken } from "@/lib/api";
import { UserProfile } from "@/lib/types";
import { cn, FreshnessBadge } from "@/components/ui/primitives";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/scanner", label: "Market Scanner", icon: Radar },
  { href: "/predictions", label: "AI Predictions", icon: Brain },
  { href: "/stocks", label: "Stock Analysis", icon: CandlestickChart },
  { href: "/signals", label: "Trading Signals", icon: TrendingUp },
  { href: "/portfolio", label: "Portfolio", icon: Briefcase },
  { href: "/paper-trading", label: "Paper Trading", icon: Activity },
  { href: "/backtesting", label: "Backtesting", icon: History },
  { href: "/news", label: "News Intelligence", icon: Newspaper },
  { href: "/models", label: "Model Performance", icon: Cpu },
  { href: "/accuracy", label: "Accuracy Dashboard", icon: BarChart3 },
  { href: "/quant", label: "Quant Lab", icon: Activity },
  { href: "/risk", label: "Risk Analytics", icon: ShieldAlert },
  { href: "/alerts", label: "Alerts & Health", icon: Bell },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function TerminalShell({
  children,
  marketStatus = "CLOSED",
  dataFreshness = "DEMO",
}: {
  children: React.ReactNode;
  marketStatus?: string;
  dataFreshness?: string;
}) {
  const pathname = usePathname();
  const router = useRouter();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [user, setUser] = useState<UserProfile | null>(null);
  const [unreadAlerts, setUnreadAlerts] = useState(0);

  useEffect(() => {
    const token = getAuthToken();
    if (!token) {
      setUser(null);
      setUnreadAlerts(0);
      return;
    }
    apiFetch<UserProfile>("/auth/me")
      .then((u) => {
        setUser(u);
        apiFetch<{ unread_count: number }>("/alerts?unread_only=true&limit=25")
          .then((a) => setUnreadAlerts(a.unread_count || 0))
          .catch(() => {});
      })
      .catch(() => {
        setAuthToken(null);
        setUser(null);
      });
  }, [pathname]);

  const handleLogout = () => {
    setAuthToken(null);
    setUser(null);
    router.push("/login");
  };

  return (
    <div className="flex min-h-screen bg-terminal-bg text-terminal-text">
      {/* Desktop Sidebar */}
      <aside className="hidden w-60 shrink-0 flex-col border-r border-terminal-border bg-terminal-surface lg:flex">
        <div className="flex h-14 items-center gap-2.5 border-b border-terminal-border px-4">
          <div className="flex h-7 w-7 items-center justify-center rounded bg-blue-600/20 text-blue-400 border border-blue-500/30">
            <BarChart3 className="h-4 w-4" />
          </div>
          <div>
            <div className="text-xs font-bold tracking-wider text-white">AEGISQUANT AI</div>
            <div className="text-[10px] text-terminal-muted">NSE / BSE QUANT TERMINAL</div>
          </div>
        </div>

        <nav className="flex-1 space-y-0.5 overflow-y-auto px-2.5 py-3">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              item.href === "/"
                ? pathname === "/"
                : pathname === item.href || pathname.startsWith(`${item.href}/`);
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium transition-colors",
                  active
                    ? "bg-blue-600/15 text-blue-400 border border-blue-500/25"
                    : "text-terminal-muted hover:bg-terminal-elevated hover:text-terminal-text border border-transparent"
                )}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="border-t border-terminal-border p-3 text-[11px] text-terminal-muted">
          <div className="flex items-center justify-between">
            <span>Execution Mode</span>
            <span className="font-mono text-amber-400">PAPER ONLY</span>
          </div>
          <div className="mt-1 text-[10px] text-terminal-muted/80">
            Probabilistic analytics. No real-money broker connected.
          </div>
        </div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 flex w-64 flex-col border-r border-terminal-border bg-terminal-surface">
            <div className="flex h-14 items-center justify-between border-b border-terminal-border px-4">
              <span className="text-xs font-bold tracking-wider">AEGISQUANT AI</span>
              <button onClick={() => setMobileOpen(false)} className="text-terminal-muted">
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav className="flex-1 space-y-0.5 overflow-y-auto p-2.5">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon;
                const active =
                  item.href === "/"
                    ? pathname === "/"
                    : pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                  <Link
                    key={item.href}
                    href={item.href}
                    onClick={() => setMobileOpen(false)}
                    className={cn(
                      "flex items-center gap-2.5 rounded-md px-3 py-2 text-xs font-medium",
                      active
                        ? "bg-blue-600/15 text-blue-400"
                        : "text-terminal-muted hover:bg-terminal-elevated hover:text-terminal-text"
                    )}
                  >
                    <Icon className="h-4 w-4" />
                    <span>{item.label}</span>
                  </Link>
                );
              })}
            </nav>
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-1 flex-col min-w-0">
        <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-terminal-border bg-terminal-surface/90 px-4 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="rounded p-1 text-terminal-muted hover:bg-terminal-elevated lg:hidden"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="flex items-center gap-2 text-xs">
              <span className="hidden text-terminal-muted sm:inline">NSE/BSE MARKET:</span>
              <span
                className={cn(
                  "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 font-mono text-[11px]",
                  marketStatus === "OPEN"
                    ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
                    : "border-terminal-border bg-terminal-elevated text-terminal-muted"
                )}
              >
                <span
                  className={cn(
                    "h-1.5 w-1.5 rounded-full",
                    marketStatus === "OPEN" ? "bg-emerald-400" : "bg-slate-400"
                  )}
                />
                {marketStatus}
              </span>
              <FreshnessBadge freshness={dataFreshness} />
            </div>
          </div>

          <div className="flex items-center gap-3">
            <Link
              href="/alerts"
              className="relative inline-flex items-center justify-center rounded border border-terminal-border bg-terminal-elevated p-1.5 text-terminal-muted hover:text-white"
              title="Alerts & Data Health"
            >
              <Bell className="h-4 w-4" />
              {unreadAlerts > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-amber-500 px-1 font-mono text-[9px] font-bold text-black">
                  {unreadAlerts}
                </span>
              )}
            </Link>
            {user ? (
              <div className="flex items-center gap-2.5">
                <div className="hidden text-right sm:block">
                  <div className="text-xs font-medium text-terminal-text">{user.full_name}</div>
                  <div className="text-[10px] uppercase text-terminal-muted">{user.role}</div>
                </div>
                <button
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1 rounded border border-terminal-border bg-terminal-elevated px-2.5 py-1 text-xs text-terminal-muted hover:text-white"
                >
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="hidden sm:inline">Sign Out</span>
                </button>
              </div>
            ) : (
              <Link
                href="/login"
                className="inline-flex items-center gap-1.5 rounded border border-blue-500/40 bg-blue-600/15 px-3 py-1.5 text-xs font-medium text-blue-400 hover:bg-blue-600/25"
              >
                <LogIn className="h-3.5 w-3.5" />
                <span>Sign In / Register</span>
              </Link>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 md:p-6 max-w-[1600px] w-full mx-auto">
          {children}
        </main>
      </div>
    </div>
  );
}

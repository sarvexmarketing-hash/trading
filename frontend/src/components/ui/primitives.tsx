import React from "react";
import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function Card({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "rounded-lg border border-terminal-border bg-terminal-surface/95 shadow-sm",
        className
      )}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  title,
  subtitle,
  action,
  className,
}: {
  title: string;
  subtitle?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <div
      className={cn(
        "flex items-center justify-between border-b border-terminal-border px-4 py-3",
        className
      )}
    >
      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wider text-terminal-text">
          {title}
        </h3>
        {subtitle && (
          <p className="mt-0.5 text-[11px] text-terminal-muted">{subtitle}</p>
        )}
      </div>
      {action && <div>{action}</div>}
    </div>
  );
}

export function Badge({
  children,
  variant = "neutral",
  className,
}: {
  children: React.ReactNode;
  variant?: "bull" | "bear" | "accent" | "warn" | "neutral";
  className?: string;
}) {
  const styles = {
    bull: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    bear: "border-red-500/30 bg-red-500/10 text-red-400",
    accent: "border-blue-500/30 bg-blue-500/10 text-blue-400",
    warn: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    neutral: "border-terminal-border bg-terminal-elevated text-terminal-muted",
  }[variant];

  return (
    <span
      className={cn(
        "inline-flex items-center rounded border px-2 py-0.5 text-[11px] font-medium tracking-wide",
        styles,
        className
      )}
    >
      {children}
    </span>
  );
}

export function SignalBadge({ classification }: { classification: string }) {
  if (classification.includes("STRONG BULLISH")) return <Badge variant="bull">STRONG BULLISH</Badge>;
  if (classification.includes("BULLISH")) return <Badge variant="bull">BULLISH</Badge>;
  if (classification.includes("STRONG BEARISH")) return <Badge variant="bear">STRONG BEARISH</Badge>;
  if (classification.includes("BEARISH")) return <Badge variant="bear">BEARISH</Badge>;
  return <Badge variant="neutral">NEUTRAL</Badge>;
}

export function FreshnessBadge({ freshness }: { freshness: string }) {
  const v =
    freshness === "LIVE"
      ? "bull"
      : freshness === "STALE" || freshness === "UNAVAILABLE"
      ? "bear"
      : freshness === "DELAYED"
      ? "warn"
      : "accent";
  return <Badge variant={v}>{freshness === "UNAVAILABLE" ? "DATA UNAVAILABLE" : `${freshness} DATA`}</Badge>;
}

export function Button({
  children,
  variant = "primary",
  className,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
}) {
  const styles = {
    primary: "bg-blue-600 text-white hover:bg-blue-500 border-blue-500/40",
    secondary: "bg-terminal-elevated text-terminal-text hover:bg-terminal-border border-terminal-border",
    danger: "bg-red-600/90 text-white hover:bg-red-500 border-red-500/40",
    ghost: "bg-transparent text-terminal-muted hover:text-terminal-text border-transparent",
  }[variant];

  return (
    <button
      {...props}
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-md border px-3 py-1.5 text-xs font-medium transition-colors disabled:opacity-50",
        styles,
        className
      )}
    >
      {children}
    </button>
  );
}

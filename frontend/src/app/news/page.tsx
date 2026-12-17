"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import { formatIST } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Card, CardHeader } from "@/components/ui/primitives";

export default function NewsPage() {
  const [data, setData] = useState<any>(null);

  useEffect(() => {
    apiFetch<any>("/news?limit=40").then(setData).catch(console.error);
  }, []);

  return (
    <TerminalShell>
      <div className="space-y-5">
        <div>
          <h1 className="text-lg font-semibold text-white">News & Market Sentiment Intelligence</h1>
          <p className="text-xs text-terminal-muted">
            FinBERT financial sentiment scoring, event impact analysis, and sector sentiment trends
          </p>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          <Card>
            <CardHeader title="Most Positive Stocks" />
            <div className="divide-y divide-terminal-border">
              {(data?.most_positive_stocks || []).map((s: any) => (
                <Link key={s.symbol} href={`/stocks/${s.symbol}`} className="flex justify-between px-4 py-2.5 text-xs hover:bg-terminal-elevated/50">
                  <span className="font-semibold text-white">{s.symbol}</span>
                  <span className="font-mono text-emerald-400">+{s.avg_sentiment.toFixed(2)} ({s.articles})</span>
                </Link>
              ))}
            </div>
          </Card>

          <Card>
            <CardHeader title="Most Negative Stocks" />
            <div className="divide-y divide-terminal-border">
              {(data?.most_negative_stocks || []).map((s: any) => (
                <Link key={s.symbol} href={`/stocks/${s.symbol}`} className="flex justify-between px-4 py-2.5 text-xs hover:bg-terminal-elevated/50">
                  <span className="font-semibold text-white">{s.symbol}</span>
                  <span className={`font-mono ${s.avg_sentiment < 0 ? "text-red-400" : "text-terminal-muted"}`}>
                    {s.avg_sentiment.toFixed(2)} ({s.articles})
                  </span>
                </Link>
              ))}
            </div>
          </Card>

          <Card>
            <CardHeader title="Sector Sentiment" />
            <div className="divide-y divide-terminal-border">
              {(data?.sector_sentiment || []).map((sec: any) => (
                <div key={sec.sector} className="flex justify-between px-4 py-2.5 text-xs">
                  <span className="text-white">{sec.sector}</span>
                  <span className={`font-mono ${sec.avg_sentiment >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                    {sec.avg_sentiment >= 0 ? "+" : ""}{sec.avg_sentiment.toFixed(2)}
                  </span>
                </div>
              ))}
            </div>
          </Card>
        </div>

        <Card>
          <CardHeader title="News Timeline & Impact Scoring" subtitle="All demo items are explicitly labeled DEMO" />
          <div className="divide-y divide-terminal-border">
            {(data?.articles || []).map((a: any) => (
              <div key={a.id} className="p-4 flex flex-col gap-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                  <div className="flex items-center gap-2">
                    <Link href={`/stocks/${a.symbol}`} className="font-bold text-blue-400 hover:underline">{a.symbol}</Link>
                    <Badge variant="neutral">{a.sector}</Badge>
                    <Badge variant="accent">{a.data_label}</Badge>
                    <span className="text-terminal-muted">{a.source} · {formatIST(a.published_at)}</span>
                  </div>
                  <div className="flex items-center gap-2 font-mono">
                    <span className="text-terminal-muted">Impact: {(a.impact_score * 100).toFixed(0)}%</span>
                    <Badge variant={a.sentiment_label === "positive" ? "bull" : a.sentiment_label === "negative" ? "bear" : "neutral"}>
                      {a.sentiment_label.toUpperCase()} ({a.net_score >= 0 ? "+" : ""}{a.net_score})
                    </Badge>
                  </div>
                </div>
                <div className="text-sm font-medium text-white">{a.title}</div>
                <p className="text-xs text-terminal-muted">{a.summary}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </TerminalShell>
  );
}

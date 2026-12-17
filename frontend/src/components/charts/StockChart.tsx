"use client";

import React, { useEffect, useRef } from "react";
import { createChart, ColorType, LineStyle, Time } from "lightweight-charts";
import { CandlePoint } from "@/lib/types";

export function StockChart({
  candles,
  height = 420,
  fillParent = false,
  mode = "candles",
  showSMA = true,
  showBB = false,
  showVolume = true,
  positionPrice = null,
  positionQty = null,
  stopLossPrice = null,
  targetPrice = null,
}: {
  candles: CandlePoint[];
  height?: number;
  fillParent?: boolean;
  mode?: "candles" | "area" | "line";
  showSMA?: boolean;
  showBB?: boolean;
  showVolume?: boolean;
  positionPrice?: number | null;
  positionQty?: number | null;
  stopLossPrice?: number | null;
  targetPrice?: number | null;
}) {
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el || candles.length === 0) return;

    const initH = fillParent ? Math.max(180, el.clientHeight || height) : height;
    const initW = Math.max(200, el.clientWidth || 400);

    const chart = createChart(el, {
      layout: {
        background: { type: ColorType.Solid, color: "#090c12" },
        textColor: "#8b95a5",
        fontFamily: "JetBrains Mono, ui-monospace, monospace",
        fontSize: 10,
      },
      grid: {
        vertLines: { color: "#141923" },
        horzLines: { color: "#141923" },
      },
      crosshair: {
        vertLine: { color: "#3b475c", labelBackgroundColor: "#1d4ed8" },
        horzLine: { color: "#3b475c", labelBackgroundColor: "#1d4ed8" },
      },
      width: initW,
      height: initH,
      rightPriceScale: {
        borderColor: "#1b222e",
        scaleMargins: { top: 0.08, bottom: showVolume ? 0.22 : 0.06 },
      },
      timeScale: {
        borderColor: "#1b222e",
        timeVisible: true,
      },
    });

    const toTime = (iso: string): Time => {
      return Math.floor(new Date(iso).getTime() / 1000) as Time;
    };

    const seen = new Set<number>();
    const clean = candles
      .filter((c) => {
        const t = Number(toTime(c.timestamp));
        if (!Number.isFinite(t) || seen.has(t)) return false;
        seen.add(t);
        return true;
      })
      .sort((a, b) => Number(toTime(a.timestamp)) - Number(toTime(b.timestamp)));

    let mainSeries: any;
    if (mode === "area") {
      mainSeries = chart.addAreaSeries({
        lineColor: "#3b82f6",
        topColor: "rgba(37, 99, 235, 0.28)",
        bottomColor: "rgba(37, 99, 235, 0.02)",
        lineWidth: 2,
      });
      mainSeries.setData(
        clean.map((c) => ({ time: toTime(c.timestamp), value: c.close }))
      );
    } else if (mode === "line") {
      mainSeries = chart.addLineSeries({
        color: "#60a5fa",
        lineWidth: 2,
      });
      mainSeries.setData(
        clean.map((c) => ({ time: toTime(c.timestamp), value: c.close }))
      );
    } else {
      mainSeries = chart.addCandlestickSeries({
        upColor: "#16a34a",
        downColor: "#dc2626",
        borderVisible: false,
        wickUpColor: "#22c55e",
        wickDownColor: "#ef4444",
      });
      mainSeries.setData(
        clean.map((c) => ({
          time: toTime(c.timestamp),
          open: c.open,
          high: c.high,
          low: c.low,
          close: c.close,
        }))
      );
    }

    if (showVolume) {
      const volumeSeries = chart.addHistogramSeries({
        priceFormat: { type: "volume" },
        priceScaleId: "volume",
      });
      chart.priceScale("volume").applyOptions({
        scaleMargins: { top: 0.82, bottom: 0 },
      });
      volumeSeries.setData(
        clean.map((c) => ({
          time: toTime(c.timestamp),
          value: c.volume,
          color: c.close >= c.open ? "rgba(22, 163, 74, 0.34)" : "rgba(220, 38, 38, 0.34)",
        }))
      );
    }

    if (showSMA) {
      const sma20Series = chart.addLineSeries({
        color: "#f59e0b",
        lineWidth: 1,
        priceLineVisible: false,
      });
      sma20Series.setData(
        clean
          .filter((c) => c.sma_20 !== null && c.sma_20 !== undefined)
          .map((c) => ({ time: toTime(c.timestamp), value: c.sma_20 as number }))
      );

      const sma50Series = chart.addLineSeries({
        color: "#38bdf8",
        lineWidth: 1,
        priceLineVisible: false,
      });
      sma50Series.setData(
        clean
          .filter((c) => c.sma_50 !== null && c.sma_50 !== undefined)
          .map((c) => ({ time: toTime(c.timestamp), value: c.sma_50 as number }))
      );
    }

    if (showBB) {
      const bbUp = chart.addLineSeries({
        color: "rgba(59, 130, 246, 0.65)",
        lineWidth: 1,
        priceLineVisible: false,
      });
      const bbLow = chart.addLineSeries({
        color: "rgba(59, 130, 246, 0.65)",
        lineWidth: 1,
        priceLineVisible: false,
      });
      bbUp.setData(
        clean
          .filter((c) => c.bb_upper !== null && c.bb_upper !== undefined)
          .map((c) => ({ time: toTime(c.timestamp), value: c.bb_upper as number }))
      );
      bbLow.setData(
        clean
          .filter((c) => c.bb_lower !== null && c.bb_lower !== undefined)
          .map((c) => ({ time: toTime(c.timestamp), value: c.bb_lower as number }))
      );
    }

    if (positionPrice && positionPrice > 0) {
      mainSeries.createPriceLine({
        price: positionPrice,
        color: "#3b82f6",
        lineWidth: 1,
        lineStyle: LineStyle.Dashed,
        axisLabelVisible: true,
        title: positionQty ? `POS ${positionQty}` : "POS",
      });
    }
    if (stopLossPrice && stopLossPrice > 0) {
      mainSeries.createPriceLine({
        price: stopLossPrice,
        color: "#ef4444",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: "SL",
      });
    }
    if (targetPrice && targetPrice > 0) {
      mainSeries.createPriceLine({
        price: targetPrice,
        color: "#10b981",
        lineWidth: 1,
        lineStyle: LineStyle.Dotted,
        axisLabelVisible: true,
        title: "TGT",
      });
    }

    chart.timeScale().fitContent();

    const ro = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const w = Math.floor(entry.contentRect.width);
        const h = fillParent ? Math.max(160, Math.floor(entry.contentRect.height)) : height;
        if (w > 50) {
          chart.applyOptions({ width: w, height: h });
        }
      }
    });
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.remove();
    };
  }, [candles, height, fillParent, mode, showSMA, showBB, showVolume, positionPrice, positionQty, stopLossPrice, targetPrice]);

  return <div ref={containerRef} className={fillParent ? "h-full w-full overflow-hidden" : "w-full overflow-hidden rounded"} />;
}

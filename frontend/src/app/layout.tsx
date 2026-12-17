import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AegisQuant AI | Institutional Stock Intelligence & Prediction Platform",
  description:
    "Multi-model quantitative stock market prediction, explainable trading signals, backtesting, paper trading, and risk analytics for NSE & BSE.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-terminal-bg text-terminal-text antialiased">
        {children}
      </body>
    </html>
  );
}

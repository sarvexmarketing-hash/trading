"use client";

import React, { useState } from "react";
import { useRouter } from "next/navigation";
import { apiFetch, setAuthToken } from "@/lib/api";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Button, Card, CardHeader } from "@/components/ui/primitives";

export default function LoginPage() {
  const router = useRouter();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const path = mode === "login" ? "/auth/login" : "/auth/register";
      const body = mode === "login" ? { email, password } : { email, full_name: fullName, password };
      const res = await apiFetch<{ access_token: string }>(path, {
        method: "POST",
        body: JSON.stringify(body),
      });
      setAuthToken(res.access_token);
      router.push("/portfolio");
    } catch (err: any) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <TerminalShell>
      <div className="mx-auto mt-10 max-w-md">
        <Card>
          <CardHeader
            title={mode === "login" ? "Sign In to AegisQuant AI" : "Create Trader Account"}
            subtitle="JWT-authenticated access to Paper Trading, Backtesting & Risk Settings"
          />
          <form onSubmit={submit} className="p-5 space-y-4 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setMode("login")}
                className={`rounded py-1.5 font-medium border ${
                  mode === "login"
                    ? "border-blue-500 bg-blue-600/20 text-blue-400"
                    : "border-terminal-border bg-terminal-elevated text-terminal-muted"
                }`}
              >
                Sign In
              </button>
              <button
                type="button"
                onClick={() => setMode("register")}
                className={`rounded py-1.5 font-medium border ${
                  mode === "register"
                    ? "border-blue-500 bg-blue-600/20 text-blue-400"
                    : "border-terminal-border bg-terminal-elevated text-terminal-muted"
                }`}
              >
                Register
              </button>
            </div>

            {mode === "register" && (
              <div>
                <label className="block text-[11px] text-terminal-muted mb-1">Full Name</label>
                <input
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                  placeholder="Aarav Mehta"
                  className="w-full rounded border border-terminal-border bg-terminal-bg px-3 py-2 text-white"
                />
              </div>
            )}

            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Email Address</label>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                required
                placeholder="trader@aegisquant.in"
                className="w-full rounded border border-terminal-border bg-terminal-bg px-3 py-2 text-white"
              />
            </div>

            <div>
              <label className="block text-[11px] text-terminal-muted mb-1">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                minLength={8}
                placeholder="Minimum 8 characters"
                className="w-full rounded border border-terminal-border bg-terminal-bg px-3 py-2 text-white"
              />
            </div>

            {error && <p className="text-red-400">{error}</p>}

            <Button type="submit" disabled={loading} className="w-full py-2">
              {loading ? "Authenticating..." : mode === "login" ? "Sign In" : "Create Account"}
            </Button>

            {mode === "login" && (
              <div className="rounded border border-terminal-border bg-terminal-elevated/40 p-3 text-[11px] text-terminal-muted">
                <div>Bootstrap Demo Account (after running bootstrap):</div>
                <div className="mt-1 font-mono text-white">trader@aegisquant.in / AegisQuant#2026</div>
                <button
                  type="button"
                  onClick={() => {
                    setEmail("trader@aegisquant.in");
                    setPassword("AegisQuant#2026");
                  }}
                  className="mt-1.5 text-blue-400 hover:underline"
                >
                  Fill Demo Credentials
                </button>
              </div>
            )}
          </form>
        </Card>
      </div>
    </TerminalShell>
  );
}

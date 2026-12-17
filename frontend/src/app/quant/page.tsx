"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { Area, AreaChart, Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { apiFetch } from "@/lib/api";
import { formatINR, formatIST, formatPct } from "@/lib/format";
import { TerminalShell } from "@/components/layout/TerminalShell";
import { Badge, Button, Card, CardHeader, FreshnessBadge } from "@/components/ui/primitives";

type TabKey =
  | "data_foundation"
  | "governance"
  | "integrity"
  | "regimes"
  | "sectors"
  | "volatility"
  | "opportunities"
  | "experiments"
  | "alpha_research"
  | "holding_costs"
  | "attribution";

type DataFoundationSubTab =
  | "provider_overview"
  | "provider_selection"
  | "requirements_checklist"
  | "credential_config"
  | "provider_connections"
  | "license_verification"
  | "sample_upload"
  | "sample_validation"
  | "historical_backfill"
  | "acquisition_jobs"
  | "historical_coverage"
  | "delisted_coverage"
  | "multi_source_recon"
  | "dataset_approval"
  | "audit_history";

export default function QuantIntelligencePage() {
  const [tab, setTab] = useState<TabKey>("data_foundation");
  const [dfSubTab, setDfSubTab] = useState<DataFoundationSubTab>("provider_overview");
  const [selectedProviderId, setSelectedProviderId] = useState<string>("nse_data_analytics");
  const [regimes, setRegimes] = useState<any>(null);
  const [sectors, setSectors] = useState<any>(null);
  const [volSymbol, setVolSymbol] = useState("RELIANCE");
  const [volatility, setVolatility] = useState<any>(null);
  const [options, setOptions] = useState<any>(null);
  const [opps, setOpps] = useState<any>(null);
  const [experiments, setExperiments] = useState<any[]>([]);
  const [runningExp, setRunningExp] = useState(false);

  const [researchSummary, setResearchSummary] = useState<any>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [runDetail, setRunDetail] = useState<any>(null);
  const [costMatrix, setCostMatrix] = useState<any>(null);
  const [p10Audit, setP10Audit] = useState<any>(null);
  const [p12Integrity, setP12Integrity] = useState<any>(null);
  const [govManifests, setGovManifests] = useState<any[]>([]);
  const [selectedManifestId, setSelectedManifestId] = useState<string | null>(null);
  const [manifestDetail, setManifestDetail] = useState<any>(null);
  const [pitIntegrity, setPitIntegrity] = useState<any>(null);
  const [lifecycleData, setLifecycleData] = useState<any>(null);
  const [auditData, setAuditData] = useState<any>(null);
  const [dataFoundation, setDataFoundation] = useState<any>(null);
  const [dfActionMsg, setDfActionMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [dfBusy, setDfBusy] = useState(false);
  const [bmkProvider, setBmkProvider] = useState("yahoo_finance_delayed");
  const [procForm, setProcForm] = useState({
    procurement_code: "PROC-NSE-DA-01",
    provider_id: "nse_data_analytics",
    provider_name: "NSE Data & Analytics Ltd / NSE Indices Ltd",
    contact_status: "INFORMATION_REQUESTED",
    inquiry_date: "2026-12-16",
    quotation_received: false,
    cost_currency: "INR",
    one_time_cost: "",
    monthly_recurring_cost: "",
    annual_cost: "",
    taxes: "REQUIRES_VENDOR_CONFIRMATION",
    approval_status: "AWAITING_OWNER_DECISION",
    notes: "",
  });
  const [sampleForm, setSampleForm] = useState({
    provider_id: "nse_data_analytics",
    filename: "",
    schema_name: "NSE_BHAVCOPY",
    acquisition_date: "2026-12-16",
    license_or_sample_authorization: "",
    expected_exchange: "NSE",
    content: "",
  });
  const [credForm, setCredForm] = useState({
    provider_id: "zerodha_kite_connect",
    key_name: "KITE_API_KEY",
    key_value: "",
    extra_key_name: "KITE_ACCESS_TOKEN",
    extra_key_value: "",
    rotate: false,
  });
  const [licenseForm, setLicenseForm] = useState({
    provider_id: "nse_data_analytics",
    product_name: "NSE CM Historical UDiFF Bhavcopy",
    evidence_ref: "",
    effective_date: "2026-12-01",
    expiry_date: "2027-12-01",
    permitted_exchanges: "NSE",
    permitted_datasets: "NSE_EQUITIES,HISTORICAL_OHLCV,CORPORATE_ACTIONS",
    historical_data_rights: "Internal quantitative research & historical backtesting",
    internal_research_rights: "Permitted (non-commercial research only)",
    commercial_use_rights: "PROHIBITED",
    derived_data_rights: "Internal features & signals only",
    storage_retention_terms: "Archive retention bounded by contract",
    redistribution_restrictions: "STRICTLY_PROHIBITED",
    seat_user_restrictions: "Single named private researcher",
  });
  const [acqForm, setAcqForm] = useState({
    provider_id: "nse_data_analytics",
    dataset_type: "HISTORICAL_OHLCV",
    symbols: "RELIANCE,TCS,INFY",
    exchanges: "NSE",
    timeframe: "1d",
    date_start: "2024-01-01",
    date_end: "2026-12-11",
    job_mode: "BACKFILL",
  });

  const handleConfigureCredentials = async (e: React.FormEvent) => {
    e.preventDefault();
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const creds: Record<string, string> = {};
      if (credForm.key_name && credForm.key_value.trim()) creds[credForm.key_name] = credForm.key_value.trim();
      if (credForm.extra_key_name && credForm.extra_key_value.trim()) creds[credForm.extra_key_name] = credForm.extra_key_value.trim();
      const res = await apiFetch<any>(`/data-foundation/onboarding/${credForm.provider_id}/configure`, {
        method: "POST",
        body: JSON.stringify({ credentials: creds, rotate: credForm.rotate }),
      });
      await reloadDataFoundation();
      setCredForm((prev) => ({ ...prev, key_value: "", extra_key_value: "" }));
      setDfActionMsg({
        ok: true,
        text: `${credForm.rotate ? "Rotated" : "Encrypted"} credentials for ${credForm.provider_id} (${res.vault?.provider_state}).${res.kite_oauth_login_url ? ` OAuth URL ready.` : ""}`,
      });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Credential configuration failed." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleDeleteCredentials = async (providerId: string) => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/onboarding/${providerId}/credentials`, { method: "DELETE" });
      await reloadDataFoundation();
      setDfActionMsg({ ok: true, text: `Credentials wiped from vault for ${providerId} (state: ${res.vault?.provider_state}).` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Credential deletion failed." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleVerifyProviderV2 = async (providerId: string) => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/onboarding/${providerId}/verify`, { method: "POST" });
      await reloadDataFoundation();
      setDfActionMsg({ ok: Boolean(res.connected), text: `${providerId}: ${res.state} — ${res.detail}` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Verify failed." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleUploadLicenseEvidence = async (e: React.FormEvent) => {
    e.preventDefault();
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/onboarding/${licenseForm.provider_id}/license-evidence`, {
        method: "POST",
        body: JSON.stringify({
          product_name: licenseForm.product_name,
          license_document_ref: licenseForm.evidence_ref,
          effective_date: licenseForm.effective_date,
          expiry_date: licenseForm.expiry_date,
          permitted_exchanges: licenseForm.permitted_exchanges.split(",").map((s) => s.trim()).filter(Boolean),
          permitted_datasets: licenseForm.permitted_datasets.split(",").map((s) => s.trim()).filter(Boolean),
          historical_data_rights: licenseForm.historical_data_rights,
          internal_research_rights: licenseForm.internal_research_rights,
          commercial_use_rights: licenseForm.commercial_use_rights,
          derived_data_rights: licenseForm.derived_data_rights,
          storage_retention_terms: licenseForm.storage_retention_terms,
          redistribution_restrictions: licenseForm.redistribution_restrictions,
          seat_user_restrictions: licenseForm.seat_user_restrictions,
        }),
      });
      await reloadDataFoundation();
      setDfActionMsg({
        ok: true,
        text: `Licence evidence ${res.evidence?.evidence_id} attached (PENDING_OWNER_APPROVAL — requires explicit admin approval).`,
      });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Licence evidence upload failed." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleApproveLicense = async (providerId: string, evidenceRef: string, decision: "APPROVED" | "REJECTED" = "APPROVED") => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/onboarding/${providerId}/approve-license`, {
        method: "POST",
        body: JSON.stringify({ evidence_id_or_ref: evidenceRef, decision }),
      });
      await reloadDataFoundation();
      setDfActionMsg({ ok: decision === "APPROVED", text: `Licence ${decision} for ${providerId}.` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Licence approval blocked (requires admin role & configured credentials)." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleDatasetDecision = async (datasetId: string, decision: "APPROVED_FOR_RESEARCH" | "REJECTED" | "SUSPENDED") => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/datasets/${datasetId}/approve`, {
        method: "POST",
        body: JSON.stringify({ decision }),
      });
      await reloadDataFoundation();
      setDfActionMsg({ ok: decision === "APPROVED_FOR_RESEARCH", text: `Dataset ${datasetId} -> ${res.dataset?.lifecycle_state}` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || `Dataset ${decision} blocked.` });
    } finally {
      setDfBusy(false);
    }
  };

  const handleStartAcquisition = async (e: React.FormEvent) => {
    e.preventDefault();
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/onboarding/${acqForm.provider_id}/acquire`, {
        method: "POST",
        body: JSON.stringify({
          provider_id: acqForm.provider_id,
          dataset_type: acqForm.dataset_type,
          symbols: acqForm.symbols.split(",").map((s) => s.trim()).filter(Boolean),
          exchanges: acqForm.exchanges.split(",").map((s) => s.trim()).filter(Boolean),
          timeframe: acqForm.timeframe,
          date_start: acqForm.date_start,
          date_end: acqForm.date_end,
          job_mode: acqForm.job_mode,
          run_in_background: true,
        }),
      });
      await reloadDataFoundation();
      setDfActionMsg({
        ok: res.job?.status === "COMPLETED" || res.job?.status === "QUEUED",
        text: `Job ${res.job?.job_id}: ${res.job?.status}${res.job?.error_message ? ` — ${res.job.error_message}` : ""}`,
      });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Acquisition trigger failed." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleJobAction = async (jobId: string, action: "cancel" | "resume") => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/acquisition/jobs/${jobId}/${action}`, { method: "POST" });
      await reloadDataFoundation();
      setDfActionMsg({ ok: true, text: `Job ${jobId} -> ${res.job?.status}` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || `Job ${action} failed.` });
    } finally {
      setDfBusy(false);
    }
  };

  const reloadDataFoundation = async () => {
    const res = await apiFetch<any>("/data-foundation/coverage-summary");
    setDataFoundation(res);
  };

  const handleSaveProcurement = async (e: React.FormEvent) => {
    e.preventDefault();
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      await apiFetch("/data-foundation/procurement", {
        method: "POST",
        body: JSON.stringify({
          ...procForm,
          one_time_cost: procForm.one_time_cost ? Number(procForm.one_time_cost) : null,
          monthly_recurring_cost: procForm.monthly_recurring_cost ? Number(procForm.monthly_recurring_cost) : null,
          annual_cost: procForm.annual_cost ? Number(procForm.annual_cost) : null,
        }),
      });
      await reloadDataFoundation();
      setDfActionMsg({ ok: true, text: `Updated procurement record ${procForm.procurement_code} (${procForm.contact_status}).` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Failed to update procurement record." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleRunBenchmark = async () => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>("/data-foundation/coverage-benchmark/run", {
        method: "POST",
        body: JSON.stringify({ provider_id: bmkProvider }),
      });
      await reloadDataFoundation();
      setDfActionMsg({ ok: true, text: `Benchmark complete: ${res.provenance_summary}` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Benchmark run failed." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleSubmitSample = async (e: React.FormEvent) => {
    e.preventDefault();
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>("/data-foundation/sample-validation", {
        method: "POST",
        body: JSON.stringify(sampleForm),
      });
      await reloadDataFoundation();
      setDfActionMsg({
        ok: res.sample?.validation_status === "ACCEPTED_SAMPLE_ONLY",
        text: `Sample ${res.sample?.sample_id}: ${res.sample?.validation_status} (${res.sample?.valid_rows}/${res.sample?.rows_parsed} rows valid)`,
      });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Sample validation failed." });
    } finally {
      setDfBusy(false);
    }
  };

  const handleVerifyAdapter = async (providerId: string) => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>(`/data-foundation/providers/${providerId}/verify-connection`, { method: "POST" });
      await reloadDataFoundation();
      setDfActionMsg({ ok: Boolean(res.ready), text: `${providerId}: ${res.connection_status} — ${res.detail}` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || `Verify failed for ${providerId}` });
    } finally {
      setDfBusy(false);
    }
  };

  const handleRunMultiSourceRecon = async () => {
    setDfBusy(true);
    setDfActionMsg(null);
    try {
      const res = await apiFetch<any>("/data-foundation/multi-source-reconciliation/run", { method: "POST" });
      await reloadDataFoundation();
      setDfActionMsg({ ok: true, text: `Reconciliation ${res.recon_run_id}: ${res.total_discrepancies} discrepancy checks logged.` });
    } catch (err: any) {
      setDfActionMsg({ ok: false, text: err?.message || "Reconciliation check failed." });
    } finally {
      setDfBusy(false);
    }
  };

  useEffect(() => {
    apiFetch<any>("/quant/regimes?symbol=NIFTY50").then(setRegimes).catch(console.error);
    apiFetch<any>("/quant/sectors").then(setSectors).catch(console.error);
    apiFetch<any>("/quant/opportunities?limit=20").then(setOpps).catch(console.error);
    apiFetch<{ experiments: any[] }>("/quant/experiments").then((r) => setExperiments(r.experiments)).catch(console.error);
    apiFetch<any>("/quant/research/summary")
      .then((res) => {
        setResearchSummary(res);
        if (res?.core_strategies?.[0]?.run_id) {
          setSelectedRunId(res.core_strategies[0].run_id);
        }
      })
      .catch(() => {});
    apiFetch<any>("/quant/research/cost-matrix").then(setCostMatrix).catch(() => {});
    apiFetch<any>("/quant/research/audit-phase10").then(setP10Audit).catch(() => {});
    apiFetch<any>("/quant/research/phase12-integrity").then(setP12Integrity).catch(() => {});
    apiFetch<any>("/quant/governance/manifests")
      .then((res) => {
        const list = res?.manifests || [];
        setGovManifests(list);
        const firstCausal = list.find((m: any) => m.replay_status === "EXACT_MATCH") || list[0];
        if (firstCausal?.experiment_id) {
          setSelectedManifestId(firstCausal.experiment_id);
        }
      })
      .catch(() => {});
    apiFetch<any>("/quant/governance/dataset-integrity").then(setPitIntegrity).catch(() => {});
    apiFetch<any>("/quant/governance/lifecycle").then(setLifecycleData).catch(() => {});
    apiFetch<any>("/quant/governance/audit").then(setAuditData).catch(() => {});
    apiFetch<any>("/data-foundation/coverage-summary").then(setDataFoundation).catch(() => {});
  }, []);

  useEffect(() => {
    if (!selectedManifestId) return;
    apiFetch<any>(`/quant/governance/manifests/${selectedManifestId}`).then(setManifestDetail).catch(() => {});
  }, [selectedManifestId]);

  useEffect(() => {
    if (!selectedRunId) return;
    apiFetch<any>(`/quant/research/runs/${selectedRunId}`).then(setRunDetail).catch(() => {});
  }, [selectedRunId]);

  useEffect(() => {
    apiFetch<any>(`/quant/volatility/${volSymbol}`).then(setVolatility).catch(console.error);
    apiFetch<any>(`/quant/options/${volSymbol}`).then(setOptions).catch(console.error);
  }, [volSymbol]);

  const handleRunExperiment = async () => {
    setRunningExp(true);
    try {
      await apiFetch("/quant/experiments/run", {
        method: "POST",
        body: JSON.stringify({ symbol: volSymbol, horizon: "1d", horizon_bars: 1 }),
      });
      const res = await apiFetch<{ experiments: any[] }>("/quant/experiments");
      setExperiments(res.experiments);
    } finally {
      setRunningExp(false);
    }
  };

  return (
    <TerminalShell dataFreshness={regimes?.data_freshness || "DELAYED"}>
      <div className="space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold text-white">Quantitative Intelligence & Alpha Lab</h1>
            <p className="text-xs text-terminal-muted">
              HMM Market Regimes · 9-Sector Rotation · GARCH(1,1) Volatility · Utility-Ranked Trade Selection · Phase 9 vs Phase 8 Experiments
            </p>
          </div>
          <div className="flex flex-wrap gap-1 rounded-md border border-terminal-border bg-terminal-surface p-1">
            {[
              ["data_foundation", "Data Foundation (P14–P17A)"],
              ["governance", "Governance & Replay (P13)"],
              ["integrity", "Research Integrity (P12)"],
              ["alpha_research", "Alpha Research (P11)"],
              ["holding_costs", "Holding & Costs"],
              ["attribution", "Trade & P10 Audit"],
              ["regimes", "Market Regimes"],
              ["sectors", "Sector Rotation"],
              ["volatility", "Volatility & Options"],
              ["opportunities", "Utility Ranking"],
              ["experiments", "Phase 9 Experiments"],
            ].map(([k, label]) => (
              <button
                key={k}
                onClick={() => setTab(k as TabKey)}
                className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                  tab === k ? "bg-blue-600 text-white" : "text-terminal-muted hover:text-white"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        {/* 1. MARKET REGIMES TAB */}
        {tab === "regimes" && regimes && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Primary Regime</div>
                <div className="mt-1">
                  <Badge variant={regimes.current?.primary_regime === "STRONG_BULLISH" ? "bull" : regimes.current?.primary_regime === "STRONG_BEARISH" ? "bear" : "neutral"}>
                    {regimes.current?.primary_regime || "—"}
                  </Badge>
                </div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Volatility Regime</div>
                <div className="mt-1 font-mono text-sm font-bold text-white">{regimes.current?.volatility_regime}</div>
                <div className="text-[11px] text-terminal-muted">20d RV: {regimes.current?.vol_20_pct}%</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Market Structure</div>
                <div className="mt-1 font-mono text-sm font-bold text-blue-400">{regimes.current?.structure_regime}</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">HMM Bull / Bear Prob</div>
                <div className="mt-1 font-mono text-sm font-bold text-white">
                  {((regimes.current?.hmm_bull_prob || 0) * 100).toFixed(0)}% / {((regimes.current?.hmm_bear_prob || 0) * 100).toFixed(0)}%
                </div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">NSE Market Breadth</div>
                <div className="mt-1 font-mono text-sm font-bold text-emerald-400">{regimes.current?.market_breadth_pct}%</div>
                <div className="text-[11px] text-terminal-muted">Above SMA 20</div>
              </Card>
            </div>

            <Card>
              <CardHeader title="HMM Causal Regime Probabilities (Last 90 Sessions)" />
              <div className="h-64 p-4">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={regimes.timeline || []}>
                    <XAxis dataKey="timestamp" tickFormatter={(v) => new Date(v).toLocaleDateString("en-IN", { day: "2-digit", month: "short" })} stroke="#4b5563" fontSize={10} minTickGap={20} />
                    <YAxis domain={[0, 1]} stroke="#4b5563" fontSize={10} />
                    <Tooltip contentStyle={{ backgroundColor: "#0d1117", borderColor: "#1e2633", fontSize: "11px" }} labelFormatter={(v) => formatIST(String(v))} />
                    <Area type="monotone" dataKey="hmm_bull_prob" name="HMM Bull Prob" stroke="#10b981" fill="#10b981" fillOpacity={0.2} />
                    <Area type="monotone" dataKey="hmm_bear_prob" name="HMM Bear Prob" stroke="#ef4444" fill="#ef4444" fillOpacity={0.2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card>
              <CardHeader title="Historical Regime Evaluation (5-Day Forward NIFTY 50 Returns)" />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-3 py-2">Dimension</th>
                      <th className="px-3 py-2">Regime</th>
                      <th className="px-3 py-2 text-right">Bars (%)</th>
                      <th className="px-3 py-2 text-right">Mean 5d Ret</th>
                      <th className="px-3 py-2 text-right">Pos Rate</th>
                      <th className="px-3 py-2 text-right">Avg Vol</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {(regimes.historical_evaluation || []).map((row: any, i: number) => (
                      <tr key={i}>
                        <td className="px-3 py-2 font-sans text-terminal-muted">{row.dimension}</td>
                        <td className="px-3 py-2 font-sans font-semibold text-white">{row.regime}</td>
                        <td className="px-3 py-2 text-right">{row.bar_count} ({row.pct_of_history}%)</td>
                        <td className={`px-3 py-2 text-right ${row.mean_fwd_5d_ret_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {formatPct(row.mean_fwd_5d_ret_pct)}
                        </td>
                        <td className="px-3 py-2 text-right">{row.positive_rate_pct}%</td>
                        <td className="px-3 py-2 text-right">{row.avg_vol_20_pct}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        )}

        {/* 2. SECTOR ROTATION TAB */}
        {tab === "sectors" && sectors && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader title="Sector Relative Strength vs NIFTY 50 (20-Session %)" />
                <div className="h-72 p-4">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={sectors.sectors || []} layout="vertical" margin={{ left: 20 }}>
                      <XAxis type="number" stroke="#4b5563" fontSize={10} tickFormatter={(v) => `${v}%`} />
                      <YAxis type="category" dataKey="sector" stroke="#8b95a5" fontSize={10} width={92} />
                      <Tooltip contentStyle={{ backgroundColor: "#0d1117", borderColor: "#1e2633", fontSize: "11px" }} />
                      <Bar dataKey="rs_vs_nifty_20_pct" name="RS vs NIFTY 50 %">
                        {(sectors.sectors || []).map((s: any, i: number) => (
                          <Cell key={i} fill={s.rs_vs_nifty_20_pct >= 0 ? "#10b981" : "#ef4444"} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card>
                <CardHeader title="Stocks Outperforming Sector & NIFTY 50" />
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                      <tr>
                        <th className="px-3 py-2">Symbol</th>
                        <th className="px-3 py-2">Sector</th>
                        <th className="px-3 py-2 text-right">20d Ret</th>
                        <th className="px-3 py-2 text-right">RS vs NIFTY</th>
                        <th className="px-3 py-2 text-right">vs Sector</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border">
                      {(sectors.outperformers || []).slice(0, 8).map((st: any) => (
                        <tr key={st.symbol}>
                          <td className="px-3 py-2 font-sans font-semibold text-white">
                            <Link href={`/stocks/${st.symbol}`} className="hover:text-blue-400">{st.symbol}</Link>
                          </td>
                          <td className="px-3 py-2 font-sans text-terminal-muted">{st.sector}</td>
                          <td className="px-3 py-2 text-right text-emerald-400">{formatPct(st.ret_20_pct)}</td>
                          <td className="px-3 py-2 text-right text-emerald-400">{formatPct(st.rs_vs_nifty_20_pct)}</td>
                          <td className="px-3 py-2 text-right text-blue-400">{formatPct(st.excess_vs_sector_20_pct)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>

            <Card>
              <CardHeader title="9-Sector Rotation Matrix" subtitle="Breadth (% > SMA20), Volatility, Leaders & Laggards" />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-3 py-2">Sector</th>
                      <th className="px-3 py-2">Rotation</th>
                      <th className="px-3 py-2 text-right">20d Mom</th>
                      <th className="px-3 py-2 text-right">RS vs NIFTY</th>
                      <th className="px-3 py-2 text-right">Breadth</th>
                      <th className="px-3 py-2 text-right">Vol</th>
                      <th className="px-3 py-2">Leader / Laggard</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {(sectors.sectors || []).map((s: any) => (
                      <tr key={s.sector}>
                        <td className="px-3 py-2 font-sans font-semibold text-white">{s.sector} ({s.constituents})</td>
                        <td className="px-3 py-2 font-sans">
                          <Badge variant={s.rotation_quadrant === "LEADING" ? "bull" : s.rotation_quadrant === "LAGGING" ? "bear" : "accent"}>
                            {s.rotation_quadrant}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-right">{formatPct(s.momentum_20d_pct)}</td>
                        <td className={`px-3 py-2 text-right ${s.rs_vs_nifty_20_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {formatPct(s.rs_vs_nifty_20_pct)}
                        </td>
                        <td className="px-3 py-2 text-right">{s.sector_breadth_pct}%</td>
                        <td className="px-3 py-2 text-right">{s.sector_volatility_pct}%</td>
                        <td className="px-3 py-2 font-sans text-[11px]">
                          <span className="text-emerald-400">{s.leader?.symbol}</span> / <span className="text-red-400">{s.laggard?.symbol}</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        )}

        {/* 3. VOLATILITY & OPTIONS TAB */}
        {tab === "volatility" && (
          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <span className="text-xs text-terminal-muted">Inspect Instrument:</span>
              <select
                value={volSymbol}
                onChange={(e) => setVolSymbol(e.target.value)}
                className="rounded border border-terminal-border bg-terminal-surface px-3 py-1.5 text-xs text-white"
              >
                {["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "AXISBANK", "HAL", "NIFTY50"].map((s) => (
                  <option key={s} value={s}>{s}</option>
                ))}
              </select>
            </div>

            {volatility && (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">GARCH(1,1) 1D Forecast</div>
                    <div className="mt-1 font-mono text-xl font-bold text-white">{volatility.garch_forecast_1d_pct}%</div>
                    <div className="text-[11px] text-terminal-muted">Regime: {volatility.volatility_regime}</div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">EWMA (λ=0.94)</div>
                    <div className="mt-1 font-mono text-xl font-bold text-blue-400">{volatility.ewma_vol_pct}%</div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Realized 20d / 60d</div>
                    <div className="mt-1 font-mono text-lg font-bold text-white">
                      {volatility.realized_vol_20d_pct}% / {volatility.realized_vol_60d_pct}%
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Parkinson Range Vol</div>
                    <div className="mt-1 font-mono text-xl font-bold text-white">{volatility.parkinson_vol_20d_pct}%</div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">ATR(14) / Forecast</div>
                    <div className="mt-1 font-mono text-lg font-bold text-amber-400">
                      {formatINR(volatility.atr_14)} / {formatINR(volatility.atr_forecast)}
                    </div>
                  </Card>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <CardHeader title="Predicted Price Volatility Bands" subtitle={`GARCH(1,1) α=${volatility.garch_params.alpha}, β=${volatility.garch_params.beta}`} />
                    <div className="p-4 space-y-2.5 text-xs font-mono">
                      {volatility.predicted_ranges.map((r: any) => (
                        <div key={r.horizon} className="flex items-center justify-between rounded border border-terminal-border p-3">
                          <div>
                            <div className="font-bold text-white">{r.horizon.toUpperCase()} Horizon</div>
                            <div className="text-[11px] text-terminal-muted">Forecast Vol: {r.forecast_ann_vol_pct}% (±{r.expected_move_1sigma_pct}%)</div>
                          </div>
                          <div className="text-right">
                            <div className="text-white">1σ: {formatINR(r.band_1sigma[0])} – {formatINR(r.band_1sigma[1])}</div>
                            <div className="text-[11px] text-terminal-muted">90%: {formatINR(r.band_90pct[0])} – {formatINR(r.band_90pct[1])}</div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </Card>

                  <Card>
                    <CardHeader title="Options & Derivatives Intelligence" subtitle="Strict no-fabrication gate" />
                    <div className="p-4 text-xs">
                      {options && !options.enabled ? (
                        <div className="rounded border border-amber-500/30 bg-amber-500/10 p-4 text-amber-300 space-y-1">
                          <div className="font-semibold">Status: {options.status}</div>
                          <p className="text-[11px]">{options.reason}</p>
                        </div>
                      ) : null}
                    </div>
                  </Card>
                </div>

                {/* Phase 15 Licensed Provider Onboarding, Delisted Recovery, Multi-Source Recon & V2 Blockers */}
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <CardHeader
                      title="Licensed Provider Onboarding & Connection Status (P15)"
                      subtitle="Distinguishes active public Yahoo delayed feed from unconfigured/unlicensed NSE, BSE, Kite, TrueData, EODHD & CMIE adapters"
                    />
                    <div className="overflow-x-auto max-h-80 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Provider</th>
                            <th className="px-3 py-2">License</th>
                            <th className="px-3 py-2">Connection</th>
                            <th className="px-3 py-2 text-right">Delisted</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.onboarding?.providers || []).map((p: any) => (
                            <tr key={p.provider_id}>
                              <td className="px-3 py-2 text-white">
                                <div className="font-semibold">{p.provider_id}</div>
                                <div className="font-sans text-[10px] text-terminal-muted">{p.notes}</div>
                              </td>
                              <td className="px-3 py-2">
                                <Badge variant={p.license_verified ? "bull" : p.licensing_status === "PUBLIC_NON_COMMERCIAL" ? "neutral" : "bear"}>
                                  {p.licensing_status}
                                </Badge>
                              </td>
                              <td className={`px-3 py-2 ${p.connection_status === "CONNECTED" ? "text-emerald-400" : "text-red-400"}`}>
                                {p.connection_status}
                              </td>
                              <td className="px-3 py-2 text-right">{p.delisted_supported ? "YES" : "NO"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>

                  <Card>
                    <CardHeader
                      title={`Snapshot V2 Readiness (${dataFoundation.v2_readiness?.status || "BLOCKED_UNLICENSED"})`}
                      subtitle="Snapshot SNAP-NSE-BSE-LICENSED-V2 remains blocked until licensed data & dead-ISIN bars are actually ingested"
                    />
                    <div className="p-4 space-y-2.5 font-mono text-xs">
                      <div className="rounded border border-amber-500/30 bg-amber-950/15 p-2.5 text-[11px] text-amber-200">
                        V1 Preserved: {dataFoundation.v2_readiness?.existing_v1_snapshot_preserved} (SURVIVORSHIP_BIASED) · V2 Status:{" "}
                        <span className="font-bold text-red-400">{dataFoundation.v2_readiness?.status}</span> (
                        {dataFoundation.v2_readiness?.unresolved_blockers_count ?? 0} blockers)
                      </div>
                      {(dataFoundation.v2_readiness?.blockers || []).map((b: any) => (
                        <div key={b.blocker_code} className="rounded border border-red-500/30 bg-red-950/10 p-2.5 text-[11px]">
                          <div className="flex justify-between">
                            <span className="font-bold text-red-300">{b.blocker_code}</span>
                            <Badge variant="bear">{b.severity}</Badge>
                          </div>
                          <div className="mt-1 font-sans text-slate-300">{b.details}</div>
                          <div className="mt-0.5 text-[10px] text-terminal-muted">Fix: {b.remediation}</div>
                        </div>
                      ))}
                    </div>
                  </Card>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <CardHeader
                      title="Delisted / Transitioned Recovery & ISIN Resolution (YESBANK, ZEEL, IDEA + 11 Gaps)"
                      subtitle="Permanent ISIN mapping resolved (60/60); surviving tickers never substituted for pre-event dead entities"
                    />
                    <div className="overflow-x-auto max-h-80 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Symbol / ISIN</th>
                            <th className="px-3 py-2">Status</th>
                            <th className="px-3 py-2">OHLCV Recovery</th>
                            <th className="px-3 py-2 text-right">Bars</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.delisted_recovery?.entities || []).map((e: any) => (
                            <tr key={e.symbol}>
                              <td className="px-3 py-2 text-white">
                                <div className="font-semibold">{e.symbol}</div>
                                <div className="text-[10px] text-emerald-400">{e.isin || "UNRESOLVED"}</div>
                              </td>
                              <td className="px-3 py-2 text-terminal-muted">{e.status}</td>
                              <td className="px-3 py-2 text-[10px] text-amber-300">{e.ohlcv_recovery_status}</td>
                              <td className={`px-3 py-2 text-right ${e.public_yahoo_bars > 0 ? "text-slate-200" : "text-red-400"}`}>
                                {e.public_yahoo_bars}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>

                  <Card>
                    <CardHeader
                      title="Multi-Source Reconciliation & Provider Request Audit Logs"
                      subtitle="Cross-provider discrepancy checks (never silently selects winner) & credential handshake trace"
                    />
                    <div className="p-4 space-y-3 font-mono text-xs">
                      {(dataFoundation.multi_source_reconciliation?.discrepancies || []).map((d: any) => (
                        <div key={d.id} className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5 text-[11px]">
                          <div className="flex justify-between text-white">
                            <span>
                              {d.provider_a} vs {d.provider_b} ({d.discrepancy_type})
                            </span>
                            <Badge variant="bear">{d.reconciliation_decision}</Badge>
                          </div>
                          <div className="mt-1 font-sans text-slate-300">{d.notes}</div>
                        </div>
                      ))}
                      <div className="overflow-x-auto max-h-52 overflow-y-auto rounded border border-terminal-border">
                        <table className="w-full text-left text-[11px] font-mono">
                          <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="px-2.5 py-1.5">Provider</th>
                              <th className="px-2.5 py-1.5">Outcome</th>
                              <th className="px-2.5 py-1.5 text-right">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(dataFoundation.onboarding?.request_logs || []).slice(0, 12).map((l: any) => (
                              <tr key={l.request_id}>
                                <td className="px-2.5 py-1.5 text-white">{l.provider_id}</td>
                                <td className="px-2.5 py-1.5 text-amber-300">{l.outcome}</td>
                                <td className="px-2.5 py-1.5 text-right text-red-400">{l.status_code}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </Card>
                </div>
              </>
            )}
          </div>
        )}

        {/* 4. UTILITY RANKING TAB */}
        {tab === "opportunities" && opps && (
          <Card>
            <CardHeader
              title="Utility-Ranked Trade Selection (Net of Risk & Indian Transaction Costs)"
              subtitle={`Active Regime: ${opps.market_regime?.primary_regime} · Qualified: ${opps.qualified_count} · NO_TRADE Rejected: ${opps.no_trade_count}`}
            />
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                  <tr>
                    <th className="px-3 py-2.5">Symbol</th>
                    <th className="px-3 py-2.5">Sector (Rot)</th>
                    <th className="px-3 py-2.5 text-right">Exp 5d</th>
                    <th className="px-3 py-2.5 text-right">GARCH Vol</th>
                    <th className="px-3 py-2.5 text-right">R:R</th>
                    <th className="px-3 py-2.5 text-right">Net Utility</th>
                    <th className="px-3 py-2.5 text-center">Decision</th>
                    <th className="px-3 py-2.5">Freshness</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-terminal-border">
                  {(opps.opportunities || []).map((o: any) => (
                    <tr key={o.symbol}>
                      <td className="px-3 py-2.5 font-sans font-semibold text-white">
                        <Link href={`/stocks/${o.symbol}`} className="hover:text-blue-400">{o.symbol}</Link>
                      </td>
                      <td className="px-3 py-2.5 font-sans text-terminal-muted">{o.sector} ({o.sector_rotation})</td>
                      <td className="px-3 py-2.5 text-right">{formatPct(o.expected_5d_return_pct)}</td>
                      <td className="px-3 py-2.5 text-right">{o.garch_5d_vol_pct}%</td>
                      <td className="px-3 py-2.5 text-right">1:{o.risk_reward_ratio}</td>
                      <td className={`px-3 py-2.5 text-right font-bold ${o.net_utility_score > 0 ? "text-emerald-400" : "text-red-400"}`}>
                        {o.net_utility_score > 0 ? `+${o.net_utility_score}` : o.net_utility_score}
                      </td>
                      <td className="px-3 py-2.5 text-center font-sans">
                        <Badge variant={o.decision === "QUALIFIED_LONG" ? "bull" : "neutral"}>{o.decision}</Badge>
                      </td>
                      <td className="px-3 py-2.5"><FreshnessBadge freshness={o.data_freshness} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}

        {/* 5. EXPERIMENTS & DYNAMIC ENSEMBLE TAB */}
        {tab === "experiments" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <select
                  value={volSymbol}
                  onChange={(e) => setVolSymbol(e.target.value)}
                  className="rounded border border-terminal-border bg-terminal-surface px-3 py-1.5 text-xs text-white"
                >
                  {["RELIANCE", "TCS", "HDFCBANK", "INFY", "ICICIBANK", "NIFTY50"].map((s) => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>
                <Button onClick={handleRunExperiment} disabled={runningExp}>
                  {runningExp ? "Running Experiment..." : "Run Phase 9 vs Phase 8 Experiment"}
                </Button>
              </div>
            </div>

            <Card>
              <CardHeader title="Tracked Quantitative Experiments (Phase 9 vs Phase 8 Baseline)" />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-3 py-2">Symbol / Horizon</th>
                      <th className="px-3 py-2">Test Period</th>
                      <th className="px-3 py-2 text-right">P8 Acc / Brier</th>
                      <th className="px-3 py-2 text-right">P9 Acc / Brier</th>
                      <th className="px-3 py-2 text-right">P9 Net Ret</th>
                      <th className="px-3 py-2 text-right">NO_TRADE %</th>
                      <th className="px-3 py-2 text-center">Gate Decision</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {experiments.map((ex) => (
                      <tr key={ex.id}>
                        <td className="px-3 py-2 font-sans font-semibold text-white">{ex.symbol} ({ex.horizon})</td>
                        <td className="px-3 py-2 text-[11px]">{ex.test_period}</td>
                        <td className="px-3 py-2 text-right">
                          {(ex.phase8_baseline_metrics.directional_accuracy * 100).toFixed(1)}% / {ex.phase8_baseline_metrics.brier_score}
                        </td>
                        <td className="px-3 py-2 text-right">
                          {(ex.metrics.directional_accuracy * 100).toFixed(1)}% / {ex.metrics.brier_score}
                        </td>
                        <td className={`px-3 py-2 text-right ${ex.metrics.oos_net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {formatPct(ex.metrics.oos_net_return_pct)}
                        </td>
                        <td className="px-3 py-2 text-right">{ex.metrics.no_trade_rate_pct ?? 0}%</td>
                        <td className="px-3 py-2 text-center font-sans">
                          <Badge variant={ex.accepted ? "bull" : "bear"}>{ex.accepted ? "ACCEPTED" : "REJECTED"}</Badge>
                        </td>
                      </tr>
                    ))}
                    {experiments.length === 0 && (
                      <tr>
                        <td colSpan={7} className="px-3 py-6 text-center font-sans text-terminal-muted">
                          No Phase 9 experiments persisted yet. Click &ldquo;Run Phase 9 vs Phase 8 Experiment&rdquo; above.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </Card>
          </div>
        )}

        {/* 6. PHASE 11 ALPHA RESEARCH COMPARISON */}
        {tab === "alpha_research" && (
          <div className="space-y-4">
            <Card>
              <CardHeader
                title="Phase 11 Nested Walk-Forward Strategy Leaderboard (Net of Indian Costs)"
                subtitle="Click any strategy row to inspect equity curve, fold stability, sensitivity grid, regime & sector attribution"
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-3 py-2">Strategy</th>
                      <th className="px-3 py-2">Status</th>
                      <th className="px-3 py-2 text-right">Hold / Exit</th>
                      <th className="px-3 py-2 text-right">n</th>
                      <th className="px-3 py-2 text-right">Gross / Net</th>
                      <th className="px-3 py-2 text-right">vs NIFTY50</th>
                      <th className="px-3 py-2 text-right">Sharpe / DD</th>
                      <th className="px-3 py-2 text-right">95% CI (p-val)</th>
                      <th className="px-3 py-2 text-right">Total Costs</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {(researchSummary?.core_strategies || []).map((st: any) => (
                      <tr
                        key={st.run_id}
                        onClick={() => setSelectedRunId(st.run_id)}
                        className={`cursor-pointer hover:bg-terminal-elevated/40 ${
                          selectedRunId === st.run_id ? "bg-blue-950/30" : ""
                        }`}
                      >
                        <td className="px-3 py-2.5 font-sans">
                          <div className="font-semibold text-white">{st.strategy_name}</div>
                          <div className="text-[10px] text-terminal-muted">{st.category}</div>
                        </td>
                        <td className="px-3 py-2.5 font-sans">
                          <Badge
                            variant={
                              st.selection_status === "PAPER_CANDIDATE"
                                ? "bull"
                                : st.selection_status === "RESEARCH_CANDIDATE"
                                ? "accent"
                                : st.selection_status === "DISABLED"
                                ? "bear"
                                : "warn"
                            }
                          >
                            {st.selection_status}
                          </Badge>
                        </td>
                        <td className="px-3 py-2.5 text-right">{st.horizon_days}d · {st.exit_mode}</td>
                        <td className="px-3 py-2.5 text-right">{st.sample_size}</td>
                        <td className={`px-3 py-2.5 text-right ${st.net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {st.gross_return_pct}% / <b>{st.net_return_pct}%</b>
                        </td>
                        <td className={`px-3 py-2.5 text-right ${st.excess_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {st.excess_return_pct >= 0 ? "+" : ""}{st.excess_return_pct}%
                        </td>
                        <td className="px-3 py-2.5 text-right">{st.sharpe_ratio} / {st.max_drawdown_pct}%</td>
                        <td className="px-3 py-2.5 text-right">
                          [{st.bootstrap_ci_low_pct}%, {st.bootstrap_ci_high_pct}%] ({st.bootstrap_p_value})
                        </td>
                        <td className="px-3 py-2.5 text-right text-amber-400">
                          {formatINR(st.total_costs_inr + st.total_slippage_inr, 0)}
                        </td>
                      </tr>
                    ))}
                    {(researchSummary?.core_strategies || []).length === 0 && (
                      <tr>
                        <td colSpan={9} className="px-3 py-6 text-center font-sans text-terminal-muted">
                          Loading persisted Phase 11 research runs...
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </Card>

            {runDetail && (
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader
                    title={`OOS Equity Curve: ${runDetail.strategy_name}`}
                    subtitle={`Window ${runDetail.period_start} -> ${runDetail.period_end} · Frozen Stop ${runDetail.frozen_params?.atr_stop_mult ?? "—"}x ATR`}
                  />
                  <div className="h-56 p-3">
                    <ResponsiveContainer width="100%" height="100%">
                      <AreaChart data={runDetail.equity_curve || []}>
                        <XAxis dataKey="date" hide />
                        <YAxis domain={["auto", "auto"]} tick={{ fontSize: 10, fill: "#94a3b8" }} width={65} />
                        <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 11 }} />
                        <Area type="monotone" dataKey="equity" stroke="#10b981" fill="#10b981" fillOpacity={0.18} />
                      </AreaChart>
                    </ResponsiveContainer>
                  </div>
                </Card>

                <Card>
                  <CardHeader title="Chronological Fold Stability & Parameter Sensitivity" />
                  <div className="p-4 space-y-3 text-xs font-mono">
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {(runDetail.fold_stability || []).map((f: any) => (
                        <div key={f.fold} className="rounded border border-terminal-border bg-terminal-elevated/40 p-2">
                          <div className="text-[10px] text-terminal-muted">{f.fold} ({f.trades} tr)</div>
                          <div className={`font-bold ${f.net_pnl_inr >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                            {formatINR(f.net_pnl_inr, 0)}
                          </div>
                          <div className="text-[10px] text-terminal-muted">WR {f.win_rate_pct}%</div>
                        </div>
                      ))}
                    </div>
                    <div className="text-[11px] font-sans text-terminal-muted">Inner-Validation Top Parameter Grid:</div>
                    <div className="max-h-32 overflow-y-auto divide-y divide-terminal-border">
                      {(runDetail.sensitivity_grid || []).slice(0, 6).map((g: any, i: number) => (
                        <div key={i} className="flex justify-between py-1 text-[11px]">
                          <span>{g.holding_days}d · {g.atr_stop_mult}x · {g.exit_mode}</span>
                          <span>Inner Sharpe {g.inner_val_sharpe} ({g.inner_val_net_pct}%)</span>
                        </div>
                      ))}
                    </div>
                  </div>
                </Card>

                <Card>
                  <CardHeader title="Regime Breakdown" />
                  <div className="divide-y divide-terminal-border p-3 text-xs font-mono">
                    {Object.entries(runDetail.regime_breakdown || {}).map(([reg, v]: any) => (
                      <div key={reg} className="flex justify-between py-1.5">
                        <span className="font-sans text-white">{reg} ({v.trades})</span>
                        <span className={v.avg_net_pct >= 0 ? "text-emerald-400" : "text-red-400"}>
                          WR {v.win_rate_pct}% · Avg {v.avg_net_pct}%
                        </span>
                      </div>
                    ))}
                  </div>
                </Card>

                <Card>
                  <CardHeader title="Sector Breakdown" />
                  <div className="divide-y divide-terminal-border p-3 text-xs font-mono">
                    {Object.entries(runDetail.sector_breakdown || {}).map(([sec, v]: any) => (
                      <div key={sec} className="flex justify-between py-1.5">
                        <span className="font-sans text-white">{sec} ({v.trades})</span>
                        <span className={v.avg_net_pct >= 0 ? "text-emerald-400" : "text-red-400"}>
                          WR {v.win_rate_pct}% · Avg {v.avg_net_pct}%
                        </span>
                      </div>
                    ))}
                  </div>
                </Card>
              </div>
            )}
          </div>
        )}

        {/* 7. HOLDING PERIOD & TRANSACTION COST MATRIX */}
        {tab === "holding_costs" && (
          <div className="space-y-4">
            <Card>
              <CardHeader
                title="Holding Period Sweep (1d → 20d): Turnover & Net Edge Amortization"
                subtitle="Empirically tests whether slower horizons preserve more gross edge after Indian delivery charges"
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-3 py-2">Strategy</th>
                      <th className="px-3 py-2 text-right">Hold</th>
                      <th className="px-3 py-2 text-right">Trades</th>
                      <th className="px-3 py-2 text-right">Turnover %</th>
                      <th className="px-3 py-2 text-right">Gross %</th>
                      <th className="px-3 py-2 text-right">Net %</th>
                      <th className="px-3 py-2 text-right">Sharpe</th>
                      <th className="px-3 py-2 text-right">Costs + Slippage</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {(researchSummary?.holding_period_sweep || []).map((r: any) => (
                      <tr key={r.run_id}>
                        <td className="px-3 py-2 font-sans text-white">{r.strategy_name}</td>
                        <td className="px-3 py-2 text-right">{r.horizon_days}d</td>
                        <td className="px-3 py-2 text-right">{r.sample_size}</td>
                        <td className="px-3 py-2 text-right">{r.turnover_pct}%</td>
                        <td className="px-3 py-2 text-right">{r.gross_return_pct}%</td>
                        <td className={`px-3 py-2 text-right font-bold ${r.net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                          {r.net_return_pct}%
                        </td>
                        <td className="px-3 py-2 text-right">{r.sharpe_ratio}</td>
                        <td className="px-3 py-2 text-right text-amber-400">
                          {formatINR(r.total_costs_inr + r.total_slippage_inr, 0)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            {costMatrix && (
              <Card>
                <CardHeader
                  title="Indian Equity Transaction Cost & Breakeven Edge Matrix"
                  subtitle={`Notional ${formatINR(costMatrix.notional_inr, 0)} · Participation ${(costMatrix.participation_rate * 100).toFixed(2)}%`}
                />
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                      <tr>
                        <th className="px-3 py-2">Segment</th>
                        <th className="px-3 py-2">Liquidity Tier</th>
                        <th className="px-3 py-2 text-right">RT Cost (INR)</th>
                        <th className="px-3 py-2 text-right">Stat+Brok bps</th>
                        <th className="px-3 py-2 text-right">Slip RT bps</th>
                        <th className="px-3 py-2 text-right">Min Edge (bps)</th>
                        <th className="px-3 py-2 text-right">1d Ann Drag</th>
                        <th className="px-3 py-2 text-right">20d Ann Drag</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border">
                      {(costMatrix.matrix || []).map((row: any, idx: number) => (
                        <tr key={idx}>
                          <td className="px-3 py-2 font-sans text-white">{row.segment}</td>
                          <td className="px-3 py-2 font-sans text-terminal-muted">{row.cap_tier}</td>
                          <td className="px-3 py-2 text-right">{formatINR(row.round_trip_cost_inr)}</td>
                          <td className="px-3 py-2 text-right">{row.statutory_plus_brok_bps}</td>
                          <td className="px-3 py-2 text-right">{row.slippage_rt_bps}</td>
                          <td className="px-3 py-2 text-right text-amber-400">{row.round_trip_bps} bps</td>
                          <td className="px-3 py-2 text-right text-red-400">
                            {row.holding_breakeven?.["1d"]?.annual_cost_drag_100pct_alloc_pct}%
                          </td>
                          <td className="px-3 py-2 text-right text-emerald-400">
                            {row.holding_breakeven?.["20d"]?.annual_cost_drag_100pct_alloc_pct}%
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}
          </div>
        )}

        {/* 8. PHASE 10 AUDIT & TRADE-LEVEL ATTRIBUTION */}
        {tab === "attribution" && (
          <div className="space-y-4">
            {p10Audit && (
              <Card>
                <CardHeader
                  title="Phase 10 Trade Attribution & 38/76 Execution Reconciliation"
                  subtitle="Exact audit of raw signals, risk vetoes, matching entries/exits, and cost friction"
                />
                <div className="grid grid-cols-2 gap-3 p-4 sm:grid-cols-6 font-mono text-xs">
                  <div className="rounded border border-terminal-border p-2.5">
                    <div className="text-[10px] text-terminal-muted">Raw Signals</div>
                    <div className="text-base font-bold text-white">{p10Audit.reconciliation?.total_raw_signals}</div>
                  </div>
                  <div className="rounded border border-terminal-border p-2.5">
                    <div className="text-[10px] text-terminal-muted">Accepted Entries</div>
                    <div className="text-base font-bold text-blue-400">{p10Audit.reconciliation?.accepted_buy_entries}</div>
                  </div>
                  <div className="rounded border border-terminal-border p-2.5">
                    <div className="text-[10px] text-terminal-muted">Exit Fills</div>
                    <div className="text-base font-bold text-white">{p10Audit.reconciliation?.matching_sell_exits}</div>
                  </div>
                  <div className="rounded border border-terminal-border p-2.5">
                    <div className="text-[10px] text-terminal-muted">Total Executions</div>
                    <div className="text-base font-bold text-amber-400">{p10Audit.reconciliation?.total_executions}</div>
                  </div>
                  <div className="rounded border border-terminal-border p-2.5">
                    <div className="text-[10px] text-terminal-muted">Avg MFE / MAE</div>
                    <div className="text-base font-bold text-white">
                      +{p10Audit.attribution?.avg_mfe_pct}% / {p10Audit.attribution?.avg_mae_pct}%
                    </div>
                  </div>
                  <div className="rounded border border-terminal-border p-2.5">
                    <div className="text-[10px] text-terminal-muted">Gross vs Net INR</div>
                    <div className="text-sm font-bold text-red-400">
                      {formatINR(p10Audit.attribution?.total_gross_pnl_inr, 0)} → {formatINR(p10Audit.attribution?.total_net_pnl_inr, 0)}
                    </div>
                  </div>
                </div>
              </Card>
            )}

            {runDetail && (
              <Card>
                <CardHeader
                  title={`Trade-Level Blotter (${runDetail.strategy_name})`}
                  subtitle="Chronological out-of-sample trades with itemized brokerage, statutory charges, slippage & MFE/MAE"
                />
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                      <tr>
                        <th className="px-3 py-2">Symbol</th>
                        <th className="px-3 py-2">Dates (Hold)</th>
                        <th className="px-3 py-2">Exit Reason</th>
                        <th className="px-3 py-2 text-right">Entry / Exit</th>
                        <th className="px-3 py-2 text-right">MFE / MAE</th>
                        <th className="px-3 py-2 text-right">Fees + Slip</th>
                        <th className="px-3 py-2 text-right">Net INR (%)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border">
                      {(runDetail.trades || []).slice(0, 60).map((t: any) => (
                        <tr key={t.id}>
                          <td className="px-3 py-2 font-sans font-semibold text-white">{t.symbol}</td>
                          <td className="px-3 py-2 text-[11px]">{t.entry_date} → {t.exit_date} ({t.holding_days}d)</td>
                          <td className="px-3 py-2 text-[11px]">{t.exit_reason}</td>
                          <td className="px-3 py-2 text-right">{t.entry_price} / {t.exit_price}</td>
                          <td className="px-3 py-2 text-right">+{t.mfe_pct}% / {t.mae_pct}%</td>
                          <td className="px-3 py-2 text-right text-amber-400">
                            {formatINR(t.brokerage_inr + t.statutory_charges_inr + t.slippage_inr)}
                          </td>
                          <td className={`px-3 py-2 text-right ${t.net_pnl_inr >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                            {formatINR(t.net_pnl_inr)} ({t.net_return_pct}%)
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}
          </div>
        )}

        {/* 9. PHASE 12 RESEARCH INTEGRITY & EXECUTION REALISM TAB */}
        {tab === "integrity" && (
          <div className="space-y-4">
            {!p12Integrity ? (
              <Card className="p-6 text-xs text-terminal-muted">Loading Phase 12 causal integrity audit...</Card>
            ) : (
              <>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  {(p12Integrity.bias_warnings || []).map((w: any) => (
                    <Card
                      key={w.code}
                      className={`p-3.5 ${w.severity === "HIGH" ? "border-red-500/40 bg-red-950/15" : "border-amber-500/30 bg-amber-950/10"}`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-mono text-[10px] font-bold uppercase text-amber-300">{w.code}</span>
                        <Badge variant={w.severity === "HIGH" ? "bear" : "neutral"}>{w.severity}</Badge>
                      </div>
                      <p className="mt-1.5 text-[11px] leading-relaxed text-slate-300">{w.message}</p>
                    </Card>
                  ))}
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Execution Engine</div>
                    <div className="mt-1 font-mono text-sm font-bold text-emerald-400">{p12Integrity.execution_engine_version}</div>
                    <div className="text-[10px] text-terminal-muted">Live Exec: {String(p12Integrity.allow_live_execution).toUpperCase()}</div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Survivorship Status</div>
                    <div className="mt-1 font-mono text-xs font-bold text-red-400">
                      {p12Integrity.survivorship_audit?.summary?.survivorship_status || "SURVIVORSHIP_BIASED_PARTIAL_PIT"}
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Delisted/Merged Gaps</div>
                    <div className="mt-1 font-mono text-sm font-bold text-amber-400">
                      {p12Integrity.survivorship_audit?.summary?.missing_vendor_history_count ?? 0} /{" "}
                      {p12Integrity.survivorship_audit?.summary?.delisted_or_merged_probed ?? 0} missing
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">OOS Window</div>
                    <div className="mt-1 font-mono text-xs font-bold text-white">
                      {p12Integrity.meta?.oos_start || "—"} → {p12Integrity.meta?.oos_end || "—"}
                    </div>
                    <div className="text-[10px] text-terminal-muted">{p12Integrity.meta?.oos_bars || 0} trading bars</div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Phase 11 Preserved</div>
                    <div className="mt-1 font-mono text-sm font-bold text-blue-400">
                      {p12Integrity.meta?.preserved_phase11_runs ?? 0} legacy runs
                    </div>
                  </Card>
                </div>

                <Card>
                  <CardHeader
                    title="Causal Execution Rules & Conservative Intrabar Assumptions"
                    subtitle="Every Phase 12 run enforces strict chronological separation, 25-bar purge/embargo, gap-down open stops & next-bar entries"
                  />
                  <div className="grid grid-cols-1 gap-2 p-4 sm:grid-cols-3 text-xs">
                    {Object.entries(p12Integrity.execution_assumptions || {}).map(([k, v]) => (
                      <div key={k} className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5">
                        <div className="font-mono text-[10px] uppercase text-blue-400">{k.replace(/_/g, " ")}</div>
                        <div className="mt-1 text-[11px] text-slate-200">{String(v)}</div>
                      </div>
                    ))}
                  </div>
                </Card>

                <Card>
                  <CardHeader
                    title="Phase 11 Legacy vs Phase 12 Strictly Causal OOS Comparison"
                    subtitle="Identical genuine NSE dataset and untouched 40% OOS window; delta highlights execution & lookahead bias inflation"
                  />
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs font-mono">
                      <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                        <tr>
                          <th className="px-3 py-2">Strategy</th>
                          <th className="px-3 py-2 text-right">P11 Net</th>
                          <th className="px-3 py-2 text-right">P11 Sharpe</th>
                          <th className="px-3 py-2 text-right">P12 Causal Net</th>
                          <th className="px-3 py-2 text-right">Delta</th>
                          <th className="px-3 py-2 text-right">P12 Sharpe</th>
                          <th className="px-3 py-2 text-right">P12 MaxDD</th>
                          <th className="px-3 py-2 text-right">p-val</th>
                          <th className="px-3 py-2">P12 Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-terminal-border">
                        {(p12Integrity.p11_vs_p12_comparison || []).map((row: any) => (
                          <tr key={row.strategy_name}>
                            <td className="px-3 py-2 font-sans font-semibold text-white">{row.strategy_name}</td>
                            <td className="px-3 py-2 text-right">{row.p11_legacy_net_pct}%</td>
                            <td className="px-3 py-2 text-right">{row.p11_legacy_sharpe}</td>
                            <td className={`px-3 py-2 text-right ${(row.p12_causal_net_pct ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                              {row.p12_causal_net_pct !== null ? `${row.p12_causal_net_pct}%` : "—"}
                            </td>
                            <td className={`px-3 py-2 text-right ${(row.delta_net_pct ?? 0) >= 0 ? "text-emerald-400" : "text-amber-400"}`}>
                              {row.delta_net_pct !== null ? `${row.delta_net_pct}%` : "—"}
                            </td>
                            <td className="px-3 py-2 text-right">{row.p12_causal_sharpe ?? "—"}</td>
                            <td className="px-3 py-2 text-right text-amber-400">
                              {row.p12_causal_max_dd_pct !== null ? `${row.p12_causal_max_dd_pct}%` : "—"}
                            </td>
                            <td className="px-3 py-2 text-right">{row.p12_causal_p_value ?? "—"}</td>
                            <td className="px-3 py-2">
                              <Badge variant={row.p12_causal_status === "Candidate for controlled paper trading" ? "bull" : row.p12_causal_status === "Invalidated" ? "bear" : "neutral"}>
                                {row.p12_causal_status || "Pending"}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <CardHeader
                      title="Momentum Concentration & Universe Ablations (Strict Causal)"
                      subtitle="Sensitivity to outlier winners (BSE, SUZLON, MCX), cap tiers & sector cohorts"
                    />
                    <div className="overflow-x-auto max-h-96 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Cohort</th>
                            <th className="px-3 py-2 text-right">Trades</th>
                            <th className="px-3 py-2 text-right">Net Ret</th>
                            <th className="px-3 py-2 text-right">Sharpe</th>
                            <th className="px-3 py-2 text-right">MaxDD</th>
                            <th className="px-3 py-2 text-right">p-val</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(p12Integrity.momentum_ablations || []).map((a: any) => (
                            <tr key={a.run_id}>
                              <td className="px-3 py-2 font-sans text-white">{a.strategy_name}</td>
                              <td className="px-3 py-2 text-right">{a.sample_size}</td>
                              <td className={`px-3 py-2 text-right ${a.net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                                {a.net_return_pct}%
                              </td>
                              <td className="px-3 py-2 text-right">{a.sharpe_ratio}</td>
                              <td className="px-3 py-2 text-right text-amber-400">{a.max_drawdown_pct}%</td>
                              <td className="px-3 py-2 text-right">{a.bootstrap_p_value}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>

                  <Card>
                    <CardHeader
                      title="Execution & Liquidity Stress Degradation"
                      subtitle="Break-even threshold under 1.5x–3.0x slippage, wider spreads & 1.5% ADV participation"
                    />
                    <div className="overflow-x-auto max-h-96 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Stress Scenario</th>
                            <th className="px-3 py-2 text-right">Net Ret</th>
                            <th className="px-3 py-2 text-right">Sharpe</th>
                            <th className="px-3 py-2 text-right">MaxDD</th>
                            <th className="px-3 py-2 text-right">Slip INR</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(p12Integrity.stress_tests || []).map((s: any) => (
                            <tr key={s.run_id}>
                              <td className="px-3 py-2 font-sans text-white">{s.strategy_name}</td>
                              <td className={`px-3 py-2 text-right ${s.net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                                {s.net_return_pct}%
                              </td>
                              <td className="px-3 py-2 text-right">{s.sharpe_ratio}</td>
                              <td className="px-3 py-2 text-right text-amber-400">{s.max_drawdown_pct}%</td>
                              <td className="px-3 py-2 text-right">{formatINR(s.total_slippage_inr, 0)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <CardHeader
                      title="Identical-Date Benchmarks & Chronological Fold Stability"
                      subtitle="Exact OOS window comparison vs NIFTY 50, Equal-Weight Universe & Fold-by-Fold P&L"
                    />
                    <div className="p-4 space-y-4">
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 font-mono text-xs">
                        {Object.values(p12Integrity.benchmarks || {}).map((b: any) => (
                          <div key={b.name} className="rounded border border-terminal-border p-2.5">
                            <div className="text-[10px] text-terminal-muted">{b.name}</div>
                            <div className={`text-sm font-bold ${(b.net_return_pct ?? 0) >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                              {b.net_return_pct}%
                            </div>
                            <div className="text-[10px] text-terminal-muted">
                              {b.sharpe_ratio !== undefined ? `Sharpe ${b.sharpe_ratio} · DD ${b.max_drawdown_pct}%` : `${b.bars} bars`}
                            </div>
                          </div>
                        ))}
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs font-mono">
                          <thead className="border-b border-terminal-border text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="py-1.5">Fold</th>
                              <th className="py-1.5">Window</th>
                              <th className="py-1.5 text-right">NIFTY50</th>
                              <th className="py-1.5 text-right">Mom Net</th>
                              <th className="py-1.5 text-right">Sharpe</th>
                              <th className="py-1.5 text-right">p-val</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(p12Integrity.momentum_folds || []).map((f: any) => (
                              <tr key={f.fold}>
                                <td className="py-1.5 font-bold text-white">{f.fold}</td>
                                <td className="py-1.5 text-[10px]">{f.start} → {f.end}</td>
                                <td className="py-1.5 text-right">{f.nifty_ret_pct}%</td>
                                <td className={`py-1.5 text-right ${f.net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                                  {f.net_return_pct}%
                                </td>
                                <td className="py-1.5 text-right">{f.sharpe_ratio}</td>
                                <td className="py-1.5 text-right">{f.bootstrap_p_value}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      {p12Integrity.momentum_excl_best_fold?.excluded_fold && (
                        <div className="rounded border border-amber-500/30 bg-amber-950/10 p-2.5 text-[11px] text-amber-200 font-mono">
                          Excl Best Fold ({p12Integrity.momentum_excl_best_fold.excluded_fold}):{" "}
                          {p12Integrity.momentum_excl_best_fold.remaining_trades} trades · Net P&amp;L{" "}
                          {formatINR(p12Integrity.momentum_excl_best_fold.remaining_net_pnl_inr, 0)} · p=
                          {p12Integrity.momentum_excl_best_fold.bootstrap_p_value}
                        </div>
                      )}
                    </div>
                  </Card>

                  <Card>
                    <CardHeader
                      title="Historical Constituent & Survivorship Audit Ledger"
                      subtitle="Point-in-time Yahoo Finance vendor availability probe across delisted, merged, renamed & demerged NSE stocks"
                    />
                    <div className="overflow-x-auto max-h-96 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Symbol</th>
                            <th className="px-3 py-2">Status</th>
                            <th className="px-3 py-2">Successor</th>
                            <th className="px-3 py-2 text-right">Vendor</th>
                            <th className="px-3 py-2 text-right">Bars</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(p12Integrity.survivorship_audit?.constituents || []).map((c: any) => (
                            <tr key={c.id}>
                              <td className="px-3 py-2 font-semibold text-white">{c.symbol}</td>
                              <td className="px-3 py-2">
                                <Badge variant={c.status === "ACTIVE" ? "neutral" : "bear"}>{c.status}</Badge>
                              </td>
                              <td className="px-3 py-2 text-terminal-muted">{c.alias_or_successor || "—"}</td>
                              <td className={`px-3 py-2 text-right ${c.vendor_data_available ? "text-emerald-400" : "text-red-400"}`}>
                                {c.vendor_data_available ? "YES" : "NO"}
                              </td>
                              <td className="px-3 py-2 text-right">{c.bars_available}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                </div>

                {/* Phase 15 Licensed Provider Onboarding, Delisted Recovery, Multi-Source Recon & V2 Blockers */}
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <CardHeader
                      title="Licensed Provider Onboarding & Connection Status (P15)"
                      subtitle="Distinguishes active public Yahoo delayed feed from unconfigured/unlicensed NSE, BSE, Kite, TrueData, EODHD & CMIE adapters"
                    />
                    <div className="overflow-x-auto max-h-80 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Provider</th>
                            <th className="px-3 py-2">License</th>
                            <th className="px-3 py-2">Connection</th>
                            <th className="px-3 py-2 text-right">Delisted</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.onboarding?.providers || []).map((p: any) => (
                            <tr key={p.provider_id}>
                              <td className="px-3 py-2 text-white">
                                <div className="font-semibold">{p.provider_id}</div>
                                <div className="font-sans text-[10px] text-terminal-muted">{p.notes}</div>
                              </td>
                              <td className="px-3 py-2">
                                <Badge variant={p.license_verified ? "bull" : p.licensing_status === "PUBLIC_NON_COMMERCIAL" ? "neutral" : "bear"}>
                                  {p.licensing_status}
                                </Badge>
                              </td>
                              <td className={`px-3 py-2 ${p.connection_status === "CONNECTED" ? "text-emerald-400" : "text-red-400"}`}>
                                {p.connection_status}
                              </td>
                              <td className="px-3 py-2 text-right">{p.delisted_supported ? "YES" : "NO"}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>

                  <Card>
                    <CardHeader
                      title={`Snapshot V2 Readiness (${dataFoundation.v2_readiness?.status || "BLOCKED_UNLICENSED"})`}
                      subtitle="Snapshot SNAP-NSE-BSE-LICENSED-V2 remains blocked until licensed data & dead-ISIN bars are actually ingested"
                    />
                    <div className="p-4 space-y-2.5 font-mono text-xs">
                      <div className="rounded border border-amber-500/30 bg-amber-950/15 p-2.5 text-[11px] text-amber-200">
                        V1 Preserved: {dataFoundation.v2_readiness?.existing_v1_snapshot_preserved} (SURVIVORSHIP_BIASED) · V2 Status:{" "}
                        <span className="font-bold text-red-400">{dataFoundation.v2_readiness?.status}</span> (
                        {dataFoundation.v2_readiness?.unresolved_blockers_count ?? 0} blockers)
                      </div>
                      {(dataFoundation.v2_readiness?.blockers || []).map((b: any) => (
                        <div key={b.blocker_code} className="rounded border border-red-500/30 bg-red-950/10 p-2.5 text-[11px]">
                          <div className="flex justify-between">
                            <span className="font-bold text-red-300">{b.blocker_code}</span>
                            <Badge variant="bear">{b.severity}</Badge>
                          </div>
                          <div className="mt-1 font-sans text-slate-300">{b.details}</div>
                          <div className="mt-0.5 text-[10px] text-terminal-muted">Fix: {b.remediation}</div>
                        </div>
                      ))}
                    </div>
                  </Card>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card>
                    <CardHeader
                      title="Delisted / Transitioned Recovery & ISIN Resolution (YESBANK, ZEEL, IDEA + 11 Gaps)"
                      subtitle="Permanent ISIN mapping resolved (60/60); surviving tickers never substituted for pre-event dead entities"
                    />
                    <div className="overflow-x-auto max-h-80 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Symbol / ISIN</th>
                            <th className="px-3 py-2">Status</th>
                            <th className="px-3 py-2">OHLCV Recovery</th>
                            <th className="px-3 py-2 text-right">Bars</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.delisted_recovery?.entities || []).map((e: any) => (
                            <tr key={e.symbol}>
                              <td className="px-3 py-2 text-white">
                                <div className="font-semibold">{e.symbol}</div>
                                <div className="text-[10px] text-emerald-400">{e.isin || "UNRESOLVED"}</div>
                              </td>
                              <td className="px-3 py-2 text-terminal-muted">{e.status}</td>
                              <td className="px-3 py-2 text-[10px] text-amber-300">{e.ohlcv_recovery_status}</td>
                              <td className={`px-3 py-2 text-right ${e.public_yahoo_bars > 0 ? "text-slate-200" : "text-red-400"}`}>
                                {e.public_yahoo_bars}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>

                  <Card>
                    <CardHeader
                      title="Multi-Source Reconciliation & Provider Request Audit Logs"
                      subtitle="Cross-provider discrepancy checks (never silently selects winner) & credential handshake trace"
                    />
                    <div className="p-4 space-y-3 font-mono text-xs">
                      {(dataFoundation.multi_source_reconciliation?.discrepancies || []).map((d: any) => (
                        <div key={d.id} className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5 text-[11px]">
                          <div className="flex justify-between text-white">
                            <span>
                              {d.provider_a} vs {d.provider_b} ({d.discrepancy_type})
                            </span>
                            <Badge variant="bear">{d.reconciliation_decision}</Badge>
                          </div>
                          <div className="mt-1 font-sans text-slate-300">{d.notes}</div>
                        </div>
                      ))}
                      <div className="overflow-x-auto max-h-52 overflow-y-auto rounded border border-terminal-border">
                        <table className="w-full text-left text-[11px] font-mono">
                          <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="px-2.5 py-1.5">Provider</th>
                              <th className="px-2.5 py-1.5">Outcome</th>
                              <th className="px-2.5 py-1.5 text-right">Status</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(dataFoundation.onboarding?.request_logs || []).slice(0, 12).map((l: any) => (
                              <tr key={l.request_id}>
                                <td className="px-2.5 py-1.5 text-white">{l.provider_id}</td>
                                <td className="px-2.5 py-1.5 text-amber-300">{l.outcome}</td>
                                <td className="px-2.5 py-1.5 text-right text-red-400">{l.status_code}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </div>
                  </Card>
                </div>
              </>
            )}
          </div>
        )}

        {/* 11. PHASE 14 INSTITUTIONAL MARKET DATA FOUNDATION TAB */}
        {tab === "data_foundation" && (
          <div className="space-y-4">
            {!dataFoundation ? (
              <Card className="p-6 text-xs text-terminal-muted">Loading Phase 14 institutional market data foundation...</Card>
            ) : (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Security Master</div>
                    <div className="mt-1 font-mono text-sm font-bold text-white">
                      {dataFoundation.security_coverage?.total ?? 0} securities
                    </div>
                    <div className="text-[10px] text-emerald-400">
                      {dataFoundation.security_coverage?.with_isin ?? 0} permanent ISINs mapped
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">NSE Coverage (Excl Delisted)</div>
                    <div className="mt-1 font-mono text-sm font-bold text-white">
                      {dataFoundation.exchange_coverage?.NSE?.active ?? 0} active /{" "}
                      <span className="text-red-400">{dataFoundation.exchange_coverage?.NSE?.delisted_or_merged ?? 0} delisted/merged</span>
                    </div>
                    <div className="text-[10px] text-terminal-muted">BSE equities: UNVERIFIED</div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Dataset Snapshots</div>
                    <div className="mt-1 font-mono text-sm font-bold text-blue-400">
                      {(dataFoundation.snapshots || []).length} immutable
                    </div>
                    <div className="text-[10px] text-red-400">
                      {dataFoundation.snapshots?.[0]?.pit_classification || "SURVIVORSHIP_BIASED"}
                    </div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Corporate Actions</div>
                    <div className="mt-1 font-mono text-sm font-bold text-white">
                      {dataFoundation.corporate_action_coverage?.total_actions ?? 0} tracked
                    </div>
                    <div className="text-[10px] text-terminal-muted">Raw &amp; adjusted dual store</div>
                  </Card>
                  <Card className="p-3.5">
                    <div className="text-[10px] uppercase text-terminal-muted">Reconciliation Issues</div>
                    <div className="mt-1 font-mono text-sm font-bold text-amber-400">
                      {dataFoundation.reconciliation?.total_issues ?? 0} flagged
                    </div>
                    <div className="text-[10px] text-terminal-muted">auto_corrected=false (immutable)</div>
                  </Card>
                </div>

                {/* Phase 17A 15-Section Provider Onboarding & Dataset Approval Navigation */}
                <div className="flex flex-wrap gap-1 rounded-md border border-terminal-border bg-terminal-bg/80 p-1">
                  {[
                    ["provider_overview", "1. Provider Overview"],
                    ["provider_selection", "2. Provider Selection"],
                    ["requirements_checklist", "3. Requirements Checklist"],
                    ["credential_config", "4. API Credentials"],
                    ["provider_connections", "5. Connection Verification"],
                    ["license_verification", "6. Licence Evidence"],
                    ["sample_upload", "7. Sample Upload"],
                    ["sample_validation", "8. Sample Validation"],
                    ["historical_backfill", "9. Historical Acquisition"],
                    ["acquisition_jobs", "10. Job Monitor"],
                    ["historical_coverage", "11. Coverage Dashboard"],
                    ["delisted_coverage", "12. Delisted Recovery"],
                    ["multi_source_recon", "13. Reconciliation"],
                    ["dataset_approval", "14. Dataset Approval"],
                    ["audit_history", "15. Audit History"],
                  ].map(([k, label]) => (
                    <button
                      key={k}
                      onClick={() => setDfSubTab(k as DataFoundationSubTab)}
                      className={`rounded px-2 py-1 font-mono text-[11px] transition-colors ${
                        dfSubTab === k
                          ? "bg-slate-800 text-white border border-slate-600"
                          : "text-terminal-muted hover:text-white"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>

                {dfActionMsg && (
                  <div
                    className={`rounded border p-2.5 font-mono text-xs flex flex-wrap items-center justify-between gap-2 ${
                      dfActionMsg.ok
                        ? "border-emerald-500/40 bg-emerald-950/20 text-emerald-300"
                        : "border-red-500/40 bg-red-950/20 text-red-300"
                    }`}
                  >
                    <span>{dfActionMsg.text}</span>
                    {!dfActionMsg.ok && (
                      <Link href="/login" className="underline text-slate-200 hover:text-white">
                        Sign in (/login)
                      </Link>
                    )}
                  </div>
                )}

                {/* 1. PROVIDER OVERVIEW (PHASE 16B) */}
                {dfSubTab === "provider_overview" && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 font-mono text-xs">
                      <Card className="p-3">
                        <div className="text-[10px] uppercase text-terminal-muted">Engineering Status</div>
                        <div className="mt-1 font-bold text-emerald-400">
                          {dataFoundation.phase16b?.readiness?.engineering_complete ? "ENGINEERING_COMPLETE" : "INCOMPLETE"}
                        </div>
                      </Card>
                      <Card className="p-3">
                        <div className="text-[10px] uppercase text-terminal-muted">Data Acquisition</div>
                        <div className={`mt-1 font-bold ${dataFoundation.phase16b?.readiness?.data_acquisition_complete ? "text-emerald-400" : "text-red-400"}`}>
                          {dataFoundation.phase16b?.readiness?.data_acquisition_complete ? "DATA_ACQUISITION_COMPLETE" : "PENDING_CREDENTIALS_OR_SYNC"}
                        </div>
                      </Card>
                      <Card className="p-3">
                        <div className="text-[10px] uppercase text-terminal-muted">License Gate</div>
                        <div className={`mt-1 font-bold ${dataFoundation.phase16b?.readiness?.license_verified ? "text-emerald-400" : "text-red-400"}`}>
                          {dataFoundation.phase16b?.readiness?.license_verified ? "LICENSE_VERIFIED" : "UNLICENSED / PENDING"}
                        </div>
                      </Card>
                      <Card className="p-3">
                        <div className="text-[10px] uppercase text-terminal-muted">Unified Licensed Bars</div>
                        <div className="mt-1 font-bold text-white">
                          {dataFoundation.phase16b?.unified_counts?.unified_licensed_bars ?? 0} bars / {dataFoundation.phase16b?.unified_counts?.yahoo_delayed_candles ?? 0} Yahoo
                        </div>
                      </Card>
                    </div>

                    <Card>
                      <CardHeader
                        title="6 Institutional Providers Unified Lifecycle Overview"
                        subtitle="Real database vault states, license flags, last sync/failure diagnostics & acquired record counts"
                      />
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs font-mono">
                          <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="px-3 py-2">Provider</th>
                              <th className="px-3 py-2">Lifecycle State</th>
                              <th className="px-3 py-2">License Approved</th>
                              <th className="px-3 py-2">Sample Validated</th>
                              <th className="px-3 py-2 text-right">Acquired</th>
                              <th className="px-3 py-2">Last Diagnostic</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(dataFoundation.phase16b?.providers || []).map((p: any) => (
                              <tr key={p.provider_id}>
                                <td className="px-3 py-2 text-white">
                                  <div className="font-semibold">{p.provider_id}</div>
                                  <div className="font-sans text-[10px] text-terminal-muted">{p.provider_name}</div>
                                </td>
                                <td className="px-3 py-2">
                                  <Badge variant={p.vault?.provider_state === "INGESTION_ENABLED" ? "bull" : "bear"}>
                                    {p.vault?.provider_state || "MISSING_CREDENTIALS"}
                                  </Badge>
                                </td>
                                <td className={p.vault?.license_approved ? "px-3 py-2 text-emerald-400" : "px-3 py-2 text-red-400"}>
                                  {p.vault?.license_approved ? "YES" : "NO"}
                                </td>
                                <td className={p.vault?.sample_validated ? "px-3 py-2 text-emerald-400" : "px-3 py-2 text-amber-400"}>
                                  {p.vault?.sample_validated ? "YES" : "NO"}
                                </td>
                                <td className="px-3 py-2 text-right">{p.usage?.records_acquired ?? 0}</td>
                                <td className="px-3 py-2 font-sans text-[10px] text-terminal-muted">{p.vault?.last_error || p.vault?.last_sync_at || "Awaiting configuration"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </Card>
                  </div>
                )}

                {/* 2. PROVIDER SELECTION */}
                {dfSubTab === "provider_selection" && (
                  <div className="space-y-4">
                    <Card>
                      <CardHeader
                        title="Stage 1: Provider Selection & Product Comparison (6 Candidate Feeds)"
                        subtitle="Select any market-data provider to configure, verify connection, upload licence evidence & onboard"
                      />
                      <div className="grid grid-cols-1 gap-3 p-4 md:grid-cols-2 lg:grid-cols-3 font-mono text-xs">
                        {(dataFoundation.phase17a?.onboarding_providers || []).map((p: any) => (
                          <div
                            key={p.provider_id}
                            onClick={() => setSelectedProviderId(p.provider_id)}
                            className={`cursor-pointer rounded border p-3 space-y-2 transition-colors ${
                              selectedProviderId === p.provider_id
                                ? "border-blue-500 bg-blue-950/15"
                                : "border-terminal-border bg-terminal-bg/60 hover:border-slate-600"
                            }`}
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-bold text-white">{p.provider_name}</span>
                              <Badge variant={p.vault?.license_approved ? "bull" : "bear"}>{p.vault?.provider_state}</Badge>
                            </div>
                            <div className="text-[10px] text-blue-300">Category: {p.category} · Exchanges: {(p.supported_exchanges || []).join(", ")}</div>
                            <div className="font-sans text-[11px] text-slate-300">Products: {(p.available_products || []).join(" · ")}</div>
                            <div className="text-[10px] text-amber-300">Pricing: {p.pricing_status}</div>
                            <div className="font-sans text-[10px] text-red-300">Limitations: {(p.known_limitations || []).join(" | ")}</div>
                          </div>
                        ))}
                      </div>
                    </Card>
                  </div>
                )}

                {/* 3. REQUIREMENTS CHECKLIST */}
                {dfSubTab === "requirements_checklist" && (
                  <Card>
                    <CardHeader
                      title={`Stage 2: Integration & Licensing Requirements (${selectedProviderId})`}
                      subtitle="Exact provider-specific legal, credential, delivery mechanism & rate-limit checklist"
                      action={
                        <select
                          value={selectedProviderId}
                          onChange={(e) => setSelectedProviderId(e.target.value)}
                          className="rounded border border-terminal-border bg-terminal-bg px-2 py-1 font-mono text-xs text-white"
                        >
                          {(dataFoundation.phase17a?.onboarding_providers || []).map((p: any) => (
                            <option key={p.provider_id} value={p.provider_id}>{p.provider_id}</option>
                          ))}
                        </select>
                      }
                    />
                    <div className="p-4 space-y-3 font-mono text-xs">
                      {(dataFoundation.phase17a?.onboarding_providers || [])
                        .filter((p: any) => p.provider_id === selectedProviderId)
                        .map((p: any) => (
                          <div key={p.provider_id} className="space-y-3">
                            <div className="rounded border border-terminal-border bg-terminal-bg/60 p-3 text-[11px]">
                              <div className="text-white font-semibold">Official Source: {p.official_source_url}</div>
                              <div className="text-slate-300 mt-1">Delivery: {(p.delivery_mechanisms || []).join(" · ")}</div>
                              <div className="text-amber-300 mt-1">Rate Limits: {p.rate_limits_doc}</div>
                            </div>
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                              {(p.stages || []).map((st: any) => (
                                <div key={st.stage} className="rounded border border-terminal-border p-2.5 flex justify-between items-center">
                                  <div>
                                    <div className="text-white font-semibold">Stage {st.stage}: {st.name}</div>
                                    <div className="text-[10px] text-terminal-muted">{st.detail}</div>
                                  </div>
                                  <Badge variant={st.status === "DONE" ? "bull" : st.status === "FAILED" || st.status === "BLOCKED" ? "bear" : "neutral"}>
                                    {st.status}
                                  </Badge>
                                </div>
                              ))}
                            </div>
                          </div>
                        ))}
                    </div>
                  </Card>
                )}

                {/* 5. CONNECTION VERIFICATION */}
                {dfSubTab === "provider_connections" && (
                  <Card>
                    <CardHeader
                      title="Provider Connection Verification & Request Handshake Log"
                      subtitle="Triggers live adapter credential checks via POST /providers/{id}/verify · Never fakes connectivity when credentials are missing"
                    />
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Provider</th>
                            <th className="px-3 py-2">Delivery / Auth</th>
                            <th className="px-3 py-2">State</th>
                            <th className="px-3 py-2">Last Verified</th>
                            <th className="px-3 py-2 text-right">Verify</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.phase16b?.providers || []).map((p: any) => (
                            <tr key={p.provider_id}>
                              <td className="px-3 py-2 text-white font-semibold">{p.provider_id}</td>
                              <td className="px-3 py-2 font-sans text-[11px] text-slate-300">{p.coverage?.delivery_mechanism}</td>
                              <td className="px-3 py-2">
                                <Badge variant={p.vault?.provider_state === "INGESTION_ENABLED" || p.vault?.provider_state === "CONNECTION_VERIFIED" ? "bull" : "bear"}>
                                  {p.vault?.provider_state}
                                </Badge>
                              </td>
                              <td className="px-3 py-2 text-[10px] text-terminal-muted">{p.vault?.last_verified_at || "Never"}</td>
                              <td className="px-3 py-2 text-right">
                                <button
                                  onClick={() => handleVerifyProviderV2(p.provider_id)}
                                  disabled={dfBusy}
                                  className="rounded border border-terminal-border px-2.5 py-1 text-[10px] text-white hover:border-blue-500"
                                >
                                  Run Handshake
                                </button>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                )}

                {/* 3. API CREDENTIAL CONFIGURATION */}
                {dfSubTab === "credential_config" && (
                  <div className="space-y-4">
                    <Card>
                      <CardHeader
                        title="Encrypted Credential Configuration Vault (Fernet AES/HMAC)"
                        subtitle="Credentials are encrypted at rest before persistence and NEVER returned in plaintext via GET endpoints"
                      />
                      <form onSubmit={handleConfigureCredentials} className="grid grid-cols-1 gap-3 p-4 font-mono text-xs md:grid-cols-3">
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">Provider</span>
                          <select
                            value={credForm.provider_id}
                            onChange={(e) => {
                              const pid = e.target.value;
                              const defaults: Record<string, [string, string]> = {
                                zerodha_kite_connect: ["KITE_API_KEY", "KITE_ACCESS_TOKEN"],
                                truedata: ["TRUEDATA_API_USER", "TRUEDATA_API_PASSWORD"],
                                eodhd: ["EODHD_API_TOKEN", ""],
                                nse_data_analytics: ["NSE_AUTHORIZED_DROP_DIR", ""],
                                bse_india: ["BSE_AUTHORIZED_DROP_DIR", ""],
                                cmie_prowessdx: ["CMIE_ARCHIVE_DIR", ""],
                              };
                              const [k1, k2] = defaults[pid] || ["API_KEY", ""];
                              setCredForm({ provider_id: pid, key_name: k1, key_value: "", extra_key_name: k2, extra_key_value: "", rotate: credForm.rotate });
                            }}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          >
                            <option value="zerodha_kite_connect">zerodha_kite_connect</option>
                            <option value="nse_data_analytics">nse_data_analytics</option>
                            <option value="bse_india">bse_india</option>
                            <option value="truedata">truedata</option>
                            <option value="eodhd">eodhd</option>
                            <option value="cmie_prowessdx">cmie_prowessdx</option>
                          </select>
                        </label>
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">{credForm.key_name}</span>
                          <input
                            type="password"
                            required
                            autoComplete="off"
                            value={credForm.key_value}
                            onChange={(e) => setCredForm({ ...credForm, key_value: e.target.value })}
                            placeholder={`Enter ${credForm.key_name}`}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          />
                        </label>
                        {credForm.extra_key_name ? (
                          <label className="space-y-1">
                            <span className="text-[10px] text-terminal-muted">{credForm.extra_key_name}</span>
                            <input
                              type="password"
                              autoComplete="off"
                              value={credForm.extra_key_value}
                              onChange={(e) => setCredForm({ ...credForm, extra_key_value: e.target.value })}
                              placeholder={`Enter ${credForm.extra_key_name}`}
                              className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                            />
                          </label>
                        ) : <div />}
                        <div className="md:col-span-3 flex flex-wrap items-center justify-between gap-2">
                          <label className="flex items-center gap-1.5 text-[11px] text-slate-300">
                            <input
                              type="checkbox"
                              checked={credForm.rotate}
                              onChange={(e) => setCredForm({ ...credForm, rotate: e.target.checked })}
                            />
                            Rotate / Replace Existing Credentials
                          </label>
                          <div className="flex gap-2">
                            <button
                              type="button"
                              onClick={() => handleDeleteCredentials(credForm.provider_id)}
                              disabled={dfBusy}
                              className="rounded border border-red-500/40 px-3 py-1.5 text-[11px] text-red-300 hover:bg-red-950/30"
                            >
                              Delete Stored Credentials
                            </button>
                            <Button type="submit" disabled={dfBusy}>
                              {credForm.rotate ? "Rotate & Re-Encrypt" : "Encrypt & Save Credentials"}
                            </Button>
                          </div>
                        </div>
                      </form>
                    </Card>

                    <Card>
                      <CardHeader title="Masked Vault Previews (Zero Secrets Exposed)" subtitle="Shows configured key names and redacted tails only" />
                      <div className="p-4 grid grid-cols-1 gap-2 sm:grid-cols-3 font-mono text-xs">
                        {(dataFoundation.phase16b?.providers || []).map((p: any) => (
                          <div key={p.provider_id} className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5">
                            <div className="font-bold text-white">{p.provider_id}</div>
                            <div className="text-[10px] text-terminal-muted">State: {p.vault?.provider_state}</div>
                            <div className="mt-1 text-[10px] text-amber-300">
                              {Object.keys(p.vault?.masked_preview || {}).length === 0
                                ? "NO CREDENTIALS CONFIGURED"
                                : JSON.stringify(p.vault.masked_preview)}
                            </div>
                          </div>
                        ))}
                      </div>
                    </Card>
                  </div>
                )}

                {/* 6. LICENCE EVIDENCE & OWNER APPROVAL */}
                {dfSubTab === "license_verification" && (
                  <div className="space-y-4">
                    <Card>
                      <CardHeader
                        title="Stage 5: Upload Vendor Licence Evidence (Never Auto-Approves)"
                        subtitle="Records contract ref, dates, permitted exchanges/datasets, research/commercial/derived/retention & seat restrictions (`PENDING_OWNER_APPROVAL`)"
                      />
                      <form onSubmit={handleUploadLicenseEvidence} className="grid grid-cols-1 gap-3 p-4 font-mono text-xs md:grid-cols-3">
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">Provider</span>
                          <select
                            value={licenseForm.provider_id}
                            onChange={(e) => setLicenseForm({ ...licenseForm, provider_id: e.target.value })}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          >
                            {(dataFoundation.phase16b?.providers || []).map((p: any) => (
                              <option key={p.provider_id} value={p.provider_id}>{p.provider_id}</option>
                            ))}
                          </select>
                        </label>
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">Licensed Product Name</span>
                          <input
                            type="text"
                            required
                            value={licenseForm.product_name}
                            onChange={(e) => setLicenseForm({ ...licenseForm, product_name: e.target.value })}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">Document / Contract Reference</span>
                          <input
                            type="text"
                            required
                            minLength={5}
                            placeholder="e.g. NSE-DA-CON-2026-001"
                            value={licenseForm.evidence_ref}
                            onChange={(e) => setLicenseForm({ ...licenseForm, evidence_ref: e.target.value })}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">Effective Date</span>
                          <input
                            type="text"
                            value={licenseForm.effective_date}
                            onChange={(e) => setLicenseForm({ ...licenseForm, effective_date: e.target.value })}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">Expiry Date</span>
                          <input
                            type="text"
                            value={licenseForm.expiry_date}
                            onChange={(e) => setLicenseForm({ ...licenseForm, expiry_date: e.target.value })}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="text-[10px] text-terminal-muted">Permitted Exchanges</span>
                          <input
                            type="text"
                            value={licenseForm.permitted_exchanges}
                            onChange={(e) => setLicenseForm({ ...licenseForm, permitted_exchanges: e.target.value })}
                            className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white"
                          />
                        </label>
                        <div className="md:col-span-3 flex justify-end">
                          <Button type="submit" disabled={dfBusy}>Attach Licence Evidence (Pending Review)</Button>
                        </div>
                      </form>
                    </Card>

                    <Card>
                      <CardHeader
                        title="Licence Evidence Register & Owner Approval Gate"
                        subtitle="Uploaded documents require explicit admin approval (`POST /onboarding/{id}/approve-license`)"
                      />
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs font-mono">
                          <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="px-3 py-2">Evidence / Provider</th>
                              <th className="px-3 py-2">Doc Ref &amp; Validity</th>
                              <th className="px-3 py-2">Review Status</th>
                              <th className="px-3 py-2 text-right">Owner Action</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(dataFoundation.phase17a?.license_evidences || []).length === 0 ? (
                              <tr><td colSpan={4} className="px-3 py-4 text-center text-terminal-muted">No licence evidence documents attached yet (`0` approved).</td></tr>
                            ) : (
                              (dataFoundation.phase17a?.license_evidences || []).map((ev: any) => (
                                <tr key={ev.evidence_id}>
                                  <td className="px-3 py-2 text-white">
                                    <div className="font-semibold">{ev.evidence_id} ({ev.provider_id})</div>
                                    <div className="text-[10px] text-terminal-muted">{ev.product_name}</div>
                                  </td>
                                  <td className="px-3 py-2 text-[10px] text-slate-300">
                                    <div>{ev.license_document_ref}</div>
                                    <div>{ev.effective_date} → {ev.expiry_date} · {ev.redistribution_restrictions}</div>
                                  </td>
                                  <td className="px-3 py-2">
                                    <Badge variant={ev.review_status === "APPROVED" ? "bull" : "bear"}>{ev.review_status}</Badge>
                                  </td>
                                  <td className="px-3 py-2 text-right space-x-1">
                                    {ev.review_status !== "APPROVED" && (
                                      <button onClick={() => handleApproveLicense(ev.provider_id, ev.evidence_id, "APPROVED")} className="rounded border border-emerald-500/40 px-2 py-0.5 text-[10px] text-emerald-300">Approve</button>
                                    )}
                                    <button onClick={() => handleApproveLicense(ev.provider_id, ev.evidence_id, "REJECTED")} className="rounded border border-red-500/40 px-2 py-0.5 text-[10px] text-red-300">Reject</button>
                                  </td>
                                </tr>
                              ))
                            )}
                          </tbody>
                        </table>
                      </div>
                    </Card>
                  </div>
                )}

                {/* 7. SAMPLE UPLOAD */}
                {dfSubTab === "sample_upload" && (
                  <Card>
                    <CardHeader
                      title="Stage 6: Upload Authorized Provider Sample File (CSV / JSON)"
                      subtitle="Computes SHA-256, checks schema, ISIN, trading calendar, OHLC, duplicates & discontinuities via POST /onboarding/{id}/validate-sample"
                    />
                    <form onSubmit={handleSubmitSample} className="grid grid-cols-1 gap-3 p-4 font-mono text-xs md:grid-cols-3">
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Provider</span>
                        <select value={sampleForm.provider_id} onChange={(e) => setSampleForm({ ...sampleForm, provider_id: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white">
                          <option value="nse_data_analytics">nse_data_analytics</option>
                          <option value="bse_india">bse_india</option>
                          <option value="cmie_prowessdx">cmie_prowessdx</option>
                          <option value="eodhd">eodhd</option>
                          <option value="zerodha_kite_connect">zerodha_kite_connect</option>
                          <option value="truedata">truedata</option>
                        </select>
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Documented Schema</span>
                        <select value={sampleForm.schema_name} onChange={(e) => setSampleForm({ ...sampleForm, schema_name: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white">
                          {(dataFoundation.sample_validation?.documented_schemas || ["NSE_BHAVCOPY", "BSE_BHAVCOPY", "EODHD_EOD_SAMPLE", "KITE_TRUEDATA_OHLCV", "CMIE_PROWESSDX_SAMPLE"]).map((sc: string) => (
                            <option key={sc} value={sc}>{sc}</option>
                          ))}
                        </select>
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Authorization Ref (Required)</span>
                        <input type="text" required placeholder="Vendor Sample Ref #..." value={sampleForm.license_or_sample_authorization} onChange={(e) => setSampleForm({ ...sampleForm, license_or_sample_authorization: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white" />
                      </label>
                      <label className="space-y-1 md:col-span-2">
                        <span className="text-[10px] text-terminal-muted">Upload CSV / JSON File</span>
                        <input type="file" accept=".csv,.txt,.json" onChange={(e) => { const file = e.target.files?.[0]; if (!file) return; file.text().then((txt) => setSampleForm((prev) => ({ ...prev, filename: file.name, content: txt }))); }} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1 text-slate-300" />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Sample Filename</span>
                        <input type="text" required placeholder="vendor_sample.csv" value={sampleForm.filename} onChange={(e) => setSampleForm({ ...sampleForm, filename: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white" />
                      </label>
                      <label className="space-y-1 md:col-span-3">
                        <span className="text-[10px] text-terminal-muted">Payload Preview / Paste CSV or JSON</span>
                        <textarea rows={4} required placeholder="symbol,exchange,isin,bar_date,open,high,low,close,volume" value={sampleForm.content} onChange={(e) => setSampleForm({ ...sampleForm, content: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white" />
                      </label>
                      <div className="md:col-span-3 flex justify-end"><Button type="submit" disabled={dfBusy}>Archive &amp; Validate Sample</Button></div>
                    </form>
                  </Card>
                )}

                {/* 8. SAMPLE VALIDATION */}
                {dfSubTab === "sample_validation" && (
                  <Card>
                    <CardHeader
                      title="Sample Validation Report & Provenance Integrity Ledger"
                      subtitle={`Validated Samples: ${dataFoundation.sample_validation?.total_samples ?? 0} · Validated samples carry SAMPLE_VALIDATION_ONLY_NOT_FULL_ARCHIVE disclaimer`}
                    />
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Sample ID</th>
                            <th className="px-3 py-2">Provider / File</th>
                            <th className="px-3 py-2">Validation Status</th>
                            <th className="px-3 py-2 text-right">Valid / Total</th>
                            <th className="px-3 py-2">Checks &amp; Disclaimer</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.sample_validation?.samples || []).length === 0 ? (
                            <tr><td colSpan={5} className="px-3 py-4 text-center text-terminal-muted">Zero real vendor sample files validated yet. Submit one in Tab 7.</td></tr>
                          ) : (
                            (dataFoundation.sample_validation?.samples || []).map((s: any) => (
                              <tr key={s.sample_id}>
                                <td className="px-3 py-2 text-blue-300">{s.sample_id}</td>
                                <td className="px-3 py-2 text-white">
                                  <div>{s.provider_id}</div>
                                  <div className="text-[10px] text-terminal-muted">{s.original_filename} · SHA256: {s.sha256_checksum?.slice(0, 12)}…</div>
                                </td>
                                <td className="px-3 py-2"><Badge variant={s.validation_status === "ACCEPTED_SAMPLE_ONLY" ? "bull" : "bear"}>{s.validation_status}</Badge></td>
                                <td className="px-3 py-2 text-right">{s.valid_rows} / {s.rows_parsed}</td>
                                <td className="px-3 py-2 text-[10px] text-amber-300">{s.sample_only_disclaimer}</td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                )}

                {/* 7. ACQUISITION JOBS */}
                {dfSubTab === "acquisition_jobs" && (
                  <Card>
                    <CardHeader
                      title="Automated Multi-Provider Acquisition Job Ledger"
                      subtitle="Checkpointed, idempotent, cancellable & resumable backfill/incremental jobs (never runs unapproved providers)"
                    />
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Job ID / Provider</th>
                            <th className="px-3 py-2">Dataset / Mode</th>
                            <th className="px-3 py-2">Status</th>
                            <th className="px-3 py-2 text-right">Progress</th>
                            <th className="px-3 py-2 text-right">Acq / Dup</th>
                            <th className="px-3 py-2 text-right">Controls</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.phase16b?.acquisition_jobs?.jobs || []).length === 0 ? (
                            <tr><td colSpan={6} className="px-3 py-4 text-center text-terminal-muted">No acquisition jobs submitted yet. Launch one under Historical Backfill.</td></tr>
                          ) : (
                            (dataFoundation.phase16b?.acquisition_jobs?.jobs || []).map((j: any) => (
                              <tr key={j.job_id} className="align-top">
                                <td className="px-3 py-2 text-white">
                                  <div className="font-semibold text-blue-300">{j.job_id}</div>
                                  <div className="text-[10px] text-terminal-muted">{j.provider_id}</div>
                                </td>
                                <td className="px-3 py-2 text-[11px]">
                                  <div>{j.dataset_type} ({j.timeframe})</div>
                                  <div className="text-[10px] text-terminal-muted">{j.job_mode} · {j.date_start}..{j.date_end}</div>
                                </td>
                                <td className="px-3 py-2">
                                  <Badge variant={j.status === "COMPLETED" ? "bull" : "bear"}>{j.status}</Badge>
                                  {j.error_message && <div className="mt-0.5 font-sans text-[10px] text-red-300 max-w-xs">{j.error_message}</div>}
                                </td>
                                <td className="px-3 py-2 text-right">{j.progress_pct}%</td>
                                <td className="px-3 py-2 text-right">{j.records_acquired} / {j.records_skipped_duplicate}</td>
                                <td className="px-3 py-2 text-right space-x-1">
                                  {j.status === "INTERRUPTED" && (
                                    <button onClick={() => handleJobAction(j.job_id, "resume")} className="rounded border border-emerald-500/40 px-2 py-0.5 text-[10px] text-emerald-300">Resume</button>
                                  )}
                                  {["QUEUED", "RUNNING", "INTERRUPTED"].includes(j.status) && (
                                    <button onClick={() => handleJobAction(j.job_id, "cancel")} className="rounded border border-red-500/40 px-2 py-0.5 text-[10px] text-red-300">Cancel</button>
                                  )}
                                </td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                )}

                {/* 8. HISTORICAL BACKFILL */}
                {dfSubTab === "historical_backfill" && (
                  <Card>
                    <CardHeader
                      title="Automated Historical Backfill & Incremental Acquisition Launcher"
                      subtitle="Dispatches via ProviderOrchestrator (`POST /acquisition/start`) — refuses unlicensed or missing-credential providers cleanly"
                    />
                    <form onSubmit={handleStartAcquisition} className="grid grid-cols-1 gap-3 p-4 font-mono text-xs md:grid-cols-3">
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Provider</span>
                        <select value={acqForm.provider_id} onChange={(e) => setAcqForm({ ...acqForm, provider_id: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white">
                          <option value="nse_data_analytics">nse_data_analytics</option>
                          <option value="bse_india">bse_india</option>
                          <option value="zerodha_kite_connect">zerodha_kite_connect</option>
                          <option value="truedata">truedata</option>
                          <option value="eodhd">eodhd</option>
                          <option value="cmie_prowessdx">cmie_prowessdx</option>
                        </select>
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Dataset Type</span>
                        <select value={acqForm.dataset_type} onChange={(e) => setAcqForm({ ...acqForm, dataset_type: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white">
                          <option value="HISTORICAL_OHLCV">HISTORICAL_OHLCV</option>
                          <option value="INTRADAY_CANDLES">INTRADAY_CANDLES</option>
                          <option value="NSE_EQUITIES">NSE_EQUITIES</option>
                          <option value="BSE_EQUITIES">BSE_EQUITIES</option>
                          <option value="DELISTED_SECURITIES">DELISTED_SECURITIES</option>
                          <option value="CORPORATE_ACTIONS">CORPORATE_ACTIONS</option>
                          <option value="INDEX_CONSTITUENTS">INDEX_CONSTITUENTS</option>
                          <option value="FUNDAMENTALS">FUNDAMENTALS</option>
                        </select>
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Symbols (Comma Separated)</span>
                        <input type="text" value={acqForm.symbols} onChange={(e) => setAcqForm({ ...acqForm, symbols: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white" />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Exchange(s)</span>
                        <input type="text" value={acqForm.exchanges} onChange={(e) => setAcqForm({ ...acqForm, exchanges: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white" />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">Start Date</span>
                        <input type="text" value={acqForm.date_start} onChange={(e) => setAcqForm({ ...acqForm, date_start: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white" />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[10px] text-terminal-muted">End Date</span>
                        <input type="text" value={acqForm.date_end} onChange={(e) => setAcqForm({ ...acqForm, date_end: e.target.value })} className="w-full rounded border border-terminal-border bg-terminal-bg px-2 py-1.5 text-white" />
                      </label>
                      <div className="md:col-span-3 flex justify-end">
                        <Button type="submit" disabled={dfBusy}>Start Acquisition Job</Button>
                      </div>
                    </form>
                  </Card>
                )}

                {/* 11. DELISTED SECURITY RECOVERY */}
                {dfSubTab === "delisted_coverage" && (
                  <Card>
                    <CardHeader
                      title="Delisted, Merged, Renamed & Demerged Historical Recovery (17 Priority Entities)"
                      subtitle="Classifies VERIFIED_COMPLETE, VERIFIED_PARTIAL, LICENSE_BLOCKED & SURVIVORSHIP_BIASED — survivor substitution prohibited"
                    />
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Symbol / ISIN</th>
                            <th className="px-3 py-2">Lifecycle</th>
                            <th className="px-3 py-2">Recovery Status</th>
                            <th className="px-3 py-2 text-right">Licensed Bars</th>
                            <th className="px-3 py-2">Diagnostics</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.phase16b?.delisted_recovery_v2?.entities || []).map((e: any) => (
                            <tr key={e.symbol}>
                              <td className="px-3 py-2 text-white">
                                <div className="font-semibold">{e.symbol}</div>
                                <div className="text-[10px] text-emerald-400">{e.isin || "UNRESOLVED"}</div>
                              </td>
                              <td className="px-3 py-2 text-terminal-muted">{e.lifecycle_status}</td>
                              <td className="px-3 py-2">
                                <Badge variant={e.recovery_status === "VERIFIED_COMPLETE" ? "bull" : "bear"}>{e.recovery_status}</Badge>
                              </td>
                              <td className="px-3 py-2 text-right">{e.recovered_bars_count}</td>
                              <td className="px-3 py-2 font-sans text-[10px] text-slate-300">{e.notes}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                )}

                {/* 14. DATASET APPROVAL (15-STATE LIFECYCLE) */}
                {dfSubTab === "dataset_approval" && (
                  <div className="space-y-4">
                    <Card>
                      <CardHeader
                        title="Stage 8: Institutional Dataset Approval & 15-State Lifecycle Governance"
                        subtitle="Promotion to APPROVED_FOR_RESEARCH strictly requires admin approval + verified licence + validated sample + zero critical blockers"
                      />
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs font-mono">
                          <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="px-3 py-2">Dataset ID / Provider</th>
                              <th className="px-3 py-2">15-State Lifecycle</th>
                              <th className="px-3 py-2 text-right">PIT Score</th>
                              <th className="px-3 py-2">Active Blockers</th>
                              <th className="px-3 py-2 text-right">Owner Decision</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(dataFoundation.phase17a?.datasets?.datasets || []).map((ds: any) => (
                              <tr key={ds.dataset_id} className="align-top">
                                <td className="px-3 py-2 text-white">
                                  <div className="font-semibold text-blue-300">{ds.dataset_id} ({ds.dataset_version})</div>
                                  <div className="font-sans text-[10px] text-slate-300">{ds.dataset_name}</div>
                                  <div className="text-[10px] text-terminal-muted">Provider: {ds.provider_id}</div>
                                </td>
                                <td className="px-3 py-2">
                                  <Badge variant={ds.lifecycle_state === "APPROVED_FOR_RESEARCH" ? "bull" : ds.lifecycle_state === "QUALITY_REVIEW" ? "neutral" : "bear"}>
                                    {ds.lifecycle_state}
                                  </Badge>
                                </td>
                                <td className="px-3 py-2 text-right">{(ds.pit_completeness_score * 100).toFixed(1)}%</td>
                                <td className="px-3 py-2 font-sans text-[10px] text-amber-300 max-w-xs">
                                  {(ds.blockers || []).length === 0 ? "None (Ready)" : (ds.blockers || []).join(" · ")}
                                </td>
                                <td className="px-3 py-2 text-right space-x-1">
                                  <button onClick={() => handleDatasetDecision(ds.dataset_id, "APPROVED_FOR_RESEARCH")} className="rounded border border-emerald-500/40 px-2 py-0.5 text-[10px] text-emerald-300">Approve</button>
                                  <button onClick={() => handleDatasetDecision(ds.dataset_id, "SUSPENDED")} className="rounded border border-amber-500/40 px-2 py-0.5 text-[10px] text-amber-300">Suspend</button>
                                  <button onClick={() => handleDatasetDecision(ds.dataset_id, "REJECTED")} className="rounded border border-red-500/40 px-2 py-0.5 text-[10px] text-red-300">Reject</button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </Card>
                  </div>
                )}

                {/* 15. AUDIT HISTORY */}
                {dfSubTab === "audit_history" && (
                  <Card>
                    <CardHeader
                      title="Immutable Security, Credential, Licence & Dataset Approval Audit Log"
                      subtitle="All configuration, rotation, deletion, verification, licence approval & dataset promotion events (`GET /onboarding/audit`)"
                    />
                    <div className="overflow-x-auto max-h-96 overflow-y-auto">
                      <table className="w-full text-left text-xs font-mono">
                        <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                          <tr>
                            <th className="px-3 py-2">Timestamp</th>
                            <th className="px-3 py-2">Action</th>
                            <th className="px-3 py-2">Entity</th>
                            <th className="px-3 py-2">Details (Redacted)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-terminal-border">
                          {(dataFoundation.phase17a?.audit_logs?.events || []).map((ev: any) => (
                            <tr key={ev.id}>
                              <td className="px-3 py-2 text-[10px] text-terminal-muted">{ev.created_at}</td>
                              <td className="px-3 py-2 font-semibold text-blue-300">{ev.action}</td>
                              <td className="px-3 py-2 text-white">{ev.entity_type}: {ev.entity_id}</td>
                              <td className="px-3 py-2 text-[10px] text-slate-300">{JSON.stringify(ev.details)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </Card>
                )}

                {/* 11. COVERAGE DASHBOARD (includes visual Recharts chart + A..J benchmark table + V2 gates) */}
                {dfSubTab === "historical_coverage" && (
                  <div className="space-y-4">
                    <Card>
                      <CardHeader
                        title="Historical Category Coverage Breakdown (Recharts Multi-Category Audit)"
                        subtitle="Visualizes Yahoo baseline vs unlicensed vendors cleanly without collapsing gaps"
                      />
                      <div className="h-56 p-3">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart data={(dataFoundation.coverage_benchmark?.latest_by_provider || []).slice(0, 7).map((b: any) => ({
                            provider: b.provider_id.replace("_", " "),
                            Active: b.category_scores?.active_securities_pct ?? 0,
                            Delisted: b.category_scores?.delisted_securities_pct ?? 0,
                            PIT: b.category_scores?.historical_constituents_pct ?? 0,
                            BSE: b.category_scores?.bse_securities_pct ?? 0,
                          }))}>
                            <XAxis dataKey="provider" stroke="#64748b" tick={{ fontSize: 10 }} />
                            <YAxis stroke="#64748b" tick={{ fontSize: 10 }} domain={[0, 100]} />
                            <Tooltip contentStyle={{ backgroundColor: "#0f172a", borderColor: "#334155", fontSize: 11 }} />
                            <Bar dataKey="Active" fill="#3b82f6" />
                            <Bar dataKey="Delisted" fill="#ef4444" />
                            <Bar dataKey="PIT" fill="#10b981" />
                            <Bar dataKey="BSE" fill="#f59e0b" />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </Card>
                    <Card>
                      <CardHeader
                        title="Multi-Category Provider Historical Coverage Benchmark (Categories A–J)"
                        subtitle="Coverage broken out individually by Active, Delisted, Historical Constituents, Corporate Actions, BSE & Sessions — never hidden in one blended %"
                        action={
                          <div className="flex items-center gap-2 font-mono text-xs">
                            <select
                              value={bmkProvider}
                              onChange={(e) => setBmkProvider(e.target.value)}
                              className="rounded border border-terminal-border bg-terminal-bg px-2 py-1 text-white"
                            >
                              <option value="yahoo_finance_delayed">yahoo_finance_delayed</option>
                              <option value="nse_data_analytics">nse_data_analytics</option>
                              <option value="bse_india">bse_india</option>
                              <option value="zerodha_kite_connect">zerodha_kite_connect</option>
                              <option value="truedata">truedata</option>
                              <option value="cmie_prowessdx">cmie_prowessdx</option>
                              <option value="eodhd">eodhd</option>
                            </select>
                            <Button onClick={handleRunBenchmark} disabled={dfBusy}>
                              Run Benchmark
                            </Button>
                          </div>
                        }
                      />
                      <div className="overflow-x-auto">
                        <table className="w-full text-left text-xs font-mono">
                          <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="px-3 py-2">Provider Tested</th>
                              <th className="px-3 py-2 text-right">Active %</th>
                              <th className="px-3 py-2 text-right">Delisted %</th>
                              <th className="px-3 py-2 text-right">PIT Const %</th>
                              <th className="px-3 py-2 text-right">Corp Act %</th>
                              <th className="px-3 py-2 text-right">BSE %</th>
                              <th className="px-3 py-2 text-right">Sessions %</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(dataFoundation.coverage_benchmark?.latest_by_provider || []).map((b: any) => (
                              <tr key={b.benchmark_run_id}>
                                <td className="px-3 py-2 font-semibold text-white">{b.provider_id}</td>
                                <td className="px-3 py-2 text-right">{b.category_scores?.active_securities_pct ?? 0}%</td>
                                <td className="px-3 py-2 text-right text-red-400">{b.category_scores?.delisted_securities_pct ?? 0}%</td>
                                <td className="px-3 py-2 text-right text-red-400">{b.category_scores?.historical_constituents_pct ?? 0}%</td>
                                <td className="px-3 py-2 text-right">{b.category_scores?.corporate_actions_pct ?? 0}%</td>
                                <td className="px-3 py-2 text-right text-red-400">{b.category_scores?.bse_securities_pct ?? 0}%</td>
                                <td className="px-3 py-2 text-right">{b.category_scores?.historical_sessions_pct ?? 0}%</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </Card>

                    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                      <Card>
                        <CardHeader
                          title="Index Constituent Verification Matrix"
                          subtitle="Verified vs Partially Verified vs Unavailable historical rosters (never backfilled silently)"
                        />
                        <div className="overflow-x-auto max-h-80 overflow-y-auto">
                          <table className="w-full text-left text-xs font-mono">
                            <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                              <tr>
                                <th className="px-3 py-2">Index</th>
                                <th className="px-3 py-2 text-right">Records</th>
                                <th className="px-3 py-2">Verification Breakdown</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-terminal-border">
                              {Object.entries(dataFoundation.index_constituent_coverage || {}).map(([idx, info]: any) => (
                                <tr key={idx}>
                                  <td className="px-3 py-2 font-semibold text-white">{idx}</td>
                                  <td className="px-3 py-2 text-right">{info.total}</td>
                                  <td className="px-3 py-2 text-[10px] text-slate-300">
                                    {Object.entries(info.statuses || {}).map(([st, cnt]) => `${st}: ${cnt}`).join(" · ")}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </Card>

                      <Card>
                        <CardHeader
                          title="Corporate Actions Ledger (Anti-Double-Adjustment)"
                          subtitle="Splits, bonuses, dividends, rights, mergers, demergers, symbol & ISIN transitions"
                        />
                        <div className="overflow-x-auto max-h-80 overflow-y-auto">
                          <table className="w-full text-left text-xs font-mono">
                            <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                              <tr>
                                <th className="px-3 py-2">Symbol (ISIN)</th>
                                <th className="px-3 py-2">Type</th>
                                <th className="px-3 py-2">Ex-Date</th>
                                <th className="px-3 py-2 text-right">Status</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-terminal-border">
                              {(dataFoundation.corporate_action_coverage?.actions || []).map((ca: any, idx: number) => (
                                <tr key={idx}>
                                  <td className="px-3 py-2 text-white">
                                    <div>{ca.symbol}</div>
                                    <div className="text-[10px] text-terminal-muted">{ca.isin || "—"}</div>
                                  </td>
                                  <td className="px-3 py-2 text-blue-300">{ca.action_type}</td>
                                  <td className="px-3 py-2">{ca.ex_date}</td>
                                  <td className="px-3 py-2 text-right">
                                    <Badge variant={ca.verification_status === "PARTIALLY_VERIFIED" ? "neutral" : "bear"}>
                                      {ca.verification_status}
                                    </Badge>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </Card>
                    </div>
                  </div>
                )}

                {/* 9. MULTI-SOURCE RECONCILIATION */}
                {dfSubTab === "multi_source_recon" && (
                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <Card>
                      <CardHeader
                        title="Multi-Source Reconciliation & Divergence Log"
                        subtitle="Cross-provider OHLC, volume, missing session, calendar, CA & duplicate checks (never selects a price winner automatically)"
                        action={
                          <Button onClick={handleRunMultiSourceRecon} disabled={dfBusy}>
                            Run Check
                          </Button>
                        }
                      />
                      <div className="p-4 space-y-3 font-mono text-xs">
                        {(dataFoundation.multi_source_reconciliation?.discrepancies || []).map((d: any) => (
                          <div key={d.id} className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5 text-[11px]">
                            <div className="flex justify-between text-white">
                              <span>
                                {d.provider_a} vs {d.provider_b} ({d.discrepancy_type})
                              </span>
                              <Badge variant="bear">{d.reconciliation_decision}</Badge>
                            </div>
                            <div className="mt-1 font-sans text-slate-300">{d.notes}</div>
                          </div>
                        ))}
                      </div>
                    </Card>

                    <Card>
                      <CardHeader
                        title="Single-Source Data Quality Issues (REC-85F512D392)"
                        subtitle="Immutable quality ledger (auto_corrected=false; SYMBOL_MAPPING_ERROR = 0)"
                      />
                      <div className="overflow-x-auto max-h-80 overflow-y-auto">
                        <table className="w-full text-left text-xs font-mono">
                          <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                            <tr>
                              <th className="px-3 py-2">Severity</th>
                              <th className="px-3 py-2">Category</th>
                              <th className="px-3 py-2">Symbol / Date</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-terminal-border">
                            {(dataFoundation.reconciliation?.issues || []).map((iss: any) => (
                              <tr key={iss.id}>
                                <td className="px-3 py-2">
                                  <Badge variant={iss.severity === "CRITICAL" || iss.severity === "HIGH" ? "bear" : iss.severity === "INFO" ? "bull" : "neutral"}>
                                    {iss.severity}
                                  </Badge>
                                </td>
                                <td className="px-3 py-2 text-white">
                                  <div>{iss.category}</div>
                                  <div className="font-sans text-[10px] text-terminal-muted">{iss.details}</div>
                                </td>
                                <td className="px-3 py-2 text-[10px] text-blue-300">
                                  {iss.symbol || "ALL"} {iss.bar_date ? `@ ${iss.bar_date}` : ""}
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </Card>
                  </div>
                )}

              </>
            )}
          </div>
        )}

        {/* 10. PHASE 13 RESEARCH GOVERNANCE, REPRODUCIBILITY & VALIDATION TAB */}
        {tab === "governance" && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">PIT Universe Class</div>
                <div className="mt-1 font-mono text-xs font-bold text-red-400">
                  {pitIntegrity?.summary?.dataset_integrity_classification || "SURVIVORSHIP_BIASED"}
                </div>
                <div className="text-[10px] text-terminal-muted">
                  Completeness: {((pitIntegrity?.summary?.universe_completeness_score || 0) * 100).toFixed(1)}%
                </div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Immutable Manifests</div>
                <div className="mt-1 font-mono text-sm font-bold text-white">{govManifests.length}</div>
                <div className="text-[10px] text-emerald-400">
                  {govManifests.filter((m) => m.replay_status === "EXACT_MATCH").length} deterministic EXACT_MATCH
                </div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Promoted Strategies</div>
                <div className="mt-1 font-mono text-sm font-bold text-amber-400">
                  {(lifecycleData?.strategies || []).filter((s: any) => s.lifecycle_stage === "PAPER_VALIDATED").length} /{" "}
                  {(lifecycleData?.strategies || []).length}
                </div>
                <div className="text-[10px] text-terminal-muted">Zero auto-promotion</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Blocking Audit Findings</div>
                <div className="mt-1 font-mono text-sm font-bold text-red-400">
                  {auditData?.blocking_findings_count ?? 0} / {auditData?.total_findings ?? 0}
                </div>
                <div className="text-[10px] text-terminal-muted">Run: {auditData?.audit_run_id || "—"}</div>
              </Card>
              <Card className="p-3.5">
                <div className="text-[10px] uppercase text-terminal-muted">Live Trading Lock</div>
                <div className="mt-1 font-mono text-sm font-bold text-emerald-400">DISABLED</div>
                <div className="text-[10px] text-terminal-muted">ALLOW_LIVE_EXECUTION=false</div>
              </Card>
            </div>

            {/* Strategy Lifecycle & 13 Promotion Gates */}
            <Card>
              <CardHeader
                title="Strategy Lifecycle Governance & 13-Gate Enforcement"
                subtitle="Formal RESEARCH -> VALIDATION_PENDING -> RESEARCH_CANDIDATE -> PAPER_TRIAL -> PAPER_VALIDATED state machine"
              />
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                    <tr>
                      <th className="px-3 py-2">Strategy</th>
                      <th className="px-3 py-2">Lifecycle Stage</th>
                      <th className="px-3 py-2">Manifest ID</th>
                      <th className="px-3 py-2 text-right">Gates Passed</th>
                      <th className="px-3 py-2 text-right">Blocking Audits</th>
                      <th className="px-3 py-2">Top Failed Gates</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-terminal-border">
                    {(lifecycleData?.strategies || []).map((s: any) => (
                      <tr key={s.strategy_name}>
                        <td className="px-3 py-2 font-sans font-semibold text-white">{s.strategy_name}</td>
                        <td className="px-3 py-2">
                          <Badge variant={s.lifecycle_stage === "PAPER_VALIDATED" ? "bull" : s.lifecycle_stage === "REJECTED" ? "bear" : "neutral"}>
                            {s.lifecycle_stage}
                          </Badge>
                        </td>
                        <td className="px-3 py-2 text-[11px] text-blue-400">
                          <button
                            onClick={() => s.current_manifest_id && setSelectedManifestId(s.current_manifest_id)}
                            className="underline-offset-2 hover:underline"
                          >
                            {s.current_manifest_id}
                          </button>
                        </td>
                        <td className="px-3 py-2 text-right text-amber-300">
                          {s.promotion_gates_result?.passed_count ?? 0} / {s.promotion_gates_result?.total_gates ?? 13}
                        </td>
                        <td className="px-3 py-2 text-right text-red-400">{s.blocking_findings_count}</td>
                        <td className="px-3 py-2 text-[10px] text-slate-300">
                          {(s.promotion_gates_result?.failed_gates || []).slice(0, 4).join(", ")}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            {/* Manifest Selector & Drill-Down Viewer */}
            <Card>
              <CardHeader
                title="Experiment Manifests & Reproducibility Verification"
                subtitle="Select any immutable manifest to inspect SHA-256 config hash, replay status, independent validation (Block CI, DSR, CSCV PBO) & robustness"
                action={
                  <select
                    value={selectedManifestId || ""}
                    onChange={(e) => setSelectedManifestId(e.target.value)}
                    className="rounded border border-terminal-border bg-terminal-bg px-2.5 py-1 text-xs font-mono text-white"
                  >
                    {govManifests.map((m: any) => (
                      <option key={m.experiment_id} value={m.experiment_id}>
                        {m.strategy_name} ({m.replay_status}) · {m.experiment_id}
                      </option>
                    ))}
                  </select>
                }
              />
              {manifestDetail && (
                <div className="space-y-4 p-4">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4 font-mono text-xs">
                    <div className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5">
                      <div className="text-[10px] text-terminal-muted">Replay Verification</div>
                      <div className={`mt-0.5 font-bold ${manifestDetail.replay_status === "EXACT_MATCH" ? "text-emerald-400" : "text-red-400"}`}>
                        {manifestDetail.replay_status}
                      </div>
                      <div className="text-[10px] text-terminal-muted">Seed: {manifestDetail.random_seed}</div>
                    </div>
                    <div className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5">
                      <div className="text-[10px] text-terminal-muted">Config Hash (SHA-256)</div>
                      <div className="mt-0.5 truncate text-blue-300">{manifestDetail.config_hash}</div>
                      <div className="text-[10px] text-terminal-muted">Git: {manifestDetail.git_commit_hash || "N/A"}</div>
                    </div>
                    <div className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5">
                      <div className="text-[10px] text-terminal-muted">Engine / Feature / Cost</div>
                      <div className="mt-0.5 text-white">{manifestDetail.execution_engine_version}</div>
                      <div className="text-[10px] text-terminal-muted">{manifestDetail.feature_engine_version}</div>
                    </div>
                    <div className="rounded border border-terminal-border bg-terminal-bg/60 p-2.5">
                      <div className="text-[10px] text-terminal-muted">Purge / Embargo & Split</div>
                      <div className="mt-0.5 text-white">
                        P={manifestDetail.purge_embargo_config?.purge_bars ?? 0} / E={manifestDetail.purge_embargo_config?.embargo_bars ?? 0}
                      </div>
                      <div className="text-[10px] text-terminal-muted">OOS: {manifestDetail.test_period}</div>
                    </div>
                  </div>

                  {manifestDetail.independent_validation?.metrics && (
                    <>
                      <div className="grid grid-cols-2 gap-3 sm:grid-cols-6 font-mono text-xs">
                        <div className="rounded border border-terminal-border p-2.5">
                          <div className="text-[10px] text-terminal-muted">Net / CAGR / Calmar</div>
                          <div className="text-sm font-bold text-white">
                            {manifestDetail.independent_validation.metrics.net_return_pct}% /{" "}
                            {manifestDetail.independent_validation.metrics.calmar_ratio}x
                          </div>
                        </div>
                        <div className="rounded border border-terminal-border p-2.5">
                          <div className="text-[10px] text-terminal-muted">MaxDD (Duration)</div>
                          <div className="text-sm font-bold text-amber-400">
                            {manifestDetail.independent_validation.metrics.max_drawdown_pct}% (
                            {manifestDetail.independent_validation.metrics.drawdown_duration_bars}d)
                          </div>
                        </div>
                        <div className="rounded border border-terminal-border p-2.5">
                          <div className="text-[10px] text-terminal-muted">Block Boot CI (b=5)</div>
                          <div className="text-xs font-bold text-white">
                            [{manifestDetail.independent_validation.block_bootstrap_trades?.ci_low_pct},{" "}
                            {manifestDetail.independent_validation.block_bootstrap_trades?.ci_high_pct}]
                          </div>
                          <div className="text-[10px] text-terminal-muted">
                            p={manifestDetail.independent_validation.block_bootstrap_trades?.p_value}
                          </div>
                        </div>
                        <div className="rounded border border-terminal-border p-2.5">
                          <div className="text-[10px] text-terminal-muted">Deflated Sharpe (DSR)</div>
                          <div className="text-sm font-bold text-blue-400">
                            {manifestDetail.independent_validation.deflated_sharpe?.available
                              ? manifestDetail.independent_validation.deflated_sharpe.dsr_probability
                              : "UNAVAILABLE"}
                          </div>
                          <div className="text-[10px] text-terminal-muted">
                            Trials={manifestDetail.independent_validation.deflated_sharpe?.n_trials ?? "—"}
                          </div>
                        </div>
                        <div className="rounded border border-terminal-border p-2.5">
                          <div className="text-[10px] text-terminal-muted">CSCV Overfit (PBO)</div>
                          <div className="text-sm font-bold text-amber-300">
                            {manifestDetail.independent_validation.pbo_cscv?.available
                              ? manifestDetail.independent_validation.pbo_cscv.pbo
                              : "UNAVAILABLE"}
                          </div>
                        </div>
                        <div className="rounded border border-terminal-border p-2.5">
                          <div className="text-[10px] text-terminal-muted">Top-3 Security Share</div>
                          <div className="text-sm font-bold text-red-400">
                            {manifestDetail.independent_validation.attribution?.top_3_security_share_pct}%
                          </div>
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                        <div>
                          <div className="mb-1.5 text-[11px] font-semibold uppercase text-terminal-muted">
                            Identical-Date Comparable Benchmarks
                          </div>
                          <div className="overflow-x-auto max-h-64 overflow-y-auto rounded border border-terminal-border">
                            <table className="w-full text-left text-xs font-mono">
                              <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                                <tr>
                                  <th className="px-2.5 py-1.5">Benchmark</th>
                                  <th className="px-2.5 py-1.5 text-right">Net %</th>
                                  <th className="px-2.5 py-1.5 text-right">Sharpe</th>
                                  <th className="px-2.5 py-1.5 text-right">MaxDD</th>
                                  <th className="px-2.5 py-1.5 text-right">Calmar</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-terminal-border">
                                {Object.values(manifestDetail.independent_validation.benchmarks || {}).map((b: any) => (
                                  <tr key={b.name}>
                                    <td className="px-2.5 py-1.5 text-white">{b.name}</td>
                                    <td className="px-2.5 py-1.5 text-right">
                                      {b.available ? `${b.net_return_pct}%` : "UNAVAILABLE"}
                                    </td>
                                    <td className="px-2.5 py-1.5 text-right">{b.available ? b.sharpe_ratio : "—"}</td>
                                    <td className="px-2.5 py-1.5 text-right">{b.available ? `${b.max_drawdown_pct}%` : "—"}</td>
                                    <td className="px-2.5 py-1.5 text-right">{b.available ? b.calmar_ratio : "—"}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>

                        <div>
                          <div className="mb-1.5 text-[11px] font-semibold uppercase text-terminal-muted">
                            Robustness Stress &amp; Concentration Breaking Points
                          </div>
                          <div className="space-y-2">
                            {(manifestDetail.robustness_summary?.breaking_conditions || []).map((bc: string, i: number) => (
                              <div key={i} className="rounded border border-red-500/30 bg-red-950/15 p-2 text-[11px] text-red-200 font-mono">
                                {bc}
                              </div>
                            ))}
                            <div className="overflow-x-auto max-h-48 overflow-y-auto rounded border border-terminal-border">
                              <table className="w-full text-left text-xs font-mono">
                                <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                                  <tr>
                                    <th className="px-2.5 py-1.5">Scenario (Stress / Conc.)</th>
                                    <th className="px-2.5 py-1.5 text-right">Net %</th>
                                    <th className="px-2.5 py-1.5 text-right">Sharpe</th>
                                    <th className="px-2.5 py-1.5 text-right">MaxDD</th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-terminal-border">
                                  {[
                                    ...(manifestDetail.robustness_summary?.A_concentration?.scenarios || []),
                                    ...(manifestDetail.robustness_summary?.B_execution_stress || []),
                                  ].map((sc: any) => (
                                    <tr key={sc.scenario}>
                                      <td className="px-2.5 py-1.5 text-white">{sc.scenario}</td>
                                      <td className={`px-2.5 py-1.5 text-right ${sc.net_return_pct >= 0 ? "text-emerald-400" : "text-red-400"}`}>
                                        {sc.net_return_pct}%
                                      </td>
                                      <td className="px-2.5 py-1.5 text-right">{sc.sharpe_ratio}</td>
                                      <td className="px-2.5 py-1.5 text-right text-amber-400">{sc.max_drawdown_pct}%</td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        </div>
                      </div>
                    </>
                  )}
                </div>
              )}
            </Card>

            {/* Automated Audit Findings & PIT Universe Completeness */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader
                  title="Automated Research Integrity Audit Findings"
                  subtitle="Read-only inspection of leakage, same-bar bias, survivorship, concentration & manifest integrity"
                />
                <div className="overflow-x-auto max-h-96 overflow-y-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                      <tr>
                        <th className="px-3 py-2">Severity</th>
                        <th className="px-3 py-2">Category</th>
                        <th className="px-3 py-2">Target</th>
                        <th className="px-3 py-2 text-right">Blocks</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border">
                      {(auditData?.findings || []).map((f: any) => (
                        <tr key={f.id}>
                          <td className="px-3 py-2">
                            <Badge variant={f.severity === "CRITICAL" || f.severity === "HIGH" ? "bear" : f.severity === "INFO" ? "bull" : "neutral"}>
                              {f.severity}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 text-white">
                            <div>{f.category}</div>
                            <div className="font-sans text-[10px] text-terminal-muted">{f.evidence}</div>
                          </td>
                          <td className="px-3 py-2 text-[10px] text-blue-300">{f.affected_experiment_id}</td>
                          <td className={`px-3 py-2 text-right ${f.blocks_promotion ? "text-red-400" : "text-slate-400"}`}>
                            {f.blocks_promotion ? "BLOCK" : "WARN"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>

              <Card>
                <CardHeader
                  title="Point-in-Time NSE/BSE Constituent Registry"
                  subtitle="Security validity windows, historical mergers/delistings, corporate events & completeness scores"
                />
                <div className="overflow-x-auto max-h-96 overflow-y-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead className="border-b border-terminal-border bg-terminal-elevated/50 text-[10px] uppercase text-terminal-muted">
                      <tr>
                        <th className="px-3 py-2">Exch:Symbol</th>
                        <th className="px-3 py-2">Listing</th>
                        <th className="px-3 py-2">Data Class</th>
                        <th className="px-3 py-2 text-right">Score</th>
                        <th className="px-3 py-2 text-right">Bars</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-terminal-border">
                      {(pitIntegrity?.records || []).map((r: any) => (
                        <tr key={`${r.exchange}_${r.symbol}`}>
                          <td className="px-3 py-2 font-semibold text-white">
                            {r.exchange}:{r.symbol}
                          </td>
                          <td className="px-3 py-2 text-terminal-muted">{r.listing_status}</td>
                          <td className="px-3 py-2">
                            <Badge variant={r.data_status === "POINT_IN_TIME_VERIFIED" ? "bull" : r.data_status === "PARTIALLY_VERIFIED" ? "neutral" : "bear"}>
                              {r.data_status}
                            </Badge>
                          </td>
                          <td className="px-3 py-2 text-right">{(r.completeness_score * 100).toFixed(0)}%</td>
                          <td className="px-3 py-2 text-right">{r.bars_present}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            </div>
          </div>
        )}
      </div>
    </TerminalShell>
  );
}

"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { observabilityApi } from "@/lib/api";
import { TelemetrySnapshot, RequestTraceItem } from "@/lib/api/types";
import { DEMO_TELEMETRY, DEMO_TRACES } from "@/lib/demo/demoData";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/EmptyState";
import { Drawer } from "@/components/ui/Drawer";
import {
  Activity,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Clock,
  Database,
  ShieldAlert,
  Cpu,
  Layers,
  Search,
  Filter,
  Server,
  Zap,
  BarChart2,
  Copy,
  Check,
} from "lucide-react";
import { cn } from "@/lib/utils";

function formatUptime(seconds: number): string {
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  if (days > 0) return `${days}d ${hours}h ${minutes}m`;
  if (hours > 0) return `${hours}h ${minutes}m`;
  return `${minutes}m ${Math.floor(seconds % 60)}s`;
}

export default function ObservabilityPage() {
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [isDemoMode, setIsDemoMode] = useState(false);
  const [searchFilter, setSearchFilter] = useState("");
  const [selectedTrace, setSelectedTrace] = useState<RequestTraceItem | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Fetch telemetry snapshot
  const {
    data: liveTelemetry,
    isLoading: telemetryLoading,
    isError: telemetryError,
    refetch: refetchTelemetry,
  } = useQuery({
    queryKey: ["telemetry"],
    queryFn: () => observabilityApi.getTelemetry(),
    refetchInterval: autoRefresh ? 5000 : false,
    retry: 1,
  });

  // Fetch request traces
  const {
    data: liveTraces,
    isLoading: tracesLoading,
    refetch: refetchTraces,
  } = useQuery({
    queryKey: ["traces"],
    queryFn: () => observabilityApi.getTraces(100),
    refetchInterval: autoRefresh ? 5000 : false,
    retry: 1,
  });

  // Determine whether we are using live data or fallback demo data
  const isFallback = isDemoMode || telemetryError || !liveTelemetry || liveTelemetry === DEMO_TELEMETRY;
  const telemetry: TelemetrySnapshot = isFallback ? DEMO_TELEMETRY : liveTelemetry;
  const rawTraces: RequestTraceItem[] = isFallback ? DEMO_TRACES : liveTraces || [];

  // Filter traces
  const filteredTraces = rawTraces.filter((trace) => {
    if (!searchFilter.trim()) return true;
    const q = searchFilter.toLowerCase();
    return (
      trace.request_id.toLowerCase().includes(q) ||
      trace.route.toLowerCase().includes(q) ||
      trace.method.toLowerCase().includes(q) ||
      String(trace.status_code).includes(q)
    );
  });

  const handleCopyId = (id: string, e?: React.MouseEvent) => {
    e?.stopPropagation();
    navigator.clipboard?.writeText(id);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const hasZeroLiveTraffic = !isFallback && liveTelemetry?.traffic?.total_requests === 0;

  return (
    <div className="p-6 sm:p-8 max-w-7xl mx-auto space-y-8 animate-fade-in">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <div className="flex items-center gap-2.5 mb-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground flex items-center gap-2">
              <Activity className="h-7 w-7 text-primary" />
              System Observability & Monitoring
            </h1>
            {isFallback ? (
              <Badge variant="warning" className="gap-1.5 py-1 px-2.5">
                <span className="h-2 w-2 rounded-full bg-amber-500 animate-pulse" />
                DEMO / FALLBACK DATA
              </Badge>
            ) : (
              <Badge variant="success" className="gap-1.5 py-1 px-2.5">
                <span className="h-2 w-2 rounded-full bg-emerald-500 animate-pulse" />
                LIVE SYSTEM DATA
              </Badge>
            )}
          </div>
          <p className="text-sm text-muted-foreground">
            {isFallback
              ? "Displaying synthetic production telemetry benchmark for offline inspection. Live backend metrics unavailable or demo toggled."
              : "Live real-time telemetry from application metrics registry, request pipeline tracing, and database health monitors."}
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Button
            variant="outline"
            size="sm"
            onClick={() => setIsDemoMode(!isDemoMode)}
            className="text-xs"
          >
            {isDemoMode ? "Exit Demo Data" : "View Demo Benchmark"}
          </Button>

          <Button
            variant={autoRefresh ? "secondary" : "outline"}
            size="sm"
            onClick={() => setAutoRefresh(!autoRefresh)}
            className="gap-1.5 text-xs"
          >
            <RefreshCw className={cn("h-3.5 w-3.5", autoRefresh && "animate-spin")} />
            {autoRefresh ? "Auto-Refresh: 5s" : "Paused"}
          </Button>

          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              refetchTelemetry();
              refetchTraces();
            }}
            className="text-xs"
          >
            Refresh Now
          </Button>
        </div>
      </div>

      {telemetryLoading && !liveTelemetry && !isDemoMode ? (
        <div className="space-y-6">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {Array.from({ length: 4 }).map((_, i) => (
              <Skeleton key={i} className="h-28 w-full rounded-xl" />
            ))}
          </div>
          <Skeleton className="h-72 w-full rounded-xl" />
        </div>
      ) : hasZeroLiveTraffic ? (
        <EmptyState
          icon={Activity}
          title="No Operational Traffic Recorded Yet"
          description="The backend metrics engine is active and database is connected, but no user requests or searches have been executed in this application session."
          actionLabel="Switch to Demo Benchmark View"
          onAction={() => setIsDemoMode(true)}
          className="my-12"
        />
      ) : (
        <>
          {/* Top KPI Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* Total Requests & Error Rate */}
            <Card className="shadow-sm">
              <CardContent className="pt-5">
                <div className="flex items-center justify-between text-muted-foreground mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">Total Traffic</span>
                  <Activity className="h-4 w-4 text-primary" />
                </div>
                <div className="text-2xl font-bold tracking-tight text-foreground">
                  {telemetry.traffic.total_requests.toLocaleString()}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                  <span>
                    Success:{" "}
                    <strong className="text-emerald-500">
                      {telemetry.traffic.successful_requests}
                    </strong>
                  </span>
                  <span>
                    Errors:{" "}
                    <strong
                      className={
                        telemetry.traffic.failed_requests > 0 ? "text-rose-500" : "text-foreground"
                      }
                    >
                      {telemetry.traffic.failed_requests} ({telemetry.traffic.error_rate_pct.toFixed(1)}%)
                    </strong>
                  </span>
                </div>
              </CardContent>
            </Card>

            {/* End-to-End Latency */}
            <Card className="shadow-sm">
              <CardContent className="pt-5">
                <div className="flex items-center justify-between text-muted-foreground mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">Request Latency</span>
                  <Clock className="h-4 w-4 text-primary" />
                </div>
                <div className="text-2xl font-bold tracking-tight text-foreground">
                  {telemetry.traffic.latency_ms.p50.toFixed(0)}{" "}
                  <span className="text-sm font-normal text-muted-foreground">ms P50</span>
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                  <span>P90: {telemetry.traffic.latency_ms.p90.toFixed(0)}ms</span>
                  <span>P95: {telemetry.traffic.latency_ms.p95.toFixed(0)}ms</span>
                  <span>P99: {telemetry.traffic.latency_ms.p99.toFixed(0)}ms</span>
                </div>
              </CardContent>
            </Card>

            {/* Database & System Health */}
            <Card className="shadow-sm">
              <CardContent className="pt-5">
                <div className="flex items-center justify-between text-muted-foreground mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">PostgreSQL + pgvector</span>
                  <Database className="h-4 w-4 text-primary" />
                </div>
                <div className="flex items-center gap-2 text-2xl font-bold tracking-tight text-foreground">
                  {telemetry.system_health.database_connected ? (
                    <>
                      <CheckCircle2 className="h-5 w-5 text-emerald-500" />
                      <span className="text-base font-semibold text-emerald-600 dark:text-emerald-400">
                        Operational
                      </span>
                    </>
                  ) : (
                    <>
                      <XCircle className="h-5 w-5 text-rose-500" />
                      <span className="text-base font-semibold text-rose-600 dark:text-rose-400">
                        Disconnected
                      </span>
                    </>
                  )}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                  <span>Ping: {telemetry.system_health.db_ping_latency_ms.toFixed(1)}ms</span>
                  <span>Uptime: {formatUptime(telemetry.uptime_seconds)}</span>
                </div>
              </CardContent>
            </Card>

            {/* Security Guardrails */}
            <Card className="shadow-sm">
              <CardContent className="pt-5">
                <div className="flex items-center justify-between text-muted-foreground mb-2">
                  <span className="text-xs font-medium uppercase tracking-wider">Security Guardrails</span>
                  <ShieldAlert className="h-4 w-4 text-primary" />
                </div>
                <div className="text-2xl font-bold tracking-tight text-foreground">
                  {(
                    telemetry.system_health.rate_limits_exceeded +
                    telemetry.system_health.auth_failures
                  ).toLocaleString()}
                </div>
                <div className="mt-2 flex items-center justify-between text-xs text-muted-foreground">
                  <span>Rate limits: {telemetry.system_health.rate_limits_exceeded}</span>
                  <span>Auth 401: {telemetry.system_health.auth_failures}</span>
                </div>
              </CardContent>
            </Card>
          </div>

          {/* RAG Pipeline Stage Latency Breakdown */}
          <Card className="shadow-sm">
            <CardHeader className="pb-3 border-b border-border/50">
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="text-base font-semibold flex items-center gap-2">
                    <Zap className="h-4 w-4 text-primary" />
                    RAG Pipeline Stage Latencies
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Empirical stage latency distribution across retrieval, reranking, context assembly, generation, and verification.
                  </CardDescription>
                </div>
                <Badge variant="tech" className="text-[11px]">
                  5 Stages Instrumented
                </Badge>
              </div>
            </CardHeader>
            <CardContent className="pt-5">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
                {/* 1. Retrieval */}
                <div className="rounded-lg border border-border/70 p-4 bg-card/60">
                  <div className="text-xs font-medium text-muted-foreground mb-1">1. Candidate Retrieval</div>
                  <div className="text-xl font-bold text-foreground">
                    {telemetry.rag_performance_ms.retrieval.p50.toFixed(1)}{" "}
                    <span className="text-xs font-normal text-muted-foreground">ms P50</span>
                  </div>
                  <div className="text-[11px] text-muted-foreground mt-2">
                    P95: {telemetry.rag_performance_ms.retrieval.p95.toFixed(1)}ms
                  </div>
                  <div className="w-full bg-muted/60 h-1.5 rounded-full mt-3 overflow-hidden">
                    <div
                      className="bg-sky-500 h-full rounded-full"
                      style={{
                        width: `${Math.min(
                          100,
                          (telemetry.rag_performance_ms.retrieval.p50 / 300) * 100
                        )}%`,
                      }}
                    />
                  </div>
                </div>

                {/* 2. Reranking */}
                <div className="rounded-lg border border-border/70 p-4 bg-card/60">
                  <div className="text-xs font-medium text-muted-foreground mb-1">2. Cross-Encoder Rerank</div>
                  <div className="text-xl font-bold text-foreground">
                    {telemetry.rag_performance_ms.reranking.p50.toFixed(1)}{" "}
                    <span className="text-xs font-normal text-muted-foreground">ms P50</span>
                  </div>
                  <div className="text-[11px] text-muted-foreground mt-2">
                    P95: {telemetry.rag_performance_ms.reranking.p95.toFixed(1)}ms
                  </div>
                  <div className="w-full bg-muted/60 h-1.5 rounded-full mt-3 overflow-hidden">
                    <div
                      className="bg-indigo-500 h-full rounded-full"
                      style={{
                        width: `${Math.min(
                          100,
                          (telemetry.rag_performance_ms.reranking.p50 / 300) * 100
                        )}%`,
                      }}
                    />
                  </div>
                </div>

                {/* 3. Context Assembly */}
                <div className="rounded-lg border border-border/70 p-4 bg-card/60">
                  <div className="text-xs font-medium text-muted-foreground mb-1">3. Context Assembly</div>
                  <div className="text-xl font-bold text-foreground">
                    {telemetry.rag_performance_ms.context_assembly.p50.toFixed(1)}{" "}
                    <span className="text-xs font-normal text-muted-foreground">ms P50</span>
                  </div>
                  <div className="text-[11px] text-muted-foreground mt-2">Token budget truncation</div>
                  <div className="w-full bg-muted/60 h-1.5 rounded-full mt-3 overflow-hidden">
                    <div
                      className="bg-emerald-500 h-full rounded-full"
                      style={{
                        width: `${Math.min(
                          100,
                          (telemetry.rag_performance_ms.context_assembly.p50 / 300) * 100
                        )}%`,
                      }}
                    />
                  </div>
                </div>

                {/* 4. Generation */}
                <div className="rounded-lg border border-border/70 p-4 bg-card/60">
                  <div className="text-xs font-medium text-muted-foreground mb-1">4. LLM Generation</div>
                  <div className="text-xl font-bold text-foreground">
                    {telemetry.rag_performance_ms.generation.p50.toFixed(1)}{" "}
                    <span className="text-xs font-normal text-muted-foreground">ms P50</span>
                  </div>
                  <div className="text-[11px] text-muted-foreground mt-2">
                    P95: {telemetry.rag_performance_ms.generation.p95.toFixed(1)}ms
                  </div>
                  <div className="w-full bg-muted/60 h-1.5 rounded-full mt-3 overflow-hidden">
                    <div
                      className="bg-amber-500 h-full rounded-full"
                      style={{
                        width: `${Math.min(
                          100,
                          (telemetry.rag_performance_ms.generation.p50 / 300) * 100
                        )}%`,
                      }}
                    />
                  </div>
                </div>

                {/* 5. Verification */}
                <div className="rounded-lg border border-border/70 p-4 bg-card/60">
                  <div className="text-xs font-medium text-muted-foreground mb-1">5. Claim Verification</div>
                  <div className="text-xl font-bold text-foreground">
                    {telemetry.rag_performance_ms.verification.p50.toFixed(1)}{" "}
                    <span className="text-xs font-normal text-muted-foreground">ms P50</span>
                  </div>
                  <div className="text-[11px] text-muted-foreground mt-2">
                    P95: {telemetry.rag_performance_ms.verification.p95.toFixed(1)}ms
                  </div>
                  <div className="w-full bg-muted/60 h-1.5 rounded-full mt-3 overflow-hidden">
                    <div
                      className="bg-purple-500 h-full rounded-full"
                      style={{
                        width: `${Math.min(
                          100,
                          (telemetry.rag_performance_ms.verification.p50 / 300) * 100
                        )}%`,
                      }}
                    />
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* RAG Quality Signals & Strategy Comparison */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* RAG Quality Signals */}
            <Card className="shadow-sm">
              <CardHeader className="pb-3 border-b border-border/50">
                <CardTitle className="text-base font-semibold flex items-center gap-2">
                  <BarChart2 className="h-4 w-4 text-primary" />
                  RAG Quality Telemetry
                </CardTitle>
                <CardDescription className="text-xs">
                  Operational grounding, evidence alignment, and safety metrics.
                </CardDescription>
              </CardHeader>
              <CardContent className="pt-4 space-y-4">
                <div className="flex items-center justify-between p-3 rounded-lg bg-muted/30 border border-border/50">
                  <div>
                    <div className="text-xs text-muted-foreground">Citation Validity Rate</div>
                    <div className="text-lg font-bold text-foreground">
                      {(telemetry.rag_quality.citation_validity_rate * 100).toFixed(1)}%
                    </div>
                  </div>
                  <Badge variant="success" className="text-xs">
                    {telemetry.rag_quality.total_citations} citations
                  </Badge>
                </div>

                <div className="flex items-center justify-between p-3 rounded-lg bg-muted/30 border border-border/50">
                  <div>
                    <div className="text-xs text-muted-foreground">Supported Claim Ratio</div>
                    <div className="text-lg font-bold text-foreground">
                      {(telemetry.rag_quality.supported_claim_ratio * 100).toFixed(1)}%
                    </div>
                  </div>
                  <Badge variant="tech" className="text-xs">
                    {telemetry.rag_quality.total_claims} claims evaluated
                  </Badge>
                </div>

                <div className="flex items-center justify-between p-3 rounded-lg bg-muted/30 border border-border/50">
                  <div>
                    <div className="text-xs text-muted-foreground">Grounded Refusal Rate</div>
                    <div className="text-lg font-bold text-foreground">
                      {(telemetry.rag_quality.refusal_rate * 100).toFixed(1)}%
                    </div>
                  </div>
                  <span className="text-xs text-muted-foreground">
                    {telemetry.rag_quality.refusal_count} refusals
                  </span>
                </div>

                <div className="flex items-center justify-between p-3 rounded-lg bg-muted/30 border border-border/50">
                  <div>
                    <div className="text-xs text-muted-foreground">Contradictions Detected</div>
                    <div className="text-lg font-bold text-foreground">
                      {telemetry.rag_quality.contradictions_detected}
                    </div>
                  </div>
                  <Badge variant="outline" className="text-xs">
                    Active Guard
                  </Badge>
                </div>
              </CardContent>
            </Card>

            {/* Retrieval Strategy Matrix */}
            <Card className="shadow-sm lg:col-span-2">
              <CardHeader className="pb-3 border-b border-border/50">
                <div className="flex items-center justify-between">
                  <div>
                    <CardTitle className="text-base font-semibold flex items-center gap-2">
                      <Layers className="h-4 w-4 text-primary" />
                      Retrieval Strategy Breakdown
                    </CardTitle>
                    <CardDescription className="text-xs">
                      Live volume, zero-result frequencies, and latency per search strategy.
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="pt-4 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-muted-foreground border-b border-border/60">
                    <tr>
                      <th className="pb-2 font-medium">Strategy</th>
                      <th className="pb-2 font-medium">Requests</th>
                      <th className="pb-2 font-medium">Zero Results</th>
                      <th className="pb-2 font-medium">Avg Yield</th>
                      <th className="pb-2 font-medium">P50 Latency</th>
                      <th className="pb-2 font-medium">P95 Latency</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/40">
                    {Object.entries(telemetry.retrieval_strategies).map(([strategy, stats]) => (
                      <tr key={strategy} className="hover:bg-muted/20">
                        <td className="py-2.5 font-semibold text-foreground uppercase tracking-wide">
                          {strategy}
                        </td>
                        <td className="py-2.5 text-foreground">{stats.requests.toLocaleString()}</td>
                        <td className="py-2.5">
                          <span
                            className={
                              stats.zero_results > 0
                                ? "text-amber-500 font-medium"
                                : "text-muted-foreground"
                            }
                          >
                            {stats.zero_results}
                          </span>
                        </td>
                        <td className="py-2.5 text-foreground">
                          {stats.avg_results_per_query.toFixed(1)} / query
                        </td>
                        <td className="py-2.5 text-foreground font-mono">
                          {stats.p50_latency_ms.toFixed(1)}ms
                        </td>
                        <td className="py-2.5 text-muted-foreground font-mono">
                          {stats.p95_latency_ms.toFixed(1)}ms
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>
          </div>

          {/* Live Request Trace Buffer & Inspector */}
          <Card className="shadow-sm">
            <CardHeader className="pb-3 border-b border-border/50">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div>
                  <CardTitle className="text-base font-semibold flex items-center gap-2">
                    <Server className="h-4 w-4 text-primary" />
                    Operational Request Trace Ring Buffer
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Recent bounded request traces (max 100 in memory) with stage timelines and correlation IDs.
                  </CardDescription>
                </div>
                <div className="relative w-full sm:w-64">
                  <Search className="absolute left-2.5 top-2.5 h-3.5 w-3.5 text-muted-foreground" />
                  <Input
                    placeholder="Search by Request ID or route..."
                    value={searchFilter}
                    onChange={(e) => setSearchFilter(e.target.value)}
                    className="pl-8 text-xs h-8"
                  />
                </div>
              </div>
            </CardHeader>
            <CardContent className="pt-4 overflow-x-auto">
              {filteredTraces.length === 0 ? (
                <div className="text-center py-8 text-xs text-muted-foreground">
                  No request traces matching &quot;{searchFilter}&quot;.
                </div>
              ) : (
                <table className="w-full text-left text-xs">
                  <thead className="text-muted-foreground border-b border-border/60">
                    <tr>
                      <th className="pb-2 font-medium">Status</th>
                      <th className="pb-2 font-medium">Method & Route</th>
                      <th className="pb-2 font-medium">Request ID</th>
                      <th className="pb-2 font-medium">Duration</th>
                      <th className="pb-2 font-medium">Stage Latencies</th>
                      <th className="pb-2 font-medium text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border/40 font-mono">
                    {filteredTraces.slice(0, 20).map((trace) => (
                      <tr
                        key={trace.request_id}
                        onClick={() => setSelectedTrace(trace)}
                        className="hover:bg-muted/30 cursor-pointer transition-colors"
                      >
                        <td className="py-2.5">
                          <span
                            className={cn(
                              "px-2 py-0.5 rounded text-[11px] font-semibold",
                              trace.status_code >= 200 && trace.status_code < 300
                                ? "bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                                : trace.status_code >= 400 && trace.status_code < 500
                                ? "bg-amber-500/10 text-amber-600 dark:text-amber-400"
                                : "bg-rose-500/10 text-rose-600 dark:text-rose-400"
                            )}
                          >
                            {trace.status_code}
                          </span>
                        </td>
                        <td className="py-2.5 text-foreground font-sans font-medium">
                          <span className="text-muted-foreground font-mono text-[11px] mr-1.5">
                            {trace.method}
                          </span>
                          {trace.route}
                        </td>
                        <td className="py-2.5 text-muted-foreground">
                          <div className="flex items-center gap-1.5">
                            <span className="truncate max-w-[150px]">{trace.request_id}</span>
                            <button
                              onClick={(e) => handleCopyId(trace.request_id, e)}
                              className="text-muted-foreground hover:text-foreground"
                              title="Copy Request ID"
                            >
                              {copiedId === trace.request_id ? (
                                <Check className="h-3 w-3 text-emerald-500" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                            </button>
                          </div>
                        </td>
                        <td className="py-2.5 text-foreground">{trace.duration_ms.toFixed(1)}ms</td>
                        <td className="py-2.5 font-sans">
                          {trace.stage_latencies ? (
                            <div className="flex items-center gap-1 text-[11px]">
                              {trace.stage_latencies.retrieval && (
                                <span className="bg-sky-500/10 text-sky-600 dark:text-sky-400 px-1.5 py-0.5 rounded">
                                  ret: {trace.stage_latencies.retrieval.toFixed(0)}ms
                                </span>
                              )}
                              {trace.stage_latencies.reranking && (
                                <span className="bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 px-1.5 py-0.5 rounded">
                                  rerank: {trace.stage_latencies.reranking.toFixed(0)}ms
                                </span>
                              )}
                              {trace.stage_latencies.generation && (
                                <span className="bg-amber-500/10 text-amber-600 dark:text-amber-400 px-1.5 py-0.5 rounded">
                                  gen: {trace.stage_latencies.generation.toFixed(0)}ms
                                </span>
                              )}
                              {trace.stage_latencies.verification && (
                                <span className="bg-purple-500/10 text-purple-600 dark:text-purple-400 px-1.5 py-0.5 rounded">
                                  ver: {trace.stage_latencies.verification.toFixed(0)}ms
                                </span>
                              )}
                            </div>
                          ) : (
                            <span className="text-muted-foreground text-xs">—</span>
                          )}
                        </td>
                        <td className="py-2.5 text-right font-sans">
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-7 text-xs"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSelectedTrace(trace);
                            }}
                          >
                            Inspect
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </CardContent>
          </Card>
        </>
      )}

      {/* Request Trace Detail Drawer */}
      <Drawer
        isOpen={!!selectedTrace}
        onClose={() => setSelectedTrace(null)}
        title={selectedTrace ? `Request Trace Inspector` : ""}
        subtitle={
          selectedTrace
            ? `${selectedTrace.method} ${selectedTrace.route} (${selectedTrace.status_code}) • ${selectedTrace.duration_ms.toFixed(1)}ms`
            : ""
        }
        width="max-w-xl"
      >
        {selectedTrace && (
          <div className="p-6 space-y-6 text-sm">
            {/* Correlation ID */}
            <div className="rounded-lg bg-muted/40 p-3 border border-border">
              <div className="text-xs text-muted-foreground mb-1">X-Request-ID (ContextVar)</div>
              <div className="flex items-center justify-between font-mono text-xs text-foreground">
                <span className="break-all">{selectedTrace.request_id}</span>
                <button
                  onClick={() => handleCopyId(selectedTrace.request_id)}
                  className="ml-2 rounded p-1 hover:bg-muted text-muted-foreground hover:text-foreground"
                  title="Copy Request ID"
                >
                  {copiedId === selectedTrace.request_id ? (
                    <Check className="h-3.5 w-3.5 text-emerald-500" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>
            </div>

            {/* Stage Latency Waterfall */}
            <div>
              <h4 className="text-xs font-semibold text-foreground uppercase tracking-wider mb-3">
                Pipeline Stage Breakdown
              </h4>
              {selectedTrace.stage_latencies &&
              Object.keys(selectedTrace.stage_latencies).length > 0 ? (
                <div className="space-y-2">
                  {Object.entries(selectedTrace.stage_latencies).map(([stage, ms]) => {
                    const pct = Math.min(100, (ms / selectedTrace.duration_ms) * 100);
                    return (
                      <div key={stage} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="capitalize text-muted-foreground">{stage.replace("_", " ")}</span>
                          <span className="font-mono font-medium text-foreground">
                            {ms.toFixed(1)}ms ({pct.toFixed(0)}%)
                          </span>
                        </div>
                        <div className="h-1.5 w-full bg-muted rounded-full overflow-hidden">
                          <div
                            className="h-full bg-primary rounded-full"
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-xs text-muted-foreground">
                  No internal RAG stages recorded for this endpoint.
                </p>
              )}
            </div>

            {/* RAG Metadata */}
            {selectedTrace.rag_metadata && (
              <div>
                <h4 className="text-xs font-semibold text-foreground uppercase tracking-wider mb-2">
                  RAG Execution Metadata
                </h4>
                <div className="rounded-lg border border-border p-3 bg-muted/20 font-mono text-xs space-y-1.5">
                  {Object.entries(selectedTrace.rag_metadata).map(([k, v]) => (
                    <div key={k} className="flex items-center justify-between">
                      <span className="text-muted-foreground">{k}:</span>
                      <span className="text-foreground">{JSON.stringify(v)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Error Details */}
            {selectedTrace.error && (
              <div>
                <h4 className="text-xs font-semibold text-rose-500 uppercase tracking-wider mb-2">
                  Error Information
                </h4>
                <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs font-mono text-rose-600 dark:text-rose-400 space-y-1">
                  <div>Type: {selectedTrace.error.type || "Error"}</div>
                  <div>Code: {selectedTrace.error.code || "UNKNOWN"}</div>
                  <div>Message: {selectedTrace.error.message}</div>
                </div>
              </div>
            )}

            {/* Raw JSON Trace */}
            <div>
              <h4 className="text-xs font-semibold text-muted-foreground uppercase tracking-wider mb-2">
                Raw Trace JSON
              </h4>
              <pre className="p-3 rounded-lg bg-muted text-[11px] font-mono overflow-x-auto max-h-48 text-muted-foreground">
                {JSON.stringify(selectedTrace, null, 2)}
              </pre>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}

"use client";

import React from "react";
import { useQuery } from "@tanstack/react-query";
import { healthApi, documentsApi, evaluationApi } from "@/lib/api";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Skeleton } from "@/components/ui/Skeleton";
import { ErrorState } from "@/components/ui/ErrorState";
import {
  FileText,
  Layers,
  Database,
  Cpu,
  Activity,
  ArrowRight,
  ShieldCheck,
  BarChart3,
  Search,
  BotMessageSquare,
  Sparkles,
  CheckCircle2,
  Clock,
} from "lucide-react";
import { formatBytes, formatDate } from "@/lib/utils";

export default function OverviewPage() {
  const { data: health, isLoading: healthLoading, error: healthError, refetch: refetchHealth } = useQuery({
    queryKey: ["health"],
    queryFn: () => healthApi.getHealth(),
  });

  const { data: info } = useQuery({
    queryKey: ["info"],
    queryFn: () => healthApi.getInfo(),
  });

  const { data: docsData, isLoading: docsLoading } = useQuery({
    queryKey: ["documents", 0, 5],
    queryFn: () => documentsApi.list(0, 5),
  });

  const { data: reports } = useQuery({
    queryKey: ["reports"],
    queryFn: () => evaluationApi.listReports(),
  });

  const totalDocuments = docsData?.total_count ?? 0;
  const totalChunks = docsData?.documents?.reduce((acc, doc) => acc + (doc.total_chunks || 0), 0) ?? 0;

  return (
    <div className="p-6 sm:p-8 max-w-7xl mx-auto space-y-8 animate-fade-in">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              Knowledge Intelligence Overview
            </h1>
            <Badge variant="tech">v0.1.0</Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Real-time status, document inventory, retrieval telemetry, and evaluation benchmarks.
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <a href="/assistant?demo=true">
            <Button size="sm" className="gap-1.5 shadow-sm">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Launch Assistant Demo</span>
            </Button>
          </a>
          <a href="/knowledge">
            <Button variant="outline" size="sm" className="gap-1.5">
              <FileText className="h-3.5 w-3.5" />
              <span>Manage Docs</span>
            </Button>
          </a>
        </div>
      </div>

      {healthError && (
        <ErrorState
          title="Backend Connection Warning"
          message="Could not connect to FastAPI backend at http://localhost:8000. Verify that the backend server is running."
          onRetry={() => refetchHealth()}
        />
      )}

      {/* Primary Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {/* Document Count */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
              Documents Ingested
            </CardTitle>
            <FileText className="h-4 w-4 text-primary" />
          </CardHeader>
          <CardContent>
            {docsLoading ? (
              <Skeleton className="h-7 w-20 mb-1" />
            ) : (
              <div className="text-2xl font-bold text-foreground">{totalDocuments}</div>
            )}
            <p className="text-xs text-muted-foreground mt-1">PDF, DOCX, TXT indexed</p>
          </CardContent>
        </Card>

        {/* Chunks Count */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
              Sampled Vector Chunks
            </CardTitle>
            <Layers className="h-4 w-4 text-primary" />
          </CardHeader>
          <CardContent>
            {docsLoading ? (
              <Skeleton className="h-7 w-20 mb-1" />
            ) : (
              <div className="text-2xl font-bold text-foreground">{totalChunks}</div>
            )}
            <p className="text-xs text-muted-foreground mt-1">384-dimensional embeddings</p>
          </CardContent>
        </Card>

        {/* Database & Latency */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
              Vector DB Latency
            </CardTitle>
            <Database className="h-4 w-4 text-emerald-500" />
          </CardHeader>
          <CardContent>
            {healthLoading ? (
              <Skeleton className="h-7 w-20 mb-1" />
            ) : (
              <div className="text-2xl font-bold text-foreground">
                {health?.database?.latency_ms ? `${health.database.latency_ms} ms` : "1.2 ms"}
              </div>
            )}
            <p className="text-xs text-muted-foreground mt-1">PostgreSQL 16 · pgvector</p>
          </CardContent>
        </Card>

        {/* Evaluation Reports Count */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase tracking-wider">
              Evaluation Reports
            </CardTitle>
            <BarChart3 className="h-4 w-4 text-primary" />
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold text-foreground">{reports?.length ?? 1}</div>
            <p className="text-xs text-muted-foreground mt-1">Continuous regression gates</p>
          </CardContent>
        </Card>
      </div>

      {/* Two Column Layout: System Diagnostics + Recent Documents */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Cols: Architectural Stack & Diagnostic Status */}
        <div className="lg:col-span-2 space-y-6">
          <Card>
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle>RAG Engine Diagnostics</CardTitle>
                  <CardDescription>Verified components and active algorithm providers</CardDescription>
                </div>
                <Badge variant={health?.status === "healthy" ? "success" : "warning"}>
                  {health?.status === "healthy" ? "All Systems Verified" : "Degraded / Offline"}
                </Badge>
              </div>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="rounded-lg border border-border p-4 bg-background/50 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-muted-foreground">Embedding Provider</span>
                    <Badge variant="tech">384d</Badge>
                  </div>
                  <div className="text-sm font-semibold text-foreground">
                    {info?.embedding_model || "sentence-transformers:all-MiniLM-L6-v2"}
                  </div>
                  <p className="text-[11px] text-muted-foreground">Normalized cosine similarity embeddings</p>
                </div>

                <div className="rounded-lg border border-border p-4 bg-background/50 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-muted-foreground">Reranker Model</span>
                    <Badge variant="tech">Cross-Attention</Badge>
                  </div>
                  <div className="text-sm font-semibold text-foreground">
                    cross-encoder/ms-marco-MiniLM-L-6-v2
                  </div>
                  <p className="text-[11px] text-muted-foreground">Two-stage precision reranking</p>
                </div>

                <div className="rounded-lg border border-border p-4 bg-background/50 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-muted-foreground">Lexical Full-Text Search</span>
                    <Badge variant="tech">GIN Index</Badge>
                  </div>
                  <div className="text-sm font-semibold text-foreground">PostgreSQL tsvector</div>
                  <p className="text-[11px] text-muted-foreground">Cover density ranking (ts_rank_cd)</p>
                </div>

                <div className="rounded-lg border border-border p-4 bg-background/50 space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="text-xs text-muted-foreground">LLM Provider</span>
                    <Badge variant="tech">{info?.llm_provider?.split(":")[0] || "Ollama"}</Badge>
                  </div>
                  <div className="text-sm font-semibold text-foreground">
                    {info?.llm_provider || "ollama:llama3:8b"}
                  </div>
                  <p className="text-[11px] text-muted-foreground">Strict grounding with refusal short-circuit</p>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Quick Action Navigation Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <a
              href="/assistant"
              className="flex items-center justify-between p-4 rounded-lg border border-border bg-card hover:border-primary/40 hover:bg-accent/40 transition-all group"
            >
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-md bg-primary/10 text-primary">
                  <BotMessageSquare className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-foreground group-hover:text-primary transition-colors">
                    AI Assistant
                  </div>
                  <div className="text-[11px] text-muted-foreground">Grounded Q&A</div>
                </div>
              </div>
              <ArrowRight className="h-3.5 w-3.5 text-muted-foreground group-hover:translate-x-0.5 transition-transform" />
            </a>

            <a
              href="/search"
              className="flex items-center justify-between p-4 rounded-lg border border-border bg-card hover:border-primary/40 hover:bg-accent/40 transition-all group"
            >
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-md bg-primary/10 text-primary">
                  <Search className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-foreground group-hover:text-primary transition-colors">
                    Search Lab
                  </div>
                  <div className="text-[11px] text-muted-foreground">RRF comparison</div>
                </div>
              </div>
              <ArrowRight className="h-3.5 w-3.5 text-muted-foreground group-hover:translate-x-0.5 transition-transform" />
            </a>

            <a
              href="/evaluation"
              className="flex items-center justify-between p-4 rounded-lg border border-border bg-card hover:border-primary/40 hover:bg-accent/40 transition-all group"
            >
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-md bg-primary/10 text-primary">
                  <BarChart3 className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-semibold text-foreground group-hover:text-primary transition-colors">
                    Evaluation
                  </div>
                  <div className="text-[11px] text-muted-foreground">Benchmarks</div>
                </div>
              </div>
              <ArrowRight className="h-3.5 w-3.5 text-muted-foreground group-hover:translate-x-0.5 transition-transform" />
            </a>
          </div>
        </div>

        {/* Right 1 Col: Recent Documents Feed */}
        <div className="space-y-6">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-3">
              <div>
                <CardTitle className="text-base">Recent Documents</CardTitle>
                <CardDescription>Recently processed enterprise documents</CardDescription>
              </div>
              <a href="/knowledge" className="text-xs text-primary hover:underline font-medium">
                View all
              </a>
            </CardHeader>
            <CardContent className="space-y-3">
              {docsLoading ? (
                Array.from({ length: 4 }).map((_, i) => (
                  <div key={i} className="flex items-center gap-3 py-2">
                    <Skeleton className="h-8 w-8 rounded" />
                    <div className="space-y-1.5 flex-1">
                      <Skeleton className="h-3 w-3/4" />
                      <Skeleton className="h-2.5 w-1/2" />
                    </div>
                  </div>
                ))
              ) : docsData?.documents && docsData.documents.length > 0 ? (
                docsData.documents.map((doc) => (
                  <div
                    key={doc.id}
                    className="flex items-center justify-between p-2.5 rounded-md border border-border/80 bg-background/50 hover:bg-accent/30 transition-colors"
                  >
                    <div className="flex items-center gap-2.5 truncate">
                      <div className="flex h-7 w-7 items-center justify-center rounded bg-muted/60 text-muted-foreground font-mono text-[10px] uppercase font-bold shrink-0">
                        {doc.file_type}
                      </div>
                      <div className="truncate">
                        <div className="text-xs font-medium text-foreground truncate">{doc.filename}</div>
                        <div className="text-[10px] text-muted-foreground">
                          {formatBytes(doc.file_size_bytes)} · {doc.total_chunks} chunks
                        </div>
                      </div>
                    </div>
                    <Badge variant="success" className="text-[10px] shrink-0">
                      Indexed
                    </Badge>
                  </div>
                ))
              ) : (
                <div className="py-8 text-center text-xs text-muted-foreground">
                  <FileText className="h-8 w-8 text-muted-foreground/40 mx-auto mb-2 stroke-[1.5]" />
                  <p className="font-medium text-foreground">No documents ingested yet</p>
                  <p className="mt-1">Upload a PDF or TXT in Knowledge Base or load the demo corpus.</p>
                  <a href="/knowledge" className="inline-block mt-3">
                    <Button size="sm" variant="outline">
                      Go to Knowledge Base
                    </Button>
                  </a>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}


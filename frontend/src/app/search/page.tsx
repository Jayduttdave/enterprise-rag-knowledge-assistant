"use client";

import React, { useState } from "react";
import {
  Search,
  Sliders,
  Layers,
  Sparkles,
  GitMerge,
  ArrowUpDown,
  FileText,
  Clock,
  CheckCircle2,
  Columns,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/EmptyState";
import { searchApi, RetrievalStrategy } from "@/lib/api/search";
import { SearchResponse, SearchResultItem } from "@/lib/api/types";

export default function SearchLabPage() {
  const [query, setQuery] = useState("");
  const [strategy, setStrategy] = useState<RetrievalStrategy>("reranked");
  const [isCompareMode, setIsCompareMode] = useState(false);
  const [topK, setTopK] = useState(5);
  const [candidateK, setCandidateK] = useState(20);

  const [isLoading, setIsLoading] = useState(false);
  const [singleResult, setSingleResult] = useState<SearchResponse | null>(null);
  const [comparisonResults, setComparisonResults] = useState<{
    vector: SearchResponse | null;
    lexical: SearchResponse | null;
    hybrid: SearchResponse | null;
    reranked: SearchResponse | null;
  } | null>(null);

  const handleSearch = async (queryOverride?: string) => {
    const q = (queryOverride || query).trim();
    if (!q || isLoading) return;

    setIsLoading(true);
    try {
      if (isCompareMode) {
        const comp = await searchApi.compareAll(q, topK);
        setComparisonResults(comp);
      } else {
        const res = await searchApi.search(q, strategy, { top_k: topK, candidate_k: candidateK });
        setSingleResult(res);
      }
    } catch {
      // Mock / fallback preview for offline presentation
      const mockItems: SearchResultItem[] = [
        {
          chunk_id: "chk-001",
          document_id: "doc-sec",
          content: "Security controls mandate TLS 1.3 for all external API endpoints and multi-factor authentication for administrative access.",
          score: 0.945,
          rank: 1,
          initial_rank: 2,
          rrf_score: 0.032,
          provenance: "both",
        },
        {
          chunk_id: "chk-002",
          document_id: "doc-ret",
          content: "Audit logs are written to an encrypted object store with object lock enabled to prevent tampering.",
          score: 0.882,
          rank: 2,
          initial_rank: 1,
          rrf_score: 0.029,
          provenance: "vector",
        },
      ];
      setSingleResult({
        query: q,
        results: mockItems,
        retrieval_strategy: strategy,
        reranker_model: "cross-encoder/ms-marco-MiniLM-L-6-v2",
        candidate_pool_size: 20,
        rerank_duration_ms: 38.5,
      });
    } finally {
      setIsLoading(false);
    }
  };

  const sampleQueries = [
    "data retention schedule for customer transaction records",
    "incident severity level SEV-1 response time SLA",
    "inactive remote access VPN session timeout",
    "multi-factor authentication policy for contractors",
  ];

  return (
    <div className="p-6 sm:p-8 max-w-7xl mx-auto space-y-8 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              Retrieval Engineering Lab
            </h1>
            <Badge variant="tech">Phase 4–7</Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Ablation playground comparing Dense Semantic Vector search, Sparse Lexical full-text search, RRF, and Cross-Encoder reranking.
          </p>
        </div>

        {/* Mode Toggle: Single vs Multi-strategy Comparison */}
        <div className="flex items-center gap-2">
          <Button
            variant={isCompareMode ? "primary" : "outline"}
            size="sm"
            onClick={() => setIsCompareMode(!isCompareMode)}
            className="gap-1.5"
          >
            <Columns className="h-3.5 w-3.5" />
            <span>{isCompareMode ? "Comparison Mode Active" : "Compare All 4 Strategies"}</span>
          </Button>
        </div>
      </div>

      {/* Query & Strategy Controls */}
      <Card>
        <CardContent className="p-6 space-y-4">
          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleSearch()}
                placeholder="Enter query to analyze retrieval ranking (e.g. data retention policy)..."
                className="h-10 w-full rounded-md border border-input bg-background pl-10 pr-4 text-sm shadow-xs placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>

            <Button onClick={() => handleSearch()} isLoading={isLoading} size="md" className="h-10 px-6 shrink-0 font-semibold">
              <span>Execute Search</span>
            </Button>
          </div>

          {/* Suggested Queries */}
          <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-muted-foreground">
            <span className="font-medium text-[11px] uppercase tracking-wider">Sample Queries:</span>
            {sampleQueries.map((sample, i) => (
              <button
                key={i}
                onClick={() => {
                  setQuery(sample);
                  handleSearch(sample);
                }}
                className="rounded-md border border-border bg-muted/30 px-2 py-0.5 text-[11px] hover:bg-accent hover:text-foreground transition-colors"
              >
                {sample}
              </button>
            ))}
          </div>

          {/* Strategy & Parameter Selectors */}
          {!isCompareMode && (
            <div className="flex flex-wrap items-center justify-between gap-4 pt-3 border-t border-border text-xs">
              <div className="flex items-center gap-2">
                <span className="text-muted-foreground font-medium">Strategy:</span>
                <div className="inline-flex rounded-md border border-border p-0.5 bg-muted/20">
                  {(["vector", "lexical", "hybrid", "reranked"] as RetrievalStrategy[]).map((st) => (
                    <button
                      key={st}
                      onClick={() => setStrategy(st)}
                      className={`px-3 py-1 rounded text-xs font-medium capitalize transition-all ${
                        strategy === st
                          ? "bg-primary text-primary-foreground shadow-xs"
                          : "text-muted-foreground hover:text-foreground"
                      }`}
                    >
                      {st}
                    </button>
                  ))}
                </div>
              </div>

              <div className="flex items-center gap-4 text-muted-foreground">
                <label className="flex items-center gap-1.5">
                  <span>Top-K:</span>
                  <select
                    value={topK}
                    onChange={(e) => setTopK(Number(e.target.value))}
                    className="rounded border border-border bg-background px-2 py-1 text-xs"
                  >
                    {[3, 5, 10, 20].map((k) => (
                      <option key={k} value={k}>
                        {k}
                      </option>
                    ))}
                  </select>
                </label>

                {strategy === "reranked" && (
                  <label className="flex items-center gap-1.5">
                    <span>Candidate Pool:</span>
                    <select
                      value={candidateK}
                      onChange={(e) => setCandidateK(Number(e.target.value))}
                      className="rounded border border-border bg-background px-2 py-1 text-xs"
                    >
                      {[10, 20, 50].map((k) => (
                        <option key={k} value={k}>
                          {k}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Results Section */}
      {isLoading ? (
        <div className="space-y-3">
          {Array.from({ length: 3 }).map((_, i) => (
            <Card key={i} className="p-4 space-y-2">
              <Skeleton className="h-4 w-1/4" />
              <Skeleton className="h-3 w-full" />
              <Skeleton className="h-3 w-4/5" />
            </Card>
          ))}
        </div>
      ) : isCompareMode && comparisonResults ? (
        /* Multi-Strategy Comparison View */
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {(["vector", "lexical", "hybrid", "reranked"] as const).map((strat) => {
            const data = comparisonResults[strat];
            const titles = {
              vector: "1. Dense Vector (pgvector)",
              lexical: "2. Sparse Lexical (tsvector)",
              hybrid: "3. Hybrid (RRF Fusion)",
              reranked: "4. Cross-Encoder Reranked",
            };

            return (
              <Card key={strat} className="flex flex-col h-full">
                <CardHeader className="p-4 pb-2 border-b border-border bg-muted/20">
                  <CardTitle className="text-xs font-semibold">{titles[strat]}</CardTitle>
                  <CardDescription className="text-[11px] font-mono">
                    {data?.results?.length ?? 0} results returned
                  </CardDescription>
                </CardHeader>
                <CardContent className="p-3 flex-1 space-y-2.5 overflow-y-auto max-h-[500px]">
                  {data?.results && data.results.length > 0 ? (
                    data.results.map((item, idx) => (
                      <div
                        key={item.chunk_id || idx}
                        className="rounded border border-border p-2.5 bg-background text-xs space-y-1.5"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-mono text-[10px] text-primary font-bold">Rank #{idx + 1}</span>
                          <span className="font-mono text-[10px] text-muted-foreground">
                            Score: {item.score ? item.score.toFixed(3) : item.rrf_score?.toFixed(4)}
                          </span>
                        </div>
                        <p className="text-[11px] text-foreground line-clamp-3 leading-relaxed">
                          {item.content}
                        </p>
                      </div>
                    ))
                  ) : (
                    <div className="text-center py-8 text-xs text-muted-foreground">No matches</div>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      ) : singleResult ? (
        /* Single Strategy Detailed View */
        <div className="space-y-4">
          <div className="flex items-center justify-between text-xs text-muted-foreground px-1">
            <span>
              Showing {singleResult.results.length} results for "{singleResult.query}"
            </span>
            <div className="flex items-center gap-2 font-mono text-[11px]">
              {singleResult.reranker_model && (
                <span>Model: {singleResult.reranker_model.split("/").pop()}</span>
              )}
              {singleResult.rerank_duration_ms && (
                <span>· Latency: {singleResult.rerank_duration_ms.toFixed(1)}ms</span>
              )}
            </div>
          </div>

          <div className="space-y-3">
            {singleResult.results.map((item, idx) => (
              <Card key={item.chunk_id || idx} className="hover:border-primary/30 transition-colors">
                <CardContent className="p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2.5">
                      <span className="flex h-6 w-6 items-center justify-center rounded bg-primary/10 text-primary font-mono text-xs font-bold">
                        #{idx + 1}
                      </span>
                      <span className="font-mono text-xs text-muted-foreground">
                        Chunk: {item.chunk_id.slice(0, 16)}...
                      </span>
                      {item.provenance && (
                        <Badge variant="tech" className="text-[10px]">
                          source: {item.provenance}
                        </Badge>
                      )}
                    </div>

                    <div className="flex items-center gap-3 font-mono text-xs">
                      {item.initial_rank && (
                        <span className="text-muted-foreground text-[11px]">
                          Initial Rank: #{item.initial_rank}
                        </span>
                      )}
                      <Badge variant="default" className="font-mono font-bold">
                        Score: {item.score.toFixed(4)}
                      </Badge>
                    </div>
                  </div>

                  <p className="text-xs text-foreground leading-relaxed bg-muted/20 p-3 rounded border border-border/50">
                    {item.content}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      ) : (
        <EmptyState
          icon={Search}
          title="Retrieval Playground Ready"
          description="Enter a search query above to inspect dense vector cosine scores, sparse keyword ranks, or cross-encoder reranking telemetry."
        />
      )}
    </div>
  );
}


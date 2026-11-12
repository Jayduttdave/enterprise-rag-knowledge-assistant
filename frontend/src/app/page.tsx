"use client";

import React, { useState } from "react";
import {
  ArrowRight,
  BotMessageSquare,
  Search,
  ShieldCheck,
  BarChart3,
  FileText,
  Database,
  Cpu,
  CheckCircle2,
  Sparkles,
  GitMerge,
  Layers,
  ChevronRight,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/Card";

export default function HomePage() {
  const [activeStage, setActiveStage] = useState<number | null>(null);

  const architectureStages = [
    {
      id: 1,
      title: "1. Document Ingestion",
      technology: "PyMuPDF / python-docx",
      description: "Extracts structured text from PDF, DOCX, and TXT with SHA256 deduplication and page tracking.",
    },
    {
      id: 2,
      title: "2. Intelligent Chunking",
      technology: "Token-Aware Chunker",
      description: "Splits documents into overlapping 512-token semantic passages preserving structural headings.",
    },
    {
      id: 3,
      title: "3. Dense + Sparse Retrieval",
      technology: "pgvector HNSW + PostgreSQL tsvector",
      description: "Generates 384d sentence embeddings while simultaneously indexing text in GIN sparse inverted index.",
    },
    {
      id: 4,
      title: "4. Reciprocal Rank Fusion",
      technology: "RRF Algorithm (k=60)",
      description: "Blends rank positions from dense semantic and sparse lexical lists without raw score bias.",
    },
    {
      id: 5,
      title: "5. Cross-Encoder Reranking",
      technology: "ms-marco-MiniLM-L-6-v2",
      description: "Applies full cross-attention over top candidate pairs to score true contextual relevance.",
    },
    {
      id: 6,
      title: "6. Grounded Generation",
      technology: "Ollama / Azure OpenAI Provider",
      description: "Generates strict evidence-based answers with citation anchors or explicit refusal if data is absent.",
    },
    {
      id: 7,
      title: "7. Citation & Evidence Verification",
      technology: "Independent NLI & Claim Parser",
      description: "Deconstructs answer into atomic claims, validates citations, detects contradictions, and computes coverage.",
    },
  ];

  return (
    <div className="flex flex-col min-h-screen">
      {/* Hero Section */}
      <section className="relative overflow-hidden border-b border-border bg-gradient-to-b from-card/50 via-background to-background py-16 sm:py-24 px-4 sm:px-6">
        <div className="max-w-4xl mx-auto text-center space-y-6">
          <div className="inline-flex items-center gap-2 rounded-full border border-primary/20 bg-primary/10 px-3.5 py-1 text-xs font-medium text-primary">
            <Sparkles className="h-3.5 w-3.5" />
            <span>Enterprise Knowledge Intelligence · Production Portfolio</span>
          </div>

          <h1 className="text-4xl sm:text-6xl font-bold tracking-tight text-foreground text-balance">
            Knowledge, grounded in evidence.
          </h1>

          <p className="text-base sm:text-lg text-muted-foreground max-w-2xl mx-auto leading-relaxed text-balance">
            A production-grade Enterprise RAG system combining dense vector search, sparse lexical retrieval,
            cross-encoder precision reranking, and claim-level evidence verification.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <a href="/assistant?demo=true">
              <Button size="lg" className="gap-2 shadow-sm font-semibold">
                <span>Explore Live Demo</span>
                <ArrowRight className="h-4 w-4" />
              </Button>
            </a>
            <a href="/overview">
              <Button variant="outline" size="lg" className="gap-2">
                <span>Open Overview Dashboard</span>
              </Button>
            </a>
            <a href="/search">
              <Button variant="subtle" size="lg" className="gap-2">
                <span>Search Lab</span>
              </Button>
            </a>
          </div>

          {/* Quick Metrics Bar */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-8 max-w-3xl mx-auto text-left">
            <div className="rounded-lg border border-border bg-card/60 p-3.5">
              <div className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider">Retrieval</div>
              <div className="text-base font-semibold text-foreground mt-0.5">Hybrid + RRF</div>
              <div className="text-[11px] text-muted-foreground mt-0.5">Dense + Sparse fusion</div>
            </div>
            <div className="rounded-lg border border-border bg-card/60 p-3.5">
              <div className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider">Reranker</div>
              <div className="text-base font-semibold text-foreground mt-0.5">Cross-Encoder</div>
              <div className="text-[11px] text-muted-foreground mt-0.5">Full self-attention</div>
            </div>
            <div className="rounded-lg border border-border bg-card/60 p-3.5">
              <div className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider">Groundedness</div>
              <div className="text-base font-semibold text-foreground mt-0.5">Zero Hallucination</div>
              <div className="text-[11px] text-muted-foreground mt-0.5">Refusal short-circuiting</div>
            </div>
            <div className="rounded-lg border border-border bg-card/60 p-3.5">
              <div className="text-[11px] font-medium text-muted-foreground uppercase tracking-wider">Verification</div>
              <div className="text-base font-semibold text-foreground mt-0.5">Claim-Level</div>
              <div className="text-[11px] text-muted-foreground mt-0.5">Entailment + Contradiction</div>
            </div>
          </div>
        </div>
      </section>

      {/* Interactive Architecture Flow */}
      <section className="py-16 px-4 sm:px-6 max-w-5xl mx-auto w-full">
        <div className="space-y-4 text-center mb-10">
          <Badge variant="tech" className="uppercase tracking-widest text-[10px]">
            Technical Pipeline
          </Badge>
          <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
            How The RAG Architecture Works
          </h2>
          <p className="text-sm text-muted-foreground max-w-xl mx-auto">
            Click any stage in the processing pipeline to inspect the underlying engineering decisions and technologies.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-7 gap-2 relative">
          {architectureStages.map((stage, idx) => {
            const isSelected = activeStage === stage.id;
            return (
              <div
                key={stage.id}
                onClick={() => setActiveStage(isSelected ? null : stage.id)}
                className={`cursor-pointer rounded-lg border p-3.5 transition-all text-left flex flex-col justify-between ${
                  isSelected
                    ? "border-primary bg-primary/10 shadow-sm"
                    : "border-border bg-card hover:border-accent hover:bg-accent/40"
                }`}
              >
                <div>
                  <div className="text-[10px] font-mono text-muted-foreground uppercase mb-1">Step {idx + 1}</div>
                  <div className="text-xs font-semibold text-foreground leading-tight mb-2">{stage.title.split(". ")[1]}</div>
                </div>
                <div className="text-[10px] font-mono text-primary truncate">{stage.technology}</div>
              </div>
            );
          })}
        </div>

        {/* Selected Stage Detail Panel */}
        {activeStage && (
          <div className="mt-4 p-5 rounded-lg border border-primary/30 bg-primary/5 text-sm animate-fade-in">
            <div className="flex items-center justify-between mb-2">
              <span className="font-semibold text-foreground text-base">
                {architectureStages.find((s) => s.id === activeStage)?.title}
              </span>
              <Badge variant="default">
                {architectureStages.find((s) => s.id === activeStage)?.technology}
              </Badge>
            </div>
            <p className="text-muted-foreground text-xs leading-relaxed">
              {architectureStages.find((s) => s.id === activeStage)?.description}
            </p>
          </div>
        )}
      </section>

      {/* Feature Deep Dives */}
      <section className="py-12 px-4 sm:px-6 max-w-5xl mx-auto w-full border-t border-border">
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
          <Card className="hover:border-primary/40 transition-colors">
            <CardHeader>
              <div className="h-8 w-8 rounded-md bg-primary/10 text-primary flex items-center justify-center mb-2">
                <BotMessageSquare className="h-4 w-4" />
              </div>
              <CardTitle>AI Assistant</CardTitle>
              <CardDescription>
                Ask questions against enterprise knowledge. Get strictly grounded answers with interactive inline citations.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <a href="/assistant" className="text-xs font-medium text-primary inline-flex items-center gap-1 hover:underline">
                <span>Open Assistant</span>
                <ChevronRight className="h-3 w-3" />
              </a>
            </CardContent>
          </Card>

          <Card className="hover:border-primary/40 transition-colors">
            <CardHeader>
              <div className="h-8 w-8 rounded-md bg-primary/10 text-primary flex items-center justify-center mb-2">
                <Search className="h-4 w-4" />
              </div>
              <CardTitle>Search Lab</CardTitle>
              <CardDescription>
                Compare Dense Vector, Sparse Lexical, Hybrid RRF, and Cross-Encoder retrieval side by side in real time.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <a href="/search" className="text-xs font-medium text-primary inline-flex items-center gap-1 hover:underline">
                <span>Explore Search Lab</span>
                <ChevronRight className="h-3 w-3" />
              </a>
            </CardContent>
          </Card>

          <Card className="hover:border-primary/40 transition-colors">
            <CardHeader>
              <div className="h-8 w-8 rounded-md bg-primary/10 text-primary flex items-center justify-center mb-2">
                <BarChart3 className="h-4 w-4" />
              </div>
              <CardTitle>Evaluation Engine</CardTitle>
              <CardDescription>
                Inspect versioned benchmark results: Recall@K, Hit Rate, MRR, NDCG@K, citation coverage, and latency ablation.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <a href="/evaluation" className="text-xs font-medium text-primary inline-flex items-center gap-1 hover:underline">
                <span>View Evaluation</span>
                <ChevronRight className="h-3 w-3" />
              </a>
            </CardContent>
          </Card>
        </div>
      </section>
    </div>
  );
}


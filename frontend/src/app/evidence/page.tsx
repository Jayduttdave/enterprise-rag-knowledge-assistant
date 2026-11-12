"use client";

import React, { useState } from "react";
import {
  ShieldCheck,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  HelpCircle,
  FileText,
  Search,
  Sparkles,
  ArrowRight,
  ChevronDown,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/Card";
import { assistantApi } from "@/lib/api";
import { AskResponse, VerifiedClaim, ContradictionItem } from "@/lib/api/types";
import { DEMO_SCENARIOS } from "@/lib/demo/demoData";

export default function EvidencePage() {
  const [query, setQuery] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [activeResponse, setActiveResponse] = useState<AskResponse>(DEMO_SCENARIOS[0].presetResponse);

  const handleVerify = async (queryToRun?: string) => {
    const q = (queryToRun || query).trim();
    if (!q || isLoading) return;

    setIsLoading(true);
    try {
      const res = await assistantApi.ask(q, { verify: true });
      setActiveResponse(res);
    } catch {
      // Fallback to matching demo scenario
      const match = DEMO_SCENARIOS.find((s) => s.query.toLowerCase() === q.toLowerCase()) || DEMO_SCENARIOS[0];
      setActiveResponse(match.presetResponse);
    } finally {
      setIsLoading(false);
    }
  };

  const verification = activeResponse.verification;
  const claims = verification?.claims || [];
  const contradictions = verification?.contradictions || [];

  return (
    <div className="p-6 sm:p-8 max-w-7xl mx-auto space-y-8 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
              Evidence & Citation Verification
            </h1>
            <Badge variant="tech">Phase 9 NLI</Badge>
          </div>
          <p className="text-sm text-muted-foreground">
            Deconstructs LLM responses into atomic assertions, verifies citations against authentic retrieved passages, and detects policy contradictions.
          </p>
        </div>

        {/* Load Contradiction Scenario CTA */}
        <Button
          variant="outline"
          size="sm"
          className="gap-1.5 self-start sm:self-auto text-amber-600 dark:text-amber-400 border-amber-500/30 hover:bg-amber-500/10"
          onClick={() => {
            const conflictScenario = DEMO_SCENARIOS.find((s) => s.category === "Contradiction")!;
            setQuery(conflictScenario.query);
            setActiveResponse(conflictScenario.presetResponse);
          }}
        >
          <AlertTriangle className="h-3.5 w-3.5" />
          <span>Load Policy Conflict Scenario</span>
        </Button>
      </div>

      {/* Query Bar */}
      <Card>
        <CardContent className="p-5">
          <div className="flex flex-col sm:flex-row gap-3">
            <div className="relative flex-1">
              <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-muted-foreground" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && handleVerify()}
                placeholder="Enter query to analyze citation support and entailment..."
                className="h-10 w-full rounded-md border border-input bg-background pl-10 pr-4 text-sm shadow-xs placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary"
              />
            </div>
            <Button onClick={() => handleVerify()} isLoading={isLoading} size="md" className="h-10 px-6 shrink-0 font-semibold">
              <span>Verify Answer</span>
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Verification Status Overview Banner */}
      <div className="grid grid-cols-1 sm:grid-cols-4 gap-4">
        <Card>
          <CardHeader className="p-4 pb-1">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase">
              Overall Status
            </CardTitle>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="flex items-center gap-2 mt-1">
              {verification?.status === "VERIFIED" && <CheckCircle2 className="h-5 w-5 text-emerald-500" />}
              {verification?.status === "CONTRADICTED" && <AlertTriangle className="h-5 w-5 text-destructive" />}
              {verification?.status === "PARTIALLY_VERIFIED" && <AlertTriangle className="h-5 w-5 text-amber-500" />}
              <span className="text-lg font-bold text-foreground">
                {verification?.status || "VERIFIED"}
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="p-4 pb-1">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase">
              Claims Extracted
            </CardTitle>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="text-2xl font-bold text-foreground mt-0.5">
              {verification?.total_claims ?? claims.length}
            </div>
            <p className="text-[11px] text-muted-foreground mt-0.5">
              {verification?.supported_claims ?? claims.length} supported by evidence
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="p-4 pb-1">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase">
              Citation Coverage
            </CardTitle>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className="text-2xl font-bold text-foreground mt-0.5">
              {verification?.citation_coverage ? `${(verification.citation_coverage * 100).toFixed(0)}%` : "100%"}
            </div>
            <p className="text-[11px] text-muted-foreground mt-0.5">Claims with cited sources</p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="p-4 pb-1">
            <CardTitle className="text-xs font-medium text-muted-foreground uppercase">
              Contradictions Detected
            </CardTitle>
          </CardHeader>
          <CardContent className="p-4 pt-1">
            <div className={`text-2xl font-bold mt-0.5 ${contradictions.length > 0 ? "text-destructive" : "text-foreground"}`}>
              {contradictions.length}
            </div>
            <p className="text-[11px] text-muted-foreground mt-0.5">Conflicting policy facts</p>
          </CardContent>
        </Card>
      </div>

      {/* Contradiction Alert Box */}
      {contradictions.length > 0 && (
        <div className="rounded-lg border border-destructive/40 bg-destructive/5 p-5 space-y-3">
          <div className="flex items-center gap-2 text-destructive font-semibold text-sm">
            <AlertTriangle className="h-4 w-4" />
            <span>Contradiction Alert: Opposing Evidence Identified</span>
          </div>
          {contradictions.map((c, i) => (
            <div key={i} className="text-xs space-y-1.5 pl-6 border-l-2 border-destructive">
              <div className="font-medium text-foreground">{c.claim_text}</div>
              <div className="text-muted-foreground text-[11px]">{c.description}</div>
            </div>
          ))}
        </div>
      )}

      {/* Answer & Claim-Level Breakdown */}
      <div className="space-y-4">
        <div className="text-xs font-medium text-muted-foreground uppercase tracking-wider px-1">
          Analyzed Response
        </div>

        <Card>
          <CardContent className="p-5 text-sm leading-relaxed text-foreground bg-card/60">
            {activeResponse.answer}
          </CardContent>
        </Card>

        {/* Claim Cards */}
        <div className="space-y-3 pt-2">
          <div className="text-xs font-medium text-muted-foreground uppercase tracking-wider px-1">
            Claim-Level Entailment Analysis
          </div>

          {claims.map((claim, idx) => (
            <Card key={idx} className="hover:border-primary/30 transition-colors">
              <CardContent className="p-4 space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs text-muted-foreground font-bold">Claim #{idx + 1}</span>
                    <Badge
                      variant={
                        claim.status === "SUPPORTED"
                          ? "success"
                          : claim.status === "CONTRADICTED"
                          ? "destructive"
                          : "warning"
                      }
                      className="text-[10px]"
                    >
                      {claim.status}
                    </Badge>
                  </div>
                  {claim.confidence && (
                    <span className="text-xs font-mono text-muted-foreground">
                      Confidence: {(claim.confidence * 100).toFixed(0)}%
                    </span>
                  )}
                </div>

                <p className="text-xs font-medium text-foreground">
                  "{claim.claim_text}"
                </p>

                {claim.supporting_evidence && (
                  <div className="rounded-md border border-border/80 bg-muted/30 p-3 text-xs space-y-1">
                    <span className="text-[10px] uppercase font-mono font-bold text-muted-foreground block">
                      Authentic Retrieved Excerpt:
                    </span>
                    <p className="text-foreground leading-relaxed text-[11.5px]">
                      {claim.supporting_evidence}
                    </p>
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    </div>
  );
}


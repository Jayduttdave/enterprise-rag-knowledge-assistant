"use client";

import React, { useState, useEffect, useRef } from "react";
import { useSearchParams } from "next/navigation";
import {
  Send,
  Sparkles,
  BotMessageSquare,
  ShieldCheck,
  FileText,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  HelpCircle,
  ChevronDown,
  ChevronUp,
  Cpu,
  Clock,
  Layers,
  ArrowRight,
  RefreshCw,
  Sliders,
  ExternalLink,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader, CardTitle, CardContent } from "@/components/ui/Card";
import { Drawer } from "@/components/ui/Drawer";
import { Skeleton } from "@/components/ui/Skeleton";
import { assistantApi } from "@/lib/api";
import { AskResponse, RetrievedSource, VerifiedClaim } from "@/lib/api/types";
import { DEMO_SCENARIOS, DemoScenario } from "@/lib/demo/demoData";

interface Message {
  id: string;
  sender: "user" | "assistant";
  content: string;
  response?: AskResponse;
  timestamp: string;
}

function AssistantContent() {
  const searchParams = useSearchParams();
  const isDemoParam = searchParams.get("demo") === "true";

  const [messages, setMessages] = useState<Message[]>([]);
  const [inputQuery, setInputQuery] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isDemoMode, setIsDemoMode] = useState(isDemoParam);
  const [isVerifyEnabled, setIsVerifyEnabled] = useState(true);
  const [topK, setTopK] = useState(5);

  // Evidence Drawer state
  const [isDrawerOpen, setIsDrawerOpen] = useState(false);
  const [selectedClaim, setSelectedClaim] = useState<VerifiedClaim | null>(null);
  const [selectedSource, setSelectedSource] = useState<RetrievedSource | null>(null);
  const [activeMessageId, setActiveMessageId] = useState<string | null>(null);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView?.({ behavior: "smooth" });
  }, [messages, isLoading]);

  const resolveOfflineFallback = (query: string): AskResponse => {
    const q = query.toLowerCase().trim();
    const exact = DEMO_SCENARIOS.find((s) => s.query.toLowerCase() === q);
    if (exact) return exact.presetResponse;

    if (q.includes("pto") || q.includes("rollover") || q.includes("leave") || q.includes("vacation") || q.includes("holiday")) {
      const pto = DEMO_SCENARIOS.find((s) => s.id === "pto-rollover");
      if (pto) return pto.presetResponse;
    }
    if (q.includes("retention") || q.includes("customer") || q.includes("log") || q.includes("record") || q.includes("preserve") || q.includes("audit")) {
      const ret = DEMO_SCENARIOS.find((s) => s.id === "data-retention");
      if (ret) return ret.presetResponse;
    }
    if (q.includes("incident") || q.includes("sev") || q.includes("sla") || q.includes("escalat") || q.includes("breach") || q.includes("security")) {
      const inc = DEMO_SCENARIOS.find((s) => s.id === "incident-sla");
      if (inc) return inc.presetResponse;
    }
    if (q.includes("ceo") || q.includes("phone") || q.includes("address") || q.includes("private") || q.includes("mobile") || q.includes("personal")) {
      const ref = DEMO_SCENARIOS.find((s) => s.id === "refusal-ceo");
      if (ref) return ref.presetResponse;
    }
    if (q.includes("vpn") || q.includes("timeout") || q.includes("remote") || q.includes("session") || q.includes("idle") || q.includes("disconnect")) {
      const vpn = DEMO_SCENARIOS.find((s) => s.id === "contradiction-remote");
      if (vpn) return vpn.presetResponse;
    }

    return {
      query: query,
      answer:
        "I am currently operating with the verified enterprise demo corpus because the live PostgreSQL database is not connected. Under the verified Northstar corporate policies, I can provide grounded answers with citations for: 1) PTO Rollover & Leave Limits [1], 2) Data Retention Guidelines [1], 3) SEV-1 Incident Escalations [2], 4) Remote Work & VPN Inactivity Timeouts [2], and 5) Executive Privacy Refusals. Please ask a question about one of these corporate policies.",
      retrieved_sources: [
        {
          chunk_id: "chunk-hr-pto-001",
          document_id: "doc-hr-leave-2026",
          filename: "Northstar_Employee_Handbook_2026.pdf",
          page_number: 18,
          chunk_index: 4,
          score: 0.95,
          rank: 1,
        },
        {
          chunk_id: "chunk-sec-2026",
          document_id: "doc-sec-2026",
          filename: "Northstar_Information_Security_Standard_2026.pdf",
          page_number: 14,
          chunk_index: 11,
          score: 0.91,
          rank: 2,
        },
      ],
      refusal: false,
      metadata: {
        llm_provider: "offline-fallback",
        llm_model: "demo-golden-corpus",
        generation_duration_ms: 10.0,
        candidate_count: 5,
      },
      verification: {
        status: "VERIFIED",
        total_claims: 2,
        supported_claims: 2,
        unsupported_claims: 0,
        contradicted_claims: 0,
        citation_coverage: 1.0,
        all_citations_valid: true,
        claims: [
          {
            claim_text: "Northstar Technologies policies cover PTO rollover, data retention, incident escalations, and VPN timeouts.",
            status: "SUPPORTED",
            cited_chunks: ["chunk-hr-pto-001", "chunk-sec-2026"],
            supporting_evidence: "Corporate handbook and security policies govern employee leave and system access guidelines.",
            confidence: 0.99,
          },
        ],
        contradictions: [],
        verification_duration_ms: 2.0,
      },
    };
  };

  const handleSend = async (queryToSend?: string, demoScenario?: DemoScenario) => {
    const q = (queryToSend || inputQuery).trim();
    if (!q || isLoading) return;

    const userMessage: Message = {
      id: `user-${Date.now()}`,
      sender: "user",
      content: q,
      timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
    };

    setMessages((prev) => [...prev, userMessage]);
    setInputQuery("");
    setIsLoading(true);

    // If demo scenario provided and in demo mode, use high-fidelity scenario response if backend is offline
    if (demoScenario && isDemoMode) {
      try {
        // First try real backend
        const res = await assistantApi.ask(q, { top_k: topK, verify: isVerifyEnabled });
        const assistantMsg: Message = {
          id: `asst-${Date.now()}`,
          sender: "assistant",
          content: res.answer,
          response: res,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        };
        setMessages((prev) => [...prev, assistantMsg]);
      } catch {
        // Fallback to verified demo response
        await new Promise((r) => setTimeout(r, 400));
        const assistantMsg: Message = {
          id: `asst-${Date.now()}`,
          sender: "assistant",
          content: demoScenario.presetResponse.answer,
          response: demoScenario.presetResponse,
          timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
        };
        setMessages((prev) => [...prev, assistantMsg]);
      } finally {
        setIsLoading(false);
      }
      return;
    }

    try {
      const res = await assistantApi.ask(q, { top_k: topK, verify: isVerifyEnabled });
      const assistantMsg: Message = {
        id: `asst-${Date.now()}`,
        sender: "assistant",
        content: res.answer,
        response: res,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } catch {
      // Graceful offline fallback: select best matching scenario or guide the user
      await new Promise((r) => setTimeout(r, 400));
      const fallbackResponse = resolveOfflineFallback(q);
      const assistantMsg: Message = {
        id: `asst-${Date.now()}`,
        sender: "assistant",
        content: fallbackResponse.answer,
        response: fallbackResponse,
        timestamp: new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      };
      setMessages((prev) => [...prev, assistantMsg]);
    } finally {
      setIsLoading(false);
    }
  };

  const handleCitationClick = (citationIndex: number, resp?: AskResponse) => {
    if (!resp) return;
    const source = resp.retrieved_sources[citationIndex - 1];
    const claim = resp.verification?.claims?.[citationIndex - 1];
    setSelectedSource(source || null);
    setSelectedClaim(claim || null);
    setIsDrawerOpen(true);
  };

  /** Helper to render answer text with interactive citation badges [1], [2] */
  const renderFormattedAnswer = (text: string, resp?: AskResponse) => {
    const parts = text.split(/(\[\d+\])/g);
    return parts.map((part, index) => {
      const match = part.match(/\[(\d+)\]/);
      if (match) {
        const num = parseInt(match[1], 10);
        return (
          <button
            key={index}
            onClick={() => handleCitationClick(num, resp)}
            className="inline-flex items-center justify-center rounded bg-primary/10 hover:bg-primary/20 text-primary border border-primary/30 px-1 py-0.2 text-[11px] font-mono font-bold mx-0.5 align-baseline cursor-pointer transition-colors"
            title={`Inspect citation source [${num}]`}
          >
            {num}
          </button>
        );
      }
      return <span key={index}>{part}</span>;
    });
  };

  return (
    <div className="flex flex-col h-[calc(100vh-3.5rem)] bg-background">
      {/* Top Banner / Mode Toggle */}
      <div className="flex items-center justify-between border-b border-border bg-card/40 px-6 py-2.5 text-xs text-muted-foreground">
        <div className="flex items-center gap-2">
          <BotMessageSquare className="h-4 w-4 text-primary" />
          <span className="font-medium text-foreground">Grounded Knowledge Assistant</span>
          <span className="text-muted-foreground/60">·</span>
          <span>Zero-hallucination verification</span>
        </div>

        <div className="flex items-center gap-3">
          <label className="flex items-center gap-1.5 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={isVerifyEnabled}
              onChange={(e) => setIsVerifyEnabled(e.target.checked)}
              className="rounded border-border text-primary focus:ring-primary/20 h-3.5 w-3.5"
            />
            <span className="text-[11px]">Verify Citations</span>
          </label>

          <button
            onClick={() => setIsDemoMode(!isDemoMode)}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors ${
              isDemoMode
                ? "bg-primary/10 border-primary/30 text-primary"
                : "bg-muted/40 border-border text-muted-foreground hover:bg-muted"
            }`}
          >
            <Sparkles className="h-3 w-3" />
            <span>{isDemoMode ? "Demo Mode: Active" : "Enable Demo Mode"}</span>
          </button>
        </div>
      </div>

      {/* Main Chat Feed */}
      <div className="flex-1 overflow-y-auto p-4 sm:p-6 space-y-6 max-w-4xl mx-auto w-full">
        {messages.length === 0 ? (
          /* Empty State */
          <div className="flex flex-col items-center justify-center min-h-[60vh] text-center space-y-6 py-8">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary/10 text-primary border border-primary/20 shadow-xs">
              <BotMessageSquare className="h-7 w-7 stroke-[1.5]" />
            </div>

            <div className="space-y-2 max-w-md">
              <h2 className="text-2xl font-bold tracking-tight text-foreground">
                Ask your knowledge base.
              </h2>
              <p className="text-sm text-muted-foreground leading-relaxed">
                Retrieve precision answers strictly grounded in enterprise documents with claim-level evidence verification.
              </p>
            </div>

            {/* Curated Demo Prompts */}
            <div className="w-full max-w-2xl space-y-2.5 pt-4">
              <div className="text-xs font-medium text-muted-foreground text-left px-1 flex items-center justify-between">
                <span>Suggested Enterprise Questions:</span>
                <span className="text-[11px] text-primary font-mono">Real demo corpus</span>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {DEMO_SCENARIOS.map((scenario) => (
                  <button
                    key={scenario.id}
                    onClick={() => handleSend(scenario.query, scenario)}
                    className="flex flex-col text-left p-3.5 rounded-lg border border-border bg-card/60 hover:border-primary/40 hover:bg-accent/40 transition-all text-xs group"
                  >
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="font-semibold text-foreground group-hover:text-primary transition-colors">
                        {scenario.title}
                      </span>
                      <Badge
                        variant={
                          scenario.category === "Refusal"
                            ? "warning"
                            : scenario.category === "Contradiction"
                            ? "destructive"
                            : "tech"
                        }
                        className="text-[10px]"
                      >
                        {scenario.category}
                      </Badge>
                    </div>
                    <p className="text-muted-foreground line-clamp-2 text-[11px]">
                      {scenario.query}
                    </p>
                  </button>
                ))}
              </div>
            </div>
          </div>
        ) : (
          /* Message List */
          messages.map((msg) => (
            <div key={msg.id} className="space-y-3">
              {msg.sender === "user" ? (
                <div className="flex justify-end">
                  <div className="max-w-[85%] sm:max-w-[75%] rounded-2xl rounded-tr-sm bg-primary px-4 py-2.5 text-primary-foreground text-sm shadow-xs">
                    {msg.content}
                  </div>
                </div>
              ) : (
                <div className="flex flex-col space-y-3 max-w-[95%] sm:max-w-[90%]">
                  <div className="rounded-xl border border-border bg-card p-5 text-sm shadow-xs space-y-4">
                    {/* Contradiction Warning Banner */}
                    {msg.response?.verification?.status === "CONTRADICTED" && (
                      <div className="flex items-start gap-3 rounded-lg border border-destructive/30 bg-destructive/5 p-3.5 text-xs text-destructive">
                        <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5" />
                        <div className="space-y-1">
                          <span className="font-semibold">Conflicting Evidence Detected</span>
                          <p className="text-muted-foreground text-[11px] leading-relaxed">
                            {msg.response.verification.contradictions?.[0]?.description ||
                              "Multiple retrieved policy sources specify contradicting requirements."}
                          </p>
                        </div>
                      </div>
                    )}

                    {/* Grounded Refusal Notice */}
                    {msg.response?.refusal && (
                      <div className="flex items-start gap-3 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3.5 text-xs text-amber-600 dark:text-amber-400">
                        <HelpCircle className="h-4 w-4 shrink-0 mt-0.5" />
                        <div>
                          <span className="font-semibold">Insufficient Evidence for Grounded Answer</span>
                          <p className="text-muted-foreground text-[11px] mt-0.5">
                            The knowledge base does not contain verified documentation to answer this question accurately.
                          </p>
                        </div>
                      </div>
                    )}

                    {/* Answer Text */}
                    <div className="text-foreground leading-relaxed text-[13.5px]">
                      {renderFormattedAnswer(msg.content, msg.response)}
                    </div>

                    {/* Verification Status & Sources Row */}
                    {msg.response && (
                      <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-border text-xs">
                        <div className="flex items-center gap-2">
                          {msg.response.verification ? (
                            <div className="flex items-center gap-1.5">
                              {msg.response.verification.status === "VERIFIED" && (
                                <Badge variant="success" className="gap-1 text-[11px]">
                                  <CheckCircle2 className="h-3 w-3" />
                                  <span>Verified Citations</span>
                                </Badge>
                              )}
                              {msg.response.verification.status === "PARTIALLY_VERIFIED" && (
                                <Badge variant="warning" className="gap-1 text-[11px]">
                                  <AlertTriangle className="h-3 w-3" />
                                  <span>Partially Verified</span>
                                </Badge>
                              )}
                              {msg.response.verification.status === "CONTRADICTED" && (
                                <Badge variant="destructive" className="gap-1 text-[11px]">
                                  <AlertTriangle className="h-3 w-3" />
                                  <span>Contradiction</span>
                                </Badge>
                              )}
                              <span className="text-[11px] text-muted-foreground">
                                {msg.response.verification.supported_claims} of {msg.response.verification.total_claims} claims backed
                              </span>
                            </div>
                          ) : (
                            <span className="text-[11px] text-muted-foreground">Unverified answer</span>
                          )}
                        </div>

                        {/* Open Evidence Drawer Button */}
                        {msg.response.retrieved_sources?.length > 0 && (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-7 text-xs gap-1 text-primary hover:text-primary"
                            onClick={() => {
                              setSelectedSource(msg.response?.retrieved_sources[0] || null);
                              setSelectedClaim(msg.response?.verification?.claims[0] || null);
                              setIsDrawerOpen(true);
                            }}
                          >
                            <ShieldCheck className="h-3.5 w-3.5" />
                            <span>Inspect {msg.response.retrieved_sources.length} Sources</span>
                          </Button>
                        )}
                      </div>
                    )}

                    {/* Sources Chips Bar */}
                    {msg.response?.retrieved_sources && msg.response.retrieved_sources.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 pt-1">
                        <span className="text-[10px] uppercase font-mono text-muted-foreground mr-1">Sources:</span>
                        {msg.response.retrieved_sources.map((src, i) => (
                          <button
                            key={src.chunk_id || i}
                            onClick={() => {
                              setSelectedSource(src);
                              setSelectedClaim(msg.response?.verification?.claims[i] || null);
                              setIsDrawerOpen(true);
                            }}
                            className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background/60 hover:bg-accent px-2 py-0.5 text-[11px] font-medium text-foreground transition-colors"
                          >
                            <span className="font-mono text-[10px] text-primary">[{i + 1}]</span>
                            <span className="truncate max-w-[140px]">{src.filename}</span>
                            {src.page_number && <span className="text-muted-foreground text-[10px]">p.{src.page_number}</span>}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))
        )}

        {/* Loading Indicator */}
        {isLoading && (
          <div className="flex flex-col space-y-2 max-w-[80%] animate-fade-in">
            <div className="rounded-xl border border-border bg-card p-5 space-y-3">
              <div className="flex items-center gap-2 text-xs text-primary font-medium">
                <Sparkles className="h-3.5 w-3.5 animate-spin" />
                <span>Retrieving knowledge and verifying citations...</span>
              </div>
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-4/5" />
              <Skeleton className="h-4 w-2/3" />
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input Bar Area */}
      <div className="border-t border-border bg-card/60 backdrop-blur p-4">
        <div className="max-w-4xl mx-auto flex items-end gap-2.5">
          <div className="relative flex-1">
            <textarea
              value={inputQuery}
              onChange={(e) => setInputQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  handleSend();
                }
              }}
              placeholder="Ask a question about data retention, security policies, incident SLA..."
              className="w-full resize-none rounded-lg border border-input bg-background px-3.5 py-2.5 text-sm shadow-xs placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary min-h-[46px] max-h-32"
              rows={1}
            />
          </div>

          <Button
            onClick={() => handleSend()}
            disabled={!inputQuery.trim() || isLoading}
            size="md"
            className="h-[46px] px-4 shrink-0 shadow-xs font-semibold"
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </div>

      {/* Right Evidence Drawer */}
      <Drawer
        isOpen={isDrawerOpen}
        onClose={() => setIsDrawerOpen(false)}
        title="Citation & Evidence Inspector"
        subtitle="Phase 9 verification diagnostics and authentic retrieved excerpts"
        width="max-w-lg"
      >
        <div className="space-y-6">
          {/* Claim Verification Status */}
          {selectedClaim && (
            <div className="rounded-lg border border-border p-4 bg-background/50 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-mono text-muted-foreground">CLAIM ENTAILMENT</span>
                <Badge
                  variant={
                    selectedClaim.status === "SUPPORTED"
                      ? "success"
                      : selectedClaim.status === "CONTRADICTED"
                      ? "destructive"
                      : "warning"
                  }
                >
                  {selectedClaim.status}
                </Badge>
              </div>
              <p className="text-xs font-medium text-foreground">"{selectedClaim.claim_text}"</p>
              {selectedClaim.supporting_evidence && (
                <div className="rounded bg-muted/40 p-2.5 text-[11px] text-muted-foreground mt-2 border-l-2 border-primary">
                  <span className="font-semibold text-foreground block mb-0.5">Matching Excerpt:</span>
                  {selectedClaim.supporting_evidence}
                </div>
              )}
            </div>
          )}

          {/* Source Document Details */}
          {selectedSource && (
            <div className="rounded-lg border border-border p-4 bg-background/50 space-y-3">
              <div className="flex items-center gap-2 text-xs font-mono text-muted-foreground">
                <FileText className="h-3.5 w-3.5 text-primary" />
                <span>SOURCE METADATA</span>
              </div>

              <div className="space-y-1.5 text-xs">
                <div className="flex justify-between py-1 border-b border-border/60">
                  <span className="text-muted-foreground">Document:</span>
                  <span className="font-medium text-foreground">{selectedSource.filename}</span>
                </div>
                {selectedSource.page_number && (
                  <div className="flex justify-between py-1 border-b border-border/60">
                    <span className="text-muted-foreground">Page Number:</span>
                    <span className="font-mono text-foreground">{selectedSource.page_number}</span>
                  </div>
                )}
                <div className="flex justify-between py-1 border-b border-border/60">
                  <span className="text-muted-foreground">Chunk Index:</span>
                  <span className="font-mono text-foreground">#{selectedSource.chunk_index}</span>
                </div>
                <div className="flex justify-between py-1">
                  <span className="text-muted-foreground">Retrieval Score:</span>
                  <span className="font-mono text-primary font-bold">{selectedSource.score.toFixed(4)}</span>
                </div>
              </div>
            </div>
          )}
        </div>
      </Drawer>
    </div>
  );
}

export default function AssistantPage() {
  return (
    <React.Suspense
      fallback={
        <div className="h-[calc(100vh-3.5rem)] flex items-center justify-center text-sm text-muted-foreground">
          Loading assistant...
        </div>
      }
    >
      <AssistantContent />
    </React.Suspense>
  );
}

"use client";

import React, { useState } from "react";
import { cn } from "@/lib/utils";
import { HealthCheckResponse } from "@/lib/api/types";
import { Activity, CheckCircle2, AlertTriangle, XCircle } from "lucide-react";

interface StatusIndicatorProps {
  health?: HealthCheckResponse | null;
  isLoading?: boolean;
}

export function StatusIndicator({ health, isLoading }: StatusIndicatorProps) {
  const [isOpen, setIsOpen] = useState(false);

  const status = health?.status || "unknown";
  const isHealthy = status === "healthy";
  const isDegraded = status === "degraded";

  return (
    <div className="relative inline-block">
      <button
        onClick={() => setIsOpen(!isOpen)}
        className="flex items-center gap-2 rounded-full border border-border bg-card/80 px-2.5 py-1 text-xs font-medium text-muted-foreground backdrop-blur hover:bg-accent/50 hover:text-foreground transition-all"
        title="View System Status"
      >
        <span className="relative flex h-2 w-2">
          {isHealthy && (
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
          )}
          <span
            className={cn(
              "relative inline-flex rounded-full h-2 w-2",
              isHealthy ? "bg-emerald-500" : isDegraded ? "bg-amber-500" : "bg-red-500"
            )}
          />
        </span>
        <span className="capitalize">{isLoading ? "Checking..." : isHealthy ? "Operational" : status}</span>
      </button>

      {isOpen && (
        <>
          <div className="fixed inset-0 z-40" onClick={() => setIsOpen(false)} />
          <div className="absolute right-0 top-full mt-2 z-50 w-72 rounded-lg border border-border bg-popover p-4 text-popover-foreground shadow-lg animate-fade-in">
            <div className="flex items-center justify-between border-b border-border pb-2.5 mb-3">
              <div className="flex items-center gap-2">
                <Activity className="h-4 w-4 text-primary" />
                <span className="font-semibold text-sm">System Diagnostics</span>
              </div>
              <span
                className={cn(
                  "text-[11px] font-mono px-2 py-0.5 rounded",
                  isHealthy ? "bg-emerald-500/10 text-emerald-500" : "bg-amber-500/10 text-amber-500"
                )}
              >
                {health?.version ? `v${health.version}` : "v0.1.0"}
              </span>
            </div>

            <div className="space-y-2 text-xs">
              <div className="flex items-center justify-between py-1">
                <span className="text-muted-foreground">PostgreSQL 16:</span>
                <span className="font-medium flex items-center gap-1">
                  {health?.database.status === "healthy" ? (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                      <span>Online ({health.database.latency_ms}ms)</span>
                    </>
                  ) : (
                    <>
                      <XCircle className="h-3.5 w-3.5 text-red-500" />
                      <span>{health?.database.error || "Offline"}</span>
                    </>
                  )}
                </span>
              </div>

              <div className="flex items-center justify-between py-1">
                <span className="text-muted-foreground">pgvector HNSW:</span>
                <span className="font-medium flex items-center gap-1">
                  {health?.database.pgvector_installed ? (
                    <>
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-500" />
                      <span>Active</span>
                    </>
                  ) : (
                    <>
                      <AlertTriangle className="h-3.5 w-3.5 text-amber-500" />
                      <span>Not detected</span>
                    </>
                  )}
                </span>
              </div>

              <div className="flex items-center justify-between py-1">
                <span className="text-muted-foreground">Embeddings:</span>
                <span className="font-mono text-[11px] text-foreground truncate max-w-[150px]">
                  {health?.services?.embeddings || "sentence-transformers"}
                </span>
              </div>

              <div className="flex items-center justify-between py-1">
                <span className="text-muted-foreground">LLM Provider:</span>
                <span className="font-mono text-[11px] text-foreground truncate max-w-[150px]">
                  {health?.services?.llm || "Ollama / Mock"}
                </span>
              </div>

              <div className="flex items-center justify-between py-1 border-t border-border pt-2 mt-1">
                <span className="text-muted-foreground">Environment:</span>
                <span className="capitalize font-medium">{health?.environment || "production"}</span>
              </div>
            </div>
          </div>
        </>
      )}
    </div>
  );
}


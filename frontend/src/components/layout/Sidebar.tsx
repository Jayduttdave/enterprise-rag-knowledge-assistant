"use client";

import React, { useState } from "react";
import Link from "next/navigation";
import { usePathname } from "next/navigation";
import {
  LayoutDashboard,
  BotMessageSquare,
  FileText,
  Search,
  ShieldCheck,
  BarChart3,
  Settings,
  ChevronLeft,
  ChevronRight,
  Database,
  Sparkles,
  Layers,
  Activity,
} from "lucide-react";
import { cn } from "@/lib/utils";

const navigationItems = [
  {
    name: "Overview",
    href: "/overview",
    icon: LayoutDashboard,
    badge: null,
  },
  {
    name: "AI Assistant",
    href: "/assistant",
    icon: BotMessageSquare,
    badge: "Hero",
  },
  {
    name: "Knowledge Base",
    href: "/knowledge",
    icon: FileText,
    badge: null,
  },
  {
    name: "Search Lab",
    href: "/search",
    icon: Search,
    badge: "RRF",
  },
  {
    name: "Evidence & Citations",
    href: "/evidence",
    icon: ShieldCheck,
    badge: "Verify",
  },
  {
    name: "Evaluation",
    href: "/evaluation",
    icon: BarChart3,
    badge: "Metrics",
  },
  {
    name: "Observability",
    href: "/observability",
    icon: Activity,
    badge: "Live",
  },
  {
    name: "Settings",
    href: "/settings",
    icon: Settings,
    badge: null,
  },
];

interface SidebarProps {
  isCollapsed: boolean;
  onToggleCollapse: () => void;
}

export function Sidebar({ isCollapsed, onToggleCollapse }: SidebarProps) {
  const pathname = usePathname();

  return (
    <aside
      className={cn(
        "hidden md:flex flex-col border-r border-border bg-card/60 backdrop-blur transition-all duration-300 select-none z-30",
        isCollapsed ? "w-16" : "w-64"
      )}
    >
      {/* Brand Header */}
      <div className="flex h-14 items-center justify-between border-b border-border px-4">
        {!isCollapsed && (
          <a href="/overview" className="flex items-center gap-2.5 font-semibold text-sm tracking-tight text-foreground">
            <div className="flex h-7 w-7 items-center justify-center rounded-md bg-primary text-primary-foreground shadow-sm">
              <Layers className="h-4 w-4" />
            </div>
            <div className="flex flex-col">
              <span className="leading-tight">Enterprise RAG</span>
              <span className="text-[10px] text-muted-foreground font-mono">Knowledge Assistant</span>
            </div>
          </a>
        )}
        {isCollapsed && (
          <div className="flex h-7 w-7 mx-auto items-center justify-center rounded-md bg-primary text-primary-foreground shadow-sm">
            <Layers className="h-4 w-4" />
          </div>
        )}

        <button
          onClick={onToggleCollapse}
          className={cn(
            "rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground transition-colors",
            isCollapsed && "mx-auto mt-2"
          )}
          title={isCollapsed ? "Expand sidebar" : "Collapse sidebar"}
        >
          {isCollapsed ? <ChevronRight className="h-4 w-4" /> : <ChevronLeft className="h-4 w-4" />}
        </button>
      </div>

      {/* Navigation Links */}
      <nav className="flex-1 space-y-1 p-2.5 overflow-y-auto">
        {navigationItems.map((item) => {
          const Icon = item.icon;
          const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);

          return (
            <a
              key={item.href}
              href={item.href}
              className={cn(
                "flex items-center gap-3 rounded-md px-3 py-2 text-xs font-medium transition-all group relative",
                isActive
                  ? "bg-accent text-accent-foreground font-semibold shadow-xs"
                  : "text-muted-foreground hover:bg-accent/50 hover:text-foreground"
              )}
              title={isCollapsed ? item.name : undefined}
            >
              <Icon
                className={cn(
                  "h-4 w-4 shrink-0 transition-colors",
                  isActive ? "text-primary" : "text-muted-foreground group-hover:text-foreground"
                )}
              />
              {!isCollapsed && (
                <div className="flex flex-1 items-center justify-between truncate">
                  <span className="truncate">{item.name}</span>
                  {item.badge && (
                    <span className="rounded bg-primary/10 px-1.5 py-0.2 text-[10px] font-mono text-primary uppercase tracking-wider">
                      {item.badge}
                    </span>
                  )}
                </div>
              )}
            </a>
          );
        })}
      </nav>

      {/* Footer / Architecture Badge */}
      {!isCollapsed && (
        <div className="p-3 border-t border-border bg-muted/20">
          <div className="flex items-center gap-2 rounded-md border border-border/80 bg-background/50 p-2 text-xs">
            <Database className="h-3.5 w-3.5 text-primary shrink-0" />
            <div className="flex flex-col truncate">
              <span className="font-medium text-[11px] truncate">pgvector + HNSW</span>
              <span className="text-[10px] text-muted-foreground">ms-marco reranker</span>
            </div>
          </div>
        </div>
      )}
    </aside>
  );
}


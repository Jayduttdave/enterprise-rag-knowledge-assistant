"use client";

import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { healthApi } from "@/lib/api";
import { StatusIndicator } from "@/components/ui/StatusIndicator";
import { useTheme } from "@/components/theme/ThemeProvider";
import {
  Sun,
  Moon,
  Command,
  Menu,
  X,
  Layers,
  Sparkles,
  ExternalLink,
} from "lucide-react";
import { Button } from "@/components/ui/Button";

interface TopNavProps {
  onToggleMobileMenu?: () => void;
  isMobileMenuOpen?: boolean;
}

export function TopNav({ onToggleMobileMenu, isMobileMenuOpen }: TopNavProps) {
  const { toggleTheme, resolvedTheme } = useTheme();

  const { data: health, isLoading } = useQuery({
    queryKey: ["health"],
    queryFn: () => healthApi.getHealth().catch(() => null),
    refetchInterval: 30000,
  });

  return (
    <header className="sticky top-0 z-20 flex h-14 w-full items-center justify-between border-b border-border bg-card/60 backdrop-blur px-4 sm:px-6">
      {/* Left: Mobile Menu Toggle & Brand (Mobile only) */}
      <div className="flex items-center gap-3 md:hidden">
        <button
          onClick={onToggleMobileMenu}
          className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground"
          aria-label="Toggle menu"
        >
          {isMobileMenuOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
        <div className="flex items-center gap-2 font-semibold text-sm">
          <div className="flex h-6 w-6 items-center justify-center rounded bg-primary text-primary-foreground">
            <Layers className="h-3.5 w-3.5" />
          </div>
          <span>Enterprise RAG</span>
        </div>
      </div>

      {/* Center: Command Palette Trigger Button */}
      <div className="hidden sm:flex items-center flex-1 max-w-md mx-4">
        <button
          onClick={() => {
            const event = new KeyboardEvent("keydown", {
              key: "k",
              metaKey: true,
              ctrlKey: true,
            });
            window.dispatchEvent(event);
          }}
          className="flex h-9 w-full items-center justify-between rounded-md border border-input bg-background/50 px-3 text-xs text-muted-foreground shadow-xs hover:border-accent hover:bg-accent/40 transition-all"
        >
          <span className="flex items-center gap-2">
            <span>Search features, documents, actions...</span>
          </span>
          <kbd className="inline-flex items-center gap-1 rounded border border-border bg-muted/60 px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground">
            <Command className="h-3 w-3" />
            <span>K</span>
          </kbd>
        </button>
      </div>

      {/* Right: Demo Mode CTA, Status Indicator, Theme Toggle */}
      <div className="flex items-center gap-2.5 sm:gap-3">
        {/* Explore Demo Quick Pill */}
        <a
          href="/assistant?demo=true"
          className="hidden lg:inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-medium text-primary hover:bg-primary/20 transition-colors"
        >
          <Sparkles className="h-3 w-3" />
          <span>Demo Mode</span>
        </a>

        {/* Live System Status Indicator */}
        <StatusIndicator health={health} isLoading={isLoading} />

        {/* Theme Toggle Button */}
        <button
          onClick={toggleTheme}
          aria-label="Toggle theme"
          className="rounded-md p-2 text-muted-foreground hover:bg-accent hover:text-foreground transition-colors"
          title={`Switch to ${resolvedTheme === "dark" ? "light" : "dark"} mode`}
        >
          {resolvedTheme === "dark" ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4 text-foreground" />}
        </button>
      </div>
    </header>
  );
}


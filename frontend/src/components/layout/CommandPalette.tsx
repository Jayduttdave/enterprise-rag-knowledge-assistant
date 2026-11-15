"use client";

import React, { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Search,
  LayoutDashboard,
  FileText,
  BotMessageSquare,
  ShieldCheck,
  BarChart3,
  Moon,
  Sun,
  Upload,
  Sidebar,
  X,
  Command,
  Settings,
  Activity,
} from "lucide-react";
import { useTheme } from "@/components/theme/ThemeProvider";

interface CommandItem {
  id: string;
  title: string;
  category: "Navigation" | "Actions" | "Preferences";
  icon: React.ElementType;
  action: () => void;
  shortcut?: string;
}

export function CommandPalette() {
  const [isOpen, setIsOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [selectedIndex, setSelectedIndex] = useState(0);
  const router = useRouter();
  const { toggleTheme, resolvedTheme } = useTheme();

  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setIsOpen((prev) => !prev);
      } else if (e.key === "Escape" && isOpen) {
        setIsOpen(false);
      }
    };

    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [isOpen]);

  const commands: CommandItem[] = [
    {
      id: "nav-overview",
      title: "Open Overview Dashboard",
      category: "Navigation",
      icon: LayoutDashboard,
      action: () => {
        router.push("/overview");
        setIsOpen(false);
      },
    },
    {
      id: "nav-assistant",
      title: "Open AI Assistant (Grounded Q&A)",
      category: "Navigation",
      icon: BotMessageSquare,
      action: () => {
        router.push("/assistant");
        setIsOpen(false);
      },
    },
    {
      id: "nav-knowledge",
      title: "Open Knowledge Base (Documents)",
      category: "Navigation",
      icon: FileText,
      action: () => {
        router.push("/knowledge");
        setIsOpen(false);
      },
    },
    {
      id: "nav-search",
      title: "Open Search Lab (Retrieval Playground)",
      category: "Navigation",
      icon: Search,
      action: () => {
        router.push("/search");
        setIsOpen(false);
      },
    },
    {
      id: "nav-evidence",
      title: "Open Evidence & Citation Verification",
      category: "Navigation",
      icon: ShieldCheck,
      action: () => {
        router.push("/evidence");
        setIsOpen(false);
      },
    },
    {
      id: "nav-eval",
      title: "Open RAG Evaluation Dashboard",
      category: "Navigation",
      icon: BarChart3,
      action: () => {
        router.push("/evaluation");
        setIsOpen(false);
      },
    },
    {
      id: "nav-observability",
      title: "Open Observability & Telemetry (Metrics & Traces)",
      category: "Navigation",
      icon: Activity,
      action: () => {
        router.push("/observability");
        setIsOpen(false);
      },
    },
    {
      id: "nav-settings",
      title: "Open Settings (System Configuration)",
      category: "Navigation",
      icon: Settings,
      action: () => {
        router.push("/settings");
        setIsOpen(false);
      },
    },
    {
      id: "action-upload",
      title: "Upload New Document",
      category: "Actions",
      icon: Upload,
      action: () => {
        router.push("/knowledge?action=upload");
        setIsOpen(false);
      },
    },
    {
      id: "pref-theme",
      title: resolvedTheme === "dark" ? "Switch to Light Mode" : "Switch to Dark Mode",
      category: "Preferences",
      icon: resolvedTheme === "dark" ? Sun : Moon,
      action: () => {
        toggleTheme();
        setIsOpen(false);
      },
      shortcut: "Theme",
    },
  ];

  const filtered = commands.filter((cmd) =>
    cmd.title.toLowerCase().includes(query.toLowerCase()) ||
    cmd.category.toLowerCase().includes(query.toLowerCase())
  );

  useEffect(() => {
    setSelectedIndex(0);
  }, [query]);

  const handleKeyDownInList = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev + 1) % (filtered.length || 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setSelectedIndex((prev) => (prev - 1 + filtered.length) % (filtered.length || 1));
    } else if (e.key === "Enter" && filtered[selectedIndex]) {
      e.preventDefault();
      filtered[selectedIndex].action();
    }
  };

  if (!isOpen) return null;

  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center pt-20 p-4">
      <div
        className="fixed inset-0 bg-background/80 backdrop-blur-sm transition-opacity"
        onClick={() => setIsOpen(false)}
      />

      <div className="relative w-full max-w-xl rounded-xl border border-border bg-card text-card-foreground shadow-2xl overflow-hidden animate-fade-in">
        {/* Search Input */}
        <div className="flex items-center border-b border-border px-4 py-3">
          <Search className="h-4 w-4 text-muted-foreground mr-3 shrink-0" />
          <input
            type="text"
            className="flex-1 bg-transparent text-sm placeholder:text-muted-foreground focus:outline-none"
            placeholder="Type a command or search section..."
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={handleKeyDownInList}
            autoFocus
          />
          <kbd className="hidden sm:inline-flex items-center gap-0.5 rounded border border-border bg-muted/50 px-1.5 py-0.5 text-[10px] font-mono text-muted-foreground">
            ESC
          </kbd>
        </div>

        {/* Results List */}
        <div className="max-h-80 overflow-y-auto p-2" onKeyDown={handleKeyDownInList}>
          {filtered.length === 0 ? (
            <div className="p-8 text-center text-xs text-muted-foreground">
              No matching commands found.
            </div>
          ) : (
            filtered.map((item, index) => {
              const Icon = item.icon;
              const isSelected = index === selectedIndex;
              return (
                <button
                  key={item.id}
                  onClick={item.action}
                  onMouseEnter={() => setSelectedIndex(index)}
                  className={`flex w-full items-center justify-between rounded-lg px-3 py-2.5 text-xs text-left transition-colors ${
                    isSelected ? "bg-accent text-accent-foreground font-medium" : "text-muted-foreground hover:bg-accent/50"
                  }`}
                >
                  <div className="flex items-center gap-3">
                    <div
                      className={`flex h-7 w-7 items-center justify-center rounded-md border ${
                        isSelected ? "border-primary/30 bg-primary/10 text-primary" : "border-border bg-muted/40"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                    </div>
                    <span>{item.title}</span>
                  </div>
                  <span className="text-[10px] font-mono text-muted-foreground/70">
                    {item.category}
                  </span>
                </button>
              );
            })
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between border-t border-border px-4 py-2 bg-muted/20 text-[11px] text-muted-foreground">
          <span className="flex items-center gap-2">
            <span>↑↓ to navigate</span>
            <span>↵ to select</span>
          </span>
          <span className="flex items-center gap-1 font-mono text-[10px]">
            <Command className="h-3 w-3" />
            <span>K</span>
          </span>
        </div>
      </div>
    </div>
  );
}


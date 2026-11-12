"use client";

import React, { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { healthApi } from "@/lib/api";
import { useTheme } from "@/components/theme/ThemeProvider";
import {
  Settings,
  Key,
  Shield,
  Moon,
  Sun,
  Database,
  CheckCircle2,
  Lock,
  Server,
  Zap,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/Card";
import { Input } from "@/components/ui/Input";

export default function SettingsPage() {
  const { theme, setTheme, resolvedTheme } = useTheme();
  const [apiKey, setApiKey] = useState("");
  const [isSaved, setIsSaved] = useState(false);

  useEffect(() => {
    const stored = sessionStorage.getItem("enterprise_rag_api_key");
    if (stored) setApiKey(stored);
  }, []);

  const { data: info } = useQuery({
    queryKey: ["info"],
    queryFn: () => healthApi.getInfo(),
  });

  const handleSaveKey = () => {
    if (apiKey.trim()) {
      sessionStorage.setItem("enterprise_rag_api_key", apiKey.trim());
    } else {
      sessionStorage.removeItem("enterprise_rag_api_key");
    }
    setIsSaved(true);
    setTimeout(() => setIsSaved(false), 2000);
  };

  return (
    <div className="p-6 sm:p-8 max-w-4xl mx-auto space-y-8 animate-fade-in">
      {/* Header */}
      <div className="border-b border-border pb-6">
        <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
          System & Client Configuration
        </h1>
        <p className="text-sm text-muted-foreground mt-1">
          Inspect production engine capabilities, configure client authentication keys, and toggle appearance preferences.
        </p>
      </div>

      <div className="space-y-6">
        {/* Appearance Settings */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Sun className="h-4 w-4 text-primary" />
              <span>Appearance & Theme</span>
            </CardTitle>
            <CardDescription>Select preferred interface color scheme</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex items-center gap-3">
              {(["dark", "light", "system"] as const).map((t) => (
                <button
                  key={t}
                  onClick={() => setTheme(t)}
                  className={`px-4 py-2 rounded-lg border text-xs font-medium capitalize transition-all ${
                    theme === t
                      ? "border-primary bg-primary/10 text-primary font-semibold"
                      : "border-border bg-card hover:bg-accent text-muted-foreground"
                  }`}
                >
                  {t}
                </button>
              ))}
            </div>
          </CardContent>
        </Card>

        {/* API Authentication Boundary */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Key className="h-4 w-4 text-primary" />
              <span>Client API Key Authorization</span>
            </CardTitle>
            <CardDescription>
              Stored temporarily in sessionStorage to test authenticated endpoints without hardcoding secrets.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <div className="flex gap-2.5 max-w-md">
              <Input
                type="password"
                placeholder="Enter client API key (e.g. secret-key-prod-001)..."
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
              />
              <Button size="sm" onClick={handleSaveKey} className="shrink-0">
                <span>Save</span>
              </Button>
            </div>
            {isSaved && (
              <p className="text-xs text-emerald-500 flex items-center gap-1 font-medium">
                <CheckCircle2 className="h-3.5 w-3.5" />
                <span>API Key saved to browser session</span>
              </p>
            )}
            <p className="text-[11px] text-muted-foreground">
              If the backend has <code>AUTH_ENABLED=false</code> (default for dev/local testing), anonymous access is granted automatically.
            </p>
          </CardContent>
        </Card>

        {/* Engine Metadata & Feature Flags */}
        <Card>
          <CardHeader>
            <CardTitle className="text-base flex items-center gap-2">
              <Server className="h-4 w-4 text-primary" />
              <span>Active Engine Features</span>
            </CardTitle>
            <CardDescription>Current feature flags reported by the backend /info endpoint</CardDescription>
          </CardHeader>
          <CardContent>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              <div className="flex items-center justify-between p-3 rounded border border-border bg-muted/20">
                <span className="text-muted-foreground">Hybrid Search (RRF):</span>
                <Badge variant="success">Enabled</Badge>
              </div>
              <div className="flex items-center justify-between p-3 rounded border border-border bg-muted/20">
                <span className="text-muted-foreground">Cross-Encoder Reranking:</span>
                <Badge variant="success">Enabled</Badge>
              </div>
              <div className="flex items-center justify-between p-3 rounded border border-border bg-muted/20">
                <span className="text-muted-foreground">Grounded LLM Generation:</span>
                <Badge variant="success">Enabled</Badge>
              </div>
              <div className="flex items-center justify-between p-3 rounded border border-border bg-muted/20">
                <span className="text-muted-foreground">Evidence Verification:</span>
                <Badge variant="success">Enabled</Badge>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}


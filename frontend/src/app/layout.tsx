import type { Metadata } from "next";
import "@/styles/globals.css";
import { ThemeProvider } from "@/components/theme/ThemeProvider";
import { ReactQueryProvider } from "@/components/providers/ReactQueryProvider";
import { AppShell } from "@/components/layout/AppShell";

export const metadata: Metadata = {
  title: "Enterprise RAG Knowledge Assistant",
  description:
    "Production-grade Enterprise RAG Knowledge Assistant featuring Hybrid Retrieval (pgvector + tsvector), Cross-Encoder Reranking, Grounded Generation, and Claim-Level Evidence Verification.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" suppressHydrationWarning>
      <body className="min-h-screen font-sans bg-background text-foreground antialiased selection:bg-primary/20">
        <ThemeProvider>
          <ReactQueryProvider>
            <AppShell>{children}</AppShell>
          </ReactQueryProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}


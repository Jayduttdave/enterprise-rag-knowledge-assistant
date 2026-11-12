import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import AssistantPage from "../app/assistant/page";
import { ThemeProvider } from "../components/theme/ThemeProvider";
import { ReactQueryProvider } from "../components/providers/ReactQueryProvider";

// Mock next/navigation
vi.mock("next/navigation", () => ({
  useSearchParams: () => ({
    get: (key: string) => (key === "demo" ? "true" : null),
  }),
  usePathname: () => "/assistant",
  useRouter: () => ({ push: vi.fn() }),
}));

function renderAssistant() {
  return render(
    <ThemeProvider>
      <ReactQueryProvider>
        <AssistantPage />
      </ReactQueryProvider>
    </ThemeProvider>
  );
}

describe("AssistantPage (Hero Experience)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders empty state with hero heading and demo question buttons", () => {
    renderAssistant();
    expect(screen.getByText("Ask your knowledge base.")).toBeInTheDocument();
    expect(screen.getByText("Data Retention Period")).toBeInTheDocument();
    expect(screen.getByText("Incident SEV-1 Response SLA")).toBeInTheDocument();
    expect(screen.getByText("Grounding Refusal (Zero Hallucination)")).toBeInTheDocument();
    expect(screen.getByText("Contradiction Detection (Policy Conflict)")).toBeInTheDocument();
  });

  it("executes demo scenario when clicking a suggested question", async () => {
    renderAssistant();
    const btn = screen.getByText("Data Retention Period");
    fireEvent.click(btn);

    // Should render the user query
    expect(await screen.findByText(/What is the company's data retention period/i)).toBeInTheDocument();

    // Should render the grounded answer with citations
    await waitFor(() => {
      expect(screen.getByText(/Under Northstar Technologies' Data Retention Policy/i)).toBeInTheDocument();
    });

    // Should render interactive citation buttons [1], [2]
    const citationBadges = screen.getAllByTitle(/Inspect citation source/i);
    expect(citationBadges.length).toBeGreaterThan(0);
  });

  it("opens evidence inspector drawer when clicking on a citation badge", async () => {
    renderAssistant();
    const btn = screen.getByText("Data Retention Period");
    fireEvent.click(btn);

    await waitFor(() => {
      expect(screen.getByText(/Under Northstar Technologies' Data Retention Policy/i)).toBeInTheDocument();
    });

    const citationBadge = screen.getAllByTitle(/Inspect citation source/i)[0];
    fireEvent.click(citationBadge);

    // Drawer should open with Citation & Evidence Inspector title
    expect(screen.getByText("Citation & Evidence Inspector")).toBeInTheDocument();
    expect(screen.getByText("CLAIM ENTAILMENT")).toBeInTheDocument();
    expect(screen.getByText("SOURCE METADATA")).toBeInTheDocument();
  });

  it("displays explicit refusal state when asking unsupported question", async () => {
    renderAssistant();
    const refusalBtn = screen.getByText("Grounding Refusal (Zero Hallucination)");
    fireEvent.click(refusalBtn);

    await waitFor(() => {
      expect(screen.getByText("Insufficient Evidence for Grounded Answer")).toBeInTheDocument();
      expect(screen.getByText(/I cannot answer this question based on the available knowledge base/i)).toBeInTheDocument();
    });
  });

  it("displays contradiction alert banner when conflicting evidence is detected", async () => {
    renderAssistant();
    const conflictBtn = screen.getByText("Contradiction Detection (Policy Conflict)");
    fireEvent.click(conflictBtn);

    await waitFor(() => {
      expect(screen.getByText("Conflicting Evidence Detected")).toBeInTheDocument();
      expect(screen.getByText(/Direct temporal conflict between legacy 2025 guidelines and 2026 Zero-Trust standard/i)).toBeInTheDocument();
    });
  });
});

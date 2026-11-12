import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import EvaluationPage from "../app/evaluation/page";
import { ThemeProvider } from "../components/theme/ThemeProvider";
import { ReactQueryProvider } from "../components/providers/ReactQueryProvider";
import { evaluationApi } from "../lib/api";

vi.mock("../lib/api", () => ({
  evaluationApi: {
    listReports: vi.fn(),
    getReport: vi.fn(),
    run: vi.fn(),
  },
}));

function renderEvaluation() {
  return render(
    <ThemeProvider>
      <ReactQueryProvider>
        <EvaluationPage />
      </ReactQueryProvider>
    </ThemeProvider>
  );
}

describe("EvaluationPage (RAG Benchmarks)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders benchmark summary metrics and ablation matrix", () => {
    vi.mocked(evaluationApi.listReports).mockResolvedValue(["rag_eval_v1_reranked_20261112.json"]);

    renderEvaluation();

    expect(screen.getByText("RAG Evaluation & Quality Benchmarks")).toBeInTheDocument();
    expect(screen.getAllByText("0.865")[0]).toBeInTheDocument(); // NDCG
    expect(screen.getAllByText("0.842")[0]).toBeInTheDocument(); // MRR
    expect(screen.getAllByText("91.6%")[0]).toBeInTheDocument(); // Hit Rate
    expect(screen.getByText("Retrieval Strategy Ablation Matrix")).toBeInTheDocument();
    expect(screen.getByText("1. Sparse Lexical (tsvector)")).toBeInTheDocument();
    expect(screen.getByText("4. Hybrid + Cross-Encoder")).toBeInTheDocument();
  });

  it("displays automated CI regression quality gates as PASSED", () => {
    vi.mocked(evaluationApi.listReports).mockResolvedValue([]);
    renderEvaluation();

    const passedBadges = screen.getAllByText("PASSED");
    expect(passedBadges.length).toBeGreaterThanOrEqual(3);
  });
});

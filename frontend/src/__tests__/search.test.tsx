import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import SearchLabPage from "../app/search/page";
import { ThemeProvider } from "../components/theme/ThemeProvider";
import { ReactQueryProvider } from "../components/providers/ReactQueryProvider";
import { searchApi } from "../lib/api/search";

vi.mock("../lib/api/search", () => ({
  searchApi: {
    search: vi.fn(),
    compareAll: vi.fn(),
  },
}));

function renderSearch() {
  return render(
    <ThemeProvider>
      <ReactQueryProvider>
        <SearchLabPage />
      </ReactQueryProvider>
    </ThemeProvider>
  );
}

describe("SearchLabPage (Retrieval Playground)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders search input, strategy selectors, and sample queries", () => {
    renderSearch();
    expect(screen.getByText("Retrieval Engineering Lab")).toBeInTheDocument();
    expect(screen.getByPlaceholderText(/Enter query to analyze retrieval ranking/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Execute Search" })).toBeInTheDocument();
    expect(screen.getByText("reranked")).toBeInTheDocument();
    expect(screen.getByText("hybrid")).toBeInTheDocument();
  });

  it("switches to 4-strategy comparison mode on button click", () => {
    renderSearch();
    const compareBtn = screen.getByText("Compare All 4 Strategies");
    fireEvent.click(compareBtn);

    expect(screen.getByText("Comparison Mode Active")).toBeInTheDocument();
  });

  it("executes single-strategy search and displays ranked results with scores", async () => {
    vi.mocked(searchApi.search).mockResolvedValue({
      query: "data retention",
      results: [
        {
          chunk_id: "chk-001",
          document_id: "doc-1",
          content: "Customer financial records shall be preserved for 7 years.",
          score: 0.9542,
          rank: 1,
          initial_rank: 2,
          rrf_score: 0.033,
          provenance: "both",
        },
      ],
      retrieval_strategy: "reranked",
      reranker_model: "cross-encoder/ms-marco-MiniLM-L-6-v2",
      candidate_pool_size: 20,
      rerank_duration_ms: 24.5,
      latencyMs: 24.5,
    });

    renderSearch();
    const input = screen.getByPlaceholderText(/Enter query to analyze retrieval ranking/i);
    fireEvent.change(input, { target: { value: "data retention" } });

    const searchBtn = screen.getByRole("button", { name: "Execute Search" });
    fireEvent.click(searchBtn);

    expect(await screen.findByText(/Customer financial records shall be preserved for 7 years/i)).toBeInTheDocument();
    expect(screen.getByText("Score: 0.9542")).toBeInTheDocument();
    expect(screen.getByText("Initial Rank: #2")).toBeInTheDocument();
    expect(screen.getByText("source: both")).toBeInTheDocument();
  });
});


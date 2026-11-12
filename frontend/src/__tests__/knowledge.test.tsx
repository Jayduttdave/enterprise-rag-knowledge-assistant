import React from "react";
import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import KnowledgePage from "../app/knowledge/page";
import { ThemeProvider } from "../components/theme/ThemeProvider";
import { ReactQueryProvider } from "../components/providers/ReactQueryProvider";
import { documentsApi } from "../lib/api";

vi.mock("../lib/api", () => ({
  documentsApi: {
    list: vi.fn(),
    upload: vi.fn(),
    get: vi.fn(),
    delete: vi.fn(),
  },
}));

function renderKnowledge() {
  return render(
    <ThemeProvider>
      <ReactQueryProvider>
        <KnowledgePage />
      </ReactQueryProvider>
    </ThemeProvider>
  );
}

describe("KnowledgePage (Document Management)", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders document list table when documents are loaded", async () => {
    const mockDocs = {
      documents: [
        {
          id: "doc-1",
          filename: "security_policy_2026.pdf",
          original_filename: "security_policy_2026.pdf",
          file_type: "pdf",
          file_size_bytes: 1048576,
          status: "COMPLETED" as const,
          total_chunks: 18,
          created_at: "2026-11-12T10:00:00Z",
        },
      ],
      total_count: 1,
      skip: 0,
      limit: 10,
      page: 1,
      page_size: 1,
      has_more: false,
    };

    vi.mocked(documentsApi.list).mockResolvedValue(mockDocs);

    renderKnowledge();

    expect(await screen.findByText("security_policy_2026.pdf")).toBeInTheDocument();
    expect(screen.getByText("18")).toBeInTheDocument();
    expect(screen.getByText("COMPLETED")).toBeInTheDocument();
    expect(screen.getByText("1 MB")).toBeInTheDocument();
  });

  it("displays empty state when no documents exist", async () => {
    vi.mocked(documentsApi.list).mockResolvedValue({
      documents: [],
      total_count: 0,
      skip: 0,
      limit: 10,
      page: 1,
      page_size: 0,
      has_more: false,
    });

    renderKnowledge();

    expect(await screen.findByText("No documents found")).toBeInTheDocument();
  });

  it("rejects unsupported file formats during upload", async () => {
    vi.mocked(documentsApi.list).mockResolvedValue({
      documents: [],
      total_count: 0,
      skip: 0,
      limit: 10,
      page: 1,
      page_size: 0,
      has_more: false,
    });

    renderKnowledge();

    const fileInput = document.querySelector('input[type="file"]') as HTMLInputElement;
    const badFile = new File(["malicious"], "virus.exe", { type: "application/octet-stream" });

    fireEvent.change(fileInput, { target: { files: [badFile] } });

    expect(await screen.findByText(/Invalid file type: \.exe/i)).toBeInTheDocument();
  });
});

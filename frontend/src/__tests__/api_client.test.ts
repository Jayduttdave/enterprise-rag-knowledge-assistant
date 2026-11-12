import { describe, it, expect, vi, beforeEach } from "vitest";
import { apiClient, ApiError } from "../lib/api/client";

describe("apiClient", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("successfully parses JSON responses and tracks latency", async () => {
    const mockData = { status: "healthy" };
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      headers: new Headers({ "X-Request-ID": "req-123", "X-Process-Time-Ms": "4.5" }),
      json: async () => mockData,
    } as unknown as Response);

    const result = await apiClient<{ status: string }>("/health");
    expect(result.data).toEqual(mockData);
    expect(result.requestId).toBe("req-123");
    expect(result.latencyMs).toBe(4.5);
  });

  it("throws structured ApiError on 404 with error code and details", async () => {
    const errorPayload = {
      success: false,
      error: {
        code: "NOT_FOUND",
        message: "Document not found",
        details: { doc_id: "doc-999" },
      },
    };

    global.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      headers: new Headers({ "X-Request-ID": "req-error-404" }),
      json: async () => errorPayload,
    } as unknown as Response);

    await expect(apiClient("/documents/doc-999")).rejects.toThrowError(ApiError);

    try {
      await apiClient("/documents/doc-999");
    } catch (err: unknown) {
      const apiErr = err as ApiError;
      expect(apiErr.status).toBe(404);
      expect(apiErr.code).toBe("NOT_FOUND");
      expect(apiErr.message).toBe("Document not found");
      expect(apiErr.requestId).toBe("req-error-404");
    }
  });

  it("handles network failure gracefully", async () => {
    global.fetch = vi.fn().mockRejectedValue(new Error("Failed to fetch"));

    await expect(apiClient("/health")).rejects.toThrowError("Connection failure: Failed to fetch");
  });
});


import { apiClient } from "./client";
import { SearchResponse } from "./types";

export type RetrievalStrategy = "vector" | "lexical" | "hybrid" | "reranked";

export interface SearchOptions {
  top_k?: number;
  candidate_k?: number;
  document_id?: string;
  min_similarity?: number;
  min_score?: number;
  rrf_k?: number;
  rerank_top_k?: number;
}

export const searchApi = {
  async search(query: string, strategy: RetrievalStrategy = "reranked", options: SearchOptions = {}) {
    const endpoint = `/search/${strategy}`;
    const payload = {
      query,
      top_k: options.top_k || 5,
      ...(options.candidate_k ? { candidate_k: options.candidate_k } : {}),
      ...(options.document_id ? { document_id: options.document_id } : {}),
      ...(strategy === "reranked" && options.rerank_top_k ? { rerank_top_k: options.rerank_top_k } : {}),
      ...(strategy === "hybrid" && options.rrf_k ? { rrf_k: options.rrf_k } : {}),
      ...(strategy === "vector" && options.min_similarity ? { min_similarity: options.min_similarity } : {}),
      ...(strategy === "lexical" && options.min_score ? { min_score: options.min_score } : {}),
    };

    const res = await apiClient<SearchResponse>(endpoint, {
      method: "POST",
      body: JSON.stringify(payload),
    });
    return { ...res.data, latencyMs: res.latencyMs };
  },

  /** Multi-strategy comparison running vector, lexical, hybrid, and reranked in parallel */
  async compareAll(query: string, top_k = 3) {
    const [vectorRes, lexicalRes, hybridRes, rerankedRes] = await Promise.allSettled([
      this.search(query, "vector", { top_k }),
      this.search(query, "lexical", { top_k }),
      this.search(query, "hybrid", { top_k }),
      this.search(query, "reranked", { top_k }),
    ]);

    return {
      vector: vectorRes.status === "fulfilled" ? vectorRes.value : null,
      lexical: lexicalRes.status === "fulfilled" ? lexicalRes.value : null,
      hybrid: hybridRes.status === "fulfilled" ? hybridRes.value : null,
      reranked: rerankedRes.status === "fulfilled" ? rerankedRes.value : null,
    };
  },
};


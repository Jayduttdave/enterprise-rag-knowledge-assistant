import { apiClient } from "./client";
import { EvaluationReport } from "./types";

export const evaluationApi = {
  async listReports() {
    const res = await apiClient<string[]>("/evaluation/reports");
    return res.data;
  },

  async getReport(filename: string) {
    const res = await apiClient<EvaluationReport>(`/evaluation/reports/${filename}`);
    return res.data;
  },

  async run(params: {
    dataset_version?: string;
    mode?: "retrieval_only" | "full";
    strategy?: "vector" | "lexical" | "hybrid" | "reranked";
    top_k?: number;
    candidate_k?: number;
  } = {}) {
    const searchParams = new URLSearchParams();
    if (params.dataset_version) searchParams.set("dataset_version", params.dataset_version);
    if (params.mode) searchParams.set("mode", params.mode);
    if (params.strategy) searchParams.set("strategy", params.strategy);
    if (params.top_k) searchParams.set("top_k", String(params.top_k));
    if (params.candidate_k) searchParams.set("candidate_k", String(params.candidate_k));

    const res = await apiClient<EvaluationReport>(`/evaluation/run?${searchParams.toString()}`, {
      method: "POST",
    });
    return res.data;
  },
};


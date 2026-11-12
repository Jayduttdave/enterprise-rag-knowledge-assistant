import { apiClient } from "./client";
import { AskResponse } from "./types";

export interface AskOptions {
  top_k?: number;
  candidate_k?: number;
  document_id?: string;
  temperature?: number;
  verify?: boolean;
}

export const assistantApi = {
  async ask(query: string, options: AskOptions = {}): Promise<AskResponse & { totalDurationMs?: number }> {
    const isVerified = options.verify ?? true;
    const endpoint = isVerified ? "/ask/verified" : "/ask";

    const payload = {
      query,
      top_k: options.top_k || 5,
      candidate_k: options.candidate_k || 20,
      ...(options.document_id ? { document_id: options.document_id } : {}),
      ...(options.temperature !== undefined ? { temperature: options.temperature } : {}),
      ...(isVerified ? { verify: true } : {}),
    };

    const res = await apiClient<AskResponse>(endpoint, {
      method: "POST",
      body: JSON.stringify(payload),
    });

    return {
      ...res.data,
      totalDurationMs: res.latencyMs,
    };
  },
};


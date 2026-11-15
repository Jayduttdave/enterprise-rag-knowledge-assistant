import { apiClient } from "./client";
import { RequestTraceItem, TelemetrySnapshot } from "./types";
import { DEMO_TELEMETRY, DEMO_TRACES } from "../demo/demoData";

export const observabilityApi = {
  /**
   * Fetch aggregated live operational telemetry snapshot.
   * Falls back to DEMO_TELEMETRY when backend is unavailable.
   */
  getTelemetry: async (): Promise<TelemetrySnapshot> => {
    try {
      const res = await apiClient<TelemetrySnapshot>("/observability/telemetry");
      return res.data;
    } catch {
      return DEMO_TELEMETRY;
    }
  },

  /**
   * Fetch bounded recent request traces.
   * Falls back to DEMO_TRACES when backend is unavailable.
   */
  getTraces: async (limit: number = 50): Promise<RequestTraceItem[]> => {
    try {
      const res = await apiClient<RequestTraceItem[]>(`/observability/traces?limit=${limit}`);
      return res.data;
    } catch {
      return DEMO_TRACES;
    }
  },

  /**
   * Fetch a specific execution trace by request correlation ID.
   */
  getTraceById: async (requestId: string): Promise<RequestTraceItem> => {
    try {
      const res = await apiClient<RequestTraceItem>(`/observability/traces/${requestId}`);
      return res.data;
    } catch {
      const fallback = DEMO_TRACES.find((t) => t.request_id === requestId);
      if (fallback) return fallback;
      throw new Error(`Trace with ID '${requestId}' not found.`);
    }
  },
};

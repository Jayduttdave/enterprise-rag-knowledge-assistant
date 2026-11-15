import { apiClient, ApiError } from "./client";
import { HealthCheckResponse, ServiceInfoResponse } from "./types";

export const healthApi = {
  async getHealth() {
    try {
      const res = await apiClient<HealthCheckResponse>("/health");
      return res.data;
    } catch (err: unknown) {
      if (err instanceof ApiError && err.details && typeof err.details === "object" && "status" in err.details) {
        return err.details as unknown as HealthCheckResponse;
      }
      return null;
    }
  },

  async getReadiness() {
    const res = await apiClient<{ status: string; service: string; checks: Record<string, string> }>("/ready");
    return res.data;
  },

  async getLiveness() {
    const res = await apiClient<{ status: string; service: string; uptime_seconds: number }>("/live");
    return res.data;
  },

  async getInfo() {
    const res = await apiClient<ServiceInfoResponse>("/info");
    return res.data;
  },
};


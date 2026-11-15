import { ApiErrorPayload } from "./types";

export class ApiError extends Error {
  public status: number;
  public code: string;
  public details?: Record<string, unknown>;
  public requestId?: string;

  constructor(status: number, message: string, code = "UNKNOWN_ERROR", details?: Record<string, unknown>, requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

export function getResolvedApiUrls(): { rootUrl: string; v1Url: string } {
  const raw = (process.env.NEXT_PUBLIC_API_URL || "").trim();
  if (!raw) {
    return { rootUrl: "", v1Url: "/api/v1" };
  }
  const cleaned = raw.replace(/\/+$/, "");
  if (cleaned.endsWith("/api/v1")) {
    return {
      rootUrl: cleaned.slice(0, -"/api/v1".length),
      v1Url: cleaned,
    };
  }
  return {
    rootUrl: cleaned,
    v1Url: `${cleaned}/api/v1`,
  };
}

export async function apiClient<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<{ data: T; requestId?: string; latencyMs?: number }> {
  const { rootUrl, v1Url } = getResolvedApiUrls();
  const isProbe =
    endpoint.startsWith("/health") ||
    endpoint.startsWith("/ready") ||
    endpoint.startsWith("/live") ||
    endpoint.startsWith("/ping") ||
    endpoint.startsWith("/metrics");

  const url = isProbe
    ? `${rootUrl}${endpoint}`
    : `${v1Url}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;

  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }

  // Inject API key if stored in browser session
  if (typeof window !== "undefined") {
    const storedApiKey = window.sessionStorage.getItem("enterprise_rag_api_key");
    if (storedApiKey && !headers.has("X-API-Key")) {
      headers.set("X-API-Key", storedApiKey);
    }
  }

  const startTime = performance.now();
  let response: Response;
  try {
    response = await fetch(url, {
      ...options,
      headers,
    });
  } catch (err: unknown) {
    const errorMsg = err instanceof Error ? err.message : "Network error";
    throw new ApiError(0, `Connection failure: ${errorMsg}`, "NETWORK_FAILURE");
  }

  const durationMs = Math.round(performance.now() - startTime);
  const requestId = response.headers.get("X-Request-ID") || undefined;
  const processTimeHeader = response.headers.get("X-Process-Time-Ms");
  const latencyMs = processTimeHeader ? parseFloat(processTimeHeader) : durationMs;

  if (!response.ok) {
    let errorCode = "HTTP_ERROR";
    let errorMessage = `Request failed with status ${response.status}`;
    let details: Record<string, unknown> | undefined;

    try {
      const errorJson = await response.json();
      if (errorJson && typeof errorJson === "object") {
        if ("error" in errorJson && errorJson.error) {
          errorCode = errorJson.error.code || errorCode;
          errorMessage = errorJson.error.message || errorMessage;
          details = errorJson.error.details;
        } else {
          details = errorJson as Record<string, unknown>;
        }
      }
    } catch {
      // Non-JSON response
      const text = await response.text().catch(() => "");
      if (text) errorMessage = text;
    }

    throw new ApiError(response.status, errorMessage, errorCode, details, requestId);
  }

  const data = (await response.json()) as T;
  return { data, requestId, latencyMs };
}


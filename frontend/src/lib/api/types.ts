/**
 * Strongly typed TypeScript contracts mirroring FastAPI schemas.
 */

export interface ApiErrorPayload {
  success: false;
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
    type?: string;
  };
  meta?: {
    request_id?: string;
  };
}

export interface DocumentItem {
  id: string;
  filename: string;
  original_filename: string;
  file_type: string;
  file_size_bytes: number;
  status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED";
  total_chunks: number;
  created_at: string;
  updated_at?: string;
}

export interface DocumentListResponse {
  documents: DocumentItem[];
  total_count: number;
  skip: number;
  limit: number;
  page: number;
  page_size: number;
  has_more: boolean;
}

export interface DocumentUploadResponse {
  document_id: string;
  filename: string;
  file_type: string;
  file_size_bytes: number;
  status: string;
  total_chunks: number;
  created_at: string;
}

export interface DocumentDetailResponse extends DocumentItem {
  doc_metadata?: Record<string, unknown>;
  chunks?: Array<{
    id: string;
    chunk_index: number;
    content: string;
    page_number?: number;
    token_count?: number;
  }>;
}


export interface SearchResultItem {
  chunk_id: string;
  document_id: string;
  content: string;
  score: number;
  rank: number;
  initial_rank?: number;
  rrf_score?: number;
  provenance?: "vector" | "lexical" | "both";
  metadata?: Record<string, unknown>;
}

export interface SearchResponse {
  query: string;
  results: SearchResultItem[];
  retrieval_strategy?: string;
  reranker_model?: string;
  candidate_pool_size?: number;
  rerank_duration_ms?: number;
  search_duration_ms?: number;
}

export interface RetrievedSource {
  chunk_id: string;
  document_id: string;
  filename: string;
  page_number?: number;
  chunk_index: number;
  score: number;
  rank: number;
}

export interface VerifiedClaim {
  claim_text: string;
  status: "SUPPORTED" | "PARTIALLY_SUPPORTED" | "UNSUPPORTED" | "CONTRADICTED";
  cited_chunks: string[];
  supporting_evidence?: string;
  confidence?: number;
  reasoning?: string;
}

export interface ContradictionItem {
  claim_text: string;
  contradicting_evidence: string;
  description: string;
}

export interface VerificationResult {
  status: "VERIFIED" | "PARTIALLY_VERIFIED" | "UNVERIFIED" | "CONTRADICTED";
  total_claims: number;
  supported_claims: number;
  unsupported_claims: number;
  contradicted_claims: number;
  citation_coverage: number;
  all_citations_valid: boolean;
  claims: VerifiedClaim[];
  contradictions: ContradictionItem[];
  verification_duration_ms: number;
}

export interface AskResponse {
  query: string;
  answer: string;
  retrieved_sources: RetrievedSource[];
  refusal: boolean;
  metadata: {
    llm_provider: string;
    llm_model: string;
    generation_duration_ms: number;
    candidate_count?: number;
    prompt_tokens?: number;
    completion_tokens?: number;
  };
  verification?: VerificationResult;
}

export interface HealthCheckResponse {
  status: "healthy" | "degraded" | "unhealthy";
  app_name: string;
  version: string;
  environment: string;
  timestamp: string;
  database: {
    status: "healthy" | "unhealthy";
    latency_ms: number;
    database: string;
    pgvector_installed: boolean;
    error?: string | null;
  };
  services: Record<string, string>;
}

export interface ServiceInfoResponse {
  app_name: string;
  version: string;
  api_version: string;
  environment: string;
  embedding_model: string;
  llm_provider: string;
  features: {
    hybrid_search: boolean;
    cross_encoder_reranking: boolean;
    grounded_generation: boolean;
    evidence_verification: boolean;
    auth_enforced: boolean;
    rate_limiting: boolean;
  };
}

export interface EvaluationMetricReport {
  recall_at_k: number;
  precision_at_k?: number;
  hit_rate_at_k: number;
  mrr: number;
  ndcg_at_k: number;
  avg_latency_ms: number;
  faithfulness?: number;
  citation_coverage?: number;
  refusal_accuracy?: number;
  contradiction_detection_rate?: number;
}

export interface EvaluationReport {
  evaluation_id: string;
  timestamp: string;
  dataset_version: string;
  retrieval_strategy: string;
  sample_count: number;
  metrics: EvaluationMetricReport;
  latency_percentiles?: {
    p50_ms: number;
    p95_ms: number;
    p99_ms: number;
  };
  comparison_ablation?: Record<string, EvaluationMetricReport>;
}

// -------------------------------------------------------------
// Observability & Telemetry Types (Phase 14)
// -------------------------------------------------------------
export interface TelemetrySnapshot {
  uptime_seconds: number;
  system_health: {
    database_connected: boolean;
    db_ping_latency_ms: number;
    rate_limits_exceeded: number;
    auth_failures: number;
  };
  traffic: {
    total_requests: number;
    successful_requests: number;
    failed_requests: number;
    error_rate_pct: number;
    requests_per_second: number;
    latency_ms: {
      mean: number;
      p50: number;
      p90: number;
      p95: number;
      p99: number;
    };
  };
  rag_performance_ms: {
    retrieval: { p50: number; p95: number };
    reranking: { p50: number; p95: number };
    context_assembly: { p50: number };
    generation: { p50: number; p95: number };
    verification: { p50: number; p95: number };
  };
  rag_quality: {
    total_claims: number;
    supported_claim_ratio: number;
    unsupported_claim_ratio: number;
    citation_validity_rate: number;
    total_citations: number;
    refusal_count: number;
    refusal_rate: number;
    contradictions_detected: number;
  };
  retrieval_strategies: Record<
    string,
    {
      requests: number;
      zero_results: number;
      total_results: number;
      avg_results_per_query: number;
      p50_latency_ms: number;
      p95_latency_ms: number;
    }
  >;
  errors: Record<string, number>;
}

export interface RequestTraceItem {
  request_id: string;
  method: string;
  route: string;
  status_code: number;
  duration_ms: number;
  timestamp: string;
  stage_latencies?: Record<string, number>;
  rag_metadata?: Record<string, any>;
  error?: {
    code?: string;
    type?: string;
    message?: string;
  };
}


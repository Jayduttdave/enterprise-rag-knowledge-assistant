"""Latency distribution metrics: mean, median (P50), P95, and P99 percentiles."""

from typing import List, Optional
import numpy as np
from app.evaluation.schemas import LatencyMetrics


def aggregate_latency_distribution(
    total_latencies: List[float],
    retrieval_latencies: Optional[List[float]] = None,
    generation_latencies: Optional[List[float]] = None,
    verification_latencies: Optional[List[float]] = None,
) -> LatencyMetrics:
    """
    Calculate summary statistics across collected latency samples.
    """
    if not total_latencies:
        return LatencyMetrics()

    arr = np.array(total_latencies, dtype=float)
    mean_val = float(np.mean(arr))
    median_val = float(np.percentile(arr, 50))
    p95_val = float(np.percentile(arr, 95))
    p99_val = float(np.percentile(arr, 99))

    ret_mean = float(np.mean(retrieval_latencies)) if retrieval_latencies else 0.0
    gen_mean = float(np.mean(generation_latencies)) if generation_latencies else 0.0
    ver_mean = float(np.mean(verification_latencies)) if verification_latencies else 0.0

    return LatencyMetrics(
        mean_ms=round(mean_val, 2),
        median_ms=round(median_val, 2),
        p95_ms=round(p95_val, 2),
        p99_ms=round(p99_val, 2),
        retrieval_mean_ms=round(ret_mean, 2),
        generation_mean_ms=round(gen_mean, 2),
        verification_mean_ms=round(ver_mean, 2),
    )


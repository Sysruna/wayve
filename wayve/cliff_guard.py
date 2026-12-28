# SPDX-License-Identifier: Apache-2.0
"""Token-cliff hard cap & prompt KV-cache hit-rate SLO guard."""
from __future__ import annotations
from typing import Any

def evaluate_token_cliff_and_cache_slo(
    input_tokens: int,
    cache_hit_rate: float,
    cliff_limit: int = 90_000,
    slo_min: float = 0.85,
) -> dict[str, Any]:
    tokens = max(0, int(input_tokens))
    hit = max(0.0, min(1.0, float(cache_hit_rate)))
    actions: list[str] = []
    cliff_tripped = tokens >= cliff_limit
    slo_breached = hit < slo_min
    if cliff_tripped:
        actions.append("route_compact_or_batch")
    if slo_breached:
        actions.append("inspect_prefix_mutation_and_alert")
    return {
        "inputTokens": tokens,
        "cliffLimit": cliff_limit,
        "cliffTripped": cliff_tripped,
        "cacheHitRate": hit,
        "sloMin": slo_min,
        "cacheSloBreached": slo_breached,
        "actions": actions,
    }

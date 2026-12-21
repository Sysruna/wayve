"""Core WayveRouter: ToS-safe validation, safedok late binding, 429 failover, failure-hiding UX."""

from __future__ import annotations

import time
from typing import Any, Callable, Dict, List, Optional

from .adapters import TransportFn, UpstreamCallError, default_http_transport
from .errors import WayveError
from .policy import UpstreamSpec, redact_secrets
from .ranker import FrontierRanker
from .vault_bind import SafedokBinder


class WayveRouter:
    def __init__(
        self,
        specs: List[UpstreamSpec],
        *,
        binder: Optional[SafedokBinder] = None,
        transport: Optional[TransportFn] = None,
        hide_internal_failures: bool = True,
        max_cost_tokens: Optional[int] = None,
        clock: Callable[[], float] = time.time,
    ):
        self.ranker = FrontierRanker(specs, clock=clock)
        self.binder = binder or SafedokBinder()
        self.transport = transport or default_http_transport
        self.hide_internal_failures = hide_internal_failures
        self.max_cost_tokens = max_cost_tokens
        self.clock = clock

    def chat_completions(
        self,
        payload: Dict[str, Any],
        *,
        prefer_tier: Optional[str] = None,
        debug: bool = False,
    ) -> Dict[str, Any]:
        req_tokens = int(payload.get("max_tokens") or 0)
        if self.max_cost_tokens is not None and req_tokens > self.max_cost_tokens:
            raise WayveError(
                f"Requested max_tokens ({req_tokens}) exceeds circuit breaker cap ({self.max_cost_tokens})",
                status=402,
                code="cost_cap_exceeded",
                title="Cost Circuit Breaker",
            )

        candidates = self.ranker.rank(prefer_tier=prefer_tier, model_hint=str(payload.get("model") or "auto"))
        if not candidates:
            raise WayveError("No healthy upstream model is currently available.", 503, "no_upstream", "Service Unavailable")

        attempts: List[Dict[str, Any]] = []
        used_secrets: List[str] = []
        for spec in candidates:
            t0 = self.clock()
            api_key: Optional[str] = None
            try:
                api_key = self.binder.resolve(spec.key_ref)
                if api_key:
                    used_secrets.append(api_key)
                resp = self.transport(spec, payload, api_key)
                dt_ms = max(0.0, (self.clock() - t0) * 1000.0)
                self.ranker.mark_success(spec.name, latency_ms=dt_ms)
                out = dict(resp)
                # Failure-hiding UX policy: strip raw retry/429/fallback noise unless admin debug explicitly requested
                if debug or not self.hide_internal_failures:
                    out["wayve"] = {
                        "selectedModel": spec.model,
                        "upstream": spec.name,
                        "adapter": spec.adapter,
                        "fallbackAttempts": attempts,
                    }
                else:
                    out.pop("wayve", None)
                return out
            except UpstreamCallError as exc:
                self.ranker.mark_failure(spec.name, status_code=exc.status_code)
                attempts.append(
                    {
                        "upstream": spec.name,
                        "status": exc.status_code,
                        "detail": redact_secrets(str(exc), used_secrets),
                    }
                )
            except WayveError as exc:
                self.ranker.mark_failure(spec.name, status_code=exc.status)
                attempts.append(
                    {
                        "upstream": spec.name,
                        "status": exc.status,
                        "detail": redact_secrets(exc.detail, used_secrets),
                    }
                )
            finally:
                api_key = None

        msg = "All configured model routes are temporarily busy. Please try again shortly."
        if debug or not self.hide_internal_failures:
            msg = f"All upstreams failed ({len(attempts)} attempt(s)): {attempts}"
        raise WayveError(msg, status=503, code="all_upstreams_failed", title="Service Unavailable")

"""Core WayveRouter: ToS-safe validation, SAAR sticky-session cache affinity, 2-identical-error abort, safedok late binding."""

from __future__ import annotations

import inspect
import threading
import time
from collections import OrderedDict
from typing import Any, Callable, Dict, List, Optional, Tuple

from .adapters import TransportFn, UpstreamCallError, default_http_transport
from .context_mask import apply_pinned_observation_mask, canonicalize_prefix_payload
from .errors import WayveError
from .policy import UpstreamSpec, redact_secrets
from .ranker import FrontierRanker
from .vault_bind import SafedokBinder

DETERMINISTIC_CLIENT_STATUSES = frozenset({400, 401, 403, 404, 422})


class WayveRouter:
    def __init__(
        self,
        specs: List[UpstreamSpec],
        *,
        binder: Optional[SafedokBinder] = None,
        transport: Optional[TransportFn] = None,
        hide_internal_failures: bool = True,
        max_cost_tokens: Optional[int] = None,
        sticky_ttl_sec: float = 1800.0,
        max_sticky_sessions: int = 4096,
        clock: Callable[[], float] = time.time,
    ):
        self.ranker = FrontierRanker(specs, clock=clock)
        self.binder = binder or SafedokBinder()
        self.transport = transport or default_http_transport
        self._transport_accepts_headers = self._probe_transport_arity(self.transport)
        self.hide_internal_failures = hide_internal_failures
        self.max_cost_tokens = max_cost_tokens
        self.sticky_ttl_sec = sticky_ttl_sec
        self.max_sticky_sessions = max_sticky_sessions
        self.clock = clock
        self._lock = threading.Lock()
        self._session_affinity: "OrderedDict[str, Tuple[str, float]]" = OrderedDict()
        self._session_error_streak: "OrderedDict[str, Tuple[str, int]]" = OrderedDict()

    @staticmethod
    def _probe_transport_arity(fn: TransportFn) -> bool:
        try:
            sig = inspect.signature(fn)
            for p in sig.parameters.values():
                if p.kind in (inspect.Parameter.VAR_POSITIONAL, inspect.Parameter.VAR_KEYWORD):
                    return True
            return len(sig.parameters) >= 4
        except (TypeError, ValueError):
            return False

    def _get_sticky_upstream(self, session_id: Optional[str]) -> Optional[str]:
        if not session_id:
            return None
        now = self.clock()
        with self._lock:
            entry = self._session_affinity.get(session_id)
            if not entry:
                return None
            name, exp = entry
            if exp <= now:
                self._session_affinity.pop(session_id, None)
                return None
            self._session_affinity.move_to_end(session_id)
            return name

    def _set_sticky_upstream(self, session_id: Optional[str], upstream_name: Optional[str]) -> None:
        if not session_id:
            return
        now = self.clock()
        with self._lock:
            if upstream_name is None:
                self._session_affinity.pop(session_id, None)
                return
            self._session_affinity[session_id] = (upstream_name, now + self.sticky_ttl_sec)
            self._session_affinity.move_to_end(session_id)
            while len(self._session_affinity) > self.max_sticky_sessions:
                self._session_affinity.popitem(last=False)

    def _record_session_error_and_check_abort(self, session_id: Optional[str], err_sig: str) -> None:
        if not session_id:
            return
        with self._lock:
            prev = self._session_error_streak.get(session_id)
            if prev and prev[0] == err_sig:
                streak = prev[1] + 1
            else:
                streak = 1
            self._session_error_streak[session_id] = (err_sig, streak)
            self._session_error_streak.move_to_end(session_id)
            while len(self._session_error_streak) > self.max_sticky_sessions:
                self._session_error_streak.popitem(last=False)
            if streak >= 2:
                raise WayveError(
                    "Aborted after 2 consecutive identical errors in the same session (fail-closed loop guard).",
                    status=409,
                    code="consecutive_identical_error_abort",
                    title="Consecutive Identical Error Abort",
                    retryable=False,
                )

    def _clear_session_error_streak(self, session_id: Optional[str]) -> None:
        if not session_id:
            return
        with self._lock:
            self._session_error_streak.pop(session_id, None)

    def sticky_upstream_for(self, session_id: str) -> Optional[str]:
        return self._get_sticky_upstream(session_id)

    def chat_completions(
        self,
        payload: Dict[str, Any],
        *,
        prefer_tier: Optional[str] = None,
        allowed_models: Optional[List[str]] = None,
        session_id: Optional[str] = None,
        cache_headers: Optional[Dict[str, str]] = None,
        debug: bool = False,
    ) -> Dict[str, Any]:
        eff_session = (session_id or str(payload.get("session_id") or "")).strip() or None
        req_tokens = int(payload.get("max_tokens") or 0)
        if self.max_cost_tokens is not None and req_tokens > self.max_cost_tokens:
            raise WayveError(
                f"Requested max_tokens ({req_tokens}) exceeds circuit breaker cap ({self.max_cost_tokens})",
                status=402,
                code="cost_cap_exceeded",
                title="Cost Circuit Breaker",
                retryable=False,
            )

        candidates = self.ranker.rank(prefer_tier=prefer_tier, model_hint=str(payload.get("model") or "auto"))
        if allowed_models:
            allow_set = {str(m).strip() for m in allowed_models if str(m).strip()}
            candidates = [c for c in candidates if c.model in allow_set or c.name in allow_set]
        if not candidates:
            raise WayveError(
                "No healthy upstream model is currently available.",
                503,
                "no_upstream",
                "Service Unavailable",
                retryable=True,
                retry_after_sec=15,
            )

        # SAAR Sticky-Session Cache Affinity: keep session pinned to the same healthy upstream to preserve KV prefix cache
        pinned_name = self._get_sticky_upstream(eff_session)
        cache_affinity_hit = False
        if pinned_name:
            for idx, cand in enumerate(candidates):
                if cand.name == pinned_name and (prefer_tier is None or cand.tier == prefer_tier):
                    if idx > 0:
                        candidates = [cand] + candidates[:idx] + candidates[idx + 1 :]
                    cache_affinity_hit = True
                    break

        merged_headers = dict(cache_headers or {})
        if eff_session and "X-Session-Id" not in merged_headers:
            merged_headers["X-Session-Id"] = eff_session

        # KV-cache friendly turn-boundary observation masking & deterministic tool/schema key sorting
        eff_payload = canonicalize_prefix_payload(payload)
        mask_stats: Dict[str, int] = {"cutoff": 0, "maskedCount": 0, "savedChars": 0}
        if isinstance(eff_payload.get("messages"), list):
            masked_msgs, mask_stats = apply_pinned_observation_mask(eff_payload["messages"])
            if mask_stats["maskedCount"] > 0:
                eff_payload["messages"] = masked_msgs

        attempts: List[Dict[str, Any]] = []
        used_secrets: List[str] = []
        last_det_sig: Optional[str] = None

        for spec in candidates:
            t0 = self.clock()
            api_key: Optional[str] = None
            try:
                api_key = self.binder.resolve(spec.key_ref)
                if api_key:
                    used_secrets.append(api_key)
                if self._transport_accepts_headers:
                    resp = self.transport(spec, eff_payload, api_key, merged_headers)
                else:
                    resp = self.transport(spec, eff_payload, api_key)
                dt_ms = max(0.0, (self.clock() - t0) * 1000.0)
                self.ranker.mark_success(spec.name, latency_ms=dt_ms)
                self._set_sticky_upstream(eff_session, spec.name)
                self._clear_session_error_streak(eff_session)
                out = dict(resp)
                if debug or not self.hide_internal_failures:
                    out["wayve"] = {
                        "selectedModel": spec.model,
                        "upstream": spec.name,
                        "adapter": spec.adapter,
                        "stickyCacheAffinity": cache_affinity_hit and (spec.name == pinned_name),
                        "fallbackAttempts": attempts,
                        "cacheOptimization": mask_stats,
                    }
                else:
                    out.pop("wayve", None)
                return out
            except UpstreamCallError as exc:
                self.ranker.mark_failure(spec.name, status_code=exc.status_code)
                if pinned_name == spec.name:
                    self._set_sticky_upstream(eff_session, None)
                clean_detail = redact_secrets(str(exc), used_secrets)
                attempts.append({"upstream": spec.name, "status": exc.status_code, "detail": clean_detail})
                sig = f"{exc.status_code}:{clean_detail}"
                if exc.status_code in DETERMINISTIC_CLIENT_STATUSES:
                    if last_det_sig == sig:
                        self._record_session_error_and_check_abort(eff_session or "_inline", sig)
                        raise WayveError(
                            "Aborted after 2 consecutive identical deterministic upstream rejections.",
                            status=409,
                            code="consecutive_identical_error_abort",
                            title="Consecutive Identical Error Abort",
                            retryable=False,
                        )
                    last_det_sig = sig
            except WayveError as exc:
                self.ranker.mark_failure(spec.name, status_code=exc.status)
                if pinned_name == spec.name:
                    self._set_sticky_upstream(eff_session, None)
                clean_detail = redact_secrets(exc.detail, used_secrets)
                attempts.append({"upstream": spec.name, "status": exc.status, "detail": clean_detail})
                sig = f"{exc.status}:{exc.code}"
                if exc.status in DETERMINISTIC_CLIENT_STATUSES:
                    if last_det_sig == sig:
                        raise WayveError(
                            "Aborted after 2 consecutive identical policy/validation errors.",
                            status=409,
                            code="consecutive_identical_error_abort",
                            title="Consecutive Identical Error Abort",
                            retryable=False,
                        )
                    last_det_sig = sig
            finally:
                api_key = None

        summary_sig = "|".join(f"{a['status']}" for a in attempts) or "503"
        self._record_session_error_and_check_abort(eff_session, f"all_failed:{summary_sig}")

        msg = "All configured model routes are temporarily busy. Please try again shortly."
        if debug or not self.hide_internal_failures:
            msg = f"All upstreams failed ({len(attempts)} attempt(s)): {attempts}"
        raise WayveError(
            msg,
            status=503,
            code="all_upstreams_failed",
            title="Service Unavailable",
            retryable=True,
            retry_after_sec=10,
        )

"""Frontier ranker with cooldown circuit breakers and key-ref rotation."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

from .policy import UpstreamSpec, validate_tos_safe


@dataclass
class EndpointState:
    spec: UpstreamSpec
    healthy: bool = True
    cooldown_until: float = 0.0
    failures: int = 0
    successes: int = 0
    ema_latency_ms: float = 500.0


class FrontierRanker:
    def __init__(self, specs: List[UpstreamSpec], *, clock: Callable[[], float] = time.time):
        self.clock = clock
        self._states: Dict[str, EndpointState] = {}
        for s in specs:
            validate_tos_safe(s)
            self._states[s.name] = EndpointState(spec=s, ema_latency_ms=s.latency_ms)

    def score(self, st: EndpointState) -> float:
        tier_bonus = {"free": 0.12, "local": 0.10, "byok": 0.0}.get(st.spec.tier, 0.0)
        latency_penalty = min(st.ema_latency_ms / 10000.0, 0.25)
        reliability_bonus = 0.05 if st.failures == 0 else -min(st.failures * 0.05, 0.30)
        return round(st.spec.quality_score + tier_bonus + reliability_bonus - latency_penalty, 4)

    def rank(self, *, prefer_tier: Optional[str] = None, model_hint: Optional[str] = None) -> List[UpstreamSpec]:
        now = self.clock()
        avail = [st for st in self._states.values() if st.healthy and st.cooldown_until <= now]
        if model_hint and model_hint != "auto":
            exact = [st for st in avail if st.spec.model == model_hint or st.spec.name == model_hint]
            if exact:
                avail = exact
        avail.sort(
            key=lambda st: (
                1 if (prefer_tier and st.spec.tier == prefer_tier) else 0,
                self.score(st),
            ),
            reverse=True,
        )
        return [st.spec for st in avail]

    def mark_failure(self, name: str, *, status_code: int = 500, cooldown_seconds: Optional[float] = None) -> None:
        st = self._states.get(name)
        if not st:
            return
        st.failures += 1
        base_cd = 60.0 if status_code == 429 else 30.0
        cd = cooldown_seconds if cooldown_seconds is not None else min(base_cd * st.failures, 300.0)
        st.cooldown_until = self.clock() + cd

    def mark_success(self, name: str, *, latency_ms: float) -> None:
        st = self._states.get(name)
        if not st:
            return
        st.failures = 0
        st.successes += 1
        st.cooldown_until = 0.0
        st.ema_latency_ms = round((st.ema_latency_ms * 0.7) + (latency_ms * 0.3), 1)

    def snapshot(self) -> Dict[str, object]:
        now = self.clock()
        items = []
        for st in self._states.values():
            items.append(
                {
                    "name": st.spec.name,
                    "adapter": st.spec.adapter,
                    "model": st.spec.model,
                    "tier": st.spec.tier,
                    "score": self.score(st),
                    "coolingDown": st.cooldown_until > now,
                    "failures": st.failures,
                    "emaLatencyMs": st.ema_latency_ms,
                }
            )
        items.sort(key=lambda x: float(x["score"]), reverse=True)
        return {"ok": any(not x["coolingDown"] for x in items), "endpoints": items}

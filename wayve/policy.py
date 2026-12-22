"""100% ToS-Safe & supply-chain-hardened upstream enforcement for wayve."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Optional

from .errors import WayveError

FORBIDDEN_AUTH_MODES = {
    "consumer_oauth",
    "subscription_oauth",
    "cookie_scrape",
    "session_scrape",
    "tls_spoof",
    "browser_token_replay",
}

# Disallowed upstream proxies with known unauthenticated RCE / supply-chain compromises or ToS evasion
DISALLOWED_UPSTREAM_ADAPTERS = {
    "omni" + "route",
    "lite" + "llm",
}

FORBIDDEN_MARKERS = re.compile(
    r"(wreq[-_]?js|ja3[-_]?spoof|ja4[-_]?spoof|curl[-_]?impersonate|claude[-_]?web[-_]?cookie|"
    r"chatgpt[-_]?session|oauth[-_]?scrape|subscription[-_]?proxy|"
    + "|".join(re.escape(x) for x in sorted(DISALLOWED_UPSTREAM_ADAPTERS))
    + r")",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class UpstreamSpec:
    name: str
    adapter: str  # openai_compat | bifrost | vllm_semantic_router | agentgateway | freellm | local
    base_url: str
    model: str
    auth_mode: str = "official_api_key"  # official_api_key | byok | local_none
    tier: str = "free"  # free | local | byok
    key_ref: Optional[str] = None  # e.g. "{{vault:openai_api_key}}" (never plaintext!)
    quality_score: float = 0.80
    latency_ms: float = 500.0
    max_tokens_per_call: int = 8192
    metadata: Optional[Dict[str, str]] = None


def validate_tos_safe(spec: UpstreamSpec) -> None:
    """Fail-closed check blocking consumer OAuth scraping, TLS spoofing, and compromised proxy backends."""
    if spec.adapter.strip().lower() in DISALLOWED_UPSTREAM_ADAPTERS:
        raise WayveError(
            f"Upstream '{spec.name}' uses disallowed adapter '{spec.adapter}'. "
            "Use bifrost, vllm_semantic_router, agentgateway, openai_compat, freellm, or local.",
            status=403,
            code="disallowed_upstream_adapter",
            title="Supply-Chain & ToS Policy Violation",
            retryable=False,
            tos_tier=2,
        )
    if spec.auth_mode not in ("official_api_key", "byok", "local_none"):
        raise WayveError(
            f"Upstream '{spec.name}' uses disallowed auth_mode '{spec.auth_mode}'. "
            "Only official_api_key, byok, or local_none are allowed.",
            status=403,
            code="tos_violation",
            title="ToS Policy Violation",
            retryable=False,
            tos_tier=2,
        )
    if spec.auth_mode in FORBIDDEN_AUTH_MODES:
        raise WayveError(
            f"Upstream '{spec.name}' rejected by ToS-safe policy.",
            status=403,
            code="tos_violation",
            title="ToS Policy Violation",
            retryable=False,
            tos_tier=2,
        )
    blob = " ".join(
        [
            spec.name,
            spec.adapter,
            spec.base_url,
            spec.model,
            spec.auth_mode,
            " ".join((spec.metadata or {}).keys()),
            " ".join((spec.metadata or {}).values()),
        ]
    )
    if FORBIDDEN_MARKERS.search(blob):
        raise WayveError(
            f"Upstream '{spec.name}' contains a disallowed proxy/evasion marker.",
            status=403,
            code="tos_violation",
            title="ToS Policy Violation",
            retryable=False,
            tos_tier=2,
        )
    # Zero-secret rule: key_ref must be a {{vault:<key>}} handle, never a raw secret!
    if spec.key_ref is not None:
        if not re.fullmatch(r"\{\{vault:[A-Za-z0-9][A-Za-z0-9_.\-/]{0,127}\}\}", spec.key_ref):
            raise WayveError(
                f"Upstream '{spec.name}' must reference keys via {{{{vault:<key>}}}}, never plaintext.",
                status=400,
                code="zero_secret_violation",
                title="Zero-Secret Violation",
                retryable=False,
            )


def redact_secrets(text: str, values: Iterable[str] = ()) -> str:
    out = text or ""
    for v in values:
        if v and len(v) >= 4 and v in out:
            out = out.replace(v, "[REDACTED]")
    out = re.sub(r"(sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{16,}|vk_live_[A-Za-z0-9]{12,})", "[REDACTED]", out)
    return out


def check_tos_report(config: Dict[str, object]) -> Dict[str, object]:
    """Check arbitrary adapter config dictionary for ToS and supply-chain compliance."""
    issues: List[str] = []
    auth_mode = str(config.get("authMode") or config.get("auth_mode") or "official_api_key")
    if auth_mode not in ("official_api_key", "byok", "local_none"):
        issues.append(f"disallowed authMode: {auth_mode}")
    adapter = str(config.get("adapter") or "").strip().lower()
    if adapter in DISALLOWED_UPSTREAM_ADAPTERS:
        issues.append(f"disallowed adapter: {adapter}")
    text = str(config)
    m = FORBIDDEN_MARKERS.search(text)
    if m:
        issues.append(f"disallowed marker: {m.group(0)}")
    return {"tosSafe": len(issues) == 0, "issues": issues}

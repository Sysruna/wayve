"""Pluggable upstream data-plane adapters (Bifrost, vLLM Semantic Router, agentgateway, Official BYOK, Local)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

from . import __version__
from .errors import WayveError
from .policy import UpstreamSpec

SUPPORTED_ADAPTERS = {
    "openai_compat",
    "bifrost",
    "vllm_semantic_router",
    "agentgateway",
    "freellm",
    "local",
}

CACHE_PASSTHROUGH_HEADERS = (
    "anthropic-beta",
    "x-session-id",
    "x-prompt-cache-key",
    "traceparent",
)


class UpstreamCallError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


TransportFn = Callable[..., Dict[str, Any]]


def default_http_transport(
    spec: UpstreamSpec,
    payload: Dict[str, Any],
    api_key: Optional[str],
    cache_headers: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Send OpenAI-compatible POST /chat/completions request with KV prompt-cache affinity headers."""
    if spec.adapter not in SUPPORTED_ADAPTERS:
        raise WayveError(f"Unsupported adapter: {spec.adapter}", 400, "invalid_adapter", retryable=False)
    url = spec.base_url.rstrip("/") + "/chat/completions"
    out_payload = dict(payload)
    out_payload.pop("session_id", None)
    out_payload["model"] = spec.model
    headers = {"Content-Type": "application/json", "User-Agent": f"wayve/{__version__}"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if cache_headers:
        for hk, hv in cache_headers.items():
            if hv and hk.lower() in CACHE_PASSTHROUGH_HEADERS:
                headers[hk] = str(hv)
    req = urllib.request.Request(url, data=json.dumps(out_payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise UpstreamCallError(int(exc.code), f"Upstream HTTP {exc.code}") from exc
    except Exception as exc:
        raise UpstreamCallError(502, "Upstream connection error") from exc

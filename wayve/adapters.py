"""Pluggable upstream router adapters (official BYOK/local, LiteLLM, OmniRoute, FreeLLM)."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional

from .errors import WayveError
from .policy import UpstreamSpec

SUPPORTED_ADAPTERS = {"openai_compat", "litellm", "omniroute", "freellm", "local"}


class UpstreamCallError(Exception):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


TransportFn = Callable[[UpstreamSpec, Dict[str, Any], Optional[str]], Dict[str, Any]]


def default_http_transport(spec: UpstreamSpec, payload: Dict[str, Any], api_key: Optional[str]) -> Dict[str, Any]:
    """Send OpenAI-compatible POST /chat/completions request to any supported upstream adapter."""
    if spec.adapter not in SUPPORTED_ADAPTERS:
        raise WayveError(f"Unsupported adapter: {spec.adapter}", 400, "invalid_adapter")
    url = spec.base_url.rstrip("/") + "/chat/completions"
    out_payload = dict(payload)
    out_payload["model"] = spec.model
    headers = {"Content-Type": "application/json", "User-Agent": "wayve/0.1.0"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, data=json.dumps(out_payload).encode("utf-8"), headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise UpstreamCallError(int(exc.code), f"Upstream HTTP {exc.code}") from exc
    except Exception as exc:
        raise UpstreamCallError(502, "Upstream connection error") from exc

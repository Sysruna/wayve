"""KV-cache safe pinned turn-boundary observation masking & deterministic prefix canonicalization."""

from __future__ import annotations

import copy
import re
from typing import Any, Dict, List, Tuple

DEFAULT_MASK_AFTER = 10
DEFAULT_MASK_MIN_CHARS = 500
MASK_PREFIX = "[older tool observation masked:"

_ERROR_SIGNAL_RE = re.compile(
    r'("ok"\s*:\s*false|"error"\s*:|EXIT_CODE|LOOP_BREAKER|SYNTAX_OR_IO_ERROR|WAITING_HITL|TIMEOUT|실패|오류)',
    re.IGNORECASE,
)


def compute_pinned_cutoff(tool_message_count: int, mask_after: int = DEFAULT_MASK_AFTER) -> int:
    """Compute observation masking cutoff once at turn boundary (never mid-turn)."""
    return max(0, int(tool_message_count or 0) - max(0, int(mask_after)))


def is_error_tool_content(content: str) -> bool:
    return bool(_ERROR_SIGNAL_RE.search(str(content or "")[:600]))


def apply_pinned_observation_mask(
    messages: List[Dict[str, Any]],
    *,
    mask_after: int = DEFAULT_MASK_AFTER,
    mask_min_chars: int = DEFAULT_MASK_MIN_CHARS,
) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Pure turn-boundary masking: hide old large non-error tool outputs; preserve errors, short, and recent."""
    if not isinstance(messages, list) or not messages:
        return messages, {"cutoff": 0, "maskedCount": 0, "savedChars": 0}
    tool_count = sum(1 for m in messages if isinstance(m, dict) and m.get("role") == "tool")
    cutoff = compute_pinned_cutoff(tool_count, mask_after)
    if cutoff <= 0:
        return messages, {"cutoff": 0, "maskedCount": 0, "savedChars": 0}

    tool_idx = 0
    masked = 0
    saved = 0
    out: List[Dict[str, Any]] = []
    for m in messages:
        if not isinstance(m, dict) or m.get("role") != "tool":
            out.append(m)
            continue
        cur = tool_idx
        tool_idx += 1
        raw = m.get("content")
        if cur >= cutoff or not isinstance(raw, str) or len(raw) < mask_min_chars:
            out.append(m)
            continue
        if raw.startswith(MASK_PREFIX) or is_error_tool_content(raw):
            out.append(m)
            continue
        tname = str(m.get("name") or "tool")
        stub = f"{MASK_PREFIX} {tname} ({len(raw)} chars, clean prior output)]"
        nm = dict(m)
        nm["content"] = stub
        out.append(nm)
        masked += 1
        saved += max(0, len(raw) - len(stub))
    return out, {"cutoff": cutoff, "maskedCount": masked, "savedChars": saved}


def _sort_recursive(val: Any) -> Any:
    if isinstance(val, list):
        return [_sort_recursive(x) for x in val]
    if isinstance(val, dict):
        return {k: _sort_recursive(val[k]) for k in sorted(val.keys())}
    return val


def canonicalize_prefix_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically sort keys in static tool/schema sections to maximize KV-cache prefix reuse."""
    out = dict(payload)
    for key in ("tools", "tool_choice", "response_format"):
        if key in out and out[key] is not None:
            out[key] = _sort_recursive(copy.deepcopy(out[key]))
    return out

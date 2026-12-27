# SPDX-License-Identifier: Apache-2.0
"""Deterministic token & schema compactor (caveman-inspired, zero external deps).

Trims redundant prose whitespace and verbose optional metadata inside tool
schemas while preserving fenced code blocks and JSON semantics identically.
"""
from __future__ import annotations

import json
import re
from typing import Any

_FENCE_RE = re.compile(r"(```[\s\S]*?```)")
_MULTI_SPACE_RE = re.compile(r"[ \t]{2,}")
_MULTI_NL_RE = re.compile(r"\n{3,}")
_DROP_SCHEMA_KEYS = frozenset({"examples", "$comment"})


def _compact_prose(text: str) -> str:
    if not text:
        return text
    parts = _FENCE_RE.split(text)
    out: list[str] = []
    for i, seg in enumerate(parts):
        if i % 2 == 1:
            out.append(seg)
            continue
        lines = [_MULTI_SPACE_RE.sub(" ", ln).strip() for ln in seg.replace("\r\n", "\n").split("\n")]
        joined = _MULTI_NL_RE.sub("\n\n", "\n".join(lines)).strip()
        out.append(joined)
    return "\n".join(p for p in out if p)


def _compact_schema(obj: Any, *, max_desc: int = 160) -> Any:
    if isinstance(obj, dict):
        cleaned: dict[str, Any] = {}
        for k in sorted(obj.keys()):
            if k in _DROP_SCHEMA_KEYS:
                continue
            v = obj[k]
            if k == "description" and isinstance(v, str):
                s = _MULTI_SPACE_RE.sub(" ", v.replace("\r\n", "\n").replace("\n", " ")).strip()
                if not s:
                    continue
                if len(s) > max_desc:
                    s = s[: max_desc - 3].rstrip() + "..."
                cleaned[k] = s
            else:
                cleaned[k] = _compact_schema(v, max_desc=max_desc)
        return cleaned
    if isinstance(obj, list):
        return [_compact_schema(x, max_desc=max_desc) for x in obj]
    return obj


def compact_payload(
    *,
    messages: list[dict[str, Any]] | None = None,
    tools: list[dict[str, Any]] | None = None,
    max_desc: int = 160,
) -> dict[str, Any]:
    msgs_in = list(messages or [])
    tools_in = list(tools or [])
    before_json = json.dumps({"messages": msgs_in, "tools": tools_in}, ensure_ascii=False)

    msgs_out: list[dict[str, Any]] = []
    for m in msgs_in:
        if not isinstance(m, dict):
            continue
        item = dict(m)
        if isinstance(item.get("content"), str):
            item["content"] = _compact_prose(item["content"])
        msgs_out.append(item)

    tools_out = _compact_schema(tools_in, max_desc=max(40, min(600, int(max_desc))))
    after_json = json.dumps({"messages": msgs_out, "tools": tools_out}, ensure_ascii=False, separators=(",", ":"))
    chars_before = len(before_json)
    chars_after = len(after_json)
    saved = max(0, chars_before - chars_after)
    return {
        "messages": msgs_out,
        "tools": tools_out,
        "stats": {
            "charsBefore": chars_before,
            "charsAfter": chars_after,
            "charsSaved": saved,
            "estimatedTokensSaved": saved // 4,
            "savingsPct": round((saved / chars_before) * 100, 1) if chars_before else 0.0,
        },
    }

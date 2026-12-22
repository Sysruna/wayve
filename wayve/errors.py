"""RFC 9457 Problem Details error type for wayve (v0.2.2 problem.schema.json conformant)."""

from __future__ import annotations

import uuid
from typing import Any, Dict, Optional


class WayveError(Exception):
    def __init__(
        self,
        detail: str,
        status: int = 400,
        code: str = "bad_request",
        title: str = "Request Error",
        *,
        retryable: Optional[bool] = None,
        trace_id: Optional[str] = None,
        retry_after_sec: Optional[int] = None,
        tos_tier: Optional[int] = None,
        alternative_api_urn: Optional[str] = None,
    ):
        super().__init__(detail)
        self.detail = detail
        self.status = status
        self.code = code
        self.title = title
        self.retryable = (status in (429, 502, 503, 504)) if retryable is None else bool(retryable)
        self.trace_id = trace_id or f"tr_{uuid.uuid4().hex[:16]}"
        self.retry_after_sec = retry_after_sec
        self.tos_tier = tos_tier
        self.alternative_api_urn = alternative_api_urn

    def to_problem(self, instance: str = "") -> Dict[str, Any]:
        body: Dict[str, Any] = {
            "type": f"https://schemas.sysruna.com/errors/{self.code}",
            "title": self.title,
            "status": self.status,
            "detail": self.detail,
            "retryable": self.retryable,
            "trace_id": self.trace_id,
            "code": self.code,
        }
        if instance:
            body["instance"] = instance
        if self.retry_after_sec is not None:
            body["retry_after_sec"] = int(self.retry_after_sec)
        if self.tos_tier is not None:
            body["tos_tier"] = int(self.tos_tier)
        if self.alternative_api_urn:
            body["alternative_api_urn"] = self.alternative_api_urn
        return body

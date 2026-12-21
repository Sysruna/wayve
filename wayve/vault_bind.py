"""Zero-secret {{vault:<key>}} late binding against Sysruna/safedok."""

from __future__ import annotations

import json
import re
import urllib.request
from typing import Callable, Optional

from .errors import WayveError

REF_RE = re.compile(r"^\{\{vault:([A-Za-z0-9][A-Za-z0-9_.\-/]{0,127})\}\}$")


class SafedokBinder:
    """Resolves {{vault:<key>}} handles strictly in memory at outbound call time."""

    def __init__(
        self,
        *,
        safedok_url: Optional[str] = None,
        bearer_token: Optional[str] = None,
        resolver: Optional[Callable[[str], str]] = None,
    ):
        self.safedok_url = (safedok_url or "").rstrip("/") or None
        self.bearer_token = bearer_token
        self.resolver = resolver

    def extract_key(self, key_ref: str) -> str:
        m = REF_RE.match((key_ref or "").strip())
        if not m:
            raise WayveError("Invalid vault key handle format", 400, "zero_secret_violation", "Zero-Secret Violation")
        return m.group(1)

    def resolve(self, key_ref: Optional[str]) -> Optional[str]:
        if not key_ref:
            return None
        vault_key = self.extract_key(key_ref)
        if self.resolver is not None:
            val = self.resolver(vault_key)
            if not val:
                raise WayveError(f"Vault key '{vault_key}' unavailable", 502, "vault_error", "Vault Error")
            return val
        if not self.safedok_url:
            raise WayveError(
                "safedok backend not configured for late key binding",
                503,
                "vault_unconfigured",
                "Vault Unconfigured",
            )
        headers = {"Content-Type": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
        req = urllib.request.Request(
            f"{self.safedok_url}/v1/secrets/{vault_key}/reveal",
            data=b"{}",
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return str(data["value"])
        except Exception as exc:
            raise WayveError("Failed to resolve key handle from safedok", 502, "vault_error", "Vault Error") from exc

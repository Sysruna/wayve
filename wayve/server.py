"""HTTP API server for wayve (OpenAI-compatible + MCP 2026-07-28 + SAAR cache affinity + v0.2.2 problem+json)."""

from __future__ import annotations

import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Tuple

from . import __version__
from .adapters import SUPPORTED_ADAPTERS
from .errors import WayveError
from .compact import compact_payload
from .mcp_server import WayveMCPServer
from .policy import check_tos_report
from .router import WayveRouter


def build_manifest() -> Dict[str, Any]:
    return {
        "name": "wayve",
        "service_urn": f"urn:x-sysruna:adapter:sysruna/wayve@{__version__}",
        "version": __version__,
        "contracts_version": "0.2.2",
        "mcp_protocol_version": "2026-07-28",
        "status": "public",
        "layer": "routing",
        "repository": "https://github.com/Sysruna/wayve",
        "license": "Apache-2.0",
        "summary": "ToS-safe, zero-secret LLM policy, SAAR sticky cache-affinity & cost shim in front of Bifrost, vLLM Semantic Router, agentgateway, BYOK, and local runtimes.",
        "supportedAdapters": sorted(SUPPORTED_ADAPTERS),
        "interfaces": ["http", "mcp"],
        "healthPath": "/health",
        "mcpEndpoint": "/mcp",
        "authModes": ["bearer", "ufq-id", "oauth2.1"],
        "mcpTools": ["wayve_status", "wayve_list_models", "wayve_select_model", "wayve_check_tos"],
    }


class _WayveServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        addr: Tuple[str, int],
        handler_cls,
        router: WayveRouter,
        *,
        api_token: Optional[str] = None,
        ufq_verifier: Optional[Callable[[str, str], bool]] = None,
    ):
        self.router = router
        self.mcp = WayveMCPServer(router)
        self.api_token = api_token
        self.ufq_verifier = ufq_verifier
        super().__init__(addr, handler_cls)


class WayveHandler(BaseHTTPRequestHandler):
    server: _WayveServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _base_url(self) -> str:
        proto = (self.headers.get("X-Forwarded-Proto") or "http").split(",", 1)[0].strip()
        host = (self.headers.get("Host") or "localhost").strip()
        return f"{proto}://{host}"

    def _send(
        self,
        status: int,
        obj: Dict[str, Any],
        content_type: str = "application/json; charset=utf-8",
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        raw = json.dumps(obj, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for hk, hv in (extra_headers or {}).items():
            self.send_header(hk, hv)
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        if n > 1_048_576:
            raise WayveError("Payload too large", 413, "payload_too_large", "Payload Too Large", retryable=False)
        try:
            obj = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception as exc:
            raise WayveError("Invalid JSON body", 400, "invalid_json", "Bad Request", retryable=False) from exc
        if not isinstance(obj, dict):
            raise WayveError("JSON body must be an object", 400, "invalid_json", "Bad Request", retryable=False)
        return obj

    def _check_auth(self) -> None:
        ufq_id = (self.headers.get("X-UFQ-ID") or "").strip()
        ufq_sess = (self.headers.get("X-UFQ-Session") or "").strip()
        if ufq_id or ufq_sess:
            if self.server.ufq_verifier and self.server.ufq_verifier(ufq_sess, ufq_id):
                return
            raise WayveError("Invalid UFQ-ID session", 401, "unauthorized", "Unauthorized", retryable=False)
        if self.server.api_token:
            auth = (self.headers.get("Authorization") or "").strip()
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not hmac.compare_digest(tok, self.server.api_token):
                raise WayveError("Authentication required", 401, "unauthorized", "Unauthorized", retryable=False)

    def _dispatch(self, method: str) -> None:
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        try:
            if method == "GET" and path in ("/health", "/healthz"):
                self._send(200, {"ok": True, "service": "wayve", "version": __version__, "contractsVersion": "0.2.2"})
                return
            if method == "GET" and path in ("/ready", "/readyz"):
                self._send(200, {"ok": True, "ready": True, "service": "wayve", "version": __version__})
                return
            if method == "GET" and path == "/.well-known/sysruna-service.json":
                self._send(200, build_manifest())
                return
            if method == "GET" and path == "/.well-known/oauth-protected-resource":
                base_u = self._base_url()
                self._send(
                    200,
                    {
                        "resource": base_u,
                        "bearer_methods_supported": ["header"],
                        "scopes_supported": ["wayve:route", "wayve:read"],
                        "mcp_protocol_version": "2026-07-28",
                        "resource_documentation": "https://github.com/Sysruna/wayve",
                    },
                )
                return
            if method == "POST" and path == "/mcp":
                body = self._read_json()
                # Stateless server/discover is unauthenticated per MCP 2026-07-28 discovery-first rule
                if body.get("method") != "server/discover":
                    self._check_auth()
                resp = self.server.mcp.handle_message(body)
                self._send(200, resp or {"jsonrpc": "2.0", "result": None})
                return
            if method == "GET" and path == "/v1/models":
                self._check_auth()
                snap = self.server.router.ranker.snapshot()
                models = [
                    {"id": e["model"], "object": "model", "owned_by": e["adapter"], "wayve_score": e["score"]}
                    for e in snap["endpoints"]  # type: ignore[index]
                ]
                self._send(200, {"object": "list", "data": models})
                return
            if method == "POST" and path == "/v1/tos/check":
                self._check_auth()
                self._send(200, check_tos_report(self._read_json()))
                return
            if method == "POST" and path == "/v1/chat/completions":
                self._check_auth()
                body = self._read_json()
                debug = self.headers.get("X-Wayve-Debug") == "1"
                session_id = (self.headers.get("X-Session-Id") or "").strip() or None
                cache_headers: Dict[str, str] = {}
                for hname in ("anthropic-beta", "X-Session-Id", "X-Prompt-Cache-Key", "traceparent"):
                    hv = (self.headers.get(hname) or "").strip()
                    if hv:
                        cache_headers[hname] = hv
                resp = self.server.router.chat_completions(
                    body,
                    session_id=session_id,
                    cache_headers=cache_headers or None,
                    debug=debug,
                )
                self._send(200, resp)
                return
            if method == "POST" and path == "/v1/optimize/compact":
                body = self._read_json()
                self._send(200, compact_payload(
                    messages=body.get("messages") if isinstance(body.get("messages"), list) else [],
                    tools=body.get("tools") if isinstance(body.get("tools"), list) else [],
                    max_desc=int(body.get("maxDesc") or 160),
                ))
                return
            raise WayveError("Not found", 404, "not_found", "Not Found", retryable=False)
        except WayveError as exc:
            extra = {"WWW-Authenticate": 'Bearer realm="wayve"'} if exc.status == 401 else None
            self._send(exc.status, exc.to_problem(path), content_type="application/problem+json; charset=utf-8", extra_headers=extra)
        except Exception:
            err = WayveError("Internal server error", 500, "internal_error", "Internal Server Error", retryable=True)
            self._send(500, err.to_problem(path), content_type="application/problem+json; charset=utf-8")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")


def create_server(router: WayveRouter, host: str = "127.0.0.1", port: int = 8791, **kwargs: Any) -> _WayveServer:
    return _WayveServer((host, port), WayveHandler, router, **kwargs)

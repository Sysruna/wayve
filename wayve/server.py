"""HTTP API server for wayve (OpenAI-compatible + EreOn manifest + RFC 9457)."""

from __future__ import annotations

import hmac
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional, Tuple

from . import __version__
from .errors import WayveError
from .policy import check_tos_report
from .router import WayveRouter


def build_manifest() -> Dict[str, Any]:
    return {
        "name": "wayve",
        "version": __version__,
        "status": "public",
        "layer": "routing",
        "repository": "https://github.com/Sysruna/wayve",
        "license": "Apache-2.0",
        "summary": "ToS-safe, zero-secret LLM router adapter with safedok late binding and pluggable upstreams.",
        "interfaces": ["http", "mcp"],
        "healthPath": "/health",
        "authModes": ["bearer", "ufq-id"],
        "mcpTools": ["wayve_status", "wayve_list_models", "wayve_select_model", "wayve_check_tos"],
    }


class _WayveServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr: Tuple[str, int], handler_cls, router: WayveRouter, *, api_token: Optional[str] = None, ufq_verifier: Optional[Callable[[str, str], bool]] = None):
        self.router = router
        self.api_token = api_token
        self.ufq_verifier = ufq_verifier
        super().__init__(addr, handler_cls)


class WayveHandler(BaseHTTPRequestHandler):
    server: _WayveServer

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send(self, status: int, obj: Dict[str, Any], content_type: str = "application/json; charset=utf-8") -> None:
        raw = json.dumps(obj, ensure_ascii=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _read_json(self) -> Dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        if n > 1_048_576:
            raise WayveError("Payload too large", 413, "payload_too_large", "Payload Too Large")
        try:
            obj = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception as exc:
            raise WayveError("Invalid JSON body", 400, "invalid_json", "Bad Request") from exc
        if not isinstance(obj, dict):
            raise WayveError("JSON body must be an object", 400, "invalid_json", "Bad Request")
        return obj

    def _check_auth(self) -> None:
        ufq_id = (self.headers.get("X-UFQ-ID") or "").strip()
        ufq_sess = (self.headers.get("X-UFQ-Session") or "").strip()
        if ufq_id or ufq_sess:
            if self.server.ufq_verifier and self.server.ufq_verifier(ufq_sess, ufq_id):
                return
            raise WayveError("Invalid UFQ-ID session", 401, "unauthorized", "Unauthorized")
        if self.server.api_token:
            auth = (self.headers.get("Authorization") or "").strip()
            tok = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
            if not hmac.compare_digest(tok, self.server.api_token):
                raise WayveError("Authentication required", 401, "unauthorized", "Unauthorized")

    def _dispatch(self, method: str) -> None:
        path = self.path.split("?", 1)[0].rstrip("/") or "/"
        try:
            if method == "GET" and path == "/health":
                self._send(200, {"ok": True, "service": "wayve", "version": __version__})
                return
            if method == "GET" and path == "/.well-known/sysruna-service.json":
                self._send(200, build_manifest())
                return
            if method == "GET" and path == "/v1/models":
                self._check_auth()
                snap = self.server.router.ranker.snapshot()
                models = [{"id": e["model"], "object": "model", "owned_by": e["adapter"], "wayve_score": e["score"]} for e in snap["endpoints"]]  # type: ignore[index]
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
                resp = self.server.router.chat_completions(body, debug=debug)
                self._send(200, resp)
                return
            raise WayveError("Not found", 404, "not_found", "Not Found")
        except WayveError as exc:
            self._send(exc.status, exc.to_problem(path), content_type="application/problem+json; charset=utf-8")
        except Exception:
            err = WayveError("Internal server error", 500, "internal_error", "Internal Server Error")
            self._send(500, err.to_problem(path), content_type="application/problem+json; charset=utf-8")

    def do_GET(self) -> None:
        self._dispatch("GET")

    def do_POST(self) -> None:
        self._dispatch("POST")


def create_server(router: WayveRouter, host: str = "127.0.0.1", port: int = 8791, **kwargs: Any) -> _WayveServer:
    return _WayveServer((host, port), WayveHandler, router, **kwargs)

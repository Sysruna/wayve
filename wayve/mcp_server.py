"""Stateless MCP 2026-07-28 + stdio JSON-RPC 2.0 server for wayve."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, TextIO

from . import __version__
from .adapters import SUPPORTED_ADAPTERS
from .policy import check_tos_report
from .router import WayveRouter

MCP_PROTOCOL_VERSION = "2026-07-28"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "wayve_status",
        "description": "Return router health, SAAR sticky cache-affinity support, and endpoint scores.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "wayve_list_models",
        "description": "List ToS-safe routed models ranked by quality and latency.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "wayve_select_model",
        "description": "Select the best healthy upstream model for a preferred tier or sticky session.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {
                "preferTier": {"type": "string", "enum": ["free", "local", "byok"]},
                "sessionId": {"type": "string"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "wayve_check_tos",
        "description": "Verify whether an upstream config complies with ToS-safe and supply-chain rules.",
        "annotations": {"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
        "inputSchema": {
            "type": "object",
            "properties": {"config": {"type": "object"}},
            "required": ["config"],
            "additionalProperties": False,
        },
    },
]


class WayveMCPServer:
    def __init__(self, router: WayveRouter):
        self.router = router

    def discover_payload(self) -> Dict[str, Any]:
        return {
            "protocolVersion": MCP_PROTOCOL_VERSION,
            "stateless": True,
            "contractsVersion": "0.2.2",
            "serverInfo": {
                "name": "wayve",
                "version": __version__,
                "serviceUrn": f"urn:x-sysruna:adapter:sysruna/wayve@{__version__}",
            },
            "supportedAdapters": sorted(SUPPORTED_ADAPTERS),
            "capabilities": {"tools": {"listChanged": False}, "statelessDiscovery": True},
            "oauthProtectedResource": "/.well-known/oauth-protected-resource",
            "tools": TOOLS,
        }

    def handle_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "notifications/initialized":
            return None
        if method == "server/discover":
            return {"jsonrpc": "2.0", "id": mid, "result": self.discover_payload()}
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": mid,
                "result": {
                    "protocolVersion": MCP_PROTOCOL_VERSION,
                    "serverInfo": {"name": "wayve", "version": __version__},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            if name in ("wayve_status", "wayve_list_models"):
                res = self.router.ranker.snapshot()
            elif name == "wayve_select_model":
                sid = args.get("sessionId")
                sticky = self.router.sticky_upstream_for(str(sid)) if sid else None
                cands = self.router.ranker.rank(prefer_tier=args.get("preferTier"))
                chosen = next((c for c in cands if c.name == sticky), cands[0] if cands else None)
                res = {
                    "selected": chosen.name if chosen else None,
                    "model": chosen.model if chosen else None,
                    "stickyHit": bool(chosen and sticky and chosen.name == sticky),
                }
            elif name == "wayve_check_tos":
                res = check_tos_report(dict(args.get("config") or {}))
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": mid,
                    "result": {"content": [{"type": "text", "text": json.dumps({"error": "unknown_tool"})}], "isError": True},
                }
            return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps(res)}], "isError": False}}
        return None if mid is None else {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": "Method not found"}}

    def serve_stdio(self, stdin: TextIO = sys.stdin, stdout: TextIO = sys.stdout) -> None:
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            resp = self.handle_message(json.loads(line))
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()

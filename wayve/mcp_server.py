"""Minimal zero-dependency MCP stdio server for wayve."""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Optional, TextIO

from . import __version__
from .policy import check_tos_report
from .router import WayveRouter

TOOLS: List[Dict[str, Any]] = [
    {"name": "wayve_status", "description": "Return router health and endpoint scores.", "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "wayve_list_models", "description": "List ToS-safe routed models ranked by quality and latency.", "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}},
    {"name": "wayve_select_model", "description": "Select the best healthy upstream model for a preferred tier.", "inputSchema": {"type": "object", "properties": {"preferTier": {"type": "string", "enum": ["free", "local", "byok"]}}, "additionalProperties": False}},
    {"name": "wayve_check_tos", "description": "Verify whether an upstream config complies with ToS-safe rules.", "inputSchema": {"type": "object", "properties": {"config": {"type": "object"}}, "required": ["config"], "additionalProperties": False}},
]


class WayveMCPServer:
    def __init__(self, router: WayveRouter):
        self.router = router

    def handle_message(self, msg: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": mid, "result": {"protocolVersion": "2024-11-05", "serverInfo": {"name": "wayve", "version": __version__}, "capabilities": {"tools": {}}}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": TOOLS}}
        if method == "tools/call":
            name = str(params.get("name") or "")
            args = params.get("arguments") or {}
            if name in ("wayve_status", "wayve_list_models"):
                res = self.router.ranker.snapshot()
            elif name == "wayve_select_model":
                cands = self.router.ranker.rank(prefer_tier=args.get("preferTier"))
                res = {"selected": cands[0].name if cands else None, "model": cands[0].model if cands else None}
            elif name == "wayve_check_tos":
                res = check_tos_report(dict(args.get("config") or {}))
            else:
                return {"jsonrpc": "2.0", "id": mid, "result": {"content": [{"type": "text", "text": json.dumps({"error": "unknown_tool"})}], "isError": True}}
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

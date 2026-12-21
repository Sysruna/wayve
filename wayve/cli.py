"""CLI entrypoint for wayve."""

from __future__ import annotations

import argparse
import os

from .mcp_server import WayveMCPServer
from .policy import UpstreamSpec
from .router import WayveRouter
from .server import create_server
from .vault_bind import SafedokBinder


def main() -> int:
    p = argparse.ArgumentParser(prog="wayve", description="ToS-safe, zero-secret LLM router adapter.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sp = sub.add_parser("serve")
    sp.add_argument("--host", default=os.environ.get("WAYVE_HOST", "127.0.0.1"))
    sp.add_argument("--port", type=int, default=int(os.environ.get("WAYVE_PORT", "8791")))
    sub.add_parser("mcp")
    args = p.parse_args()

    binder = SafedokBinder(safedok_url=os.environ.get("SAFEDOK_URL"), bearer_token=os.environ.get("SAFEDOK_TOKEN"))
    raw_up = os.environ.get("WAYVE_UPSTREAMS_JSON", "").strip()
    if raw_up:
        import json
        specs = [UpstreamSpec(**item) for item in json.loads(raw_up)]
    else:
        specs = [
            UpstreamSpec(
                name="local-default",
                adapter="local",
                base_url=os.environ.get("WAYVE_LOCAL_URL", "http://127.0.0.1:11434/v1"),
                model=os.environ.get("WAYVE_LOCAL_MODEL", "llama3"),
                auth_mode="local_none",
                tier="local",
            )
        ]
    router = WayveRouter(specs, binder=binder)
    if args.cmd == "mcp":
        WayveMCPServer(router).serve_stdio()
        return 0
    srv = create_server(router, host=args.host, port=args.port, api_token=os.environ.get("WAYVE_API_TOKEN") or None)
    srv.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

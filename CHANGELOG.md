# Changelog

## [0.2.2-hardening] - 2026-12-22
- Added `GET /ready` (`/readyz`) readiness probe and FastMCP-style MCP tool `annotations`.
- Refreshed `Sysruna` 18-module ecosystem cross-references (`toolskim`, `memseal`, `sigpass`, `clearsip`).


## [0.2.2] - 2026-12-22
- Repositioned `wayve` as an ultra-thin ToS-safe policy, SAAR sticky-session KV cache-affinity, and cost shim in front of `Bifrost`, `vLLM Semantic Router`, `agentgateway`, `FreeLLM`, Official API/BYOK, and Local runtimes.
- Removed and fail-closed blocked supply-chain-compromised/disallowed proxy adapters.
- Added SAAR sticky-session cache affinity (`X-Session-Id`, `anthropic-beta`, `X-Prompt-Cache-Key`, `traceparent` passthrough) and 2-consecutive-identical-error hard abort (`409`).
- Added stateless MCP `2026-07-28` (`server/discover` & `POST /mcp`), `GET /.well-known/oauth-protected-resource` (RFC 9728), and byte-locked `v0.2.2` shared contracts (`schemas/contracts/`).

## [0.1.0] - 2026-12-21
- Initial release of `wayve` with ToS-safe validation, `safedok` late binding, frontier ranking, and RFC 9457 errors.

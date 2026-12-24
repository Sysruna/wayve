# wayve

> **ToS-safe, zero-secret LLM policy, SAAR cache-affinity & cost shim for AI agent teams** — official API/BYOK/local only, `safedok` late binding, `ufq-id`/`vestmd` guards, and pluggable verified data-planes (`Bifrost` / `vLLM Semantic Router` / `agentgateway` / `FreeLLM` / Local).

[![CI](https://github.com/Sysruna/wayve/actions/workflows/ci.yml/badge.svg)](https://github.com/Sysruna/wayve/actions/workflows/ci.yml)
[![Contracts](https://github.com/Sysruna/wayve/actions/workflows/contracts.yml/badge.svg)](https://github.com/Sysruna/wayve/actions/workflows/contracts.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

## Why `wayve`?

Instead of rebuilding a monolithic 100-provider proxy or relying on supply-chain-fragile Python gateways, `wayve` is an **ultra-thin, zero-dependency policy & cache-affinity shim** that sits cleanly in front of verified high-speed data-planes (`Bifrost` in Go, `vLLM Semantic Router`, `agentgateway` in Rust, `FreeLLM`, Ollama/vLLM, or official OpenAI-compatible APIs):

- **100% ToS-Safe & Supply-Chain Hardened**: rejects consumer subscription OAuth proxies, cookie scraping, TLS fingerprint evasion (`wreq-js`, `ja3`/`ja4` spoofing), and disallowed/compromised proxy adapters fail-closed (`tos_tier: 2`, `retryable: false`).
- **SAAR Sticky-Session Cache Affinity**: pins multi-turn agent sessions (`X-Session-Id` / `session_id`) to the same healthy upstream data-plane and forwards prompt-cache affinity headers (`anthropic-beta`, `X-Prompt-Cache-Key`, `traceparent`) to preserve 95% KV prefix cache hits across turns, re-pinning automatically only when a circuit breaker trips.
- **2-Consecutive-Identical-Error Hard Abort**: deterministically halts runaway retry loops (`409 consecutive_identical_error_abort`, `retryable: false`) when two consecutive identical errors occur in a session.
- **Zero-Secret**: holds **no plaintext API keys** — only `{{vault:<key>}}` handles bound strictly in memory via [`Sysruna/safedok`](https://github.com/Sysruna/safedok).
- **Failure-Hiding UX Policy**: automatic 429/5xx cooldowns and failover happen silently; raw upstream retry noise stays hidden unless `X-Wayve-Debug: 1` is explicitly requested.
- **Agent-Native Discovery (`v0.2.2`)**: OpenAI-compatible `POST /v1/chat/completions`, stateless **MCP `2026-07-28`** (`POST /mcp` `server/discover` + stdio), `GET /.well-known/oauth-protected-resource` (RFC 9728), `GET /.well-known/sysruna-service.json`, and byte-pinned `v0.2.2` `problem.schema.json` errors (`retryable`, `trace_id`).

## Ecosystem Boundaries

| Responsibility | Owner |
| :--- | :--- |
| ToS-safe filter, SAAR cache-affinity, ranking, 2-error abort, failure-hiding shim | **`Sysruna/wayve`** |
| High-speed LLM data-plane (`0.57ms` Go / Rust / vLLM) | `Bifrost` / `vLLM Semantic Router` / `agentgateway` / Official BYOK |
| Persistent encrypted secrets (`{{vault:<key>}}`) | [`Sysruna/safedok`](https://github.com/Sysruna/safedok) |
| Identity & replay-safe session verification | [`Sysruna/ufq-id`](https://github.com/Sysruna/ufq-id) |
| Runtime policy & OpenID AuthZEN 1.0 authorization guards | [`Sysruna/vestmd`](https://github.com/Sysruna/vestmd) |
| Cost circuit-breaker specification | [`Sysruna/fromfive`](https://github.com/Sysruna/fromfive) |

## Quickstart & Verification

```bash
python3 -m py_compile wayve/*.py tests/*.py
python3 -m unittest discover -s tests -v
python3 tools/verify_contracts.py
wayve serve --host 127.0.0.1 --port 8791
```

## License

Licensed under the [Apache License 2.0](LICENSE).

<!-- sysruna-ecosystem-v022 -->
## Sysruna Agent-Native Control Plane (`v0.2.2`)

This repository is part of the modular, standalone-first **[Sysruna](https://github.com/Sysruna)** ecosystem (`Apache-2.0`, byte-pinned `v0.2.2` Draft 2020-12 JSON Schema contracts, stateless MCP `2026-07-28`):

- **Identity & Secrets**: [`ufq-id`](https://github.com/Sysruna/ufq-id) · [`safedok`](https://github.com/Sysruna/safedok) · [`sigpass`](https://github.com/Sysruna/sigpass)
- **Governance & Discovery**: [`rolemd`](https://github.com/Sysruna/rolemd) · [`vestmd`](https://github.com/Sysruna/vestmd) · [`agentapis`](https://github.com/Sysruna/agentapis) · [`toolskim`](https://github.com/Sysruna/toolskim)
- **Memory & Routing**: [`memseal`](https://github.com/Sysruna/memseal) · [`wayve`](https://github.com/Sysruna/wayve) · [`fromfive`](https://github.com/Sysruna/fromfive)
- **Execution, Browser, Voice & HITL**: [`kaged`](https://github.com/Sysruna/kaged) · [`leowser`](https://github.com/Sysruna/leowser) · [`clearsip`](https://github.com/Sysruna/clearsip) · [`knokup`](https://github.com/Sysruna/knokup)
- **Orchestration & Settlement**: [`ereon`](https://github.com/Sysruna/ereon) · [`syncdok`](https://github.com/Sysruna/syncdok) · [`relaypad`](https://github.com/Sysruna/relaypad) · [`vroker`](https://github.com/Sysruna/vroker)

---

Homepage: https://www.sysruna.com

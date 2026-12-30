<p align="center">
  <img src="./assets/banner.svg" alt="wayve — Zero-Secret LLM Router & Affinity Shim" width="100%" />
</p>

<p align="center">
  <a href="https://github.com/Sysruna/wayve/actions/workflows/ci.yml"><img src="https://github.com/Sysruna/wayve/actions/workflows/ci.yml/badge.svg" alt="CI" /></a>
  <a href="https://github.com/Sysruna/wayve/releases/tag/v0.2.2"><img src="https://img.shields.io/badge/Release-v0.2.2-6366f1?style=flat-square" alt="Release v0.2.2" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/License-Apache_2.0-3b82f6?style=flat-square" alt="Apache-2.0" /></a>
  <a href="./llms.txt"><img src="https://img.shields.io/badge/AI%20Index-llms.txt-22d3ee?style=flat-square" alt="llms.txt" /></a>
  <a href="https://www.sysruna.com/oss/wayve"><img src="https://img.shields.io/badge/Portal-sysruna.com%2Foss%2Fwayve-0ea5e9?style=flat-square" alt="Portal" /></a>
</p>

# wayve

[Korean (`README.ko.md`)](./README.ko.md) · [Agent Spec (`llms.txt`)](./llms.txt) · [Full Context (`llms-full.txt`)](./llms-full.txt) · [Showcase](https://www.sysruna.com/oss/wayve)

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
## Sysruna Agent-Native Control Plane (31 Modular Repositories)

Every module in the **[Sysruna](https://github.com/Sysruna)** ecosystem is **100% standalone**, vendor-neutral, licensed under **Apache-2.0**, and shares **byte-pinned `v0.2.2` Draft 2020-12 JSON Schema contracts**, **RFC 9457 Problem Details**, and **stateless MCP `2026-07-28`**. Compose any subset independently or orchestrate **29 registered downstream services** behind [`Sysruna/ereon`](https://github.com/Sysruna/ereon) (`factscan` incubates Stage-1 inside `siftdex`).

- **Identity & Secrets**: [`ufq-id`](https://github.com/Sysruna/ufq-id) · [`safedok`](https://github.com/Sysruna/safedok) · [`sigpass`](https://github.com/Sysruna/sigpass)
- **Governance, Evaluation, Grants & Discovery**: [`rolemd`](https://github.com/Sysruna/rolemd) · [`vestmd`](https://github.com/Sysruna/vestmd) · [`agentapis`](https://github.com/Sysruna/agentapis) · [`toolskim`](https://github.com/Sysruna/toolskim) · [`gorigate`](https://github.com/Sysruna/gorigate) · [`spanproof`](https://github.com/Sysruna/spanproof) · [`seednow`](https://github.com/Sysruna/seednow) · [`factscan`](https://github.com/Sysruna/factscan)
- **Memory, Kinship & Routing**: [`memseal`](https://github.com/Sysruna/memseal) · [`wayve`](https://github.com/Sysruna/wayve) · [`fromfive`](https://github.com/Sysruna/fromfive) · [`folkdex`](https://github.com/Sysruna/folkdex)
- **Execution, Browser, Voice, KVM, Spatial & Alerts**: [`kaged`](https://github.com/Sysruna/kaged) · [`leowser`](https://github.com/Sysruna/leowser) · [`clearsip`](https://github.com/Sysruna/clearsip) · [`knokup`](https://github.com/Sysruna/knokup) · [`brefin`](https://github.com/Sysruna/brefin) · [`cellvane`](https://github.com/Sysruna/cellvane) · [`siftdex`](https://github.com/Sysruna/siftdex) · [`keyhelm`](https://github.com/Sysruna/keyhelm) · [`tiltmo`](https://github.com/Sysruna/tiltmo)
- **Orchestration, Stage, Intents, Intake & Settlement**: [`ereon`](https://github.com/Sysruna/ereon) · [`syncdok`](https://github.com/Sysruna/syncdok) · [`relaypad`](https://github.com/Sysruna/relaypad) · [`vroker`](https://github.com/Sysruna/vroker) · [`mimeroom`](https://github.com/Sysruna/mimeroom) · [`podtap`](https://github.com/Sysruna/podtap) · [`askbay`](https://github.com/Sysruna/askbay)

Indexes: [Portal (`www.sysruna.com/oss`)](https://www.sysruna.com/oss) · [Org Profile](https://github.com/Sysruna) · [OSS Benchmarks](https://github.com/Sysruna/.github/blob/main/docs/OSS_BENCHMARKS.md) · [`llms.txt`](https://www.sysruna.com/llms.txt) · [`llms-full.txt`](https://www.sysruna.com/llms-full.txt)
<!-- /sysruna-ecosystem-v022 -->

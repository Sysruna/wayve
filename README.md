# wayve

> **ToS-safe, zero-secret LLM router adapter for AI agent teams** — official API/BYOK/local only, `safedok` late binding, `ufq-id`/`vestmd` guards, and pluggable upstream adapters (`OmniRoute` / `FreeLLM` / `LiteLLM`).

[![CI](https://github.com/Sysruna/wayve/actions/workflows/ci.yml/badge.svg)](https://github.com/Sysruna/wayve/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-blue.svg)](LICENSE)

## Why `wayve`?

Instead of rebuilding a giant gateway with 100+ providers, `wayve` is a **thin, zero-dependency MSA adapter** that plugs cleanly into [`Sysruna/ereon`](https://github.com/Sysruna/ereon) and wraps proven routers (`OmniRoute`, `FreeLLM`, `LiteLLM`, Ollama/vLLM, or official OpenAI-compatible APIs):

- **100% ToS-Safe**: rejects consumer subscription OAuth proxies, cookie scraping, and TLS fingerprint evasion (`wreq-js`, `ja3`/`ja4` spoofing) fail-closed.
- **Zero-Secret**: holds **no plaintext API keys** — only `{{vault:<key>}}` handles bound strictly in memory via [`Sysruna/safedok`](https://github.com/Sysruna/safedok).
- **Failure-Hiding UX Policy**: automatic 429/5xx cooldowns and failover happen silently; raw upstream retry noise stays hidden unless `X-Wayve-Debug: 1` is explicitly requested.
- **Frontier Ranker**: scores healthy models by quality, tier bonus (`free` / `local` / `byok`), reliability, and EMA latency.
- **Standards-Native**: OpenAI-compatible `POST /v1/chat/completions`, MCP stdio server, `/.well-known/sysruna-service.json` manifest, and `RFC 9457` Problem Details errors.

## Ecosystem Boundaries

| Responsibility | Owner |
| :--- | :--- |
| ToS-safe filter, ranking, failover, failure-hiding UX, adapter shim | **`Sysruna/wayve`** |
| Persistent encrypted secrets (`{{vault:<key>}}`) | [`Sysruna/safedok`](https://github.com/Sysruna/safedok) |
| Identity & replay-safe session verification | [`Sysruna/ufq-id`](https://github.com/Sysruna/ufq-id) |
| Runtime policy & authorization guards | [`Sysruna/vestmd`](https://github.com/Sysruna/vestmd) |
| Cost circuit-breaker specification | [`Sysruna/fromfive`](https://github.com/Sysruna/fromfive) |

## Quickstart & Tests

```bash
python3 -m py_compile wayve/*.py tests/*.py
python3 -m unittest discover -s tests -v
wayve serve --host 127.0.0.1 --port 8791
```

## License

Licensed under the [Apache License 2.0](LICENSE).

# Security Policy — `wayve`

[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/Sysruna/wayve/badge)](https://securityscorecards.dev/viewer/?uri=github.com/Sysruna/wayve)

Open a **private security advisory** on GitHub. Do not disclose vulnerabilities in public issues.

- **Zero-Secret guarantee**: `wayve` rejects plaintext keys in upstream specs and accepts only `{{vault:<key>}}` handles.
- **ToS-Safe guarantee**: consumer OAuth proxies and TLS fingerprint evasion markers are rejected fail-closed (`403`).
- **RFC 9457 sanitized errors**: upstream credentials and raw retry traces are never exposed by default.

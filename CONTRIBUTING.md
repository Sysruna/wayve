# Contributing to `wayve`

1. Keep `wayve` lightweight and zero-dependency (Python stdlib core).
2. Never add consumer OAuth proxies, cookie scrapers, or TLS fingerprint evasion.
3. Keep all credentials strictly as `{{vault:<key>}}` handles.
4. Sign off every commit with `git commit -s` (DCO 1.1).

```bash
python3 -m py_compile wayve/*.py tests/*.py
python3 -m unittest discover -s tests -v
```

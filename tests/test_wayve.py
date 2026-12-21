import json
import threading
import unittest
import urllib.error
import urllib.request

from wayve.adapters import UpstreamCallError
from wayve.errors import WayveError
from wayve.mcp_server import WayveMCPServer
from wayve.policy import UpstreamSpec, validate_tos_safe
from wayve.router import WayveRouter
from wayve.server import create_server
from wayve.vault_bind import SafedokBinder


class WayveTestSuite(unittest.TestCase):
    def test_tos_filter_blocks_oauth_and_tls_spoof(self) -> None:
        with self.assertRaises(WayveError):
            validate_tos_safe(UpstreamSpec("bad1", "omniroute", "https://api.example/v1", "m", auth_mode="consumer_oauth"))
        with self.assertRaises(WayveError):
            validate_tos_safe(UpstreamSpec("bad2", "openai_compat", "https://api.example/v1", "m", metadata={"engine": "wreq-js"}))
        with self.assertRaises(WayveError):
            validate_tos_safe(UpstreamSpec("bad3", "openai_compat", "https://api.example/v1", "m", key_ref="sk-plaintext-123456"))

    def test_429_fallback_and_failure_hiding_policy(self) -> None:
        seen = []
        binder = SafedokBinder(resolver=lambda k: f"resolved-{k}")

        def fake_transport(spec, payload, api_key):
            seen.append((spec.name, api_key))
            if spec.name == "primary":
                raise UpstreamCallError(429, "Rate limit exceeded with resolved-k1")
            return {"id": "cmpl-1", "choices": [{"message": {"role": "assistant", "content": "hello"}}]}

        router = WayveRouter(
            [
                UpstreamSpec("primary", "freellm", "https://p1.example/v1", "m1", tier="free", quality_score=0.9, key_ref="{{vault:k1}}"),
                UpstreamSpec("backup", "litellm", "https://p2.example/v1", "m2", tier="byok", quality_score=0.85, key_ref="{{vault:k2}}"),
            ],
            binder=binder,
            transport=fake_transport,
            hide_internal_failures=True,
        )
        out = router.chat_completions({"model": "auto", "messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(seen, [("primary", "resolved-k1"), ("backup", "resolved-k2")])
        self.assertNotIn("wayve", out)  # hidden by default UX policy

        dbg = router.chat_completions({"model": "auto", "messages": []}, debug=True)
        self.assertIn("wayve", dbg)

    def test_all_fail_returns_clean_message_and_rfc9457_http(self) -> None:
        router = WayveRouter(
            [UpstreamSpec("only", "openai_compat", "https://p.example/v1", "m1", auth_mode="local_none", tier="local")],
            transport=lambda *_: (_ for _ in ()).throw(UpstreamCallError(429, "429 raw quota")),
        )
        srv = create_server(router, host="127.0.0.1", port=0)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/chat/completions",
                data=json.dumps({"model": "auto", "messages": []}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=5)
            self.assertEqual(ctx.exception.code, 503)
            self.assertIn("application/problem+json", ctx.exception.headers.get("Content-Type", ""))
            body = json.loads(ctx.exception.read().decode("utf-8"))
            self.assertEqual(body["code"], "all_upstreams_failed")
            self.assertNotIn("429 raw quota", body["detail"])

            # Manifest check
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/.well-known/sysruna-service.json", timeout=5) as resp:
                man = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(man["name"], "wayve")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_mcp_and_cost_cap(self) -> None:
        r = WayveRouter(
            [UpstreamSpec("loc", "local", "http://127.0.0.1:11434/v1", "m", auth_mode="local_none", tier="local")],
            max_cost_tokens=100,
        )
        with self.assertRaises(WayveError) as ctx:
            r.chat_completions({"max_tokens": 500})
        self.assertEqual(ctx.exception.status, 402)
        mcp = WayveMCPServer(r)
        res = mcp.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "wayve_select_model", "arguments": {}}})
        self.assertFalse(res["result"]["isError"])


if __name__ == "__main__":
    unittest.main()

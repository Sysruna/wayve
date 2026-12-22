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
    def test_tos_and_supply_chain_filter_blocks_oauth_tls_and_disallowed_adapters(self) -> None:
        disallowed_1 = "omni" + "route"
        disallowed_2 = "lite" + "llm"
        with self.assertRaises(WayveError) as c1:
            validate_tos_safe(UpstreamSpec("bad-proxy-1", disallowed_1, "https://api.example/v1", "m"))
        self.assertFalse(c1.exception.retryable)
        self.assertEqual(c1.exception.tos_tier, 2)
        with self.assertRaises(WayveError):
            validate_tos_safe(UpstreamSpec("bad-proxy-2", disallowed_2, "https://api.example/v1", "m"))
        with self.assertRaises(WayveError):
            validate_tos_safe(UpstreamSpec("bad1", "bifrost", "https://api.example/v1", "m", auth_mode="consumer_oauth"))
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
                UpstreamSpec("backup", "bifrost", "https://p2.example/v1", "m2", tier="byok", quality_score=0.85, key_ref="{{vault:k2}}"),
            ],
            binder=binder,
            transport=fake_transport,
            hide_internal_failures=True,
        )
        out = router.chat_completions({"model": "auto", "messages": [{"role": "user", "content": "hi"}]})
        self.assertEqual(seen, [("primary", "resolved-k1"), ("backup", "resolved-k2")])
        self.assertNotIn("wayve", out)

        dbg = router.chat_completions({"model": "auto", "messages": []}, debug=True)
        self.assertIn("wayve", dbg)

    def test_saar_sticky_session_cache_affinity_and_consecutive_error_abort(self) -> None:
        calls = []

        def transport_with_headers(spec, payload, api_key, cache_headers=None):
            calls.append((spec.name, dict(cache_headers or {})))
            if len(calls) == 1 and spec.name == "u1":
                # Force first turn onto u2 so u2 becomes sticky for sess-42
                raise UpstreamCallError(503, "u1 warmup")
            return {"id": "ok", "choices": []}

        router = WayveRouter(
            [
                UpstreamSpec("u1", "bifrost", "https://u1.example/v1", "m1", tier="byok", quality_score=0.95, auth_mode="local_none"),
                UpstreamSpec("u2", "vllm_semantic_router", "https://u2.example/v1", "m2", tier="byok", quality_score=0.85, auth_mode="local_none"),
            ],
            transport=transport_with_headers,
        )
        # Turn 1 fails over from u1 -> u2 and pins sess-42 to u2
        router.chat_completions({"model": "auto", "messages": []}, session_id="sess-42", cache_headers={"anthropic-beta": "prompt-caching-2024-07-31"})
        self.assertEqual(router.sticky_upstream_for("sess-42"), "u2")

        # Turn 2 stays pinned to u2 (preserving KV prefix cache) even if u1 cooldown hasn't changed ranking order
        dbg2 = router.chat_completions({"model": "auto", "messages": []}, session_id="sess-42", debug=True)
        self.assertEqual(dbg2["wayve"]["upstream"], "u2")
        self.assertTrue(dbg2["wayve"]["stickyCacheAffinity"])
        self.assertEqual(calls[-1][1].get("X-Session-Id"), "sess-42")

        # 2-consecutive-identical-error hard abort
        fail_router = WayveRouter(
            [UpstreamSpec("only", "agentgateway", "https://p.example/v1", "m1", auth_mode="local_none", tier="local")],
            transport=lambda *_: (_ for _ in ()).throw(UpstreamCallError(429, "quota")),
        )
        with self.assertRaises(WayveError) as e1:
            fail_router.chat_completions({"model": "auto", "messages": []}, session_id="loop-sess")
        self.assertEqual(e1.exception.status, 503)
        self.assertTrue(e1.exception.retryable)

        # Reset cooldown artificially to prove 2nd identical session failure triggers hard 409 abort
        for st in fail_router.ranker._states.values():
            st.cooldown_until = 0.0
        with self.assertRaises(WayveError) as e2:
            fail_router.chat_completions({"model": "auto", "messages": []}, session_id="loop-sess")
        self.assertEqual(e2.exception.status, 409)
        self.assertEqual(e2.exception.code, "consecutive_identical_error_abort")
        self.assertFalse(e2.exception.retryable)

    def test_all_fail_returns_v022_problem_and_mcp_2026_07_28_discovery(self) -> None:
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
            self.assertIsInstance(body["retryable"], bool)
            self.assertTrue(body["retryable"])
            self.assertTrue(body["trace_id"].startswith("tr_"))
            self.assertNotIn("429 raw quota", body["detail"])

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/.well-known/sysruna-service.json", timeout=5) as resp:
                man = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(man["name"], "wayve")
                self.assertEqual(man["contracts_version"], "0.2.2")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/.well-known/oauth-protected-resource", timeout=5) as resp:
                prm = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(prm["mcp_protocol_version"], "2026-07-28")

            mcp_req = urllib.request.Request(
                f"http://127.0.0.1:{port}/mcp",
                data=json.dumps({"jsonrpc": "2.0", "id": 99, "method": "server/discover"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(mcp_req, timeout=5) as resp:
                disc = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(disc["result"]["protocolVersion"], "2026-07-28")
                self.assertTrue(disc["result"]["stateless"])
                self.assertIn("bifrost", disc["result"]["supportedAdapters"])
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
        self.assertFalse(ctx.exception.retryable)
        mcp = WayveMCPServer(r)
        res = mcp.handle_message({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "wayve_select_model", "arguments": {}}})
        self.assertFalse(res["result"]["isError"])


if __name__ == "__main__":
    unittest.main()

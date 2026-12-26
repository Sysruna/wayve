import json
import unittest

from wayve.context_mask import (
    MASK_PREFIX,
    apply_pinned_observation_mask,
    canonicalize_prefix_payload,
    compute_pinned_cutoff,
)
from wayve.policy import UpstreamSpec
from wayve.router import WayveRouter


class ContextMaskTest(unittest.TestCase):
    def test_pinned_mask_preserves_errors_short_and_recent(self):
        long_ok = "OK " + ("x" * 700)
        long_err = '{"ok":false,"error":"timeout"} ' + ("e" * 700)
        msgs = [
            {"role": "system", "content": "sys"},
            {"role": "tool", "name": "web_read", "content": long_ok},
            {"role": "tool", "name": "shell_exec", "content": long_err},
            {"role": "tool", "name": "web_search", "content": "short"},
            {"role": "tool", "name": "web_read", "content": long_ok},
        ]
        self.assertEqual(compute_pinned_cutoff(4, 1), 3)
        out, stats = apply_pinned_observation_mask(msgs, mask_after=1, mask_min_chars=500)
        self.assertEqual(stats["maskedCount"], 1)
        self.assertGreater(stats["savedChars"], 600)
        self.assertTrue(out[1]["content"].startswith(MASK_PREFIX))
        self.assertEqual(out[2]["content"], long_err)
        self.assertEqual(out[3]["content"], "short")
        self.assertEqual(out[4]["content"], long_ok)
        # Input must remain unmutated
        self.assertEqual(msgs[1]["content"], long_ok)

    def test_canonicalize_prefix_payload_sorts_tool_keys(self):
        p1 = {"tools": [{"z": 1, "a": {"d": 2, "b": 3}}], "messages": [{"role": "user", "content": "hi"}]}
        p2 = {"tools": [{"a": {"b": 3, "d": 2}, "z": 1}], "messages": [{"role": "user", "content": "hi"}]}
        self.assertEqual(
            json.dumps(canonicalize_prefix_payload(p1)["tools"]),
            json.dumps(canonicalize_prefix_payload(p2)["tools"]),
        )

    def test_router_masks_old_tool_outputs_and_exposes_stats_in_debug(self):
        captured = {}
        def fake_transport(spec, payload, api_key, headers):
            captured["payload"] = payload
            return {"id": "cmpl_1", "choices": [{"message": {"role": "assistant", "content": "ok"}}]}
        spec = UpstreamSpec(name="u1", adapter="local", base_url="http://127.0.0.1:11434", model="local-m", auth_mode="local_none")
        router = WayveRouter([spec], transport=fake_transport, hide_internal_failures=True)
        msgs = [{"role": "user", "content": "start"}]
        for i in range(12):
            msgs.append({"role": "tool", "name": f"t{i}", "content": "R" * 600})
        res = router.chat_completions({"messages": msgs, "tools": [{"b": 1, "a": 2}]}, debug=True)
        self.assertEqual(res["wayve"]["cacheOptimization"]["maskedCount"], 2)
        self.assertTrue(captured["payload"]["messages"][1]["content"].startswith(MASK_PREFIX))
        self.assertEqual(list(captured["payload"]["tools"][0].keys()), ["a", "b"])


if __name__ == "__main__":
    unittest.main()

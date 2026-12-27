# SPDX-License-Identifier: Apache-2.0
import unittest
from wayve.compact import compact_payload


class TestWayveCompact(unittest.TestCase):
    def test_preserves_code_block_and_reduces_tokens(self):
        msgs = [{
            "role": "user",
            "content": "Hello     world\n\n\n\nPlease inspect:\n```python\nx =   1\n    y = 2\n```\nDone   now.",
        }]
        tools = [{
            "type": "function",
            "function": {
                "name": "search",
                "description": "Search docs   " + ("detail " * 40),
                "parameters": {
                    "type": "object",
                    "$comment": "verbose internal note",
                    "properties": {"q": {"type": "string", "description": "", "examples": ["a", "b", "c"]}},
                    "required": ["q"],
                },
            },
        }]
        out = compact_payload(messages=msgs, tools=tools, max_desc=100)
        self.assertIn("x =   1\n    y = 2", out["messages"][0]["content"])
        self.assertNotIn("Hello     world", out["messages"][0]["content"])
        params = out["tools"][0]["function"]["parameters"]
        self.assertNotIn("$comment", params)
        self.assertNotIn("examples", params["properties"]["q"])
        self.assertNotIn("description", params["properties"]["q"])
        self.assertGreater(out["stats"]["charsSaved"], 100)
        self.assertGreater(out["stats"]["savingsPct"], 20.0)


if __name__ == "__main__":
    unittest.main()

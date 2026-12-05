import io
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import providers
from providers import AgentError, OllamaProvider


def stream_response(*chunks):
    data = b"".join(
        (json.dumps(chunk) + "\n").encode("utf-8")
        for chunk in chunks
    )
    return io.BytesIO(data)


class OllamaStreamingTests(unittest.TestCase):
    def setUp(self):
        self.provider = OllamaProvider({
            "ollama_url": "http://127.0.0.1:11434",
            "num_ctx": 12288,
            "max_tokens": 4096,
        })

    def chat(self):
        return self.provider.chat(
            "test-model",
            [{"role": "user", "content": "Run the test"}],
            [],
        )

    def test_tool_call_only_response_with_empty_text(self):
        chunk = {
            "message": {
                "content": "",
                "tool_calls": [{
                    "id": "call_1",
                    "function": {
                        "name": "read_file",
                        "arguments": {"path": "README.md"},
                    },
                }],
            },
            "done": True,
        }

        with patch.object(providers, "urlopen", return_value=stream_response(chunk)):
            result = self.chat()

        self.assertEqual(result["content"], "")
        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertEqual(result["tool_calls"][0]["id"], "call_1")
        self.assertEqual(
            result["tool_calls"][0]["function"]["name"], "read_file"
        )
        self.assertEqual(
            result["tool_calls"][0]["function"]["arguments"],
            {"path": "README.md"},
        )

    def test_tool_arguments_split_across_stream_chunks(self):
        first = {
            "message": {
                "tool_calls": [{
                    "id": "call_2",
                    "function": {
                        "name": "read_file",
                        "arguments": '{"path":',
                    },
                }],
            },
            "done": False,
        }
        second = {
            "message": {
                "tool_calls": [{
                    "id": "call_2",
                    "function": {
                        "name": "read_file",
                        "arguments": '"README.md"}',
                    },
                }],
            },
            "done": True,
        }

        with patch.object(
            providers, "urlopen", return_value=stream_response(first, second)
        ):
            result = self.chat()

        self.assertEqual(len(result["tool_calls"]), 1)
        self.assertEqual(
            result["tool_calls"][0]["function"]["arguments"],
            {"path": "README.md"},
        )

    def test_multiple_tool_calls_in_one_stream_chunk(self):
        chunk = {
            "message": {
                "content": "",
                "tool_calls": [
                    {
                        "id": "call_3",
                        "function": {
                            "name": "read_file",
                            "arguments": {"path": "README.md"},
                        },
                    },
                    {
                        "id": "call_4",
                        "function": {
                            "name": "search_files",
                            "arguments": {"pattern": "TODO"},
                        },
                    },
                ],
            },
            "done": True,
        }

        with patch.object(providers, "urlopen", return_value=stream_response(chunk)):
            result = self.chat()

        self.assertEqual(len(result["tool_calls"]), 2)
        self.assertEqual(
            [call["function"]["name"] for call in result["tool_calls"]],
            ["read_file", "search_files"],
        )

    def test_empty_stream_uses_non_streaming_fallback(self):
        fallback = {
            "message": {
                "role": "assistant",
                "content": "Fallback response",
                "tool_calls": [],
            }
        }

        with (
            patch.object(providers, "urlopen", return_value=io.BytesIO(b"")),
            patch.object(
                providers, "_http_json", return_value=json.dumps(fallback)
            ) as fallback_request,
        ):
            result = self.chat()

        self.assertEqual(result["content"], "Fallback response")
        self.assertEqual(result["tool_calls"], [])
        fallback_payload = fallback_request.call_args.args[1]
        self.assertFalse(fallback_payload["stream"])

    def test_malformed_fragmented_tool_arguments_raise_agent_error(self):
        chunk = {
            "message": {
                "tool_calls": [{
                    "id": "call_5",
                    "function": {
                        "name": "read_file",
                        "arguments": '{"path": invalid}',
                    },
                }],
            },
            "done": True,
        }

        with patch.object(providers, "urlopen", return_value=stream_response(chunk)):
            with self.assertRaises(AgentError):
                self.chat()


if __name__ == "__main__":
    unittest.main()

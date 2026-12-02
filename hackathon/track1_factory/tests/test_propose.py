from __future__ import annotations

import json
import os
import pathlib
import unittest
import urllib.request
from typing import cast
from unittest.mock import patch

import hackathon.track1_factory.propose as propose

BASE_COMMIT = "cf19179e8e2fd54c601378cec9e0d21bb12b6fb1"
REPO = pathlib.Path(__file__).resolve().parents[3]


class FakeResponse:
    def __init__(self, body: bytes) -> None:
        self.body = body

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self) -> bytes:
        return self.body


class ProposeTests(unittest.TestCase):
    def test_mock_pipeline_generates_five_valid_proposals_offline(self) -> None:
        result = propose.generate(REPO, BASE_COMMIT, propose.MockProvider())
        self.assertEqual(result["provider"], "mock")
        self.assertEqual(result["proposal_count"], 5)
        self.assertEqual(result["base_commit"], BASE_COMMIT)
        self.assertEqual(result["novelty_status"], "unverified-review-required")
        signatures = {
            task["variation_signature"] for task in result["tasks"]
        }
        self.assertEqual(len(signatures), 5)

    def test_context_reads_modules_and_test_names_from_the_pinned_tree(self) -> None:
        context = propose.repository_context(REPO, BASE_COMMIT)
        self.assertIn("Choice", context["modules"]["src/click/types.py"])
        self.assertTrue(
            any("::test_" in name for name in context["existing_test_examples"])
        )

    def test_openai_compatible_provider_sends_chat_completion_request(self) -> None:
        response_body = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {"tasks": propose.MockProvider().generate("")}
                        )
                    }
                }
            ]
        }
        provider = propose.OpenAICompatibleProvider(
            model="local-test-model",
            api_key="test-secret",
            base_url="https://model.example/v1",
        )

        def fake_urlopen(
            request: urllib.request.Request, timeout: float
        ) -> FakeResponse:
            self.assertEqual(timeout, 60.0)
            self.assertEqual(
                request.full_url, "https://model.example/v1/chat/completions"
            )
            self.assertEqual(
                request.get_header("Authorization"), "Bearer test-secret"
            )
            payload = json.loads(cast(bytes, request.data))
            self.assertEqual(payload["model"], "local-test-model")
            return FakeResponse(json.dumps(response_body).encode())

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            proposals = provider.generate("test prompt")
        self.assertEqual(len(proposals), 5)

    def test_api_provider_requires_model_and_remote_key(self) -> None:
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(ValueError, "OPENAI_MODEL"):
                propose.make_provider("openai-compatible")
        with patch.dict(
            os.environ, {"OPENAI_MODEL": "remote-model"}, clear=True
        ):
            with self.assertRaisesRegex(ValueError, "OPENAI_API_KEY"):
                propose.make_provider("openai-compatible")
        local_env = {
            "OPENAI_MODEL": "local-model",
            "OPENAI_BASE_URL": "http://localhost:1234/v1",
        }
        with patch.dict(os.environ, local_env, clear=True):
            provider = propose.make_provider("openai-compatible")
        assert isinstance(provider, propose.OpenAICompatibleProvider)
        self.assertIsNone(provider.api_key)

    def test_validator_rejects_duplicate_variation_signatures(self) -> None:
        context = propose.repository_context(REPO, BASE_COMMIT)
        proposals = propose.MockProvider().generate("")
        proposals[1]["variation_signature"] = proposals[0]["variation_signature"]
        with self.assertRaisesRegex(ValueError, "duplicated"):
            propose.validate_proposals(proposals, context)


if __name__ == "__main__":
    unittest.main()

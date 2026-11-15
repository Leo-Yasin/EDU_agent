"""Offline provider-routing checks. Never contact a model, database or search API."""
import asyncio
import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))

from config.llm_config import LLMConfig, reload_config
from service.chat_service import ChatService
from service.memory_service import MemoryService
from service.text2sql_service import Text2SQLService
from service.deep_research_v2.agents.architect import ChiefArchitect
from service import embedding_service


class DeepSeekRoutingTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {
            "DEEPSEEK_API_KEY": "test-deepseek-key",
            "DASHSCOPE_API_KEY": "test-embedding-key",
            # Previous provider settings must not hijack the new LLM routes.
            "OPENAI_MODEL": "old-model",
            "OPENAI_BASE_URL": "https://old-provider.invalid",
            "DASHSCOPE_MODEL": "old-model",
            "LLM_BASE_URL": "https://old-provider.invalid",
        }, clear=True)
        self.env.start()
        reload_config()
        self.addCleanup(self.reset_config)
        # Token counting is unrelated to provider routing; avoid its first-run download.
        tokenizer = patch("service.chat_service.tiktoken.get_encoding", return_value=MagicMock())
        tokenizer.start()
        self.addCleanup(tokenizer.stop)

    def reset_config(self):
        self.env.stop()
        reload_config()

    def test_old_provider_settings_cannot_route_text_generation(self):
        config = LLMConfig()
        self.assertEqual(config.api_key, "test-deepseek-key")
        self.assertEqual(config.base_url, "https://api.deepseek.com")
        self.assertEqual(config.default_model, "deepseek-flash")
        os.environ.pop("DEEPSEEK_API_KEY")
        self.assertEqual(LLMConfig().api_key, "")

    def test_model_override_reaches_all_six_roles(self):
        with patch.dict(os.environ, {"DEEPSEEK_MODEL": "deepseek-v4-pro"}):
            config = LLMConfig()
        self.assertEqual(config.default_model, "deepseek-v4-pro")
        self.assertEqual({role.model for role in vars(config.agents).values()}, {"deepseek-v4-pro"})

    def test_debug_config_does_not_expose_key_prefixes(self):
        config = LLMConfig()
        config.search_api_key = "test-search-key"
        output = json.dumps(config.to_dict())
        self.assertNotIn(config.api_key[:8], output)
        self.assertNotIn(config.search_api_key[:8], output)

    def test_streaming_chat_uses_deepseek_and_skips_empty_choices(self):
        client = MagicMock()
        client.chat.completions.create.return_value = iter([
            SimpleNamespace(choices=[]),
            SimpleNamespace(choices=[SimpleNamespace(finish_reason=None, delta=SimpleNamespace(content="你好"))]),
            SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop")]),
        ])
        with patch("service.chat_service.OpenAI", return_value=client) as factory:
            service = ChatService(MagicMock(), MagicMock(), MagicMock())
            with contextlib.redirect_stdout(io.StringIO()):
                events = list(service.get_chat_completion(None, "测试", []))
        payloads = [json.loads(line[6:]) for event in events for line in event.splitlines()
                    if line.startswith("data: {")]
        self.assertIn("你好", [payload.get("content") for payload in payloads])
        factory.assert_called_once_with(api_key="test-deepseek-key", base_url="https://api.deepseek.com")
        request = client.chat.completions.create.call_args.kwargs
        self.assertEqual(request["model"], "deepseek-flash")
        self.assertEqual(request["extra_body"]["thinking"]["type"], "disabled")
        self.assertTrue(request["stream"])

    def test_research_json_request_preserves_json_mode_and_thinking_override(self):
        client = MagicMock()
        client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content='{"outline": []}'))])
        with patch.dict(os.environ, {"DEEPSEEK_MODEL": "deepseek-v4-pro", "DEEPSEEK_THINKING": "enabled"}):
            reload_config()
            with patch("service.deep_research_v2.agents.base.OpenAI", return_value=client):
                agent = ChiefArchitect("test-deepseek-key", "https://api.deepseek.com")
                result = asyncio.run(agent.call_llm("Return JSON", "测试"))
        self.assertEqual(json.loads(result), {"outline": []})
        request = client.chat.completions.create.call_args.kwargs
        self.assertEqual(request["model"], "deepseek-v4-pro")
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertEqual(request["extra_body"]["thinking"]["type"], "enabled")

    def test_memory_and_sql_share_the_selected_model(self):
        with patch.dict(os.environ, {"DEEPSEEK_MODEL": "deepseek-v4-pro"}):
            reload_config()
            with patch("service.memory_service.OpenAI") as factory:
                memory = MemoryService()
            sql = Text2SQLService("test-deepseek-key", "https://api.deepseek.com")
        self.assertEqual(memory.model, "deepseek-v4-pro")
        self.assertEqual(sql.model, "deepseek-v4-pro")
        factory.assert_called_once_with(api_key="test-deepseek-key", base_url="https://api.deepseek.com")

    def test_embedding_and_rerank_never_receive_the_deepseek_key(self):
        with patch("service.embedding_service.OpenAI") as factory:
            factory.return_value.embeddings.create.return_value = SimpleNamespace(
                data=[SimpleNamespace(embedding=[0.1, 0.2])])
            self.assertEqual(embedding_service.generate_embedding("测试"), [0.1, 0.2])
        self.assertEqual(factory.call_args.kwargs["api_key"], "test-embedding-key")
        self.assertNotIn("deepseek", factory.call_args.kwargs["base_url"])
        with patch("service.chat_service.DashScopeRerank") as reranker:
            reranker.return_value.postprocess_nodes.return_value = [SimpleNamespace(score=0.8)]
            service = ChatService(MagicMock(), MagicMock(), MagicMock())
            service.rerank_similarity("测试", [{"content": "资料"}])
        self.assertEqual(reranker.call_args.kwargs["api_key"], "test-embedding-key")
        os.environ.pop("DASHSCOPE_API_KEY")
        with patch("service.embedding_service.OpenAI") as factory:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertIsNone(embedding_service.generate_embedding("测试"))
        factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()

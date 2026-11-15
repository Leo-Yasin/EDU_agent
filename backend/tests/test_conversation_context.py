"""Offline regression tests for persisted multi-turn context; no external requests."""
import importlib
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))

from fastapi import HTTPException
from fastapi.testclient import TestClient
from fastapi import FastAPI
from service.conversation_context import (
    trim_history, load_conversation_history, contextualize_research_query,
)
from service.chat_service import ChatService
chat_router = importlib.import_module("router.chat_router")
research_router = importlib.import_module("router.research_router")

HISTORY = [
    {'role': 'user', 'content': '小学智慧校园，关注低成本方案，请给具体案例。'},
    {'role': 'assistant', 'content': '案例A：复用现有电脑搭建演示资源共享平台。这是虚构案例。'},
]
QUESTION = '好的，请详细扩展你的案例A'


class ConversationContextTests(unittest.TestCase):
    def test_excludes_saved_current_question_but_keeps_prior_answer(self):
        rows = HISTORY + [{'role': 'user', 'content': QUESTION}]
        self.assertEqual(trim_history(rows, QUESTION), HISTORY)
        self.assertEqual(len(rows), 3)

    def test_limits_history_without_losing_large_recent_answer(self):
        history = [{'role': 'assistant', 'content': '案' * 50000}]
        result = trim_history(history, QUESTION)
        self.assertTrue(result[0]['content'].startswith('案'))
        self.assertIn('截断', result[0]['content'])
        self.assertLess(len(result[0]['content']), 24100)
        self.assertEqual(len(trim_history(HISTORY * 15, QUESTION)), 20)

    def test_only_current_tail_question_is_removed(self):
        self.assertEqual(trim_history(HISTORY, HISTORY[0]['content']), HISTORY)

    def test_owned_database_history_is_ordered_and_deduplicated(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = object()
        chain = db.query.return_value.filter.return_value.order_by.return_value.limit.return_value
        chain.all.return_value = [SimpleNamespace(**m) for m in reversed(
            HISTORY + [{'role': 'user', 'content': QUESTION}])]
        owner = uuid4()
        self.assertEqual(load_conversation_history(db, owner, str(uuid4()), QUESTION), HISTORY)
        filters = db.query.return_value.filter.call_args_list[0].args
        self.assertEqual(filters[1].right.value, owner)

    def test_missing_or_other_users_session_cannot_load_messages(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with self.assertRaises(HTTPException) as error:
            load_conversation_history(db, uuid4(), str(uuid4()), QUESTION)
        self.assertEqual(error.exception.status_code, 404)
        self.assertEqual(db.query.call_count, 1)

    def test_model_receives_assistant_answer_and_current_question_once(self):
        client = MagicMock()
        client.chat.completions.create.return_value = iter([
            SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop')])])
        with patch('service.chat_service.OpenAI', return_value=client), patch(
            'service.chat_service.tiktoken.get_encoding', return_value=MagicMock()
        ):
            sessions = MagicMock()
            service = ChatService(MagicMock(), MagicMock(), sessions)
            list(service.get_chat_completion(None, QUESTION, [], history_messages=HISTORY))
        messages = client.chat.completions.create.call_args.kwargs['messages']
        self.assertEqual(messages[1:3], HISTORY)
        self.assertEqual(sum(QUESTION in m['content'] for m in messages), 1)
        self.assertIn('不必拒答', messages[0]['content'])
        sessions.get_messages_for_prompt.assert_not_called()
        sessions.add_message.assert_not_called()

    def test_research_query_preserves_case_and_preferences(self):
        query = contextualize_research_query(QUESTION, HISTORY)
        for text in ('案例A', '低成本', QUESTION, '不是外部事实来源'):
            self.assertIn(text, query)
        self.assertEqual(contextualize_research_query(QUESTION, []), QUESTION)


class ContextRouteTests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(chat_router.router)
        self.app.include_router(research_router.router)
        self.user = SimpleNamespace(id=uuid4())
        self.db = MagicMock()
        self.service = MagicMock()
        self.service.rerank_documents.return_value = []
        self.service.get_chat_completion.return_value = iter(['event: end\ndata: [DONE]\n\n'])
        self.sessions = MagicMock()
        self.app.dependency_overrides[chat_router.get_db] = lambda: self.db
        self.app.dependency_overrides[chat_router.get_current_user] = lambda: self.user
        self.app.dependency_overrides[chat_router.get_services] = lambda: {
            'chat_service': self.service, 'session_service': self.sessions, 'default_dataset_id': '',
        }
        self.app.dependency_overrides[research_router.get_research_service] = lambda: {}
        self.client = TestClient(self.app)

    def test_all_chat_endpoints_keep_web_session_and_forward_history(self):
        for path in ('/chat/completion', '/chat/completion/v1', '/chat/completion/v3'):
            with self.subTest(path=path), patch.object(
                chat_router, 'load_conversation_history', return_value=HISTORY
            ) as loader:
                session_id = str(uuid4())
                self.service.get_chat_completion.return_value = iter(['data: done\n\n'])
                response = self.client.post(path, json={
                    'session_id': session_id, 'question': QUESTION,
                    'search_knowledge': False, 'search_web': False,
                })
                self.assertEqual(response.status_code, 200, response.text)
                loader.assert_called_once_with(self.db, self.user.id, session_id, QUESTION)
                call = self.service.get_chat_completion.call_args.kwargs
                self.assertEqual(call['history_messages'], HISTORY)
                self.assertIsNone(call['session_id'])
                self.sessions.create_session.assert_not_called()

    def test_research_passes_persisted_history_without_changing_checkpoint_id(self):
        captured = {}
        async def research(**kwargs):
            captured.update(kwargs)
            yield 'data: [DONE]\n\n'
        service = SimpleNamespace(research=research)
        session_id = str(uuid4())
        with patch.object(research_router, 'load_conversation_history', return_value=HISTORY), patch.object(
            research_router, 'get_research_service_v2', return_value=service
        ):
            response = self.client.post('/research/stream', json={
                'session_id': session_id, 'query': QUESTION, 'search_modes': ['web'],
            })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn(HISTORY[1]['content'], captured['query'])
        self.assertEqual(captured['session_id'], session_id)

    def test_legacy_api_never_silently_replaces_unknown_session(self):
        self.app.dependency_overrides[chat_router.get_current_user] = lambda: None
        self.sessions.get_session.return_value = None
        response = self.client.post('/chat/completion', json={'session_id': str(uuid4()), 'question': QUESTION})
        self.assertEqual(response.status_code, 404)
        self.sessions.create_session.assert_not_called()


if __name__ == '__main__':
    unittest.main()

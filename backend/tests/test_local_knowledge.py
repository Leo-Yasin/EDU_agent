"""Regression coverage for owned uploads -> direct cited document QA; no network calls."""
import asyncio
import hashlib
import importlib
import json
import logging
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import MagicMock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from models.knowledge import KnowledgeBase, Document
from service.local_knowledge_service import LocalKnowledgeService, select_chunks
from service.chat_service import ChatService
from service.deep_research_v2.agents.scout import DeepScout

chat_router = importlib.import_module('router.chat_router')
research_router = importlib.import_module('router.research_router')


def chunk(index, content, doc_id='book', **extra):
    return dict(id=f'{doc_id}-{index}', doc_id=doc_id, filename='教材.pdf',
                chunk_index=index, content=content, _collection='kb_test', **extra)


class LocalRetrievalTests(unittest.TestCase):
    def setUp(self):
        self.user = uuid4()
        self.kb = Obj(id=uuid4(), name='Test Book', user_id=self.user)
        self.doc = Obj(id=uuid4(), filename='教材.pdf', knowledge_base_id=self.kb.id)
        self.db = MagicMock()
        self.owned_query, self.names_query, self.documents_query = MagicMock(), MagicMock(), MagicMock()
        self.owned_query.filter.return_value.all.return_value = [self.kb]
        self.names_query.all.return_value = [self.kb]
        self.documents_query.filter.return_value.all.return_value = [self.doc]
        self.db.query.side_effect = [self.owned_query, self.names_query, self.documents_query]

    def test_scope_uses_upload_collection_and_filename_hash_and_completed_owner_filter(self):
        scope = LocalKnowledgeService(self.db).research_scope(self.user, [str(self.kb.id)])
        self.assertEqual(scope, [{'collection': 'kb_test_book',
                                 'doc_ids': [hashlib.md5(self.doc.filename.encode()).hexdigest()],
                                 'filenames': [self.doc.filename]}])
        filters = self.documents_query.filter.call_args.args
        self.assertEqual(filters[1].right.value, self.user)
        self.assertEqual(filters[2].right.value, 'completed')

    def test_unowned_selection_is_rejected_before_reading_vector_store(self):
        with patch('service.local_knowledge_service.get_milvus_service') as milvus:
            with self.assertRaises(HTTPException) as error:
                LocalKnowledgeService(self.db).retrieve('诗词', self.user, [str(uuid4())])
        self.assertEqual(error.exception.status_code, 404)
        milvus.assert_not_called()
        self.assertEqual(self.db.query.call_count, 1)

    def test_legacy_collection_collision_fails_closed(self):
        other = Obj(id=uuid4(), name='test_book')
        self.names_query.all.return_value = [self.kb, other]
        with self.assertRaises(HTTPException) as error:
            LocalKnowledgeService(self.db).resolve_scope(self.user)
        self.assertEqual(error.exception.status_code, 409)

    def test_retrieval_rejects_stale_doc_ids_and_returns_real_pg_source_links(self):
        doc_hash = hashlib.md5(self.doc.filename.encode()).hexdigest()
        milvus = MagicMock()
        milvus.get_scoped_chunks.return_value = [
            chunk(0, '古诗三首，作者甲', doc_hash),
            chunk(1, '原文下一段', doc_hash),
            chunk(0, '古诗，其他用户私有内容', 'unowned'),
        ]
        milvus.search.return_value = [{'id': f'{doc_hash}-0', 'score': .9}]
        with patch('service.local_knowledge_service.get_milvus_service', return_value=milvus), patch(
            'service.local_knowledge_service.generate_embedding', return_value=[.1, .2]
        ):
            refs = LocalKnowledgeService(self.db).retrieve('古诗有哪些', self.user)
        self.assertEqual(len(refs), 2)
        self.assertTrue(all('其他用户' not in ref['content'] for ref in refs))
        self.assertEqual(refs[0]['document_id'], str(self.doc.id))
        self.assertIn(f'kb_id={self.kb.id}&doc_id={self.doc.id}&chunk_index=0', refs[0]['link'])
        self.assertEqual(refs[0]['id'], 1)
        self.assertEqual(milvus.search.call_args.kwargs['doc_ids'], [doc_hash])

    def test_poem_list_recovers_headings_and_neighbors_without_vector_api(self):
        rows = [chunk(0, '目录 古诗三首'), chunk(1, '作品甲 作者甲'),
                chunk(2, '第一单元'), chunk(3, '日积月累'), chunk(4, '作品乙 作者乙'),
                chunk(5, '下一单元'), chunk(0, '无关词语', 'other')]
        result = select_chunks('五年级上册有哪些古诗词', rows)
        self.assertTrue({0, 1, 3, 4}.issubset({r['chunk_index'] for r in result}))
        self.assertFalse(any(r['doc_id'] == 'other' for r in result))

    def test_embedding_failure_still_returns_scoped_literal_evidence(self):
        milvus = MagicMock()
        milvus.get_scoped_chunks.return_value = [chunk(0, '日积月累 古诗', hashlib.md5(self.doc.filename.encode()).hexdigest())]
        with patch('service.local_knowledge_service.get_milvus_service', return_value=milvus), patch(
            'service.local_knowledge_service.generate_embedding', return_value=None
        ):
            refs = LocalKnowledgeService(self.db).retrieve('有哪些古诗', self.user)
        self.assertEqual(len(refs), 1)
        milvus.search.assert_not_called()


class LocalAnswerTests(unittest.TestCase):
    def service(self):
        service = ChatService.__new__(ChatService)
        service.openai_api_key, service.openai_base_url, service.openai_model = 'test', 'https://test.invalid', 'test'
        service.session_service = MagicMock()
        return service

    def test_empty_local_result_does_not_call_model_or_invent_answer(self):
        with patch('service.chat_service.OpenAI') as model:
            events = list(self.service().get_chat_completion(None, '有哪些诗', [], knowledge_only=True))
        self.assertIn('未在你所选知识库', events[0])
        self.assertIn('[DONE]', events[-1])
        model.assert_not_called()

    def test_direct_prompt_has_history_and_only_cited_sources_keep_original_ids(self):
        client = MagicMock()
        client.chat.completions.create.return_value = iter([
            Obj(choices=[Obj(finish_reason=None, delta=Obj(content='作品乙，作者乙 ##2$$'))]),
            Obj(choices=[Obj(finish_reason='stop')]),
        ])
        refs = [dict(id=i, source='knowledge', content_with_weight=f'切片{i}') for i in (1, 2)]
        history = [{'role': 'assistant', 'content': '上一轮篇目'}]
        service = self.service()
        with patch('service.chat_service.OpenAI', return_value=client):
            events = list(service.get_chat_completion(None, '它的作者是谁', refs,
                                                      history_messages=history, knowledge_only=True))
        messages = client.chat.completions.create.call_args.kwargs['messages']
        self.assertIn('不写行业研究报告', messages[0]['content'])
        self.assertIn('没有可靠页码就不输出页码', messages[0]['content'])
        self.assertEqual(messages[1], history[0])
        documents = json.loads(events[-2].split('data: ')[1])['documents']
        self.assertEqual([r['id'] for r in documents], [2])
        service.session_service.add_message.assert_not_called()


class LocalRoutesTests(unittest.TestCase):
    def setUp(self):
        self.app, self.db, self.chat = FastAPI(), MagicMock(), MagicMock()
        self.user = Obj(id=uuid4())
        self.app.include_router(chat_router.router)
        self.app.include_router(research_router.router)
        self.app.dependency_overrides[chat_router.get_db] = lambda: self.db
        self.app.dependency_overrides[chat_router.get_services] = lambda: {'chat_service': self.chat}
        self.app.dependency_overrides[research_router.get_research_service] = lambda: {}
        self.client = TestClient(self.app)

    def test_local_qa_requires_login(self):
        response = self.client.post('/chat/knowledge', json={'question': '古诗有哪些'})
        self.assertEqual(response.status_code, 401)
        self.chat.get_chat_completion.assert_not_called()

    def test_local_route_forwards_owned_scope_and_context_without_legacy_or_web_retrieval(self):
        self.app.dependency_overrides[chat_router.get_current_user_required] = lambda: self.user
        self.chat.get_chat_completion.return_value = iter(['event: end\ndata: [DONE]\n\n'])
        sid, kid = str(uuid4()), str(uuid4())
        history = [{'role': 'assistant', 'content': '上轮答案'}]
        refs = [{'source': 'knowledge', 'content': '原文'}]
        with patch.object(chat_router, 'load_conversation_history', return_value=history), patch(
            'service.local_knowledge_service.LocalKnowledgeService.retrieve', return_value=refs
        ) as retrieve:
            response = self.client.post('/chat/knowledge', json={
                'question': '继续', 'session_id': sid, 'knowledge_base_ids': [kid]})
        self.assertEqual(response.status_code, 200)
        retrieve.assert_called_once_with('继续', self.user.id, [kid], history)
        self.assertTrue(self.chat.get_chat_completion.call_args.kwargs['knowledge_only'])
        self.chat.retrieve_from_web.assert_not_called()
        self.chat.retrieve_from_knowledge_base.assert_not_called()

    def test_old_local_only_research_payload_cannot_launch_report_agents(self):
        with patch.object(research_router, 'get_research_service_v2') as research:
            response = self.client.post('/research/stream', json={'query': '有哪些古诗', 'search_modes': ['local']})
        self.assertEqual(response.status_code, 400)
        research.assert_not_called()

    def test_hybrid_research_receives_only_owned_upload_scope(self):
        captured = {}
        async def research(**kwargs):
            captured.update(kwargs)
            yield 'data: [DONE]\n\n'
        self.app.dependency_overrides[research_router.get_current_user] = lambda: self.user
        scope = [{'collection': 'kb_owned', 'doc_ids': ['hash'], 'filenames': ['教材.pdf']}]
        with patch.object(research_router, 'load_conversation_history', return_value=[]), patch(
            'service.local_knowledge_service.LocalKnowledgeService.research_scope', return_value=scope
        ), patch.object(research_router, 'get_research_service_v2', return_value=Obj(research=research)):
            response = self.client.post('/research/stream', json={'query': '教育', 'search_modes': ['web', 'local']})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(captured['local_scope'], scope)

    def test_scout_uses_requested_collection_instead_of_hardcoded_index(self):
        scout = DeepScout.__new__(DeepScout)
        scout.logger, scout.milvus_service = logging.getLogger('local-test'), MagicMock()
        scout.milvus_service.search.return_value = [dict(filename='教材.pdf', content='原文', score=.8),
                                                    dict(filename='他人.pdf', content='不应读取', score=.9)]
        with patch('service.deep_research_v2.agents.scout.MILVUS_AVAILABLE', True), patch(
            'service.deep_research_v2.agents.scout.generate_embedding', return_value=[.1]
        ):
            results = asyncio.run(scout._execute_local_search('古诗', state={'local_knowledge_scope': [
                dict(collection='kb_owned', doc_ids=['hash'], filenames=['教材.pdf'])]}))
        self.assertEqual(len(results), 1)
        self.assertEqual(scout.milvus_service.search.call_args.kwargs['collection_name'], 'kb_owned')
        self.assertEqual(scout.milvus_service.search.call_args.kwargs['doc_ids'], ['hash'])


if __name__ == '__main__':
    unittest.main()

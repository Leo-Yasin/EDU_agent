"""Storage identity survives display-name edits; legacy recovery never guesses."""
import asyncio
import hashlib
import importlib
import io
import os
import sys
import unittest
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import MagicMock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from fastapi import BackgroundTasks, FastAPI, HTTPException, UploadFile
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from core.knowledge_schema import ensure_knowledge_storage_schema
from schemas.knowledge import KnowledgeBaseUpdate
from service.knowledge_storage import collection_for_kb, resolve_knowledge_collection

route = importlib.import_module('router.knowledge_router')


class KnowledgeStorageTests(unittest.TestCase):
    def setUp(self):
        self.kb = Obj(id=uuid4(), name='人教版教材', vector_collection=None)
        self.doc = Obj(filename='教材.pdf')
        self.doc_hash = hashlib.md5(self.doc.filename.encode()).hexdigest()
        self.db, self.milvus = MagicMock(), MagicMock()
        self.db.query.return_value.filter.return_value.all.return_value = []
        self.db.query.return_value.filter.return_value.first.return_value = None
        self.milvus.collection_exists.return_value = False
        self.milvus.list_collections.return_value = ['kb_test1']
        self.milvus.get_scoped_chunks.return_value = [{'filename': self.doc.filename, 'doc_id': self.doc_hash}]

    def test_recovers_original_collection_after_chinese_rename_then_persists_binding(self):
        result = resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus)
        self.assertEqual(result, 'kb_test1')
        self.assertEqual(self.kb.vector_collection, 'kb_test1')
        self.db.commit.assert_called_once()
        self.kb.name = '再次改名'
        self.milvus.reset_mock()
        self.assertEqual(resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus), 'kb_test1')
        self.milvus.list_collections.assert_not_called()
        self.milvus.get_scoped_chunks.assert_not_called()

    def test_new_empty_bases_use_unique_ids_without_contacting_milvus(self):
        other = Obj(id=uuid4(), name=self.kb.name, vector_collection=None)
        with patch('service.knowledge_storage.get_milvus_service') as milvus:
            first = resolve_knowledge_collection(self.db, self.kb, [])
            second = resolve_knowledge_collection(self.db, other, [])
        self.assertEqual(first, collection_for_kb(self.kb.id))
        self.assertNotEqual(first, second)
        milvus.assert_not_called()

    def test_ambiguous_legacy_name_does_not_bind_or_read(self):
        self.kb.name = 'Test1'
        self.db.query.return_value.filter.return_value.all.return_value = [
            Obj(id=uuid4(), name='test1', vector_collection=None)]
        with self.assertRaises(HTTPException) as error:
            resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus)
        self.assertEqual(error.exception.status_code, 409)
        self.db.commit.assert_not_called()
        self.milvus.get_scoped_chunks.assert_not_called()

    def test_same_filename_in_another_kb_prevents_inferred_ownership(self):
        self.db.query.return_value.filter.return_value.first.return_value = Obj(id=uuid4())
        with self.assertRaises(HTTPException) as error:
            resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus)
        self.assertEqual(error.exception.status_code, 409)
        self.db.commit.assert_not_called()
        self.milvus.get_scoped_chunks.assert_not_called()

    def test_multiple_matching_collections_require_explicit_repair(self):
        self.milvus.list_collections.return_value = ['kb_test1', 'kb_test2']
        with self.assertRaises(HTTPException) as error:
            resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus)
        self.assertEqual(error.exception.status_code, 409)
        self.assertIsNone(self.kb.vector_collection)
        self.db.commit.assert_not_called()

    def test_collection_already_bound_to_another_kb_cannot_be_recovered(self):
        self.db.query.return_value.filter.return_value.all.return_value = [
            Obj(id=uuid4(), name='其他库', vector_collection='kb_test1')]
        with self.assertRaises(HTTPException) as error:
            resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus)
        self.assertEqual(error.exception.status_code, 409)
        self.milvus.get_scoped_chunks.assert_not_called()

    def test_milvus_outage_is_an_explicit_service_error(self):
        self.milvus.collection_exists.side_effect = ConnectionError('offline')
        with self.assertLogs('service.knowledge_storage', level='ERROR'), self.assertRaises(HTTPException) as error:
            resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus)
        self.assertEqual(error.exception.status_code, 503)

    def test_conflicting_concurrent_binding_is_rolled_back(self):
        self.db.commit.side_effect = IntegrityError('unique index', {}, Exception())
        self.db.refresh.side_effect = lambda kb: setattr(kb, 'vector_collection', None)
        with self.assertRaises(HTTPException) as error:
            resolve_knowledge_collection(self.db, self.kb, [self.doc], self.milvus)
        self.assertEqual(error.exception.status_code, 409)
        self.db.rollback.assert_called_once()

    def test_schema_upgrade_is_idempotent_and_preserves_existing_names(self):
        engine = create_engine('sqlite://')
        with engine.begin() as connection:
            connection.execute(text('CREATE TABLE knowledge_bases (id TEXT PRIMARY KEY, name TEXT)'))
            connection.execute(text("INSERT INTO knowledge_bases VALUES ('1', '人教版教材')"))
        for _ in range(2):
            ensure_knowledge_storage_schema(engine)
        with engine.connect() as connection:
            self.assertEqual(connection.execute(text('SELECT name, vector_collection FROM knowledge_bases')).one(),
                             ('人教版教材', None))
        self.assertTrue(next(i for i in inspect(engine).get_indexes('knowledge_bases')
                             if i['name'] == 'uq_knowledge_bases_vector_collection')['unique'])


class KnowledgeChunkRoutesTests(unittest.TestCase):
    def setUp(self):
        self.user = Obj(id=uuid4())
        self.kb = Obj(id=uuid4(), user_id=self.user.id, name='人教版教材', vector_collection='kb_test1',
                      description=None, document_count=1, created_at=datetime.now(), updated_at=datetime.now())
        self.doc = Obj(id=uuid4(), filename='教材.pdf', status='completed', chunk_count=3)
        self.db = MagicMock()
        kb_query, doc_query, docs_query = MagicMock(), MagicMock(), MagicMock()
        kb_query.filter.return_value.first.return_value = self.kb
        doc_query.filter.return_value.first.return_value = self.doc
        docs_query.filter.return_value.all.return_value = [self.doc]
        self.db.query.side_effect = [kb_query, doc_query, docs_query]
        self.app = FastAPI()
        self.app.include_router(route.router)
        self.app.dependency_overrides[route.get_db] = lambda: self.db
        self.app.dependency_overrides[route.get_current_user_required] = lambda: self.user
        self.client = TestClient(self.app)
        self.path = f'/knowledge-bases/{self.kb.id}/documents/{self.doc.id}/chunks'

    def test_renamed_kb_returns_original_chunks_in_order_with_owned_doc_filter(self):
        doc_hash = hashlib.md5(self.doc.filename.encode()).hexdigest()
        milvus = MagicMock()
        milvus.get_scoped_chunks.return_value = [
            dict(chunk_index=i, content=f'切片{i}', filename=self.doc.filename, doc_id=doc_hash) for i in [2, 0, 1]]
        milvus.get_scoped_chunks.return_value.append(dict(chunk_index=9, content='其他文件', filename='其他.pdf', doc_id='other'))
        with patch.object(route, 'get_milvus_service', return_value=milvus):
            response = self.client.get(self.path)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['chunk_count'], 3)
        self.assertEqual([r['index'] for r in response.json()['chunks']], [0, 1, 2])
        self.assertEqual(milvus.get_scoped_chunks.call_args.args, ('kb_test1', [doc_hash]))

    def test_milvus_failure_never_looks_like_success_with_zero_chunks(self):
        with patch.object(route, 'get_milvus_service', side_effect=ConnectionError('offline')), self.assertLogs(
            'router.knowledge_router', level='ERROR'
        ):
            response = self.client.get(self.path)
        self.assertEqual(response.status_code, 503)
        self.assertNotIn('chunk_count', response.json())

    def test_recorded_chunks_missing_from_storage_is_reported_as_conflict(self):
        milvus = MagicMock()
        milvus.get_scoped_chunks.return_value = []
        with patch.object(route, 'get_milvus_service', return_value=milvus):
            response = self.client.get(self.path)
        self.assertEqual(response.status_code, 409)

    def test_missing_or_unowned_kb_is_rejected_before_touching_milvus(self):
        self.db.query.side_effect = None
        self.db.query.return_value.filter.return_value.first.return_value = None
        with patch.object(route, 'get_milvus_service') as milvus:
            response = self.client.get(self.path)
        self.assertEqual(response.status_code, 404)
        milvus.assert_not_called()

    def test_future_upload_passes_fixed_collection_to_background_processor(self):
        self.db.query.side_effect = None
        self.db.query.return_value.filter.return_value.first.return_value = self.kb
        self.db.query.return_value.filter.return_value.all.return_value = []
        self.db.refresh.side_effect = lambda doc: setattr(doc, 'id', uuid4())
        tasks = BackgroundTasks()
        filename = f'knowledge-storage-test-{uuid4().hex}.pdf'
        path = os.path.join(route.UPLOAD_DIR, f'{self.kb.id}_{filename}')
        try:
            asyncio.run(route.upload_document(str(self.kb.id), tasks,
                        UploadFile(filename=filename, file=io.BytesIO(b'test fixture')), self.user, self.db))
            self.assertEqual(tasks.tasks[0].args[2], 'kb_test1')
        finally:
            Path(path).unlink(missing_ok=True)

    def test_display_rename_keeps_persisted_storage_name(self):
        kb_query, duplicate_query = MagicMock(), MagicMock()
        kb_query.filter.return_value.first.return_value = self.kb
        duplicate_query.filter.return_value.first.return_value = None
        self.db.query.side_effect = [kb_query, duplicate_query]
        asyncio.run(route.update_knowledge_base(str(self.kb.id), KnowledgeBaseUpdate(name='新的中文名称'), self.user, self.db))
        self.assertEqual(self.kb.name, '新的中文名称')
        self.assertEqual(self.kb.vector_collection, 'kb_test1')


if __name__ == '__main__':
    unittest.main()

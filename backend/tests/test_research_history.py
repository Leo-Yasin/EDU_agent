"""Research history persistence regressions; no external API calls."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from service.checkpoint_service import CheckpointService
from service.deep_research_v2.service import DeepResearchV2Service
from service.research_history import save_research_reply


class ResearchHistoryTests(unittest.TestCase):
    def test_checkpoint_can_be_serialized_by_real_json_encoder(self):
        from datetime import datetime
        from enum import Enum
        class Phase(Enum):
            WRITING = 'writing'
        state = {'_message_queue': asyncio.Queue(), '_user_id': 'runtime-only',
                 'phase': Phase.WRITING, 'final_report': '报告',
                 'nested': {'_runtime': object(), 'at': datetime(2026, 11, 15)}}
        clean = CheckpointService()._clean_state_for_storage(state)
        json.dumps(clean)  # PostgreSQL's JSON serializer has no default=str handler.
        self.assertNotIn('_message_queue', clean)
        self.assertEqual(clean['phase'], 'writing')
        self.assertEqual(clean['nested']['at'], '2026-11-15T00:00:00')
        self.assertIn('_message_queue', state)

    def test_backend_saves_before_emitting_completed_report(self):
        captured = []
        async def events(*args, **kwargs):
            yield {'type': 'research_complete', 'final_report': '报告', 'references': []}
        service = DeepResearchV2Service.__new__(DeepResearchV2Service)
        service.graph = SimpleNamespace(run=events)
        with patch('service.deep_research_v2.service.get_research_question_id', return_value='q1'), patch(
            'service.deep_research_v2.service.save_research_reply', side_effect=lambda *a, **k: captured.append(a) or True
        ):
            async def read():
                async for event in service.research('研究', session_id='s1', user_id='u1'):
                    if 'research_complete' in event:
                        self.assertEqual(len(captured), 1)
                        self.assertTrue(json.loads(event[6:])['history_saved'])
            asyncio.run(read())

    def test_save_failure_is_reported_for_frontend_fallback(self):
        async def events(*args, **kwargs):
            yield {'type': 'research_complete', 'final_report': '报告'}
        service = DeepResearchV2Service.__new__(DeepResearchV2Service)
        service.graph = SimpleNamespace(run=events)
        with patch('service.deep_research_v2.service.get_research_question_id', return_value='q1'), patch(
            'service.deep_research_v2.service.save_research_reply', return_value=False
        ):
            async def read():
                return [e async for e in service.research('研究', session_id='s1')]
            events = asyncio.run(read())
        self.assertFalse(json.loads(events[0][6:])['history_saved'])
        self.assertIn('报告', events[0])

    def test_repeat_completion_updates_same_turn_instead_of_duplicating(self):
        db = MagicMock()
        session = SimpleNamespace(id=uuid4())
        question = SimpleNamespace(id=uuid4())
        reply = SimpleNamespace(content='旧稿', references_data={})
        db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = session
        db.query.return_value.filter.return_value.order_by.return_value.first.return_value = question
        db.query.return_value.filter.return_value.first.return_value = reply
        with patch('service.research_history.SessionLocal', return_value=db):
            self.assertTrue(save_research_reply(str(session.id), str(uuid4()), '修订稿', [], str(question.id)))
        self.assertEqual(reply.content, '修订稿')
        self.assertEqual(reply.references_data['research_reply_to'], str(question.id))
        db.add.assert_not_called()
        db.commit.assert_called_once()

    def test_frontend_fallback_updates_the_same_reply_through_session_route(self):
        import importlib
        from datetime import datetime
        from schemas.chat import MessageCreate
        route = importlib.import_module('router.session_router')
        sid, qid, uid, reply_id = uuid4(), uuid4(), uuid4(), uuid4()
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = SimpleNamespace(id=sid)
        reply = SimpleNamespace(id=reply_id, session_id=sid, role='assistant', content='报告',
                                thinking=None, references_data={'research_reply_to':str(qid)},
                                image_results=None, created_at=datetime.utcnow())
        payload = MessageCreate(role='assistant', content='报告', references_data={
            'chat_type':'deepsearch', 'research_reply_to':str(qid),
            'research_snapshot':{'charts':[{'id':'c1'}]},
        })
        with patch('service.research_history.upsert_research_reply', return_value=reply) as upsert:
            response = asyncio.run(route.add_message(str(sid), payload, SimpleNamespace(id=uid), db))
        self.assertEqual(response.id, str(reply_id))
        self.assertEqual(upsert.call_args.args[-1]['charts'][0]['id'], 'c1')
        db.add.assert_not_called()
        db.commit.assert_called_once()

    def test_cannot_persist_into_unowned_session(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.with_for_update.return_value.first.return_value = None
        with patch('service.research_history.SessionLocal', return_value=db):
            self.assertFalse(save_research_reply(str(uuid4()), str(uuid4()), '报告', [], str(uuid4())))
        db.add.assert_not_called()
        db.commit.assert_not_called()


if __name__ == '__main__':
    unittest.main()

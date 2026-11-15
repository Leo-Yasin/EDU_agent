"""Offline coverage of per-answer artifacts, including results without extracted facts."""
import asyncio
import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'app'))
from service.research_artifacts import ResearchArtifacts, merge_research_snapshots
from service.deep_research_v2.service import DeepResearchV2Service


class ResearchArtifactsTests(unittest.TestCase):
    def test_raw_search_hits_accumulate_and_deduplicate(self):
        capture = ResearchArtifacts()
        capture.observe({'type':'search_results','content':{'results':[{'url':'https://a.invalid','title':'A'}], 'isIncremental':True}})
        capture.observe({'type':'search_results','content':{'results':[{'url':'https://b.invalid','title':'B'}]}})
        capture.observe({'type':'search_results','content':{'results':[{'url':'https://a.invalid','snippet':'updated'}]}})
        results = capture.snapshot()['search_results']
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['title'], 'A')
        self.assertEqual(results[0]['snippet'], 'updated')

    def test_preserves_graph_chart_options_and_revised_section(self):
        capture = ResearchArtifacts()
        capture.observe({'type':'knowledge_graph','content':{'graph':{'nodes':[{'id':'n1','name':'教育'}], 'edges':[]}}})
        chart = {'id':'chart1', 'echarts_option':{'series':[{'type':'bar','data':[3,5]}]}}
        for _ in range(2): capture.observe({'type':'charts','content':{'charts':[chart]}})
        for content in ['draft', 'revised']:
            capture.observe({'type':'section_content','content':{'section_id':'s1','section_title':'章节一','content':content}})
        capture.observe({'type':'research_step','content':{'step_type':'researching','status':'running','stats':{'results_count':2}}})
        capture.observe({'type':'research_complete','final_report':'最终报告'})
        snapshot = capture.snapshot()
        self.assertEqual(snapshot['knowledge_graph']['nodes'][0]['name'], '教育')
        self.assertEqual(snapshot['charts'], [chart])
        self.assertEqual(snapshot['sections'][0]['content'], 'revised')
        self.assertEqual(snapshot['research_steps'][0]['type'], 'searching')
        self.assertEqual(snapshot['research_steps'][0]['status'], 'completed')
        snapshot['charts'].clear()
        self.assertEqual(len(capture.snapshot()['charts']), 1)
        json.dumps(capture.snapshot())

    def test_partial_client_snapshot_cannot_clear_saved_artifacts(self):
        existing = {'charts':[{'id':'c1','title':'已保存图表'}],
                    'knowledge_graph':{'nodes':[{'id':'n1'}],'edges':[]},
                    'search_results':[{'url':'https://saved.invalid'}]}
        merged = merge_research_snapshots(existing, {'charts':[], 'knowledge_graph':{'nodes':[], 'edges':[]}})
        self.assertEqual(merged['charts'], existing['charts'])
        self.assertEqual(merged['knowledge_graph'], existing['knowledge_graph'])
        self.assertEqual(len(merged['search_results']), 1)
        images = merge_research_snapshots({'charts':[{'id':'server-id','image_base64':'same-image'}]},
                                         {'charts':[{'id':'browser-id','image_base64':'same-image'}]})
        self.assertEqual(len(images['charts']), 1)

    def test_single_generated_image_chart_is_also_preserved(self):
        capture = ResearchArtifacts()
        event = {'type':'chart','content':{'title':'生成图表','chart_type':'generated','image_base64':'test-base64'}}
        capture.observe(event)
        capture.observe(event)
        charts = capture.snapshot()['charts']
        self.assertEqual(len(charts), 1)
        self.assertEqual(charts[0]['image_base64'], 'test-base64')
        self.assertEqual(charts[0]['type'], 'generated')

    def test_each_research_run_owns_an_independent_snapshot(self):
        first, second = ResearchArtifacts(), ResearchArtifacts()
        first.observe({'type':'search_results','content':{'results':[{'title':'只属于第一轮'}]}})
        self.assertEqual(second.snapshot()['search_results'], [])

    def test_service_persists_and_emits_the_same_full_snapshot(self):
        async def events(*args, **kwargs):
            yield {'type':'search_results','content':{'results':[{'title':'原始网页','url':'https://example.invalid'}]}}
            yield {'type':'knowledge_graph','content':{'graph':{'nodes':[{'id':'n1','name':'教育政策'}], 'edges':[]}}}
            yield {'type':'charts','content':{'charts':[{'id':'c1','echarts_option':{'series':[]}}]}}
            yield {'type':'research_complete','final_report':'报告'}
        service = DeepResearchV2Service.__new__(DeepResearchV2Service)
        service.graph = SimpleNamespace(run=events)
        with patch('service.deep_research_v2.service.get_research_question_id', return_value='q1'), patch(
            'service.deep_research_v2.service.save_research_reply', return_value=True
        ) as save:
            async def run():
                return [e async for e in service.research('问题', session_id='s1', user_id='u1')]
            output = asyncio.run(run())
        stored = save.call_args.kwargs['research_snapshot']
        event = json.loads(output[-2][6:])
        self.assertEqual(event['research_snapshot'], stored)
        self.assertEqual(len(stored['charts']), 1)
        self.assertEqual(len(stored['search_results']), 1)
        self.assertEqual(len(stored['knowledge_graph']['nodes']), 1)

"""Per-run presentation artifacts captured from the research event stream."""
from copy import deepcopy
import json
import hashlib


class ResearchArtifacts:
    def __init__(self):
        self.data = {'version': 1, 'research_steps': [], 'search_results': [],
                     'knowledge_graph': {'nodes': [], 'edges': []}, 'charts': [],
                     'sections': [], 'streaming_report': ''}

    def observe(self, event):
        kind = event.get('type')
        content = event.get('content')
        content = content if isinstance(content, dict) else event
        if kind == 'research_step':
            step = deepcopy(content)
            step['type'] = step.get('step_type') or step.get('type')
            if step['type'] == 'researching':
                step['type'] = 'searching'
            if step['type']:
                self._upsert('research_steps', step, lambda x: x.get('type'))
        elif kind == 'search_results':
            # Keep every discovered source, including raw hits absent from extracted facts.
            for result in content.get('results', []):
                self._upsert('search_results', deepcopy(result),
                             lambda x: x.get('url') or x.get('link') or x.get('id') or x.get('title'))
        elif kind == 'knowledge_graph':
            graph = content.get('graph', content)
            self.data['knowledge_graph'] = deepcopy(graph)
            if content.get('stats'):
                self.data['knowledge_graph']['stats'] = deepcopy(content['stats'])
        elif kind == 'charts':
            for chart in content.get('charts', []):
                self._upsert('charts', deepcopy(chart),
                             lambda x: x.get('image_base64') or x.get('image') or x.get('id') or json.dumps(x, sort_keys=True))
        elif kind == 'chart':
            chart = deepcopy(content)
            chart['type'] = chart.get('chart_type') or chart.get('type') or 'generated'
            chart['image_base64'] = chart.get('image_base64') or chart.get('image')
            chart['id'] = chart.get('id') or 'image_' + hashlib.sha256(
                json.dumps(chart, sort_keys=True).encode()
            ).hexdigest()[:16]
            self._upsert('charts', chart, lambda x: x.get('image_base64') or x.get('id'))
        elif kind == 'section_content':
            section = {'id': content.get('section_id') or content.get('section_title'),
                       'title': content.get('section_title', ''), 'content': content.get('content', ''),
                       'wordCount': content.get('word_count', 0)}
            self._upsert('sections', section, lambda x: x.get('id'))
        elif kind == 'research_complete':
            self.data['streaming_report'] = event.get('final_report', '')
            for step in self.data['research_steps']:
                step['status'] = 'completed'

    def _upsert(self, key, value, identity):
        for i, existing in enumerate(self.data[key]):
            if identity(existing) == identity(value):
                self.data[key][i] = {**existing, **value}
                return
        self.data[key].append(value)

    def snapshot(self):
        return deepcopy(self.data)


def merge_research_snapshots(existing, incoming):
    """A late/partial client write must not erase artifacts already saved by the server."""
    capture = ResearchArtifacts()
    for source in (existing or {}, incoming or {}):
        for step in source.get('research_steps', []):
            capture.observe({'type': 'research_step', 'content': step})
        capture.observe({'type': 'search_results', 'content': {'results': source.get('search_results', [])}})
        capture.observe({'type': 'charts', 'content': {'charts': source.get('charts', [])}})
        graph = source.get('knowledge_graph') or {}
        if graph.get('nodes') or graph.get('edges'):
            capture.observe({'type': 'knowledge_graph', 'content': {'graph': graph}})
        for section in source.get('sections', []):
            capture._upsert('sections', deepcopy(section), lambda row: row.get('id'))
        if source.get('streaming_report'):
            capture.data['streaming_report'] = source['streaming_report']
    return capture.snapshot()

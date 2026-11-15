"""仅执行隔离的本地逻辑；不导入 app_main，不连接数据库，不调用模型。
从仓库根目录运行 python docs/comp5511/offline_checks.py。
这些是现状诊断实验，observed=True 表示观察到描述的行为，不表示产品通过测试。
"""
from __future__ import annotations
import ast
import asyncio
import importlib.util
import json
import pathlib
import sys
from typing import Any, Dict
sys.stdout.reconfigure(encoding='utf-8')

ROOT = pathlib.Path(__file__).resolve().parents[2]
RESULTS = []

def record(name, observed, detail):
    RESULTS.append(dict(name=name, observed=bool(observed), detail=detail))

def method(path, class_name, method_name):
    tree = ast.parse((ROOT / path).read_text(encoding='utf-8-sig'))
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    fn = next(n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == method_name)
    module = ast.Module(body=[fn], type_ignores=[])
    ns = dict(json=json, Dict=Dict, Any=Any)
    exec(compile(ast.fix_missing_locations(module), str(path), 'exec'), ns)
    return ns[method_name]

cleaner = method('backend/app/service/checkpoint_service.py', 'CheckpointService', '_clean_state_for_storage')
queue = asyncio.Queue()
clean = cleaner(None, {'phase': 'planning', '_message_queue': queue})
try:
    json.dumps(clean)
    record('checkpoint_queue_serialization', False, 'JSON 编码成功')
except TypeError as exc:
    record('checkpoint_queue_serialization', clean['_message_queue'] is queue, str(exc))

path = ROOT / 'backend/app/service/smart_analyzer.py'
spec = importlib.util.spec_from_file_location('isolated_smart_analyzer', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
result = module.SmartDataAnalyzer().analyze([
    {'year': 2022, 'revenue': 100}, {'year': 2023, 'revenue': 120},
    {'year': 2024, 'revenue': 150}], analysis_type='trend')
record('trend_statistics_shadowing', result.get('success') is False and 'mean' in str(result.get('error')), result)

scout = (ROOT / 'backend/app/service/deep_research_v2/agents/scout.py').read_text(encoding='utf-8')
record('scout_first_three_static', 'pending_sections[:3]' in scout, '静态检查：只调度 pending_sections[:3]；不代表完成真实检索。')
graph = (ROOT / 'backend/app/service/deep_research_v2/graph.py').read_text(encoding='utf-8')
record('manual_runner_static', 'self._run_simplified' in graph, '静态检查：公开异步运行路径调用 _run_simplified。')
reference = {'title': 'fixture', 'link': 'https://example.org/source'}
frontend_link = reference.get('url') or reference.get('source_url') or ''
record('reference_contract_fixture', frontend_link == '', {'backend': reference, 'frontend_link': frontend_link, 'scope': '等价字段映射夹具；不是浏览器集成测试'})
raw = '行业'.encode('utf-8')
broken = raw[:1].decode('utf-8', errors='replace') + raw[1:].decode('utf-8', errors='replace')
record('utf8_chunk_fixture', broken != '行业', {'separate_decode': broken, 'whole_decode': raw.decode(), 'scope': 'UTF-8 分块原理夹具；浏览器须用 TextDecoder stream:true 验证'})
out = pathlib.Path(__file__).with_name('offline_results.json')
out.write_text(json.dumps({'scope': 'isolated local diagnostics; no network, DB or LLM', 'results': RESULTS}, ensure_ascii=False, indent=2), encoding='utf-8')
print(json.dumps(RESULTS, ensure_ascii=False, indent=2))
sys.exit(0 if all(r['observed'] for r in RESULTS) else 1)

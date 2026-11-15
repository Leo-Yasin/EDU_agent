"""教育主题离线回归：仅标准库，隔离模型/数据库/外部 API。

运行：python -m unittest discover -s backend/tests -v
真实源码方法以 AST 提取执行，查询层使用内存模拟；不启动应用或写数据库。
"""
import ast
from datetime import datetime, timedelta
from pathlib import Path
import sys
import types
from typing import Any, Dict, List, Optional
import unittest

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))

from config.industry_config import DEFAULT_INDUSTRY_ID, get_all_industries, get_industry_config
from config.education_demo_data import DEMO_SOURCE, education_demo_data


class Field:
    def __init__(self, name):
        self.name = name

    def __eq__(self, value):
        return lambda row: row[self.name] == value

    def desc(self):
        return self


class NewsModel:
    industry_id = Field("industry_id")
    category = Field("category")
    collected_at = Field("collected_at")


class BiddingModel:
    industry_id = Field("industry_id")
    collected_at = Field("collected_at")
    province = Field("province")


class Record:
    def __init__(self, data):
        self.data = data

    def to_dict(self):
        return self.data


class Query:
    def __init__(self, rows):
        self.rows = list(rows)

    def order_by(self, *args):
        return self

    def filter(self, predicate):
        self.rows = [row for row in self.rows if predicate(row)]
        return self

    def offset(self, offset):
        self.rows = self.rows[offset:]
        return self

    def limit(self, limit):
        self.rows = self.rows[:limit]
        return self

    def count(self):
        return len(self.rows)

    def all(self):
        return [Record(row) for row in self.rows]


class DB:
    def __init__(self, news=(), bids=()):
        self.rows = {NewsModel: list(news), BiddingModel: list(bids)}

    def query(self, model):
        return Query(self.rows[model])


def isolated_service(methods):
    """只执行指定源码方法，避免导入服务的联网/数据库依赖。"""
    source = (APP / "service/news_collection_service.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    cls = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "NewsCollectionService")
    cls.bases = []
    cls.body = [node for node in cls.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in methods]
    module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
    context = dict(Optional=Optional, List=List, Dict=Dict, Any=Any,
                   IndustryNews=NewsModel, BiddingInfo=BiddingModel,
                   get_industry_config=get_industry_config)
    exec(compile(module, str(APP / "service/news_collection_service.py"), "exec"), context)
    return context["NewsCollectionService"]()


class EducationThemeTests(unittest.TestCase):
    def test_only_education_is_listed(self):
        self.assertEqual(DEFAULT_INDUSTRY_ID, "education")
        self.assertEqual(get_all_industries(), [{"id": "education", "name": "教育行业",
            "description": "教育政策、教育数字化、智慧校园与教育科技研究"}])

    def test_legacy_and_unknown_ids_fall_back(self):
        for key in (None, "", "education", "smart_transportation", "finance", "healthcare", "energy", "unknown"):
            with self.subTest(key=key):
                self.assertEqual(get_industry_config(key).id, "education")

    def test_news_listing_excludes_legacy_even_without_id(self):
        service = isolated_service({"get_news_list"})
        service.db = DB(news=[{"industry_id": "finance", "category": "新闻"},
                              {"industry_id": "education", "category": "政策"},
                              {"industry_id": "education", "category": "新闻"}])
        for key in (None, "finance", "unknown", "education"):
            items, count = service.get_news_list(industry_id=key)
            self.assertEqual(count, 2)
            self.assertTrue(all(row["industry_id"] == "education" for row in items))
        items, count = service.get_news_list(category="政策")
        self.assertEqual(count, 1)
        self.assertEqual(items[0]["category"], "政策")

    def test_bidding_listing_excludes_legacy(self):
        # 本测试不启用公告类型分支，仅为兼容方法内部的延迟 import 提供 or_。
        sqlalchemy = types.ModuleType("sqlalchemy")
        sqlalchemy.or_ = lambda *predicates: lambda row: any(p(row) for p in predicates)
        old = sys.modules.get("sqlalchemy")
        sys.modules["sqlalchemy"] = sqlalchemy
        try:
            service = isolated_service({"get_bidding_list"})
            service.db = DB(bids=[{"industry_id": "energy", "province": "北京"},
                                  {"industry_id": "education", "province": "北京"}])
            rows, total = service.get_bidding_list(province="北京", industry_id="energy")
            self.assertEqual(total, 1)
            self.assertEqual(rows[0]["industry_id"], "education")
        finally:
            if old is None:
                del sys.modules["sqlalchemy"]
            else:
                sys.modules["sqlalchemy"] = old

    def test_old_data_does_not_block_education_initialization(self):
        service = isolated_service({"has_data"})
        service.db = DB(news=[{"industry_id": "finance"}], bids=[{"industry_id": "energy"}])
        self.assertFalse(service.has_data())
        service.db = DB(news=[{"industry_id": "education"}])
        self.assertTrue(service.has_data())

    def test_collection_persists_resolved_id_and_stats_resolve_default(self):
        tree = ast.parse((APP / "service/news_collection_service.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef))
        for name in ("get_news_stats", "get_bidding_stats"):
            method = next(n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == name)
            text = ast.unparse(method)
            self.assertIn("industry_id = get_industry_config(industry_id).id", text)
        for name in ("collect_news", "collect_bidding"):
            method = next(n for n in cls.body if isinstance(n, ast.AsyncFunctionDef) and n.name == name)
            constructors = [node for node in ast.walk(method) if isinstance(node, ast.Call)
                            and isinstance(node.func, ast.Name) and node.func.id in {"IndustryNews", "BiddingInfo"}]
            self.assertTrue(constructors)
            for constructor in constructors:
                value = next(k.value for k in constructor.keywords if k.arg == "industry_id")
                self.assertEqual(ast.unparse(value), "industry_config.id")

    def test_demo_data_cannot_look_like_verified_real_statistics(self):
        stats, companies, policies = education_demo_data()
        self.assertTrue(all("虚构" in row["source"] for row in stats))
        self.assertTrue(all("虚构" in row["company_name"] and row["data_source"] == DEMO_SOURCE for row in companies))
        self.assertTrue(all("虚构" in row["policy_name"] and "虚构" in row["summary"] for row in policies))

    def test_text2sql_mock_marks_every_row(self):
        tree = ast.parse((APP / "service/text2sql_service.py").read_text(encoding="utf-8"))
        cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Text2SQLService")
        cls.bases = []
        cls.body = [n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name == "_get_mock_data"]
        module = ast.fix_missing_locations(ast.Module(body=[cls], type_ignores=[]))
        from typing import Tuple
        context = dict(List=List, Dict=Dict, Tuple=Tuple, Optional=Optional)
        exec(compile(module, "isolated_text2sql_mock", "exec"), context)
        service = context["Text2SQLService"]()
        for query in ("SELECT * FROM industry_stats ORDER BY year", "SELECT * FROM company_data", "SELECT * FROM policy_data"):
            rows, columns, error = service._get_mock_data(query)
            self.assertIsNone(error)
            self.assertIn("is_demo", columns)
            self.assertTrue(all(row["is_demo"] for row in rows))
            self.assertTrue(all(set(row) == set(columns) for row in rows))


if __name__ == "__main__":
    unittest.main()

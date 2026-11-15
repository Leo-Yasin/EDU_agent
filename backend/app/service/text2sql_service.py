# Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
# 未经授权，禁止转售或仿制。

"""
Text2SQL Service - 自然语言转 SQL 查询服务

功能：
1. 将自然语言问题转换为 SQL 查询
2. 安全验证 SQL 语句
3. 执行查询并返回结构化数据
4. 自动推荐可视化类型
"""

import json
import logging
import re
from typing import Dict, Any, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum
from openai import OpenAI
from config.llm_config import get_default_model, get_completion_options

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


class QueryIntent(Enum):
    """查询意图类型"""
    STATS = "stats"  # 统计查询
    TREND = "trend"  # 趋势分析
    COMPARISON = "comparison"  # 对比分析
    DETAIL = "detail"  # 详情查询


@dataclass
class SQLResult:
    """SQL 查询结果"""
    success: bool
    sql: str
    explanation: str
    data: List[Dict]
    columns: List[str]
    visualization_hint: str
    error: Optional[str] = None


class Text2SQLService:
    """
    Text2SQL 服务

    将自然语言问题转换为 SQL 查询，支持：
    - 自动 Schema 推断
    - SQL 安全验证
    - 查询结果格式化
    - 可视化推荐
    """

    # 安全配置
    ALLOWED_KEYWORDS = [
        'SELECT', 'FROM', 'WHERE', 'GROUP BY', 'ORDER BY', 'LIMIT',
        'JOIN', 'LEFT JOIN', 'RIGHT JOIN', 'INNER JOIN', 'ON',
        'AND', 'OR', 'NOT', 'IN', 'LIKE', 'BETWEEN',
        'AS', 'DISTINCT', 'HAVING', 'UNION',
        'COUNT', 'SUM', 'AVG', 'MAX', 'MIN',
        'YEAR', 'MONTH', 'DATE', 'CAST', 'COALESCE',
        'ASC', 'DESC', 'NULLS', 'FIRST', 'LAST',
        'CASE', 'WHEN', 'THEN', 'ELSE', 'END',
        'IS', 'NULL', 'TRUE', 'FALSE'
    ]

    FORBIDDEN_KEYWORDS = [
        'DROP', 'DELETE', 'UPDATE', 'INSERT', 'TRUNCATE',
        'ALTER', 'CREATE', 'GRANT', 'REVOKE',
        'EXEC', 'EXECUTE', 'XP_', 'SP_',
        '--', '/*', '*/', ';--', 'UNION ALL SELECT',
        'INFORMATION_SCHEMA', 'SYS.', 'SYSOBJECTS',
        'WAITFOR', 'DELAY', 'BENCHMARK', 'SLEEP'
    ]

    # 数据库 Schema 定义
    SCHEMA_DEFINITION = """
可查询的教育演示数据表（字段沿用通用数据模型，以兼容现有接口）：

1. industry_stats（教育统计演示表）
   id UUID；industry_name VARCHAR（教育行业）；metric_name VARCHAR；metric_value FLOAT；
   unit VARCHAR；year INTEGER；quarter INTEGER（可空）；month INTEGER（可空）；
   region VARCHAR；source VARCHAR；notes TEXT；created_at TIMESTAMP。
   示例指标：数字校园试点学校数（所）、数字教学资源数（项）、教师培训参与人数（人）。

2. company_data（教育科技企业演示表）
   id UUID；company_name VARCHAR；stock_code VARCHAR；industry VARCHAR（教育行业）；
   sub_industry VARCHAR（智慧校园/数字教育资源）；revenue FLOAT（亿元）；
   net_profit FLOAT（亿元）；gross_margin FLOAT（%）；market_cap FLOAT（亿元）；
   employees INTEGER；market_share FLOAT（%）；year INTEGER；quarter INTEGER；data_source VARCHAR。

3. policy_data（教育政策演示表）
   id UUID；policy_name VARCHAR；policy_number VARCHAR；department VARCHAR；
   level VARCHAR；publish_date DATE；effective_date DATE；category VARCHAR；
   industry VARCHAR（教育行业）；summary TEXT；impact_level VARCHAR。

样例全部虚构，仅用于本地 SQL 功能验证，不代表真实教育统计、企业或政策：
- 虚构示范区数字校园试点学校数：2022 年 80 所、2023 年 100 所、2024 年 125 所、2025 年 150 所。
- 虚构教育科技甲、虚构教学资源乙为演示公司，未上市，不对应真实证券代码。
- 虚构示范区数字校园试点方案（演示）、教师数字素养培训计划（演示）为虚构政策。
不得把以上演示值作为真实行业事实；实际数据库可能为空，应以查询结果为准。
"""

    TEXT2SQL_PROMPT = """你是一个专业的 SQL 专家。请根据用户的自然语言问题生成安全的 PostgreSQL 查询语句。

{schema}

用户问题: {question}
查询意图: {intent}

生成要求:
1. 只生成 SELECT 查询，禁止任何修改操作 (UPDATE/DELETE/INSERT/DROP等)
2. 使用标准 PostgreSQL 语法
3. 结果限制在 100 条以内
4. 合理使用聚合函数和 GROUP BY
5. 对于趋势分析，使用 ORDER BY year, quarter
6. 对于对比分析，确保数据可比较

请严格按照以下 JSON 格式返回:
{{
    "sql": "生成的SQL语句",
    "explanation": "SQL查询的解释说明",
    "expected_columns": ["列名1", "列名2"],
    "visualization_hint": "推荐的可视化类型 (line/bar/pie/table/none)",
    "confidence": 0.95
}}

注意:
- 如果问题无法转换为有效SQL，返回 sql 为空字符串并在 explanation 中说明原因
- visualization_hint 选择依据:
  - line: 时间序列/趋势数据
  - bar: 分类比较数据
  - pie: 占比/构成数据
  - table: 详细列表数据
  - none: 单一数值或无法可视化
"""

    def __init__(
        self,
        llm_api_key: str,
        llm_base_url: str,
        db_connection_string: Optional[str] = None,
        model: str = None
    ):
        """
        初始化 Text2SQL 服务

        Args:
            llm_api_key: LLM API 密钥
            llm_base_url: LLM API 基础 URL
            db_connection_string: 数据库连接字符串
            model: 使用的模型
        """
        self.llm_api_key = llm_api_key
        self.llm_base_url = llm_base_url
        self.db_connection_string = db_connection_string
        self.model = model or get_default_model()
        self.client = OpenAI(api_key=llm_api_key, base_url=llm_base_url)
        self.db_engine = None

        # 初始化数据库连接
        if db_connection_string:
            self._init_db_connection()

    def _init_db_connection(self):
        """初始化数据库连接"""
        try:
            from sqlalchemy import create_engine
            self.db_engine = create_engine(
                self.db_connection_string,
                pool_size=5,
                max_overflow=10,
                pool_pre_ping=True
            )
            logging.info("Database connection initialized")
        except Exception as e:
            logging.error(f"Failed to initialize database connection: {e}")
            self.db_engine = None

    def validate_sql(self, sql: str) -> Tuple[bool, str]:
        """
        验证 SQL 安全性

        Args:
            sql: SQL 语句

        Returns:
            (是否安全, 错误信息)
        """
        if not sql or not sql.strip():
            return False, "SQL 语句为空"

        sql_upper = sql.upper().strip()

        # 检查禁止关键词
        for keyword in self.FORBIDDEN_KEYWORDS:
            if keyword in sql_upper:
                return False, f"SQL 包含禁止的关键词: {keyword}"

        # 检查是否以 SELECT 开头
        if not sql_upper.startswith('SELECT'):
            return False, "SQL 必须以 SELECT 开头"

        # 检查是否包含多条语句
        if ';' in sql[:-1]:  # 允许末尾的分号
            return False, "不允许多条 SQL 语句"

        # 检查注释
        if '--' in sql or '/*' in sql:
            return False, "SQL 中不允许注释"

        return True, ""

    def _extract_json_from_response(self, content: str) -> Dict[str, Any]:
        """
        从 LLM 响应中提取 JSON

        支持多种格式:
        1. 纯 JSON
        2. Markdown 代码块 ```json ... ```
        3. 文本中包含的 JSON

        Args:
            content: LLM 响应内容

        Returns:
            解析后的 JSON 字典
        """
        if not content:
            raise ValueError("响应内容为空")

        content = content.strip()

        # 尝试直接解析
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            pass

        # 尝试从 markdown 代码块中提取
        code_block_match = re.search(r'```(?:json)?\s*\n?([\s\S]*?)\n?```', content)
        if code_block_match:
            try:
                return json.loads(code_block_match.group(1).strip())
            except json.JSONDecodeError:
                pass

        # 尝试找到 JSON 对象
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            try:
                return json.loads(json_match.group(0))
            except json.JSONDecodeError:
                pass

        raise ValueError(f"无法从响应中提取有效的 JSON: {content[:200]}...")

    async def generate_sql(self, question: str, intent: str = "stats") -> Dict[str, Any]:
        """
        使用 LLM 生成 SQL

        Args:
            question: 自然语言问题
            intent: 查询意图

        Returns:
            生成结果
        """
        prompt = self.TEXT2SQL_PROMPT.format(
            schema=self.SCHEMA_DEFINITION,
            question=question,
            intent=intent
        )

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": "你是一个专业的 SQL 专家，擅长将自然语言转换为安全的 SQL 查询。请只返回 JSON 格式的响应，不要添加任何额外文字。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                **get_completion_options(),
            )

            content = response.choices[0].message.content
            logging.info(f"LLM response: {content[:500] if content else 'None'}...")

            if not content:
                return {
                    "sql": "",
                    "explanation": "LLM 返回空响应",
                    "expected_columns": [],
                    "visualization_hint": "none",
                    "confidence": 0.0
                }

            result = self._extract_json_from_response(content)

            return {
                "sql": result.get("sql", ""),
                "explanation": result.get("explanation", ""),
                "expected_columns": result.get("expected_columns", []),
                "visualization_hint": result.get("visualization_hint", "table"),
                "confidence": result.get("confidence", 0.5)
            }

        except ValueError as e:
            logging.error(f"Failed to extract JSON from response: {e}")
            return {
                "sql": "",
                "explanation": str(e),
                "expected_columns": [],
                "visualization_hint": "none",
                "confidence": 0.0
            }
        except json.JSONDecodeError as e:
            logging.error(f"Failed to parse LLM response: {e}")
            return {
                "sql": "",
                "explanation": f"解析响应失败: {e}",
                "expected_columns": [],
                "visualization_hint": "none",
                "confidence": 0.0
            }
        except Exception as e:
            logging.error(f"Error generating SQL: {e}")
            return {
                "sql": "",
                "explanation": f"生成 SQL 失败: {e}",
                "expected_columns": [],
                "visualization_hint": "none",
                "confidence": 0.0
            }

    def execute_sql(self, sql: str) -> Tuple[List[Dict], List[str], Optional[str]]:
        """
        安全执行 SQL 查询

        Args:
            sql: SQL 语句

        Returns:
            (数据列表, 列名列表, 错误信息)
        """
        # 验证 SQL
        is_valid, error_msg = self.validate_sql(sql)
        if not is_valid:
            return [], [], error_msg

        if not self.db_engine:
            # 返回模拟数据用于演示
            return self._get_mock_data(sql)

        try:
            from sqlalchemy import text
            with self.db_engine.connect() as conn:
                result = conn.execute(text(sql))
                columns = list(result.keys())
                data = [dict(zip(columns, row)) for row in result.fetchall()]
                return data, columns, None
        except Exception as e:
            logging.error(f"SQL execution error: {e}")
            return [], [], str(e)

    def _get_mock_data(self, sql: str) -> Tuple[List[Dict], List[str], Optional[str]]:
        """
        返回模拟数据（用于演示和测试）

        Args:
            sql: SQL 语句

        Returns:
            (数据列表, 列名列表, 错误信息)
        """
        from config.education_demo_data import education_demo_data, DEMO_SOURCE

        sql_lower = sql.lower()
        stats, companies, policies = education_demo_data()
        if 'industry_stats' in sql_lower:
            if 'year' in sql_lower and ('group by' in sql_lower or 'order by' in sql_lower):
                data = [row for row in stats if row['metric_name'] == '数字校园试点学校数']
            else:
                data = stats
            columns = ["industry_name", "metric_name", "metric_value", "unit", "year", "source", "notes"]
        elif 'company_data' in sql_lower:
            data = companies
            columns = ["company_name", "industry", "revenue", "net_profit", "market_share", "year", "data_source"]
        elif 'policy_data' in sql_lower:
            data = [{**row, "publish_date": row["publish_date"].isoformat()} for row in policies]
            columns = ["policy_name", "department", "publish_date", "industry", "summary"]
        else:
            data = [{"message": DEMO_SOURCE, "value": 100}]
            columns = ["message", "value"]

        # 模拟分支不执行 SQL，只用于 UI 演示；显式标记避免被当作真实查询结果。
        data = [{**{key: row.get(key) for key in columns}, "is_demo": True} for row in data]
        columns.append("is_demo")
        return data, columns, None

    async def query(self, question: str, intent: str = "stats") -> Dict[str, Any]:
        """
        执行 Text2SQL 查询的主入口

        Args:
            question: 自然语言问题
            intent: 查询意图

        Returns:
            查询结果
        """
        # 1. 生成 SQL
        generation_result = await self.generate_sql(question, intent)

        sql = generation_result.get("sql", "")
        if not sql:
            return {
                "success": False,
                "error": generation_result.get("explanation", "无法生成有效的 SQL"),
                "sql": "",
                "data": [],
                "columns": [],
                "visualization_hint": "none"
            }

        # 2. 验证 SQL
        is_valid, error_msg = self.validate_sql(sql)
        if not is_valid:
            return {
                "success": False,
                "error": f"SQL 验证失败: {error_msg}",
                "sql": sql,
                "data": [],
                "columns": [],
                "visualization_hint": "none"
            }

        # 3. 执行查询
        data, columns, exec_error = self.execute_sql(sql)
        if exec_error:
            return {
                "success": False,
                "error": f"查询执行失败: {exec_error}",
                "sql": sql,
                "data": [],
                "columns": columns,
                "visualization_hint": "none"
            }

        # 4. 返回结果
        return {
            "success": True,
            "sql": sql,
            "explanation": generation_result.get("explanation", ""),
            "data": data,
            "columns": columns,
            "visualization_hint": generation_result.get("visualization_hint", "table"),
            "confidence": generation_result.get("confidence", 0.5),
            "row_count": len(data)
        }


# 工厂函数
def create_text2sql_service(
    llm_api_key: str,
    llm_base_url: str,
    db_connection_string: Optional[str] = None
) -> Text2SQLService:
    """创建 Text2SQL 服务实例"""
    return Text2SQLService(
        llm_api_key=llm_api_key,
        llm_base_url=llm_base_url,
        db_connection_string=db_connection_string
    )

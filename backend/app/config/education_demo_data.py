# Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
# 未经授权，禁止转售或仿制。

"""EDUagent 教育演示数据：全部虚构，仅用于本地功能验证，不代表真实统计或政策。"""
from datetime import date

DEMO_SOURCE = "EDUagent 虚构演示数据（非真实统计）"


def education_demo_data():
    """每次返回独立数据，避免调用方修改共享样例。"""
    stats = [
        dict(industry_name="教育行业", metric_name="数字校园试点学校数", metric_value=value,
             unit="所", year=year, region="虚构示范区", source=DEMO_SOURCE,
             notes="虚构数据，仅用于趋势图和 SQL 功能演示")
        for year, value in [(2022, 80), (2023, 100), (2024, 125), (2025, 150)]
    ] + [
        dict(industry_name="教育行业", metric_name="数字教学资源数", metric_value=2400,
             unit="项", year=2025, region="虚构示范区", source=DEMO_SOURCE, notes="虚构数据"),
        dict(industry_name="教育行业", metric_name="教师培训参与人数", metric_value=1800,
             unit="人", year=2025, region="虚构示范区", source=DEMO_SOURCE, notes="虚构数据"),
    ]
    companies = [
        dict(company_name="虚构教育科技甲", stock_code="未上市（虚构）", industry="教育行业",
             sub_industry="智慧校园", revenue=1.2, net_profit=0.1, market_share=12,
             employees=120, year=2025, data_source=DEMO_SOURCE),
        dict(company_name="虚构教学资源乙", stock_code="未上市（虚构）", industry="教育行业",
             sub_industry="数字教育资源", revenue=0.8, net_profit=0.05, market_share=8,
             employees=80, year=2025, data_source=DEMO_SOURCE),
    ]
    policies = [
        dict(policy_name="虚构示范区数字校园试点方案（演示）", policy_number="DEMO-2025-01",
             department="虚构示范区教育局", level="市级", publish_date=date(2025, 1, 1),
             category="教育数字化", industry="教育行业", impact_level="一般",
             summary="虚构方案，仅验证政策查询功能；不是已发布的真实政策。"),
        dict(policy_name="虚构示范区教师数字素养培训计划（演示）", policy_number="DEMO-2025-02",
             department="虚构示范区教育局", level="市级", publish_date=date(2025, 2, 1),
             category="教师培训", industry="教育行业", impact_level="一般",
             summary="虚构计划，仅验证教育研究与数据库展示功能。"),
    ]
    return stats, companies, policies

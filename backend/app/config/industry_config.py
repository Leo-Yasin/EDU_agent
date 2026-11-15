# Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
# 未经授权，禁止转售或仿制。

"""
教育行业配置 - 定义唯一主题的搜索关键词
"""
import logging
from typing import Dict, List, Optional
from dataclasses import dataclass

logger = logging.getLogger(__name__)


@dataclass
class IndustryConfig:
    """行业配置"""
    id: str
    name: str
    description: str
    news_keywords: List[str]
    bidding_keywords: List[str]
    research_keywords: List[str]


# EDUagent 仅提供教育行业主题；保留 IndustryConfig 与查询函数兼容现有 API。
INDUSTRY_CONFIGS: Dict[str, IndustryConfig] = {
    "education": IndustryConfig(
        id="education",
        name="教育行业",
        description="教育政策、教育数字化、智慧校园与教育科技研究",
        news_keywords=[
            "教育部 政策", "教育数字化 政策", "人工智能 教育",
            "智慧校园 建设", "职业教育 政策", "高等教育 改革",
            "基础教育 课程改革", "教育科技 行业研究",
        ],
        bidding_keywords=[
            "教育信息化", "智慧校园", "教学平台",
            "数字教育资源", "教学设备", "实训教学",
        ],
        research_keywords=["教育行业", "教育数字化", "智慧校园", "人工智能教育"],
    ),
}

DEFAULT_INDUSTRY_ID = "education"


def get_industry_config(industry_id: Optional[str] = None) -> IndustryConfig:
    """
    获取行业配置

    Args:
        industry_id: 行业ID，如果为空则返回默认行业

    Returns:
        行业配置
    """
    if not industry_id:
        industry_id = DEFAULT_INDUSTRY_ID

    config = INDUSTRY_CONFIGS.get(industry_id)
    if not config:
        logger.warning(f"[industry_config] 未找到行业配置: {industry_id}, 使用默认行业")
        config = INDUSTRY_CONFIGS[DEFAULT_INDUSTRY_ID]

    logger.info(f"[industry_config] 获取行业配置: {config.name} ({config.id})")
    return config


def get_all_industries() -> List[Dict]:
    """
    获取所有行业列表

    Returns:
        行业列表
    """
    return [
        {
            "id": config.id,
            "name": config.name,
            "description": config.description,
        }
        for config in INDUSTRY_CONFIGS.values()
    ]

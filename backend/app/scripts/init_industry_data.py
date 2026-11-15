# Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
# 未经授权，禁止转售或仿制。

"""创建数据表并插入教育虚构演示样例。使用：python -m scripts.init_industry_data。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.database import engine, Base
from models import (
    User, ChatSession, ChatMessage, ChatAttachment, LongTermMemory,
    KnowledgeBase, Document, IndustryStats, CompanyData, PolicyData,
)
from config.education_demo_data import education_demo_data


def create_tables():
    Base.metadata.create_all(bind=engine)
    print("Education data tables created.")


def insert_sample_data():
    from sqlalchemy.orm import sessionmaker
    db = sessionmaker(bind=engine)()
    try:
        if db.query(IndustryStats).filter(IndustryStats.industry_name == "教育行业").first():
            print("Education sample data already exists, skipping.")
            return
        stats, companies, policies = education_demo_data()
        db.add_all([IndustryStats(**row) for row in stats])
        db.add_all([CompanyData(**row) for row in companies])
        db.add_all([PolicyData(**row) for row in policies])
        db.commit()
        print("教育演示数据已插入：全部虚构，不代表真实统计、企业或政策。")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main():
    create_tables()
    insert_sample_data()


if __name__ == "__main__":
    main()

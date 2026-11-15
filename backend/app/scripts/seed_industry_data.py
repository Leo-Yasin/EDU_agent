# Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
# 未经授权，禁止转售或仿制。

"""教育行业虚构演示数据初始化脚本。不会自动联网或把样例当作真实统计。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.database import SessionLocal, engine, Base
from models.industry_data import IndustryStats, CompanyData, PolicyData
from config.education_demo_data import education_demo_data


def seed_industry_stats(db):
    stats, _, _ = education_demo_data()
    db.add_all([IndustryStats(**row) for row in stats])
    db.commit()
    print(f"插入 {len(stats)} 条虚构教育统计演示数据")


def seed_company_data(db):
    _, companies, _ = education_demo_data()
    db.add_all([CompanyData(**row) for row in companies])
    db.commit()
    print(f"插入 {len(companies)} 条虚构教育企业演示数据")


def seed_policy_data(db):
    _, _, policies = education_demo_data()
    db.add_all([PolicyData(**row) for row in policies])
    db.commit()
    print(f"插入 {len(policies)} 条虚构教育政策演示数据")


def main():
    print("初始化 EDUagent 教育演示数据（全部虚构，不代表真实统计）")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        # 保留原脚本的显式重置行为；仅在手动执行该入口时生效。
        db.query(IndustryStats).delete()
        db.query(CompanyData).delete()
        db.query(PolicyData).delete()
        db.commit()
        seed_industry_stats(db)
        seed_company_data(db)
        seed_policy_data(db)
        print("教育演示数据初始化完成")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()

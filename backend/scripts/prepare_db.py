"""배포 서버 시작 시 DB를 준비한다: Alembic 마이그레이션 후 2024학번 공식 시드 6개를 적용한다.

시드 값은 바꾸지 않고 README 빠른 실행과 같은 순서로 기존 시드 함수를 호출만 한다.
시드는 재실행해도 같은 값을 재사용하므로(verify_fresh_db.py에서 검증) 매 시작마다 실행해도 된다.
실행: backend 폴더에서 `python -m scripts.prepare_db`
"""

from alembic.config import Config
from sqlalchemy.orm import Session

from alembic import command
from app.db import engine
from app.seed_official_ai_group import seed_verified_ai_group
from app.seed_official_category_courses import seed_verified_category_courses
from app.seed_official_common import seed_verified_common_rules
from app.seed_official_course_numbers import seed_verified_course_numbers
from app.seed_official_credits import seed_verified_credit_rules
from app.seed_official_engineering import seed_verified_engineering_rules

SEEDERS = (
    seed_verified_credit_rules,
    seed_verified_ai_group,
    seed_verified_common_rules,
    seed_verified_engineering_rules,
    seed_verified_course_numbers,
    seed_verified_category_courses,
)


def main() -> None:
    command.upgrade(Config("alembic.ini"), "head")
    with Session(engine) as session, session.begin():
        for seed in SEEDERS:
            seed(session)
    print(f"DB ready: migrations at head, {len(SEEDERS)} official seeds applied.")


if __name__ == "__main__":
    main()

"""검증된 초기 학점 데이터의 반복 적재·충돌 처리를 검증한다."""

from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import (
    GraduationRequirement,
    RequirementCategory,
    RequirementCategoryCourse,
    RequirementSource,
    SourceDocument,
)
from app.seed_official_common import seed_verified_common_rules
from app.seed_official_credits import (
    CATEGORY_METHODS,
    CREDIT_RULES,
    SOURCE_URL,
    UNVERIFIED_NOTES,
    ensure_record,
    seed_verified_credit_rules,
)
from app.services.rule_repository import get_rule_bundle


def test_credit_seed_sets_unverified_notes_and_refuses_conflicts():
    with SessionLocal() as session:
        try:
            requirements = seed_verified_credit_rules(session)
            seed_verified_credit_rules(session)
            for requirement in requirements:
                assert requirement.unverified_notes == UNVERIFIED_NOTES[requirement.program]
            # 두 프로그램 모두 판정 범위(일반 신입학) 안내 하나만 둔다.
            assert UNVERIFIED_NOTES["engineering"] == UNVERIFIED_NOTES["general"]
            assert len(UNVERIFIED_NOTES["general"]) == 1
            assert "일반 신입학 기준" in UNVERIFIED_NOTES["general"][0]
            seed_verified_common_rules(session)
            bundle = get_rule_bundle(session, 2024, "engineering", "software")
            assert [p["unverified_notes"] for p in bundle["program_results"]] == [
                UNVERIFIED_NOTES["engineering"],
                UNVERIFIED_NOTES["general"],
            ]
            requirements[0].unverified_notes = ["다른 값"]
            with pytest.raises(ValueError, match="unverified_notes conflicts"):
                seed_verified_credit_rules(session)
        finally:
            session.rollback()


def test_credit_seed_is_repeatable_and_contains_only_reviewed_scopes():
    with SessionLocal() as session:
        try:
            first = seed_verified_credit_rules(session)
            second = seed_verified_credit_rules(session)
            ids = [item.requirement_id for item in second]
            assert ids == [item.requirement_id for item in first]
            assert len(set(ids)) == 4
            assert {(item.program, item.sub_major) for item in second} == {
                ("engineering", "software"),
                ("engineering", "ai"),
                ("general", "software"),
                ("general", "ai"),
            }
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(RequirementCategory)
                    .where(
                        RequirementCategory.requirement_id.in_(ids),
                        RequirementCategory.category.in_(
                            {code for rows in CREDIT_RULES.values() for code, _, _ in rows}
                        ),
                    )
                )
                == 16
            )
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(RequirementSource)
                    .join(SourceDocument)
                    .where(
                        RequirementSource.requirement_id.in_(ids),
                        RequirementSource.review_status == "verified",
                        SourceDocument.url == SOURCE_URL,
                    )
                )
                == 4
            )
            general_ids = [item.requirement_id for item in second if item.program == "general"]
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(RequirementCategory)
                    .where(
                        RequirementCategory.requirement_id.in_(general_ids),
                        RequirementCategory.category == "basic_math_science",
                    )
                )
                == 0
            )
        finally:
            session.rollback()


def test_credit_seed_sets_category_methods_and_refuses_conflicts():
    with SessionLocal() as session:
        try:
            requirements = seed_verified_credit_rules(session)
            seed_verified_credit_rules(session)
            ids = [item.requirement_id for item in requirements]
            rows = session.scalars(
                select(RequirementCategory).where(RequirementCategory.requirement_id.in_(ids))
            ).all()
            for row in rows:
                if row.category not in CATEGORY_METHODS:
                    continue
                for name, value in CATEGORY_METHODS[row.category].items():
                    assert getattr(row, name) == value
            # 판정 방식은 설정만 하고 인정·제외 과목은 넣지 않는다(데이터 PR 범위).
            assert (
                session.scalar(
                    select(func.count())
                    .select_from(RequirementCategoryCourse)
                    .join(RequirementCategory)
                    .where(
                        RequirementCategory.requirement_id.in_(ids),
                        RequirementCategory.category.in_(CATEGORY_METHODS),
                    )
                )
                == 0
            )
            general = {
                row.category: row
                for row in rows
                if row.requirement_id
                == next(r for r in requirements if r.program == "general").requirement_id
            }
            assert general["balanced_general"].pool_overflow is True
            assert general["required_general"].pool_overflow is False
            assert general["required_general"].allowed_course_credits == [1]
            major = general["major"]
            major.classifications = ["전필"]
            with pytest.raises(ValueError, match="method conflicts"):
                seed_verified_credit_rules(session)
            major.classifications = ["전필", "전선"]
            # 설정에 없는 컬럼(묶음)에 값이 생겨도 충돌로 본다.
            major.pool_code = "unexpected_pool"
            with pytest.raises(ValueError, match="method conflicts"):
                seed_verified_credit_rules(session)
        finally:
            session.rollback()


def test_seed_conflict_does_not_overwrite_existing_value():
    with SessionLocal() as session:
        try:
            keys = {
                "admission_year": 2099,
                "program": "TEST",
                "sub_major": f"TEST-{uuid4().hex}",
            }
            record = ensure_record(session, GraduationRequirement, keys, {"total_credits": 10})
            with pytest.raises(ValueError, match="conflicts"):
                ensure_record(session, GraduationRequirement, keys, {"total_credits": 11})
            session.refresh(record)
            assert record.total_credits == 10
        finally:
            session.rollback()

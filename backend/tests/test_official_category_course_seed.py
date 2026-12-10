"""2024학번 영역별 인정·제외 과목 시드의 개수·표본 행·재실행·설계 학점·AI 검증 기록을 검증한다.

모든 변경은 테스트 끝에 롤백한다.
"""

from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import (
    Course,
    GraduationRequirement,
    RequirementCategory,
    RequirementCategoryCourse,
    RequirementSource,
    SourceDocument,
)
from app.seed_official_category_courses import (
    AI_REVIEWER,
    BASIC_MATH,
    BASIC_SCIENCE,
    ENGINEERING_SUBJECT,
    seed_verified_category_courses,
)
from app.seed_official_common import seed_verified_common_rules
from app.services.rule_repository import get_rule_bundle


@pytest.fixture
def seeded():
    with SessionLocal() as session:
        try:
            seed_verified_common_rules(session)
            seed_verified_category_courses(session)
            yield session
        finally:
            session.rollback()


def _links(session, program, sub_major, category):
    rows = session.execute(
        select(RequirementCategoryCourse, Course.name)
        .join(Course, Course.course_id == RequirementCategoryCourse.course_id)
        .join(
            RequirementCategory,
            RequirementCategory.category_id == RequirementCategoryCourse.category_id,
        )
        .join(GraduationRequirement)
        .where(
            GraduationRequirement.admission_year == 2024,
            GraduationRequirement.program == program,
            GraduationRequirement.sub_major == sub_major,
            RequirementCategory.category == category,
        )
    ).all()
    return {row.name: row.RequirementCategoryCourse for row in rows}


def test_seed_is_repeatable_with_expected_counts(seeded):
    first = seed_verified_category_courses(seeded)
    second = seed_verified_category_courses(seeded)
    assert [(r.category_id, r.course_id) for r in first] == [
        (r.category_id, r.course_id) for r in second
    ]
    # 공학 범위당 공학주제 44 + 설계 15 + 수리와자연 13 + 수학 7 + 기초과학 6 = 85
    # 일반 범위당 제외 2
    assert len(second) == 2 * 85 + 2 * 2
    assert len(ENGINEERING_SUBJECT) == 44


@pytest.mark.parametrize("sub_major", ["software", "ai"])
def test_engineering_subject_and_design_rows(seeded, sub_major):
    subject = _links(seeded, "engineering", sub_major, "engineering_subject")
    assert set(subject) == {name for name, _, _ in ENGINEERING_SUBJECT}
    assert all(
        link.relation == "include" and link.counted_credits is None for link in subject.values()
    )
    # 교과과정표에는 있으나 공학주제 표에 없는 과목은 넣지 않는다(팀 결정).
    assert "Technical Writing" not in subject and "수치해석" not in subject

    design = _links(seeded, "engineering", sub_major, "engineering_design")
    assert {name: link.counted_credits for name, link in design.items()} == {
        name: Decimal(value) for name, value, _ in ENGINEERING_SUBJECT if value > 0
    }
    assert len(design) == 15
    assert sum(link.counted_credits for link in design.values()) == 24
    assert design["공학설계입문"].counted_credits == 3
    assert design["고급C프로그래밍및설계"].counted_credits == 2
    assert design["딥러닝실습"].counted_credits == 2
    assert "자료구조" not in design


@pytest.mark.parametrize("sub_major", ["software", "ai"])
def test_basic_math_science_rows(seeded, sub_major):
    parent = _links(seeded, "engineering", sub_major, "basic_math_science")
    math = _links(seeded, "engineering", sub_major, "basic_math")
    science = _links(seeded, "engineering", sub_major, "basic_science")
    assert set(math) == set(BASIC_MATH) and len(math) == 7
    assert set(science) == set(BASIC_SCIENCE) and len(science) == 6
    assert set(parent) == set(math) | set(science)
    # 공학기초 칸 과목은 수리와자연에 넣지 않는다(팀 결정).
    assert "C프로그래밍" not in parent and "스마트사회와인공지능" not in parent


@pytest.mark.parametrize("sub_major", ["software", "ai"])
def test_general_major_excludes_c_programming_family(seeded, sub_major):
    major = _links(seeded, "general", sub_major, "major")
    assert set(major) == {"C프로그래밍", "스마트사회와인공지능"}
    assert all(link.relation == "exclude" for link in major.values())
    bundle = get_rule_bundle(seeded, 2024, "general", sub_major)
    category = next(
        row for row in bundle["program_results"][0]["categories"] if row["code"] == "major"
    )
    assert len(category["exclude_course_ids"]) == 2
    assert category["include_courses"] == []


@pytest.mark.parametrize("program", ["engineering", "general"])
@pytest.mark.parametrize("sub_major", ["software", "ai"])
def test_full_seed_leaves_no_pending_categories(seeded, program, sub_major):
    bundle = get_rule_bundle(seeded, 2024, program, sub_major)
    assert bundle["pending_data"] == []
    assert bundle["data_complete"] is True


def test_ai_cross_check_records_name_the_model_not_a_person(seeded):
    reviews = seeded.scalars(
        select(RequirementSource).where(RequirementSource.reviewer == AI_REVIEWER)
    ).all()
    # 공학 2범위 x 출처 3개 + 일반 2범위 x 출처 1개
    assert len(reviews) == 8
    assert AI_REVIEWER == "AI(Claude Opus 5.5)"
    for review in reviews:
        assert review.review_status == "verified"
        assert review.reviewed_on == date(2026, 12, 10)
        assert "AI 교차검증" in review.note
        url = seeded.get(SourceDocument, review.source_id).url
        assert url.startswith("local-file:")


def test_conflicting_link_stops_without_overwrite(seeded):
    link = _links(seeded, "engineering", "ai", "engineering_design")["알고리즘"]
    link.counted_credits = Decimal(3)
    seeded.flush()
    with pytest.raises(ValueError, match="RequirementCategoryCourse conflicts"):
        seed_verified_category_courses(seeded)
    assert link.counted_credits == 3

"""2024학번 영역 과목의 과목번호·학점 시드 저장·재실행·학점 보완 규칙과 /evaluate 매칭을 검증한다.

/evaluate 입력은 가상 학생의 이수 행이다. 학정번호는 형식 예시이며 실제 개인 자료가 아니다.
모든 변경은 테스트 끝에 롤백한다.
"""

from datetime import date
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal, engine, get_db
from app.main import app
from app.models import Course, CourseNumber, SourceDocument
from app.seed_official_common import seed_verified_common_rules
from app.seed_official_course_numbers import (
    BYLAW_TABLE_KEY,
    COURSE_CREDITS,
    COURSE_GUIDE_KEY,
    COURSE_NUMBERS,
    CURRICULUM_KEY,
    DEPARTMENT,
    SOURCES,
    seed_verified_course_numbers,
)
from app.seed_official_credits import REVIEW_DATE, SOURCE_URL

SPOT_NUMBERS = {
    "2957": "공학설계입문",
    "1183": "이산수학",
    "1186": "이산수학",
    "0019": "C프로그래밍",
    "5924": "스마트사회와인공지능",
    "4432": "스마트사회와인공지능",
    "8297": "스마트사회와인공지능",
    "0448": "디지털논리",
    "3682": "심화전공실습",
    "3683": "딥러닝실습",
    "0819": "선형대수학",
    "9753": "대학물리학1",
    "7466": "대학화학",
}
HELD_MSC = ("대학화학및실험1", "기초수학및연습", "확률및불규칙신호론")


@pytest.fixture
def session():
    with SessionLocal() as session:
        try:
            yield session
        finally:
            session.rollback()


def _course(session, name):
    return session.execute(select(Course).filter_by(name=name, department=DEPARTMENT)).scalar_one()


def _numbers(session):
    rows = session.execute(
        select(CourseNumber, Course.name)
        .join(Course, Course.course_id == CourseNumber.course_id)
        .where(CourseNumber.course_number.in_([row[1] for row in COURSE_NUMBERS]))
    ).all()
    return {row.CourseNumber.course_number: (row.CourseNumber, row.name) for row in rows}


def _source(session, key):
    return session.execute(
        select(SourceDocument).filter_by(
            url=SOURCES[key]["url"], retrieved_on=SOURCES[key]["retrieved_on"]
        )
    ).scalar_one()


def test_seed_stores_confirmed_numbers_and_is_repeatable(session):
    first = seed_verified_course_numbers(session)
    second = seed_verified_course_numbers(session)
    assert [row.course_number_id for row in first] == [row.course_number_id for row in second]
    # 공학주제 44과목 47개 번호 + MSC 13과목 13개 번호
    assert len(second) == len(COURSE_NUMBERS) == 60
    assert len({name for name, *_ in COURSE_NUMBERS}) == len(COURSE_CREDITS) == 57

    stored = _numbers(session)
    assert len(stored) == 60
    assert {number: stored[number][1] for number in SPOT_NUMBERS} == SPOT_NUMBERS
    for row, _ in stored.values():
        assert row.review_status == "verified"
        assert row.reviewer == "원용"
        assert row.reviewed_on == date(2026, 11, 27)
        assert row.note
    # 여러 번호가 같은 과목 하나를 가리킨다.
    assert stored["1183"][0].course_id == stored["1186"][0].course_id
    assert len({stored[n][0].course_id for n in ("5924", "4432", "8297")}) == 1
    assert len({row.course_id for row, _ in stored.values()}) == 57
    # 번호를 확인하지 못한 MSC 3과목은 과목도 만들지 않는다.
    for name in HELD_MSC:
        assert session.execute(select(Course).filter_by(name=name)).first() is None


def test_number_sources_are_local_copies_or_private(session):
    seed_verified_course_numbers(session)
    stored = _numbers(session)
    urls = {session.get(SourceDocument, row.source_id).url for row, _ in stored.values()}
    expected = {"curriculum", "same_course", "transcript", "timetable", "owner_record"}
    assert urls == {SOURCES[key]["url"] for key in expected}
    assert all(url.startswith(("local-file:", "private:")) for url in urls)
    assert "비공개" in _source(session, "transcript").title
    assert session.get(SourceDocument, stored["9753"][0].source_id).url.startswith("private:")


def test_credits_match_sources_and_existing_values_are_kept(session):
    seed_verified_course_numbers(session)
    for name, credits, _ in COURSE_CREDITS:
        assert _course(session, name).credits == credits
    # 기존 검증 값은 바뀌지 않는다.
    assert _course(session, "딥러닝실습").credits == 2
    assert _course(session, "대학화학").credits is None
    legacy = session.execute(
        select(SourceDocument).filter_by(url=SOURCE_URL, retrieved_on=REVIEW_DATE)
    ).scalar_one()
    curriculum = _source(session, CURRICULUM_KEY)
    for name in ("공학설계입문", "고급C프로그래밍및설계", "이산수학", "산학협력캡스톤설계1"):
        assert _course(session, name).source_id == curriculum.source_id
    bylaw = _source(session, BYLAW_TABLE_KEY)
    for name in ("C프로그래밍", "스마트사회와인공지능"):
        assert _course(session, name).source_id == bylaw.source_id
    assert _course(session, "공학수학1").source_id == _source(session, COURSE_GUIDE_KEY).source_id
    assert all(
        _course(session, name).source_id != legacy.source_id for name, _, _ in COURSE_CREDITS
    )


def test_conflicting_existing_credits_stop_without_overwrite(session):
    seed_verified_course_numbers(session)
    course = _course(session, "공학설계입문")
    course.credits = 2
    session.flush()
    with pytest.raises(ValueError, match="공학설계입문/credits"):
        seed_verified_course_numbers(session)
    assert course.credits == 2


def test_number_already_on_another_course_stops(session):
    seed_verified_course_numbers(session)
    other = Course(name=f"TEST-{uuid4().hex[:8]}", department="TEST")
    session.add(other)
    session.flush()
    row = session.execute(select(CourseNumber).filter_by(course_number="2957")).scalar_one()
    row.course_id = other.course_id
    session.flush()
    with pytest.raises(ValueError, match="CourseNumber conflicts"):
        seed_verified_course_numbers(session)


@pytest.fixture
def client():
    """실제 2024 시드를 SAVEPOINT 세션에 적재하고 get_db 대신 주입한다."""
    with engine.connect() as connection:
        outer = connection.begin()
        session = SessionLocal(bind=connection, join_transaction_mode="create_savepoint")
        try:
            seed_verified_common_rules(session)
            seed_verified_course_numbers(session)
            session.flush()
            app.dependency_overrides[get_db] = lambda: session
            yield TestClient(app)
        finally:
            app.dependency_overrides.pop(get_db, None)
            session.close()
            outer.rollback()


def _row(code, name="가상 입력 과목명", credits=3):
    return {
        "year": 2024,
        "term": "1",
        "course_code": code,
        "name": name,
        "category": "교선",
        "credits": credits,
        "grade": "A0",
        "is_retake": False,
    }


def _evaluate(client, courses, sub_major="ai"):
    response = client.post(
        "/evaluate",
        json={
            "admission_year": 2024,
            "program": "engineering",
            "sub_major": sub_major,
            "thesis_passed": True,
            "topcit_taken": True,
            "courses": courses,
        },
    )
    assert response.status_code == 200
    return response.json()


def _group(body, code):
    engineering = body["program_results"][0]
    return next(group for group in engineering["course_groups"] if group["id"] == code)


@pytest.mark.parametrize(
    ("code", "group"),
    [
        ("I030-1-0019-02", "required_c_programming"),
        ("0000-1-0019-05", "required_c_programming"),
        ("0000-1-5924-01", "required_smart_ai"),
        ("I030-1-4432-01", "required_smart_ai"),
        ("0000-1-8297-01", "required_smart_ai"),
        ("I030-2-1183-01", "required_discrete_math"),
        ("I000-2-1186-01", "required_discrete_math"),
        ("I000-1-2957-01", "required_engineering_design_intro"),
        ("I030-1-5714-01", "required_advanced_c"),
        ("I030-4-8995-01", "required_capstone"),
        ("I030-4-8996-01", "required_capstone"),
    ],
)
def test_klas_course_code_matches_engineering_group_by_number(client, code, group):
    # 과목명이 시드 이름과 달라도 학정번호의 가운데 4자리로 매칭한다.
    body = _evaluate(client, [_row(code)])
    assert _group(body, group)["completed_count"] == 1

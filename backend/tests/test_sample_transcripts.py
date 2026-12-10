"""가상 샘플 성적조회 mhtml(samples/)을 파싱해 실제 2024 시드로 판정하고 페르소나별 결과를 확인한다.

샘플은 scripts/make_sample_mhtml.py가 만든다. 커밋된 파일이 생성 결과와 같은지도 확인한다.
"""

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal, engine, get_db
from app.main import app
from app.seed_official_ai_group import seed_verified_ai_group
from app.seed_official_category_courses import seed_verified_category_courses
from app.seed_official_common import seed_verified_common_rules
from app.seed_official_course_numbers import seed_verified_course_numbers
from app.seed_official_credits import seed_verified_credit_rules
from app.seed_official_engineering import seed_verified_engineering_rules
from app.services.transcript_parser import parse_transcript
from scripts.make_sample_mhtml import PERSONAS, SAMPLES_DIR, render_mhtml


@pytest.fixture(scope="module")
def client():
    """공식 시드를 적재한 SAVEPOINT 세션. 모듈이 끝나면 전부 롤백한다."""
    with engine.connect() as connection:
        outer = connection.begin()
        db = SessionLocal(bind=connection, join_transaction_mode="create_savepoint")
        try:
            for seed in (
                seed_verified_credit_rules,
                seed_verified_ai_group,
                seed_verified_common_rules,
                seed_verified_engineering_rules,
                seed_verified_course_numbers,
                seed_verified_category_courses,
            ):
                seed(db)
            db.flush()
            app.dependency_overrides[get_db] = lambda: db
            yield TestClient(app)
        finally:
            app.dependency_overrides.pop(get_db, None)
            db.close()
            outer.rollback()


def _parse(filename):
    result = parse_transcript((SAMPLES_DIR / filename).read_bytes())
    assert result.admission_year == 2024
    return result


def _evaluate(client, courses, sub_major="software", done=True, planned=False):
    body = {
        "include_planned": planned,
        "admission_year": 2024,
        "program": "engineering",
        "sub_major": sub_major,
        "thesis_passed": done,
        "topcit_taken": done,
        "courses": [course.model_dump() for course in courses],
    }
    response = client.post("/evaluate", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def _program(body, program):
    return next(row for row in body["program_results"] if row["program"] == program)


def _category(body, program, category_id):
    return next(row for row in _program(body, program)["categories"] if row["id"] == category_id)


def _numbers(row):
    return row["required"], row["earned"], row["remaining"], row["status"]


@pytest.mark.parametrize("persona", PERSONAS, ids=lambda persona: persona.filename)
def test_committed_sample_matches_generator(persona):
    assert (SAMPLES_DIR / persona.filename).read_bytes() == render_mhtml(persona)


def test_met_engineering_software(client):
    result = _parse("sample_met_engineering_software.mhtml")
    assert result.parse_warnings == []
    body = _evaluate(client, result.courses)
    assert body["graduation_status"] == "met"
    for program in body["program_results"]:
        assert program["status"] == "met"
        assert program["total"]["earned"] == 134
        assert all(row["status"] == "met" for row in program["categories"]), program
        assert all(group["status"] == "met" for group in program["course_groups"]), program
    assert _category(body, "engineering", "engineering_design")["earned"] == 12
    assert _numbers(_category(body, "general", "major")) == (60, 60, 0, "met")
    # 시드에 있는 과목은 모두 학정번호로 매칭되고, 교양(광운인되기·교선)만 매칭 실패로 남는다.
    # 공학 범위에서 매칭된 전공 행은 일반 범위 기준으로도 매칭 실패로 알리지 않는다.
    liberal = {c.name for c in result.courses if c.name == "광운인되기" or c.category == "교선"}
    liberal -= {"대학수학및연습1", "대학수학및연습2", "대학물리학1", "대학물리학2"}
    assert {row["name"] for row in body["unmatched_courses"]} == liberal
    assert all(
        row["reason"] == "과목 데이터에서 찾지 못했습니다." for row in body["unmatched_courses"]
    )
    assert not any("매칭하지 못한 과목은 제외 여부" in w for w in body["warnings"])


def test_design_short(client):
    body = _evaluate(client, _parse("sample_design_short.mhtml").courses)
    assert _numbers(_category(body, "engineering", "engineering_design")) == (12, 9, 3, "unmet")
    for program in ("engineering", "general"):
        total = _program(body, program)["total"]
        assert (total["required"], total["earned"], total["status"]) == (133, 130, "unmet")
        assert _program(body, program)["status"] == "unmet"
    assert _category(body, "engineering", "engineering_subject")["status"] == "met"
    assert _category(body, "general", "major")["status"] == "met"
    assert body["graduation_status"] == "unmet"


def test_general_major_short(client):
    body = _evaluate(client, _parse("sample_general_major_short.mhtml").courses)
    assert _program(body, "engineering")["status"] == "met"
    assert _numbers(_category(body, "general", "major")) == (60, 57, 3, "unmet")
    assert _program(body, "general")["status"] == "unmet"
    assert body["graduation_status"] == "unmet"


def test_in_progress_ai(client):
    result = _parse("sample_in_progress_ai.mhtml")
    current = [c for c in result.courses if (c.year, c.term) == (2026, "2")]
    assert current and all(c.grade is None for c in current)
    # 데이터베이스 원 성적은 삭제예정이지만 재수강 성적이 아직 없어 그대로 읽고 경고한다.
    # 페이지는 최근 학기부터 나오므로 응답 순서도 최근 학기부터다.
    database = [c for c in result.courses if c.name == "데이터베이스"]
    assert [(c.grade, c.is_retake) for c in database] == [(None, True), ("D0", False)]
    assert len(result.parse_warnings) == 1
    assert [c.grade for c in result.courses if c.name == "자료구조"] == ["B+", "C+(삭제)"]

    body = _evaluate(client, result.courses, sub_major="ai", done=False)
    group = next(r for r in body["common_requirements"] if r["id"] == "sub_major_required")
    assert (group["status"], group["required_count"], group["completed_count"]) == ("unmet", 3, 2)
    assert body["graduation_status"] == "unmet"
    excluded = {row["index"] for row in body["excluded_courses"]}
    assert {result.courses.index(c) for c in current} <= excluded

    # 성적이 빈 수강 중 과목은 include_planned 시뮬레이션에서 수강 예정으로 들어가
    # 세부전공필수(컴퓨터비전)가 충족된다. 데이터베이스 재수강은 원 성적과 한 번만 센다.
    simulated = _evaluate(client, result.courses, sub_major="ai", done=False, planned=True)
    assert simulated["planned_included"] is True
    group = next(r for r in simulated["common_requirements"] if r["id"] == "sub_major_required")
    assert (group["status"], group["completed_count"]) == ("met", 3)
    current_total = _program(body, "engineering")["total"]["earned"]
    planned_credits = sum(c.credits for c in current if c.name != "데이터베이스")
    assert _program(simulated, "engineering")["total"]["earned"] == current_total + planned_credits

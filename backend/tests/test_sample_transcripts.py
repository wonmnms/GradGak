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


def _group(body, program, group_id):
    return next(row for row in _program(body, program)["course_groups"] if row["id"] == group_id)


def _semesters(result):
    return sorted({(c.year, c.term) for c in result.courses})


def _assert_required_groups(body, *, capstone):
    """필수 이수 5과목은 충족이고, 캡스톤 택1만 샘플마다 다르다."""
    for group in _program(body, "engineering")["course_groups"]:
        expected = capstone if group["id"] == "required_capstone" else "met"
        assert group["status"] == expected, group["id"]


def test_year2_done_software(client):
    result = _parse("sample_year2_done_software.mhtml")
    assert result.parse_warnings == []
    assert _semesters(result) == [(2024, "1"), (2024, "2"), (2025, "1"), (2025, "2")]
    body = _evaluate(client, result.courses)
    assert body["graduation_status"] == "unmet"
    for program in ("engineering", "general"):
        total = _program(body, program)["total"]
        assert (total["required"], total["earned"], total["status"]) == (133, 72, "unmet")
        assert _program(body, program)["status"] == "unmet"
        assert _category(body, program, "general_education")["status"] == "met"
    assert _numbers(_category(body, "engineering", "engineering_design")) == (12, 7, 5, "unmet")
    assert _numbers(_category(body, "engineering", "engineering_subject")) == (60, 32, 28, "unmet")
    assert _numbers(_category(body, "engineering", "basic_math_science"))[3] == "met"
    assert _numbers(_category(body, "general", "major")) == (60, 26, 34, "unmet")
    _assert_required_groups(body, capstone="unmet")


def test_year3_done_software(client):
    result = _parse("sample_year3_done_software.mhtml")
    assert result.parse_warnings == []
    assert _semesters(result)[-1] == (2026, "2") and len(_semesters(result)) == 6
    body = _evaluate(client, result.courses)
    assert body["graduation_status"] == "unmet"
    for program in ("engineering", "general"):
        total = _program(body, program)["total"]
        assert (total["required"], total["earned"], total["status"]) == (133, 105, "unmet")
        assert _category(body, program, "general_education")["status"] == "met"
    assert _numbers(_category(body, "engineering", "engineering_design")) == (12, 9, 3, "unmet")
    assert _numbers(_category(body, "engineering", "engineering_subject")) == (60, 53, 7, "unmet")
    assert _category(body, "engineering", "basic_math_science")["status"] == "met"
    assert _numbers(_category(body, "general", "major")) == (60, 47, 13, "unmet")
    _assert_required_groups(body, capstone="unmet")


def test_year4_sem1_ai_planned_comparison(client):
    result = _parse("sample_year4_sem1_ai.mhtml")
    assert result.parse_warnings == []
    assert len(_semesters(result)) == 8
    current = [c for c in result.courses if (c.year, c.term) == (2027, "2")]
    assert len(current) == 6 and all(c.grade is None for c in current)

    # 7학기까지: 총학점과 설계만 모자라고 세부전공필수(5과목 중 3)·캡스톤·일반 전공은 이미 충족이다.
    before = _evaluate(client, result.courses, sub_major="ai")
    assert before["graduation_status"] == "unmet"
    for program in ("engineering", "general"):
        total = _program(before, program)["total"]
        assert (total["required"], total["earned"], total["status"]) == (133, 121, "unmet")
    assert _numbers(_category(before, "engineering", "engineering_design")) == (12, 11, 1, "unmet")
    assert _category(before, "engineering", "engineering_subject")["status"] == "met"
    assert _numbers(_category(before, "general", "major")) == (60, 63, 0, "met")
    _assert_required_groups(before, capstone="met")
    group = next(r for r in before["common_requirements"] if r["id"] == "sub_major_required")
    assert (group["status"], group["required_count"], group["completed_count"]) == ("met", 3, 4)

    # 8학기 수강 예정 과목을 넣으면 두 프로그램의 학점 요건이 모두 충족된다.
    after = _evaluate(client, result.courses, sub_major="ai", planned=True)
    assert after["planned_included"] is True
    assert after["graduation_status"] == "met"
    for program in ("engineering", "general"):
        row = _program(after, program)
        assert row["status"] == "met"
        assert (row["total"]["earned"], row["total"]["status"]) == (138, "met")
        assert all(c["status"] == "met" for c in row["categories"]), row
    assert _numbers(_category(after, "engineering", "engineering_design")) == (12, 15, 0, "met")
    assert _numbers(_category(after, "general", "major")) == (60, 74, 0, "met")
    group = next(r for r in after["common_requirements"] if r["id"] == "sub_major_required")
    assert (group["status"], group["completed_count"]) == ("met", 5)


def test_year3_retake_f(client):
    result = _parse("sample_year3_retake_f.mhtml")
    assert result.parse_warnings == []
    assert len(_semesters(result)) == 6
    # 자료구조: 재수강 성적이 위(최근 학기), 원 성적 C+(삭제)가 아래. 알고리즘 F는 다시 듣지 않았다.
    assert [c.grade for c in result.courses if c.name == "자료구조"] == ["B+", "C+(삭제)"]
    assert [c.grade for c in result.courses if c.name == "알고리즘"] == ["F"]
    seminar = next(c for c in result.courses if c.name == "소프트웨어입문세미나")
    assert (seminar.credits, seminar.grade) == (1, "P")

    body = _evaluate(client, result.courses)
    assert body["graduation_status"] == "unmet"
    # F와 (삭제) 원 성적 행만 제외되고, P 행과 재수강 성적은 학점으로 센다.
    excluded = {row["name"] for row in body["excluded_courses"]}
    assert excluded == {"알고리즘", "자료구조"}
    assert len(body["excluded_courses"]) == 2
    for program in ("engineering", "general"):
        total = _program(body, program)["total"]
        assert (total["required"], total["earned"], total["status"]) == (133, 100, "unmet")
    # 설계 8 = 공학설계입문 3 + 고급C 2 + 고급프로그래밍 1 + 리눅스활용실습 1 + 운영체제 1
    # (F 받은 알고리즘의 설계 1은 빠진다).
    assert _numbers(_category(body, "engineering", "engineering_design")) == (12, 8, 4, "unmet")
    assert _numbers(_category(body, "engineering", "engineering_subject")) == (60, 51, 9, "unmet")
    assert _category(body, "engineering", "basic_math_science")["status"] == "met"
    assert _numbers(_category(body, "general", "major")) == (60, 45, 15, "unmet")
    _assert_required_groups(body, capstone="unmet")

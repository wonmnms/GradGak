"""판정 엔진 단위 테스트. DB 없이 rule_bundle dict를 직접 만든다. 과목·값은 모두 가상이다."""

import pytest

from app.schemas.evaluation import (
    STATUS_MET,
    STATUS_PENDING,
    STATUS_UNMET,
    CourseGroupResult,
    EvaluationCourse,
)
from app.services import evaluation
from app.services.evaluation import evaluate as evaluate_by_program

TOTAL = 20  # 가상 총학점


def evaluate(bundle, completed, thesis_passed, topcit_taken):
    """리스트면 모든 프로그램에 같은 과목을 준다(엔진은 프로그램별 Mapping만 받는다)."""
    if not isinstance(completed, dict):
        completed = {row["program"]: completed for row in bundle["program_results"]}
    return evaluate_by_program(bundle, completed, thesis_passed, topcit_taken)


# 가상 과목: 1~5 세부전공필수 그룹, 11~12 단일 필수, 21~22 택1 그룹, 90 일반 과목
SUB_MAJOR_COURSES = [
    {"course_id": i, "course_code": None, "name": f"가상세부{i}", "credits": 3, "source_id": 1}
    for i in range(1, 6)
]


def _course(course_id, name):
    return {"course_id": course_id, "course_code": None, "name": name, "credits": None}


def _non_credit():
    return [
        {
            "code": "thesis",
            "label": "가상 논문",
            "input_field": "thesis_passed",
            "expected_value": True,
            "source_id": 1,
        },
        {
            "code": "topcit",
            "label": "가상 TOPCIT",
            "input_field": "topcit_taken",
            "expected_value": True,
            "source_id": 1,
        },
    ]


def _program(program):
    groups = []
    if program == "engineering":
        groups = [
            {
                "code": "required_a",
                "label": "필수 이수: 가상필수A",
                "min_courses": 1,
                "source_id": 1,
                "courses": [_course(11, "가상필수A")],
            },
            {
                "code": "required_b",
                "label": "필수 이수: 가상필수B",
                "min_courses": 1,
                "source_id": 1,
                "courses": [_course(12, "가상필수B")],
            },
            {
                "code": "required_capstone",
                "label": "가상캡스톤 택1",
                "min_courses": 1,
                "source_id": 1,
                "courses": [_course(21, "가상캡스톤1"), _course(22, "가상캡스톤2")],
            },
        ]
    return {
        "program": program,
        "requirement_id": 1 if program == "engineering" else 2,
        "total_credits": TOTAL,
        "categories": [
            {"code": "virtual_area", "min_credits": 6, "parent_code": None, "note": None}
        ],
        "course_groups": groups,
    }


def make_bundle(program="engineering", sub_major="ai", data_complete=False):
    programs = ["engineering", "general"] if program == "engineering" else ["general"]
    common = []
    if sub_major == "ai":
        common.append(
            {
                "code": "sub_major_required",
                "label": "가상 세부전공필수",
                "min_courses": 3,
                "source_id": 1,
                "courses": SUB_MAJOR_COURSES,
            }
        )
    common.extend(_non_credit())
    return {
        "admission_year": 2099,
        "sub_major": sub_major,
        "program_results": [_program(p) for p in programs],
        "common_requirements": common,
        "data_complete": data_complete,
        "pending_data": [] if data_complete else ["virtual_pending"],
    }


def courses(*specs):
    """specs: (course_id, credits, grade[, is_retake])"""
    result = []
    for index, spec in enumerate(specs):
        course_id, credits, grade, *rest = spec
        result.append(
            EvaluationCourse(
                index=index,
                course_id=course_id,
                name=f"가상과목{index}",
                credits=credits,
                grade=grade,
                is_retake=rest[0] if rest else False,
            )
        )
    return result


def full_engineering_courses():
    return courses((1, 3, "A+"), (2, 3, "A0"), (3, 3, "B+"), (11, 3, "A0"), (12, 3, "P"),
                   (21, 3, "B0"), (90, 2, "C0"))  # fmt: skip


def common_by_id(result):
    return {row.id: row for row in result.common_requirements}


# --- 프로그램 범위 ----------------------------------------------------------


@pytest.mark.parametrize("sub_major", ["software", "ai"])
def test_engineering_returns_engineering_then_general(sub_major):
    result = evaluate(make_bundle("engineering", sub_major), [], True, True)
    assert [p.program for p in result.program_results] == ["engineering", "general"]


@pytest.mark.parametrize("sub_major", ["software", "ai"])
def test_general_returns_only_general(sub_major):
    result = evaluate(make_bundle("general", sub_major), [], True, True)
    assert [p.program for p in result.program_results] == ["general"]
    assert result.program_results[0].course_groups == []


def test_software_has_no_sub_major_group():
    result = evaluate(make_bundle("general", "software"), [], True, True)
    assert set(common_by_id(result)) == {"thesis", "topcit"}


def test_ai_has_sub_major_group_once():
    result = evaluate(make_bundle("engineering", "ai"), [], True, True)
    ids = [row.id for row in result.common_requirements]
    assert ids.count("sub_major_required") == 1


# --- 그룹 경계값 ------------------------------------------------------------


@pytest.mark.parametrize(
    ("taken", "expected"),
    [(2, STATUS_UNMET), (3, STATUS_MET), (5, STATUS_MET)],
)
def test_sub_major_group_boundary(taken, expected):
    completed = courses(*[(i, 3, "A0") for i in range(1, taken + 1)])
    group = common_by_id(evaluate(make_bundle("general", "ai"), completed, True, True))[
        "sub_major_required"
    ]
    assert isinstance(group, CourseGroupResult)
    assert group.status == expected
    assert group.completed_count == taken
    assert group.required_count == 3
    assert [c.completed for c in group.courses] == [i <= taken for i in range(1, 6)]


def test_engineering_groups_and_missing_required_courses():
    completed = courses((11, 3, "A0"))
    eng = evaluate(make_bundle("engineering", "software"), completed, True, True).program_results[0]
    groups = {g.id: g.status for g in eng.course_groups}
    assert groups == {
        "required_a": STATUS_MET,
        "required_b": STATUS_UNMET,
        "required_capstone": STATUS_UNMET,
    }
    # 택1 그룹 과목은 '필수과목 누락'에 넣지 않는다
    assert [m.name for m in eng.missing_required_courses] == ["가상필수B"]
    assert eng.status == STATUS_UNMET


def test_capstone_either_course_satisfies_group():
    for course_id in (21, 22):
        eng = evaluate(
            make_bundle("engineering", "software"), courses((course_id, 3, "A0")), True, True
        ).program_results[0]
        capstone = next(g for g in eng.course_groups if g.id == "required_capstone")
        assert capstone.status == STATUS_MET


# --- 논문·TOPCIT ------------------------------------------------------------


@pytest.mark.parametrize("thesis", [True, False])
@pytest.mark.parametrize("topcit", [True, False])
def test_thesis_topcit_combinations(thesis, topcit):
    result = evaluate(make_bundle("general", "software"), [], thesis, topcit)
    rows = common_by_id(result)
    assert rows["thesis"].status == (STATUS_MET if thesis else STATUS_UNMET)
    assert rows["topcit"].status == (STATUS_MET if topcit else STATUS_UNMET)


def test_unknown_input_field_is_rejected():
    bundle = make_bundle("general", "software")
    bundle["common_requirements"][0]["input_field"] = "unknown_field"
    with pytest.raises(ValueError, match="Unknown input_field"):
        evaluate(bundle, [], True, True)


# --- 총학점·영역 보류·최종 판정 ---------------------------------------------


def test_total_credits_and_categories_pending():
    result = evaluate(make_bundle("engineering", "ai"), full_engineering_courses(), True, True)
    for program in result.program_results:
        assert program.total.required == TOTAL
        assert program.total.earned == 20
        assert program.total.remaining == 0
        assert program.total.status == STATUS_MET
        assert all(c.status == STATUS_PENDING for c in program.categories)
        assert all(c.earned is None for c in program.categories)
        assert program.status == STATUS_PENDING
    # 판정 가능한 요건을 모두 충족해도 영역별 학점이 보류라 최종 충족이 아니다
    assert result.graduation_status == STATUS_PENDING
    assert result.pending_data == ["virtual_pending"]


def test_unmet_takes_precedence_over_pending():
    result = evaluate(make_bundle("engineering", "ai"), full_engineering_courses(), False, True)
    assert result.graduation_status == STATUS_UNMET


def test_total_credits_shortfall():
    result = evaluate(make_bundle("general", "software"), courses((90, 5, "A0")), True, True)
    total = result.program_results[0].total
    assert (total.earned, total.remaining, total.status) == (5, TOTAL - 5, STATUS_UNMET)


def test_data_complete_with_no_categories_can_be_met():
    bundle = make_bundle("engineering", "ai", data_complete=True)
    for program in bundle["program_results"]:
        program["categories"] = []
    result = evaluate(bundle, full_engineering_courses(), True, True)
    assert result.graduation_status == STATUS_MET


def test_incomplete_data_blocks_met_even_without_categories():
    bundle = make_bundle("engineering", "ai", data_complete=False)
    for program in bundle["program_results"]:
        program["categories"] = []
    result = evaluate(bundle, full_engineering_courses(), True, True)
    assert result.graduation_status == STATUS_PENDING
    assert evaluation.PENDING_DATA_REASON in result.warnings


# --- 성적 정책 --------------------------------------------------------------


@pytest.mark.parametrize("grade", ["F", "NP", None, "", "  ", "C+(삭제)", "(삭제)", "X?"])
def test_non_recognized_grades_are_excluded(grade):
    completed = courses((1, 3, grade), (90, 3, "A0"))
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert result.program_results[0].total.earned == 3
    assert common_by_id(result)["sub_major_required"].completed_count == 0
    assert [n.index for n in result.excluded_courses] == [0]


def test_f_grade_does_not_complete_required_course():
    completed = courses((11, 3, "F"))
    eng = evaluate(make_bundle("engineering", "software"), completed, True, True).program_results[0]
    assert next(g for g in eng.course_groups if g.id == "required_a").status == STATUS_UNMET


# --- 재수강 -----------------------------------------------------------------


def test_retake_after_f_counts_once():
    completed = courses((1, 3, "F"), (1, 3, "B0", True))
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert result.program_results[0].total.earned == 3
    assert common_by_id(result)["sub_major_required"].completed_count == 1


def test_duplicate_passing_entries_count_once():
    completed = courses((1, 3, "D0"), (1, 3, "A0", True))
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert result.program_results[0].total.earned == 3
    assert [n.index for n in result.excluded_courses] == [0]  # 재수강 표시된 1번을 남긴다


# --- 매칭 실패·학점 기준 -----------------------------------------------------


def test_unmatched_recognized_course_counts_in_total_with_warning():
    completed = [
        EvaluationCourse(index=0, course_id=None, name="가상미매칭", credits=3, grade="A0"),
        EvaluationCourse(index=1, course_id=90, name="가상일반", credits=3, grade="A0"),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert [(n.index, n.name) for n in result.unmatched_courses] == [(0, "가상미매칭")]
    assert result.program_results[0].total.earned == 6
    assert result.excluded_courses == []


def test_unmatched_course_is_not_used_for_groups():
    completed = [
        EvaluationCourse(index=0, course_id=None, name="가상세부1", credits=3, grade="A0"),
        EvaluationCourse(index=1, course_id=None, name="가상세부2", credits=3, grade="B0"),
    ]
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert common_by_id(result)["sub_major_required"].completed_count == 0
    assert result.program_results[0].total.earned == 6


@pytest.mark.parametrize("grade", ["F", "NP"])
def test_unmatched_failed_course_is_excluded_from_total(grade):
    completed = [
        EvaluationCourse(index=0, course_id=None, name="가상미매칭", credits=3, grade=grade),
        EvaluationCourse(index=1, course_id=90, name="가상일반", credits=3, grade="A0"),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert result.program_results[0].total.earned == 3
    assert [n.index for n in result.unmatched_courses] == [0]
    assert [n.index for n in result.excluded_courses] == [0]


def test_credit_mismatch_uses_request_credit_and_warns():
    completed = courses((1, 4, "A0"))  # 과목 데이터는 3학점
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert result.program_results[0].total.earned == 4
    assert any("학점이 요청" in w for w in result.warnings)


def test_credit_source_min_option(monkeypatch):
    monkeypatch.setattr(evaluation, "CREDIT_SOURCE", "min")
    result = evaluate(make_bundle("general", "ai"), courses((1, 4, "A0")), True, True)
    assert result.program_results[0].total.earned == 3
    assert any("학점이 요청" in w for w in result.warnings)


@pytest.mark.parametrize("value", [float("nan"), float("inf")])
def test_evaluation_course_rejects_non_finite_credits(value):
    with pytest.raises(ValueError):
        EvaluationCourse(index=0, course_id=1, name="가상", credits=value, grade="A0")


def test_repeated_course_without_retake_mark_counts_both_and_warns():
    result = evaluate(
        make_bundle("general", "ai"), courses((90, 3, "A0"), (90, 3, "B0")), True, True
    )
    assert result.program_results[0].total.earned == 6
    assert result.excluded_courses == []
    assert any("재수강 표시 없이 중복" in w for w in result.warnings)


def test_deleted_grade_row_marks_retake():
    completed = courses((90, 3, "C+(삭제)"), (90, 3, "A0"), (90, 3, "B0"))
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert result.program_results[0].total.earned == 3


def test_deleted_grade_with_original_grade_dedups_same_course_id():
    completed = courses((5, 3, "C+(삭제)", False), (5, 3, "B0", False), (5, 3, "A0", False))
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert result.program_results[0].total.earned == 3


def test_unmatched_rows_group_by_name_even_if_only_one_has_code():
    completed = [
        EvaluationCourse(
            index=0, course_id=None, name="X과목", credits=3, grade="D0", course_code="A1"
        ),
        EvaluationCourse(
            index=1, course_id=None, name="X과목", credits=3, grade="A0", is_retake=True
        ),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert result.program_results[0].total.earned == 3
    assert not any("원 수강 기록을 찾지 못했습니다" in w for w in result.warnings)


def test_retake_without_original_warns_when_matched_and_unmatched_differ():
    completed = [
        EvaluationCourse(index=0, course_id=None, name="컴퓨팅사고", credits=3, grade="D0"),
        EvaluationCourse(
            index=1, course_id=7, name="스마트사회와인공지능", credits=3, grade="A0", is_retake=True
        ),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert (
        "1번 과목('스마트사회와인공지능')은 재수강으로 표시됐지만 원 수강 기록을 찾지 못했습니다. "
        "이전 과목명이 다르면 학점이 중복 인정될 수 있으니 확인하세요."
    ) in result.warnings


def test_retake_flag_only_on_excluded_row_warns_when_merging():
    completed = courses((90, 3, "D+(삭제)", True), (90, 3, "A0"), (90, 3, "B0"))
    result = evaluate(make_bundle("general", "ai"), completed, True, True)
    assert result.program_results[0].total.earned == 3
    assert any("제외된 0번 행의 재수강 표시" in w for w in result.warnings)


def test_unmatched_retake_counts_once():
    completed = [
        EvaluationCourse(index=0, course_id=None, name="가상 미매칭", credits=3, grade="D0"),
        EvaluationCourse(
            index=1, course_id=None, name="가상미매칭", credits=3, grade="A0", is_retake=True
        ),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert result.program_results[0].total.earned == 3
    assert [n.index for n in result.excluded_courses] == [0]


def test_unmatched_same_course_code_without_retake_counts_both_and_warns():
    completed = [
        EvaluationCourse(
            index=0, course_id=None, name="가상갑", credits=3, grade="A0", course_code="X1"
        ),
        EvaluationCourse(
            index=1, course_id=None, name="가상을", credits=3, grade="A0", course_code="X1"
        ),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert result.program_results[0].total.earned == 6
    assert any("재수강 표시 없이 중복" in w for w in result.warnings)


def test_unknown_catalog_credit_uses_request_credit():
    completed = courses((11, 2, "A0"))  # 과목 데이터 학점이 None
    eng = evaluate(make_bundle("engineering", "software"), completed, True, True).program_results[0]
    assert eng.total.earned == 2


def test_result_serializes_to_api_shape():
    data = evaluate(make_bundle("engineering", "ai"), [], True, True).model_dump()
    assert set(data) >= {
        "graduation_status",
        "common_requirements",
        "program_results",
        "unmatched_courses",
    }
    assert set(data["program_results"][0]) == {
        "program",
        "status",
        "total",
        "categories",
        "course_groups",
        "missing_required_courses",
    }


# --- 프로그램별 입력·대체 관계·모호 사유 -------------------------------------------


def test_per_program_input_uses_own_scope_courses():
    bundle = make_bundle("engineering", "software")
    # 공학 범위에서만 가상필수A(11)로 매칭, 일반 범위에서는 매칭 실패
    by_program = {
        "engineering": courses((11, 3, "A0")),
        "general": [
            EvaluationCourse(index=0, course_id=None, name="가상과목0", credits=3, grade="A0")
        ],
    }
    result = evaluate(bundle, by_program, True, True)
    eng, general = result.program_results
    assert {g.id: g.status for g in eng.course_groups}["required_a"] == STATUS_MET
    assert general.course_groups == []
    # 한 범위에서라도 매칭되면 매칭 실패 안내에 넣지 않는다.
    assert result.unmatched_courses == []


def test_unmatched_in_every_scope_is_reported_once_without_scope_label():
    bundle = make_bundle("engineering", "software")
    row = EvaluationCourse(index=0, course_id=None, name="가상과목0", credits=3, grade="A0")
    result = evaluate(bundle, {"engineering": [row], "general": [row]}, True, True)
    assert [(n.index, n.reason) for n in result.unmatched_courses] == [
        (0, evaluation.UNMATCHED_REASON)
    ]


def test_engineering_unmatched_notice_is_kept_even_if_general_matched():
    """일반 범위 안내만 공학 매칭으로 뺀다. 공학 범위의 매칭 실패는 그대로 알린다."""
    bundle = make_bundle("engineering", "software")
    row = EvaluationCourse(index=0, course_id=None, name="가상과목0", credits=3, grade="A0")
    result = evaluate(bundle, {"engineering": [row], "general": courses((11, 3, "A0"))}, True, True)
    assert [n.reason for n in result.unmatched_courses] == [
        f"(공학프로그램 기준) {evaluation.UNMATCHED_REASON}"
    ]


def test_ambiguity_is_still_reported_per_scope_when_matched_elsewhere():
    bundle = make_bundle("engineering", "software")
    ambiguous = EvaluationCourse(
        index=0, course_id=None, name="가상과목0", credits=3, grade="A0", ambiguous=True
    )
    result = evaluate(
        bundle, {"engineering": courses((11, 3, "A0")), "general": [ambiguous]}, True, True
    )
    assert [n.reason for n in result.unmatched_courses] == [
        f"(일반프로그램 기준) {evaluation.AMBIGUOUS_REASON}"
    ]


def test_equivalent_course_ids_complete_group_without_extra_credits():
    # 90번 과목이 verified 관계로 필수 11번을 대신한다. 학점은 90번 기준 3점뿐이다.
    completed = [
        EvaluationCourse(
            index=0,
            course_id=90,
            name="가상옛과목",
            credits=3,
            grade="A0",
            equivalent_course_ids=[11],
        )
    ]
    eng = evaluate(make_bundle("engineering", "software"), completed, True, True).program_results[0]
    assert {g.id: g.status for g in eng.course_groups}["required_a"] == STATUS_MET
    assert eng.total.earned == 3


def test_equivalence_is_not_applied_for_failed_grade():
    completed = [
        EvaluationCourse(
            index=0,
            course_id=90,
            name="가상옛과목",
            credits=3,
            grade="F",
            equivalent_course_ids=[11],
        )
    ]
    eng = evaluate(make_bundle("engineering", "software"), completed, True, True).program_results[0]
    assert {g.id: g.status for g in eng.course_groups}["required_a"] == STATUS_UNMET


def test_ambiguous_reason_differs_from_unmatched():
    completed = [
        EvaluationCourse(
            index=0, course_id=None, name="가상모호", credits=3, grade="A0", ambiguous=True
        ),
        EvaluationCourse(index=1, course_id=None, name="가상없음", credits=3, grade="A0"),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert [n.reason for n in result.unmatched_courses] == [
        evaluation.AMBIGUOUS_REASON,
        evaluation.UNMATCHED_REASON,
    ]


def test_equivalent_target_fills_only_one_group_slot():
    # 그룹 {1,2}에서 min 2. 과목 1만 이수하고 1→2 대체 관계가 있어도 1칸만 채운다.
    bundle = make_bundle("general", "ai")
    bundle["common_requirements"][0]["courses"] = SUB_MAJOR_COURSES[:2]
    bundle["common_requirements"][0]["min_courses"] = 2
    completed = [
        EvaluationCourse(
            index=0,
            course_id=1,
            name="가상세부1",
            credits=3,
            grade="A0",
            equivalent_course_ids=[2, 3],
        )
    ]
    group = common_by_id(evaluate(bundle, completed, True, True))["sub_major_required"]
    assert group.status == STATUS_UNMET
    assert group.completed_count == 1


def test_original_and_equivalent_both_kept_warns():
    completed = [
        EvaluationCourse(
            index=0,
            course_id=90,
            name="가상옛과목",
            credits=3,
            grade="A0",
            equivalent_course_ids=[11],
        ),
        EvaluationCourse(index=1, course_id=11, name="가상필수A", credits=3, grade="A0"),
    ]
    result = evaluate(make_bundle("general", "software"), completed, True, True)
    assert result.program_results[0].total.earned == 6
    assert sum("대체·인정 관계" in w for w in result.warnings) == 1


def test_missing_program_input_is_rejected():
    with pytest.raises(ValueError, match="missing programs"):
        evaluate_by_program(make_bundle("engineering", "ai"), {"general": []}, True, True)


# --- 영역별 학점 판정 (#53) ----------------------------------------------------
# 이수구분은 KLAS 표기(교필·교선·전필·전선)를 쓴다. 과목 id·학점·영역 값은 모두 가상이다.


def _category(code, min_credits, method=None, **extra):
    row = {
        "code": code,
        "label": extra.pop("label", None),
        "min_credits": min_credits,
        "parent_code": extra.pop("parent_code", None),
        "note": None,
        "count_method": method,
        "classifications": None,
        "allowed_course_credits": None,
        "pool_code": None,
        "pool_label": None,
        "pool_overflow": False,
        "include_courses": [],
        "exclude_course_ids": [],
    }
    row.update(extra)
    return row


def _include(*specs):
    """specs: course_id 또는 (course_id, counted_credits)"""
    rows = []
    for spec in specs:
        course_id, counted = (spec, None) if isinstance(spec, int) else spec
        rows.append(
            {
                "course_id": course_id,
                "name": f"가상영역과목{course_id}",
                "credits": 3,
                "course_numbers": [f"Z{course_id}"],
                "counted_credits": counted,
            }
        )
    return rows


def _general_education_pool():
    pool = {"pool_code": "general_education", "pool_label": "가상교양"}
    return [
        _category(
            "required_general",
            1,
            "classification",
            classifications=["교필"],
            allowed_course_credits=[1],
            **pool,
        ),
        _category(
            "balanced_general",
            30,
            "classification",
            classifications=["교선"],
            allowed_course_credits=[3, 4],
            pool_overflow=True,
            **pool,
        ),
    ]


def category_bundle(categories, data_complete=True, program="general"):
    bundle = make_bundle(program, "software", data_complete=data_complete)
    for item in bundle["program_results"]:
        item["categories"] = categories
    return bundle


def classified(*specs):
    """specs: (course_id, credits, grade, 이수구분[, is_retake[, 대체 대상 id 목록]])"""
    result = []
    for index, spec in enumerate(specs):
        course_id, credits, grade, category, *rest = spec
        result.append(
            EvaluationCourse(
                index=index,
                course_id=course_id,
                name=f"가상영역과목{index}",
                credits=credits,
                grade=grade,
                category=category,
                is_retake=rest[0] if rest else False,
                equivalent_course_ids=rest[1] if len(rest) > 1 else [],
            )
        )
    return result


def categories_of(result, program=0):
    return {row.id: row for row in result.program_results[program].categories}


def test_classification_sums_matching_categories_only():
    bundle = category_bundle(
        [
            _category(
                "major", 6, "classification", label="가상전공", classifications=["전필", "전선"]
            )
        ]
    )
    completed = classified((90, 3, "A0", "전필"), (91, 3, "B0", " 전선 "), (92, 3, "A0", "교선"))
    major = categories_of(evaluate(bundle, completed, True, True))["major"]
    assert (major.label, major.required, major.earned, major.remaining, major.status) == (
        "가상전공",
        6,
        6,
        0,
        STATUS_MET,
    )
    assert major.reason is None


def test_category_label_falls_back_to_code():
    bundle = category_bundle([_category("major", 6, "classification", classifications=["전필"])])
    major = categories_of(evaluate(bundle, [], True, True))["major"]
    assert major.label == "major"
    assert (major.earned, major.remaining, major.status) == (0, 6, STATUS_UNMET)


def test_allowed_course_credits_filters_and_warns():
    bundle = category_bundle(
        [
            _category(
                "balanced_general",
                9,
                "classification",
                classifications=["교선"],
                allowed_course_credits=[3, 4],
            )
        ]
    )
    completed = classified(
        (90, 3, "A0", "교선"), (91, 2, "A0", "교선"), (92, 4, "B+", "교선"), (93, 1, "P", "교선")
    )
    result = evaluate(bundle, completed, True, True)
    balanced = categories_of(result)["balanced_general"]
    assert (balanced.earned, balanced.remaining, balanced.status) == (7, 2, STATUS_UNMET)
    assert result.warnings.count(evaluation.ALLOWED_CREDITS_WARNING) == 1


def test_no_allowed_credits_warning_without_credit_condition():
    bundle = category_bundle([_category("major", 3, "classification", classifications=["전필"])])
    result = evaluate(bundle, classified((90, 3, "A0", "전필")), True, True)
    assert evaluation.ALLOWED_CREDITS_WARNING not in result.warnings


def test_classification_exclude_rows_are_not_counted():
    bundle = category_bundle(
        [
            _category(
                "major",
                9,
                "classification",
                classifications=["전필", "전선"],
                exclude_course_ids=[91],
            )
        ]
    )
    completed = [
        *classified((90, 3, "A0", "전필"), (91, 3, "A0", "전필")),
        # 매칭 실패 행은 제외 목록을 확인할 수 없으니 이수구분만 맞으면 센다.
        EvaluationCourse(
            index=2, course_id=None, name="가상미매칭", credits=3, grade="A0", category="전선"
        ),
    ]
    result = evaluate(bundle, completed, True, True)
    major = categories_of(result)["major"]
    assert (major.earned, major.status) == (6, STATUS_UNMET)
    assert result.program_results[0].total.earned == 9
    assert [n.index for n in result.unmatched_courses] == [2]


def test_classification_exclude_covers_verified_equivalents():
    bundle = category_bundle(
        [_category("major", 3, "classification", classifications=["전필"], exclude_course_ids=[91])]
    )
    # 옛 과목 90이 verified 관계로 제외 과목 91을 대신하면 90도 세지 않는다.
    completed = classified((90, 3, "A0", "전필", False, [91]))
    major = categories_of(evaluate(bundle, completed, True, True))["major"]
    assert (major.earned, major.status) == (0, STATUS_UNMET)


@pytest.mark.parametrize("ambiguous", [False, True])
def test_unmatched_row_in_category_with_exclude_list_warns(ambiguous):
    bundle = category_bundle(
        [
            _category(
                "major",
                3,
                "classification",
                label="가상전공",
                classifications=["전선"],
                exclude_course_ids=[91],
            )
        ]
    )
    completed = [
        EvaluationCourse(
            index=0,
            course_id=None,
            name="가상미매칭",
            credits=3,
            grade="A0",
            category="전선",
            ambiguous=ambiguous,
        )
    ]
    result = evaluate(bundle, completed, True, True)
    assert categories_of(result)["major"].earned == 3
    assert result.warnings.count(evaluation.UNMATCHED_EXCLUDE_WARNING.format(label="가상전공")) == 1


@pytest.mark.parametrize(
    ("ambiguous", "engineering_match", "warns"),
    [
        (False, (90, []), False),  # 다른 범위에서 제외 목록 밖 과목으로 매칭됨
        (True, (90, []), True),  # 모호 행은 제외 과목 후보일 수 있음
        (False, (91, []), True),  # 다른 범위에서 매칭된 과목이 제외 과목
        (False, (90, [91]), True),  # 대체 대상이 제외 과목
    ],
)
def test_exclude_list_warning_skips_rows_matched_in_another_scope(
    ambiguous, engineering_match, warns
):
    """일반 범위에서 못 찾은 행은 공학 범위에서 매칭된 과목(대체 대상 포함)이 이 영역의 제외
    목록 밖일 때만 경고하지 않는다. 겹치거나 확인할 수 없으면 경고한다.
    """
    course_id, equivalents = engineering_match
    exclude = _category(
        "major",
        3,
        "classification",
        label="가상전공",
        classifications=["전선"],
        exclude_course_ids=[91],
    )
    bundle = category_bundle([exclude], program="engineering")
    general_row = EvaluationCourse(
        index=0,
        course_id=None,
        name="가상과목",
        credits=3,
        grade="A0",
        category="전선",
        ambiguous=ambiguous,
    )
    engineering_rows = classified((course_id, 3, "A0", "교선", False, equivalents))
    completed = {"engineering": engineering_rows, "general": [general_row]}
    result = evaluate(bundle, completed, True, True)
    warning = evaluation.UNMATCHED_EXCLUDE_WARNING.format(label="가상전공")
    assert any(warning in w for w in result.warnings) is warns
    assert categories_of(result, 1)["major"].earned == 3


def test_unmatched_row_without_exclude_list_does_not_warn():
    bundle = category_bundle([_category("major", 3, "classification", classifications=["전선"])])
    completed = [
        EvaluationCourse(
            index=0, course_id=None, name="가상미매칭", credits=3, grade="A0", category="전선"
        )
    ]
    result = evaluate(bundle, completed, True, True)
    assert not any("제외 여부를 확인할 수 없어" in w for w in result.warnings)


def test_category_sum_is_rounded_before_comparison():
    # 0.1 + 0.1 + 0.1 + 0.7은 float로 1보다 조금 작다. 반올림 후 비교해 1로 충족한다.
    bundle = category_bundle(
        [
            _category(
                "engineering_design",
                1,
                "course_list",
                include_courses=_include((100, 0.1), (101, 0.1), (102, 0.1), (103, 0.7)),
            )
        ]
    )
    completed = classified(*[(100 + i, 3, "A0", "전선") for i in range(4)])
    design = categories_of(evaluate(bundle, completed, True, True))["engineering_design"]
    assert (design.earned, design.remaining, design.status) == (1, 0, STATUS_MET)


def test_course_list_uses_counted_credits_and_ignores_other_courses():
    bundle = category_bundle(
        [_category("engineering_design", 4, "course_list", include_courses=_include((100, 1), 101))]
    )
    completed = classified((100, 3, "A0", "전필"), (101, 3, "A0", "전선"), (102, 3, "A0", "전선"))
    design = categories_of(evaluate(bundle, completed, True, True))["engineering_design"]
    assert (design.earned, design.remaining, design.status) == (4, 0, STATUS_MET)


def test_course_list_counts_equivalent_course_once():
    bundle = category_bundle(
        [_category("engineering_subject", 6, "course_list", include_courses=_include(100))]
    )
    # 옛 과목 90이 verified 관계로 100을 대신한다.
    old_only = classified((90, 3, "A0", "전선", False, [100]))
    subject = categories_of(evaluate(bundle, old_only, True, True))["engineering_subject"]
    assert subject.earned == 3
    # 100과 옛 과목을 둘 다 이수해도 인정 과목 100은 한 번만 채운다.
    both = classified((100, 3, "A0", "전선"), (90, 3, "A0", "전선", False, [100]))
    subject = categories_of(evaluate(bundle, both, True, True))["engineering_subject"]
    assert (subject.earned, subject.status) == (3, STATUS_UNMET)


def test_course_list_equivalent_row_fills_only_one_listed_course():
    bundle = category_bundle(
        [_category("engineering_subject", 6, "course_list", include_courses=_include(100, 101))]
    )
    completed = classified((90, 3, "A0", "전선", False, [100, 101]))
    subject = categories_of(evaluate(bundle, completed, True, True))["engineering_subject"]
    assert subject.earned == 3


def test_course_list_ignores_unmatched_rows():
    bundle = category_bundle(
        [_category("engineering_subject", 3, "course_list", include_courses=_include(100))]
    )
    completed = [
        EvaluationCourse(
            index=0, course_id=None, name="가상미매칭", credits=3, grade="A0", category="전선"
        )
    ]
    subject = categories_of(evaluate(bundle, completed, True, True))["engineering_subject"]
    assert (subject.earned, subject.status) == (0, STATUS_UNMET)


@pytest.mark.parametrize(
    ("specs", "earned", "status"),
    [
        # 교필 1 + 교선 3학점 10과목
        ([(80, 1, "P", "교필")] + [(90 + i, 3, "A0", "교선") for i in range(10)], 31, STATUS_MET),
        # 필수교양 없이 균형교양만으로 31 (3학점 9과목 + 4학점 1과목)
        ([(90 + i, 3, "A0", "교선") for i in range(9)] + [(99, 4, "B0", "교선")], 31, STATUS_MET),
        # 교선 30학점만으로는 31에 1학점 부족
        ([(90 + i, 3, "A0", "교선") for i in range(10)], 30, STATUS_UNMET),
        # 교선 2학점 과목은 학점 조건 때문에 세지 않는다
        (
            [(90 + i, 3, "A0", "교선") for i in range(10)] + [(99, 2, "A0", "교선")],
            30,
            STATUS_UNMET,
        ),
        # 교필 없이 교선 33학점: 균형교양 초과분이 묶음에 들어가 충족
        ([(90 + i, 3, "A0", "교선") for i in range(11)], 33, STATUS_MET),
        # 3학점 교필(예: C프로그래밍·스마트사회와인공지능류) 여러 개 + 교선 24: 교필 3학점은
        # 필수교양 학점 조건(1학점)에 맞지 않아 세지 않는다 → 균형교양 대체 불가
        (
            [(80, 3, "A0", "교필"), (81, 3, "B+", "교필"), (82, 3, "A0", "교필")]
            + [(90 + i, 3, "A0", "교선") for i in range(8)],
            24,
            STATUS_UNMET,
        ),
        # 위 + 광운인되기(1학점 교필): 25
        (
            [(80, 3, "A0", "교필"), (81, 3, "B+", "교필"), (83, 1, "P", "교필")]
            + [(90 + i, 3, "A0", "교선") for i in range(8)],
            25,
            STATUS_UNMET,
        ),
        # 1학점 교필이 여러 개여도 필수교양은 1학점까지만 센다
        (
            [(83, 1, "P", "교필"), (84, 1, "P", "교필"), (85, 1, "P", "교필")]
            + [(90 + i, 3, "A0", "교선") for i in range(9)],
            28,
            STATUS_UNMET,
        ),
    ],
)
def test_general_education_pool_is_one_result(specs, earned, status):
    bundle = category_bundle(_general_education_pool())
    result = evaluate(bundle, classified(*specs), True, True)
    rows = categories_of(result)
    assert set(rows) == {"general_education"}
    pool = rows["general_education"]
    assert (pool.label, pool.required, pool.earned, pool.status) == (
        "가상교양",
        31,
        earned,
        status,
    )
    assert pool.remaining == max(31 - earned, 0)
    assert evaluation.ALLOWED_CREDITS_WARNING in result.warnings


def test_required_general_courses_cannot_replace_balanced_general():
    # KLAS 성적표에서 교필로 표시되는 3학점 과목들은 균형교양 30을 대신하지 못한다.
    rows = [
        ("C프로그래밍", 3, "A0", "교필"),
        ("스마트사회와인공지능", 3, "B+", "교필"),
        ("광운인되기", 1, "P", "교필"),
        *[(f"가상균형교양{i}", 3, "A0", "교선") for i in range(8)],
        ("가상균형교양실습", 1, "A0", "교선"),
    ]
    completed = [
        EvaluationCourse(
            index=index,
            course_id=200 + index,
            name=name,
            credits=credits,
            grade=grade,
            category=category,
        )
        for index, (name, credits, grade, category) in enumerate(rows)
    ]
    result = evaluate(category_bundle(_general_education_pool()), completed, True, True)
    pool = categories_of(result)["general_education"]
    assert (pool.earned, pool.remaining, pool.status) == (25, 6, STATUS_UNMET)


def test_pool_counts_a_row_once_with_smaller_credits():
    pool = {"pool_code": "virtual_pool", "pool_label": "가상묶음"}
    bundle = category_bundle(
        [
            _category("a", 2, "classification", classifications=["전선"], **pool),
            _category("b", 2, "course_list", include_courses=_include((100, 1)), **pool),
        ]
    )
    result = evaluate(bundle, classified((100, 3, "A0", "전선")), True, True)
    assert categories_of(result)["virtual_pool"].earned == 1


def test_pool_is_pending_if_any_member_cannot_be_evaluated():
    pool = {"pool_code": "virtual_pool", "pool_label": "가상묶음"}
    bundle = category_bundle(
        [
            _category("a", 2, "classification", classifications=["전선"], **pool),
            _category("b", 2, "course_list", **pool),
        ]
    )
    pooled = categories_of(evaluate(bundle, classified((90, 9, "A0", "전선")), True, True))
    assert set(pooled) == {"virtual_pool"}
    row = pooled["virtual_pool"]
    assert (row.status, row.required, row.earned, row.remaining) == (STATUS_PENDING, 4, None, None)
    assert row.reason == evaluation.PENDING_CATEGORY_REASON


def test_pool_members_must_share_label():
    bundle = category_bundle(
        [
            _category("a", 1, "classification", classifications=["교필"], pool_code="p"),
            _category(
                "b", 1, "classification", classifications=["교선"], pool_code="p", pool_label="X"
            ),
        ]
    )
    with pytest.raises(evaluation.InvalidRuleDataError):
        evaluate(bundle, [], True, True)


def test_child_categories_are_separate_results():
    bundle = category_bundle(
        [
            _category(
                "basic_math_science", 9, "course_list", include_courses=_include(100, 101, 102)
            ),
            _category(
                "basic_math",
                6,
                "course_list",
                parent_code="basic_math_science",
                include_courses=_include(100, 101),
            ),
            _category(
                "basic_science",
                3,
                "course_list",
                parent_code="basic_math_science",
                include_courses=_include(102),
            ),
        ]
    )
    completed = classified((100, 3, "A0", "교선"), (102, 3, "A0", "교선"))
    rows = categories_of(evaluate(bundle, completed, True, True))
    assert [(r.id, r.earned, r.status) for r in rows.values()] == [
        ("basic_math_science", 6, STATUS_UNMET),
        ("basic_math", 3, STATUS_UNMET),
        ("basic_science", 3, STATUS_MET),
    ]


@pytest.mark.parametrize(
    ("category", "reason"),
    [
        (_category("virtual", 3), evaluation.PENDING_METHOD_REASON),
        (_category("virtual", 3, "course_list"), evaluation.PENDING_CATEGORY_REASON),
    ],
)
def test_category_without_data_stays_pending(category, reason):
    # 총학점(TOTAL)은 채워서, 영역 보류가 프로그램·최종 결과를 보류로 만드는지 본다.
    completed = classified((90, TOTAL, "A0", "전선"))
    result = evaluate(category_bundle([category]), completed, True, True)
    row = categories_of(result)["virtual"]
    assert (row.status, row.required, row.earned, row.remaining) == (STATUS_PENDING, 3, None, None)
    assert row.reason == reason
    assert result.program_results[0].status == STATUS_PENDING
    assert result.graduation_status == STATUS_PENDING


@pytest.mark.parametrize(
    "category",
    [
        _category("virtual", 3, "unknown_method"),
        _category("virtual", 3, "classification", classifications=[]),
    ],
)
def test_invalid_category_method_is_rule_data_error(category):
    with pytest.raises(evaluation.InvalidRuleDataError):
        evaluate(category_bundle([category]), [], True, True)


def test_category_pending_reason_drives_derived_pending_data():
    assert evaluation.category_pending_reason(_category("a", 1)) is not None
    assert evaluation.category_pending_reason(_category("a", 1, "course_list")) is not None
    assert (
        evaluation.category_pending_reason(
            _category("a", 1, "course_list", include_courses=_include(1))
        )
        is None
    )
    assert (
        evaluation.category_pending_reason(
            _category("a", 1, "classification", classifications=["전필"])
        )
        is None
    )


def test_all_categories_met_makes_final_status_met():
    categories = [
        *_general_education_pool(),
        _category("major", 6, "classification", classifications=["전필", "전선"]),
    ]
    bundle = category_bundle(categories)
    for program in bundle["program_results"]:
        program["total_credits"] = 37
    completed = classified(
        (80, 1, "P", "교필"),
        *[(90 + i, 3, "A0", "교선") for i in range(10)],
        (100, 3, "A0", "전필"),
        (101, 3, "B0", "전선"),
    )
    result = evaluate(bundle, completed, True, True)
    assert [row.status for row in result.program_results[0].categories] == [STATUS_MET] * 2
    assert result.program_results[0].status == STATUS_MET
    assert result.graduation_status == STATUS_MET
    assert result.pending_data == []


def test_category_unmet_makes_final_status_unmet():
    bundle = category_bundle(
        [_category("major", 60, "classification", classifications=["전필", "전선"])]
    )
    completed = classified(*[(90 + i, 3, "A0", "전필") for i in range(7)])
    result = evaluate(bundle, completed, True, True)
    assert result.program_results[0].total.status == STATUS_MET
    assert result.graduation_status == STATUS_UNMET


def test_categories_apply_grade_and_retake_rules():
    bundle = category_bundle(
        [_category("major", 9, "classification", classifications=["전필", "전선"])]
    )
    completed = classified(
        (90, 3, "F", "전필"),
        (91, 3, "C+(삭제)", "전필"),
        (91, 3, "A0", "전필", True),
        (92, 3, None, "전선"),
        (93, 3, "NP", "전선"),
        (94, 3, "P", "전선"),
    )
    major = categories_of(evaluate(bundle, completed, True, True))["major"]
    assert (major.earned, major.remaining, major.status) == (6, 3, STATUS_UNMET)


def test_categories_use_resolved_credits(monkeypatch):
    # 1번 과목의 과목 데이터 학점은 3. CREDIT_SOURCE="min"이면 영역 학점도 3으로 센다.
    monkeypatch.setattr(evaluation, "CREDIT_SOURCE", "min")
    bundle = make_bundle("general", "ai", data_complete=True)
    bundle["program_results"][0]["categories"] = [
        _category("major", 3, "classification", classifications=["전필"])
    ]
    result = evaluate(bundle, classified((1, 4, "A0", "전필")), True, True)
    assert categories_of(result)["major"].earned == 3


# --- 확인되지 않은 조건 경고 (2026-12-10 결정) ------------------------------------


def _with_notes(bundle, notes_by_program):
    for program in bundle["program_results"]:
        program["unverified_notes"] = notes_by_program.get(program["program"], [])
    return bundle


def test_unverified_notes_become_warnings_without_blocking_met():
    bundle = _with_notes(
        make_bundle("engineering", "ai", data_complete=True),
        {"engineering": ["가상 공통 조건"], "general": ["가상 공통 조건", "가상 일반 조건"]},
    )
    for program in bundle["program_results"]:
        program["categories"] = []
    result = evaluate(bundle, full_engineering_courses(), True, True)
    assert result.graduation_status == STATUS_MET
    # 두 프로그램에 같은 안내는 한 번만, 일부 프로그램만의 안내는 프로그램 기준을 붙인다.
    assert result.warnings.count("확인되지 않은 조건: 가상 공통 조건") == 1
    assert "(일반프로그램 기준) 확인되지 않은 조건: 가상 일반 조건" in result.warnings


def test_unverified_notes_warn_for_general_only_request():
    bundle = _with_notes(make_bundle("general", "software"), {"general": ["가상 일반 조건"]})
    result = evaluate(bundle, [], True, True)
    assert "확인되지 않은 조건: 가상 일반 조건" in result.warnings


def test_bundle_without_unverified_notes_adds_no_warning():
    result = evaluate(make_bundle("general", "software"), [], True, True)
    assert not any(w.startswith("확인되지 않은 조건") for w in result.warnings)


# --- 수강 예정 과목 시뮬레이션 (include_planned) --------------------------------


def _simulate(bundle, completed, include_planned):
    completed = {row["program"]: completed for row in bundle["program_results"]}
    return evaluate_by_program(bundle, completed, True, True, include_planned=include_planned)


def test_planned_courses_count_only_with_flag():
    completed = courses((1, 3, "A0"), (2, 3, None), (3, 3, ""))
    bundle = make_bundle("general", "ai")

    current = _simulate(bundle, completed, include_planned=False)
    assert current.program_results[0].total.earned == 3
    assert common_by_id(current)["sub_major_required"].completed_count == 1
    assert [n.index for n in current.excluded_courses] == [1, 2]
    assert current.planned_included is False
    assert evaluation.PLANNED_WARNING not in current.warnings

    simulated = _simulate(bundle, completed, include_planned=True)
    assert simulated.program_results[0].total.earned == 9
    group = common_by_id(simulated)["sub_major_required"]
    assert (group.completed_count, group.status) == (3, STATUS_MET)
    assert simulated.excluded_courses == []
    assert simulated.planned_included is True
    assert simulated.warnings[0] == evaluation.PLANNED_WARNING
    assert simulated.warnings.count(evaluation.PLANNED_WARNING) == 1


def test_planned_courses_fill_categories_and_required_courses():
    bundle = make_bundle("engineering", "software")
    for program in bundle["program_results"]:
        program["categories"] = [
            {
                "code": "virtual_area",
                "min_credits": 6,
                "count_method": "classification",
                "classifications": ["전선"],
            }
        ]
    completed = [
        EvaluationCourse(
            index=0, course_id=11, name="가상필수A", credits=3, grade=None, category="전선"
        ),
        EvaluationCourse(
            index=1, course_id=90, name="가상과목", credits=3, grade=None, category="전선"
        ),
    ]
    current = _simulate(bundle, completed, include_planned=False).program_results[0]
    assert current.categories[0].earned == 0
    assert {m.name for m in current.missing_required_courses} == {"가상필수A", "가상필수B"}

    simulated = _simulate(bundle, completed, include_planned=True).program_results[0]
    assert (simulated.categories[0].earned, simulated.categories[0].status) == (6, STATUS_MET)
    groups = {g.id: g.status for g in simulated.course_groups}
    assert groups["required_a"] == STATUS_MET
    assert [m.name for m in simulated.missing_required_courses] == ["가상필수B"]


def test_planned_row_of_completed_course_counts_once():
    completed = courses((1, 3, "B0"), (1, 3, None))
    result = _simulate(make_bundle("general", "ai"), completed, include_planned=True)
    assert result.program_results[0].total.earned == 3
    assert common_by_id(result)["sub_major_required"].completed_count == 1
    [notice] = result.excluded_courses
    assert notice.index == 1
    assert notice.reason == evaluation.PLANNED_ALREADY_COMPLETED_REASON.format(index=0)


def test_same_planned_course_twice_counts_once():
    completed = courses((1, 3, None), (1, 3, None))
    result = _simulate(make_bundle("general", "ai"), completed, include_planned=True)
    assert result.program_results[0].total.earned == 3
    assert [n.index for n in result.excluded_courses] == [1]


@pytest.mark.parametrize("grade", ["F", "NP", "C+(삭제)", "(삭제)", "X?"])
def test_include_planned_does_not_change_other_non_recognized_grades(grade):
    completed = courses((1, 3, grade), (90, 3, "A0"))
    result = _simulate(make_bundle("general", "ai"), completed, include_planned=True)
    assert result.program_results[0].total.earned == 3
    assert common_by_id(result)["sub_major_required"].completed_count == 0
    assert [n.index for n in result.excluded_courses] == [0]


def test_planned_retake_after_f_counts_once():
    completed = courses((1, 3, "F"), (1, 3, None, True))
    result = _simulate(make_bundle("general", "ai"), completed, include_planned=True)
    assert result.program_results[0].total.earned == 3
    assert common_by_id(result)["sub_major_required"].completed_count == 1


# --- 미충족 영역의 들을 수 있는 과목 (remaining_courses) -------------------------


def _remaining(result, code):
    return [
        (item.name, item.course_numbers, item.credits, item.counted_credits)
        for item in categories_of(result)[code].remaining_courses
    ]


def test_unmet_course_list_lists_untaken_courses_sorted_by_name():
    bundle = category_bundle(
        [
            _category(
                "engineering_design",
                6,
                "course_list",
                include_courses=_include((102, 2), 100, 101),
            )
        ]
    )
    completed = classified((100, 3, "A+", "전선"), (101, 3, "C+(삭제)", "전선"))
    result = evaluate(bundle, completed, True, True)
    # 101은 (삭제) 성적이라 이수로 보지 않으므로 목록에 남는다.
    assert _remaining(result, "engineering_design") == [
        ("가상영역과목101", ["Z101"], 3, None),
        ("가상영역과목102", ["Z102"], 3, 2.0),
    ]


def test_met_category_has_no_remaining_courses():
    bundle = category_bundle(
        [_category("engineering_subject", 3, "course_list", include_courses=_include(100, 101))]
    )
    result = evaluate(bundle, classified((100, 3, "A0", "전선")), True, True)
    assert categories_of(result)["engineering_subject"].status == STATUS_MET
    assert _remaining(result, "engineering_subject") == []


def test_classification_and_pending_categories_have_no_remaining_courses():
    bundle = category_bundle(
        [
            _category("major", 9, "classification", classifications=["전선"]),
            _category("engineering_subject", 6, "course_list"),
        ]
    )
    result = evaluate(bundle, classified((100, 3, "A0", "전선")), True, True)
    assert categories_of(result)["major"].status == STATUS_UNMET
    assert _remaining(result, "major") == []
    assert categories_of(result)["engineering_subject"].status == STATUS_PENDING
    assert _remaining(result, "engineering_subject") == []


def test_equivalent_taken_course_is_not_remaining():
    bundle = category_bundle(
        [_category("engineering_subject", 9, "course_list", include_courses=_include(100, 101))]
    )
    # 옛 과목 90이 verified 관계로 100을 대신한다.
    result = evaluate(bundle, classified((90, 3, "A0", "전선", False, [100])), True, True)
    assert [row[0] for row in _remaining(result, "engineering_subject")] == ["가상영역과목101"]


def test_parent_and_child_categories_list_their_own_courses():
    bundle = category_bundle(
        [
            _category(
                "basic_math_science", 9, "course_list", include_courses=_include(100, 101, 102)
            ),
            _category(
                "basic_math",
                6,
                "course_list",
                include_courses=_include(100, 101),
                parent_code="basic_math_science",
            ),
        ]
    )
    result = evaluate(bundle, classified((100, 3, "A0", "교선")), True, True)
    assert [row[0] for row in _remaining(result, "basic_math_science")] == [
        "가상영역과목101",
        "가상영역과목102",
    ]
    assert [row[0] for row in _remaining(result, "basic_math")] == ["가상영역과목101"]


def test_planned_course_disappears_from_remaining_courses():
    bundle = category_bundle(
        [_category("engineering_subject", 9, "course_list", include_courses=_include(100, 101))]
    )
    completed = {"general": classified((100, 3, "A0", "전선"), (101, 3, None, "전선"))}
    current = evaluate_by_program(bundle, completed, True, True, include_planned=False)
    assert [row[0] for row in _remaining(current, "engineering_subject")] == ["가상영역과목101"]
    simulated = evaluate_by_program(bundle, completed, True, True, include_planned=True)
    assert _remaining(simulated, "engineering_subject") == []

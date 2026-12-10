"""2024학번 졸업요건 판정 시나리오 테스트 (#19).

가상 데이터가 아니라 실제 공식 2024 시드(학점표·세부전공필수·공통 요건·공학 필수과목·과목번호·영역별
인정 과목)를 트랜잭션 안에 적재하고 `POST /evaluate`를 FastAPI 테스트 클라이언트로 호출한다.
기대값은 docs/requirements.md, docs/api-spec.md, docs/data-verification.md에서 도출했다.
구현 결과를 보고 맞추지 않았고, 명세와 다른 동작은 xfail(strict=True)로 남긴다.

과목 행은 시드된 과목명·4자리 과목번호·학점으로 만들고 KLAS 학정번호 형식(`I030-1-0019-01`)을 쓴다.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db import SessionLocal, engine, get_db
from app.main import app
from app.models import Course, CourseNumber
from app.seed_official_ai_group import seed_verified_ai_group
from app.seed_official_category_courses import seed_verified_category_courses
from app.seed_official_common import seed_verified_common_rules
from app.seed_official_course_numbers import seed_verified_course_numbers
from app.seed_official_credits import seed_verified_credit_rules
from app.seed_official_engineering import seed_verified_engineering_rules

YEAR = 2024
SCOPE_WARNING = "일반 신입학 기준으로 판정했습니다"

# 설계학점이 0인 3학점 전공 과목(공학주제). 일반 전공 60과 공학주제 60을 채우는 데 쓴다.
FILLERS = [
    "디지털논리",
    "웹프로그래밍",
    "자료구조",
    "객체지향프로그래밍",
    "시스템소프트웨어",
    "오픈소스소프트웨어개발",
    "데이터베이스",
    "컴퓨터구조",
    "데이터통신",
    "가상세계",
    "모바일프로그래밍",
    "프로그래밍언어론",
    "컴퓨터그래픽스",
    "컴퓨터네트워크",
    "컴퓨터애니메이션",
    "네트워크보안",
    "무선네트워크",
    "정보시스템응용",
    "최신정보보안이론",
    "미래네트워크특강",
    "혼합현실",
]
# 필수 그룹을 채우는 전공 과목. 설계학점: 고급C 2, 공학설계입문 3, 캡스톤1 3, 심화전공실습 2,
# 고급프로그래밍 1, 알고리즘 1 = 12 (이산수학 0).
REQUIRED_MAJOR = [
    ("고급C프로그래밍및설계", "전필"),
    ("공학설계입문", "전필"),
    ("이산수학", "전필"),
    ("산학협력캡스톤설계1", "전선"),
    ("심화전공실습", "전선"),
    ("고급프로그래밍", "전선"),
    ("알고리즘", "전선"),
]
C_FAMILY = ["C프로그래밍", "스마트사회와인공지능"]  # KLAS 이수구분 교필, 각 3학점
MSC_MATH = ["대학수학및연습1", "대학수학및연습2"]
MSC_SCIENCE = ["대학물리학1", "대학물리학2"]
AI_REQUIRED = ["인공지능", "빅데이터처리및응용", "컴퓨터비전", "기계학습", "딥러닝실습"]


@pytest.fixture(scope="module")
def session():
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
            yield db
        finally:
            app.dependency_overrides.pop(get_db, None)
            db.close()
            outer.rollback()


@pytest.fixture(scope="module")
def client(session):
    return TestClient(app)


@pytest.fixture(scope="module")
def catalog(session):
    """시드된 과목명 -> (4자리 과목번호, 학점). 번호가 여럿이면 가장 작은 번호."""
    rows = session.execute(
        select(Course.name, Course.credits, CourseNumber.course_number).join(
            CourseNumber, CourseNumber.course_id == Course.course_id
        )
    ).all()
    result = {}
    for name, credits, number in sorted(rows, key=lambda row: row.course_number):
        if credits is not None:  # 대학화학은 학점이 NULL이라 시나리오에 쓰지 않는다
            result.setdefault(name, (number, int(credits)))
    return result


# ---------------------------------------------------------------- 요청 빌더


class Transcript:
    """시드 과목명으로 이수 행을 쌓는 작은 빌더. 학점·번호는 시드에서 가져온다."""

    def __init__(self, catalog):
        self.catalog = catalog
        self.rows = []

    def course(self, name, category, grade="A0", is_retake=False, number=None, credits=None):
        seeded_number, seeded_credits = self.catalog[name]
        number = number or seeded_number
        self.rows.append(
            {
                "year": 2024,
                "term": "1",
                "course_code": f"I030-1-{number}-01",
                "name": name,
                "category": category,
                "credits": credits if credits is not None else seeded_credits,
                "grade": grade,
                "is_retake": is_retake,
            }
        )
        return self

    def many(self, names, category, **kwargs):
        for name in names:
            self.course(name, category, **kwargs)
        return self

    def liberal(self, count, category="교선", credits=3, prefix="교양과목"):
        """과목 데이터에 없는 교양 과목(학정번호 없음, 이름만)."""
        start = sum(1 for row in self.rows if row["name"].startswith(prefix))
        for i in range(count):
            self.rows.append(
                {
                    "year": 2024,
                    "term": "2",
                    "course_code": None,
                    "name": f"{prefix}{start + i + 1}",
                    "category": category,
                    "credits": credits,
                    "grade": "A0",
                    "is_retake": False,
                }
            )
        return self

    def welcome(self):
        """광운인되기: 1학점 교필(과목 데이터에 없음)."""
        self.rows.append(
            {
                "year": 2024,
                "term": "1",
                "course_code": None,
                "name": "광운인되기",
                "category": "교필",
                "credits": 1,
                "grade": "P",
                "is_retake": False,
            }
        )
        return self


def general_major(catalog, fillers=13):
    """일반 전공 60: 필수 전공 7과목 + 필러 13과목, 모두 3학점 전필·전선."""
    t = Transcript(catalog)
    for name, category in REQUIRED_MAJOR:
        t.course(name, category)
    t.many(FILLERS[:fillers], "전선")
    return t


def engineering_student(catalog, fillers=13, design_drop=False, math=MSC_MATH, science=MSC_SCIENCE):
    """공학 요건과 일반 요건을 모두 채우는 소프트웨어전공 학생.

    전공(전필+전선) 60 + C프로그래밍·스마트사회와인공지능(교필) 6 = 공학주제 66, 설계 12,
    수리와자연 12(수학 6 + 기초과학 6), 교양 31 + 교선 추가분으로 총 133 이상.
    """
    t = general_major(catalog, fillers)
    if design_drop:
        # 알고리즘(설계 1)을 설계 0 필러로 바꿔 설계 학점을 11로 낮춘다.
        t.rows = [row for row in t.rows if row["name"] != "알고리즘"]
        t.course(FILLERS[fillers], "전선")
    t.many(C_FAMILY, "교필")
    t.many(math, "교선")
    t.many(science, "교선")
    t.welcome().liberal(20)
    return t


def request(rows, program="engineering", sub_major="software", thesis=True, topcit=True, year=YEAR):
    return {
        "admission_year": year,
        "program": program,
        "sub_major": sub_major,
        "thesis_passed": thesis,
        "topcit_taken": topcit,
        "courses": rows,
    }


# ---------------------------------------------------------------- 응답 조회 헬퍼


def evaluate(client, body):
    response = client.post("/evaluate", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def program_result(body, program):
    return next(row for row in body["program_results"] if row["program"] == program)


def category(body, program, category_id):
    return next(
        row for row in program_result(body, program)["categories"] if row["id"] == category_id
    )


def common(body, requirement_id):
    return next(row for row in body["common_requirements"] if row["id"] == requirement_id)


def numbers(row):
    return row["required"], row["earned"], row["remaining"], row["status"]


# ---------------------------------------------------------------- 1~2, 공학 AND 판정


def test_1_engineering_software_all_met(client, catalog):
    """공학+소프트웨어: 모든 영역을 채우면 met이고 판정 보류가 없다."""
    body = evaluate(client, request(engineering_student(catalog).rows))
    assert body["graduation_status"] == "met"
    assert body["pending_data"] == []
    assert [row["program"] for row in body["program_results"]] == ["engineering", "general"]
    for result in body["program_results"]:
        assert result["status"] == "met"
        assert result["total"]["required"] == 133
        assert result["total"]["status"] == "met"
        assert result["missing_required_courses"] == []
        for row in result["categories"]:
            assert row["status"] == "met", row
        for group in result["course_groups"]:
            assert group["status"] == "met", group
    assert category(body, "engineering", "engineering_subject")["required"] == 60
    assert category(body, "engineering", "engineering_design")["required"] == 12
    assert category(body, "engineering", "basic_math_science")["required"] == 12
    assert category(body, "engineering", "engineering_subject")["earned"] >= 60
    assert category(body, "general", "major")["required"] == 60
    assert category(body, "general", "major")["earned"] >= 60
    # 소프트웨어전공에는 세부전공필수가 없다.
    assert "sub_major_required" not in {row["id"] for row in body["common_requirements"]}
    assert common(body, "thesis")["status"] == "met"
    assert common(body, "topcit")["status"] == "met"
    # 일반 신입학 기준 판정 범위 경고는 항상 붙는다.
    assert any(SCOPE_WARNING in warning for warning in body["warnings"])


def test_2_design_11_makes_engineering_unmet_but_general_met(client, catalog):
    """설계 11학점이면 공학이 unmet이고 engineering_design 부족분이 1, 일반은 그대로 met."""
    body = evaluate(client, request(engineering_student(catalog, design_drop=True).rows))
    design = category(body, "engineering", "engineering_design")
    assert numbers(design) == (12, 11, 1, "unmet")
    # 설계 11을 채우는 과목은 공학주제에도 들어 있으므로 공학주제는 영향 없음.
    assert category(body, "engineering", "engineering_subject")["status"] == "met"
    assert program_result(body, "engineering")["status"] == "unmet"
    assert program_result(body, "general")["status"] == "met"
    assert body["graduation_status"] == "unmet"


def test_2b_short_design_lists_untaken_design_courses_with_counted_credits(client, catalog):
    """설계 11이면 공학 설계 영역에 아직 안 들은 설계 과목이 설계학점과 함께 나온다."""
    body = evaluate(client, request(engineering_student(catalog, design_drop=True).rows))
    design = category(body, "engineering", "engineering_design")
    remaining = {row["name"]: row for row in design["remaining_courses"]}
    assert len(remaining) == 10  # 설계 15과목 중 이수한 5과목(알고리즘 제외)을 뺀 나머지
    assert remaining["알고리즘"]["counted_credits"] == 1.0
    assert remaining["알고리즘"]["credits"] == catalog["알고리즘"][1]
    assert remaining["알고리즘"]["course_numbers"] == [catalog["알고리즘"][0]]
    assert "공학설계입문" not in remaining
    assert design["remaining_courses"] == sorted(
        design["remaining_courses"], key=lambda row: row["name"]
    )
    # 충족한 영역과 이수구분 방식 영역은 빈 목록이다.
    assert category(body, "engineering", "engineering_subject")["remaining_courses"] == []
    assert category(body, "general", "major")["remaining_courses"] == []


# ---------------------------------------------------------------- 3, 수리와자연 하위 조건


def test_3_math_3_credits_makes_math_child_unmet(client, catalog):
    """수리와자연 합 12학점이어도 수학이 3학점뿐이면 수학 하위 영역이 unmet."""
    t = engineering_student(
        catalog,
        math=["대학수학및연습1"],
        science=["대학물리학1", "대학물리학2", "대학화학및실험2"],
    )
    body = evaluate(client, request(t.rows))
    msc = category(body, "engineering", "basic_math_science")
    assert msc["earned"] == 12
    math = category(body, "engineering", "basic_math")
    assert numbers(math) == (6, 3, 3, "unmet")
    assert category(body, "engineering", "basic_science")["status"] == "met"
    # 하위 조건은 부모와 따로 판정하므로(api-spec) 부모 12학점은 met일 수 있지만,
    # 하위 영역 하나가 unmet이면 공학 프로그램과 전체 판정은 unmet이다.
    assert msc["status"] == "met"
    assert program_result(body, "engineering")["status"] == "unmet"
    assert body["graduation_status"] == "unmet"


# ---------------------------------------------------------------- 4, 공학 AND 일반


def test_4_engineering_met_but_general_major_short_is_overall_unmet(client, catalog):
    """전공 57 + C·스마트사회 6 = 공학주제 63(충족)이지만 일반 전공 57 < 60이면 전체 unmet."""
    body = evaluate(client, request(engineering_student(catalog, fillers=12).rows))
    assert category(body, "engineering", "engineering_subject")["status"] == "met"
    assert program_result(body, "engineering")["status"] == "met"  # 공학 쪽은 모두 충족
    assert numbers(category(body, "general", "major")) == (60, 57, 3, "unmet")
    assert program_result(body, "general")["status"] == "unmet"
    assert body["graduation_status"] == "unmet"


def test_4b_c_family_labeled_major_is_still_excluded_from_general_major(client, catalog):
    """C프로그래밍·스마트사회와인공지능을 전선으로 입력해도 일반 전공 학점에서 제외한다."""
    t = general_major(catalog, fillers=12)  # 57
    t.many(C_FAMILY, "전선")  # 제외 과목이므로 63이 되면 안 된다
    body = evaluate(client, request(t.rows, program="general"))
    assert numbers(category(body, "general", "major")) == (60, 57, 3, "unmet")


# ---------------------------------------------------------------- 5~7, 일반 프로그램


def test_5_general_software_met(client, catalog):
    """일반+소프트웨어: 전공 60 + 교양 31 + 총 133이면 met이고 일반 결과만 나온다."""
    t = general_major(catalog)  # 전공 60
    t.welcome().liberal(10).liberal(32, prefix="추가교양")  # 교양 31 + 총 133 이상으로 채움
    body = evaluate(client, request(t.rows, program="general"))
    assert [row["program"] for row in body["program_results"]] == ["general"]
    result = program_result(body, "general")
    assert result["status"] == "met"
    assert numbers(category(body, "general", "major")) == (60, 60, 0, "met")
    assert category(body, "general", "general_education")["status"] == "met"
    assert result["total"]["required"] == 133
    assert result["total"]["status"] == "met"
    assert body["graduation_status"] == "met"
    assert body["pending_data"] == []


def test_6_three_credit_gyopil_does_not_fill_liberal_arts(client, catalog):
    """3학점 교필 6 + 교선 24 + 광운인되기 1 -> 교양 earned 25(교필 3학점은 어디에도 안 센다)."""
    t = general_major(catalog)
    t.many(C_FAMILY, "교필").liberal(8).welcome()
    body = evaluate(client, request(t.rows, program="general"))
    liberal = category(body, "general", "general_education")
    assert numbers(liberal) == (31, 25, 6, "unmet")
    assert program_result(body, "general")["status"] == "unmet"
    assert body["graduation_status"] == "unmet"


def test_7_thirty_three_balanced_without_welcome_is_met(client, catalog):
    """광운인되기 없이 교선 33학점이면 교양 31을 채운다(필수교양 폐지분을 균형교양으로 충족)."""
    t = general_major(catalog)
    t.liberal(11)
    body = evaluate(client, request(t.rows, program="general"))
    liberal = category(body, "general", "general_education")
    assert liberal["required"] == 31
    assert liberal["earned"] == 33
    assert liberal["status"] == "met"


def test_7b_thirty_balanced_without_welcome_is_short_by_one(client, catalog):
    """교선 30학점만 있고 광운인되기가 없으면 교양 30/31로 1학점 부족."""
    t = general_major(catalog).liberal(10)
    body = evaluate(client, request(t.rows, program="general"))
    assert numbers(category(body, "general", "general_education")) == (31, 30, 1, "unmet")


# ---------------------------------------------------------------- 8, 인공지능전공 세부전공필수


def ai_engineering(catalog, ai_courses):
    t = engineering_student(catalog)
    t.many(ai_courses, "전선")
    return t


def test_8_ai_sub_major_required_short_by_one(client, catalog):
    """AI 5과목 중 3과목 필요: 2과목만 이수하면 unmet(이수 2, 필요 3)이고 전체 unmet."""
    body = evaluate(
        client,
        request(ai_engineering(catalog, AI_REQUIRED[:2]).rows, sub_major="ai"),
    )
    group = common(body, "sub_major_required")
    assert group["status"] == "unmet"
    assert (group["required_count"], group["completed_count"]) == (3, 2)
    done = {course["name"] for course in group["courses"] if course["completed"]}
    assert done == set(AI_REQUIRED[:2])
    assert body["graduation_status"] == "unmet"


def test_8b_ai_sub_major_required_met(client, catalog):
    """AI 3과목 이수하면 세부전공필수 met이고 전체 met."""
    body = evaluate(
        client,
        request(ai_engineering(catalog, AI_REQUIRED[:3]).rows, sub_major="ai"),
    )
    group = common(body, "sub_major_required")
    assert group["status"] == "met"
    assert (group["required_count"], group["completed_count"]) == (3, 3)
    assert body["graduation_status"] == "met"
    assert body["pending_data"] == []


# ---------------------------------------------------------------- 9, 졸업논문 / TOPCIT


def test_9_thesis_not_passed_is_unmet_although_credits_met(client, catalog):
    body = evaluate(client, request(engineering_student(catalog).rows, thesis=False))
    assert common(body, "thesis")["status"] == "unmet"
    assert common(body, "topcit")["status"] == "met"
    assert all(result["status"] == "met" for result in body["program_results"])
    assert body["graduation_status"] == "unmet"


def test_9b_topcit_not_taken_is_unmet_although_credits_met(client, catalog):
    body = evaluate(client, request(engineering_student(catalog).rows, topcit=False))
    assert common(body, "topcit")["status"] == "unmet"
    assert common(body, "thesis")["status"] == "met"
    assert all(result["status"] == "met" for result in body["program_results"])
    assert body["graduation_status"] == "unmet"


# ---------------------------------------------------------------- 10, 성적·재수강·2학점 교선


def _general_with_extra(catalog, extra_rows, fillers=12):
    """일반 전공 57(60 미만)에 추가 행을 붙인다. 추가 행이 인정되면 60이 된다."""
    t = general_major(catalog, fillers)
    t.rows.extend(extra_rows)
    return t


def _major_row(catalog, name, grade, is_retake=False, category="전선"):
    t = Transcript(catalog).course(name, category, grade=grade, is_retake=is_retake)
    return t.rows[0]


@pytest.mark.parametrize("grade", ["F", "NP", None, "C+(삭제)"])
def test_10_non_passing_rows_do_not_count(client, catalog, grade):
    """F/NP/빈 성적/(삭제) 행은 전공 학점에 안 들어가고 excluded_courses에 사유와 함께 나온다."""
    row = _major_row(catalog, FILLERS[12], grade)
    body = evaluate(client, request(_general_with_extra(catalog, [row]).rows, program="general"))
    assert numbers(category(body, "general", "major")) == (60, 57, 3, "unmet")
    assert len(body["excluded_courses"]) == 1
    assert body["excluded_courses"][0]["name"] == FILLERS[12]


def test_10_p_grade_counts(client, catalog):
    """P는 이수로 인정한다."""
    row = _major_row(catalog, FILLERS[12], "P")
    body = evaluate(client, request(_general_with_extra(catalog, [row]).rows, program="general"))
    assert numbers(category(body, "general", "major")) == (60, 60, 0, "met")


def test_10_deleted_retake_pair_counts_once(client, catalog):
    """원 성적 C+(삭제)와 재수강 A0는 한 번만 센다(57 + 3 = 60, 63이 아님)."""
    rows = [
        _major_row(catalog, FILLERS[12], "C+(삭제)"),
        _major_row(catalog, FILLERS[12], "A0", is_retake=True),
    ]
    body = evaluate(client, request(_general_with_extra(catalog, rows).rows, program="general"))
    assert numbers(category(body, "general", "major")) == (60, 60, 0, "met")
    assert any(row["name"] == FILLERS[12] for row in body["excluded_courses"])


def test_10_retake_without_deleted_mark_counts_once(client, catalog):
    """재수강으로 같은 과목 성적이 두 행(C+, A+) 있어도 학점은 한 번만 센다."""
    rows = [
        _major_row(catalog, FILLERS[12], "C+"),
        _major_row(catalog, FILLERS[12], "A+", is_retake=True),
    ]
    body = evaluate(client, request(_general_with_extra(catalog, rows).rows, program="general"))
    assert numbers(category(body, "general", "major")) == (60, 60, 0, "met")


def test_10_two_credit_balanced_course_does_not_count(client, catalog):
    """2학점 교선 과목은 균형교양(3·4학점만)에 안 센다."""
    t = general_major(catalog).liberal(10)  # 교선 30
    t.liberal(1, credits=2, prefix="실기교양")
    body = evaluate(client, request(t.rows, program="general"))
    assert numbers(category(body, "general", "general_education")) == (31, 30, 1, "unmet")


def test_10_four_credit_balanced_course_counts(client, catalog):
    """4학점 교선은 인정한다(3·4학점)."""
    t = general_major(catalog).liberal(9)  # 27
    t.liberal(1, credits=4, prefix="사학점교양")  # +4 = 31
    body = evaluate(client, request(t.rows, program="general"))
    assert numbers(category(body, "general", "general_education")) == (31, 31, 0, "met")


def test_10_failed_row_does_not_inflate_total(client, catalog):
    """F 행은 총학점에도 안 들어간다."""
    base = general_major(catalog)
    clean = evaluate(client, request(base.rows, program="general"))
    with_f = general_major(catalog)
    with_f.rows.append(_major_row(catalog, FILLERS[13], "F"))
    dirty = evaluate(client, request(with_f.rows, program="general"))
    assert (
        program_result(dirty, "general")["total"]["earned"]
        == program_result(clean, "general")["total"]["earned"]
    )


# ---------------------------------------------------------------- 11, 매칭 실패


def test_11_unmatched_course_counts_in_total_only(client, catalog):
    """과목번호를 찾지 못한 과목은 총학점에는 들어가지만 인정 과목 목록 영역에는 안 센다.

    학정번호가 있으면 이름이 시드 과목과 같아도 이름으로 대체 매칭하지 않는다.
    """
    base = engineering_student(catalog)
    clean = evaluate(client, request(base.rows))
    with_unmatched = engineering_student(catalog)
    # 자료구조실습(공학주제·설계 2학점)을 존재하지 않는 번호로 입력한다.
    with_unmatched.course("자료구조실습", "전선", number="9999")
    body = evaluate(client, request(with_unmatched.rows))

    unmatched = [row for row in body["unmatched_courses"] if row["name"] == "자료구조실습"]
    assert len(unmatched) == 1
    clean_total = program_result(clean, "engineering")["total"]["earned"]
    assert program_result(body, "engineering")["total"]["earned"] == clean_total + 2
    for category_id in ("engineering_subject", "engineering_design", "basic_math_science"):
        assert (
            category(body, "engineering", category_id)["earned"]
            == category(clean, "engineering", category_id)["earned"]
        )
    # 프로그램 범위가 다른 일반 결과에서도 같은 과목은 총학점에만 들어간다.
    assert (
        program_result(body, "general")["total"]["earned"]
        == program_result(clean, "general")["total"]["earned"] + 2
    )


def test_11_unknown_name_without_code_is_unmatched(client, catalog):
    """학정번호가 없고 이름도 시드에 없으면 unmatched이고 사유가 응답에 있다."""
    t = general_major(catalog)
    t.rows.append(
        {
            "year": 2024,
            "term": "1",
            "course_code": None,
            "name": "없는과목",
            "category": "전선",
            "credits": 3,
            "grade": "A0",
            "is_retake": False,
        }
    )
    body = evaluate(client, request(t.rows, program="general"))
    row = next(row for row in body["unmatched_courses"] if row["name"] == "없는과목")
    assert row["reason"]


# ---------------------------------------------------------------- 12, 지원하지 않는 입학년도


def test_12_unsupported_admission_year(client, catalog):
    response = client.post("/evaluate", json=request([], year=2023))
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "UNSUPPORTED_ADMISSION_YEAR"


# ---------------------------------------------------------------- 13, 수강 예정 과목 시뮬레이션


def test_13_two_planned_major_courses_fill_general_major_only_when_simulated(client, catalog):
    """전공 54(6 부족) + 수강 예정 전선 2과목: include_planned면 60으로 충족, 아니면 그대로 부족."""
    t = general_major(catalog, fillers=11)  # 전공 54
    t.welcome().liberal(10).liberal(32, prefix="추가교양")  # 교양 31 + 총학점 충분
    t.many(FILLERS[11:13], "전선", grade=None)  # 수강 예정(성적 없음)

    current = evaluate(client, request(t.rows, program="general"))
    assert current["planned_included"] is False
    assert numbers(category(current, "general", "major")) == (60, 54, 6, "unmet")
    assert current["graduation_status"] == "unmet"

    body = request(t.rows, program="general")
    body["include_planned"] = True
    simulated = evaluate(client, body)
    assert simulated["planned_included"] is True
    assert numbers(category(simulated, "general", "major")) == (60, 60, 0, "met")
    assert program_result(simulated, "general")["status"] == "met"
    assert simulated["graduation_status"] == "met"
    assert "시뮬레이션" in simulated["warnings"][0]


def test_13b_planned_course_fills_engineering_design(client, catalog):
    """설계 11학점 학생이 알고리즘(설계 1)을 수강 예정으로 넣으면 시뮬레이션에서 설계 12 충족."""
    t = engineering_student(catalog, design_drop=True)
    t.course("알고리즘", "전선", grade=None)

    current = evaluate(client, request(t.rows))
    assert numbers(category(current, "engineering", "engineering_design")) == (12, 11, 1, "unmet")

    body = request(t.rows)
    body["include_planned"] = True
    simulated = evaluate(client, body)
    assert numbers(category(simulated, "engineering", "engineering_design")) == (12, 12, 0, "met")
    assert program_result(simulated, "engineering")["status"] == "met"
    assert simulated["graduation_status"] == "met"

"""2024학번 영역별 인정 과목(include)·제외 과목(exclude)을 적재한다.

근거와 확인 범위는 docs/data-verification.md 「2024학번 영역별 인정 과목과 과목번호」 절을 따른다.

- 공학 `engineering_subject`: 이수내규 [별표 2] 3. 공학주제 교과과정표 44과목 전부.
- 공학 `engineering_design`: 같은 표에서 설계학점이 0보다 큰 15과목, counted_credits = 설계학점.
  설계 12학점은 과목별 설계학점의 합으로 판정한다(팀 결정 2026-12-10).
- 공학 `basic_math_science`와 하위 `basic_math`·`basic_science`: 수강신청자료집 2024 표에서
  과목번호가 확인된 13과목. 공학기초 칸의 C프로그래밍·스마트사회와인공지능은 넣지 않는다.
- 일반 `major`: C프로그래밍·스마트사회와인공지능 계열을 exclude로 둔다.

값은 AI 교차검증(추출과 분리된 스크립트 재추출 + 초안과 코드 대조, 불일치 0건)을 거쳤다.
영역-과목 연결 행에는 확인자 칸이 없으므로 졸업요건 범위별 requirement_sources에 확인자
`AI(Claude Opus 5.5)`와 확인일을 남긴다.
"""

from datetime import date
from decimal import Decimal

from sqlalchemy import select

from app.db import SessionLocal
from app.models import (
    Course,
    RequirementCategory,
    RequirementCategoryCourse,
    RequirementSource,
    SourceDocument,
)
from app.seed_official_course_numbers import (
    BYLAW_TABLE_KEY,
    COURSE_GUIDE_KEY,
    DEPARTMENT,
    LOCAL_FILE,
    ensure_number_sources,
    seed_verified_course_numbers,
)
from app.seed_official_credits import ensure_record, seed_verified_credit_rules

AI_REVIEWER = "AI(Claude Opus 5.5)"
AI_REVIEWED_ON = date(2026, 12, 10)
AI_METHOD = (
    "AI 교차검증: 원본 파일에서 스크립트로 다시 추출(#2)해 2026-11-15 AI 초안(#1)과 코드로 "
    "대조, 불일치 0건. 사람이 원문과 대조하지 않음."
)

REQUIREMENT_PDF = {
    "url": f"{LOCAL_FILE}소프트웨어학부 졸업요건(2026ver).pdf",
    "retrieved_on": date(2026, 11, 27),
    "title": "소프트웨어학부 졸업요건(2026ver) PDF",
    "note": "로컬 사본. 다운로드 URL은 기록에 없음. 원용이 2026-11-27 4쪽 붙임1을 열람함. "
    "2쪽 공학 안내·3쪽 일반 안내의 3번째 항목과 4쪽 붙임1 표를 인용함. 기존 '공학/일반 "
    "졸업이수요건 안내(2026ver)' 웹 출처와 같은 자료인지는 확인하지 않아 별도 레코드로 둠.",
}

# 이수내규 [별표 2] 3. 공학주제 교과과정표 44행: (과목명, 설계학점, <tr> 순번(머리행 #0))
ENGINEERING_SUBJECT = (
    ("공학설계입문", 3, 1),
    ("C프로그래밍", 0, 2),
    ("소프트웨어입문세미나", 0, 3),
    ("고급C프로그래밍및설계", 2, 4),
    ("스마트사회와인공지능", 0, 5),
    ("리눅스활용실습", 1, 6),
    ("디지털논리", 0, 7),
    ("고급프로그래밍", 1, 8),
    ("웹프로그래밍", 0, 9),
    ("이산수학", 0, 10),
    ("자료구조실습", 1, 11),
    ("자료구조", 0, 12),
    ("객체지향프로그래밍", 0, 13),
    ("시스템소프트웨어", 0, 14),
    ("오픈소스소프트웨어개발", 0, 15),
    ("응용소프트웨어실습", 1, 16),
    ("운영체제", 1, 17),
    ("데이터베이스", 0, 18),
    ("컴퓨터구조", 0, 19),
    ("데이터통신", 0, 20),
    ("알고리즘", 1, 21),
    ("가상세계", 0, 22),
    ("모바일프로그래밍", 0, 23),
    ("프로그래밍언어론", 0, 24),
    ("인공지능", 0, 25),
    ("빅데이터처리및응용", 0, 26),
    ("심화전공실습", 2, 27),
    ("컴퓨터그래픽스", 0, 28),
    ("컴퓨터네트워크", 0, 29),
    ("컴퓨터비전", 0, 30),
    ("기계학습", 0, 31),
    ("컴파일러", 1, 32),
    ("산학협력캡스톤설계1", 3, 33),
    ("컴퓨터애니메이션실습", 1, 34),
    ("컴퓨터애니메이션", 0, 35),
    ("네트워크보안", 0, 36),
    ("무선네트워크", 0, 37),
    ("소프트웨어공학", 1, 38),
    ("딥러닝실습", 2, 39),
    ("정보시스템응용", 0, 40),
    ("최신정보보안이론", 0, 41),
    ("미래네트워크특강", 0, 42),
    ("혼합현실", 0, 43),
    ("산학협력캡스톤설계2", 3, 44),
)

# 수강신청자료집 PDF 68쪽 '2024 학년도 입학자부터 적용' 표 중 과목번호가 확인된 과목
BASIC_MATH = (
    "대학수학및연습1",
    "대학수학및연습2",
    "공학수학1",
    "공학수학2",
    "선형대수학",
    "벡터해석학및연습",
    "확률및통계",
)
BASIC_SCIENCE = (
    "대학물리학1",
    "대학물리학2",
    "대학화학및실험2",
    "대학물리및실험1",
    "대학물리및실험2",
    "대학화학",
)

# 일반프로그램 전공 학점에서 제외: 졸업요건(2026ver).pdf 3쪽 일반 안내 3번째 항목
GENERAL_MAJOR_EXCLUDED = ("C프로그래밍", "스마트사회와인공지능")

ENGINEERING_REVIEWS = {
    BYLAW_TABLE_KEY: (
        "[별표 2] 3. 공학주제 교과과정표(문서 안 5번째 table) <tr> #1~#44",
        "공학주제 44과목과 과목별 설계학점(이론-실험-설계의 세 번째 수). 설계 15과목. "
        "Technical Writing·수치해석은 표에 없어 넣지 않음(팀 결정 2026-12-10). " + AI_METHOD,
    ),
    COURSE_GUIDE_KEY: (
        "PDF 68쪽(인쇄 66) 소프트웨어학부 '2024 학년도 입학자부터 적용' 표 수학·기초과학 행",
        "수리와자연 인정 과목: 수학 7·기초과학 6. 번호 미확인 3과목(대학화학및실험1·"
        "기초수학및연습·확률및불규칙신호론)과 공학기초 칸(C프로그래밍·인공지능과컴퓨팅사고)은 "
        "넣지 않음(팀 결정 2026-12-10). " + AI_METHOD,
    ),
    "requirement_pdf": (
        "4쪽 붙임1 '2024 학년도 입학자부터 적용' 표(수리와자연 교차 출처) / "
        "2쪽 '공학프로그램 졸업이수요건 안내' 3번째 항목",
        "붙임1 표 수학·기초과학 16행의 과목명·학점·이수구분이 자료집 표와 같음. 2쪽 항목: "
        "C프로그래밍과 컴퓨팅사고는 교양과 공학주제 학점에 모두 반영. " + AI_METHOD,
    ),
}
GENERAL_REVIEW = (
    "3쪽 '일반프로그램 졸업이수요건 안내' 3번째 항목 (no=2975 웹 안내와 같은 문장)",
    "C프로그래밍과 컴퓨팅사고는 교필이라 일반 전공 학점에 포함하지 않음 → major exclude. "
    "컴퓨팅사고를 인공지능과컴퓨팅사고·스마트사회와인공지능(과목번호 5924·4432·8297)까지 "
    "넓힌 것은 별칭 관계(이수내규 [별표 1] 기필 칸, 졸업요건 4쪽 붙임1)에 따른 해석. " + AI_METHOD,
)


def _course(session, name):
    course = session.execute(
        select(Course).filter_by(name=name, department=DEPARTMENT)
    ).scalar_one_or_none()
    if course is None:
        raise ValueError(f"Seed course not found: {DEPARTMENT}/{name}")
    return course


def _link(session, category, course, relation, counted_credits=None):
    return ensure_record(
        session,
        RequirementCategoryCourse,
        {"category_id": category.category_id, "course_id": course.course_id},
        {"relation": relation, "counted_credits": counted_credits},
    )


def _review(session, requirement, source, locator, note):
    ensure_record(
        session,
        RequirementSource,
        {"requirement_id": requirement.requirement_id, "source_id": source.source_id},
        {
            "locator": locator,
            "review_status": "verified",
            "reviewer": AI_REVIEWER,
            "reviewed_on": AI_REVIEWED_ON,
            "note": note,
        },
    )


def seed_verified_category_courses(session):
    seed_verified_course_numbers(session)
    requirements = seed_verified_credit_rules(session)
    sources = ensure_number_sources(session)
    sources["requirement_pdf"] = ensure_record(
        session,
        SourceDocument,
        {"url": REQUIREMENT_PDF["url"], "retrieved_on": REQUIREMENT_PDF["retrieved_on"]},
        {"title": REQUIREMENT_PDF["title"], "note": REQUIREMENT_PDF["note"]},
    )
    links = []
    for requirement in requirements:
        categories = {
            row.category: row
            for row in session.scalars(
                select(RequirementCategory).filter_by(requirement_id=requirement.requirement_id)
            )
        }
        if requirement.program == "engineering":
            for name, design, _ in ENGINEERING_SUBJECT:
                course = _course(session, name)
                links.append(_link(session, categories["engineering_subject"], course, "include"))
                if design > 0:
                    links.append(
                        _link(
                            session,
                            categories["engineering_design"],
                            course,
                            "include",
                            Decimal(design),
                        )
                    )
            for code, names in (("basic_math", BASIC_MATH), ("basic_science", BASIC_SCIENCE)):
                for name in names:
                    course = _course(session, name)
                    links.append(
                        _link(session, categories["basic_math_science"], course, "include")
                    )
                    links.append(_link(session, categories[code], course, "include"))
            for key, (locator, note) in ENGINEERING_REVIEWS.items():
                _review(session, requirement, sources[key], locator, note)
        elif requirement.program == "general":
            for name in GENERAL_MAJOR_EXCLUDED:
                links.append(_link(session, categories["major"], _course(session, name), "exclude"))
            _review(session, requirement, sources["requirement_pdf"], *GENERAL_REVIEW)
        else:
            raise ValueError(f"Unexpected program: {requirement.program}")
    session.flush()
    return links


def main():
    with SessionLocal.begin() as session:
        links = seed_verified_category_courses(session)
        include = sum(link.relation == "include" for link in links)
        print(
            f"Saved/reused {len(links)} category-course links "
            f"({include} include, {len(links) - include} exclude)."
        )
    print("Category links carry AI cross-check records; see docs/data-verification.md.")


if __name__ == "__main__":
    main()

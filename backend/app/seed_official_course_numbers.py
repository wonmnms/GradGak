"""2024학번 공학주제 44과목과 수리와자연(MSC) 13과목의 과목·학점·인정 과목번호(4자리)를 적재한다.

근거와 확인 범위는 docs/data-verification.md 「2024학번 영역별 인정 과목과 과목번호」 절을 따른다.

- 과목번호: 원용이 원본 위치를 확인한 값(확인 기록 1~4회차, 2026-11-27)만 넣는다.
  과목번호는 과목 단위 사실이라 졸업요건 범위와 무관하게 `course_numbers`에 저장하며
  학과코드로 인정 범위를 제한하지 않는다.
- 학점: 교과과정표 [2024학년도] 학점(원용 확인), 교과과정표에 없는 교필 2과목은 이수내규
  공학주제 표 학점(AI 교차검증), MSC는 수강신청자료집 2024 표 학점(AI 교차검증)이다.
  학점이 NULL이고 출처가 학부 졸업요건 안내(2026-10-31)인 기존 과목만 채우며, 이미 학점이
  있는 과목은 값이 같은지만 확인한다. 그 밖의 값이면 덮어쓰지 않고 중단한다.
- 번호를 확인하지 못한 MSC 3과목(대학화학및실험1·기초수학및연습·확률및불규칙신호론)은 넣지 않는다.
"""

from datetime import date

from sqlalchemy import select, text

from app.db import SessionLocal
from app.models import Course, CourseNumber, SourceDocument
from app.seed_courses import ensure_course
from app.seed_official_ai_group import seed_verified_ai_group
from app.seed_official_credits import REVIEW_DATE, SOURCE_URL, ensure_record
from app.seed_official_engineering import seed_verified_engineering_rules

DEPARTMENT = "소프트웨어학부"
REVIEWER = "원용"
REVIEWED_ON = date(2026, 11, 27)
AI_REVIEWED_ON = date(2026, 12, 10)

# 다운로드 URL이 기록되지 않은 로컬 사본은 URL 대신 이 접두어와 파일명으로 식별한다.
# 웹 주소가 아니며 추정한 URL도 아니다. 비공개 자료는 private: 접두어를 쓴다.
LOCAL_FILE = "local-file:"
PRIVATE = "private:"

CURRICULUM_KEY = "curriculum"
SAME_COURSE_KEY = "same_course"
TRANSCRIPT_KEY = "transcript"
TIMETABLE_KEY = "timetable"
OWNER_RECORD_KEY = "owner_record"
BYLAW_TABLE_KEY = "bylaw_table"
COURSE_GUIDE_KEY = "course_guide"

SOURCES = {
    CURRICULUM_KEY: {
        "url": f"{LOCAL_FILE}8. 2027_소프트_교과과정표.xlsx",
        "retrieved_on": REVIEWED_ON,
        "title": "소프트웨어학부 교과과정표(2001~2027학년도 구간, 8. 2027_소프트_교과과정표.xlsx)",
        "note": "원용이 2026-11-27 열람·대조한 로컬 사본. 다운로드 URL은 기록에 없음. "
        "시트 '소프트웨어학부'의 학년도별 구간을 행 번호로 인용함. "
        "기존 '광운대학교 2024 교과과정표'(Download.jsp) 출처와 같은 파일인지는 확인하지 않아 "
        "별도 레코드로 둠.",
    },
    SAME_COURSE_KEY: {
        "url": f"{LOCAL_FILE}동일교과목 현황표_20260731.xls",
        "retrieved_on": REVIEWED_ON,
        "title": "동일교과목 현황표(출력일자 2026-07-31)",
        "note": "원용이 2026-11-27 열람·대조한 로컬 사본. 다운로드 URL은 기록에 없음. "
        "열: 학정번호 | 수강신청 과목명(A) | 동일교과목번호 | 기수강 과목명(B). "
        "재수강 기준표이므로 행 전체를 대체 인정 근거로 쓰지 않고, 원용이 확인한 행만 인용함.",
    },
    TRANSCRIPT_KEY: {
        "url": f"{PRIVATE}원용 본인 KLAS 이수내역",
        "retrieved_on": REVIEWED_ON,
        "title": "원용 본인 KLAS 이수내역(비공개, 저장소에 없음)",
        "note": "비공개 개인 자료. 저장소·DB에 내용과 학번을 저장하지 않음. "
        "C프로그래밍 과목번호 확인에만 사용함.",
    },
    TIMETABLE_KEY: {
        "url": f"{LOCAL_FILE}2026학년도 2학기 개설과목 및 강의시간표 (폐강정정기간).xlsx",
        "retrieved_on": REVIEWED_ON,
        "title": "2026학년도 2학기 개설과목 및 강의시간표(폐강정정기간)",
        "note": "원용이 2026-11-27 열람·대조한 로컬 사본. 다운로드 URL은 기록에 없음. "
        "시트 '강의시간표'의 엑셀 행 번호로 인용함. 2024 표에 번호가 없는 교양 과목은 "
        "2026-2 시간표 번호로 채운다는 원용 결정(2026-11-27)에 따라 과목번호에만 사용함.",
    },
    OWNER_RECORD_KEY: {
        "url": f"{PRIVATE}원용 과목번호 확인 기록 02-confirmations.md",
        "retrieved_on": REVIEWED_ON,
        "title": "원용 과목번호 확인 기록(비공개 작업 파일, 저장소에 없음)",
        "note": "원용이 학정번호를 직접 제공한 기록(4회차). 공개 자료 위치가 기록되지 않은 "
        "과목번호(대학물리학1 9753)에만 사용함.",
    },
    BYLAW_TABLE_KEY: {
        "url": f"{LOCAL_FILE}광운대학교 소프트웨어학부.mhtml",
        "retrieved_on": AI_REVIEWED_ON,
        "title": "컴퓨터소프트웨어 프로그램 이수내규(2024.7.15 개정) 저장본(complete_bylaw.php)",
        "note": "complete_bylaw.php 페이지의 로컬 저장본. [별표 2] 3. 공학주제 교과과정표(문서 안 "
        "5번째 table)를 <tr> 순번(머리행 #0)으로 인용함. 기존 2026-11-26 조회 이수내규 레코드와 "
        "같은 내용인지 대조하지 않아 별도 레코드로 둠. 표 값은 AI 교차검증(2026-12-10).",
    },
    COURSE_GUIDE_KEY: {
        "url": f"{LOCAL_FILE}2026학년도 2학기 수강신청자료집(전체)_v3.pdf",
        "retrieved_on": AI_REVIEWED_ON,
        "title": "2026학년도 2학기 수강신청자료집(전체) v3",
        "note": "로컬 사본. 다운로드 URL은 기록에 없음. PDF 68쪽(인쇄 66) 소프트웨어학부 "
        "'2024 학년도 입학자부터 적용' 표를 인용함. 표 값은 AI 교차검증(2026-12-10).",
    },
}

# 과목 학점과 그 근거 출처. 학점 None은 원문에 학점이 없다는 뜻이며 0학점이 아니다.
# 교과과정표 학점은 원용이 확인 기록 1·3회차에서 I열까지 확인한 값이다.
COURSE_CREDITS = (
    # 이수내규 [별표 2] 3. 공학주제 교과과정표 44과목
    ("공학설계입문", 3, CURRICULUM_KEY),
    ("C프로그래밍", 3, BYLAW_TABLE_KEY),
    ("소프트웨어입문세미나", 1, CURRICULUM_KEY),
    ("고급C프로그래밍및설계", 3, CURRICULUM_KEY),
    ("스마트사회와인공지능", 3, BYLAW_TABLE_KEY),
    ("리눅스활용실습", 2, CURRICULUM_KEY),
    ("디지털논리", 3, CURRICULUM_KEY),
    ("고급프로그래밍", 3, CURRICULUM_KEY),
    ("웹프로그래밍", 3, CURRICULUM_KEY),
    ("이산수학", 3, CURRICULUM_KEY),
    ("자료구조실습", 2, CURRICULUM_KEY),
    ("자료구조", 3, CURRICULUM_KEY),
    ("객체지향프로그래밍", 3, CURRICULUM_KEY),
    ("시스템소프트웨어", 3, CURRICULUM_KEY),
    ("오픈소스소프트웨어개발", 3, CURRICULUM_KEY),
    ("응용소프트웨어실습", 3, CURRICULUM_KEY),
    ("운영체제", 3, CURRICULUM_KEY),
    ("데이터베이스", 3, CURRICULUM_KEY),
    ("컴퓨터구조", 3, CURRICULUM_KEY),
    ("데이터통신", 3, CURRICULUM_KEY),
    ("알고리즘", 3, CURRICULUM_KEY),
    ("가상세계", 3, CURRICULUM_KEY),
    ("모바일프로그래밍", 3, CURRICULUM_KEY),
    ("프로그래밍언어론", 3, CURRICULUM_KEY),
    ("인공지능", 3, CURRICULUM_KEY),
    ("빅데이터처리및응용", 3, CURRICULUM_KEY),
    ("심화전공실습", 3, CURRICULUM_KEY),
    ("컴퓨터그래픽스", 3, CURRICULUM_KEY),
    ("컴퓨터네트워크", 3, CURRICULUM_KEY),
    ("컴퓨터비전", 3, CURRICULUM_KEY),
    ("기계학습", 3, CURRICULUM_KEY),
    ("컴파일러", 3, CURRICULUM_KEY),
    ("산학협력캡스톤설계1", 3, CURRICULUM_KEY),
    ("컴퓨터애니메이션실습", 2, CURRICULUM_KEY),
    ("컴퓨터애니메이션", 3, CURRICULUM_KEY),
    ("네트워크보안", 3, CURRICULUM_KEY),
    ("무선네트워크", 3, CURRICULUM_KEY),
    ("소프트웨어공학", 3, CURRICULUM_KEY),
    ("딥러닝실습", 2, CURRICULUM_KEY),
    ("정보시스템응용", 3, CURRICULUM_KEY),
    ("최신정보보안이론", 3, CURRICULUM_KEY),
    ("미래네트워크특강", 3, CURRICULUM_KEY),
    ("혼합현실", 3, CURRICULUM_KEY),
    ("산학협력캡스톤설계2", 3, CURRICULUM_KEY),
    # 수리와자연(MSC) 2024 표 중 과목번호가 확인된 13과목
    ("대학수학및연습1", 3, COURSE_GUIDE_KEY),
    ("대학수학및연습2", 3, COURSE_GUIDE_KEY),
    ("공학수학1", 3, COURSE_GUIDE_KEY),
    ("공학수학2", 3, COURSE_GUIDE_KEY),
    ("선형대수학", 3, COURSE_GUIDE_KEY),
    ("벡터해석학및연습", 3, COURSE_GUIDE_KEY),
    ("확률및통계", 3, COURSE_GUIDE_KEY),
    ("대학물리학1", 3, COURSE_GUIDE_KEY),
    ("대학물리학2", 3, COURSE_GUIDE_KEY),
    ("대학화학및실험2", 3, COURSE_GUIDE_KEY),
    ("대학물리및실험1", 3, COURSE_GUIDE_KEY),
    ("대학물리및실험2", 3, COURSE_GUIDE_KEY),
    # 2024 표 학점 칸 없음("공학계열 타학과 개설교과목 대체인정")
    ("대학화학", None, COURSE_GUIDE_KEY),
)

_SHEET = "시트 소프트웨어학부"
_ROUND = "원용 확인(확인 기록 {}회차)"


def _curriculum(row, raw, round_no, shown=None):
    label = f" '{shown}'" if shown else ""
    return f"{_SHEET} [2024학년도] {row}행 A~D열 '{raw}'{label}. {_ROUND.format(round_no)}."


def _timetable(rows):
    return (
        f"시트 강의시간표 {rows}행. {_ROUND.format(4)}. 2024 표에 번호 없음 → 2026-2 시간표 번호."
    )


# (과목명, 과목번호, 출처 키, note)
COURSE_NUMBERS = (
    ("공학설계입문", "2957", CURRICULUM_KEY, _curriculum(141, "I000-|1|2957|01", 1)),
    ("소프트웨어입문세미나", "8998", CURRICULUM_KEY, _curriculum(142, "I030-|1|8998|01", 3)),
    ("고급C프로그래밍및설계", "5714", CURRICULUM_KEY, _curriculum(143, "I030-|1|5714|", 1)),
    ("디지털논리", "0448", CURRICULUM_KEY, _curriculum(144, "I030-|2|-0448-|01", 3)),
    (
        "이산수학",
        "1183",
        CURRICULUM_KEY,
        _curriculum(145, "I030-|2|1183|01", 2, "이산수학(구, 이산구조)"),
    ),
    (
        "이산수학",
        "1186",
        CURRICULUM_KEY,
        f"{_SHEET} [2027학년도] 12행 1186 이산수학(구 이산구조). {_ROUND.format(2)}: "
        "1183은 2024학년도 당시 개설 번호, 1186은 현재 개설 번호이며 둘 다 이산수학.",
    ),
    ("고급프로그래밍", "3403", CURRICULUM_KEY, _curriculum(146, "I030-|2|-3403-|01", 3)),
    (
        "웹프로그래밍",
        "5409",
        CURRICULUM_KEY,
        _curriculum(147, "I030-|2|5409|01", 3, "웹프로그래밍(구,인터넷프로그래밍)"),
    ),
    (
        "리눅스활용실습",
        "8484",
        CURRICULUM_KEY,
        _curriculum(148, "I030-|2|8484|01", 3, "리눅스활용실습(구,소프트웨어실습1)"),
    ),
    ("자료구조", "1243", CURRICULUM_KEY, _curriculum(149, "I030-|2|-1243-|01", 3)),
    (
        "자료구조실습",
        "3405",
        CURRICULUM_KEY,
        _curriculum(150, "I030-|2|3405|01", 3, "자료구조실습(구,시스템소프트웨어실습)"),
    ),
    ("시스템소프트웨어", "3395", CURRICULUM_KEY, _curriculum(151, "I030-|2|-3395-|01", 3)),
    (
        "객체지향프로그래밍",
        "7777",
        CURRICULUM_KEY,
        _curriculum(152, "I030-|2|7777|01", 3, "객체지향프로그래밍(구,프로그래밍언어)"),
    ),
    ("오픈소스소프트웨어개발", "8487", CURRICULUM_KEY, _curriculum(153, "I030-|2|8487|01", 3)),
    ("알고리즘", "0969", CURRICULUM_KEY, _curriculum(154, "I030-|3|-0969-|01", 3)),
    (
        "응용소프트웨어실습",
        "8485",
        CURRICULUM_KEY,
        _curriculum(155, "I030-|3|8485|01", 3, "응용소프트웨어실습(구,소프트웨어실습3)"),
    ),
    ("운영체제", "1110", CURRICULUM_KEY, _curriculum(156, "I030-|3|-1110-|01", 3)),
    ("컴퓨터구조", "1647", CURRICULUM_KEY, _curriculum(157, "I030-|3|-1647-|01", 3)),
    ("데이터베이스", "3663", CURRICULUM_KEY, _curriculum(158, "I030-|3|-3663-|01", 3)),
    ("데이터통신", "4534", CURRICULUM_KEY, _curriculum(160, "I030-|3|4534|01", 3)),
    (
        "모바일프로그래밍",
        "6387",
        CURRICULUM_KEY,
        _curriculum(161, "I030-|3|6387|01", 3, "모바일프로그래밍(구,임베디드운영체제)"),
    ),
    ("가상세계", "4453", CURRICULUM_KEY, _curriculum(162, "I030-|3|4453|01", 3)),
    ("인공지능", "1196", CURRICULUM_KEY, _curriculum(163, "I030-|3|-1196-|01", 1)),
    ("컴퓨터네트워크", "1655", CURRICULUM_KEY, _curriculum(164, "I030-|3|-1655-|01", 3)),
    ("프로그래밍언어론", "1765", CURRICULUM_KEY, _curriculum(165, "I030-|3|-1765-|01", 3)),
    (
        "심화전공실습",
        "3682",
        CURRICULUM_KEY,
        _curriculum(166, "I030-|3|3682|01", 3, "심화전공실습(구,심화전공실습1)"),
    ),
    ("컴퓨터그래픽스", "3951", CURRICULUM_KEY, _curriculum(167, "I030-|3|3951|01", 3)),
    (
        "컴퓨터비전",
        "5474",
        CURRICULUM_KEY,
        _curriculum(169, "I030-|3|5474|01", 1, "컴퓨터비전(구,디지털영상처리)"),
    ),
    (
        "빅데이터처리및응용",
        "8999",
        CURRICULUM_KEY,
        _curriculum(170, "I030-|3|8999|01", 1, "빅데이터처리및응용(구,데이터베이스응용)"),
    ),
    ("소프트웨어공학", "0846", CURRICULUM_KEY, _curriculum(171, "I030-|4|-0846-|01", 3)),
    ("컴파일러", "1637", CURRICULUM_KEY, _curriculum(172, "I030-|4|-1637-|01", 3)),
    ("딥러닝실습", "3683", CURRICULUM_KEY, _curriculum(173, "I030-|4|3683|01", 1)),
    ("정보시스템응용", "3684", CURRICULUM_KEY, _curriculum(174, "I030-|4|3684|01", 3)),
    (
        "컴퓨터애니메이션실습",
        "3685",
        CURRICULUM_KEY,
        _curriculum(175, "I030-|4|3685|01", 3, "컴퓨터애니메이션실습(구,심화전공실습2)"),
    ),
    ("네트워크보안", "3830", CURRICULUM_KEY, _curriculum(176, "I030-|4|-3830-|01", 3)),
    ("무선네트워크", "4535", CURRICULUM_KEY, _curriculum(177, "I030-|4|4535|01", 3)),
    (
        "컴퓨터애니메이션",
        "4839",
        CURRICULUM_KEY,
        _curriculum(178, "I030-|4|4839|01", 3, "컴퓨터애니메이션(구,게임공학)"),
    ),
    (
        "산학협력캡스톤설계1",
        "8995",
        CURRICULUM_KEY,
        _curriculum(179, "I030-|4|8995|01", 1, "산학협력캡스톤설계1(구,캡스톤설계1)"),
    ),
    ("기계학습", "9151", CURRICULUM_KEY, _curriculum(180, "I030-|4|9151|01", 1)),
    (
        "미래네트워크특강",
        "3114",
        CURRICULUM_KEY,
        _curriculum(181, "I030-|4|3114|01", 3, "미래네트워크특강(구,차세대네트워크응용)"),
    ),
    (
        "혼합현실",
        "3113",
        CURRICULUM_KEY,
        _curriculum(182, "I030-|4|3113|01", 3, "혼합현실(구,가상현실)"),
    ),
    ("최신정보보안이론", "3874", CURRICULUM_KEY, _curriculum(183, "I030-|4|-3874-|01", 3)),
    (
        "산학협력캡스톤설계2",
        "8996",
        CURRICULUM_KEY,
        _curriculum(184, "I030-|4|8996|01", 1, "산학협력캡스톤설계2(구,캡스톤설계2)"),
    ),
    (
        "C프로그래밍",
        "0019",
        TRANSCRIPT_KEY,
        "원용 본인 이수내역(2024학년도 이수분)에서 과목번호 0019 확인(확인 기록 2회차, "
        "실제 이수내역). 2026-2 강의시간표 5~9행 0000-1-0019와 같음(확인 기록 4회차). "
        "학과코드는 이수내역과 시간표에서 다르므로 4자리만 저장.",
    ),
    (
        "스마트사회와인공지능",
        "5924",
        SAME_COURSE_KEY,
        "동일교과목 현황표 488·489행 학정번호(A열) 5924 스마트사회와인공지능. 원용 확인(확인 "
        "기록 2회차). 2026-2 강의시간표 235~243행 0000-1-5924와 같음(확인 기록 4회차).",
    ),
    (
        "스마트사회와인공지능",
        "4432",
        SAME_COURSE_KEY,
        "동일교과목 현황표 488행 '5924 스마트사회와인공지능 ← 4432 인공지능과컴퓨팅사고'의 "
        "동일교과목번호. 원용 확인(확인 기록 2회차). 과목명 동일성 근거: 소프트웨어학부 "
        "졸업요건(2026ver).pdf 4쪽 붙임1 '(구. 인공지능과컴퓨팅사고, 컴퓨팅사고, 컴퓨터개론)'.",
    ),
    (
        "스마트사회와인공지능",
        "8297",
        SAME_COURSE_KEY,
        "동일교과목 현황표 489행 '5924 스마트사회와인공지능 ← 8297 컴퓨팅사고'의 동일교과목번호. "
        "원용 확인(확인 기록 2회차). 인정은 원용 결정(2026-11-27): 졸업요건(2026ver).pdf 4쪽 "
        "붙임1이 '구. 컴퓨팅사고'를 명시함. 같은 표 610행 '7408 C프로그래밍응용 ← 8297'은 "
        "재수강 관계라 이 인정과 무관.",
    ),
    ("대학수학및연습1", "4625", TIMETABLE_KEY, _timetable("140~142")),
    ("대학수학및연습2", "4626", TIMETABLE_KEY, _timetable("143~160")),
    ("공학수학1", "4969", TIMETABLE_KEY, _timetable("384")),
    ("공학수학2", "4970", TIMETABLE_KEY, _timetable("385~393")),
    ("선형대수학", "0819", TIMETABLE_KEY, _timetable("467~469")),
    ("벡터해석학및연습", "4627", TIMETABLE_KEY, _timetable("161~165")),
    ("확률및통계", "1942", TIMETABLE_KEY, _timetable("472")),
    (
        "대학물리학1",
        "9753",
        OWNER_RECORD_KEY,
        "원용 제공 학정번호 0000-1-9753-07(확인 기록 4회차). 2026-2 시간표에는 이 번호가 없음.",
    ),
    ("대학물리학2", "9884", TIMETABLE_KEY, _timetable("329~335")),
    ("대학화학및실험2", "3417", TIMETABLE_KEY, _timetable("91~93")),
    ("대학물리및실험1", "3414", TIMETABLE_KEY, _timetable("83")),
    ("대학물리및실험2", "3416", TIMETABLE_KEY, _timetable("84~90")),
    ("대학화학", "7466", TIMETABLE_KEY, _timetable("308")),
)


def _ensure_course_with_credits(session, name, credits, source, legacy_source):
    """과목을 찾거나 만들고 확인된 학점을 정해진 이전 상태에서만 채운다.

    기존 학점이 같으면 그대로 둔다(출처도 바꾸지 않는다). 학점이 NULL이고 출처가 이 학점의
    출처이거나 학부 졸업요건 안내(학점 미확인으로 시드된 과목)이면 학점과 출처를 채운다.
    그 밖의 값이면 중단한다.
    """
    course = ensure_course(session, name=name, department=DEPARTMENT, source_id=source.source_id)
    if course.credits == credits:
        return course
    if course.credits is None and course.source_id in (source.source_id, legacy_source.source_id):
        course.credits = credits
        course.source_id = source.source_id
        session.flush()
        return course
    raise ValueError(f"Existing Course conflicts: {name}/credits")


def ensure_number_sources(session):
    return {
        key: ensure_record(
            session,
            SourceDocument,
            {"url": values["url"], "retrieved_on": values["retrieved_on"]},
            {"title": values["title"], "note": values["note"]},
        )
        for key, values in SOURCES.items()
    }


def seed_verified_course_numbers(session):
    seed_verified_ai_group(session)
    seed_verified_engineering_rules(session)
    legacy_source = session.execute(
        select(SourceDocument).filter_by(url=SOURCE_URL, retrieved_on=REVIEW_DATE)
    ).scalar_one()
    sources = ensure_number_sources(session)
    # 학점 확인과 갱신을 동시 시드와 직렬화한다(ensure_course와 같은 잠금).
    session.execute(text("LOCK TABLE courses IN SHARE ROW EXCLUSIVE MODE"))
    courses = {
        name: _ensure_course_with_credits(
            session, name, credits, sources[source_key], legacy_source
        )
        for name, credits, source_key in COURSE_CREDITS
    }
    rows = []
    for name, number, source_key, note in COURSE_NUMBERS:
        rows.append(
            ensure_record(
                session,
                CourseNumber,
                {"course_number": number},
                {
                    "course_id": courses[name].course_id,
                    "source_id": sources[source_key].source_id,
                    "review_status": "verified",
                    "reviewer": REVIEWER,
                    "reviewed_on": REVIEWED_ON,
                    "note": note,
                },
            )
        )
    session.flush()
    return rows


def main():
    with SessionLocal.begin() as session:
        rows = seed_verified_course_numbers(session)
        print(
            f"Saved/reused {len(COURSE_CREDITS)} courses and {len(rows)} verified course numbers."
        )
    with SessionLocal() as session:
        result = session.execute(
            select(Course.name, Course.credits, CourseNumber.course_number)
            .join(CourseNumber, CourseNumber.course_id == Course.course_id)
            .where(CourseNumber.course_number.in_([row[1] for row in COURSE_NUMBERS]))
            .order_by(Course.name, CourseNumber.course_number)
        )
        for row in result:
            print(tuple(row))
    print("Department codes do not limit recognition. Unconfirmed credits remain NULL.")


if __name__ == "__main__":
    main()

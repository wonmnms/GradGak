"""데모·수동 테스트용 가상 KLAS 성적조회 mhtml(samples/)을 처음부터 만든다.

이름·학번·성적은 모두 가상이다(홍길동 등, 학번 2024000001~). 실제 개인 자료를 고쳐 만든 것이
아니며, 표 구조(학기 표 제목, 9개 열 머리글, 학정번호 표와 축약 표가 반복되는 배치, Chrome의
quoted-printable 단일 파일 형식)만 실제 페이지와 같게 맞췄다.

과목명·과목번호(4자리)·학점은 2024 시드(app.seed_official_course_numbers)에서 읽는다.
학정번호의 학과코드·학년 자리는 시드 근거 메모의 원문 표기에서 가져오고, 없으면 `0000-1`을 쓴다.
교양선택(교선) 행은 시드에 없는 일반 교양 과목이며 과목번호는 시드에 없는 번호만 쓴다.

실행(backend 디렉터리): python -m scripts.make_sample_mhtml [출력 디렉터리]
출력은 결정적이라 다시 실행해도 같은 파일이 나온다(tests/test_sample_transcripts.py가 확인).
"""

import quopri
import re
import sys
from dataclasses import dataclass
from html import escape
from pathlib import Path

from app.seed_official_course_numbers import COURSE_CREDITS, COURSE_NUMBERS

SAMPLES_DIR = Path(__file__).resolve().parents[2] / "samples"
DEPARTMENT_NAMES = {"I030": "소프트웨어학부", "I000": "인공지능융합대학공통", "0000": "전체공통"}
_NOTE_CODE = re.compile(r"(I[0-9]{3}|0000)-\|?([0-9])")
TERM_ORDER = {"1": 0, "summer": 1, "2": 2, "winter": 3}
GRADES = ("A+", "A0", "B+", "A0", "B0", "A+", "C+", "B+", "A0", "B0", "C0", "A+")

# 시드에 없는 일반 교양선택 과목(가상 과목번호). 4학점 과목 하나를 둔다.
LIBERAL_ARTS = (
    ("철학의이해", 3),
    ("현대사회와윤리", 3),
    ("경제학의이해", 3),
    ("심리학개론", 3),
    ("세계사의흐름", 3),
    ("과학기술과사회", 3),
    ("음악의이해", 3),
    ("미술감상과비평", 3),
    ("법과생활", 3),
    ("환경과인간", 3),
    ("창업의이해", 3),
    ("리더십과소통", 3),
    ("문학과영화", 3),
    ("한국사의이해", 3),
    ("통계로보는세상", 3),
    ("미디어와사회", 3),
    ("데이터리터러시", 3),
    ("창의적사고와표현", 4),  # 18번째 교선(인덱스 17)만 4학점
    ("글로벌문화탐방", 3),
    ("건강과운동과학", 3),
)


@dataclass(frozen=True)
class Row:
    code: str
    name: str
    department: str
    category: str
    credits: int
    grade: str = ""
    retake: bool = False
    deletion: str = ""


@dataclass(frozen=True)
class Persona:
    filename: str
    name: str
    student_id: str
    program: str
    semesters: dict  # (year, term) -> list[Row]


def _seed_catalog() -> dict[str, tuple[str, str, str, int]]:
    """과목명 -> (학과코드, 학년, 과목번호, 학점). 번호가 여럿이면 시드 첫 행(2024 당시 번호)."""
    credits = {name: value for name, value, _ in COURSE_CREDITS if value is not None}
    catalog = {}
    for name, number, _, note in COURSE_NUMBERS:
        if name in catalog or name not in credits:
            continue
        found = _NOTE_CODE.search(note)
        department, level = (found[1], found[2]) if found else ("0000", "1")
        catalog[name] = (department, level, number, credits[name])
    return catalog


CATALOG = _seed_catalog()
SEEDED_NUMBERS = {number for _, number, _, _ in COURSE_NUMBERS}


class _Builder:
    """학기별 행을 쌓는다. 성적은 정해진 순서로 돌려 쓴다(결정적)."""

    def __init__(self) -> None:
        self.semesters: dict[tuple[int, str], list[Row]] = {}
        self._grade = 0
        self._liberal = 0

    def _next_grade(self) -> str:
        grade = GRADES[self._grade % len(GRADES)]
        self._grade += 1
        return grade

    def course(self, semester, name, category, grade=None, retake=False, deletion="", section=1):
        department, level, number, credits = CATALOG[name]
        grade = self._next_grade() if grade is None else grade
        self.semesters.setdefault(semester, []).append(
            Row(
                code=f"{department}-{level}-{number}-{section:02d}",
                name=name,
                department=DEPARTMENT_NAMES[department],
                category=category,
                credits=credits,
                grade=grade,
                retake=retake,
                deletion=deletion,
            )
        )
        return self

    def liberal(self, semester, count=1, graded=True):
        for _ in range(count):
            name, credits = LIBERAL_ARTS[self._liberal]
            number = f"{9000 + self._liberal * 7:04d}"
            assert number not in SEEDED_NUMBERS, number
            self._liberal += 1
            self.semesters.setdefault(semester, []).append(
                Row(
                    code=f"0000-1-{number}-01",
                    name=name,
                    department="전체공통",
                    category="교선",
                    credits=credits,
                    grade=self._next_grade() if graded else "",
                )
            )
        return self

    def welcome(self, semester):
        """광운인되기: 1학점 교필(시드에 없음, 가상 과목번호)."""
        assert "8990" not in SEEDED_NUMBERS
        self.semesters.setdefault(semester, []).append(
            Row("0000-1-8990-01", "광운인되기", "전체공통", "교필", 1, "P")
        )
        return self


def _first_two_years(b: _Builder, *, with_retake: bool = False) -> _Builder:
    """1·2학년 공통 이수: 교필(광운인되기·C프로그래밍·스마트사회와인공지능), MSC 12, 전필 3과목."""
    (
        b.welcome((2024, "1"))
        .course((2024, "1"), "C프로그래밍", "교필")
        .course((2024, "1"), "대학수학및연습1", "교선")
        .course((2024, "1"), "대학물리학1", "교선")
        .course((2024, "1"), "공학설계입문", "전필")
        .liberal((2024, "1"), 2)
    )
    (
        b.course((2024, "2"), "스마트사회와인공지능", "교필")
        .course((2024, "2"), "대학수학및연습2", "교선")
        .course((2024, "2"), "대학물리학2", "교선")
        .course((2024, "2"), "고급C프로그래밍및설계", "전필")
        .liberal((2024, "2"), 2)
    )
    b.course((2025, "1"), "이산수학", "전필")
    if with_retake:
        b.course((2025, "1"), "자료구조", "전선", grade="C+(삭제)")
    else:
        b.course((2025, "1"), "자료구조", "전선")
    b.course((2025, "1"), "디지털논리", "전선").liberal((2025, "1"), 3)
    return b


def _graduating(*, design_short=False, total_short=False, major_short=False) -> dict:
    """졸업 학년 학생: 전공 60(필수 7 + 설계 0 과목 13) · 교필 7 · MSC 12 · 교선 55 = 134."""
    b = _first_two_years(_Builder())
    (
        b.course((2025, "2"), "고급프로그래밍", "전선")
        .course((2025, "2"), "객체지향프로그래밍", "전선")
        .course((2025, "2"), "웹프로그래밍", "전선")
        .liberal((2025, "2"), 3)
    )
    # 설계 부족 페르소나는 알고리즘(설계 1)·심화전공실습(설계 2) 대신 설계 0 과목을 듣는다.
    b.course((2026, "1"), "컴퓨터애니메이션" if design_short else "알고리즘", "전선")
    b.course((2026, "1"), "시스템소프트웨어", "전선").course((2026, "1"), "데이터베이스", "전선")
    b.liberal((2026, "1"), 2)
    b.course((2026, "2"), "컴퓨터네트워크" if design_short else "심화전공실습", "전선")
    (
        b.course((2026, "2"), "오픈소스소프트웨어개발", "전선")
        .course((2026, "2"), "컴퓨터구조", "전선")
        .course((2026, "2"), "데이터통신", "전선")
        .liberal((2026, "2"), 2)
    )
    (
        b.course((2027, "1"), "산학협력캡스톤설계1", "전선")
        .course((2027, "1"), "가상세계", "전선")
        .course((2027, "1"), "모바일프로그래밍", "전선")
        .liberal((2027, "1"), 1)
    )
    b.course((2027, "2"), "프로그래밍언어론", "전선")
    if not major_short:
        b.course((2027, "2"), "컴퓨터그래픽스", "전선")
    # 여기까지 교선 15과목(45학점). 16·17번째는 3학점, 18번째는 4학점이다.
    b.liberal((2027, "1"), 1).liberal((2027, "2"), 1)
    if not total_short:  # 총학점 부족 페르소나는 4학점 교선을 빼서 130학점이 된다.
        b.liberal((2027, "2"), 1)
    if major_short:  # 전공 3학점을 뺀 만큼 교선 3학점을 더해 총학점은 134로 유지한다.
        b.liberal((2027, "2"), 1)
    return b.semesters


def _in_progress_ai() -> dict:
    """3학년 2학기 재학 중인 인공지능전공 학생. 2026-2 행은 성적이 비어 있다(수강 중).

    재수강 예시: 자료구조 원 성적은 이미 C+(삭제), 2026-1 재수강. 데이터베이스는 원 성적에
    삭제예정이 붙고 2026-2에 재수강 중이다. 인공지능전공 세부전공필수는 5과목 중 2과목
    (인공지능·빅데이터처리및응용) 이수, 컴퓨터비전은 수강 중이다.
    """
    b = _first_two_years(_Builder(), with_retake=True)
    (
        b.course((2025, "2"), "객체지향프로그래밍", "전선")
        .course((2025, "2"), "웹프로그래밍", "전선")
        .course((2025, "2"), "인공지능", "전선")
        .liberal((2025, "2"), 2)
    )
    b.liberal((2025, "winter"), 1)
    (
        b.course((2026, "1"), "자료구조", "전선", grade="B+", retake=True, section=2)
        .course((2026, "1"), "알고리즘", "전선")
        .course((2026, "1"), "빅데이터처리및응용", "전선")
        .course((2026, "1"), "데이터베이스", "전선", grade="D0", deletion="삭제예정")
        .liberal((2026, "1"), 2)
    )
    current = (2026, "2")
    (
        b.course(current, "데이터베이스", "전선", grade="", retake=True, section=2)
        .course(current, "컴퓨터비전", "전선", grade="")
        .course(current, "운영체제", "전선", grade="")
        .course(current, "컴퓨터네트워크", "전선", grade="")
        .liberal(current, 1, graded=False)
    )
    return b.semesters


def _through_year2(*, with_retake: bool = False, seminar: bool = False) -> _Builder:
    """2학년 2학기(2025-2)까지의 이수. 1·2학년 공통 이수에 2학년 2학기 전선 4과목과 교선 2를 더한다.

    seminar가 True면 2024-2에 1학점 소프트웨어입문세미나를 P로 이수한다.
    """
    b = _first_two_years(_Builder(), with_retake=with_retake)
    if seminar:
        b.course((2024, "2"), "소프트웨어입문세미나", "전선", grade="P")
    (
        b.course((2025, "2"), "고급프로그래밍", "전선")
        .course((2025, "2"), "객체지향프로그래밍", "전선")
        .course((2025, "2"), "웹프로그래밍", "전선")
        .course((2025, "2"), "리눅스활용실습", "전선")
        .liberal((2025, "2"), 2)
    )
    return b


def _year2_done() -> dict:
    """2학년 2학기까지 마친 소프트웨어전공 학생(4학기, 약 72학점). 대부분 영역이 미충족이다."""
    return _through_year2().semesters


def _year3_done() -> dict:
    """3학년 2학기까지 마친 소프트웨어전공 학생(6학기, 105학점). 설계 일부, 총학점 미달."""
    b = _through_year2()
    (
        b.course((2026, "1"), "알고리즘", "전선")
        .course((2026, "1"), "시스템소프트웨어", "전선")
        .course((2026, "1"), "데이터베이스", "전선")
        .liberal((2026, "1"), 2)
    )
    (
        b.course((2026, "2"), "운영체제", "전선")
        .course((2026, "2"), "컴퓨터구조", "전선")
        .course((2026, "2"), "컴퓨터네트워크", "전선")
        .course((2026, "2"), "오픈소스소프트웨어개발", "전선")
        .liberal((2026, "2"), 2)
    )
    return b.semesters


def _year4_sem1_ai() -> dict:
    """4학년 1학기까지 마치고 8학기(2027-2)를 수강 중인 인공지능전공 학생.

    7학기까지는 총학점(121)과 설계(11)가 모자라 미충족이고, 2027-2 수강 예정 과목(성적 빈 칸)을
    넣으면 총학점·설계·일반 전공이 모두 충족된다. 세부전공필수(5과목 중 3)는 7학기까지 4과목을
    이수해 이미 충족하고, 캡스톤설계1도 2027-1에 이수했다.
    """
    b = _Builder()
    _first_two_years(b)
    (
        b.course((2025, "2"), "고급프로그래밍", "전선")
        .course((2025, "2"), "객체지향프로그래밍", "전선")
        .course((2025, "2"), "웹프로그래밍", "전선")
        .course((2025, "2"), "인공지능", "전선")
        .liberal((2025, "2"), 2)
    )
    (
        b.course((2026, "1"), "알고리즘", "전선")
        .course((2026, "1"), "빅데이터처리및응용", "전선")
        .course((2026, "1"), "시스템소프트웨어", "전선")
        .course((2026, "1"), "데이터베이스", "전선")
        .liberal((2026, "1"), 1)
    )
    (
        b.course((2026, "2"), "컴퓨터비전", "전선")
        .course((2026, "2"), "운영체제", "전선")
        .course((2026, "2"), "컴퓨터네트워크", "전선")
        .course((2026, "2"), "컴퓨터구조", "전선")
        .liberal((2026, "2"), 1)
    )
    (
        b.course((2027, "1"), "기계학습", "전선")
        .course((2027, "1"), "오픈소스소프트웨어개발", "전선")
        .course((2027, "1"), "산학협력캡스톤설계1", "전선")
        .course((2027, "1"), "데이터통신", "전선")
        .liberal((2027, "1"), 2)
    )
    current = (2027, "2")
    (
        b.course(current, "컴파일러", "전선", grade="")
        .course(current, "딥러닝실습", "전선", grade="")
        .course(current, "소프트웨어공학", "전선", grade="")
        .course(current, "컴퓨터그래픽스", "전선", grade="")
        .liberal(current, 2, graded=False)
    )
    return b.semesters


def _year3_retake_f() -> dict:
    """3학년 2학기까지 마친 소프트웨어전공 학생. 재수강·F·P 표기가 모두 나온다.

    자료구조는 원 성적이 C+(삭제)이고 2026-1에 재수강(B+)했다. 알고리즘은 2026-1에 F를 받고
    다시 듣지 않았다. 소프트웨어입문세미나(1학점)는 P다.
    """
    b = _through_year2(with_retake=True, seminar=True)
    (
        b.course((2026, "1"), "자료구조", "전선", grade="B+", retake=True, section=2)
        .course((2026, "1"), "알고리즘", "전선", grade="F")
        .course((2026, "1"), "시스템소프트웨어", "전선")
        .course((2026, "1"), "데이터베이스", "전선")
        .liberal((2026, "1"), 1)
    )
    (
        b.course((2026, "2"), "운영체제", "전선")
        .course((2026, "2"), "컴퓨터구조", "전선")
        .course((2026, "2"), "컴퓨터네트워크", "전선")
        .course((2026, "2"), "오픈소스소프트웨어개발", "전선")
        .liberal((2026, "2"), 2)
    )
    return b.semesters


PERSONAS = (
    Persona("sample_met_engineering_software.mhtml", "홍길동", "2024000001", "공학", _graduating()),
    Persona(
        "sample_design_short.mhtml",
        "김가상",
        "2024000002",
        "공학",
        _graduating(design_short=True, total_short=True),
    ),
    Persona(
        "sample_general_major_short.mhtml",
        "이가상",
        "2024000003",
        "공학",
        _graduating(major_short=True),
    ),
    Persona("sample_in_progress_ai.mhtml", "박가상", "2024000004", "공학", _in_progress_ai()),
    Persona("sample_year2_done_software.mhtml", "최가상", "2024000005", "공학", _year2_done()),
    Persona("sample_year3_done_software.mhtml", "정가상", "2024000006", "공학", _year3_done()),
    Persona("sample_year4_sem1_ai.mhtml", "한가상", "2024000007", "공학", _year4_sem1_ai()),
    Persona("sample_year3_retake_f.mhtml", "오가상", "2024000008", "공학", _year3_retake_f()),
)

# ---------------------------------------------------------------- HTML / MHTML

_FULL_HEADER = (
    "학정번호",
    "과목명",
    "개설학과",
    "이수구분",
    "학점",
    "성적",
    "인증구분",
    "재수강여부",
    "재수강이후 <br>삭제여부",
)
_SHORT_HEADER = ("과목명", "이수구분", "학점", "성적", "재수강여부")


def _title(semester: tuple[int, str]) -> str:
    year, term = semester
    if term in ("summer", "winter"):
        return f"{year}학년도 계절학기({'하계' if term == 'summer' else '동계'})<!---->"
    return f"{year}학년도 {term}<span>학기</span>"


def _retake_cell(row: Row) -> str:
    return f'<font color="red">{"재수강" if row.retake else ""}</font>'


def _semester_table(semester, rows: list[Row], *, full: bool) -> str:
    header = _FULL_HEADER if full else _SHORT_HEADER
    heads = " ".join(f"<th>{h}</th>" for h in header)
    body = []
    for row in rows:
        if full:
            cells = [
                row.code,
                row.name,
                row.department,
                row.category,
                str(row.credits),
                row.grade,
                " ",
            ]
            tds = " ".join(f"<td>{escape(c)}</td>" for c in cells)
            tds += f" <td>{_retake_cell(row)}</td> <!----> <td>{escape(row.deletion)}</td>"
        else:
            cells = [row.name, row.category, str(row.credits), row.grade]
            tds = " ".join(f"<td>{escape(c)}</td>" for c in cells)
            tds += f" <td>{_retake_cell(row)}</td>"
        body.append(f"<tr>{tds}</tr>")
    return (
        f'<table class="AType"><thead><tr><th colspan="{len(header)}">{_title(semester)}</th></tr> '
        f"<tr>{heads}</tr></thead> <tbody>{' '.join(body)} <!----></tbody></table>"
    )


def render_html(persona: Persona) -> str:
    order = sorted(persona.semesters, key=lambda s: (s[0], TERM_ORDER[s[1]]), reverse=True)
    registry = (
        '<table class="tablegw"><thead><tr><th>구분</th> <th>학과/학부</th> <th>학번</th> '
        "<th>이름</th> <th>학적상황</th> <th>지도교수</th></tr></thead> <tbody><tr>"
        f"<td>학부</td> <td>소프트웨어학부</td> <td>{persona.student_id}</td> "
        f"<td>{persona.name}</td> <td>재학</td> <td>가상교수</td></tr></tbody></table>"
    )
    program = (
        '<table class="tablegw"><tbody><tr><th>프로그램(학위과정)</th> '
        f"<td>{persona.program}</td></tr></tbody></table>"
    )
    full = "".join(_semester_table(s, persona.semesters[s], full=True) for s in order)
    short = "".join(_semester_table(s, persona.semesters[s], full=False) for s in order)
    notice = (
        "<p>이 파일은 GradGak 데모·테스트용 가상 성적조회 페이지입니다. "
        "실제 학생·성적이 아닙니다.</p>"
    )
    return (
        '<!DOCTYPE html><html lang="ko"><head><meta http-equiv="Content-Type" '
        'content="text/html; charset=UTF-8"><title>성적조회 (가상 샘플)</title>'
        f'<link rel="stylesheet" type="text/css" href="cid:css-sample@mhtml.blink" /></head>'
        f"<body>\n{notice}\n{registry}\n{program}\n<br>\n{full}\n<br>\n{short}\n</body></html>\n"
    )


BOUNDARY = "----MultipartBoundary--GradGakSample0000000000000000000000----"
LOCATION = "https://example.invalid/gradgak-sample/grade-inquiry"


def render_mhtml(persona: Persona) -> bytes:
    """Chrome 단일 파일과 같은 배치: text/html 파트에 charset 없음(meta에만), QP 본문, CRLF."""
    html = quopri.encodestring(render_html(persona).encode("utf-8")).decode("ascii")
    css = "body { font-family: sans-serif; }\n"
    lines = [
        "From: <Saved by Blink>",
        f"Snapshot-Content-Location: {LOCATION}",
        "Subject: =?utf-8?Q?GradGak_sample?=",
        "Date: Mon, 1 Dec 2026 09:00:00 +0900",
        "MIME-Version: 1.0",
        "Content-Type: multipart/related;",
        '\ttype="text/html";',
        f'\tboundary="{BOUNDARY}"',
        "",
        "",
        f"--{BOUNDARY}",
        "Content-Type: text/html",
        "Content-ID: <frame-GRADGAKSAMPLE@mhtml.blink>",
        "Content-Transfer-Encoding: quoted-printable",
        f"Content-Location: {LOCATION}",
        "",
        html,
        f"--{BOUNDARY}",
        "Content-Type: text/css",
        "Content-Transfer-Encoding: quoted-printable",
        "Content-Location: cid:css-sample@mhtml.blink",
        "",
        css,
        f"--{BOUNDARY}--",
        "",
    ]
    return "\r\n".join(line.replace("\r\n", "\n").replace("\n", "\r\n") for line in lines).encode(
        "ascii"
    )


def main(argv: list[str]) -> None:
    out = Path(argv[1]) if len(argv) > 1 else SAMPLES_DIR
    out.mkdir(parents=True, exist_ok=True)
    for persona in PERSONAS:
        (out / persona.filename).write_bytes(render_mhtml(persona))
        print(f"wrote {out / persona.filename}")


if __name__ == "__main__":
    main(sys.argv)

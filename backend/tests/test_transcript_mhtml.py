"""MHTML upload tests with a synthetic page: same column layout, invented values."""

import quopri

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.transcript_parser import TranscriptParseError, parse_transcript

client = TestClient(app)

FULL = ["학정번호", "과목명", "개설학과", "이수구분", "학점", "성적", "인증구분", "재수강여부"]
FULL += ["재수강이후 삭제여부"]
SHORT = ["과목명", "이수구분", "학점", "성적", "재수강여부"]

# (학정번호, 과목명, 개설학과, 이수구분, 학점, 성적, 인증구분, 재수강, 삭제여부)
SEM1 = [
    ("A000-1-0001-01", "가상프로그래밍", "가상학과", "전선", "3", "A+", "", "", ""),
    ("0000-1-0002-01", "가상글쓰기", "가상교양", "교선", "2", "C+(삭제)", "", "", ""),
    ("A000-1-0003-01", "가상자료구조", "가상학과", "전필", "3", "D0", "", "", "삭제예정"),
]
SEM2 = [
    ("A000-2-0003-01", "가상자료구조", "가상학과", "전필", "3", "", "", "재수강", ""),
    ("I000-2-0004-01", "가상진행과목", "가상학과", "전선", "3", "", "", "", ""),
]


def _table(title, header, rows, keep):
    def cells(values, tag="td"):
        return "<tr>" + "".join(f"<{tag}>{value}</{tag}>" for value in values) + "</tr>"

    body = "".join(cells([row[i] for i in keep]) for row in rows)
    return (
        f'<table class="tablegw"><tr><th colspan="{len(keep)}">{title}</th></tr>'
        f"<tr>{''.join(f'<th>{h}</th>' for h in header)}</tr>{body}</table>"
    )


def make_html(*, student_id="2024123456", short_copy=True, full_copy=True, semesters=None):
    semesters = semesters or {"2024학년도 1학기": SEM1, "2024학년도 계절학기(동계)": SEM2}
    registry = (
        "<table><thead><tr><th>구분</th><th>학번</th><th>이름</th></tr></thead>"
        f"<tbody><tr><td>학부</td><td>{student_id}</td><td>가상학생</td></tr></tbody></table>"
        if student_id
        else ""
    )
    full = [_table(t, FULL, rows, range(9)) for t, rows in semesters.items() if full_copy]
    short = [_table(t, SHORT, rows, (1, 3, 4, 5, 7)) for t, rows in semesters.items()]
    head = '<meta http-equiv="Content-Type" content="text/html; charset=UTF-8">'
    tables = registry + "".join(full) + ("".join(short) if short_copy else "")
    return f"<html><head>{head}</head><body>{tables}</body></html>"


def make_mhtml(html: str, *, encoding: str = "utf-8", crlf: bool = True) -> bytes:
    """Chrome-style single file: no charset on the text/html part, QP body."""
    body = quopri.encodestring(html.encode(encoding))
    text = (
        b"From: <Saved by Blink>\nSnapshot-Content-Location: https://example.invalid/\n"
        b"Subject: synthetic\nDate: Mon, 1 Jan 2024 00:00:00 -0000\nMIME-Version: 1.0\n"
        b'Content-Type: multipart/related; type="text/html"; '
        b'boundary="----MultipartBoundary--x--"\n\n'
        b"------MultipartBoundary--x--\nContent-Type: text/html\n"
        b"Content-ID: <frame@mhtml.blink>\nContent-Transfer-Encoding: quoted-printable\n"
        b"Content-Location: https://example.invalid/\n\n"
    ) + body
    text += b"\n\n------MultipartBoundary--x----\n"
    return text.replace(b"\n", b"\r\n") if crlf else text


def test_mhtml_parses_with_codes_and_dedupes_repeated_tables():
    result = parse_transcript(make_mhtml(make_html()))
    assert result.admission_year == 2024
    assert len(result.courses) == 5  # the shorter repeated set is not collected twice
    first = result.courses[0].model_dump()
    assert first == {
        "year": 2024,
        "term": "1",
        "course_code": "A000-1-0001-01",
        "name": "가상프로그래밍",
        "category": "전선",
        "credits": 3.0,
        "grade": "A+",
        "is_retake": False,
    }
    assert result.courses[1].grade == "C+(삭제)"
    assert result.courses[2].grade == "D0"  # 삭제예정 keeps the grade as read
    assert result.courses[3].is_retake is True and result.courses[3].grade is None
    assert result.courses[3].term == "winter"
    assert result.courses[4].grade is None and result.courses[4].is_retake is False
    assert all(c.course_code for c in result.courses)


def test_deletion_pending_row_warns_without_changing_grade():
    result = parse_transcript(make_mhtml(make_html()))
    assert [w.row for w in result.parse_warnings] == [5]  # 3 data rows + title + header
    assert "삭제 예정" in result.parse_warnings[0].message
    assert "가상자료구조" not in result.parse_warnings[0].message
    # The in-progress retake has no grade yet, so the original stays countable.
    assert result.courses[2].grade == "D0"


def test_deletion_pending_original_is_marked_deleted_once_retake_is_graded():
    graded = [("A000-2-0003-02", "가상자료구조", "가상학과", "전필", "3", "B+", "", "재수강", "")]
    result = parse_transcript(
        make_mhtml(make_html(semesters={"2024학년도 1학기": SEM1, "2024학년도 2학기": graded}))
    )
    original = next(c for c in result.courses if c.grade and c.grade.startswith("D0"))
    assert original.grade == "D0(삭제)" and original.is_retake is False
    retake = next(c for c in result.courses if c.is_retake)
    assert retake.grade == "B+"
    assert [w.row for w in result.parse_warnings] == [5]
    assert "'(삭제)'를 붙였습니다" in result.parse_warnings[0].message


def test_unknown_deletion_mark_warns_and_keeps_row():
    rows = [("A000-1-0001-01", "가상과목", "학과", "전선", "3", "A0", "", "", "보류")]
    result = parse_transcript(make_mhtml(make_html(semesters={"2024학년도 1학기": rows})))
    assert result.courses[0].grade == "A0"
    assert [w.row for w in result.parse_warnings] == [3]
    assert "보류" not in result.parse_warnings[0].message


def test_omitted_closing_cell_tags_and_scripts_are_handled():
    html = (
        make_html()
        .replace("</td>", "")
        .replace(
            "<body>", "<body><table><tr><td><script>var x = '<td>';</script></td></tr></table>"
        )
    )
    result = parse_transcript(make_mhtml(html))
    assert len(result.courses) == 5
    assert result.courses[0].name == "가상프로그래밍"


def test_tables_in_a_second_html_part_are_read():
    """Chrome saves frames as further text/html parts; the course tables may live there."""
    first = make_mhtml("<html><body><p>frame shell</p></body></html>", crlf=False)
    second = quopri.encodestring(make_html().encode())
    data = first.replace(
        b"------MultipartBoundary--x----\n",
        b"------MultipartBoundary--x--\nContent-Type: text/html\n"
        b"Content-Transfer-Encoding: quoted-printable\n\n"
        + second
        + b"\n\n------MultipartBoundary--x----\n",
    )
    result = parse_transcript(data)
    assert len(result.courses) == 5 and result.admission_year == 2024


def test_mhtml_without_html_part_is_table_not_found():
    data = (
        b'MIME-Version: 1.0\r\nContent-Type: multipart/related; boundary="b"\r\n\r\n'
        b"--b\r\nContent-Type: text/css\r\n\r\nbody{}\r\n--b--\r\n"
    )
    with pytest.raises(TranscriptParseError) as error:
        parse_transcript(data)
    assert error.value.code == "TABLE_NOT_FOUND"


def test_deeply_nested_multipart_is_table_not_found():
    depth = 3000
    head = b'MIME-Version: 1.0\r\nContent-Type: multipart/related; boundary="b0"\r\n\r\n'
    body = b"".join(
        f'--b{i}\r\nContent-Type: multipart/related; boundary="b{i + 1}"\r\n\r\n'.encode()
        for i in range(depth)
    )
    with pytest.raises(TranscriptParseError) as error:
        parse_transcript(head + body)
    assert error.value.code == "TABLE_NOT_FOUND"


def test_course_table_without_semester_heading_warns():
    orphan = _table("", FULL, [SEM1[0]], range(9)).replace('<tr><th colspan="9"></th></tr>', "")
    result = parse_transcript(make_mhtml(make_html().replace("</body>", orphan + "</body>")))
    assert len(result.courses) == 5
    assert any("인식하지 못한 학기 표" in w.message for w in result.parse_warnings)


def _retake_chain(second_retake_grade):
    full = {
        "2024학년도 1학기": [
            ("A000-1-0003-01", "가상자료구조", "가상학과", "전필", "3", "D0(삭제)", "", "", "")
        ],
        "2025학년도 1학기": [
            (
                "A000-2-0003-01",
                "가상자료구조",
                "가상학과",
                "전필",
                "3",
                "C0",
                "",
                "재수강",
                "삭제예정",
            )
        ],
        "2026학년도 1학기": [
            ("A000-2-0003-02", "가상자료구조", "가상학과", "전필", "3", second_retake_grade, "")
            + ("재수강", "")
        ],
    }
    result = parse_transcript(make_mhtml(make_html(semesters=full)))
    return {(c.year, c.term): c.grade for c in result.courses}


def test_pending_retake_is_not_superseded_by_itself():
    """A 삭제예정 retake keeps its grade while the later retake is still in progress."""
    grades = _retake_chain("")
    assert grades == {(2024, "1"): "D0(삭제)", (2025, "1"): "C0", (2026, "1"): None}


def test_pending_retake_is_superseded_by_later_graded_retake():
    assert _retake_chain("B0")[(2025, "1")] == "C0(삭제)"


def test_short_layout_alone_is_accepted_without_course_codes():
    result = parse_transcript(make_mhtml(make_html(full_copy=False)))
    assert len(result.courses) == 5
    assert all(course.course_code is None for course in result.courses)


def test_mismatched_duplicate_counts_warn():
    html = make_html()
    # drop one row from the short copy only
    first_short = html.rindex("<tr><td>가상프로그래밍</td>")
    end = html.index("</tr>", first_short) + 5
    result = parse_transcript(make_mhtml(html[:first_short] + html[end:]))
    assert len(result.courses) == 5
    assert any("과목 수가 서로 달라" in w.message for w in result.parse_warnings)


def test_charset_comes_from_meta_when_part_has_none():
    html = make_html().replace("charset=UTF-8", "charset=euc-kr")
    result = parse_transcript(make_mhtml(html, encoding="cp949"))
    assert result.courses[0].name == "가상프로그래밍"


@pytest.mark.parametrize("student_id", [None, "20ABC", "99991234"])
def test_admission_year_is_none_without_valid_student_id(student_id):
    result = parse_transcript(make_mhtml(make_html(student_id=student_id)))
    assert result.admission_year is None


def test_lf_line_endings_are_accepted():
    assert len(parse_transcript(make_mhtml(make_html(), crlf=False)).courses) == 5


def test_unreadable_row_is_excluded_with_warning():
    bad = {
        "2024학년도 1학기": [("A000-1-0001-01", "가상과목", "학과", "전선", "삼", "A0", "", "", "")]
    }
    result = parse_transcript(make_mhtml(make_html(semesters=bad)))
    assert result.courses == []
    assert [w.row for w in result.parse_warnings] == [3]
    assert "가상과목" not in result.parse_warnings[0].message


def test_header_only_table_returns_empty_courses_with_warning():
    result = parse_transcript(make_mhtml(make_html(semesters={"2024학년도 1학기": []})))
    assert result.courses == []
    assert result.parse_warnings


def test_unrecognized_semester_table_adds_warning():
    html = make_html().replace(
        "</body>", "<table><tr><th>2024학년도 3학기</th></tr></table></body>"
    )
    result = parse_transcript(make_mhtml(html))
    assert len(result.courses) == 5
    assert any("인식하지 못한 학기 표" in w.message for w in result.parse_warnings)


def test_mhtml_without_course_tables_is_table_not_found():
    with pytest.raises(TranscriptParseError) as error:
        parse_transcript(make_mhtml("<html><body><table><tr><td>x</td></tr></table></body></html>"))
    assert error.value.code == "TABLE_NOT_FOUND"


@pytest.mark.parametrize(
    "data",
    [
        b"<html><body>plain html</body></html>",
        b"MIME-Version: 1.0\r\nContent-Type: text/plain\r\n\r\nx",
    ],
)
def test_non_pdf_non_mhtml_is_not_pdf(data):
    with pytest.raises(TranscriptParseError) as error:
        parse_transcript(data)
    assert error.value.code == "NOT_PDF"


def test_mhtml_upload_through_api_does_not_reflect_filename_or_identity():
    response = client.post(
        "/transcripts/parse",
        files={"file": ("private-2024123456.mhtml", make_mhtml(make_html()), "multipart/related")},
    )
    assert response.status_code == 200
    body = response.json()
    assert len(body["courses"]) == 5 and body["admission_year"] == 2024
    assert "2024123456" not in response.text and "가상학생" not in response.text


def test_mhtml_api_error_uses_common_error_format():
    data = make_mhtml("<html><body>no tables</body></html>")
    response = client.post("/transcripts/parse", files={"file": ("a.mhtml", data)})
    assert response.status_code == 400
    assert response.json()["detail"]["code"] == "TABLE_NOT_FOUND"

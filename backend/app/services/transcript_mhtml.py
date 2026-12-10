"""Read a KLAS grade-inquiry page saved as single-file MHTML (Chrome/Edge).

The page repeats the semester tables: one set with a course-number column and a
shorter set without it. Per semester heading, the table with the course-number
column wins; duplicates are not collected twice. Cells are read from HTML tables
in memory only. Warnings use 1-based cumulative row numbers over the selected
semester tables (headers included). Source rows and identities never enter
diagnostics.

Retake marks keep the PDF parser's meaning: `is_retake` comes only from the
재수강여부 column, and a grade KLAS already shows as `C+(삭제)` stays as read.
A `삭제예정` original is still on record while its retake is in progress, so its
grade is kept; once a retake row of the same course has a grade, the original is
marked `(삭제)` exactly like a deleted row in the PDF.
"""

import re
from email import message_from_bytes, policy
from html.parser import HTMLParser

from app.schemas.transcripts import Course, ParseWarning, TranscriptParseResponse
from app.services.course_matching import extract_course_number, normalize_course_name
from app.services.transcript_parser import (
    _COURSE_COLUMNS,
    TranscriptParseError,
    _cell,
    _parse_course,
    _section,
    _UnrecognizedRow,
)

_HEADER_ALIASES = {
    "학정번호": "course_code",
    "과목명": "name",
    "이수구분": "category",
    "학점": "credits",
    "성적": "grade",
    "재수강여부": "is_retake",
    "재수강이후삭제여부": "deletion",
}
_DELETION_PENDING = "삭제예정"
_DELETED_SUFFIX = "(삭제)"
_META_CHARSET = re.compile(rb"<meta[^>]+charset=[\"']?\s*([A-Za-z0-9_\-]+)", re.IGNORECASE)
_STUDENT_ID = re.compile(r"[0-9]{8,14}")
_MIME_HEAD_BYTES = 16 * 1024


def _not_transcript() -> TranscriptParseError:
    return TranscriptParseError(
        "TABLE_NOT_FOUND",
        "mhtml에서 성적조회 학기 표를 찾지 못했습니다. KLAS 성적조회 페이지를 Chrome·Edge에서 "
        "'웹페이지, 단일 파일'로 저장한 파일인지 확인해 주세요.",
    )


def is_mhtml(data: bytes) -> bool:
    """MIME-signature check: a multipart/related message header, not file name."""
    head = data[:_MIME_HEAD_BYTES].lstrip()
    block = re.split(rb"\r?\n\r?\n", head, maxsplit=1)[0]
    message = message_from_bytes(block, policy=policy.default)
    return message["MIME-Version"] is not None and (
        message.get_content_type() == "multipart/related"
    )


def _decode(payload: bytes, charset: str | None) -> str:
    if charset is None:
        found = _META_CHARSET.search(payload[:8192])
        charset = found[1].decode("ascii") if found else "utf-8"
    try:
        return payload.decode(charset, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def _html_parts(data: bytes) -> list[str]:
    """Every text/html part (main page and saved frames), decoded from QP/base64."""
    message = message_from_bytes(data, policy=policy.default)
    return [
        _decode(part.get_payload(decode=True) or b"", part.get_content_charset())
        for part in message.walk()
        if part.get_content_type() == "text/html"
    ]


class _TableCollector(HTMLParser):
    """Collect tables as rows of cell text; nested tables never leak into outer cells."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._stack: list[dict] = []
        self._skip = 0  # inside <script>/<style>

    def _flush_cell(self) -> None:
        # HTML allows omitting </td>; a new cell or row closes the open one.
        top = self._stack[-1]
        if top["cell"] is not None:
            top["rows"][-1].append(_cell("".join(top["cell"])))
            top["cell"] = None

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip += 1
        elif tag == "table":
            self._stack.append({"rows": [], "cell": None})
        elif not self._stack:
            return
        elif tag == "tr":
            self._flush_cell()
            self._stack[-1]["rows"].append([])
        elif tag in ("td", "th") and self._stack[-1]["rows"]:
            self._flush_cell()
            self._stack[-1]["cell"] = []
        elif tag == "br" and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = max(0, self._skip - 1)
        elif not self._stack:
            return
        elif tag in ("td", "th", "tr"):
            self._flush_cell()
        elif tag == "table":
            self._flush_cell()
            self.tables.append(self._stack.pop()["rows"])

    def handle_data(self, data):
        if not self._skip and self._stack and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(data)


def _header_indices(row: list[str]) -> dict[str, int] | None:
    indices = {}
    for index, value in enumerate(row):
        alias = _HEADER_ALIASES.get("".join(value.split()))
        if alias is not None:
            if alias in indices:
                return None
            indices[alias] = index
    return indices if _COURSE_COLUMNS <= indices.keys() else None


def _admission_year(tables: list[list[list[str]]]) -> int | None:
    """Year from the student-ID column of the registry table, same meaning as the PDF."""
    years = set()
    for table in tables:
        for header, row in zip(table, table[1:], strict=False):
            heads = ["".join(value.split()) for value in header]
            if "학번" in heads and len(heads) == len(row):
                number = row[heads.index("학번")]
                year = int(number[:4]) if _STUDENT_ID.fullmatch(number) else 0
                if 1900 <= year <= 2199:
                    years.add(year)
    return years.pop() if len(years) == 1 else None


def _course_key(course: Course) -> tuple[str, str]:
    number = extract_course_number(course.course_code or "")
    return ("number", number) if number else ("name", normalize_course_name(course.name))


_TERM_ORDER = {"1": 0, "summer": 1, "2": 2, "winter": 3}


def _semester_order(course: Course) -> tuple[int, int]:
    return course.year, _TERM_ORDER[course.term]


def _has_later_graded_retake(courses: list[Course], index: int) -> bool:
    """A different, later retake row of the same course with a grade supersedes row `index`.

    A retake that is itself 삭제예정 must not supersede itself; only a later attempt does.
    """
    original = courses[index]
    key = _course_key(original)
    return any(
        other is not original
        and other.is_retake
        and other.grade is not None
        and _course_key(other) == key
        and _semester_order(other) > _semester_order(original)
        for other in courses
    )


def _collect_tables(data: bytes) -> list[list[list[str]]]:
    tables = []
    try:
        for html in _html_parts(data):
            collector = _TableCollector()
            collector.feed(html)
            collector.close()
            tables.extend(collector.tables)
    except (ValueError, LookupError, AssertionError, IndexError, RecursionError):
        # Malformed MIME or markup (including deeply nested multipart): report it like any
        # page without semester tables.
        raise _not_transcript() from None
    return tables


def parse_mhtml(data: bytes) -> TranscriptParseResponse:
    tables = _collect_tables(data)
    # semester -> (table, header indices, header position); the layout with a
    # course-number column wins over the shorter repeated one.
    chosen: dict[tuple[int, str], tuple[list[list[str]], dict[str, int], int]] = {}
    counts: dict[tuple[int, str], set[int]] = {}
    warnings: list[ParseWarning] = []
    unrecognized = False
    for table in tables:
        if not table:
            continue
        is_section, semester = _section(table[0])
        if not is_section:
            # A course table without its semester heading cannot be dated; warn, never drop
            # it silently.
            if any(_header_indices(row) is not None for row in table):
                unrecognized = True
            continue
        header = next(
            (
                (position, found)
                for position, row in enumerate(table[1:], start=1)
                if (found := _header_indices(row)) is not None
            ),
            None,
        )
        if semester is None or header is None:
            unrecognized = True
            continue
        position, indices = header
        counts.setdefault(semester, set()).add(sum(1 for row in table[position + 1 :] if any(row)))
        current = chosen.get(semester)
        if current is None or ("course_code" in indices and "course_code" not in current[1]):
            chosen[semester] = (table, indices, position)
    if not chosen:
        raise _not_transcript()
    courses: list[Course] = []
    pending: list[tuple[int, int]] = []  # (index in courses, warning row) of 삭제예정 rows
    row_number = 0
    for semester, (table, indices, position) in chosen.items():
        if len(counts[semester]) > 1:
            warnings.append(
                ParseWarning(
                    row=row_number + 1,
                    message="같은 학기 표가 여러 번 있고 과목 수가 서로 달라 학정번호가 있는 "
                    "표만 읽었습니다. 과목 수를 확인해 주세요.",
                )
            )
        row_number += position + 1
        for row in table[position + 1 :]:
            row_number += 1
            if not any(row):
                continue
            if len(row) != len(table[position]):
                warnings.append(
                    ParseWarning(
                        row=row_number, message="열 개수가 머리글과 달라 이 행을 제외했습니다."
                    )
                )
                continue
            try:
                course = _parse_course(row, indices, semester)
            except _UnrecognizedRow as error:
                warnings.append(ParseWarning(row=row_number, message=str(error)))
                continue
            deletion = "".join(row[indices["deletion"]].split()) if "deletion" in indices else ""
            if deletion == _DELETION_PENDING:
                pending.append((len(courses), row_number))
            elif deletion:
                warnings.append(
                    ParseWarning(
                        row=row_number,
                        message="재수강 이후 삭제여부 표시를 인식하지 못했습니다. 성적은 표시된 "
                        "값 그대로 읽었으니 KLAS 화면과 대조해 주세요.",
                    )
                )
            courses.append(course)
    for index, warning_row in pending:
        original = courses[index]
        grade = original.grade or ""
        if grade.endswith(_DELETED_SUFFIX):
            continue
        if grade and _has_later_graded_retake(courses, index):
            courses[index] = original.model_copy(update={"grade": grade + _DELETED_SUFFIX})
            message = (
                "재수강 성적이 있어 삭제 예정인 원 성적에 '(삭제)'를 붙였습니다. "
                "재수강 성적으로 한 번만 계산합니다."
            )
        else:
            message = (
                "재수강 후 삭제 예정으로 표시된 과목입니다. 재수강 성적이 아직 없어 원 성적을 "
                "그대로 읽었으며, 재수강 성적이 확정되면 '(삭제)'로 바뀝니다."
            )
        warnings.append(ParseWarning(row=warning_row, message=message))
    if unrecognized:
        warnings.append(
            ParseWarning(
                row=1,
                message="인식하지 못한 학기 표가 있어 일부 이수내역이 누락되었을 수 있습니다. "
                "KLAS 성적조회 화면과 대조하여 확인해 주세요.",
            )
        )
    if not courses and not warnings:
        warnings.append(
            ParseWarning(
                row=1,
                message="학기 표는 확인했지만 읽을 수 있는 과목 행이 없습니다. "
                "검수 화면에서 과목을 추가해 주세요.",
            )
        )
    warnings.sort(key=lambda warning: warning.row)
    return TranscriptParseResponse(
        admission_year=_admission_year(tables),
        courses=courses,
        parse_warnings=warnings,
    )

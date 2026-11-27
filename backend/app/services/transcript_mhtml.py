"""Read a KLAS grade-inquiry page saved as single-file MHTML (Chrome/Edge).

The page repeats the semester tables: one set with a course-number column and a
shorter set without it. Per semester heading, the table with the course-number
column wins; duplicates are not collected twice. Cells are read from HTML tables
in memory only. Warnings use 1-based cumulative row numbers over the selected
semester tables (headers included). Source rows and identities never enter
diagnostics.
"""

import re
from email import message_from_bytes, policy
from html.parser import HTMLParser

from app.schemas.transcripts import ParseWarning, TranscriptParseResponse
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
_META_CHARSET = re.compile(rb"<meta[^>]+charset=[\"']?\s*([A-Za-z0-9_\-]+)", re.IGNORECASE)
_STUDENT_ID = re.compile(r"[0-9]{8,14}")
_MIME_HEAD_BYTES = 16 * 1024


def is_mhtml(data: bytes) -> bool:
    """MIME-signature check: a multipart/related message header, not file name."""
    head = data[:_MIME_HEAD_BYTES].lstrip()
    block = re.split(rb"\r?\n\r?\n", head, maxsplit=1)[0]
    message = message_from_bytes(block, policy=policy.default)
    return message["MIME-Version"] is not None and (
        message.get_content_type() == "multipart/related"
    )


def _html_text(data: bytes) -> str:
    message = message_from_bytes(data, policy=policy.default)
    for part in message.walk():
        if part.get_content_type() != "text/html":
            continue
        payload = part.get_payload(decode=True) or b""
        charset = part.get_content_charset()
        if charset is None:
            found = _META_CHARSET.search(payload[:8192])
            charset = found[1].decode("ascii") if found else "utf-8"
        try:
            return payload.decode(charset, errors="replace")
        except LookupError:
            return payload.decode("utf-8", errors="replace")
    raise TranscriptParseError(
        "NOT_PDF", "mhtml 파일 안에서 성적조회 페이지(HTML)를 찾지 못했습니다."
    )


class _TableCollector(HTMLParser):
    """Collect tables as rows of cell text; nested tables never leak into outer cells."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.tables: list[list[list[str]]] = []
        self._stack: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._stack.append({"rows": [], "cell": None})
        elif not self._stack:
            return
        elif tag == "tr":
            self._stack[-1]["rows"].append([])
        elif tag in ("td", "th") and self._stack[-1]["rows"]:
            self._stack[-1]["cell"] = []
        elif tag == "br" and self._stack[-1]["cell"] is not None:
            self._stack[-1]["cell"].append(" ")

    def handle_endtag(self, tag):
        if not self._stack:
            return
        top = self._stack[-1]
        if tag in ("td", "th") and top["cell"] is not None:
            top["rows"][-1].append(_cell("".join(top["cell"])))
            top["cell"] = None
        elif tag == "table":
            self.tables.append(self._stack.pop()["rows"])

    def handle_data(self, data):
        if self._stack and self._stack[-1]["cell"] is not None:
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


def _is_deletion_pending(row: list[str], indices: dict[str, int]) -> bool:
    return "deletion" in indices and row[indices["deletion"]] == _DELETION_PENDING


def parse_mhtml(data: bytes) -> TranscriptParseResponse:
    collector = _TableCollector()
    collector.feed(_html_text(data))
    collector.close()
    # semester -> (table, header indices, header position); the layout with a
    # course-number column wins over the shorter repeated one.
    chosen: dict[tuple[int, str], tuple[list[list[str]], dict[str, int], int]] = {}
    counts: dict[tuple[int, str], set[int]] = {}
    warnings: list[ParseWarning] = []
    unrecognized = False
    for table in collector.tables:
        if not table:
            continue
        is_section, semester = _section(table[0])
        if not is_section:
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
        raise TranscriptParseError(
            "TABLE_NOT_FOUND",
            "성적내역 표를 찾지 못했습니다. KLAS 성적조회 페이지를 mhtml로 저장한 파일인지 "
            "확인해 주세요.",
        )
    courses = []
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
            if _is_deletion_pending(row, indices):
                warnings.append(
                    ParseWarning(
                        row=row_number,
                        message="재수강 후 삭제 예정으로 표시된 과목입니다. 성적은 삭제 전 값 "
                        "그대로 읽었으며, 재수강 성적이 확정되면 '(삭제)'로 바뀔 수 있습니다.",
                    )
                )
            try:
                courses.append(_parse_course(row, indices, semester))
            except _UnrecognizedRow as error:
                warnings.append(ParseWarning(row=row_number, message=str(error)))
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
        admission_year=_admission_year(collector.tables),
        courses=courses,
        parse_warnings=warnings,
    )

"""졸업요건 판정 엔진 (최소 버전, #17).

DB·FastAPI와 무관한 순수 함수다. 규칙 값은 모두 `get_rule_bundle()`이 반환한 dict에서
읽고, 여기에는 판정 절차와 아직 팀이 정하지 않은 정책의 임시 기본값만 둔다.
판정은 명시적 규칙으로만 하며 AI 추론을 쓰지 않는다.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from app.schemas.evaluation import (
    STATUS_MET,
    STATUS_PENDING,
    STATUS_UNMET,
    CategoryResult,
    CourseGroupResult,
    CourseNotice,
    CreditResult,
    EvaluationCourse,
    EvaluationResult,
    GroupCourseResult,
    MissingCourse,
    NonCreditResult,
    ProgramResult,
    RemainingCourse,
)
from app.services.course_matching import normalize_course_name
from app.services.rule_errors import InvalidRuleDataError

# ---------------------------------------------------------------------------
# 정책 미결정 사항 (팀 결정 전 임시 기본값). 바꿀 때는 이 구역만 수정한다.
# ---------------------------------------------------------------------------

# 학점·이수를 인정하는 성적. 여기에 없는 값(F, NP, None/빈 값, "(삭제)", 알 수 없는 표기)은
# 모두 인정하지 않는다. 허용 목록 방식이라 모르는 표기는 보수적으로 제외된다.
RECOGNIZED_GRADES = frozenset({"A+", "A0", "B+", "B0", "C+", "C0", "D+", "D0", "P"})

# PDF(요청) 학점과 DB 학점이 다를 때의 기준: "request" | "catalog" | "min".
# 기본값 "request": 요청의 credits(실제 취득 학점)를 쓰고, DB 학점과 다르면 경고를 남긴다
# (docs/api-spec.md 열린 질문의 현재 안). "min"은 둘 중 작은 값, "catalog"는 DB 학점을 쓴다.
CREDIT_SOURCE = "request"

PENDING_CATEGORY_REASON = "영역 인정 과목 목록이 아직 없어 판정을 보류합니다."
PENDING_METHOD_REASON = "영역 판정 방식이 아직 정해지지 않아 판정을 보류합니다."
PENDING_DATA_REASON = "규칙 데이터가 미완성이라 최종 충족으로 판정할 수 없습니다."
UNMATCHED_REASON = "과목 데이터에서 찾지 못했습니다."
AMBIGUOUS_REASON = "같은 이름·학수번호의 과목 후보가 여러 개라 하나로 확정하지 못했습니다."
PROGRAM_LABELS = {"engineering": "공학", "general": "일반"}

# 매칭 실패 과목의 총학점 포함 (사용자 결정, 2026-11-15):
# 인정 성적이면 매칭 여부와 상관없이 요청 credits로 총학점에 포함한다.
# 그룹 판정에는 쓰지 않으며 unmatched_courses에도 계속 넣는다.
# course_id가 없으므로 course_code(있으면) 또는 정규화한 과목명으로 묶어 중복을 제거한다.
COUNT_UNMATCHED_IN_TOTAL = True

DELETED_GRADE = "(삭제)"

# 영역별 학점 판정 방식 (#53, 2026-11-27 결정). 영역마다 어느 방식을 쓰는지와 그 값
# (이수구분 목록·인정 과목·학점 조건·묶음)은 모두 규칙 데이터(rule_bundle)에서 읽는다.
# - classification: 인정 이수행의 이수구분(PDF 표기, 앞뒤 공백 제거)이 목록에 있으면 학점을 센다.
#   exclude 과목은 빼고, 매칭 실패 행은 이수구분만 맞으면 센다(제외 목록 확인 불가).
# - course_list: include 과목(또는 verified 대체 대상)을 이수한 행만 센다. 인정 과목 하나는
#   행 하나만, 행 하나는 인정 과목 하나만 채운다. counted_credits가 있으면 그 값을 센다.
# 같은 pool_code의 영역은 한 결과로 합친다. 한 행이 묶음 안 여러 영역에 걸리면 한 번만,
# 그중 가장 작은 학점으로 센다(보수적). 묶음 안 영역의 기여는 자기 min_credits까지만
# 인정하고, pool_overflow 영역만 초과분을 묶음에 넣는다(예: 필수교양은 1까지, 균형교양은 초과 인정).
COUNT_CLASSIFICATION = "classification"
COUNT_COURSE_LIST = "course_list"

# 영역 학점 합계는 비교 전에 소수 둘째 자리로 반올림한다(Numeric counted_credits의 float 오차).
CREDIT_DECIMALS = 2

# 규칙 데이터의 unverified_notes(성적표로 확인할 수 없어 반영하지 못한 조건)는 판정을 막지 않고
# 매 판정마다 이 형식의 경고로 돌려준다(2026-12-10 결정, MVP 정책).
UNVERIFIED_NOTE_WARNING = "참고: {note}"

# 제외 과목이 있는 영역에 매칭 실패·모호 행이 들어갔을 때의 안내.
UNMATCHED_EXCLUDE_WARNING = (
    "'{label}' 영역에는 인정하지 않는 과목이 있지만, 과목 데이터와 매칭하지 못한 과목은 "
    "제외 여부를 확인할 수 없어 이수구분만으로 셌습니다. 확인하세요."
)

# allowed_course_credits(예: 균형교양 3·4학점)가 있는 영역을 판정했을 때 남기는 안내.
# 실기·e러닝 등 제외 대상은 성적 자료만으로는 구분할 수 없어 자동 제외하지 않는다(#53 결정).
ALLOWED_CREDITS_WARNING = (
    "균형교양 등 과목 학점 조건이 있는 영역은 과목 학점(예: 3·4학점)만 자동으로 확인했습니다. "
    "체육·음악·미술 실기 과목, 서울권역 e러닝·K-MOOC 등 인정에서 제외되는 강좌는 성적 자료만으로는 "
    "구분할 수 없어 자동으로 제외하지 않았으니 확인하세요."
)

# 수강 예정 과목 시뮬레이션 (Phase 2, 요구사항 1.5). 호출자가 include_planned=True를 넘길 때만
# 성적이 없는(None·빈 값) 행을 이수한 것으로 보고 총학점·영역·과목 그룹·필수과목에 모두 넣는다.
# F·NP·"(삭제)" 등 다른 비인정 성적과 재수강 중복 제거는 그대로 적용한다. 이미 인정된 이수 행과
# 같은 과목(`_group_courses` 기준)인 수강 예정 행은 세지 않고, 같은 수강 예정 과목은 한 번만 센다.
PLANNED_WARNING = (
    "수강 예정 과목(성적 없음)을 이수한 것으로 가정해 계산한 시뮬레이션 결과입니다. "
    "현재 이수 상태가 아닙니다."
)
PLANNED_ALREADY_COMPLETED_REASON = (
    "이미 이수한 과목({index}번)과 같은 과목이라 수강 예정 행은 세지 않았습니다."
)
PLANNED_DUPLICATE_REASON = "같은 수강 예정 과목({index}번)과 중복되어 한 번만 반영했습니다."


def grade_exclusion_reason(grade: str | None) -> str | None:
    """성적 때문에 인정하지 않으면 사유를, 인정하면 None을 반환한다."""
    normalized = (grade or "").strip()
    if normalized in RECOGNIZED_GRADES:
        return None
    if not normalized:
        return "성적이 없어(수강 예정 또는 빈 값) 학점·이수로 인정하지 않았습니다."
    return f"성적 '{normalized}'은(는) 학점·이수로 인정하지 않았습니다."


def is_planned(course: EvaluationCourse) -> bool:
    """성적이 없는 행(수강 예정 또는 성적 미확정)인지."""
    return not (course.grade or "").strip()


def _drop_planned_duplicates(
    candidates: list[EvaluationCourse],
) -> tuple[list[EvaluationCourse], list[CourseNotice]]:
    """수강 예정 행 중 이미 인정된 이수 행이나 다른 수강 예정 행과 같은 과목인 행을 뺀다."""
    keys = _group_courses(candidates)
    first_completed: dict[tuple, EvaluationCourse] = {}
    first_planned: dict[tuple, EvaluationCourse] = {}
    for course in sorted(candidates, key=lambda c: c.index):
        target = first_planned if is_planned(course) else first_completed
        target.setdefault(keys[id(course)], course)
    kept, dropped = [], []
    for course in candidates:
        key = keys[id(course)]
        if not is_planned(course):
            kept.append(course)
        elif key in first_completed:
            reason = PLANNED_ALREADY_COMPLETED_REASON.format(index=first_completed[key].index)
            dropped.append(CourseNotice(index=course.index, name=course.name, reason=reason))
        elif first_planned[key] is not course:
            reason = PLANNED_DUPLICATE_REASON.format(index=first_planned[key].index)
            dropped.append(CourseNotice(index=course.index, name=course.name, reason=reason))
        else:
            kept.append(course)
    return kept, dropped


def resolve_credits(
    course: EvaluationCourse, catalog_credits: int | None
) -> tuple[float, str | None]:
    """판정에 쓸 학점과, 두 학점이 다를 때의 경고를 반환한다."""
    if catalog_credits is None or catalog_credits == course.credits:
        return course.credits, None
    warning = (
        f"{course.index}번 과목 '{course.name}'의 학점이 요청({course.credits})과 "
        f"과목 데이터({catalog_credits})에서 다릅니다."
    )
    if CREDIT_SOURCE == "request":
        return course.credits, warning
    if CREDIT_SOURCE == "catalog":
        return catalog_credits, warning
    return min(course.credits, catalog_credits), warning


def _is_retake_row(course: EvaluationCourse) -> bool:
    # 실제 성적 표기는 "C+(삭제)"처럼 원 성적 뒤에 "(삭제)"가 붙는다.
    return course.is_retake or (course.grade or "").strip().endswith(DELETED_GRADE)


def _group_courses(courses: list[EvaluationCourse]) -> dict[int, tuple]:
    """각 과목(`id(course)`)이 속한 같은 과목 그룹의 대표 키를 반환한다.

    매칭된 과목은 course_id로 묶는다. 매칭 실패 과목은 course_code가 같거나 정규화한
    과목명이 같으면 같은 그룹이다(한쪽에만 code가 있어도 이름이 같으면 묶음).
    매칭 행과 매칭 실패 행은 엔진이 카탈로그 code/name을 모르므로 묶지 않는다.
    """
    parent: dict[tuple, tuple] = {}

    def find(token: tuple) -> tuple:
        parent.setdefault(token, token)
        while parent[token] != token:
            parent[token] = parent[parent[token]]
            token = parent[token]
        return token

    def tokens(course: EvaluationCourse) -> list[tuple]:
        if course.course_id is not None:
            return [("id", course.course_id)]
        result = [("name", normalize_course_name(course.name))]
        if course.course_code and course.course_code.strip():
            result.append(("code", course.course_code.strip()))
        return result

    for course in courses:
        first, *rest = tokens(course)
        for token in rest:
            parent[find(token)] = find(first)
        find(first)
    return {id(course): find(tokens(course)[0]) for course in courses}


def deduplicate_retakes(
    courses: list[EvaluationCourse],
    all_courses: list[EvaluationCourse] | None = None,
) -> tuple[list[EvaluationCourse], list, list[str]]:
    """같은 과목으로 묶이는 인정 행 중 재수강인 경우에만 1번만 남긴다.

    그룹 기준은 `_group_courses` 참고. 재수강 판단: 같은 그룹의 행(성적 때문에 제외된 행
    포함, `all_courses`) 중 하나라도 is_retake이거나 성적이 "(삭제)"로 끝나면 재수강으로
    본다. 재수강이면 재수강 표시가 있는 것을 우선, 그다음 학점이 작은 것(보수적)을 남긴다.
    재수강 표시가 없으면 반복 이수나 서로 다른 옛 과목이 같은 과목에 매칭된 경우일 수
    있으므로 모두 인정하고 경고만 남긴다. is_retake인데 같은 그룹에 다른 행(원 수강)이
    없으면 이전 과목명이 달라 중복 인정될 수 있으므로 경고한다.
    반환: (남긴 과목, 제외한 과목 목록[(과목, 사유)], 경고).
    """
    universe = all_courses or courses
    keys = _group_courses(universe)
    members: dict[tuple, list[EvaluationCourse]] = {}
    for c in universe:
        members.setdefault(keys[id(c)], []).append(c)
    groups: dict[tuple, list[EvaluationCourse]] = {}
    for course in courses:
        groups.setdefault(keys[id(course)], []).append(course)
    kept, dropped, warnings = [], [], []
    for course in universe:
        if course.is_retake and len(members[keys[id(course)]]) == 1:
            warnings.append(
                f"{course.index}번 과목('{course.name}')은 재수강으로 표시됐지만 원 수강 기록을 "
                "찾지 못했습니다. 이전 과목명이 다르면 학점이 중복 인정될 수 있으니 확인하세요."
            )
    for key, entries in groups.items():
        retake_rows = [c for c in members[key] if _is_retake_row(c)]
        if len(entries) == 1:
            kept.extend(entries)
        elif retake_rows:
            keep = min(entries, key=lambda c: (not c.is_retake, c.credits, c.index))
            kept.append(keep)
            for other in entries:
                if other is not keep:
                    dropped.append(
                        (
                            other,
                            f"같은 과목({keep.index}번)과 중복되어 학점을 한 번만 인정했습니다.",
                        )
                    )
            if not any(_is_retake_row(c) for c in entries):
                indexes = ", ".join(f"{c.index}번" for c in entries)
                sources = ", ".join(f"{c.index}번" for c in retake_rows)
                warnings.append(
                    f"{indexes} 과목('{entries[0].name}')은 성적 때문에 제외된 {sources} 행의 "
                    "재수강 표시를 근거로 한 번만 인정했습니다. 확인하세요."
                )
        else:
            kept.extend(entries)
            indexes = ", ".join(f"{c.index}번" for c in entries)
            warnings.append(
                f"{indexes} 과목('{entries[0].name}')이 재수강 표시 없이 중복되었습니다. "
                "모두 인정했으니 확인하세요."
            )
    kept.sort(key=lambda c: c.index)
    return kept, dropped, warnings


# ---------------------------------------------------------------------------
# 판정 절차
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _CreditRow:
    """학점을 인정한 이수 행 1개(성적·재수강 정책 적용 후)."""

    course_id: int | None
    equivalent_course_ids: tuple[int, ...]
    classification: str  # 이수구분(앞뒤 공백 제거). 없으면 ""
    credits: float  # resolve_credits로 정한 학점
    # 이 범위에서는 매칭 실패(모호 아님)지만 다른 프로그램 범위에서 매칭된 행의 과목 id
    # (원래 과목 + 대체 대상). 비어 있으면 다른 범위에서도 확정하지 못한 행이다.
    matched_elsewhere_ids: frozenset[int] = frozenset()

    def unverified_against(self, exclude_ids) -> bool:
        """제외 목록 과목인지 확인할 수 없는 행인지. 다른 범위에서 매칭된 과목이 제외 목록과
        겹치지 않을 때만 확인된 것으로 본다."""
        if self.course_id is not None:
            return False
        ids = self.matched_elsewhere_ids
        return not ids or not ids.isdisjoint(exclude_ids)

    @property
    def candidates(self) -> tuple[int, ...]:
        if self.course_id is None:
            return ()
        return (self.course_id, *self.equivalent_course_ids)


@dataclass
class _Recognized:
    # 인정된 이수 행마다 채울 수 있는 과목 id: (원래 과목, *verified 대체 대상). 행 하나는
    # 한 그룹에서 과목 최대 1개만 채운다.
    rows: list[tuple[int, ...]]
    total_credits: float
    # 총학점에 넣은 행(매칭 실패 행 포함). 영역별 학점 판정에 쓴다.
    credit_rows: list[_CreditRow]


def _assign(candidates: Sequence[Sequence[int]], targets: set[int]) -> dict[int, int]:
    """행 하나가 대상 과목 하나만 채우도록 매칭한다. 반환: 대상 과목 id -> 행 위치.

    직접 이수(원래 과목)를 먼저 시도하고, 막히면 대체 대상으로 자리를 바꿔(증강 경로)
    최대한 많이 채운다. 대체 대상이 여럿이어도 한 행은 1개만 인정한다.
    """
    owner: dict[int, int] = {}

    def assign(row: int, seen: set[int]) -> bool:
        for course_id in candidates[row]:
            if course_id not in targets or course_id in seen:
                continue
            seen.add(course_id)
            if course_id not in owner or assign(owner[course_id], seen):
                owner[course_id] = row
                return True
        return False

    for row in range(len(candidates)):
        assign(row, set())
    return owner


def _completed_ids(group: dict, recognized: _Recognized) -> set[int]:
    """그룹 과목 중 이수로 인정된 id. 이수 행 하나가 과목 하나만 채운다(`_assign`)."""
    group_ids = {course["course_id"] for course in group["courses"]}
    return set(_assign(recognized.rows, group_ids))


def category_pending_reason(category: Mapping) -> str | None:
    """영역을 판정할 수 없으면 보류 사유를, 판정할 수 있으면 None을 반환한다.

    판정 방식이 없거나, course_list인데 include 과목이 하나도 없으면 보류다.
    규칙 데이터가 모순되면(알 수 없는 방식, 이수구분 목록 없는 classification) 오류다.
    """
    method = category.get("count_method")
    if method is None:
        return PENDING_METHOD_REASON
    if method == COUNT_CLASSIFICATION:
        if not category.get("classifications"):
            raise InvalidRuleDataError(f"Classification category without values: {category}")
        return None
    if method == COUNT_COURSE_LIST:
        return None if category.get("include_courses") else PENDING_CATEGORY_REASON
    raise InvalidRuleDataError(f"Unknown count_method: {method}")


def _credits_allowed(credits: float, allowed: Sequence[float] | None) -> bool:
    return not allowed or credits in allowed


def _category_contributions(category: Mapping, recognized: _Recognized) -> dict[int, float]:
    """이 영역이 세는 학점. 반환: credit_rows 위치 -> 이 영역에 넣는 학점."""
    rows = recognized.credit_rows
    allowed = category.get("allowed_course_credits")
    if category["count_method"] == COUNT_CLASSIFICATION:
        accepted = {value.strip() for value in category["classifications"]}
        excluded = set(category.get("exclude_course_ids") or ())
        return {
            position: row.credits
            for position, row in enumerate(rows)
            if row.classification in accepted
            # 원래 과목이나 verified 대체 대상 중 하나라도 제외 과목이면 세지 않는다.
            and excluded.isdisjoint(row.candidates)
            and _credits_allowed(row.credits, allowed)
        }
    include = {
        course["course_id"]: course["counted_credits"] for course in category["include_courses"]
    }
    positions = [
        position
        for position, row in enumerate(rows)
        if row.course_id is not None and _credits_allowed(row.credits, allowed)
    ]
    owner = _assign([rows[position].candidates for position in positions], set(include))
    result = {}
    for course_id, slot in owner.items():
        position = positions[slot]
        counted = include[course_id]
        result[position] = rows[position].credits if counted is None else float(counted)
    return result


def _remaining_courses(members: list[dict], recognized: _Recognized) -> list[RemainingCourse]:
    """course_list 영역의 include 과목 중 아직 이수 인정되지 않은 과목(이수·verified 대체 제외)."""
    found: dict[int, RemainingCourse] = {}
    for member in members:
        if member["count_method"] != COUNT_COURSE_LIST:
            continue
        include = {course["course_id"]: course for course in member["include_courses"]}
        allowed = member.get("allowed_course_credits")
        candidates = [
            row.candidates
            for row in recognized.credit_rows
            if row.course_id is not None and _credits_allowed(row.credits, allowed)
        ]
        taken = set(_assign(candidates, set(include)))
        for course_id, course in include.items():
            if course_id in taken:
                continue
            item = RemainingCourse(
                name=course["name"],
                course_numbers=list(course["course_numbers"]),
                credits=course["credits"],
                counted_credits=course["counted_credits"],
            )
            found.setdefault(course_id, item)
    return sorted(found.values(), key=lambda item: (item.name, item.course_numbers))


def _evaluate_categories(
    categories: list[dict], recognized: _Recognized
) -> tuple[list[CategoryResult], list[str]]:
    """영역별 학점을 판정한다. 같은 pool_code의 영역은 첫 영역 위치에 한 결과로 합친다."""
    pools: dict[str, list[dict]] = {}
    for row in categories:
        if row.get("pool_code"):
            pools.setdefault(row["pool_code"], []).append(row)
    for code, members in pools.items():
        if len({member.get("pool_label") for member in members}) != 1:
            raise InvalidRuleDataError(f"Pool members disagree on pool_label: {code}")

    results, warnings, seen_pools = [], [], set()
    for row in categories:
        pool = row.get("pool_code")
        if pool:
            if pool in seen_pools:
                continue
            seen_pools.add(pool)
            members = pools[pool]
            result_id, label = pool, row.get("pool_label") or pool
        else:
            members = [row]
            result_id, label = row["code"], row.get("label") or row["code"]
        required = sum(member["min_credits"] for member in members)
        reasons = [reason for member in members if (reason := category_pending_reason(member))]
        if reasons:
            results.append(
                CategoryResult(
                    id=result_id,
                    label=label,
                    required=required,
                    earned=None,
                    remaining=None,
                    status=STATUS_PENDING,
                    reason=reasons[0],
                )
            )
            continue
        # 행마다 한 영역에만 넣는다(여러 영역에 걸리면 가장 작은 학점의 영역, 같으면 앞 영역).
        owner: dict[int, tuple[int, float]] = {}  # 행 위치 -> (영역 순번, 학점)
        for slot, member in enumerate(members):
            contributions = _category_contributions(member, recognized)
            for position, credits in contributions.items():
                if position not in owner or credits < owner[position][1]:
                    owner[position] = (slot, credits)
            exclude_ids = member.get("exclude_course_ids")
            if exclude_ids and any(
                recognized.credit_rows[position].unverified_against(exclude_ids)
                for position in contributions
            ):
                warning = UNMATCHED_EXCLUDE_WARNING.format(label=label)
                if warning not in warnings:
                    warnings.append(warning)
        member_sums = [0.0] * len(members)
        for slot, credits in owner.values():
            member_sums[slot] += credits
        if pool:
            # 묶음에서는 pool_overflow가 아닌 영역의 기여를 자기 min_credits로 제한한다.
            member_sums = [
                total if member.get("pool_overflow") else min(total, member["min_credits"])
                for member, total in zip(members, member_sums, strict=True)
            ]
        earned = round(sum(member_sums), CREDIT_DECIMALS)
        if any(member.get("allowed_course_credits") for member in members):
            if ALLOWED_CREDITS_WARNING not in warnings:
                warnings.append(ALLOWED_CREDITS_WARNING)
        results.append(
            CategoryResult(
                id=result_id,
                label=label,
                required=required,
                earned=earned,
                remaining=round(max(required - earned, 0), CREDIT_DECIMALS),
                status=STATUS_MET if earned >= required else STATUS_UNMET,
                remaining_courses=[]
                if earned >= required
                else _remaining_courses(members, recognized),
            )
        )
    return results, warnings


def _combine(statuses: list[str]) -> str:
    if STATUS_UNMET in statuses:
        return STATUS_UNMET
    if STATUS_PENDING in statuses:
        return STATUS_PENDING
    return STATUS_MET


def _catalog_credits(rule_bundle: dict) -> dict[int, int | None]:
    # 한계: 과목 그룹에 속한 과목의 DB 학점만 알 수 있다. 그래서 학점 불일치 검사는
    # 그룹 과목에만 적용되고, 그룹 밖 과목은 항상 요청 학점을 그대로 쓴다.
    groups = [row for row in rule_bundle["common_requirements"] if "min_courses" in row]
    for program in rule_bundle["program_results"]:
        groups.extend(program["course_groups"])
    return {course["course_id"]: course["credits"] for g in groups for course in g["courses"]}


def _evaluate_group(group: dict, recognized: _Recognized) -> CourseGroupResult:
    completed_ids = _completed_ids(group, recognized)
    courses = [
        GroupCourseResult(
            course_code=course["course_code"],
            name=course["name"],
            completed=course["course_id"] in completed_ids,
        )
        for course in group["courses"]
    ]
    done = sum(course.completed for course in courses)
    return CourseGroupResult(
        id=group["code"],
        label=group["label"],
        status=STATUS_MET if done >= group["min_courses"] else STATUS_UNMET,
        required_count=group["min_courses"],
        completed_count=done,
        courses=courses,
    )


def _evaluate_non_credit(rule: dict, inputs: dict[str, bool]) -> NonCreditResult:
    field = rule["input_field"]
    if field not in inputs:
        raise InvalidRuleDataError(f"Unknown input_field in rule: {field}")
    met = inputs[field] == rule["expected_value"]
    return NonCreditResult(
        id=rule["code"], label=rule["label"], status=STATUS_MET if met else STATUS_UNMET
    )


def _missing_courses(group: dict, recognized: _Recognized) -> list[MissingCourse]:
    """모든 과목이 필수인 그룹(min_courses == 과목 수)에서 아직 안 들은 과목만 반환한다."""
    if group["min_courses"] != len(group["courses"]):
        return []
    completed_ids = _completed_ids(group, recognized)
    return [
        MissingCourse(course_code=c["course_code"], name=c["name"], credits=c["credits"])
        for c in group["courses"]
        if c["course_id"] not in completed_ids
    ]


def _evaluate_program(program: dict, recognized: _Recognized) -> tuple[ProgramResult, list[str]]:
    required = program["total_credits"]
    earned = recognized.total_credits
    total = CreditResult(
        required=required,
        earned=earned,
        remaining=max(required - earned, 0),
        status=STATUS_MET if earned >= required else STATUS_UNMET,
    )
    categories, warnings = _evaluate_categories(program["categories"], recognized)
    groups = [_evaluate_group(g, recognized) for g in program["course_groups"]]
    missing = [
        course for g in program["course_groups"] for course in _missing_courses(g, recognized)
    ]
    status = _combine([total.status] + [c.status for c in categories] + [g.status for g in groups])
    result = ProgramResult(
        program=program["program"],
        status=status,
        total=total,
        categories=categories,
        course_groups=groups,
        missing_required_courses=missing,
    )
    return result, warnings


@dataclass
class _Prepared:
    """한 프로그램 범위의 매칭 결과로 정리한 인정 과목과 안내."""

    recognized: _Recognized
    unmatched: list[CourseNotice]
    excluded: list[CourseNotice]
    warnings: list[str]


def _prepare(
    completed: list[EvaluationCourse],
    catalog: dict[int, int | None],
    include_planned: bool = False,
    matched_ids: Mapping[int, frozenset[int]] | None = None,
) -> _Prepared:
    """성적·재수강·학점 정책을 적용해 인정 과목 id와 총학점을 구한다.

    include_planned면 성적이 없는 행을 인정 성적처럼 다룬다(`PLANNED_WARNING` 참고).
    matched_ids: 행 index -> 어느 프로그램 범위에서든 매칭된 과목 id(대체 대상 포함).
    """
    matched_ids = matched_ids or {}
    unmatched, excluded, warnings = [], [], []
    candidates = []
    for course in completed:
        if course.course_id is None:
            reason = AMBIGUOUS_REASON if course.ambiguous else UNMATCHED_REASON
            unmatched.append(CourseNotice(index=course.index, name=course.name, reason=reason))
        reason = grade_exclusion_reason(course.grade)
        if include_planned and is_planned(course):
            reason = None
        if reason is not None:
            excluded.append(CourseNotice(index=course.index, name=course.name, reason=reason))
            continue
        if course.course_id is None and not COUNT_UNMATCHED_IN_TOTAL:
            continue
        candidates.append(course)

    if include_planned:
        candidates, planned_dropped = _drop_planned_duplicates(candidates)
        excluded.extend(planned_dropped)
    kept, dropped, dup_warnings = deduplicate_retakes(candidates, completed)
    warnings.extend(dup_warnings)
    excluded.extend(CourseNotice(index=c.index, name=c.name, reason=r) for c, r in dropped)
    excluded.sort(key=lambda notice: notice.index)

    total_credits = 0.0
    credit_rows = []
    for course in kept:
        if course.course_id is None:
            credits = course.credits
        else:
            credits, warning = resolve_credits(course, catalog.get(course.course_id))
            if warning:
                warnings.append(warning)
        total_credits += credits
        credit_rows.append(
            _CreditRow(
                course_id=course.course_id,
                equivalent_course_ids=tuple(course.equivalent_course_ids),
                classification=(course.category or "").strip(),
                credits=credits,
                matched_elsewhere_ids=(
                    matched_ids.get(course.index, frozenset())
                    if course.course_id is None and not course.ambiguous
                    else frozenset()
                ),
            )
        )
    # 대체·인정 대상은 이수한 것으로 보되 학점은 원래 과목으로만 센다(위 합계).
    rows = [(c.course_id, *c.equivalent_course_ids) for c in kept if c.course_id is not None]
    kept_ids = {c.course_id for c in kept if c.course_id is not None}
    for course in kept:
        both = kept_ids.intersection(course.equivalent_course_ids)
        if course.course_id is not None and both:
            warnings.append(
                f"{course.index}번 과목('{course.name}')은 이미 이수한 과목과 대체·인정 관계라 "
                "두 과목의 학점을 모두 인정했습니다. 학점을 한 번만 인정해야 하는지는 "
                "학부 확인 전이라 정하지 않았으니 확인하세요."
            )
    recognized = _Recognized(rows, total_credits, credit_rows)
    return _Prepared(recognized, unmatched, excluded, warnings)


def _program_label(program: str) -> str:
    return PROGRAM_LABELS.get(program, program)


def _merge_notices(per_program: dict[str, list[CourseNotice]]) -> list[CourseNotice]:
    """프로그램별 안내를 (index, 사유)로 중복 제거해 합친다.

    일부 프로그램에서만 나온 안내는 사유 앞에 어느 프로그램 기준인지 붙인다.
    """
    owners: dict[tuple[int, str], dict[str, CourseNotice]] = {}
    for program, notices in per_program.items():
        for notice in notices:
            owners.setdefault((notice.index, notice.reason), {})[program] = notice
    merged = []
    for owner in owners.values():
        if len(owner) == len(per_program):
            merged.append(next(iter(owner.values())))
            continue
        for program, notice in owner.items():
            reason = f"({_program_label(program)}프로그램 기준) {notice.reason}"
            merged.append(notice.model_copy(update={"reason": reason}))
    merged.sort(key=lambda notice: notice.index)
    return merged


def _scope_unmatched(
    program: str, notices: list[CourseNotice], engineering_matched: frozenset[int]
) -> list[CourseNotice]:
    """일반 범위의 "찾지 못함" 안내는 공학 범위에서 매칭된 행이면 뺀다(2026-12-10 결정).

    일반 범위의 과목 데이터에는 그 요건에 연결된 과목(제외 목록·대체 관계)만 있고 나머지는
    이수구분으로 판정하므로, 공학 범위에서 매칭된 행을 일반 기준 매칭 실패로 알리지 않는다.
    반대 방향(공학 범위 안내)과 모호(AMBIGUOUS_REASON) 안내는 그대로 둔다.
    """
    if program != "general":
        return notices
    return [
        n for n in notices if n.reason != UNMATCHED_REASON or n.index not in engineering_matched
    ]


def _merge_warnings(per_program: dict[str, list[str]]) -> list[str]:
    owners: dict[str, list[str]] = {}
    for program, warnings in per_program.items():
        for warning in warnings:
            if program not in owners.setdefault(warning, []):
                owners[warning].append(program)
    merged = []
    for warning, programs in owners.items():
        if len(programs) == len(per_program):
            merged.append(warning)
        else:
            labels = "·".join(_program_label(program) for program in programs)
            merged.append(f"({labels}프로그램 기준) {warning}")
    return merged


def evaluate(
    rule_bundle: dict,
    completed: Mapping[str, Sequence[EvaluationCourse]],
    thesis_passed: bool,
    topcit_taken: bool,
    include_planned: bool = False,
) -> EvaluationResult:
    """rule_bundle(`get_rule_bundle()` 반환값)과 이수과목으로 졸업요건을 판정한다.

    `completed`는 프로그램별 매칭 결과다({"engineering": [...], "general": [...]}). 매칭 범위와
    verified 대체 관계가 프로그램마다 달라서, 각 프로그램 결과는 자기 범위의 과목으로만
    판정한다. 공통 요건은 `program_results`의 첫 항목(학생이 요청한 프로그램)의 과목으로
    판정한다. `program_results`의 모든 프로그램 키가 있어야 한다.

    호출 계약: 완전히 같은 중복 행(PDF 중복·입력 실수)은 엔진이 구분하지 못한다. 호출자는
    매칭 모듈의 `duplicate_inputs`에 해당하는 행을 엔진에 넣기 전에 제외해야 한다
    (`evaluation_input.build_scope_inputs`가 한다).

    `include_planned`가 True면 성적이 없는 행(수강 예정)을 이수한 것으로 보는 시뮬레이션이다.
    결과의 `planned_included`가 True가 되고 `PLANNED_WARNING`이 경고 맨 앞에 붙는다.
    """
    programs = [row["program"] for row in rule_bundle["program_results"]]
    missing = [program for program in programs if program not in completed]
    if missing:
        raise ValueError(f"completed is missing programs: {', '.join(missing)}")
    by_program = {program: list(completed[program]) for program in programs}
    catalog = _catalog_credits(rule_bundle)
    matched_ids: dict[int, frozenset[int]] = {}
    for rows in by_program.values():
        for row in rows:
            if row.course_id is not None:
                ids = {row.course_id, *row.equivalent_course_ids}
                matched_ids[row.index] = matched_ids.get(row.index, frozenset()) | ids
    engineering_matched = frozenset(
        row.index for row in by_program.get("engineering", []) if row.course_id is not None
    )
    prepared = {
        program: _prepare(rows, catalog, include_planned, matched_ids)
        for program, rows in by_program.items()
    }

    inputs = {"thesis_passed": thesis_passed, "topcit_taken": topcit_taken}
    common_recognized = prepared[programs[0]].recognized
    common = [
        _evaluate_group(row, common_recognized)
        if "min_courses" in row
        else _evaluate_non_credit(row, inputs)
        for row in rule_bundle["common_requirements"]
    ]
    results = []
    for program in rule_bundle["program_results"]:
        item = prepared[program["program"]]
        result, category_warnings = _evaluate_program(program, item.recognized)
        results.append(result)
        item.warnings.extend(category_warnings)
        # 확인되지 않은 조건은 판정을 막지 않고 항상 경고로 알린다(2026-12-10 결정).
        item.warnings.extend(
            UNVERIFIED_NOTE_WARNING.format(note=note)
            for note in program.get("unverified_notes") or []
        )

    warnings = _merge_warnings({program: item.warnings for program, item in prepared.items()})
    if include_planned:
        warnings.insert(0, PLANNED_WARNING)
    statuses = [row.status for row in common] + [p.status for p in results]
    pending_data = list(rule_bundle.get("pending_data") or [])
    if not rule_bundle.get("data_complete", False):
        statuses.append(STATUS_PENDING)
        warnings.append(PENDING_DATA_REASON)

    return EvaluationResult(
        graduation_status=_combine(statuses),
        common_requirements=common,
        program_results=results,
        unmatched_courses=_merge_notices(
            {
                program: _scope_unmatched(program, item.unmatched, engineering_matched)
                for program, item in prepared.items()
            }
        ),
        excluded_courses=_merge_notices({p: item.excluded for p, item in prepared.items()}),
        pending_data=pending_data,
        warnings=warnings,
        planned_included=include_planned,
    )

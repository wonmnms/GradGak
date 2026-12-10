"""DB의 규칙을 백엔드에 제공한다. 졸업 판정 계산이나 API 응답 DTO는 아니다."""

from sqlalchemy import exists, select
from sqlalchemy.exc import MultipleResultsFound
from sqlalchemy.orm import Session

from app.models import (
    Course,
    CourseGroupRequirement,
    CourseGroupRequirementCourse,
    CourseNumber,
    GraduationRequirement,
    NonCreditRequirement,
    RequirementCategory,
    RequirementCategoryCourse,
)
from app.services.evaluation import category_pending_reason
from app.services.rule_errors import InvalidRuleDataError


class RuleScopeNotFound(LookupError):
    """요청한 입학년도·프로그램·세부전공의 졸업요건 범위 자체가 없다(데이터 결함이 아님)."""


def has_admission_year(session, admission_year) -> bool:
    """이 입학년도의 졸업요건 범위가 하나라도 있는지. 오류 응답 구분용이며 판정에 쓰지 않는다."""
    return session.scalar(
        select(exists().where(GraduationRequirement.admission_year == admission_year))
    )


def get_graduation_requirement(
    session: Session, admission_year: int, program: str, sub_major: str
) -> GraduationRequirement:
    try:
        requirement = session.execute(
            select(GraduationRequirement).filter_by(
                admission_year=admission_year, program=program, sub_major=sub_major
            )
        ).scalar_one_or_none()
    except MultipleResultsFound as exc:
        raise InvalidRuleDataError("Duplicate requirement scope") from exc
    if requirement is None:
        raise RuleScopeNotFound(f"No rule scope: {admission_year}/{program}/{sub_major}")
    return requirement


def get_rule_bundle(session, admission_year, program, sub_major):
    if program not in ("engineering", "general"):
        raise ValueError("Unsupported program")
    if sub_major not in ("software", "ai"):
        raise ValueError("Unsupported sub_major")
    programs = ("engineering", "general") if program == "engineering" else ("general",)
    program_results = []
    pending_data = []
    common = []
    common_group = None
    for selected_program in programs:
        requirement = get_graduation_requirement(
            session, admission_year, selected_program, sub_major
        )
        categories = session.scalars(
            select(RequirementCategory)
            .where(RequirementCategory.requirement_id == requirement.requirement_id)
            .order_by(RequirementCategory.category)
        ).all()
        groups = session.scalars(
            select(CourseGroupRequirement)
            .where(CourseGroupRequirement.requirement_id == requirement.requirement_id)
            .order_by(CourseGroupRequirement.group_code)
        ).all()
        category_codes = {row.category_id: row.category for row in categories}
        links: dict[int, list[RequirementCategoryCourse]] = {}
        for link in session.scalars(
            select(RequirementCategoryCourse)
            .where(RequirementCategoryCourse.category_id.in_(category_codes))
            .order_by(RequirementCategoryCourse.category_id, RequirementCategoryCourse.course_id)
        ):
            links.setdefault(link.category_id, []).append(link)
        link_course_ids = {link.course_id for rows in links.values() for link in rows}
        link_courses = {
            course.course_id: course
            for course in session.scalars(
                select(Course).where(Course.course_id.in_(link_course_ids))
            )
        }
        link_numbers: dict[int, list[str]] = {}
        for course_id, number in session.execute(
            select(CourseNumber.course_id, CourseNumber.course_number)
            .where(
                CourseNumber.course_id.in_(link_course_ids),
                CourseNumber.review_status == "verified",
            )
            .order_by(CourseNumber.course_number)
        ):
            link_numbers.setdefault(course_id, []).append(number)
        if any(
            row.parent_category_id is not None and row.parent_category_id not in category_codes
            for row in categories
        ):
            raise InvalidRuleDataError("Category parent is outside the selected requirement")
        program_groups = []
        if sub_major == "ai" and not any(
            group.group_code == "sub_major_required" for group in groups
        ):
            raise InvalidRuleDataError(f"Missing AI course group for {selected_program}")
        for group in groups:
            courses = session.scalars(
                select(Course)
                .join(CourseGroupRequirementCourse)
                .where(CourseGroupRequirementCourse.group_id == group.group_id)
                .order_by(Course.course_id)
            ).all()
            if len(courses) < group.min_courses:
                raise InvalidRuleDataError(f"Incomplete course group: {group.group_id}")
            item = {
                "code": group.group_code,
                "label": group.name,
                "min_courses": group.min_courses,
                "source_id": group.source_id,
                "courses": [
                    {
                        "course_id": course.course_id,
                        "course_code": course.course_code,
                        "name": course.name,
                        "credits": course.credits,
                        "source_id": course.source_id,
                    }
                    for course in courses
                ],
            }
            if group.group_code == "sub_major_required":
                if common_group is not None and common_group != item:
                    raise InvalidRuleDataError("Conflicting common course group across programs")
                common_group = item
            else:
                program_groups.append(item)
        program_results.append(
            {
                "program": selected_program,
                "requirement_id": requirement.requirement_id,
                "total_credits": requirement.total_credits,
                "unverified_notes": list(requirement.unverified_notes or []),
                "categories": [
                    {
                        "code": row.category,
                        "label": row.label,
                        "min_credits": row.min_credits,
                        "parent_code": category_codes.get(row.parent_category_id),
                        "note": row.note,
                        "count_method": row.count_method,
                        "classifications": row.classifications,
                        "allowed_course_credits": row.allowed_course_credits,
                        "pool_code": row.pool_code,
                        "pool_label": row.pool_label,
                        "pool_overflow": row.pool_overflow,
                        "include_courses": [
                            {
                                "course_id": link.course_id,
                                "name": link_courses[link.course_id].name,
                                "credits": link_courses[link.course_id].credits,
                                "course_numbers": link_numbers.get(link.course_id, []),
                                "counted_credits": None
                                if link.counted_credits is None
                                else float(link.counted_credits),
                            }
                            for link in links.get(row.category_id, [])
                            if link.relation == "include"
                        ],
                        "exclude_course_ids": [
                            link.course_id
                            for link in links.get(row.category_id, [])
                            if link.relation == "exclude"
                        ],
                    }
                    for row in categories
                ],
                "course_groups": program_groups,
            }
        )
        if not categories:
            # 영역 규칙이 하나도 없으면 학점 요건 데이터가 빠진 것이므로 완성으로 보지 않는다.
            pending_data.append(f"{selected_program}:categories")
        pending_data.extend(
            f"{selected_program}:{category['code']}"
            for category in program_results[-1]["categories"]
            if category_pending_reason(category) is not None
        )

    if sub_major == "ai":
        if common_group is None:
            raise InvalidRuleDataError("Missing AI common course group")
        common.append(common_group)
    non_credit = session.scalars(
        select(NonCreditRequirement)
        .filter_by(admission_year=admission_year, sub_major=sub_major)
        .order_by(NonCreditRequirement.code)
    ).all()
    if not {"thesis", "topcit"}.issubset({rule.code for rule in non_credit}):
        raise InvalidRuleDataError("Missing common non-credit rules")
    common.extend(
        {
            "code": rule.code,
            "label": rule.label,
            "input_field": rule.input_field,
            "expected_value": rule.expected_value,
            "source_id": rule.source_id,
        }
        for rule in non_credit
    )
    return {
        "admission_year": admission_year,
        "sub_major": sub_major,
        "program_results": program_results,
        "common_requirements": common,
        # 판정할 수 없는 영역(판정 방식 없음, 인정 과목 목록 없음)에서 파생한다.
        "data_complete": not pending_data,
        "pending_data": pending_data,
    }

"""과목 목록 API (수강 예정 과목 자동완성용). 판정 로직은 없다."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Course
from app.routers.evaluate import invalid_rule_data_error, unsupported_error
from app.schemas.evaluation import CatalogCourseItem, EvaluateErrorResponse
from app.schemas.transcripts import Year
from app.services.course_matching import CatalogValidationError
from app.services.rule_errors import InvalidRuleDataError
from app.services.rule_repository import RuleScopeNotFound, get_rule_bundle
from app.services.sql_course_catalog import SqlCourseCatalogRepository, from_catalog_id

router = APIRouter(tags=["courses"])


@router.get(
    "/courses",
    response_model=list[CatalogCourseItem],
    responses={
        400: {"model": EvaluateErrorResponse, "description": "지원하지 않는 입학년도·범위"},
        500: {"model": EvaluateErrorResponse, "description": "졸업요건 데이터 결함"},
    },
)
def list_courses(
    admission_year: Annotated[Year, Query()],
    program: Annotated[Literal["engineering", "general"], Query()],
    sub_major: Annotated[Literal["software", "ai"], Query()],
    session: Annotated[Session, Depends(get_db)],
) -> list[CatalogCourseItem]:
    """`/evaluate`가 매칭에 쓰는 범위별 과목 카탈로그를 과목명 순으로 돌려준다.

    공학을 고르면 `/evaluate`처럼 공학·일반 범위를 모두 읽고 과목 id로 중복을 없앤다.
    """
    try:
        rule_bundle = get_rule_bundle(session, admission_year, program, sub_major)
        catalog = {}
        for scope in rule_bundle["program_results"]:
            snapshot = SqlCourseCatalogRepository.load_for_requirement(
                session, requirement_id=scope["requirement_id"]
            )
            for course in snapshot.courses:
                catalog.setdefault(from_catalog_id(course.course_id), course)
    except RuleScopeNotFound as exc:
        raise unsupported_error(session, admission_year) from exc
    except (InvalidRuleDataError, CatalogValidationError) as exc:
        raise invalid_rule_data_error() from exc
    credits = dict(
        session.execute(
            select(Course.course_id, Course.credits).where(Course.course_id.in_(catalog))
        ).all()
    )
    items = [
        CatalogCourseItem(
            name=course.name,
            course_numbers=list(course.course_numbers),
            credits=credits.get(course_id),
        )
        for course_id, course in catalog.items()
    ]
    return sorted(items, key=lambda item: (item.name, item.course_numbers))

from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.graduation_requirement import GraduationRequirement


class RequirementCategory(Base):
    """영역별 최소 학점과 그 영역의 판정 방식.

    판정 방식(count_method)이 NULL이면 아직 정하지 않은 것이며 판정은 보류(pending)한다.
    - classification: 인정 이수행의 이수구분이 classifications에 있으면 학점을 센다.
    - course_list: requirement_category_courses의 include 과목만 센다.
    같은 pool_code를 가진 영역들은 한 결과로 합쳐 판정한다(docs/db-schema.md).
    """

    __tablename__ = "requirement_categories"

    __table_args__ = (
        UniqueConstraint(
            "requirement_id",
            "category",
            name="uq_requirement_category",
        ),
        CheckConstraint(
            "count_method IN ('classification', 'course_list')",
            name="ck_requirement_category_count_method",
        ),
    )

    category_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    requirement_id: Mapped[int] = mapped_column(
        ForeignKey("graduation_requirements.requirement_id"),
        nullable=False,
    )

    category: Mapped[str] = mapped_column(String(50), nullable=False)

    min_credits: Mapped[int] = mapped_column(Integer, nullable=False)

    note: Mapped[str | None] = mapped_column(Text, nullable=True)

    parent_category_id: Mapped[int | None] = mapped_column(
        ForeignKey("requirement_categories.category_id"), nullable=True
    )

    label: Mapped[str | None] = mapped_column(String(100), nullable=True)

    count_method: Mapped[str | None] = mapped_column(String(30), nullable=True)

    # classification 방식에서 학점을 세는 KLAS 이수구분 값 목록(예: ["전필", "전선"]).
    classifications: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    # 설정되면 학점이 이 목록에 있는 과목만 센다(예: [3, 4]).
    allowed_course_credits: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)

    pool_code: Mapped[str | None] = mapped_column(String(50), nullable=True)

    pool_label: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # 묶음 안에서 이 영역의 기여 학점을 min_credits로 제한하지 않는다(초과분이 묶음에 들어감).
    pool_overflow: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )

    graduation_requirement: Mapped["GraduationRequirement"] = relationship("GraduationRequirement")

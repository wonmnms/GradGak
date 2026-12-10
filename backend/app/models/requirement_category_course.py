from decimal import Decimal

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class RequirementCategoryCourse(Base):
    """영역과 과목의 연결.

    relation='include': course_list 방식 영역이 인정하는 과목.
    relation='exclude': classification 방식 영역에서 이수구분이 맞아도 세지 않는 과목.
    counted_credits: 이 과목이 이 영역에 기여하는 학점(예: 설계 학점). NULL이면 과목 학점.
    """

    __tablename__ = "requirement_category_courses"

    __table_args__ = (
        CheckConstraint(
            "relation IN ('include', 'exclude')",
            name="ck_requirement_category_course_relation",
        ),
        CheckConstraint(
            "counted_credits IS NULL OR counted_credits >= 0",
            name="ck_requirement_category_course_counted_credits",
        ),
    )

    category_id: Mapped[int] = mapped_column(
        ForeignKey("requirement_categories.category_id"),
        primary_key=True,
    )

    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.course_id"),
        primary_key=True,
    )

    relation: Mapped[str] = mapped_column(
        String(10), nullable=False, default="include", server_default="include"
    )

    counted_credits: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), nullable=True)

from sqlalchemy import JSON, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GraduationRequirement(Base):
    __tablename__ = "graduation_requirements"

    __table_args__ = (
        UniqueConstraint(
            "admission_year",
            "program",
            "sub_major",
            name="uq_graduation_requirements_scope",
        ),
    )

    requirement_id: Mapped[int] = mapped_column(Integer, primary_key=True)

    admission_year: Mapped[int] = mapped_column(Integer, nullable=False)

    program: Mapped[str] = mapped_column(String(20), nullable=False)

    sub_major: Mapped[str] = mapped_column(String(50), nullable=False)

    total_credits: Mapped[int] = mapped_column(Integer, nullable=False)

    # 판정에 반영하지 못한(확인할 수 없는) 조건 안내 문장 목록. 판정을 막지 않고 매 판정마다
    # 경고로 돌려준다(2026-12-10 결정, docs/data-verification.md).
    unverified_notes: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

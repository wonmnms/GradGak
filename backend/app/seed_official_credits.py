"""원본 대조가 끝난 2024학번 학점표만 적재한다. 전체 졸업규칙은 아니다."""

from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.models import (
    GraduationRequirement,
    RequirementCategory,
    RequirementSource,
    SourceDocument,
)

SOURCE_URL = (
    "https://cs.kw.ac.kr/program/requirement.php?"
    "admin_mode=read&make=&no=2975&page=1&search=&site_type=3"
)
REVIEW_DATE = date(2026, 10, 31)
CREDIT_RULES = {
    "engineering": (
        ("required_general", 1, "필수교양. 대상 과목 및 면제 조건은 별도 확인 필요."),
        ("balanced_general", 30, "균형교양. 영역·과목 수 세부 조건은 별도 확인 필요."),
        ("basic_math_science", 12, "수리와자연·기초교양. 수학·과학별 하위 조건 별도 확인."),
        ("engineering_subject", 60, "공학주제. 설계 12학점을 포함한다."),
        ("engineering_design", 12, "공학주제 60학점의 부분집합. 별도 학점으로 더하지 않는다."),
    ),
    "general": (
        ("required_general", 1, "필수교양. 대상 과목 및 면제 조건은 별도 확인 필요."),
        ("balanced_general", 30, "균형교양. 영역·과목 수 세부 조건은 별도 확인 필요."),
        ("major", 60, "단일전공 기준. 프로그램별 과목 인정 목록은 별도 확인 필요."),
    ),
}


# 영역별 판정 방식 설정 (#53). 원본에서 추출한 사실이 아니라 2026-11-27 원용의 팀 결정이다
# (docs/data-verification.md 「영역별 판정 방식 설정」). 실제 과목 목록·제외 과목은 넣지 않는다.
GENERAL_EDUCATION_POOL = {"pool_code": "general_education", "pool_label": "교양"}
CATEGORY_METHODS = {
    # 필수교양은 1학점 교필 과목(광운인되기)만, 묶음 안에서 최대 1학점까지 센다(2026-12-10 결정).
    "required_general": {
        "label": "필수교양",
        "count_method": "classification",
        "classifications": ["교필"],
        "allowed_course_credits": [1],
        **GENERAL_EDUCATION_POOL,
    },
    # 균형교양은 30을 넘는 학점도 묶음(31)에 넣는다(필수교양 폐지분을 균형교양으로 채움).
    "balanced_general": {
        "label": "균형교양",
        "count_method": "classification",
        "classifications": ["교선"],
        "allowed_course_credits": [3, 4],
        "pool_overflow": True,
        **GENERAL_EDUCATION_POOL,
    },
    "major": {
        "label": "전공",
        "count_method": "classification",
        "classifications": ["전필", "전선"],
    },
    # 인정 과목 목록은 데이터 PR(#12·#13)에서 넣는다. 그 전까지 판정 보류.
    "basic_math_science": {"label": "수리와자연(기초교양)", "count_method": "course_list"},
    "engineering_subject": {"label": "공학주제", "count_method": "course_list"},
    "engineering_design": {"label": "설계", "count_method": "course_list"},
}


# 판정 방식 컬럼과 미설정 상태의 값. values에 없는 컬럼은 미설정 값이어야 한다.
METHOD_COLUMN_DEFAULTS = {
    "label": None,
    "count_method": None,
    "classifications": None,
    "allowed_course_credits": None,
    "pool_code": None,
    "pool_label": None,
    "pool_overflow": False,
}


def ensure_category_method(category, values):
    """판정 방식 컬럼만 채운다. 미설정이면 넣고, 같으면 두고, 다르면 중단한다.

    모든 판정 방식 컬럼을 확인한다. values에 없는 컬럼은 미설정 값을 기대한다.
    """
    unknown = set(values) - set(METHOD_COLUMN_DEFAULTS)
    if unknown:
        raise ValueError(f"Unknown method columns: {sorted(unknown)}")
    for name, default in METHOD_COLUMN_DEFAULTS.items():
        expected = values.get(name, default)
        current = getattr(category, name)
        if current == expected:
            continue
        if current == default:
            setattr(category, name, expected)
        else:
            raise ValueError(
                f"Existing RequirementCategory method conflicts at {category.category}: {name}"
            )


# 성적표 PDF로 확인할 수 없어 판정에 반영하지 못한 조건 (2026-12-10 결정). 판정을 막지 않고
# 매 판정마다 경고로 돌려준다(docs/data-verification.md 「확인되지 않은 조건의 처리」).
# 판정 범위는 일반 신입학 기준이다(원용 결정, 2026-12-10).
ADMISSION_SCOPE_NOTE = (
    "일반 신입학 기준으로 판정했습니다. 편입·특별전형(만학도·외국인·재직자·체육특기자 등)의 "
    "교양필수 면제는 반영하지 않습니다."
)
UNVERIFIED_NOTES = {
    "engineering": [ADMISSION_SCOPE_NOTE],
    "general": [ADMISSION_SCOPE_NOTE],
}


def ensure_unverified_notes(requirement, notes):
    """미확인 조건 안내를 채운다. 비어 있으면 넣고, 같으면 두고, 다르면 중단한다."""
    if requirement.unverified_notes is None:
        requirement.unverified_notes = list(notes)
    elif requirement.unverified_notes != list(notes):
        raise ValueError(
            f"Existing GraduationRequirement unverified_notes conflicts at "
            f"{requirement.program}/{requirement.sub_major}"
        )


def ensure_record(session, model, keys, values):
    """동일 레코드는 재사용하고 값이 다르면 중단한다. 기존 값은 변경하지 않는다."""
    record = session.execute(select(model).filter_by(**keys)).scalar_one_or_none()
    if record is None:
        record = model(**keys, **values)
        session.add(record)
        session.flush()
        return record

    for name, expected in values.items():
        if getattr(record, name) != expected:
            raise ValueError(f"Existing {model.__name__} conflicts at {keys}: {name}")
    return record


def seed_verified_credit_rules(session):
    source = ensure_record(
        session,
        SourceDocument,
        {"url": SOURCE_URL, "retrieved_on": REVIEW_DATE},
        {
            "title": "공학/일반 졸업이수요건 안내(2026ver)",
            "note": "2024학번 학점표만 김남주 원본 대조 완료. 전체 규칙 검증 완료가 아님.",
        },
    )
    requirements = []
    for program, categories in CREDIT_RULES.items():
        for sub_major in ("software", "ai"):
            requirement = ensure_record(
                session,
                GraduationRequirement,
                {"admission_year": 2024, "program": program, "sub_major": sub_major},
                {"total_credits": 133},
            )
            ensure_unverified_notes(requirement, UNVERIFIED_NOTES[program])
            requirements.append(requirement)
            for category, credits, note in categories:
                row = ensure_record(
                    session,
                    RequirementCategory,
                    {"requirement_id": requirement.requirement_id, "category": category},
                    {"min_credits": credits, "note": note},
                )
                ensure_category_method(row, CATEGORY_METHODS[category])
            ensure_record(
                session,
                RequirementSource,
                {"requirement_id": requirement.requirement_id, "source_id": source.source_id},
                {
                    "locator": f"{'공학' if program == 'engineering' else '일반'}프로그램 / "
                    "2024학번 입학자 행 (일반은 단일전공 기준)",
                    "review_status": "verified",
                    "reviewer": "김남주",
                    "reviewed_on": REVIEW_DATE,
                    "note": "검증 범위는 총학점·이번에 입력한 영역별 학점 값만 해당. "
                    "공학 선택 시 일반 요건도 별도 적용해야 함. 필수과목, 공통 요건, "
                    "과목 인정 목록 및 교양 세부 조건은 별도 검증·구현 필요. "
                    "일반프로그램의 기초교양 별도 기준은 입력하지 않음.",
                },
            )
    return requirements


def main():
    with SessionLocal.begin() as session:
        seed_verified_credit_rules(session)
    print("Verified 2024 credit-table values saved (partial rule set).")

    with SessionLocal() as session:
        rows = session.execute(
            select(
                GraduationRequirement.program,
                GraduationRequirement.sub_major,
                GraduationRequirement.total_credits,
                RequirementCategory.category,
                RequirementCategory.min_credits,
            )
            .join(RequirementCategory)
            .where(
                GraduationRequirement.admission_year == 2024,
                GraduationRequirement.program.in_(CREDIT_RULES),
                GraduationRequirement.sub_major.in_(("software", "ai")),
            )
            .order_by(
                GraduationRequirement.program,
                GraduationRequirement.sub_major,
                RequirementCategory.category,
            )
        )
        for row in rows:
            print(tuple(row))


if __name__ == "__main__":
    main()

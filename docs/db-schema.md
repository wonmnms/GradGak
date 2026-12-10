# DB 스키마와 백엔드 조회 계약

## 관계도

```mermaid
erDiagram
    graduation_requirements ||--o{ requirement_categories : contains
    requirement_categories ||--o{ requirement_category_courses : maps
    requirement_categories o|--o{ requirement_categories : contains_subcondition
    courses ||--o{ requirement_category_courses : belongs
    graduation_requirements ||--o{ course_group_requirements : requires
    course_group_requirements ||--o{ course_group_requirement_courses : maps
    courses ||--o{ course_group_requirement_courses : belongs
    courses ||--o{ course_aliases : named
    courses ||--o{ course_numbers : recognized_by
    source_documents ||--o{ course_numbers : supports
    graduation_requirements ||--o{ course_equivalences : scopes
    courses ||--o{ course_equivalences : completed_or_recognized
    graduation_requirements ||--o{ requirement_sources : evidenced
    source_documents ||--o{ requirement_sources : supports
    source_documents o|--o{ course_aliases : supports
    source_documents o|--o{ course_equivalences : supports
    source_documents o|--o{ courses : documents
    source_documents o|--o{ course_group_requirements : documents
    source_documents ||--o{ non_credit_requirements : supports
```

`course_equivalences`는 실제 이수 과목과 인정 대상 과목이라는 두 외래키로 courses에 연결한다.
방향성을 가지며 졸업요건 범위별로 적용한다. 같은 규칙을 역방향으로 자동 생성하지 않는다.
`non_credit_requirements`는 입학년도·세부전공으로 적용하며 프로그램별로 중복 저장하지 않는다.
학생 계정·PDF 원본·학생 개인의 이수내역은 이 스키마에 저장하지 않는다.

## 조회 계약

백엔드는 `app.services.rule_repository.get_rule_bundle(session, admission_year, program, sub_major)`를
사용할 수 있다. 세션 수명은 호출자가 관리한다. program은 engineering/general,
sub_major는 software/ai를 사용하여 기존 API 명세의 공통 값과 맞춘다.

- 공학 선택: 공학·일반 규칙을 이 순서로 반환한다.
- 일반 선택: 일반 규칙만 반환한다.
- 인공지능 세부전공필수 그룹과 졸업논문·TOPCIT는 공통 목록에 한 번만 반환한다.
- 없는 학번이나 필수 규칙은 LookupError로 알린다. 다른 학번의 규칙을 대신 쓰지 않는다.
- 잘못된 프로그램·세부전공 값은 ValueError로 알린다.
- 공통 과목 그룹이 프로그램별로 다르면 LookupError로 알린다.
- 미확인 학수번호는 null을 유지하며, 과목 후보를 임의로 확정하지 않는다.
- 과목 매칭용 번호는 `course_numbers`([과목번호](#과목번호))에 있고, 이 조회 결과의 `course_code`와 무관하다.

이 결과는 DB 조회 계약이다. API 응답 변환·학점 합산·이수과목 판정은 별도 백엔드 로직이다.
총학점, 공학주제 및 설계는 중첩되는 요건이다. 영역별 요구량을 전부 합산하지 않는다.
parent_category_id는 수학·과학과 기초교양, 설계와 공학주제의 포함 관계를 저장한다.
시드와 조회 코드는 같은 졸업요건 범위 내의 부모만 허용한다.
미확인 과목 학점은 null을 유지한다. 0으로 바꾸거나 학점 충족으로 처리하지 않는다.
`pending_data`는 판정할 수 없는 영역(판정 방식 NULL, 또는 include 과목이 없는 `course_list`)에서
파생하며 `프로그램:영역코드` 형식이다. 영역이 하나도 없는 프로그램은 `프로그램:categories`가 들어간다. `data_complete`는 `pending_data`가 비어 있을 때만 true다.
영역 판정 방식 외의 데이터 미완성(제외 과목 목록 누락 등)은 여기에 드러나지 않으므로
조회 성공을 최종 졸업 판정 가능 상태로 해석하지 않는다.

공식 자료 출처와 검증 범위는 [데이터 검증 기록](data-verification.md),
실행 방법은 [DB 개발 가이드](db-setup.md)를 따른다.


별칭·대체 인정은 source_id로 출처를 연결한다. NULL은 근거 미확인이며 공식 인정에 사용하지 않는다.
과목 시드는 학과+과목명으로 후보를 찾는 공통 함수를 사용한다. 출처는 식별 키가 아니다.
캡스톤 택1 그룹은 공학프로그램 졸업요건에만 연결한다. 일반프로그램의 캡스톤설계 심사는
공통 비학점 요건 thesis로 다루며, 근거는 일반 졸업요건의 requirement_sources(이수내규)에 남긴다.
상세는 [데이터 검증 기록](data-verification.md)의 「캡스톤 적용 범위 재검토」 절을 따른다.

## 확인되지 않은 조건

`graduation_requirements.unverified_notes`(JSON 문자열 목록, NULL 허용)는 판정에 반영하지 못한 조건 안내다.
조회 결과 각 프로그램의 `unverified_notes`로 반환하고, 판정 엔진은 판정을 막지 않고 항목마다 경고를 붙인다.
정책은 [데이터 검증 기록](data-verification.md)의 「확인되지 않은 조건의 처리」를 따른다.

## 영역별 판정 방식

영역 판정 규칙은 데이터로 두고 판정 엔진(`services/evaluation.py`)은 규칙 묶음만 읽는다. 결과 형식은 [API 명세](api-spec.md)의 `categories`를 따른다.

`requirement_categories`

| 컬럼 | 설명 |
| --- | --- |
| `label` | 화면 표시 이름(한국어). NULL이면 `category` 코드를 쓴다 |
| `count_method` | `classification`(이수구분 합산) \| `course_list`(인정 과목 목록). NULL이면 판정 방식 미정 → 보류 |
| `classifications` | JSON 문자열 목록. `classification`에서 학점을 세는 KLAS 이수구분 값(앞뒤 공백 제거 후 비교) |
| `allowed_course_credits` | JSON 숫자 목록. 설정되면 학점이 목록에 있는 과목만 센다(예: 균형교양 `[3, 4]`) |
| `pool_code`, `pool_label` | 같은 졸업요건에서 `pool_code`가 같은 영역은 결과 하나로 합친다. 요구 학점은 구성 영역 `min_credits` 합계, 한 행은 묶음 안에서 한 번만 센다. 구성 영역의 `pool_label`은 같아야 한다 |
| `pool_overflow` | NOT NULL, 기본 false. 묶음 안에서 각 영역의 기여 학점은 자기 `min_credits`까지만 인정하고, true인 영역만 초과분을 묶음에 넣는다 |

`requirement_category_courses`

| 컬럼 | 설명 |
| --- | --- |
| `relation` | `include`(기본): `course_list`의 인정 과목. `exclude`: `classification`에서 이수구분이 맞아도 세지 않는 과목 |
| `counted_credits` | 이 과목이 이 영역에 기여하는 학점(예: 3학점 과목의 설계 1학점). NULL이면 과목의 판정 학점 |

- `classification`: 인정 행 중 이수구분이 목록에 있고, 학점 조건을 통과하고, 원래 과목과 verified 대체 대상이 모두 `exclude` 과목이 아닌 행의 학점 합. 매칭 실패·모호 행은 이수구분만 맞으면 세고(제외 목록 확인 불가), 제외 과목이 있는 영역이면 경고한다.
- 영역 합계는 소수 둘째 자리로 반올림한 뒤 요구 학점과 비교한다.
- `course_list`: `include` 과목(또는 verified 대체 대상)을 이수한 행의 학점 합. 인정 과목 하나는 행 하나만 채운다. `include` 행이 없으면 보류.
- 하위 영역(`parent_category_id`)은 자기 방식으로 따로 판정하고 부모에 더하지 않는다.
- 두 relation의 과목 모두 과목 카탈로그 스냅샷에 포함되어 매칭된다.

## 과목번호

`course_numbers`는 과목이 인정하는 4자리 과목번호를 과목당 여러 개 저장한다. KLAS 학정번호
`학과코드-난이도-과목번호-분반`(예: `I030-1-0019-02`)의 가운데 4자리이며 매칭 방식은 [과목 매칭](course-matching.md)을 따른다.

| 컬럼 | 설명 |
| --- | --- |
| `course_number_id` | PK |
| `course_id` | `courses` FK |
| `course_number` | 영숫자 4자리(CHECK `^[0-9A-Za-z]{4}$`), 앞자리 0 보존, 대소문자 구분, 테이블 전체에서 UNIQUE |
| `source_id` | `source_documents` FK, NOT NULL |
| `review_status` | `pending`(기본)·`verified`·`needs_clarification`·`rejected` |
| `reviewer`, `reviewed_on`, `note` | `verified`이면 확인자·확인일 필수(`requirement_sources`와 같은 규칙) |

- 같은 번호가 두 과목에 걸리면 매칭이 모호해지므로 번호는 전체에서 UNIQUE다. pending·rejected 행도 번호를 점유하므로
  충돌은 입력 시점에 드러난다. 실제 자료에서 한 번호가 정당하게 둘 이상의 과목에 걸리는 것이 확인되면 그때 제약을 바꾼다.
- 카탈로그 스냅샷에는 `verified` 번호만 싣는다. `SourceDocument` 연결만으로 검증된 것으로 보지 않는다.
- `courses.course_code`(과목당 1개, UNIQUE)는 매칭에 쓰지 않는다. 한 과목의 여러 번호와 학과코드·분반 차이를 담을 수 없고
  검증 기록도 없다. 시드·조회 계약(`rule_repository`의 `course_code`)이 쓰고 있어 컬럼은 유지하며, 새 번호는 `course_numbers`에만 넣는다.
- 학과코드로 인정 범위를 제한하지 않는다.

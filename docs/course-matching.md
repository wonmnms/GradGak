# 과목 매칭 서비스 (#16)

## 구현 범위

검증된 카탈로그 스냅샷을 입력받는 독립 서비스다. PDF 파서의 `app.schemas.transcripts.Course`를 입력 DTO로 사용한다.
새 HTTP 엔드포인트를 추가하거나 `/transcripts/parse` 응답과 `/evaluate` 명세를 변경하지 않는다.
매칭은 입력 과목의 정체성을 카탈로그와 연결하고 확인된 관계 후보를 전달하는 단계다. 학점 인정·중복 학점 제외·요건 충족을 판정하지 않는다.

## 입력 경계

`app/schemas/course_matching.py`의 다음 클래스는 **ORM 모델이 아닌 매칭용 DTO**다.
DB 테이블명·컬럼·식별자 타입을 확정하는 의미가 아니다.

| DTO | 의미 |
| --- | --- |
| `CatalogCourse` | `course_id`, 검증된 인정 과목번호 목록 `course_numbers`(4자리 영숫자, 없으면 빈 목록), 현재 과목명 `name`만 있는 정체성 자료 |
| `CourseAlias` | 확인된 과거 과목명 `name` → `course_id`와 `source_document` |
| `CourseEquivalence` | 명시적인 `source_course_id` → `target_course_id` 관계와 `source_document` |
| `CourseCatalogSnapshot` | 과목·별칭·대체/인정 관계를 한 번에 읽은 카탈로그 |

`course_id`는 어댑터가 주는 불투명한 문자열 키다. ORM 정의는 `app/models/`와 [DB 스키마](db-schema.md)를 기준으로 하며 DTO가 테이블을 정의하지 않는다.
다음은 DB 어댑터(아래 [DB 어댑터](#db-어댑터))가 명시적으로 변환하는 경계다. 매칭 서비스 자체에는 SQLAlchemy 조회가 없다.

| ORM 필드 | 매칭 DTO로 변환할 값 |
| --- | --- |
| `Course.course_id` (정수) | 문자열 `course_id`; 과목·별칭·관계 전체에서 동일한 변환 규칙 사용 |
| `CourseAlias.alias_name` | `CourseAlias.name` |
| `CourseEquivalence.completed_course_id` | `source_course_id` |
| `CourseEquivalence.recognized_course_id` | `target_course_id` |
| 관계의 `source_id` | 출처와 검증 여부를 확인한 뒤 `source_document`로 표현 |

`CourseCatalogRepository.load_snapshot(admission_year: int)`은 DB 연동 지점이다.
호출자가 입학년도를 명시하고, 저장소는 해당 입학년도에 적용되는 검증된 카탈로그만 반환해야 한다.
입학년도를 과목의 수강 연도에서 추정하거나 기본 학번으로 대체하지 않는다. PDF의 입학년도가 `null`이면 호출 전에 검수 입력을 받아야 한다.

ORM의 `CourseEquivalence.requirement_id`는 DTO에 없으므로 어댑터에서 졸업요건의 입학년도·프로그램·세부전공 범위를 제한한 뒤 변환해야 한다.
입학년도만으로 프로그램·세부전공이 정해지지는 않는다. 추가 문맥의 전달 방식과 적용 범위는 DB 담당자와 어댑터 계약에서 합의해야 하며 임의 기본값을 두지 않는다.
`SourceDocument` 연결 자체를 원본 대조 완료로 간주하지 않는다. `RequirementSource`의 검증 기록과 관계 근거를 소비하는 방식도 함께 확인해야 한다.
조회 실패는 그대로 전파하며 과목 매칭 실패로 위장하지 않는다.

가상 데이터는 테스트에만 있다. 실제 과목·별칭·대체 관계는 #12에서 원본 대조와 근거 기록을 완료한 자료만 연결해야 한다.

## 매칭 정책

1. 입력 학정번호(`Course.course_code`)가 있으면 앞뒤 공백을 제거하고 `학과코드(4)-난이도(1)-과목번호(4)-분반(2)`
   형식(각 칸 영숫자, 예: `I030-1-0019-02`)에서 가운데 4자리 과목번호를 뽑아 카탈로그의 인정 과목번호와 정확히 비교한다.
   시간표는 같은 과목이 `0000-1-0019-xx`처럼 학과코드가 다를 수 있어 학과코드·난이도·분반은 비교하지 않는다.
   대소문자·선행 0을 바꾸지 않는다(`0019`와 `19`는 다르다). 학정번호 전체는 입력 그대로 보존하며 결과의 `original`에 남는다.
   한 과목에 인정 번호가 여러 개일 수 있다(예: 구·신 번호).
2. 학정번호가 없을 때만 과목명과 별칭을 조회한다. 학정번호가 있지만 형식이 다르거나(4자리만 입력된 경우 포함)
   번호를 찾지 못한 경우 이름으로 몰래 대체하지 않고, 형식이 다른 값을 과목번호로 추측하지도 않는다.
   두 경우 모두 `unmatched`이며 `lookup`은 `course_number`, `reason`이 형식 불일치와 번호 미발견을 구분한다.
3. 이름 비교는 Unicode NFC, 대소문자 접기(casefold), 모든 공백 제거만 적용한다. 구두점·숫자는 보존한다.
4. 유사도·오타 교정·부분 문자열·로마 숫자 치환으로 추측하지 않는다.
5. 현재 이름과 별칭은 같은 후보 집합에 넣는다. 서로 다른 Course ID가 둘 이상이면 모호함으로 반환한다.
6. 같은 ID를 가리키는 중복 별칭은 후보를 중복 생성하지 않으며 근거 목록은 보존한다.
7. 학점·성적·이수구분을 이용해 모호한 과목을 임의 선택하지 않는다.

예를 들어 공백 차이는 같은 이름으로 조회할 수 있지만 `가상실습1`/`가상실습2`, `가상C`/`가상C++`는 구분한다.
서로 다른 과목의 정규화된 이름이 같으면 첫 번째 행을 택하지 않고 모든 후보를 반환한다.
같은 과목번호가 스냅샷의 둘 이상의 과목에 있어도 마찬가지로 `ambiguous`다. DB는 번호를 전체에서 유일하게 저장하므로 어댑터로는 발생하지 않는 방어 경로다.
학과코드로 인정 범위를 제한하지는 않는다(별도 이슈).

## 결과와 중복

`match_courses(courses, snapshot)`은 다음 그룹을 가진 `CourseMatchingResult`를 반환한다.

| 필드 | 의미 |
| --- | --- |
| `matched` | 후보가 정확히 하나인 행과 연결된 `matched_course` |
| `unmatched` | 후보를 찾지 못한 행; 원본과 이유 유지 |
| `ambiguous` | 후보가 둘 이상인 행; 모든 후보와 근거 유지 |
| `duplicate_inputs` | 8개 입력 필드가 완전히 같은 행의 `index`와 최초 `duplicate_of` |
| `repeated_matches` | 여러 입력 행이 같은 Course ID에 연결된 경우의 전체 인덱스 |

각 행은 원본 `original`, 입력 위치 `index`, 조회 기준 `lookup`, 안전한 안내 `reason`을 가진다.
`ordered_results` 속성은 세 결과 그룹을 원래 순서대로 합쳐 모든 입력을 정확히 한 번씩 돌려준다.
정확히 중복된 입력도 버리지 않고 원래 그룹과 `duplicate_inputs`에 함께 표시한다.
학기가 다르거나 성적·재수강 표시가 다른 이력은 단순 중복 입력으로 판단하지 않는다.
`repeated_matches`는 검수용 정보이며 오류·재수강 판정이나 학점 제외 지시가 아니다.

F·NP·빈 성적·`(삭제)` 성적도 매칭 대상에서 제거하지 않는다. 입력과 카탈로그를 변경하거나 결과를 파일·DB에 저장하지 않는다.

## 별칭과 대체/인정 관계

별칭은 이전 이름에서 실제 과목을 찾는 데 사용한다. 별칭과 현재 이름이 서로 다른 과목을 가리키면 모호함이다.
대체/인정 관계는 정체성 매칭 후 `equivalence_candidates`에 **관계 후보 정보**로 제공한다.
실제로 수강한 원래 Course를 대체 Course로 바꾸거나, 두 Course의 정체성을 합치지 않는다.

- 제공된 방향의 직접 관계 1단계만 사용한다. 역방향·양방향·전이를 자동 생성하지 않는다.
- 같은 관계가 여러 근거로 제공되면 대상은 하나로 묶고 근거는 유지한다.
- 모호한 과목은 정체성이 확정되지 않았으므로 대체/인정 대상을 선택하지 않는다.
- 관계 후보를 반환했다고 학점이 인정되거나 특정 졸업요건을 충족한 것은 아니다.

카탈로그 Course ID 중복, 존재하지 않는 Course를 참조하는 별칭·관계, 자기 자신을 가리키는 대체 관계는 `CatalogValidationError`다.
같은 과목번호·이름을 가진 서로 다른 ID는 데이터 오류로 무시하지 않고 매칭의 모호함으로 다룬다.

## 호출 예시

아래는 실제 교육과정이 아닌 서비스 사용법을 위한 가상 데이터다.

```python
from app.schemas.course_matching import CatalogCourse, CourseAlias, CourseCatalogSnapshot
from app.schemas.transcripts import Course
from app.services.course_matching import match_courses

catalog = CourseCatalogSnapshot(
    courses=[CatalogCourse(course_id="fake-a", course_numbers=["Z101"], name="가상새과목")],
    aliases=[CourseAlias(name="가상옛과목", course_id="fake-a", source_document="synthetic://example")],
)
inputs = [Course(year=2031, term="1", name="가상옛과목", category="전선", credits=3,
                 grade="B0", is_retake=False)]
result = match_courses(inputs, catalog)
assert result.matched[0].matched_course.course_id == "fake-a"
```

DB 연동 후에는 `match_courses_from_repository(inputs, repository, admission_year=2024)`처럼
수강 연도와 구분한 입학년도를 명시해 요청당 스냅샷을 한 번 읽는다. 위 예시의 수강 연도는 2031이지만 입학년도는 별도 입력이다.

## DB 어댑터

`app/services/sql_course_catalog.py`의 `SqlCourseCatalogRepository`가 `CourseCatalogRepository`를 구현한다.
매칭 서비스가 DB에 의존하지 않도록 `course_catalog.py`와 별도 모듈에 둔다.

```python
repo = SqlCourseCatalogRepository(session, program="general", sub_major="software")
result = match_courses_from_repository(inputs, repo, admission_year=2024)
```

- `program`·`sub_major`는 키워드 필수 인자이며 기본값이 없다. 세션 수명은 호출자가 관리한다.
- 인스턴스 하나는 `GraduationRequirement` 하나(입학년도·프로그램·세부전공)만 읽는다. 범위가 없으면 `LookupError`이며 다른 학번·프로그램으로 대체하지 않는다.
- `/evaluate`는 규칙 번들에서 조회한 프로그램별 `requirement_id`로 스냅샷을 읽는다. 공학 판정은 공학·일반 스냅샷을 각각 사용하고, 일반 판정은 일반 스냅샷만 사용한다.
  DTO에 `requirement_id`가 없어 두 범위를 한 스냅샷에 합치면 한 프로그램에만 적용되는 대체 관계가 다른 프로그램 판정에 섞이기 때문이다.
- 과목번호: `course_numbers` 테이블에서 `review_status='verified'`인 번호만 스냅샷 과목의 `course_numbers`에 싣는다. 번호는 과목 단위 사실이라 요건 범위가 아닌 번호 자체의 검증 기록(확인자·확인일)을 기준으로 하며, 스냅샷에 포함된 과목의 번호만 읽는다. pending·needs_clarification·rejected는 제외한다. 기존 `Course.course_code`는 매칭에 쓰지 않는다([DB 스키마](db-schema.md#과목번호)).
- 과목: Course에는 입학년도가 없으므로 해당 요건의 영역(`requirement_category_courses`)·과목 그룹(`course_group_requirement_courses`)에 연결된 과목과, 포함된 대체 관계의 양쪽 과목만 넣는다.
- 별칭·대체 관계: `source_id`가 해당 요건의 `RequirementSource`에서 `review_status='verified'`인 출처일 때만 넣는다.
  NULL 출처, 검증 기록이 없는 출처, pending·needs_clarification·rejected, 다른 요건 범위에서만 검증된 출처는 제외한다.
  대체 관계는 `requirement_id`가 해당 요건인 것만, 별칭은 스냅샷 과목을 가리키는 것만 넣는다.
- `source_document`에는 `SourceDocument.url`을 넣는다. DB 오류는 그대로 전파한다.

## 검증과 DB 연동 후속 작업

공개 테스트는 가상 Course 데이터만 사용한다. 실제 과목번호 시드는 이 작업 범위가 아니며 별도 데이터 PR에서 원본 대조 후 넣는다. 학수번호가 없는 KLAS 입력 조건을 재현한 다수 행 이름 매칭도 검증하며, 실제 이수내역이나 교육과정은 테스트에 넣지 않는다.
실제 KLAS 과목을 실제 교육과정과 매칭하는 통합 검증은 검증된 과목 데이터와 DB 어댑터를 연결한 후 별도로 필요하다.

1. #11의 ORM과 DTO 사이 식별자 변환·별칭 필드·방향성·근거 표현을 DB 담당자와 합의
2. #12의 과목·과거 이름·대체/인정 관계 원본 대조와 `source_document` 검증
3. 명시적 입학년도와 교육과정·학과·프로그램·세부전공별 범위를 반영하는 저장소 어댑터 구현: 완료, [DB 어댑터](#db-어댑터) 참고
4. 관계의 방향·유효 기간·인정 범위 및 양방향/전이 허용 여부 확인
5. #18의 `/evaluate`에서 미매칭·모호함·중복 정보를 소비하는 방식 합의
6. 실자료 기반 통합 테스트와 DB 실패 처리 확인

`/evaluate`의 기존 `unmatched_courses[{index,name,reason}]`에는 매칭 결과를 어댑터에서 변환해 연결할 수 있으나, 이 작업에서 HTTP 응답 계약을 임의로 확장하지 않는다.

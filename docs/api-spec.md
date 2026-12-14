# API 명세

> 이 문서는 MVP(Phase 1) 백엔드 API의 **요청/응답 형식**을 다룬다. 프론트(#22 mock 포함)와 백엔드(#15, #18)는 이 문서를 기준으로 구현하고, 구현 후에는 FastAPI 자동 문서(`/docs`)가 실제 동작 기준이 되며, 구현 중 형식이 바뀌면 이 문서도 같이 갱신한다.

## 공통

- Base URL (로컬): `http://localhost:8000`
- Base URL (배포): `https://gradgak-api.onrender.com` — 배포 구성은 [README 배포](../README.md#배포-render--neon) 참고
- 로그인 없음. 서버는 사용자 이수내역을 저장하지 않는다 — 업로드한 PDF와 요청 데이터는 응답 후 폐기
- 요청/응답 본문은 JSON (`/transcripts/parse` 요청만 `multipart/form-data`)
- 필드명은 `snake_case`

### 공통 값

| 이름 | 값 | 비고 |
| --- | --- | --- |
| `program` | `"engineering"` \| `"general"` | 공학 / 일반 |
| `sub_major` | `"software"` \| `"ai"` | 소프트웨어전공 / 인공지능전공 |
| `status` | `"met"` \| `"unmet"` \| `"pending"` | 충족 / 미충족 / 판정 보류(규칙 데이터 미완성) |
| `term` | `"1"` \| `"2"` \| `"summer"` \| `"winter"` | 1학기 / 2학기 / 여름 / 겨울 계절학기 |

### 이수과목 (`Course`)

`/transcripts/parse` 응답과 `/evaluate` 요청에서 같은 형식을 쓴다. 사용자가 검수 화면에서 수정·추가한 과목도 이 형식으로 보낸다.

```json
{
  "year": 2024,
  "term": "1",
  "course_code": "(학수번호)",
  "name": "리눅스활용실습",
  "category": "전필",
  "credits": 3,
  "grade": "A0",
  "is_retake": false
}
```

| 필드 | 타입 | 설명 |
| --- | --- | --- |
| `year` | int | 수강 연도 (예: `2024`. 학년이 아님) |
| `term` | string | 위 `term` 값 |
| `course_code` | string \| null | 학수번호(학정번호). 형식은 `학과코드(4)-난이도(1)-과목번호(4)-분반(2)`(예: `I030-1-0019-02`)이며 가운데 과목번호 4자리로 매칭한다. 형식이 다르거나 번호를 찾지 못하면 이름으로 대체하지 않고 미매칭으로 처리한다. PDF에서 못 읽었거나 사용자가 직접 추가한 과목은 `null` |
| `name` | string | 과목명 (PDF 표기 그대로) |
| `category` | string | 이수구분 (PDF 표기 그대로, 예: `전필`, `전선`) |
| `credits` | number | 학점 |
| `grade` | string \| null | 성적 (PDF 표기 그대로, 예: `A+`, `P`, `F`, `C+(삭제)`). PDF에서 성적이 빈 칸이면 `null`이며 수강 중·성적 미확정일 수 있다. 수강 예정 과목에도 `null`을 사용한다 |
| `is_retake` | bool | 재수강 여부 |

### 에러 응답

```json
{ "detail": { "code": "NO_TEXT_LAYER", "message": "PDF에서 텍스트를 읽을 수 없습니다. ..." } }
```

`code`는 프론트가 분기 처리에 쓰고, `message`는 화면에 그대로 보여줄 수 있는 문장이다. 입력 형식 오류(필드 누락·잘못된 값)는 FastAPI 기본 422 응답을 그대로 쓴다.

위 형식은 서버가 의도적으로 반환하는 에러에만 해당한다. 처리되지 않은 서버 예외(500, 평문 `Internal Server Error`)나 존재하지 않는 경로(404, `detail`이 문자열)에는 `code`가 없다.

---

## POST /transcripts/parse

KLAS 이수내역 PDF 또는 KLAS 성적조회 페이지를 저장한 mhtml을 받아 이수과목 목록으로 변환한다. DB에 저장하지 않는다.

### 요청

`multipart/form-data`

| 필드 | 필수 | 설명 |
| --- | --- | --- |
| `file` | O | KLAS 이수내역 PDF 1개, 또는 KLAS 성적조회 페이지를 Chrome·Edge의 "웹페이지, 단일 파일(.mhtml)"로 저장한 파일 1개 |

파일 크기는 **10 MiB (10,485,760바이트) 이하**로 제한한다. multipart 헤더·경계 등 부가 데이터에는 최대 64 KiB를 허용하며, 전체 요청이 10 MiB + 64 KiB를 넘으면 `FILE_TOO_LARGE`를 반환한다.
업로드는 크기를 제한한 메모리에서 처리하고 PDF나 추출 결과를 파일·DB에 저장하지 않는다.
파일명·MIME 타입만으로 형식을 판별하지 않는다. `%PDF-` 시그니처면 PDF로, 아니면 MIME 헤더(`MIME-Version`, `multipart/related`)가 있을 때 mhtml로 처리하고, 둘 다 아니면 `NOT_PDF`다.

#### mhtml 입력

- Chrome·Edge가 저장한 mhtml만 지원한다. Safari(.webarchive)·Firefox(.html)는 지원하지 않는다.
- 학기별 표(제목 예: `2024학년도 1학기`, `2026학년도 계절학기(동계)`)의 `학정번호 | 과목명 | 개설학과 | 이수구분 | 학점 | 성적 | 인증구분 | 재수강여부 | 재수강이후 삭제여부` 열을 읽는다. 학정번호는 `course_code`에 입력 그대로 넣는다. 개설학과·인증구분은 응답에 넣지 않는다.
- 페이지에 같은 학기 표가 두 묶음(학정번호 열이 있는 표, 없는 축약 표)으로 나오면 학기마다 학정번호가 있는 표만 읽어 과목을 중복 수집하지 않는다. 두 표의 과목 수가 다르면 경고를 남긴다.
- `admission_year`는 학적 표의 `학번` 열 값 앞 4자리다(PDF와 같은 의미). 읽지 못하면 `null`이다.
- `재수강여부`가 `재수강`이면 `is_retake=true`다. 성적이 이미 `C+(삭제)`로 표시된 행은 PDF와 같이 `grade`에 그대로 남긴다. `재수강이후 삭제여부`가 `삭제예정`인 원 수강 행은 `parse_warnings`로 알리고, 같은 과목(학정번호 가운데 4자리, 없으면 과목명)의 **더 뒤 학기의 다른** 재수강 행에 성적이 있으면 `grade` 뒤에 `(삭제)`를 붙인다(PDF의 삭제 행과 같은 의미). 삭제예정인 행이 그 자체로 재수강 행이어도 자기 자신으로는 삭제하지 않는다. 뒤 재수강 행이 아직 수강 중(성적 빈 칸)이면 원 성적이 유효하므로 `grade`를 바꾸지 않는다. 그 밖의 값은 `grade`를 바꾸지 않고 경고만 남긴다.
- 성적이 빈 칸인 행(수강 중)은 `grade=null`로 반환한다.
- 학기 표 제목이나 머리글을 인식하지 못한 표(학기 제목 없이 과목 머리글만 있는 표 포함)가 있으면 경고를 남기고, 인식된 학기 표가 하나도 없으면 `400 TABLE_NOT_FOUND`다.

> 공학인증점검표 업로드는 MVP 범위 밖 (#28)

### 응답 200

```json
{
  "admission_year": 2024,
  "courses": [ /* Course[] */ ],
  "parse_warnings": [
    { "row": 12, "message": "학점 값을 숫자로 인식하지 못했습니다. 해당 행을 확인해주세요." }
  ]
}
```

| 필드 | 설명 |
| --- | --- |
| `admission_year` | 학번 앞 4자리로 추정한 입학년도. 못 읽으면 `null` (검수 화면에서 사용자가 입력). 학번·이름 등 다른 개인정보는 응답에 넣지 않는다 |
| `courses` | 읽은 과목 목록 |
| `parse_warnings` | 일부 행을 제대로 읽지 못한 경우의 안내. `row`는 중첩된 외곽 레이아웃 표를 제외한 표의 페이지·표 순서에서 1부터 시작하는 누적 행 번호(헤더·빈 행 포함). 경고가 있어도 나머지 과목은 반환한다 |

과목 헤더가 인식되었지만 과목이 0개인 경우에도 HTTP 200과 `courses=[]`를 반환한다.
모든 행을 인식하지 못했다면 기존 행별 경고를 유지한다. 헤더만 있거나 빈 행뿐인 표에는 첫 과목 헤더 행을 가리키는 경고를 추가한다.
HTTP 200만으로 과목 추출 성공을 판단하지 말고 빈 목록과 `parse_warnings`를 확인해야 한다.
과목 표를 찾지 못했거나 텍스트가 있는 페이지의 표를 인식하지 못한 경우에는 `400 TABLE_NOT_FOUND`다.

개인정보 노출을 막기 위해 경고와 오류에는 PDF 원문 행, 학번·이름, 파일명, 라이브러리 예외 내용을 넣지 않는다.
F·NP 성적, 빈 성적, 재수강 행과 `(삭제)` 성적 행을 모두 보존한다. 삭제 표기는 `grade` 문자열에 그대로 남기며 삭제를 재수강으로 간주하지 않는다. `is_retake`는 재수강 열의 명시적 표시만 반영한다. 과목 매칭·중복 제거·유효 취득 학점 판정은 수행하지 않는다.

### 에러

| 상태 | `code` | 상황 |
| --- | --- | --- |
| 400 | `NOT_PDF` | PDF도 mhtml도 아니거나, PDF가 손상·암호 설정 등으로 열 수 없는 파일. 코드 이름은 mhtml 지원 전과 같다 |
| 400 | `NO_TEXT_LAYER` | 텍스트 레이어가 없는 PDF (예: 인쇄 기능으로 저장한 파일) — 저장 방법 안내 필요 |
| 400 | `TABLE_NOT_FOUND` | 과목 표를 찾지 못했거나(mhtml은 HTML 본문이나 인식된 학기 표가 없음 — 성적조회가 아닌 다른 페이지를 저장한 경우), 텍스트는 있지만 표를 인식하지 못한 페이지가 있음. 마지막 합계·출력일시 전용 페이지도 예외 없이 오류 반환 |
| 413 | `FILE_TOO_LARGE` | 파일 10 MiB 또는 전체 multipart 요청 10 MiB + 64 KiB 제한 초과 |

`NO_TEXT_LAYER` 응답은 KLAS 원본 다운로드 등 텍스트를 선택·복사할 수 있는 저장본을 사용하도록 안내한다. OCR은 제공하지 않는다.

지원하는 PDF 구조·제한사항과 검증 절차는 [파서 테스트 안내](../backend/tests/README.md)를 참고한다.

---

## POST /evaluate

이수과목과 사용자 입력을 받아 졸업요건 충족 여부를 판정한다. 판정은 DB의 규칙 데이터로만 계산한다(AI 사용 안 함). 수강계획 시뮬레이션(Phase 2)은 수강 예정 과목(`grade: null`)을 넣고 같은 요청에 `include_planned: true`를 보내는 방식으로 처리한다. 프론트는 현재 상태(`false`)와 시뮬레이션(`true`)을 각각 호출해 비교한다.

### 요청

```json
{
  "admission_year": 2024,
  "program": "engineering",
  "sub_major": "ai",
  "thesis_passed": false,
  "topcit_taken": true,
  "courses": [ /* Course[] */ ],
  "include_planned": false
}
```

| 필드 | 설명 |
| --- | --- |
| `admission_year` | 입학년도. MVP는 `2024`만 지원하므로 프론트는 입력칸 없이 고정값을 보내도 된다. 지원 범위를 넓힐 때 요청 형식을 바꾸지 않으려고 미리 둔 필드 |
| `program` | 공학 / 일반 |
| `sub_major` | 소프트웨어 / 인공지능 |
| `thesis_passed` | 졸업논문(작품) '가' 판정 여부 — PDF에 없는 정보라 사용자가 입력 |
| `topcit_taken` | TOPCIT 응시 여부 — 사용자 입력 |
| `courses` | 검수·수정을 마친 이수과목 |
| `include_planned` | 선택, 기본 `false`. `true`면 성적이 없는(`null`·빈 값) 과목을 수강 예정으로 보고 이수한 것처럼 총학점·영역·과목 그룹·필수과목 판정에 모두 넣는다. F·NP·`(삭제)` 등 다른 비인정 성적과 재수강 중복 제거는 그대로다. 이미 인정된 이수 행과 같은 과목인 수강 예정 행, 같은 수강 예정 과목의 두 번째 행부터는 세지 않고 `excluded_courses`에 사유를 남긴다 |

### 판정 범위

- `program: "engineering"` → **공학 + 일반** 학점 요건을 모두 판정한다. 졸업하려면 둘 다 충족해야 한다
- `program: "general"` → **일반** 학점 요건만 판정한다
- 세부전공필수·졸업논문·TOPCIT는 프로그램과 상관없는 공통 요건이라 한 번만 판정한다. 과목은 요청한 `program` 범위의 매칭 결과로 판정한다
- 과목 매칭과 verified 대체·인정 관계는 프로그램 범위마다 따로 적용한다. 각 `program_results` 항목은 **자기 범위**의 매칭 결과로만 총학점·과목 그룹을 판정하므로, 한 범위에서 모호하거나 찾지 못해도 다른 범위의 판정에서 과목이 빠지지 않는다
- 대체·인정은 verified 관계의 단방향 1단계만 쓴다. 대체된 필수과목은 이수로 보지만, 이수한 과목 하나는 한 그룹에서 과목 최대 1개만 채운다(대상이 여럿이어도 1개). 학점은 원래 과목으로만 센다. 원래 과목과 대체 대상을 둘 다 이수했으면 학점을 모두 인정하되 `warnings`에 확인 안내를 남긴다(한 번만 인정할지는 학부 확인 전)

### 응답 200

```json
{
  "graduation_status": "unmet",
  "common_requirements": [
    {
      "id": "sub_major_required",
      "label": "세부전공필수",
      "status": "unmet",
      "required_count": 3,
      "completed_count": 1,
      "courses": [
        { "course_code": "...", "name": "인공지능", "completed": true },
        { "course_code": "...", "name": "기계학습", "completed": false }
      ]
    },
    { "id": "thesis", "label": "졸업논문(작품) '가' 판정", "status": "unmet" },
    { "id": "topcit", "label": "TOPCIT 응시", "status": "met" }
  ],
  "program_results": [
    {
      "program": "engineering",
      "status": "unmet",
      "total": { "required": 130, "earned": 98, "remaining": 32, "status": "unmet" },
      "categories": [
        { "id": "general_education", "label": "교양", "required": 31, "earned": 24, "remaining": 7, "status": "unmet", "reason": null },
        { "id": "engineering_subject", "label": "공학주제", "required": 60, "earned": null, "remaining": null, "status": "pending", "reason": "영역 인정 과목 목록이 아직 없어 판정을 보류합니다." }
      ],
      "course_groups": [],
      "missing_required_courses": [
        { "course_code": "...", "name": "...", "credits": 3, "category": "전공필수" }
      ]
    },
    { "program": "general", "...": "engineering과 같은 구조" }
  ],
  "unmatched_courses": [
    { "index": 7, "name": "(과목명)", "reason": "과목 데이터에서 찾지 못했습니다." }
  ],
  "excluded_courses": [
    { "index": 3, "name": "(과목명)", "reason": "성적 'F'은(는) 학점·이수로 인정하지 않았습니다." }
  ],
  "pending_data": ["engineering:engineering_subject"],
  "warnings": [
    "균형교양 등 과목 학점 조건이 있는 영역은 과목 학점(예: 3·4학점)만 자동으로 확인했습니다. ...",
    "규칙 데이터가 미완성이라 최종 충족으로 판정할 수 없습니다."
  ],
  "planned_included": false
}
```

> 숫자는 형식 설명용 예시이며 실제 졸업요건 값이 아니다. 실제 값은 시드 데이터(#13)에서 온다.

| 필드 | 설명 |
| --- | --- |
| `graduation_status` | 최종 판정. 하나라도 `unmet`이면 `unmet`, 아니고 하나라도 `pending`이면 `pending`, `common_requirements`·`program_results`가 **모두** `met`이고 규칙 데이터가 완성됐을 때만 `met` |
| `common_requirements` | 공통 요건. 소프트웨어전공은 세부전공필수가 없으므로 `sub_major_required` 항목 자체를 넣지 않는다 |
| `program_results` | 프로그램별 학점 요건. 공학 선택 시 `[engineering, general]` 순서로 2개, 일반 선택 시 `[general]` 1개 |
| `total` | 총 졸업학점 |
| `total`·`categories`의 숫자 | `required`·`earned`·`remaining`은 판정할 수 없으면 `null` |
| `categories` | 영역별 학점. 실제 목록·판정 방식은 규칙 데이터 기준이며, 판정 방식(이수구분 합산·인정 과목 목록)과 값은 [DB 스키마](db-schema.md#영역별-판정-방식)를 따른다. 학점은 총학점과 같은 인정 행(성적·재수강 정책 적용 후)으로 센다. `required`보다 `earned`가 같거나 크면 `met`, 아니면 `unmet`이고 `remaining`은 부족분(0 이상)이다. 같은 묶음(pool)의 영역은 항목 하나로 합쳐 `id`·`label`이 묶음 값이고 `required`는 구성 영역 합계다(예: 2024학번 필수교양 1 + 균형교양 30 → `general_education` "교양" 31). 묶음 안 각 영역은 자기 요구 학점까지만 인정하고, 초과 인정으로 설정된 영역(균형교양)만 초과분이 묶음에 들어간다. 학점 합계는 소수 둘째 자리로 반올림한다. 하위 조건(수학·기초과학, 설계 등)은 부모와 따로 한 항목씩 나오며 부모 학점에 더하지 않는다. 판정 방식이 없거나 인정 과목 목록이 없으면 `status: "pending"`, 숫자는 `required`만 있고 `reason`에 보류 사유가 있다. 같은 과목도 프로그램에 따라 전공 학점 인정 여부가 다를 수 있다 |
| `categories[].remaining_courses` | 인정 과목 목록(`course_list`) 방식이면서 `unmet`인 영역에서 아직 이수로 인정되지 않은 `include` 과목 후보. 항목은 `{name, course_numbers, credits, counted_credits}`이고 이름순이다. `credits`는 과목 카탈로그 학점, `counted_credits`는 이 영역에서 따로 인정하는 학점(예: 설계 학점)이며 없으면 `null`. 영역 판정과 같은 규칙으로 이수(verified 대체 포함)를 판단하고, `include_planned: true`면 수강 예정 과목도 이수로 봐 목록에서 빠진다. 그 외 영역(`met`·`pending`·이수구분 방식)은 빈 배열. 후보 나열일 뿐이며 개설 학기·선수과목·최적 조합은 확인하지 않는다. 예: `"remaining_courses": [{ "name": "알고리즘", "course_numbers": ["1234"], "credits": 3, "counted_credits": 1.0 }]` |
| `course_groups` | 그 프로그램에만 적용되는 "지정 과목 N개 중 M개" 요건. 형식은 `sub_major_required`와 같다. 없으면 빈 배열. 산학협력캡스톤설계1·2 중 1과목(`required_capstone`)은 공학의 `course_groups`에만 있고, 일반의 캡스톤설계 심사는 공통 요건 `thesis`로 다룬다([데이터 검증 기록](data-verification.md) 「캡스톤 적용 범위 재검토」) |
| `missing_required_courses` | 아직 듣지 않은 필수과목 |
| `unmatched_courses` | 과목 데이터와 매칭하지 못한 과목. 사유로 "찾지 못함"과 "후보가 여러 개라 확정하지 못한 모호"를 구분한다. 과목·그룹 판정에서는 빠지지만 인정 성적이면 요청 `credits`로 총학점에는 포함한다. 일반프로그램 범위의 "찾지 못함"은 공학 범위에서 매칭된 과목이면 넣지 않는다(일반 범위의 과목 데이터에는 그 요건에 연결된 과목만 있고 나머지는 이수구분으로 판정하기 때문). 공학 범위의 "찾지 못함"은 일반 범위에서 매칭돼도 그대로 넣고, "모호"는 범위마다 그대로 넣는다. 같은 (`index`, 사유)는 한 번만 넣고, 일부 프로그램에서만 나온 항목은 사유 앞에 `(일반프로그램 기준)`처럼 붙인다. `index`는 요청 `courses` 배열의 위치(0부터). 검수 화면에서 안내용 |
| `excluded_courses` | 성적(F·NP·빈 성적·`(삭제)` 등)·재수강 중복·완전히 같은 입력 행(`중복 입력`) 때문에 학점·이수에서 제외한 과목. 형식과 프로그램 기준 표기는 `unmatched_courses`와 같다 |
| `pending_data` | 규칙 데이터가 없어 판정을 보류한 영역 코드 목록. `프로그램:영역코드` 형식(예: `engineering:engineering_subject`)이며 묶음 영역은 구성 영역 코드로 나온다. 영역 규칙이 하나도 없는 프로그램은 `engineering:categories`처럼 나온다. 비어 있어야 규칙 데이터가 완성된 것으로 본다 |
| `warnings` | 학점 불일치·중복 확인 불가 등 안내 문장 목록. 과목 학점 조건이 있는 영역(균형교양 3·4학점)을 판정하면 실기·e러닝 등 제외 강좌는 성적 자료만으로는 구분할 수 없어 자동 제외하지 않았다는 안내가 한 번 붙는다. 인정하지 않는 과목 목록이 있는 영역에 매칭 실패·모호 과목이 이수구분으로 들어가면 제외 여부를 확인하지 못했다는 안내가 영역마다 붙는다(매칭 실패 행이 다른 프로그램 범위에서 매칭됐고 그 과목·대체 대상이 이 영역의 제외 목록에 없을 때만 안내하지 않는다). 규칙 데이터에 기록된 확인되지 않은 조건(성적표로 확인할 수 없어 판정에 반영하지 못한 조건)은 판정을 막지 않고, 판정할 때마다 조건 하나당 `"참고: <내용>"` 경고로 붙는다([데이터 검증 기록](data-verification.md) 「확인되지 않은 조건의 처리」). 프로그램 범위마다 달라지면 `(일반프로그램 기준)`처럼 표기한다. `include_planned: true`면 수강 예정 과목을 이수한 것으로 본 시뮬레이션이며 현재 이수 상태가 아니라는 안내가 맨 앞에 한 번 붙는다 |
| `planned_included` | 요청의 `include_planned` 값. `true`면 이 응답은 시뮬레이션 결과다 |

학점은 요청의 `credits`(실제 취득 학점)를 기준으로 한다. 과목 데이터의 학점과 다르면 요청 값을 쓰고 `warnings`에 안내한다.

### 에러

| 상태 | `code` | 상황 |
| --- | --- | --- |
| 400 | `UNSUPPORTED_ADMISSION_YEAR` | DB에 졸업요건이 하나도 없는 입학년도 (MVP는 2024만) |
| 400 | `UNSUPPORTED_SCOPE` | 입학년도는 있지만 선택한 프로그램·세부전공의 졸업요건 범위가 없음(메시지: 졸업요건 데이터가 없습니다) |
| 500 | `INVALID_RULE_DATA` | 범위는 있지만 규칙·과목 데이터가 불완전하거나 모순됨(공통 규칙 누락, 과목 중복 ID, 잘못된 규칙·과목 행 등). 데이터 문제이므로 `message`는 고정 문구이고 내부 정보는 넣지 않는다 |

---

## GET /courses

수강 예정 과목 입력의 과목명 자동완성용으로, `/evaluate`가 매칭에 쓰는 범위별 과목 카탈로그를 돌려준다. 판정 로직은 없다.

### 요청

쿼리 파라미터 `admission_year`, `program`, `sub_major` (모두 필수, 값은 `/evaluate` 요청과 같다). 예: `GET /courses?admission_year=2024&program=engineering&sub_major=software`

### 응답 200

```json
[
  { "name": "자료구조", "course_numbers": ["0019"], "credits": 3 }
]
```

| 필드 | 설명 |
| --- | --- |
| `name` | 과목명 |
| `course_numbers` | verified 4자리 과목번호(학정번호 가운데 칸). 없으면 빈 배열. 프론트는 이 번호로 학정번호 형식 값을 만들어 `course_code`에 넣는다 |
| `credits` | 과목 데이터의 학점. 없으면 `null` |

- `/evaluate`의 판정 범위와 같은 카탈로그를 쓴다. `program: "engineering"`이면 공학·일반 범위를 합쳐 과목별로 한 번만 넣는다. verified 대체 관계의 옛 과목도 매칭 대상이라 포함될 수 있다
- 과목명 순으로 정렬한다. 같은 이름의 서로 다른 과목은 각각 나온다

### 에러

`/evaluate`와 같다(`400 UNSUPPORTED_ADMISSION_YEAR`·`UNSUPPORTED_SCOPE`, `500 INVALID_RULE_DATA`, 잘못된 쿼리 값은 422).

---

## 열린 질문

구현 전에 확인해야 하는 것. 확인되면 이 섹션에서 지우고 본문에 반영한다.

- [ ] `(삭제)`가 붙은 이전 성적과 재수강 이력을 졸업요건 판정에서 어떻게 제외할지 — 파서는 원문과 모든 행을 보존한다
- [ ] F·NP 및 성적 미확정 과목을 졸업요건 판정에서 어떻게 처리할지 — 파서는 그대로 반환한다

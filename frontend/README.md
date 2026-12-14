# GradGak 프론트엔드

## 범위

React + Vite + TypeScript + CSS Modules + React Router를 사용한다. 업로드(#23) → 검수·수정(#24) → 판정 결과(#25) 흐름을 공통 API 클라이언트(src/api)로 연결했다(#26). mock/실제 서버 전환은 src/api/README.md 참고.

- /upload: KLAS 이수내역 PDF를 `/transcripts/parse`로 보낸다. 에러 code별 안내 문장은 src/api/errorMessages.ts.
- /review: 추출 과목 추가·수정·삭제와 입학년도·프로그램·세부전공·졸업논문·TOPCIT 선택 후 `/evaluate` 호출.
- /results: `/evaluate` 응답을 표시한다. 결과가 없으면 검수·업로드 화면으로 안내한다. 검수 화면에서 입력을 바꾸면 이전 결과는 지워지고 다시 판정해야 한다.
- / 및 알 수 없는 경로: 기본 화면 이동 및 404 안내.

## 실행

Node.js 24 LTS 권장, 최소 22.13.0. 이 폴더에서 npm ci 후 npm run dev. 브라우저에서 http://localhost:5173 열기. npm run build는 타입 검사 후 dist를 생성하고 npm run preview는 http://localhost:4173에서 빌드 결과를 확인한다.

## 검사

- npm run lint: ESLint
- npm test: 아래 테스트 전체 (Node 기본 테스트 러너)
- npm run test:results: 프로그램·세부전공 인식과 결과 화면 표시 함수 회귀 테스트
- npm run test:api: 공통 API 클라이언트·mock
- npm run test:flow: 판정 요청 생성, 에러 code별 안내, mock 흐름
- npm run typecheck: TypeScript
- npm run format:check: Prettier 검사
- npm run format: 포맷 적용
- npm run build: 타입 검사 + 프로덕션 번들

## 폴더와 협업 경계

- src/components/Layout: 함께 사용하는 로고·단계 표시·본문 너비
- src/components/Button, Notice: 공통 컴포넌트
- src/styles: 공통 색·간격·기본 스타일
- src/pages/UploadPage, ReviewPage: 앞쪽 화면 구현 위치
- src/pages/ResultsPage: 김세연 담당 결과 화면(#25) 구현 위치
- src/context: 화면 사이에서 공유하는 파싱 결과·판정 입력·판정 결과(메모리에만 보관). evaluation.ts는 /evaluate 요청 생성과 선택지
- src/api, src/types: 확정된 docs/api-spec.md를 기준으로 #22에서 공통 API 클라이언트·요청/응답 타입·mock 추가

공통 파일 변경은 서로 알려 충돌을 줄이고, 개별 화면은 자기 페이지 폴더에서 구현한다. 새로고침하면 입력값은 초기화되며 서버·브라우저 영구저장소로 보내지 않는다.

## 다음 작업

- 수강계획 시뮬레이션은 최소 버전(수강 예정 과목 추가 후 예상 결과 비교)이 구현됐다. 범위는 [requirements.md 1.5](../docs/requirements.md#15-수강계획-시뮬레이션-phase-2) 참고.

배포(Render 정적 사이트)에서는 BrowserRouter 경로를 index.html로 돌려주는 rewrite를 [`render.yaml`](../render.yaml)에 설정했다.

## 결과 화면 (#25) 후속 구현

- docs/api-spec.md의 /evaluate 응답을 기준으로 graduation_status, common_requirements, program_results, unmatched_courses를 그대로 소비한다. result.types.ts는 공통 API 타입(src/types/api.ts)의 별칭만 둔다.
- 공학은 공학·일반 두 프로그램, 일반은 일반만 표시한다. 공통 요건은 한 번만 보여 주며, 프로그램별 course_groups는 응답에 있는 그룹을 그대로 표시한다. 산학협력캡스톤설계1·2 택1은 공학 course_groups에만 오고, 일반의 캡스톤설계 심사는 공통 요건 thesis(졸업논문 '가')로 표시된다(#49). 화면에서 요건을 임의로 만들지 않는다.
- AI 가상 응답은 지정 5과목 중 3과목 이수 시 충족이다. SW에는 세부전공필수 항목이 없다. 선택 과목의 미이수 후보를 개별 미이수 필수과목으로 표시하지 않는다.
- 최종 판정은 서버 응답값을 사용한다. 확인 필요는 API status가 아니라 unmatched_courses가 있을 때의 표시 경고다. 과목의 0-based index는 화면에서 1번째부터 안내한다.
- 테스트 시나리오: 미충족 / 충족 / 미매칭 과목 확인 / 일반 충족·공학 미충족 / 학점 충족·논문 미충족. 숫자·과목은 화면 테스트용이며 실제 학사 판정 규칙이나 실제 이수내역이 아니다.
- ResultsPage.tsx는 화면 순서(판정 → 남은 요건 → 수강 계획 비교 → 상세 → 참고 안내)와 추천 과목 추가·빼기 후 재판정, ResultsView.tsx는 판정·상세·안내 표시, RemainingSection.tsx는 남은 요건과 추천 과목, results.presentation.ts는 표시용 함수, results.mock.ts는 테스트용 가상 응답을 담당한다.
- 글자 크기·색은 src/styles/variables.css의 변수(--font-size-_, --color-_)만 쓴다. 읽어야 하는 글자는 14px 이상, 글자색은 배경 대비 4.5:1 이상을 지킨다.
- #26에서 실제 `/evaluate` 응답으로 교체했다. results.mock.ts의 시나리오는 화면에서 쓰지 않고 표시 함수 테스트(tests/results.test.mjs)의 고정 데이터로만 쓴다.

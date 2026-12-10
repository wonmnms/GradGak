# Contributing

## 변경사항 제출 플로우

하나의 변경사항(기능 추가, 버그 수정, 문서 작업 등)을 이슈 등록부터 머지 후 정리까지 진행하는 순서. 각 단계의 세부 규칙은 아래 해당 섹션 참고.

오타 수정, 포맷 등 사소한 변경은 1~2단계(이슈 생성, Project 보드 등록)를 생략하고 3단계 브랜치 생성부터 시작해도 된다. 그중 내용 판단이 필요 없는 문서 변경은 6단계 리뷰도 생략할 수 있다 (**Pull Request** 참고).

1. **이슈 생성**: 작업 단위를 GitHub Issue로 등록. 제목은 무엇을 할지 명확하게 쓰고 type + 영역 라벨을 하나씩 부착 (**이슈 및 프로젝트 보드** 참고)
2. **Project 보드 등록**: 생성한 이슈를 Project 보드에 추가하고 상태를 `Todo`로 설정
3. **브랜치 생성**: `main`에서 `type/이슈번호-짧은-설명` 형식으로 작업 브랜치 생성 (**브랜치 전략** 참고)
4. **작업 & 커밋**: 커밋 컨벤션에 따라 커밋하며 작업 진행. 작업을 시작하면 Project 보드 상태를 `In Progress`로 변경 (**커밋 메시지 컨벤션** 참고)
5. **PR 생성**: 작업 브랜치 → `main`으로 PR 생성. 제목은 커밋 컨벤션과 동일한 형식, 설명에 변경 이유와 확인 방법을 남기고 `Closes #이슈번호`를 포함해 이슈와 연결 (**Pull Request** 참고)
6. **리뷰**: 팀원 1명 이상 승인. 승인이 없으면 AI 리뷰 처리 기록 또는 12시간 무응답으로 대신할 수 있다 (**Pull Request** 참고)
7. **머지**: CI 통과 + 6단계 조건 충족 시 Squash merge로 `main`에 병합 (사소한 문서 변경 예외는 **Pull Request** 참고)
8. **정리**:
   - 원격 작업 브랜치 삭제 (머지 화면의 "Delete branch" 버튼 사용)
   - 로컬 작업 브랜치 삭제 (`git branch -d 브랜치명`) 및 로컬 `main`을 `git pull`로 최신화
   - 이슈가 자동으로 닫혔는지 확인 (`Closes` 키워드가 없었다면 수동으로 닫기)
   - Project 보드 상태를 `Done`으로 이동

## 브랜치 전략

- `main`: 항상 배포 가능한 상태 유지. 직접 커밋 금지, PR을 통해서만 병합
- 작업 브랜치: `type/이슈번호-짧은-설명` 형식이 기본 (예: `feat/12-course-search`, `fix/15-course-search-bug`)
  - `type`은 아래 커밋 타입과 동일한 목록 사용
  - 이슈 없이 진행하는 사소한 변경(오타, 포맷 등)은 이슈 번호 없이 `type/짧은-설명` 형식 사용 (예: `docs/fix-typo`)

## 커밋 메시지 컨벤션

[Conventional Commits](https://www.conventionalcommits.org/)를 간소화해서 사용한다. 메시지는 한국어/영어 모두 허용.

```
<type>: <description>
```

| type       | 용도                            |
| ---------- | ------------------------------- |
| `feat`     | 새로운 기능                     |
| `fix`      | 버그 수정                       |
| `docs`     | 문서 변경 (docs/, README 등)    |
| `refactor` | 동작 변화 없는 코드 개선        |
| `test`     | 테스트 추가/수정                |
| `chore`    | 빌드, 설정, 의존성 등 기타 변경 |

예: `feat: 졸업요건 판정 API 초안 추가`, `docs: 요구사항 문서 갱신`

## Pull Request

- PR 제목은 커밋 컨벤션과 동일한 형식 사용
- PR 설명에 변경 이유와 확인 방법(테스트 방법)을 간단히 남긴다
- 이슈와 연결된 작업이면 PR 설명에 `Closes #이슈번호`를 포함해 병합 시 이슈가 자동으로 닫히도록 한다
- PR을 열면 CI(GitHub Actions)가 백엔드(ruff, pytest)와 프론트(lint, format, 테스트, build) 검사를 자동으로 실행한다. 실패하면 고친 뒤 병합한다 (설정: `.github/workflows/ci.yml`)
- 병합 조건: 기본은 팀원 1명 이상 승인이다. 승인이 없어도 PR 최신 커밋에서 CI가 통과했고 아래 중 하나를 만족하면 작성자가 직접 병합할 수 있다 — 리뷰 대기로 작업이 막히지 않도록 함
  - **AI 리뷰**: Claude·GPT 등 AI 리뷰를 받고 지적사항을 처리했다면 12시간을 기다리지 않고 병합할 수 있다. PR 코멘트에 리뷰 결과 요약과 지적별 처리(반영 커밋 / 반영하지 않은 이유)를 남긴다. 판정 결과에 영향을 주는 지적은 반영하거나, 이슈로 등록하고 링크를 남긴다
  - **12시간 무응답**: Ready for review 상태(Draft가 아닌 상태)가 된 뒤 12시간 동안 팀원 리뷰(승인·Changes requested·리뷰 코멘트)가 없으면 병합할 수 있다. PR에 "12시간 무응답으로 직접 병합" 코멘트를 남긴다
- 팀원이 Changes requested나 수정 요청 코멘트를 남긴 PR은 위 직접 병합 경로를 쓰지 않는다. 지적을 처리한 뒤 그 팀원이 승인하거나, 지적별 처리 코멘트를 남기고 12시간 동안 추가 의견이 없을 때 병합한다
- 병합 후에 달린 리뷰 의견은 필요하면 이슈로 등록하고 후속 PR로 반영한다
- 졸업요건 데이터 변경은 병합 경로와 관계없이 추가 조건이 있다 (**학사/졸업요건 데이터 작업 시 유의사항** 참고)
- 오타·포맷·체크박스 갱신 등 내용 판단이 필요 없는 사소한 문서 변경은 리뷰 없이 작성자가 직접 병합할 수 있다 (졸업요건 데이터와 그 검증 기록은 제외)
- 병합 방식은 Squash merge 권장 (커밋 히스토리 단순화)

## 이슈 및 프로젝트 보드

- 작업 단위는 GitHub Issue로 등록하고, Project 보드에서 진행 상태(Todo / In Progress / Done 등)를 관리한다
- 이슈 제목은 무엇을 할지 명확히 (예: "졸업요건 데이터 모델 구현", "이수과목 검색 UI")
- 라벨 체계
  - type 라벨: 위 커밋 타입과 동일 (`feat`/`fix`/`docs`/`refactor`/`test`/`chore`) — 어떤 종류의 작업인지
  - 영역 라벨: `frontend`/`backend`/`db` — 어느 파트 작업인지
  - 이슈/PR에 type + 영역 라벨을 하나씩 붙이는 걸 기본으로 함

## 학사/졸업요건 데이터 작업 시 유의사항

- AI 활용·데이터/로직 분리 원칙은 [project-plan.md](docs/project-plan.md) 7번을 따른다 (데이터 모델은 회의 결정 후 별도 공유)
- 졸업요건 데이터(`backend/app/seed_*.py`, 시드 값을 바꾸는 Alembic 마이그레이션, 판정 규칙 상수)와 그 검증 기록(`docs/data-verification.md`)을 바꾸는 PR은 어느 병합 경로든 원본 대조 검증 기록(출처·확인자·확인일)을 `docs/data-verification.md`에 남겨야 병합할 수 있다. MVP에서는 [project-plan.md](docs/project-plan.md) 7번의 AI 교차검증 기록(확인자 `AI(모델명)`)도 인정한다. 단, PR 코드 리뷰는 이 원본 대조 검증을 대신하지 않는다

## 코드 스타일 / 개발 환경

실행 방법은 [README 개발 환경](README.md#개발-환경) 참고. 여기는 코드 스타일 규칙만 다룬다.

### 프론트엔드

- React + Vite + TypeScript, CSS Modules, React Router를 사용한다.
- Node.js 24 LTS를 권장한다. 설치와 실행은 README의 프론트엔드 절을 따른다.
- 컴포넌트 파일은 PascalCase.tsx, 스타일은 같은 폴더의 *.module.css에 둔다.
- 공통 디자인 변수는 src/styles/variables.css, 전역 기본 스타일은 global.css에서 관리한다.
- ESLint와 Prettier를 사용한다. 2칸 들여쓰기, 작은따옴표, 세미콜론, LF 줄바꿈을 적용한다.
- PR 전 frontend에서 npm run lint, npm run build, npm run format:check를 통과시킨다.
- package-lock.json을 커밋하고 node_modules, dist, .env는 커밋하지 않는다. VITE_ 환경변수에는 비밀정보를 넣지 않는다.
- API 명세(#9) 확정 전 임시 UI 상태를 서버 DTO로 간주하지 않는다. API 타입과 클라이언트는 #22에서 별도로 합의한다.

### 백엔드

- 린터·포매터: [ruff](https://docs.astral.sh/ruff/) (설정은 `backend/pyproject.toml`). PR 전에 `ruff check .`와 `ruff format .`를 실행한다
- 디렉터리 역할 (`backend/app/`)
  - `routers/`: API 엔드포인트. 요청/응답 처리만 하고 로직은 `services/`로
  - `services/`: 비즈니스 로직(PDF 파싱, 과목 매칭, 졸업요건 판정). FastAPI에 의존하지 않게 작성해 단독으로 테스트할 수 있게 한다
  - `schemas/`: API 요청/응답 Pydantic 스키마
  - `models/`: SQLAlchemy ORM 모델
  - `core/config.py`: 환경변수 기반 설정
- 테스트: `backend/tests/`에 pytest로 작성
- DB 마이그레이션(Alembic) 규칙은 [#11](https://github.com/wonmnms/GradGak/issues/11)에서 추가한다

## 회의 및 문서

- 정기회의: 매주 목요일 수업 이후 오프라인 (시험 주차·전 주차 제외)
- 회의록은 repo가 아니라 Notion [졸업각 팀 페이지](https://app.notion.com/p/3ddb38344e4680f4ad46f10a0e982c9f) 하위에 `YYYY-MM-DD 정기회의 (N차 회의)` 제목으로 작성한다. Action Items에는 Issue로 만들기엔 작은 개인 준비 작업만 남기고, 개발 작업은 Issue로 등록해 링크만 남긴다
- `project-plan.md`(전략: 배경·목표·Phase 로드맵·개발 원칙)와 `requirements.md`(상세 기능/데이터 요구사항)는 역할이 다르다. 같은 내용을 양쪽에 다시 쓰지 말고, 한쪽에만 쓰고 다른 쪽에서는 링크로 참조한다
- 조사/설계 초안은 repo가 아니라 Notion에서 관리한다. 결정된 내용만 project-plan.md/requirements.md 등 공식 문서에 반영한다

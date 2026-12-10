# GradGak(졸업각) - 광운대학교 졸업요건 분석 및 수강계획 시뮬레이터

광운대학교 학생의 입학년도, 학과, 이수과목 등의 정보를 바탕으로 졸업요건 충족 여부를 분석하고, 부족한 요건과 향후 수강계획을 확인할 수 있는 웹 서비스이다.

## 프로젝트 목적

광운대학교의 졸업요건은 입학년도와 학과 등에 따라 달라질 수 있으며, 학생이 자신의 이수내역을 직접 확인하고 졸업 가능 여부를 판단하기에는 여러 학사 규정을 확인해야 하는 어려움이 있다.

본 프로젝트는 이러한 정보를 바탕으로 학생의 현재 졸업 진행 상황을 자동으로 분석하고, 향후 수강계획을 세우는 데 도움을 주는 것을 목표로 한다.

> 배경·목표 상세는 [docs/project-plan.md](docs/project-plan.md) 참고.

## 주요 기능

> 아래는 요약이며, 최신 Phase별 상세 범위는 [docs/project-plan.md](docs/project-plan.md) 5번이 기준이다. 두 문서가 어긋나면 project-plan.md를 따른다.

### 구현됨

- 프로그램(공학/일반)·세부전공 선택 (2024학번 소프트웨어학부)
- KLAS 성적조회 mhtml(권장, 학정번호로 과목 매칭) 또는 이수내역 PDF 업로드 및 이수과목 검수·수정. 데모용 가상 샘플은 [samples/](samples/README.md)
- 졸업학점 계산과 영역별(전공·교양·공학주제·설계·수리와자연 등) 학점 판정
- 졸업요건 충족 여부 분석 (공학·일반 프로그램, 세부전공필수, 졸업논문, TOPCIT)
- 부족한 학점 및 요건 표시, 필수 미이수 과목 안내
- 수강 예정 과목 시뮬레이션 (최소 버전): 수강 예정 과목을 추가하면 현재 상태와 수강 후 예상 결과를 비교

### 향후 기능

- 학기별 수강계획 관리
- 학기별 개설과목 반영
- 선수과목 관계 반영
- 다음 학기 수강과목 추천
- 복수전공 및 부전공 시뮬레이션
- 졸업을 위한 최적 수강계획 탐색

## 기술 스택

> 전체 스택 확정. (Frontend는 프론트 담당(김세연·배준경) 논의로 결정)

### Frontend

- React
- Vite
- TypeScript
- CSS Modules (스타일)
- React Router (화면 이동)

### Backend

- Python
- FastAPI

### Database

- PostgreSQL
- SQLAlchemy / Alembic (ORM·마이그레이션)

### Data Processing

- httpx / BeautifulSoup (HTML 수집)
- pdfplumber / PyMuPDF (PDF 수집)
- Playwright (로그인이 필요한 경우에만 조건부 사용)

### Test

- pytest (백엔드 판정 로직)

### 최적화

- Phase 3에서 검토 (규칙 기반 필터링 우선, OR-Tools는 현재 스택에 미포함)

## 프로젝트 구조

```text
project-root/
├── README.md
├── CONTRIBUTING.md
├── docs/
│   ├── project-plan.md
│   ├── requirements.md
│   └── api-spec.md
├── frontend/
├── backend/
└── ...
```

## 팀원

| 이름   | 역할     |
| ------ | -------- |
| 최원용 | Backend  |
| 김남주 | DB       |
| 박준영 | Backend  |
| 김세연 | Frontend |
| 배준경 | Frontend |

## 개발 환경

### 프론트엔드 (React + Vite)

Node.js 24 LTS 권장 (최소 22.13.0). 저장소 루트에서:

```bash
cd frontend
npm ci
npm run dev
```

http://localhost:5173 에서 확인한다. 기본 경로는 /upload이며 /review, /results로 연결된다.
기본값은 가상 응답(mock) 모드이며, 실제 서버에 연결하려면 아래 "전체 흐름 실행"을 따른다.
입력 상태는 메모리에만 보관되어 화면 이동 시 유지되고 새로고침 시 초기화된다.

검증: `npm run lint`, `npm run build`, `npm run format:check`.
폴더 구조·협업 경계·후속 작업은 [frontend/README.md](frontend/README.md)를 참고한다.

### 백엔드 + DB (Docker Compose)

백엔드(FastAPI)와 PostgreSQL은 docker-compose로 로컬 실행한다.
(프론트엔드(React + Vite)는 컨테이너에 포함하지 않고 위 방법으로 별도 실행)

1. 저장소 루트의 `.env.example`을 복사해 `.env` 생성 (필요시 값 수정)

   ```bash
   cp .env.example .env
   ```

2. 컨테이너 실행

   ```bash
   docker-compose up --build
   ```

3. 정상 기동 확인: http://localhost:8000/health → `{"status": "ok"}`
   (DB 연결까지 확인하려면 http://localhost:8000/health/db)

4. 종료: `docker-compose down` (DB 데이터까지 삭제하려면 `docker-compose down -v`)

### 전체 흐름 실행

실제 백엔드·DB와 프론트를 연결해 업로드부터 시뮬레이션까지 확인하는 순서다. 저장소 루트에서:

1. 백엔드·DB 실행과 테이블 생성 (`.env`는 위 "백엔드 + DB" 1번 절차로 준비)

   ```bash
   docker compose up -d --build
   docker compose exec backend alembic upgrade head
   ```

2. 검증된 2024학번 졸업요건 데이터 입력 (명령별 설명은 [DB 개발 가이드](docs/db-setup.md#검증된-초기-데이터-입력-및-조회))

   ```bash
   docker compose exec backend python -m app.seed_official_credits
   docker compose exec backend python -m app.seed_official_ai_group
   docker compose exec backend python -m app.seed_official_common
   docker compose exec backend python -m app.seed_official_engineering
   docker compose exec backend python -m app.seed_official_course_numbers
   docker compose exec backend python -m app.seed_official_category_courses
   ```

3. 프론트를 실제 서버 모드로 실행: `frontend/.env.example`을 `frontend/.env`로 복사해 `VITE_API_MODE=http`로 바꾼 뒤 `cd frontend && npm ci && npm run dev`

4. 수동 확인 (http://localhost:5173)
   1. KLAS 성적조회 페이지를 "웹페이지, 단일 파일(.mhtml)"로 저장한 파일(권장) 또는 이수내역 PDF 업로드. 개인 자료 없이 확인하려면 [`samples/`](samples/README.md)의 가상 mhtml을 쓴다(성적이 빈 수강 중 과목은 수강 예정으로 시뮬레이션된다)
   2. 검수 화면에서 과목 확인, 입학년도·프로그램·세부전공·졸업논문·TOPCIT 선택 후 판정 → 결과 화면
   3. 검수 화면으로 돌아가 "수강 예정 과목 추가"로 과목을 고르고(자동완성) 이수구분을 정한 뒤 다시 판정
   4. 결과 화면 위쪽에서 현재 상태와 수강 후 예상 결과 비교, 아래 상세 결과는 버튼으로 전환

### 백엔드 테스트·린트

컨테이너가 실행 중인 상태에서:

```bash
docker-compose exec backend pytest
docker-compose exec backend ruff check .
docker-compose exec backend ruff format .
```

> 소스 코드(`backend/app`, `backend/tests`)는 컨테이너에 마운트되어 있어 수정하면 바로 반영된다. `requirements.txt`나 `pyproject.toml`을 바꿨다면 `docker-compose up --build`로 다시 빌드한다.
>
> CORS 허용 주소는 기본값이 Vite 개발 서버(`http://localhost:5173`)이며, 바꾸려면 `.env`에 `CORS_ORIGINS`(쉼표 구분)를 설정한다.
>
> DB 테이블 생성, Alembic 마이그레이션, 가상 데이터 및 테스트 실행 방법은 [DB 개발 가이드](docs/db-setup.md)를 참고한다.

### 백엔드 로컬 테스트 (Python 3.12)

Docker 없이 테스트하려면 저장소 루트에서 가상환경을 만든다. 아래는 PowerShell 기준이다.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
cd backend
..\.venv\Scripts\python.exe -m ruff check .
..\.venv\Scripts\python.exe -m ruff format --check .
```

PDF 파싱 API와 독립 파서 테스트는 DB 연결 없이 실행할 수 있으며, 명령은 [파서 테스트 안내](backend/tests/README.md#공개-회귀-테스트)를 따른다.
전체 `pytest`와 `/health/db` 확인에는 PostgreSQL이 필요하다. 전체 테스트 전에 [DB 개발 가이드](docs/db-setup.md)에 따라 DB를 준비하고 마이그레이션을 적용한다.
API 서버는 `backend`에서 `..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload`로 실행하며, 요청 형식은 `/docs`에서 확인한다.

### KLAS PDF 파서

`POST /transcripts/parse`는 KLAS 이수내역 PDF 또는 성적조회 페이지 mhtml(Chrome·Edge 저장)을 과목 목록으로 변환한다.
요청·응답은 [API 명세](docs/api-spec.md#post-transcriptsparse), 지원하는 PDF 구조·제한사항과 로컬 검증 절차는 [파서 테스트 안내](backend/tests/README.md)를 참고한다.

### 과목 매칭 서비스 (#16)

PDF 파싱 결과를 학수번호·과목명·별칭으로 카탈로그와 연결한다. 결과와 DB 연동 경계는 [과목 매칭 안내](docs/course-matching.md)를 참고한다.

## License

이 프로젝트는 [MIT License](LICENSE)를 따른다.

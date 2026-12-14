# GradGak(졸업각) - 광운대학교 졸업요건 분석 및 수강계획 시뮬레이터

광운대학교 학생의 입학년도, 학과, 이수과목 등의 정보를 바탕으로 졸업요건 충족 여부를 분석하고, 부족한 요건과 향후 수강계획을 확인할 수 있는 웹 서비스이다.

**배포 주소: https://gradgak.onrender.com** (무료 서버라 한동안 접속이 없었으면 첫 분석 요청이 약 1분 걸린다. 배포 구성은 아래 [배포](#배포-render--neon) 절 참고)

## 빠른 실행 (시연·채점용)

배포된 사이트 대신 로컬에서 직접 실행하는 방법이다. 아래 순서대로 하면 가상 성적 파일로 업로드부터 결과 화면까지 확인할 수 있다.

### 준비물

- Git
- Docker Desktop (실행해 둔 상태)
- Node.js 22.13 이상 (24 LTS 권장)
- 비어 있는 포트 5173(화면), 8000(서버), 5432(DB)

### 1. 서버와 DB 실행

터미널(PowerShell 또는 bash)에서 한 줄씩 실행한다. 처음에는 이미지를 받느라 몇 분 걸린다.

```bash
git clone https://github.com/wonmnms/GradGak.git
cd GradGak
cp .env.example .env
docker compose up -d --build
docker compose exec backend alembic upgrade head
```

마지막 명령이 DB 테이블을 만든다. 이어서 2024학번 졸업요건 데이터를 넣는다. 여섯 줄을 순서대로 실행한다.

```bash
docker compose exec backend python -m app.seed_official_credits
docker compose exec backend python -m app.seed_official_ai_group
docker compose exec backend python -m app.seed_official_common
docker compose exec backend python -m app.seed_official_engineering
docker compose exec backend python -m app.seed_official_course_numbers
docker compose exec backend python -m app.seed_official_category_courses
```

확인: 브라우저에서 http://localhost:8000/health/db 를 열어 `{"status": "ok", "db": "connected"}`가 보이면 된다.

### 2. 화면 실행

새 터미널을 열어 `GradGak` 폴더에서 실행한다. `VITE_API_MODE=http`가 없으면 서버 없이 가상 응답만 보여주는 모드로 뜨므로 꼭 넣는다.

PowerShell:

```powershell
cd frontend
npm ci
$env:VITE_API_MODE="http"; npm run dev
```

bash:

```bash
cd frontend
npm ci
VITE_API_MODE=http npm run dev
```

http://localhost:5173 을 연다.

### 3. 가상 성적 파일로 확인

[`samples/`](samples/README.md) 폴더의 파일은 모두 지어낸 가상 학생의 KLAS 성적조회 파일이다.

1. 업로드 화면에서 아래 표의 파일을 고르고 "이수내역 분석하기"를 누른다.
2. 검수 화면에서 입학년도 2024학번, 프로그램 공학을 확인하고 세부전공·졸업논문·TOPCIT을 표대로 고른 뒤 "졸업요건 판정하기"를 누른다.
3. 결과 화면에서 남은 요건의 "+ 수강 예정에 추가"를 누르면 수강 후 예상 결과가 함께 나온다.

| 파일 | 세부전공 | 졸업논문 · TOPCIT | 볼 수 있는 것 |
| --- | --- | --- | --- |
| `sample_year3_done_software.mhtml` | 소프트웨어 | 받지 않음 · 응시함 | 재학생 화면: 남은 학점·요건, 학기 진행도, 들을 수 있는 과목 |
| `sample_year4_sem1_ai.mhtml` | 인공지능 | 받음 · 응시함 | 수강 중인 과목까지 들으면 미충족에서 충족으로 바뀌는 비교 |
| `sample_met_engineering_software.mhtml` | 소프트웨어 | 받음 · 응시함 | 졸업요건 충족 화면 |
| `sample_year3_retake_f.mhtml` | 소프트웨어 | 받음 · 응시함 | 재수강·F·P 성적 처리 |

나머지 파일과 파일별 기대 결과는 [samples/README.md](samples/README.md)에 있다.

### 4. 종료

화면은 터미널에서 Ctrl+C로 끈다. 서버와 DB는 `GradGak` 폴더에서 아래 명령으로 끈다. DB 데이터까지 지우려면 `-v`를 붙인다.

```bash
docker compose down
```

### 잘 안 될 때

- **업로드나 판정에서 오류가 난다**: http://localhost:8000/health/db 가 열리는지 확인한다. 안 열리면 `docker compose ps`로 컨테이너 상태를 본다.
- **화면이 5173이 아닌 다른 포트로 뜬다**: 5173을 다른 프로그램이 쓰고 있는 것이다. 서버가 http://localhost:5173 에서 온 요청만 받으므로, 그 프로그램을 끄고 다시 실행한다.
- **판정이 되지 않거나 결과가 이상하다**: 1번의 데이터 입력 여섯 줄이 빠졌거나 실패했을 수 있다. 순서대로 다시 실행한다(다시 실행해도 기존 데이터를 재사용한다).
- **업로드 화면 아래에 가상 응답(mock) 모드 안내가 보인다**: 화면을 `VITE_API_MODE=http` 없이 실행한 것이다. 끄고 2번대로 다시 실행한다.

## 배포 (Render + Neon)

- 구성: 프론트는 Render 정적 사이트, 백엔드는 Render 웹 서비스(Docker, 무료), DB는 Neon PostgreSQL(무료). 설정은 [`render.yaml`](render.yaml)에 있다.
- 백엔드 컨테이너는 시작할 때마다 `python -m scripts.prepare_db`로 마이그레이션과 공식 시드 6개를 적용한다(재실행해도 같은 값을 재사용). 그래서 배포 DB를 따로 준비할 필요가 없다.

처음 배포하는 순서:

1. Neon에서 프로젝트를 만들고 연결 문자열(`postgresql://...?sslmode=require`)을 복사한다.
2. Render에서 New → Blueprint로 이 저장소를 연결하면 `render.yaml`의 두 서비스가 만들어진다. 이때 아래 값을 입력한다. 비밀값은 저장소에 커밋하지 않는다.

   | 서비스 | 환경변수 | 값 |
   | --- | --- | --- |
   | `gradgak-api` | `DATABASE_URL` | Neon 연결 문자열 (비밀) |
   | `gradgak-api` | `CORS_ORIGINS` | 프론트 주소, 예: `https://gradgak.onrender.com` (끝에 `/` 없이) |
   | `gradgak` | `VITE_API_BASE_URL` | 백엔드 주소, 예: `https://gradgak-api.onrender.com` (끝에 `/` 없이) |

3. 주소가 처음 예상과 다르면 Render 대시보드에서 위 값을 고친다. `VITE_` 값은 빌드할 때 화면 코드에 들어가므로, 바꾼 뒤에는 프론트를 다시 배포해야 한다.
4. 확인: `<백엔드 주소>/health/db`가 `{"status": "ok", "db": "connected"}`를 돌려주는지 보고, 프론트에서 `samples/`의 가상 파일로 결과 화면까지 넘어가는지 본다.

무료 플랜이라 백엔드는 15분 동안 요청이 없으면 꺼진다. 다음 첫 요청은 다시 켜지는 동안 약 1분 늦어진다. 시연 전에 `/health`를 한 번 열어 깨워 둔다. 업로드 파일은 배포 환경에서도 메모리에서만 처리되고 디스크나 로그에 남지 않는다. 배포 서버는 접근 로그(요청별 IP·경로 기록)를 끄고 실행한다.

배포 서버는 시작할 때 시드를 다시 적용하지만, 기존 행과 값이 다르면 시드가 중단돼 배포가 실패한다(이전 버전이 계속 동작). 이미 배포된 시드 값을 고치거나 연결을 지울 때는 Alembic 데이터 마이그레이션으로 함께 반영한다.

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
- 미충족 영역에서 들을 수 있는 과목 안내와 수강 예정에 바로 추가 (개설 학기·선수과목은 확인하지 않음)
- 재학생용 학기 진행도: 이수 학기, 평균 속도, 남은 학기에 필요한 학점 (정규 8학기·학기당 최대 19학점 기준 참고값)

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

- pdfplumber (KLAS 이수내역 PDF 파싱)
- Python 표준 라이브러리 `email`·`html.parser` (KLAS 성적조회 mhtml 파싱)

### Test

- pytest (백엔드 파서·매칭·판정 로직)
- Node.js 내장 테스트 러너 `node --test` (프론트 API 연동·업로드·화면 흐름·결과·학기 진행도)

### 배포

- Render (프론트 정적 사이트, 백엔드 Docker 웹 서비스), Neon (PostgreSQL)

### 최적화

- Phase 3에서 검토 (규칙 기반 필터링 우선, OR-Tools는 현재 스택에 미포함)

## 프로젝트 구조

```text
project-root/
├── README.md
├── CONTRIBUTING.md
├── docker-compose.yml   # 로컬 백엔드·DB 실행
├── render.yaml          # 배포 설정 (Render)
├── docs/
│   ├── project-plan.md       # 배경·목표·Phase 로드맵
│   ├── requirements.md       # 상세 기능/데이터 요구사항
│   ├── api-spec.md           # API 요청/응답 형식
│   ├── db-schema.md          # DB 스키마
│   ├── db-setup.md           # DB 개발 가이드(마이그레이션·시드)
│   ├── data-verification.md  # 졸업요건 데이터 원본 대조 기록
│   └── course-matching.md    # 과목 매칭 안내
├── frontend/            # React + Vite
├── backend/             # FastAPI, Alembic, 시드·테스트
└── samples/             # 가상 학생 성적 파일(데모용)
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
기본값은 가상 응답(mock) 모드이며, 실제 서버에 연결하려면 위 [빠른 실행](#빠른-실행-시연채점용)을 따른다.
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

실제 백엔드·DB와 프론트를 연결해 업로드부터 시뮬레이션까지 확인하는 순서는 위 [빠른 실행](#빠른-실행-시연채점용)을 따른다. 명령별 설명은 [DB 개발 가이드](docs/db-setup.md#검증된-초기-데이터-입력-및-조회)에 있다. 프론트는 `frontend/.env.example`을 `frontend/.env`로 복사해 `VITE_API_MODE=http`로 바꿔 두어도 된다.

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

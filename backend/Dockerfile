FROM python:3.12-slim

WORKDIR /app

# psycopg2-binary가 일부 플랫폼에서 소스 빌드가 필요할 수 있어 최소 빌드 패키지를 설치한다.
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml alembic.ini ./
COPY alembic ./alembic
COPY app ./app
COPY scripts ./scripts
COPY tests ./tests

EXPOSE 8000

# 배포(Render 등) 기본 실행: DB 마이그레이션·공식 시드 적용 후 서버 시작. 포트는 PORT 환경변수(없으면 8000).
# 접근 로그는 끈다(배포 프록시 뒤에서 사용자 IP가 남지 않게). 오류 로그는 그대로 남는다.
# 로컬 docker-compose는 compose 파일의 command로 --reload 개발 서버를 따로 띄운다.
CMD ["sh", "-c", "python -m scripts.prepare_db && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log"]

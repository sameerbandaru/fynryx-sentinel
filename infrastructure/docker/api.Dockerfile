FROM python:3.12.8-slim

WORKDIR /app
COPY pyproject.toml pytest.ini ./
COPY services ./services
COPY packages ./packages

RUN pip install --no-cache-dir \
    fastapi uvicorn sqlalchemy alembic "psycopg[binary]" pydantic \
    argon2-cffi minio redis httpx

ENV PYTHONPATH=/app/services/api:/app/services/orchestrator:/app/packages/contracts/python:/app/packages/runtime

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "services/api"]

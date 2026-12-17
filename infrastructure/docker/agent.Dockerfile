FROM python:3.12.8-slim

WORKDIR /app
COPY services ./services
COPY packages ./packages

RUN pip install --no-cache-dir sqlalchemy "psycopg[binary]" redis pydantic httpx playwright

ENV PYTHONPATH=/app/services/agent:/app/services/orchestrator:/app/packages/contracts/python:/app/packages/runtime

CMD ["python", "services/agent/worker.py"]

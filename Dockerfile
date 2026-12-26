FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PYTHONPATH=/app/src

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install ".[api,postgres,ui]"

COPY config ./config
COPY askdata_skills ./askdata_skills
COPY eval ./eval
COPY scripts ./scripts
COPY .env.example ./

EXPOSE 8000 8501

CMD ["uvicorn", "askdata.main:app", "--host", "0.0.0.0", "--port", "8000"]

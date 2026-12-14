
FROM python:3.12-slim

LABEL org.opencontainers.image.title="GeneWeaver"
LABEL org.opencontainers.image.description="Computational genomics research platform"
LABEL org.opencontainers.image.version="0.1.0"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /opt/geneweaver

RUN groupadd --system geneweaver \
    && useradd --system \
        --gid geneweaver \
        --create-home \
        geneweaver

COPY pyproject.toml README.md ./

COPY app/ ./app/
COPY alembic/ ./alembic/
COPY alembic.ini ./
COPY data/sample/test_genome.fasta ./data/sample/test_genome.fasta

RUN python -m pip install --no-cache-dir ".[database,cache]"

RUN chown -R geneweaver:geneweaver /opt/geneweaver

USER geneweaver

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s \
    --start-period=30s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3).close()"

CMD ["python", "-m", "uvicorn", "app.main:app", \
     "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "1"]

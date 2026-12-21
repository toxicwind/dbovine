# Multi-stage CPU-only reproducible container for DBovine.
# Runs pytest and a quick CPU benchmark smoke check with zero host leaks.
FROM python:3.12-slim AS builder

WORKDIR /build
COPY pyproject.toml requirements.txt README.md LICENSE ./
COPY ast_index.py bench.py dbovine_cli.py dpf.py ipir_sp_backend.py \
     mcp_server.py pir.py pir_matrix.py pir_server.py race.py simple_pir.py ./

RUN python -m pip install --no-cache-dir --upgrade pip \
 && pip install --no-cache-dir --prefix=/install -r requirements.txt \
 && pip install --no-cache-dir --prefix=/install --no-deps .

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --shell /bin/bash dbovine
WORKDIR /app

COPY --from=builder /install /usr/local
COPY pyproject.toml requirements.txt README.md LICENSE ./
COPY ast_index.py bench.py dbovine_cli.py dpf.py ipir_sp_backend.py \
     mcp_server.py pir.py pir_matrix.py pir_server.py race.py simple_pir.py ./
COPY gpu/ ./gpu/
COPY tests/ ./tests/

USER dbovine

CMD ["sh", "-c", "python -m pytest -q && python bench.py --skip-ipir-sp --dpf-sizes 256 --simple-sizes 65536 --samples 1"]

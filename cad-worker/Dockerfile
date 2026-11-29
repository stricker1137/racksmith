FROM debian:trixie-slim AS base
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    PATH=/opt/racksmith/bin:$PATH \
    PYTHONPATH=/app/backend:/usr/lib/freecad-python3/lib \
    LD_LIBRARY_PATH=/usr/lib/freecad-python3/lib \
    XDG_CONFIG_HOME=/tmp/racksmith-config XDG_CACHE_HOME=/tmp/racksmith-cache \
    RACKSMITH_FREECAD_PYTHON=/usr/bin/python3
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends freecad-python3 python3-venv ca-certificates \
    && rm -rf /var/lib/apt/lists/* && python3 -m venv /opt/racksmith \
    && useradd --system --create-home racksmith
COPY cad-worker/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && /usr/bin/python3 -c 'import FreeCAD, Part; assert Part.makeBox(1, 1, 1).isValid()'
COPY backend/racksmith ./backend/racksmith
COPY cad-worker ./cad-worker

FROM base AS test
COPY pyproject.toml .
COPY tests ./tests
COPY backend/requirements.txt requirements-test.txt
RUN pip install --no-cache-dir pytest -r requirements-test.txt
USER racksmith
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/integration/test_freecad.py"]

FROM base AS production
USER racksmith
EXPOSE 8100
CMD ["python", "-m", "uvicorn", "service:app", "--app-dir", "/app/cad-worker", "--host", "0.0.0.0", "--port", "8100"]

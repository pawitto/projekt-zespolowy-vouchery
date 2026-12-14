FROM python:3.14-slim
WORKDIR /srv
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN python -m pip install --no-cache-dir uv==0.13.13
COPY projekt/pyproject.toml projekt/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
ENV PATH="/srv/.venv/bin:${PATH}"
COPY projekt/voucherhub_v2/ ./voucherhub_v2/
COPY lokalnie/*.py ./lokalnie/
USER 65534:65534
CMD ["uvicorn", "lokalnie.server:build_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

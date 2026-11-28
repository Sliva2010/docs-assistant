FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

RUN useradd --create-home --uid 1000 app
COPY pyproject.toml ./
COPY docs_assistant ./docs_assistant
RUN pip install --no-cache-dir . && mkdir -p /app/data && chown app:app /app/data
COPY demo ./demo

USER app
EXPOSE 8000
CMD ["python", "-m", "docs_assistant", "--host", "0.0.0.0", "--port", "8000", "--seed", "demo"]

FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MURMUR_DATA_DIR=/app/data

RUN useradd --create-home --uid 10001 murmur

COPY pyproject.toml README.md LICENSE ./
COPY src ./src
COPY evals ./evals
COPY streamlit_app ./streamlit_app
COPY .streamlit ./.streamlit

RUN pip install --no-cache-dir ".[dashboard]" \
    && mkdir -p /app/data \
    && chown -R murmur:murmur /app

USER murmur
EXPOSE 4317 4318
CMD ["python", "-m", "murmur.serve"]

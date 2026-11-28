FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY alembic ./alembic
COPY app ./app

# Usuario sin privilegios; el directorio de claves solo es accesible para él.
RUN useradd --system --uid 10001 ca \
    && mkdir -p /data/keys && chown ca:ca /data/keys && chmod 700 /data/keys
USER ca

EXPOSE 8000
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]

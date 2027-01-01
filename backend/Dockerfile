FROM python:3.12-slim

WORKDIR /app

COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r /app/backend/requirements.txt

COPY backend /app/backend
COPY samples /app/samples
COPY ml/results /app/ml/results

ENV PYTHONPATH=/app
ENV SKILLPROOF_DB_PATH=/app/data/skillproof.db
ENV SKILLPROOF_SAMPLES_DIR=/app/samples

RUN mkdir -p /app/data

EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

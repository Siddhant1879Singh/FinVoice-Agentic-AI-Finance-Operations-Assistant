FROM python:3.11-slim

WORKDIR /app

# Install system dependencies for PyMuPDF, RapidOCR/OpenCV, psycopg
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libgl1 \
    libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN mkdir -p storage/uploads storage/policies storage/faiss_index

EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && (python -m app.database.seed || echo 'Seed failed, continuing') && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]

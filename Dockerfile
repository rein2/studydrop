FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend backend
RUN mkdir -p data uploads
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

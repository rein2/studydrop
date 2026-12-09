FROM node:22-bookworm-slim AS codex
RUN npm install -g @openai/codex@0.175.0
FROM python:3.11-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY --from=codex /usr/local/bin/node /usr/local/bin/node
COPY --from=codex /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -s /usr/local/lib/node_modules/@openai/codex/bin/codex.js /usr/local/bin/codex
WORKDIR /app
COPY backend/requirements.txt /app/backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend /app/backend
RUN mkdir -p /app/data /app/uploads
COPY backend/codex-config.toml /app/codex-auth/config.toml
CMD ["uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]

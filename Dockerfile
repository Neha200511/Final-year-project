# Stage 1: Build React frontend
FROM node:20-alpine AS frontend-builder
WORKDIR /app/frontend

COPY child-safe-platform/frontend/package*.json ./
RUN npm ci

COPY child-safe-platform/frontend/ ./
RUN npm run build

# Stage 2: Python backend + ONNX ML classifier
FROM python:3.11-slim

RUN useradd -m -u 1000 user
WORKDIR /app

# Install Python dependencies
COPY child-safe-platform/backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

# Copy backend, ml, scripts, and data
COPY child-safe-platform/ ./
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Ensure non-root user (UID 1000, required by Hugging Face Spaces) owns app & cache
ENV HOME=/home/user \
    HF_HOME=/home/user/.cache/huggingface \
    PYTHONUNBUFFERED=1 \
    PORT=7860

RUN mkdir -p /home/user/.cache/huggingface /app/data /app/ml/model \
    && chown -R user:user /app /home/user

USER user

# Download quantized multilingual ONNX embedder and train classifier artifacts
RUN python -m ml.embeddings && python -m ml.train

EXPOSE 7860
CMD ["sh", "-c", "uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-7860}"]

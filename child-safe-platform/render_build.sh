#!/usr/bin/env bash
set -o errexit

echo "=== Installing Node.js 22 LTS for frontend build ==="
NODE_VERSION="v22.14.0"
curl -fsSL "https://nodejs.org/dist/${NODE_VERSION}/node-${NODE_VERSION}-linux-x64.tar.xz" | tar -xJ -C /tmp
export PATH="/tmp/node-${NODE_VERSION}-linux-x64/bin:$PATH"

echo "=== Building React frontend ==="
cd frontend
rm -rf node_modules package-lock.json
npm install --no-audit --no-fund --include=optional
npm run build
cd ..

echo "=== Installing Python dependencies ==="
pip install --no-cache-dir -r backend/requirements.txt

echo "=== Fetching lightweight ONNX embedder & training classifier ==="
python -m ml.embeddings
python -m ml.train

echo "=== Render build complete ==="

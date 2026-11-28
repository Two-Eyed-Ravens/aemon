#!/usr/bin/env bash
# Starts llama.cpp on the GPU (aemon-8b merged and quantized to 4 bits, one file) and the app on port 7860.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
export CODE_REVISION="$(cat REVISION 2>/dev/null || echo unknown)"
/opt/llama/llama-server -m /opt/model/aemon-8b-Q4_K_M.gguf \
  -ngl 99 -c 16384 --parallel 2 --jinja --reasoning-format none --host 127.0.0.1 --port 8091 --no-webui \
  2>&1 | sed -u 's/^/[llama] /' &
echo "aemon-8b demo: model server starting on the GPU, app on port ${PORT:-7860}"
exec /opt/venv/bin/python -m uvicorn server:app --host 0.0.0.0 --port "${PORT:-7860}" --app-dir app --log-level info --proxy-headers --forwarded-allow-ips "*"

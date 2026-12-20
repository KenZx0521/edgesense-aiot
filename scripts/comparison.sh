#!/usr/bin/env bash
# Launch only the two pinned local services. Stop only processes created here.
set -euo pipefail
: "${WEIGHTS:=artifacts/phase4/d3-mini}"
: "${LLAMA_SERVER:=llama-server}"
mkdir "$OUT"
python3 -c 'import sys; from pathlib import Path; from models.systemone import verify; verify("d3-mini", Path(sys.argv[1]))' "$WEIGHTS"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv > "$OUT/gpu.txt"
id=$(docker run --rm --detach --gpus all -p 127.0.0.1:11434:11434 \
    -e OLLAMA_NO_CLOUD=1 -e OLLAMA_MAX_LOADED_MODELS=1 \
    -v edgesense-p0-models:/root/.ollama:ro \
    "$(docker compose -f infra/compose.models.yaml config --images)")
cleanup() {
    if [[ -n ${pid:-} ]]; then
        kill "$pid" 2>/dev/null || true
        wait "$pid" || true
    fi
    docker stop "$id" >/dev/null
}
trap cleanup EXIT
"$LLAMA_SERVER" --offline --no-ui --host 127.0.0.1 --port 11436 --no-mmproj \
    -m "$WEIGHTS/vllm-d3-mini-Q4_K_M.gguf" -a d3-mini -c 1024 -b 1024 -ub 1024 -np 1 -ngl 24 \
    > "$OUT/llama.log" 2>&1 &
pid=$!
curl -fsS --retry 30 --retry-all-errors --retry-delay 1 http://127.0.0.1:11436/health
kill -0 "$pid"
curl -fsS --retry 10 --retry-all-errors --retry-delay 1 http://127.0.0.1:11434/api/version
python3 -m models.comparison "$OUT" "$WEIGHTS" "$pid" "$id"

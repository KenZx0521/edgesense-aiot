#!/usr/bin/env bash
set -euo pipefail
: "${OUT:?}"
compose=(docker compose -p edgesense-p0-inference -f infra/compose.models.yaml)
api=http://127.0.0.1:11434

cleanup() {
    if [[ $? != 0 ]]; then
        "${compose[@]}" logs --no-color > "$OUT/ollama.log" || true
    fi
    "${compose[@]}" down
}
trap cleanup EXIT
"${compose[@]}" up -d
"${compose[@]}" images
curl --retry 20 --retry-delay 2 --retry-all-errors --max-time 5 -fsS \
    "$api/api/version" -o "$OUT/ollama-version.json"
jq -e '.version' "$OUT/ollama-version.json"
for model in d1-omni:600m qwen2.5:1.5b; do
    if ! "${compose[@]}" exec -T ollama ollama show "$model" >/dev/null 2>&1; then
        echo "Downloading $model"
        curl -fsS "$api/api/pull" -d "{\"model\":\"$model\",\"stream\":false}" \
            -o "$OUT/pull-${model%:*}.json"
        jq -e 'if .error then error(.error) else .status == "success" end' "$OUT/pull-${model%:*}.json"
    fi
done
docker run --rm --network "container:$("${compose[@]}" ps -q ollama)" \
    --user "$(id -u):$(id -g)" -e OUT -v "$PWD:/work" \
    "$IMAGE" /opt/app/.venv/bin/python scripts/check_models.py

#!/usr/bin/env bash
set -euo pipefail
: "${IMAGE:?}" "${OUT:?}"
dev=(docker run --rm --user "$(id -u):$(id -g)" -e OUT -v "$PWD:/work" "$IMAGE")

data() {
    cat /etc/os-release
    uname -m
    nproc
    free -h
    df -h . /var
    docker version
    docker compose version
    "${dev[@]}" bash -ec '
        source /opt/app/.venv/bin/activate
        cat /etc/os-release
        test "$(uname -m)" = x86_64
        python -V
        uv --version
        cmake --version
        dtc --version
        ninja --version
        git --version
        dpkg --compare-versions "$(cmake --version | head -1 | cut -d" " -f3)" ge 3.28
        dpkg --compare-versions "$(dtc --version | cut -d" " -f3)" ge 1.4.6
        uv pip check --python "$VIRTUAL_ENV/bin/python"
        uv pip freeze --python "$VIRTUAL_ENV/bin/python" > "$OUT/app-requirements.txt"
        python -c "import numpy, pandas, sklearn, serial, paho.mqtt.client, fastapi, uvicorn, psycopg, pytest"
        echo "Application imports OK"
        python scripts/check_data.py
        sha256sum -c "$OUT/uci.sha256"
    '
}

stage() {
    local name=$1
    shift
    echo "[$(date -u +%FT%TZ)] $name"
    "$@"
    echo "$name PASS"
}

date -u +%FT%TZ
echo "$IMAGE"
case "$1" in
    phase0|data) stage P0-01 data ;;
esac
case "$1" in
    phase0|toolchain|test-hello|test-fw) stage P0-02 "${dev[@]}" bash scripts/firmware.sh toolchain ;;
esac
case "$1" in
    phase0|test-hello|test-fw) stage P0-03 "${dev[@]}" bash scripts/firmware.sh build ;;
esac
case "$1" in
    phase0|services) stage P0-04 bash scripts/services.sh ;;
esac
case "$1" in
    phase0|models) stage P0-05 bash scripts/models.sh ;;
esac
if [[ "$1" == test ]]; then
    "${dev[@]}" /opt/app/.venv/bin/python -m pytest -q
fi

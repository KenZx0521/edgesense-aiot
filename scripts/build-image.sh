#!/usr/bin/env bash
set -euo pipefail
: "${IMAGE:?}"
if docker image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "Using $IMAGE"
    exit 0
fi

mkdir -p .phase0
base=https://github.com/zephyrproject-rtos/sdk-ng/releases/download/v1.0.1
while read -r digest filename; do
    cached=".phase0/$filename"
    if ! echo "$digest  $cached" | sha256sum --check --status; then
        curl --retry 3 -fLsS "$base/$filename" -o "$cached.part"
        echo "$digest  $cached.part" | sha256sum --check
        mv "$cached.part" "$cached"
    fi
done < firmware/sdk.sha256
docker build --progress plain -f infra/Dockerfile -t "$IMAGE" .

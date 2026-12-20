#!/usr/bin/env bash
set -euo pipefail
umask 077
mkdir -p "$OUT"
python3 -m sim.authorization "$OUT/authorization.csv"
cp "${P2_DIR:?set P2_DIR to a successful Phase 2 batch}/console.log" "$OUT/console.log"
export P3_DIR="$PWD/$OUT" P3_USER="$(id -u):$(id -g)"
for name in ADMIN WRITER READER UI MQ SIM; do
    export "P3_$name=$(openssl rand -hex 24)"
done
compose=(docker compose -p "edgesense-s5-$(openssl rand -hex 8)" -f infra/compose.phase3.yaml -f infra/compose.safety.yaml)
trap '"${compose[@]}" down' EXIT
"${compose[@]}" up -d --wait db mq
"${compose[@]}" run --rm -T job backend.store
"${compose[@]}" up -d --wait api
"${compose[@]}" run --rm -T job sim.safety

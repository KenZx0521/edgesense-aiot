#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${P2_DIR:?set P2_DIR to a successful Phase 2 batch}"
mkdir -p "$OUT"
export P4_DIR="$PWD/$OUT" P4_USER="$(id -u):$(id -g)"
C_SECRET=$(openssl rand -hex 24)
export C_SECRET
compose=(docker compose -p "edgesense-c2-$(openssl rand -hex 8)" -f infra/compose.traffic.yaml)
trap '"${compose[@]}" down' EXIT
"${compose[@]}" up -d --wait mq
args=("$P2_DIR")
if [[ -n ${BOARD_DIR:-} ]]; then args+=(--board "$BOARD_DIR"); fi
if [[ ${SMOKE:-0} == 1 ]]; then args+=(--smoke); fi
"${compose[@]}" run --rm -T trial "${args[@]}" | tee "$OUT/run.log"

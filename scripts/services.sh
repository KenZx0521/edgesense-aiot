#!/usr/bin/env bash
set -euo pipefail
umask 077
: "${OUT:?}"
export P0_DB_PASSWORD P0_UI_PASSWORD
P0_DB_PASSWORD=$(openssl rand -hex 20)
P0_UI_PASSWORD=$(openssl rand -hex 20)
compose=(docker compose -p "edgesense-probe-$(openssl rand -hex 6)" -f infra/compose.probe.yaml)

cleanup() {
    if [[ $? != 0 ]]; then
        "${compose[@]}" logs --no-color > "$OUT/services.log" || true
    fi
    "${compose[@]}" down -v
}
"${compose[@]}" config -q
trap cleanup EXIT
"${compose[@]}" up -d --wait --wait-timeout 120
"${compose[@]}" ps
"${compose[@]}" images
"${compose[@]}" exec -T mq mosquitto_pub -t p0/test -m ok -r
mqtt=$("${compose[@]}" exec -T mq mosquitto_sub -t p0/test -C 1 -W 5)
echo "MQTT $mqtt"
[[ "$mqtt" == ok ]]
sql=$("${compose[@]}" exec -T db psql -U postgres -Atc 'SELECT 1')
echo "SQL $sql"
[[ "$sql" == 1 ]]
curl --retry 20 --retry-delay 2 --retry-all-errors --max-time 5 -fsS \
    http://127.0.0.1:13000/api/health -o "$OUT/grafana.json"
jq -e '.database == "ok"' "$OUT/grafana.json"

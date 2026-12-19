#!/usr/bin/env bash
# Use a dedicated broker per test. Only the physical test publishes a host port.
set -euo pipefail
: "${BATCH:?set BATCH to the mqtt-build directory}" "${IMAGE:?}"
name=edgesense-mqtt-$$
mount=()
if [[ $1 == mqtt-boost || $1 == mqtt-rounds ]]; then
    : "${RUN_ID:?choose the same fresh run ID as the UART replay}"
    if [[ $(wc -l < "$BATCH/passwords") -ne 3 ]]; then
        echo "BOOST needs a controller account. Use a new mqtt-build batch." >&2
        exit 1
    fi
fi
if [[ $1 == mqtt-board || $1 == mqtt-boost || $1 == mqtt-rounds ]]; then
    ip=$(cat "$BATCH/broker.ip")
    [[ $ip =~ ^(10\.|172\.(1[6-9]|2[0-9]|3[01])\.|192\.168\.)[0-9.]+$ ]]
    mount=(-p "$ip:1883:1883")
fi
dest="$BATCH/$1-$(date -u +%Y%m%dT%H%M%S%NZ)"
mkdir "$dest"
echo "Evidence: $dest"
broker=$(awk '/image: eclipse-mosquitto:/{print $2}' infra/compose.probe.yaml)
docker network create "$name" >/dev/null
cleanup() {
    docker logs "$name" > "$dest/broker.log" 2>&1 || true
    docker container rm -f "$name" >/dev/null || true
    docker network rm "$name" >/dev/null
}
trap cleanup EXIT
user="$(id -u):$(id -g)"
docker run -d --name "$name" --network "$name" --network-alias mq \
    "${mount[@]}" --user "$user" -v "$PWD/infra:/config:ro" -v "$PWD/$BATCH/passwords:/passwords:ro" "$broker" sh -ec '
    cp /config/acl.json /tmp/acl.json
    for user in h753zi observer controller; do
        if ! read -r password; then
            # P2-05 batches only provisioned the board and observer.
            test "$user" = controller
            mosquitto_ctrl -f /tmp/acl.json dynsec disableClient controller
            break
        fi
        mosquitto_ctrl -f /tmp/acl.json dynsec setClientPassword "$user" "$password"
    done < /passwords
    unset password
    exec mosquitto -c /config/mosquitto.conf'
docker run --rm --user "$user" --network "$name" -e RUN_ID -v "$PWD:/work" "$IMAGE" \
    /opt/app/.venv/bin/python -u -m replay.mqtt "$1" "$dest"
docker logs "$name" > "$dest/broker.log" 2>&1
# Both the 3.1.1 and 5 clients must be denied, even though 3.1.1 still sends a PUBACK.
test "$(grep -c 'Denied PUBLISH .*edgesense/v1/other/telemetry' "$dest/broker.log")" -eq 2
echo "MQTT ACL PASS"

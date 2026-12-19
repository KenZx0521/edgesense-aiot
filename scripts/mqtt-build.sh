#!/usr/bin/env bash
set -euo pipefail
: "${OUT:?}" "${BROKER_IP:?}"
umask 077
mkdir -p "$OUT"
cfg=$(realpath "$OUT")
/opt/app/.venv/bin/python -m replay.provision "$OUT" "$BROKER_IP"
sha256sum firmware/{CMakeLists.txt,prj.conf,mqtt.conf,boards/*,src/*} "$OUT/mqtt_config.h" > "$OUT/sources.sha256"
version=$(sha256sum "$OUT/sources.sha256" | cut -c1-16)
echo "$version" | tee "$OUT/version.txt"
west build -p always -b nucleo_h753zi -d "$OUT/stm32" firmware -- \
    -DEXTRA_CONF_FILE=mqtt.conf -DES_VERSION="$version" -DES_MQTT_CONFIG="$cfg" 2>&1 | tee "$OUT/stm32.log"
sha256sum "$OUT"/stm32/zephyr/zephyr.{elf,hex} > "$OUT/images.sha256"

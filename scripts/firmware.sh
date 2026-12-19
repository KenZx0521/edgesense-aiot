#!/usr/bin/env bash
set -euo pipefail
: "${OUT:?}"
if [[ "$1" == toolchain ]]; then
    uv pip check --python "$VIRTUAL_ENV/bin/python"
    uv pip freeze --python "$VIRTUAL_ENV/bin/python" > "$OUT/fw-requirements.txt"
    west --version
    git -C "$ZEPHYR_BASE" describe --tags --exact-match
    git -C "$ZEPHYR_BASE" rev-parse HEAD | tee "$OUT/zephyr-commit.txt"
    west manifest --freeze > "$OUT/west-frozen.yml"
    diff /opt/west-frozen.yml "$OUT/west-frozen.yml"
    echo "$ZEPHYR_SDK_INSTALL_DIR"
    cat "$ZEPHYR_SDK_INSTALL_DIR/sdk_version"
    "$ZEPHYR_SDK_INSTALL_DIR/gnu/arm-zephyr-eabi/bin/arm-zephyr-eabi-gcc" --version
    qemu=$(find "$ZEPHYR_SDK_INSTALL_DIR/hosttools" -name qemu-system-arm -print -quit)
    echo "$qemu"
    "$qemu" --version
    exit 0
fi

build() {
    local board=$1 dest=$2
    echo "Building $board"
    west build -p always -b "$board" -d "$OUT/$dest" "$ZEPHYR_BASE/samples/hello_world" \
        2>&1 | tee "$OUT/$dest.log"
    file "$OUT/$dest/zephyr/zephyr.elf" | tee -a "$OUT/elf.txt" | grep -E 'ELF 32-bit .* ARM,'
}
build mps2/an385 qemu
build nucleo_h753zi stm32

# Send QEMU's monitor escape after boot. A missing greeting must fail the probe.
(sleep 5; printf '\001x') | timeout -k 3 30 west build -d "$OUT/qemu" -t run \
    2>&1 | tee "$OUT/console.log"
grep -Fq 'Hello World! mps2/an385' "$OUT/console.log"

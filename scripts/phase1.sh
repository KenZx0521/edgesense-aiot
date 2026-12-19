#!/usr/bin/env bash
# Inside the Phase 0 development image.
set -euo pipefail
: "${OUT:?}"
app=/opt/app/.venv/bin/python

"$app" -m replay.fixtures "$OUT"
qemu_args=()
if [[ $1 == phase2 ]]; then
    "$app" -m replay.features "$OUT"
    "$app" -m replay.commands "$OUT"
    qemu_args+=(-DES_TEST_FEATURES=ON -DES_TEST_COMMANDS=ON)
    sha256sum replay/*.py scripts/phase1.sh "$OUT"/features_{reference.csv,schema.json} > "$OUT/features.sha256"
fi
sha256sum "$OUT"/*.bin > "$OUT/fixtures.sha256"
if [[ $1 == data ]]; then
    exit 0
fi

"$app" -m pytest -q
bash scripts/firmware.sh toolchain
sha256sum firmware/{CMakeLists.txt,prj.conf,boards/*,src/*} > "$OUT/sources.sha256"
version=$(sha256sum "$OUT/sources.sha256" | cut -c1-16)
echo "$version" | tee "$OUT/version.txt"

build() {
    local board=$1 dest=$2
    shift 2
    west build -p always -b "$board" -d "$OUT/$dest" firmware -- \
        -DES_VERSION="$version" "$@" 2>&1 | tee "$OUT/$dest.log"
    local elf="$OUT/$dest/zephyr/zephyr.elf"
    file "$elf" | tee -a "$OUT/elf.txt" | grep -E 'ELF 32-bit .* ARM,'
    grep -aFq "ER$version" "$elf"
    sha256sum "$elf" >> "$OUT/elf.sha256"
}

build mps2/an385 qemu -DFIXTURES="$(realpath "$OUT")" "${qemu_args[@]}"
build nucleo_h753zi stm32
sha256sum -c "$OUT/sources.sha256" "$OUT/fixtures.sha256"
timeout -k 3 120 "$app" -m replay.verify "$OUT"
if [[ $1 == phase2 ]]; then
    sha256sum -c "$OUT/features.sha256"
    "$app" -m replay.verify_features "$OUT"
    "$app" -m replay.verify_commands "$OUT"
fi

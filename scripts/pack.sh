#!/usr/bin/env bash
set -euo pipefail
: "${IMAGE:?}"
mkdir -p artifacts
file=artifacts/edgesense-phase0.tar
images=("$IMAGE")
# Save each pinned image with its own tag so Docker can restore its repository.
for spec in infra/compose.*.yaml; do
    refs=$(P0_DB_PASSWORD=placeholder P0_UI_PASSWORD=placeholder \
        docker compose -f "$spec" config --images)
    for ref in $refs; do
        docker image inspect "$ref" >/dev/null 2>&1 || docker pull "$ref"
        repo=${ref%@*}
        digest=${ref##*:}
        tag="${repo%:*}:edgesense-${digest:0:16}"
        docker image tag "$ref" "$tag"
        images+=("$tag")
    done
done
docker image save -o "$file.part" "${images[@]}"
mv "$file.part" "$file"
sha256sum "$file" | tee "$file.sha256"

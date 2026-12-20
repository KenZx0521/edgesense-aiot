#!/usr/bin/env bash
# Use a dedicated Compose project per evidence batch. Preserve its database on down.
set -euo pipefail
umask 077
: "${IMAGE:?}"
base=artifacts/phase3
mkdir -p "$base"
if [[ $1 == up && -z ${P3_BATCH:-} ]]; then
    batch=$(date -u +%Y%m%dT%H%M%S%NZ)
    mkdir "$base/$batch"
    {
        echo "COMPOSE_PROJECT_NAME=edgesense-p3-${batch,,}"
        echo "P3_DIR=$PWD/$base/$batch"
        echo "P3_USER=$(id -u):$(id -g)"
        for name in ADMIN WRITER READER UI MQ SIM; do
            echo "P3_$name=$(openssl rand -hex 24)"
        done
    } > "$base/$batch/.env"
else
    batch=${P3_BATCH:-$(cat "$base/current")}
fi
out="$base/$batch"
echo "Evidence: $out"
compose=(docker compose --env-file "$out/.env" -f infra/compose.phase3.yaml)
job() {
    "${compose[@]}" run --rm -T job "$@"
}
case "$1" in
    up)
        "${compose[@]}" up -d --wait db
        job backend.store
        "${compose[@]}" up -d --wait api ui
        echo "$batch" > "$base/current"
        "${compose[@]}" images > "$out/images.txt"
        ;;
    check)
        if [[ ! -f data/raw/uci.zip ]]; then
            OUT="$out" bash scripts/phase0.sh data
        fi
        {
            job pytest -q -p no:cacheprovider
            job sim.checks identity
            job sim.checks ordering
            job sim.trace
            job sim.dashboard
            job models.split /evidence
            cmp data/split.csv "$out/split.csv"
            cmp data/split.json "$out/split.json"
            job models.experiment train /evidence
            job models.experiment validate /evidence
            cmp models/locked.json "$out/model.json"
            job backend.classify /evidence
            job sim.trace --scored
            job sim.load --smoke
        } 2>&1 | tee "$out/check.log"
        ;;
    s4)
        job sim.load 2>&1 | tee "$out/s4.log"
        ;;
    report)
        # Select the specified run directory or the newest attempt, even if incomplete.
        batches=("$out"/s4/*)
        trial=${S4_TRIAL:-$(basename "${batches[-1]}")}
        job sim.report "/evidence/s4/$trial"
        ;;
    watch)
        job backend.classify /evidence --watch
        ;;
    down)
        "${compose[@]}" down
        ;;
    *)
        echo "Unknown phase3 command: $1" >&2
        exit 2
        ;;
esac

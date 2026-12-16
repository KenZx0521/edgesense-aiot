SHELL := /bin/bash
.DEFAULT_GOAL := phase0

inputs := infra/Dockerfile .dockerignore pyproject.toml uv.lock firmware/west.yml firmware/requirements.lock firmware/sdk.sha256
export IMAGE := edgesense-dev:$(shell sha256sum $(inputs) | sha256sum | cut -c1-16)
export OUT := artifacts/phase0/$(shell date -u +%Y%m%dT%H%M%S%NZ)

.PHONY: phase0 setup data toolchain test-fw services models test shell pack restore
setup:
	bash scripts/build-image.sh

phase0 data toolchain test-fw models test: setup
phase0 data toolchain test-fw services models test:
	@mkdir -p "$(OUT)"
	@echo "Evidence: $(OUT)"
	@set -o pipefail; bash scripts/phase0.sh "$@" 2>&1 | tee "$(OUT)/run.log"

shell: setup
	docker run --rm -it --user "$$(id -u):$$(id -g)" -v "$$PWD:/work" "$(IMAGE)" bash

pack: setup
	bash scripts/pack.sh

restore:
	sha256sum -c artifacts/edgesense-phase0.tar.sha256
	tar -xOf artifacts/edgesense-phase0.tar manifest.json | jq -e --arg image "$(IMAGE)" 'any(.[].RepoTags[]; . == $$image)'
	docker image load -i artifacts/edgesense-phase0.tar
	docker image inspect "$(IMAGE)" --format '{{.Id}}'

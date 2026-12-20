SHELL := /bin/bash
.DEFAULT_GOAL := phase0

inputs := infra/Dockerfile .dockerignore pyproject.toml uv.lock firmware/west.yml firmware/requirements.lock firmware/sdk.sha256
export IMAGE := edgesense-dev:$(shell sha256sum $(inputs) | sha256sum | cut -c1-16)
export OUT := artifacts/phase0/$(shell date -u +%Y%m%dT%H%M%S%NZ)

.PHONY: phase0 phase1 phase2 setup data toolchain test-fw test-hello services models test shell pack restore board replay h1
setup:
	bash scripts/build-image.sh

phase0 toolchain test-hello models test: setup
phase0 toolchain test-hello services models test:
	@mkdir -p "$(OUT)"
	@echo "Evidence: $(OUT)"
	@set -o pipefail; bash scripts/phase0.sh "$@" 2>&1 | tee "$(OUT)/run.log"

test-fw: phase2
phase1 data: export OUT := artifacts/phase1/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase2: export OUT := artifacts/phase2/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase1 phase2 data: setup
	@mkdir -p "$(OUT)"
	@echo "Evidence: $(OUT)"
	@set -eo pipefail; \
	    { git rev-parse HEAD; git status --short; } | tee "$(OUT)/run.log"; \
	    bash scripts/phase0.sh data 2>&1 | tee -a "$(OUT)/run.log"; \
	    docker run --rm --user "$$(id -u):$$(id -g)" -e OUT -v "$$PWD:/work" \
	        "$(IMAGE)" bash scripts/phase1.sh "$@" 2>&1 | tee -a "$(OUT)/run.log"

board replay h1: setup
	@set -eu; : "$${PORT:?set PORT to the ST-LINK VCP}" "$${BATCH:?set BATCH to the firmware evidence directory}"; \
	port=$$(realpath -e "$$PORT"); test -c "$$port"; \
	args=(); if [[ "$@" == replay ]]; then \
	    args=(--run-id "$${RUN_ID:?choose a new run ID}" --start "$${START:-1}" --cycles "$${CYCLES:-2}"); \
	elif [[ "$@" == h1 ]]; then \
	    args=(--run-id "$${RUN_ID:?choose a new run ID}" --h1); \
	fi; \
	docker run --rm --user "$$(id -u):$$(id -g)" --group-add "$$(stat -c %g "$$port")" \
	    --device "$$port:$$port:rw" -v "$$PWD:/work" "$(IMAGE)" \
	    /opt/app/.venv/bin/python -m replay.board "$$BATCH" "$$port" "$${args[@]}"

shell: setup
	docker run --rm -it --user "$$(id -u):$$(id -g)" -v "$$PWD:/work" "$(IMAGE)" bash

pack: setup
	bash scripts/pack.sh

restore:
	sha256sum -c artifacts/edgesense-phase0.tar.sha256
	tar -xOf artifacts/edgesense-phase0.tar manifest.json | jq -e --arg image "$(IMAGE)" 'any(.[].RepoTags[]; . == $$image)'
	docker image load -i artifacts/edgesense-phase0.tar
	docker image inspect "$(IMAGE)" --format '{{.Id}}'

.PHONY: mqtt-build
mqtt-build: export OUT := artifacts/mqtt/$(shell date -u +%Y%m%dT%H%M%S%NZ)
mqtt-build: setup
	@echo "Evidence: $(OUT)"
	docker run --rm --user "$$(id -u):$$(id -g)" -e OUT -e BROKER_IP \
	    -v "$$PWD:/work" "$(IMAGE)" bash scripts/mqtt-build.sh

.PHONY: mqtt-test mqtt-board mqtt-boost mqtt-rounds
mqtt-test mqtt-board mqtt-boost mqtt-rounds: setup
	bash scripts/mqtt.sh "$@"

.PHONY: phase3 phase3-up phase3-check phase3-s4 phase3-report phase3-watch phase3-down
phase3: phase3-up
	bash scripts/phase3.sh check
	bash scripts/phase3.sh s4

phase3-up: setup
phase3-up phase3-check phase3-s4 phase3-report phase3-watch phase3-down:
	bash scripts/phase3.sh $(@:phase3-%=%)

.PHONY: phase4-dev
phase4-dev: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-dev:
	@echo "Evidence: $(OUT)"
	python3 -m models.baseline "$(OUT)"

.PHONY: phase4-systemone
phase4-systemone: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-systemone:
	@echo "Evidence: $(OUT)"
	python3 -m models.systemone "$(OUT)" $(if $(MODEL),--model "$(MODEL)") \
	    $(if $(PROMPT),--prompt "$(PROMPT)") $(if $(WEIGHTS),--weights "$(WEIGHTS)") \
	    $(if $(filter 1,$(FROZEN)),--frozen)

.PHONY: phase4-calibration
phase4-calibration: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-calibration:
	@echo "Evidence: $(OUT)"
	python3 -m models.calibration "$(OUT)"

.PHONY: phase4-routing
phase4-routing: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-routing:
	@echo "Evidence: $(OUT)"
	python3 -m models.routing "$(OUT)" $(if $(WEIGHTS),--weights "$(WEIGHTS)")

.PHONY: phase4-s5
phase4-s5: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-s5:
	@echo "Evidence: $(OUT)"
	bash scripts/safety.sh

.PHONY: phase4-a
P4_PYTHON ?= .venv/bin/python
phase4-a: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-a:
	@echo "Evidence: $(OUT)"
	$(P4_PYTHON) -m models.holdout "$(OUT)" "artifacts/phase3/$${P3_BATCH:-$$(cat artifacts/phase3/current)}" \
	    "$${P2_DIR:?set P2_DIR to a successful Phase 2 batch}" $(if $(BOARD_DIR),--board "$(BOARD_DIR)")

.PHONY: phase4-b
phase4-b: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-b:
	@echo "Evidence: $(OUT)"
	bash scripts/comparison.sh

.PHONY: phase4-c
phase4-c: export OUT := artifacts/phase4/$(shell date -u +%Y%m%dT%H%M%S%NZ)
phase4-c:
	@echo "Evidence: $(OUT)"
	bash scripts/traffic.sh

.PHONY: phase4-check
phase4-check:
	$(P4_PYTHON) -m pytest -q tests/test_phase4*.py tests/test_authorization.py tests/test_holdout.py \
	    tests/test_comparison.py tests/test_traffic.py tests/test_tracking.py tests/test_routing.py

.PHONY: phase4-s6
phase4-s6:
	$(P4_PYTHON) -m pytest -q tests/test_split.py tests/test_policy.py tests/test_phase4*.py \
	    tests/test_systemone.py tests/test_calibration.py tests/test_routing.py tests/test_holdout.py \
	    tests/test_comparison.py tests/test_traffic.py

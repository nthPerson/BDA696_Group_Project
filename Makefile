# FormCoach — every workflow has a target here. Each target delegates to `uv run formcoach ...`
# so teammates without `make` (plain PowerShell on Windows) can run the same commands directly.
# Run `make` or `make help` to list targets.
.DEFAULT_GOAL := help
SHELL := /bin/bash

UV      ?= uv
RUN     := $(UV) run
PIO     := $(UV) tool run platformio
DATASET ?= mmfit
SOURCE  ?= replay
PORT    ?=
MODEL   ?= cnn
VIEWER_PORT ?= 8000
POSE_MODEL ?= lite
CAMERA  ?= 0
JOBS    ?= 4
EXERCISE ?= curl
BOARD   ?=
ARGS    ?=

.PHONY: help setup setup-all setup-live lint format test data convert profile features session-check device-check attach-xiao train-gate eval eval-heldout eval-pilot pose-cost demo live bench record ble-viewer \
	    fw-build fw-upload fw-monitor clean

help: ## list targets
	@grep -hE '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

setup: ## create .venv, install formcoach + dev tools, install pre-commit hooks
	$(UV) sync --group dev
	$(RUN) pre-commit install
	@echo "Setup complete. Next: make demo"

setup-all: ## like setup, plus vision/device/train/app extras (large downloads)
	$(UV) sync --all-extras --group dev
	$(RUN) pre-commit install

setup-live: ## like setup, plus vision/device/bench extras and the pose model (POSE_MODEL=lite|full|heavy)
	$(UV) sync --group dev --extra vision --extra device --extra bench
	$(RUN) pre-commit install
	$(RUN) formcoach pose fetch-model --model $(POSE_MODEL)

lint: ## ruff check + format check (what CI runs)
	$(RUN) ruff check .
	$(RUN) ruff format --check .

format: ## auto-format and auto-fix lint
	$(RUN) ruff format .
	$(RUN) ruff check --fix .

test: ## run the pytest suite (+ the browser JS tests when node is installed)
	$(RUN) pytest
	@if command -v node >/dev/null 2>&1 && node -e 'process.exit(Number(process.versions.node.split(".")[0]) < 18 ? 1 : 0)'; \
	then node --test web/ble-viewer/test/*.test.mjs src/formcoach/bench/static/test/*.test.mjs; \
	else echo "node >= 18 not found: skipped the optional browser JS tests (web/ble-viewer, bench)"; fi

data: ## fetch a public dataset into data/external/ (DATASET=mmfit|recofit|recgym)
	$(RUN) formcoach data fetch --dataset $(DATASET)

convert: ## convert raw downloads into IMUStream Parquet under data/processed/<dataset>/streams/
	$(RUN) formcoach data convert

profile: ## write reports/data_profile.md from the datasets on disk
	$(RUN) formcoach data profile

features: ## build windows + features into data/processed/
	$(RUN) formcoach features build

train-gate: ## train the gate model (MODEL=rf|cnn) and export int8
	$(RUN) formcoach train gate --model $(MODEL)

eval: ## regenerate every table and figure under reports/
	$(RUN) formcoach eval all

eval-heldout: ## main-claim benchmark on whole MM-Fit workouts, held-out subjects (JOBS=4, about 1 GB each + 3 GB; needs the train extra)
	$(RUN) formcoach data make-sessions
	$(RUN) formcoach eval rules-heldout
	$(RUN) formcoach eval gating-heldout --jobs $(JOBS)

eval-pilot: ## tables from the team's Bench takes under data/team/ (docs/howto/pilot-recording.md)
	$(RUN) formcoach eval gating --team --gate always_on --gate device --gate cnn --gate energy --preroll 0 --preroll 2 --preroll 4 --out reports/gating_pilot.md
	$(RUN) formcoach eval latency
	$(RUN) formcoach eval transfer

pose-cost: ## what pose estimation costs per frame on this laptop (CAMERA=0; stand in frame)
	$(RUN) formcoach eval pose-cost --camera $(CAMERA)

demo: ## run the full pipeline (SOURCE=replay|serial|ble; replay needs no hardware)
	$(RUN) formcoach demo --source $(SOURCE) $(if $(PORT),--port $(PORT),)

live: ## live webcam coaching (CAMERA=0|1|.. EXERCISE=curl|press|raise|squat; BOARD=ble|serial adds the wearable)
	$(RUN) formcoach demo --camera $(CAMERA) --exercise $(EXERCISE) $(if $(BOARD),--board $(BOARD),) $(if $(PORT),--port $(PORT),)

bench: ## FormCoach Bench: lab console + coach page in the browser (ARGS="--camera 0" | "--video clip.mp4" | "--fake")
	$(RUN) formcoach bench $(ARGS)

ble-viewer: ## serve the browser BLE live viewer on http://localhost:8000/ble-viewer/ (VIEWER_PORT=8000)
	$(RUN) formcoach viewer --port $(VIEWER_PORT)

record: ## record a team session (SOURCE=serial|ble PORT=/dev/ttyACM0|COM5)
	$(RUN) formcoach record --source $(SOURCE) $(if $(PORT),--port $(PORT),)

session-check: ## quality-check a recorded session (DIR=data/team/S1/<id>)
	$(RUN) formcoach session check $(DIR)

device-check: ## assembly-day self-test over USB serial (PORT=COM5 KIT=K1; add INTERACTIVE=1 for button/shake)
	$(RUN) formcoach device check --port $(PORT) $(if $(KIT),--kit $(KIT),) $(if $(INTERACTIVE),--interactive,)

attach-xiao: ## WSL2 only: hand the XIAO's USB port from Windows to WSL (firmware/tools/attach-xiao.sh)
	firmware/tools/attach-xiao.sh

fw-build: ## compile the firmware (PlatformIO via uvx; also runs in CI)
	$(PIO) run -d firmware

fw-upload: ## flash the firmware over USB-C (PORT=COM5 | /dev/ttyACM0; omit to auto-detect)
	$(PIO) run -d firmware -e xiao_esp32s3 -t upload $(if $(PORT),--upload-port $(PORT),)

fw-monitor: ## open the serial monitor at 115200 baud (PORT=COM5 | /dev/ttyACM0)
	$(PIO) device monitor -d firmware -b 115200 $(if $(PORT),-p $(PORT),)

fw-libtest: ## compile-test every candidate library env (only libtest_tflm_chirale is expected to pass, ADR-0020/0021)
	-$(PIO) run -d firmware -e libtest_tflm_chirale -e libtest_tflm_arduino -e libtest_tflm_tanaka -e libtest_bmi160_dfrobot -e libtest_bmi160_hanyazou

clean: ## remove caches and build artifacts (never touches data/)
	rm -rf .pytest_cache .ruff_cache htmlcov .coverage firmware/.pio
	find . -name __pycache__ -type d -prune -exec rm -rf {} +

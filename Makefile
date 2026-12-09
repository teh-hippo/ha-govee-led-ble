SHELL := /usr/bin/env bash
.SHELLFLAGS := -euo pipefail -c
.DEFAULT_GOAL := build

PYTHON ?= python3
NODE := node
NPM := npm
PYTEST_WORKERS ?= 4

BUILD_DIR := .build
DIST_DIR := dist
INTEGRATION_DIR := custom_components/ha_govee_led_ble
PROTOCOL_DIR := $(INTEGRATION_DIR)/protocol/generated
FRONTEND_OUTPUT_DIR := $(INTEGRATION_DIR)/frontend

PROTOCOL_SCHEMAS := $(sort $(shell find $(INTEGRATION_DIR) -type f -name '*.ksy' -print))
PROTOCOL_OUTPUT_NAMES := __init__.py $(addsuffix .py,$(basename $(notdir $(PROTOCOL_SCHEMAS))))
PROTOCOL_OUTPUTS := $(addprefix $(PROTOCOL_DIR)/,$(PROTOCOL_OUTPUT_NAMES))
PROTOCOL_INPUTS := $(PROTOCOL_SCHEMAS) scripts/generate-kaitai.sh .kaitai-version Makefile
TEST_LAMP_SCHEMAS := $(sort $(wildcard tests/lamps/*.ksy))
TEST_LAMP_OUTPUTS := $(addprefix tests/lamps/generated/,$(addsuffix .py,$(basename $(notdir $(TEST_LAMP_SCHEMAS)))))

FRONTEND_BOOTSTRAP := $(FRONTEND_OUTPUT_DIR)/effect-studio-bootstrap.js
FRONTEND_OUTPUTS := $(FRONTEND_BOOTSTRAP)
FRONTEND_NODE_MODULES_LOCK := frontend/node_modules/.package-lock.json
FRONTEND_SOURCE := $(shell find frontend/src -type f -print | LC_ALL=C sort)
FRONTEND_CONFIG := frontend/package.json frontend/package-lock.json frontend/tsconfig.json frontend/vite.config.ts frontend/vite.dev.config.ts frontend/vitest.config.ts
FRONTEND_CONTRACTS := \
	$(INTEGRATION_DIR)/manifest.json \
	$(wildcard $(INTEGRATION_DIR)/models/*/scenes.json)
FRONTEND_INPUTS := $(sort $(FRONTEND_SOURCE) $(FRONTEND_CONFIG) $(FRONTEND_CONTRACTS) scripts/generate-frontend.sh .node-version Makefile)

PACKAGE_PATH := $(DIST_DIR)/ha_govee_led_ble.zip

.PHONY: bootstrap protocol frontend build check check-fast check-core check-code check-lint check-static check-tests \
	package clean verify-node verify-kaitai verify-protocol verify-frontend verify-generated

bootstrap:
	@command -v uv >/dev/null 2>&1 || { echo "uv is required; install the version accepted by pyproject.toml" >&2; exit 1; }
	$(MAKE) --no-print-directory verify-node
	$(MAKE) --no-print-directory verify-kaitai
	uv sync --locked --all-groups
	npm --prefix frontend ci --ignore-scripts
	npm --prefix frontend exec -- playwright install webkit

verify-node:
	@expected="$$(cat .node-version)"; actual="$$($(NODE) --version)"; \
		[[ "$$actual" == "v$$expected" ]] || { echo "Node.js $$expected is required; found $$actual" >&2; exit 1; }
	@$(NPM) --version >/dev/null

verify-kaitai:
	@bash scripts/generate-kaitai.sh verify >/dev/null

$(PROTOCOL_OUTPUTS) &: $(PROTOCOL_INPUTS) | verify-kaitai
	bash scripts/generate-kaitai.sh runtime

protocol: verify-kaitai $(PROTOCOL_OUTPUTS) $(TEST_LAMP_OUTPUTS)

$(TEST_LAMP_OUTPUTS) &: $(TEST_LAMP_SCHEMAS) $(PROTOCOL_INPUTS) | verify-kaitai
	bash scripts/generate-kaitai.sh tests

$(FRONTEND_NODE_MODULES_LOCK): frontend/package.json frontend/package-lock.json .node-version | verify-node
	$(NPM) --prefix frontend ci --ignore-scripts

$(FRONTEND_OUTPUTS) &: $(FRONTEND_INPUTS) $(FRONTEND_NODE_MODULES_LOCK) | verify-node
	bash scripts/generate-frontend.sh

frontend: verify-node $(FRONTEND_OUTPUTS)

build: protocol frontend

verify-protocol: verify-kaitai
	rm -rf $(BUILD_DIR)/verify-protocol
	mkdir -p $(BUILD_DIR)/verify-protocol
	bash scripts/generate-kaitai.sh all $(BUILD_DIR)/verify-protocol/all >/dev/null
	bash scripts/generate-kaitai.sh runtime-from \
		$(BUILD_DIR)/verify-protocol/all $(BUILD_DIR)/verify-protocol/runtime
	@test -d $(PROTOCOL_DIR) || \
		{ echo 'Local generated protocol mirror is missing: run make protocol.' >&2; exit 1; }
	@for output in $(PROTOCOL_OUTPUTS); do \
		[[ -f "$$output" ]] || \
			{ echo "Local generated protocol mirror is missing $$output: run make protocol." >&2; exit 1; }; \
	done
	LC_ALL=C diff --brief --recursive --no-dereference --exclude='__pycache__' $(BUILD_DIR)/verify-protocol/runtime $(PROTOCOL_DIR) || \
		{ echo 'Local generated protocol mirror is stale or incompatible: run make protocol. If diff reports "Only in" files with no .ksy schema, delete just those ignored files and rerun.' >&2; exit 1; }
	KAITAI_GENERATED_DIR=$(BUILD_DIR)/verify-protocol/all \
		uv run --no-sync python scripts/check_kaitai_generated_protocol.py

verify-frontend: frontend
	rm -rf $(BUILD_DIR)/verify-frontend
	mkdir -p $(BUILD_DIR)/verify-frontend
	bash scripts/generate-frontend.sh $(BUILD_DIR)/verify-frontend/runtime >/dev/null
	LC_ALL=C diff --brief --recursive --no-dereference --exclude='editor.js' $(BUILD_DIR)/verify-frontend/runtime $(FRONTEND_OUTPUT_DIR)

verify-generated: verify-protocol verify-frontend

check: check-core
	CI=true $(NPM) --prefix frontend run test:browser
	@printf '\nAll checks passed.\n'

check-fast:
	uv sync --locked
	$(MAKE) --no-print-directory check-lint
	$(MAKE) --no-print-directory build
	$(MAKE) --no-print-directory check-static

check-core: check-fast
	$(MAKE) --no-print-directory verify-generated
	$(MAKE) --no-print-directory check-tests

check-code:
	$(MAKE) --no-print-directory check-lint
	$(MAKE) --no-print-directory check-static
	$(MAKE) --no-print-directory check-tests

check-lint:
	uv run --no-sync ruff check .
	uv run --no-sync ruff format --check .

check-static:
	$(NPM) --prefix frontend run typecheck
	$(NPM) --prefix frontend run test:unit
	uv run --no-sync vulture $(INTEGRATION_DIR) vulture_whitelist.py --min-confidence 60 --exclude "*/protocol/generated/*"
	uv run --no-sync mypy custom_components/ha_govee_led_ble tests

check-tests: $(TEST_LAMP_OUTPUTS)
	uv run --no-sync pytest tests/ -n $(PYTEST_WORKERS) --dist worksteal --cov=$(INTEGRATION_DIR) --cov-branch --cov-report= -v --tb=short
	uv run --no-sync coverage report --precision=2 --include='custom_components/ha_govee_led_ble/*'

package: build verify-generated
	$(PYTHON) scripts/package.py --source $(INTEGRATION_DIR) --output $(PACKAGE_PATH)

clean:
	rm -rf $(BUILD_DIR) $(DIST_DIR)
	rm -f $(PROTOCOL_OUTPUTS) $(TEST_LAMP_OUTPUTS) $(FRONTEND_OUTPUTS)

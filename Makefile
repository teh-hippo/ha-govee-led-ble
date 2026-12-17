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

PROTOCOL_BLOCKS := $(sort $(wildcard $(INTEGRATION_DIR)/protocol/blocks/*.ksy))
PROTOCOL_MODELS := $(sort $(wildcard $(INTEGRATION_DIR)/models/*/*.ksy))
PROTOCOL_SCHEMAS := $(sort $(shell find $(INTEGRATION_DIR) -type f -name '*.ksy' -print))
ifneq ($(filter-out $(PROTOCOL_BLOCKS) $(PROTOCOL_MODELS),$(PROTOCOL_SCHEMAS)),)
$(error Unexpected .ksy path outside protocol/blocks or models/<sku>: $(filter-out $(PROTOCOL_BLOCKS) $(PROTOCOL_MODELS),$(PROTOCOL_SCHEMAS)))
endif
PROTOCOL_BLOCK_OUTPUTS := $(PROTOCOL_DIR)/__init__.py $(addprefix $(PROTOCOL_DIR)/,$(addsuffix .py,$(basename $(notdir $(PROTOCOL_BLOCKS)))))
PROTOCOL_MODEL_OUTPUTS := $(addprefix $(PROTOCOL_DIR)/,$(addsuffix .py,$(basename $(notdir $(PROTOCOL_MODELS)))))
PROTOCOL_OUTPUTS := $(PROTOCOL_BLOCK_OUTPUTS) $(PROTOCOL_MODEL_OUTPUTS)
PROTOCOL_COMMON_INPUTS := $(PROTOCOL_BLOCKS) scripts/generate-kaitai.sh scripts/schema_writers.py .kaitai-version Makefile
PROTOCOL_STALE_OUTPUTS := $(filter-out $(PROTOCOL_OUTPUTS),$(wildcard $(PROTOCOL_DIR)/*.py))
TEST_LAMP_SCHEMAS := $(sort $(wildcard tests/lamps/*.ksy))
TEST_LAMP_OUTPUTS := $(addprefix tests/lamps/generated/,$(addsuffix .py,$(basename $(notdir $(TEST_LAMP_SCHEMAS)))))
TEST_LAMP_STALE_OUTPUTS := $(filter-out $(TEST_LAMP_OUTPUTS),$(wildcard tests/lamps/generated/*.py))

FRONTEND_BOOTSTRAP := $(FRONTEND_OUTPUT_DIR)/effect-studio-bootstrap.js
FRONTEND_OUTPUTS := $(FRONTEND_BOOTSTRAP)
FRONTEND_NODE_MODULES_LOCK := frontend/node_modules/.package-lock.json
FRONTEND_SOURCE := $(shell find frontend/src -type f -print | LC_ALL=C sort)
FRONTEND_CONFIG := frontend/package.json frontend/package-lock.json frontend/tsconfig.json frontend/vite.config.ts frontend/vite.dev.config.ts frontend/vitest.config.ts
FRONTEND_INPUTS := $(sort $(FRONTEND_SOURCE) $(FRONTEND_CONFIG) $(INTEGRATION_DIR)/manifest.json scripts/generate-frontend.sh .node-version Makefile)

PACKAGE_PATH := $(DIST_DIR)/ha_govee_led_ble.zip

.PHONY: bootstrap protocol frontend build check check-fast check-core check-code check-lint check-static check-tests \
	check-local package clean verify-node verify-kaitai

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

$(PROTOCOL_BLOCK_OUTPUTS) &: $(PROTOCOL_COMMON_INPUTS) | verify-kaitai
	bash scripts/generate-kaitai.sh runtime

define MODEL_PROTOCOL_RULE
$(PROTOCOL_DIR)/$(basename $(notdir $(1))).py: $(1) $(PROTOCOL_BLOCK_OUTPUTS) | verify-kaitai
	@[[ -f "$$@" && ! "$$<" -nt "$$@" && ! "$(PROTOCOL_DIR)/__init__.py" -nt "$$@" ]] || bash scripts/generate-kaitai.sh model $(1)
endef
$(foreach spec,$(PROTOCOL_MODELS),$(eval $(call MODEL_PROTOCOL_RULE,$(spec))))

protocol: verify-kaitai $(PROTOCOL_OUTPUTS) $(TEST_LAMP_OUTPUTS)
ifneq ($(strip $(PROTOCOL_STALE_OUTPUTS) $(TEST_LAMP_STALE_OUTPUTS)),)
	rm -f $(PROTOCOL_STALE_OUTPUTS) $(TEST_LAMP_STALE_OUTPUTS)
endif

$(TEST_LAMP_OUTPUTS) &: $(TEST_LAMP_SCHEMAS) $(PROTOCOL_COMMON_INPUTS) | verify-kaitai
	bash scripts/generate-kaitai.sh tests

$(FRONTEND_NODE_MODULES_LOCK): frontend/package.json frontend/package-lock.json .node-version | verify-node
	$(NPM) --prefix frontend ci --ignore-scripts

$(FRONTEND_OUTPUTS) &: $(FRONTEND_INPUTS) $(FRONTEND_NODE_MODULES_LOCK) | verify-node
	bash scripts/generate-frontend.sh

frontend: verify-node $(FRONTEND_OUTPUTS)

build: protocol frontend

check: check-core
	CI=true $(NPM) --prefix frontend run test:browser
	@printf '\nAll checks passed.\n'

check-fast: verify-node verify-kaitai
	uv sync --locked
	$(MAKE) --no-print-directory check-lint
	$(MAKE) --no-print-directory build
	$(MAKE) --no-print-directory check-static

check-core: check-fast
	$(MAKE) --no-print-directory check-tests

check-code:
	$(MAKE) --no-print-directory check-lint
	$(MAKE) --no-print-directory check-static
	$(MAKE) --no-print-directory check-tests

check-lint:
	uv run --no-sync ruff check .
	uv run --no-sync ruff check --select SLF001 $(INTEGRATION_DIR)/*.py $(INTEGRATION_DIR)/effects \
		$(INTEGRATION_DIR)/runtime $(INTEGRATION_DIR)/protocol/encryption*.py scripts tests
	uv run --no-sync ruff format --check .

check-local:
	@for script in scripts/*.sh; do bash -n "$$script"; done
	$(NPM) --prefix frontend run lint:typed

check-static:
	$(NPM) --prefix frontend run typecheck
	$(NPM) --prefix frontend run test:unit
	uv run --no-sync vulture $(INTEGRATION_DIR) vulture_whitelist.py --min-confidence 60 --exclude "*/protocol/generated/*"
	uv run --no-sync mypy custom_components/ha_govee_led_ble tests

check-tests: $(TEST_LAMP_OUTPUTS)
	uv run --no-sync pytest tests/ -n $(PYTEST_WORKERS) --dist worksteal --cov=$(INTEGRATION_DIR) --cov-branch --cov-report= -v --tb=short
	uv run --no-sync coverage json -o - --include='$(INTEGRATION_DIR)/*' | uv run --no-sync python scripts/check_coverage.py

package: build
	$(PYTHON) scripts/package.py --source $(INTEGRATION_DIR) --output $(PACKAGE_PATH)

clean:
	rm -rf $(BUILD_DIR) $(DIST_DIR) $(PROTOCOL_DIR) tests/lamps/generated
	rm -f $(FRONTEND_OUTPUTS)

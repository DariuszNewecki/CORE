# Makefile for CORE — The Self-Improving System Architect
#
# UPDATED: Layer-Aware paths (Mind/Body/Will).
# Removed references to the legacy 'features' directory.

# ---- Shell & defaults --------------------------------------------------------
SHELL := /bin/bash
.SHELLFLAGS := -eu -o pipefail -c
.DEFAULT_GOAL := help

# ---- Configurable knobs ------------------------------------------------------
POETRY      ?= poetry
HOST        ?= 127.0.0.1
PORT        ?= 8000
API_SOCKET  ?= var/run/core-api.sock

# Internal helpers
PY          := $(POETRY) run python
CORE_ADMIN  := $(POETRY) run core-admin
# ADR-167 D2: the core-cli release CORE's docs correspond to. The single
# declaration: `make install` and CI install exactly this version. Move it
# deliberately, with a regenerated docs/reference/core.md.
CORE_CLI_DOCS_VERSION := 2.1.0

# Daemon PID file — lives in var/ (runtime, gitignored)
DAEMON_PID  := var/run/core-daemon.pid
DAEMON_LOG  := var/log/core-daemon.log

# ---- Phony targets -----------------------------------------------------------
.PHONY: \
  help install core-cli-docs-version lock run stop \
  daemon daemon-start daemon-stop daemon-status daemon-restart daemon-logs \
  check-constitution \
  test coverage \
  traces refusals clean nuke \
  migrate export-db sync-knowledge \
  patterns state

# ---- Help (auto-documented) --------------------------------------------------
help: ## Show this help message
	@echo "CORE Development Makefile (Layered Architecture v2.3)"
	@echo "------------------------------------------------------------"
	@echo "Usage: make [target]"
	@echo ""
	@awk 'BEGIN {FS=":.*## "} /^[a-zA-Z0-9_.-]+:.*##/ {printf "  \033[36m%-20s\033[0m %s\n", $$1, $$2}' $(MAKEFILE_LIST)
	@echo ""
	@echo "Tip: run 'core-admin --help' to see the resource-based CLI hierarchy."

# ---- Setup -------------------------------------------------------------------
install: ## Install dependencies (poetry install + the declared core-cli release)
	@echo "📦 Installing dependencies..."
	$(POETRY) install
	@# ADR-167 D2: the declared core-cli release, so cli.reference_current can
	@# compare docs/reference/core.md. --no-deps keeps the editable core-runtime.
	$(POETRY) run pip install --no-deps "core-cli==$(CORE_CLI_DOCS_VERSION)"

core-cli-docs-version: ## Print the core-cli release the docs correspond to
	@echo $(CORE_CLI_DOCS_VERSION)

lock: ## Resolve and lock dependencies
	@echo "🔒 Resolving and locking dependencies..."
	$(POETRY) lock

# ---- Run / Stop --------------------------------------------------------------
run: ## Start the API on $(HOST):$(PORT) and on its Unix socket (needed to approve)
	@echo "🚀 Starting CORE's API at http://$(HOST):$(PORT) and $(API_SOCKET)"
	@mkdir -p $(dir $(API_SOCKET)) && rm -f $(API_SOCKET)
	$(POETRY) run python -m api.serve --uds $(API_SOCKET) --host $(HOST) --port $(PORT)

stop: ## Kill any process listening on $(PORT)
	@echo "🛑 Stopping any process on port $(PORT)..."
	@command -v lsof >/dev/null 2>&1 && lsof -t -i:$(PORT) | xargs kill -9 2>/dev/null || true

# ==============================================================================
#   DAEMON — Background worker control
# ==============================================================================

daemon: daemon-status ## Alias: show daemon status

# The same entry point as the systemd unit (#1609). The daemon writes and removes
# the PID file itself; this target only waits until the workers run or it exits.
daemon-start: ## Start the CORE daemon in the background
	@mkdir -p var/run var/log; \
	if [ -f $(DAEMON_PID) ] && kill -0 "$$(cat $(DAEMON_PID))" 2>/dev/null; then \
		echo "⚠️  Daemon already running (PID $$(cat $(DAEMON_PID)))"; \
		exit 0; \
	fi; \
	echo "🟢 Starting CORE daemon..."; \
	touch $(DAEMON_LOG); \
	FROM=$$(( $$(wc -c < $(DAEMON_LOG)) + 1 )); \
	nohup $(CORE_ADMIN) daemon start >> $(DAEMON_LOG) 2>&1 < /dev/null & \
	PID=$$!; \
	for i in $$(seq 1 180); do \
		if ! kill -0 "$$PID" 2>/dev/null; then \
			echo "❌ Daemon failed to start. The end of $(DAEMON_LOG):"; \
			tail -c +"$$FROM" $(DAEMON_LOG) | tail -n 15; \
			exit 1; \
		fi; \
		if tail -c +"$$FROM" $(DAEMON_LOG) | grep -c 'worker(s) started' >/dev/null; then \
			echo "✅ Daemon started (PID $$(cat $(DAEMON_PID))) — logs: $(DAEMON_LOG)"; \
			exit 0; \
		fi; \
		sleep 1; \
	done; \
	echo "⚠️  Daemon is running (PID $$PID) but has not started its workers yet — logs: $(DAEMON_LOG)"

daemon-stop: ## Stop the CORE daemon gracefully
	@{ \
	  if [ ! -f $(DAEMON_PID) ]; then \
	    echo "ℹ️  No PID file found — daemon may not be running"; \
	    exit 0; \
	  fi; \
	  PID=$$(cat $(DAEMON_PID)); \
	  if kill -0 "$$PID" 2>/dev/null; then \
	    echo "🛑 Stopping CORE daemon (PID $$PID)..."; \
	    kill -TERM "$$PID"; \
	    for i in 1 2 3 4 5; do \
	      sleep 1; \
	      kill -0 "$$PID" 2>/dev/null || break; \
	    done; \
	    if kill -0 "$$PID" 2>/dev/null; then \
	      echo "⚠️  Daemon did not stop gracefully — sending SIGKILL"; \
	      kill -KILL "$$PID"; \
	    fi; \
	    echo "✅ Daemon stopped"; \
	  else \
	    echo "ℹ️  Daemon not running (stale PID $$PID)"; \
	  fi; \
	  rm -f $(DAEMON_PID); \
	}

daemon-restart: daemon-stop daemon-start ## Restart the CORE daemon

daemon-status: ## Show daemon status
	@if [ -f $(DAEMON_PID) ] && kill -0 "$$(cat $(DAEMON_PID))" 2>/dev/null; then \
		echo "🟢 Daemon is RUNNING (PID $$(cat $(DAEMON_PID)))"; \
		echo "   Logs: $(DAEMON_LOG)"; \
	elif [ -f $(DAEMON_PID) ]; then \
		echo "🔴 Daemon is STOPPED (stale PID file)"; \
		rm -f $(DAEMON_PID); \
	else \
		echo "🔴 Daemon is STOPPED"; \
	fi

daemon-logs: ## Tail daemon logs (Ctrl+C to exit)
	@if [ ! -f $(DAEMON_LOG) ]; then \
		echo "ℹ️  No daemon log found at $(DAEMON_LOG)"; \
		exit 0; \
	fi
	@tail -f $(DAEMON_LOG)

# ==============================================================================
#   QUALITY GATES & VALIDATION (Composing Atomic Resource Actions)
# ==============================================================================

check-constitution: ## Check constitutional compliance (audit)
	@echo "⚖️  Running constitutional audit..."
	$(CORE_ADMIN) code audit

# ==============================================================================

# ---- Individual Resource Actions (Neurons) -----------------------------------
test: ## Run test suite
	@echo "🧪 Running tests with pytest..."
	$(POETRY) run pytest --cov=src --cov-report=json --cov-fail-under=38

coverage: ## Check coverage compliance
	@echo "📈 Checking coverage meets constitutional requirement..."
	$(CORE_ADMIN) code audit --verbose

# ---- Forensics & Analytics (Admin Resource) ----------------------------------
traces: ## View recent autonomous decision traces
	$(CORE_ADMIN) admin traces

refusals: ## View constitutional refusal logs
	$(CORE_ADMIN) admin refusals

patterns: ## Analyze architectural pattern usage
	$(CORE_ADMIN) admin patterns

state: ## Show current database and migration status
	$(CORE_ADMIN) database status

# ---- Maintenance & Lifecycle -------------------------------------------------
migrate: ## Apply pending DB schema migrations
	$(CORE_ADMIN) database migrate --apply

export-db: ## Export DB tables to canonical YAML
	$(CORE_ADMIN) database export

sync-knowledge: ## Scan codebase and sync symbols to DB (SSOT)
	$(CORE_ADMIN) database sync --write

# ---- Clean -------------------------------------------------------------------
clean: ## Remove temporary files and caches
	@echo "🧹 Cleaning temporary files..."
	find . -type f -name '*.pyc' -delete
	find . -type d -name '__pycache__' -prune -exec rm -rf {} +
	rm -rf .pytest_cache .ruff_cache .mypy_cache .cache
	rm -rf build dist *.egg-info var/workflows/pending_writes work/testing
	@echo "✅ Clean complete."

nuke: ## Danger! Remove ALL untracked files
	@echo "☢️  Running 'git clean -fdx' in 3s..."
	@sleep 3
	git clean -fdx

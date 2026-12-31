#!/usr/bin/env bash
#
# install-core.sh — the one-command on-ramp to CORE.
#
# Two modes:
#
#   ./install-core.sh                      # Docker path (default)
#       Requires: docker (daemon running), docker compose v2, poetry, python 3.12+
#       Brings up Postgres + Qdrant via Docker, loads the schema, and starts
#       the CORE API. Finishes by printing the opt-in consequence-chain demo
#       command (ADR-155 D1: installation never runs the demo automatically).
#
#   ./install-core.sh --bare \             # Bare path
#       --db-url  "postgresql+asyncpg://user:pass@host:5432/dbname" \
#       --qdrant-url "http://host:6333"
#       Requires: python 3.12+, poetry, psql client, reachable DB + Qdrant
#       Sets up the Python environment, loads the schema into a genuinely
#       empty database (or verifies an existing one is current), writes start.sh /
#       stop.sh, and prints next steps. You manage infra; CORE manages itself.
#       A plain postgresql:// URL is accepted and normalised to the
#       postgresql+asyncpg:// form CORE's async runtime requires (ADR-162 U1).
#
#   Model setup (both paths, #1374): CORE needs an embedding model (search)
#   and a chat model (code). With no option the installer looks for Ollama at
#   http://localhost:11434 and registers nomic-embed-text + qwen2.5-coder:7b.
#     --llm-url URL           another model server (Ollama or OpenAI-compatible)
#     --embedding-url URL     the embedding model's server, when not --llm-url
#     --embedding-model NAME  must return 768-dimensional vectors
#     --chat-model NAME
#     --llm-api-key-env VAR   a remote server's API key, read from $VAR
#     --no-llm                skip model setup (offline audit only)
#
#   Approvals (both paths, #1609): the installer asks once, at a terminal,
#   whether to turn on your approvals. That is its only sudo step. Say no and
#   everything else still installs; approvals stay off until you re-run it.
#
# Re-run is safe against a CURRENT database — steps that have already happened
# are detected and skipped. A database whose CORE schema is not current
# (pending migrations, an empty ledger, a ledger/schema contradiction, or a
# partial/unrecognised schema) is REFUSED before any service starts: the
# installer never migrates, never adopts a baseline and never drops a schema
# (ADR-162 D2/D10, U8a). Diagnose with: core-admin database status
#
# Status: v2 — schema.sql (src/shared/_migrations/, #1387), --no-owner
# (portable), Qdrant collection created lazily by API lifespan (#521). Bare
# mode added (#522).

set -euo pipefail

cd "$(dirname "$0")"
API_HOST="${CORE_API_HOST:-127.0.0.1}"
API_PORT="${CORE_API_PORT:-8000}"
API_PID_FILE="var/run/core-api.pid"
API_LOG="var/logs/core-api.log"
# The API's Unix socket: the only way in that tells CORE who is calling.
API_SOCKET="var/run/core-api.sock"
# Root-owned, outside the repository: the only switch for solo mode.
PRINCIPALS_FILE="/etc/core/principals.yaml"

# ---- pretty output ---------------------------------------------------------
if [[ -t 1 ]]; then
  B=$'\e[1m'; G=$'\e[32m'; Y=$'\e[33m'; R=$'\e[31m'; C=$'\e[36m'; X=$'\e[0m'
else
  B=''; G=''; Y=''; R=''; C=''; X=''
fi
step() { printf '\n%s━━ %s ━━%s\n' "${B}${C}" "$*" "$X"; }
ok()   { printf '  %s✓%s %s\n' "$G" "$X" "$*"; }
warn() { printf '  %s!%s %s\n' "$Y" "$X" "$*"; }
die()  { printf '\n%s✗ %s%s\n' "$R" "$*" "$X" >&2; exit 1; }

# ---- argument parsing ------------------------------------------------------
BARE=0
DB_URL=""
QDRANT_URL=""
LLM_SETUP=1
LLM_URL=""
LLM_EMBEDDING_MODEL="nomic-embed-text"
LLM_CHAT_MODEL="qwen2.5-coder:7b"
LLM_API_KEY_ENV=""
LLM_EMBEDDING_URL=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --bare)       BARE=1; shift ;;
    --db-url)     DB_URL="$2"; shift 2 ;;
    --db-url=*)   DB_URL="${1#*=}"; shift ;;
    --qdrant-url) QDRANT_URL="$2"; shift 2 ;;
    --qdrant-url=*) QDRANT_URL="${1#*=}"; shift ;;
    --llm-url)    LLM_URL="$2"; shift 2 ;;
    --llm-url=*)  LLM_URL="${1#*=}"; shift ;;
    --embedding-url) LLM_EMBEDDING_URL="$2"; shift 2 ;;
    --embedding-url=*) LLM_EMBEDDING_URL="${1#*=}"; shift ;;
    --embedding-model) LLM_EMBEDDING_MODEL="$2"; shift 2 ;;
    --embedding-model=*) LLM_EMBEDDING_MODEL="${1#*=}"; shift ;;
    --chat-model) LLM_CHAT_MODEL="$2"; shift 2 ;;
    --chat-model=*) LLM_CHAT_MODEL="${1#*=}"; shift ;;
    --llm-api-key-env) LLM_API_KEY_ENV="$2"; shift 2 ;;
    --llm-api-key-env=*) LLM_API_KEY_ENV="${1#*=}"; shift ;;
    --no-llm)     LLM_SETUP=0; shift ;;
    -h|--help)
      sed -n '2,46p' "$0" | sed 's/^#//' | sed 's/^ //'
      exit 0 ;;
    *) die "Unknown argument: $1. Run with --help for usage." ;;
  esac
done

# Linux only (#1610): CORE learns who approves from the Linux kernel
# (SO_PEERCRED), which other systems do not have. Stop before changing anything.
OS_NAME="$(uname -s)"
[[ "$OS_NAME" == "Linux" ]] \
  || die "CORE's full runtime runs on Linux only (tested on Ubuntu); this system is ${OS_NAME}. Nothing was installed or changed. Use a Linux machine or a Linux virtual machine."

if [[ "$BARE" -eq 1 ]]; then
  [[ -n "$DB_URL" ]]     || die "--bare requires --db-url postgresql+asyncpg://user:pass@host:5432/dbname"
  [[ -n "$QDRANT_URL" ]] || die "--bare requires --qdrant-url http://host:6333"
fi

# ---- database URL normalisation (ADR-162 D10, U1) --------------------------
# One operator-supplied URL feeds two consumers with incompatible schemes:
#   * CORE's runtime (async SQLAlchemy + asyncpg) requires postgresql+asyncpg://
#     — a plain postgresql:// makes the engine import psycopg2 and fail;
#   * psql (libpq) requires postgresql:// and treats postgresql+asyncpg://...
#     as a database *name*.
# Only the scheme prefix is rewritten; every byte after :// is untouched.
# Both forms are accepted; each is idempotent. Any other scheme (e.g.
# postgres://) passes through unchanged, exactly as before.
to_async_db_url() {
  case "$1" in
    postgresql://*) printf '%s' "postgresql+asyncpg://${1#postgresql://}" ;;
    *)              printf '%s' "$1" ;;
  esac
}
to_libpq_db_url() {
  case "$1" in
    postgresql+asyncpg://*) printf '%s' "postgresql://${1#postgresql+asyncpg://}" ;;
    *)                      printf '%s' "$1" ;;
  esac
}
DB_URL_ASYNC="$(to_async_db_url "$DB_URL")"   # persisted to .env for the runtime
DB_URL_LIBPQ="$(to_libpq_db_url "$DB_URL")"   # handed to psql only

# ===========================================================================
# SHARED STEPS (both paths)
# ===========================================================================

# ---- check python ----------------------------------------------------------
check_python() {
  PYV="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null || echo 0.0)"
  PYMAJ="${PYV%.*}"; PYMIN="${PYV#*.}"
  { [[ "$PYMAJ" -gt 3 ]] || { [[ "$PYMAJ" -eq 3 ]] && [[ "$PYMIN" -ge 12 ]]; }; } \
    || die "Python 3.12+ required (found ${PYV}). See https://www.python.org/downloads/"
  ok "python ${PYV}"
}

# ---- verify (offline audit) --------------------------------------------------
# The offline audit's exit code is NOT its verdict. A stateless run cannot
# evaluate CORE's DB/graph-dependent blocking rules, so on a healthy tree it
# is DEGRADED (exit 1) by design, never PASS (#907; docs/cold-reviewer.md).
# Gate on the JSON verdict exactly as CI does (.github/workflows/core-ci.yml):
# PASS and DEGRADED are healthy, FAIL / ERROR / unreadable output fail closed.
# Parsed with the venv's own Python — no jq dependency.
#
# Takes the install path ("docker" | "bare") so a refusal can state exactly
# what this installer has already started and how to stop it — never an
# undescribed half-state. On the Docker path Postgres + Qdrant are up by the
# time this runs (the API is not); on the bare path nothing has been started.
verify_offline_audit() {
  local path="$1"
  local state
  case "$path" in
    docker) state="State: Postgres + Qdrant are running under Docker Compose ('docker compose ps'); the CORE API was NOT started. Stop the services with 'docker compose down' (add -v to also drop the volumes)." ;;
    bare)   state="State: nothing was started by this installer (start.sh was written but not run; your Postgres and Qdrant are untouched)." ;;
    *)      die "verify_offline_audit: unknown install path '$path'" ;;
  esac
  local report="If you are on a released tag, this should be unreachable — CI fails closed on a FAIL verdict before a release is cut — so please report it: https://github.com/DariuszNewecki/CORE/issues (include the audit output)."
  step "Verifying the install (offline audit — no services required)"
  mkdir -p var/tmp
  local result="var/tmp/install-offline-audit.json"
  local raw_exit=0
  poetry run core-admin code audit --offline --severity block --format=json \
    >"$result" 2>/dev/null || raw_exit=$?
  local summary
  summary="$(poetry run python - "$result" "$raw_exit" <<'PY'
import json
import sys

path, raw_exit = sys.argv[1], int(sys.argv[2])
try:
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)
except Exception as exc:  # missing or malformed JSON: fail closed
    print(f"ERROR\t0\t0\tno readable JSON result (raw exit {raw_exit}): {exc}")
    sys.exit(0)
verdict = str(data.get("verdict") or "ERROR").upper()
findings = data.get("findings") or []
# A check that could not run is not a blocking violation (#956, #847/#856):
# it already makes the verdict DEGRADED, which is reported as such below.
not_evaluated = {"ENFORCEMENT_UNAVAILABLE", "ENFORCEMENT_FAILURE"}
block = [
    f for f in findings
    if str(f.get("severity", "")).lower() in ("block", "blocking")
    and (f.get("context") or {}).get("finding_type") not in not_evaluated
]
skipped = (data.get("stats") or {}).get("skipped_blocking_rule_ids") or []
print(f"{verdict}\t{len(block)}\t{len(skipped)}\t{', '.join(skipped)}")
PY
)"
  local verdict n_block n_skipped detail
  IFS=$'\t' read -r verdict n_block n_skipped detail <<<"$summary"
  case "$verdict" in
    PASS)
      ok "constitutional audit: PASS — tree clean, every blocking rule evaluated"
      ;;
    DEGRADED)
      [[ "${n_block:-0}" -eq 0 ]] \
        || die "offline audit: verdict DEGRADED but ${n_block} blocking finding(s) present — inspect with: poetry run core-admin code audit --offline --severity block"
      ok "constitutional audit: tree clean (0 blocking findings)"
      warn "verdict DEGRADED: ${n_skipped} blocking rule(s) need running services and were not evaluated offline (${detail}) — expected on install; the full audit runs once services are up"
      ;;
    FAIL)
      die "offline audit FAIL: ${n_block} blocking finding(s) in this tree. Inspect with: poetry run core-admin code audit --offline --severity block
  ${state}
  ${report}"
      ;;
    *)
      die "offline audit produced no recognisable verdict (${detail:-$summary}). Inspect with: poetry run core-admin code audit --offline
  ${state}
  ${report}"
      ;;
  esac
}

# ---- install deps ----------------------------------------------------------
install_deps() {
  step "Installing Python dependencies"
  poetry install --no-interaction
  ok "dependencies installed"
  # ADR-167 D2: the core-cli release CORE's docs correspond to, as `make
  # install` and CI install it. The blocking cli.reference_current rule
  # compares docs/reference/core.md against it; without it the install-time
  # audit stops on a blocking finding. Read from the Makefile's single
  # declaration (make itself is not an installer prerequisite).
  # --no-deps keeps the checkout's own core-runtime.
  local cli_version
  cli_version="$(sed -n 's/^CORE_CLI_DOCS_VERSION := *//p' Makefile)"
  [[ -n "$cli_version" ]] || die "Makefile declares no CORE_CLI_DOCS_VERSION"
  poetry run pip install --quiet --no-deps "core-cli==${cli_version}"
  ok "core-cli ${cli_version} installed (documentation correspondence)"
}

# ---- write .env ------------------------------------------------------------
# set_env_var NAME VALUE FILE — replace every "NAME=..." line in FILE with
# "NAME=VALUE", copying VALUE byte-for-byte. (A sed replacement would
# reinterpret '&' and '\' — which query strings legitimately contain.)
set_env_var() {
  local name="$1" value="$2" file="$3" line
  local tmp="${file}.tmp.$$"
  : > "$tmp"
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" == "${name}="* ]]; then
      printf '%s=%s\n' "$name" "$value" >> "$tmp"
    else
      printf '%s\n' "$line" >> "$tmp"
    fi
  done < "$file"
  mv "$tmp" "$file"
}

write_env() {
  step "Configuring environment"
  if [[ -f .env ]]; then
    ok ".env already exists — leaving it untouched"
  else
    [[ -f .env.example ]] || die ".env.example not found — is this a complete CORE checkout?"
    cp .env.example .env
    # Patch DATABASE_URL and QDRANT_URL for the bare path
    if [[ "$BARE" -eq 1 ]]; then
      # Replace placeholder values with the supplied URLs. The runtime gets
      # the async scheme (see "database URL normalisation" above).
      set_env_var DATABASE_URL "$DB_URL_ASYNC" .env
      set_env_var QDRANT_URL "$QDRANT_URL" .env
      ok "created .env from .env.example with your DB + Qdrant URLs"
    else
      ok "created .env from .env.example (defaults are demo-ready; no API key needed)"
    fi
  fi
  mkdir -p var/run var/logs
}

# env_file_value NAME — the value of NAME= in .env, or empty. Never printed.
env_file_value() {
  local name="$1" line
  [[ -f .env ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    if [[ "$line" == "${name}="* ]]; then printf '%s' "${line#*=}"; return 0; fi
  done < .env
}

# ---- master key (#1374) -----------------------------------------------------
# CORE_MASTER_KEY encrypts stored secrets (a remote model's API key). It cannot
# live in the database it decrypts, so it gets its own owner-only file, read by
# Settings at start (#962). Created once; never printed; an existing key in
# .secrets/core.env or .env is kept.
ensure_master_key() {
  local secrets_file=".secrets/core.env"
  if [[ -f "$secrets_file" ]] && grep -q '^CORE_MASTER_KEY=.' "$secrets_file"; then
    ok "master key present (${secrets_file})"; return 0
  fi
  if [[ -n "$(env_file_value CORE_MASTER_KEY)" ]]; then
    ok "master key present (.env)"; return 0
  fi
  local key
  key="$(poetry run python -c \
    'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')" \
    || die "could not generate a master key (is the Python environment installed?)"
  [[ -n "$key" ]] || die "could not generate a master key"
  mkdir -p .secrets && chmod 700 .secrets
  ( umask 077; printf 'CORE_MASTER_KEY=%s\n' "$key" >> "$secrets_file" )
  ok "master key created (${secrets_file}, owner-only; back it up — stored secrets need it)"
}

# ---- model setup (#1374) ----------------------------------------------------
# Needs the API running. Never fails the install: a missing model is reported
# with the exact command that fixes it, and the setup command to re-run.
setup_models() {
  step "Setting up models (search + code)"
  local url="${LLM_URL:-http://localhost:11434}"
  local -a args=(--url "$url" --embedding-model "$LLM_EMBEDDING_MODEL"
                 --chat-model "$LLM_CHAT_MODEL")
  [[ -z "$LLM_EMBEDDING_URL" ]] || args+=(--embedding-url "$LLM_EMBEDDING_URL")
  [[ -z "$LLM_API_KEY_ENV" ]] || args+=(--api-key-env "$LLM_API_KEY_ENV")
  local rerun="poetry run core-admin llm-resources setup --write ${args[*]}"

  cat <<'EOF'
    What works with which chat model:
      no model             the offline audit
      a light local model  search, single AI calls. Orders ("dev refactor") only
                           if the model's window is large enough. The default,
                           qwen2.5-coder:7b, is not tested for orders.
      a strong model       orders too. deepseek-chat has planned and written one.
    That a prompt fits a model does not mean that the model is good enough.
EOF
  if [[ "$LLM_SETUP" -eq 0 ]]; then
    warn "skipped (--no-llm). The offline audit works without models; search and code generation need them. Later: ${rerun}"
    return 0
  fi
  if [[ -z "$LLM_URL" ]]; then
    local tags
    if ! tags="$(curl -fsS -m 5 "${url}/api/tags" 2>/dev/null)"; then
      warn "no model server found at ${url}."
      warn "Install Ollama (https://ollama.com/download), then run: ${rerun}"
      warn "Or point at another server: ${rerun/--url $url/--url <server URL>}"
      return 0
    fi
    local model
    for model in "$LLM_EMBEDDING_MODEL" "$LLM_CHAT_MODEL"; do
      [[ "$model" == *:* ]] || model="${model}:latest"
      if [[ "$tags" != *"\"${model}\""* ]]; then
        warn "Ollama does not have ${model} yet. Run: ollama pull ${model}"
      fi
    done
  fi
  if poetry run core-admin llm-resources setup --write "${args[@]}"; then
    ok "models set up and answering"
  else
    warn "models are not working yet (see above). After fixing, run: ${rerun}"
  fi
}

# ---- approvals (#1609, ADR-068 D4 solo mode) --------------------------------
# Who may approve is read only from PRINCIPALS_FILE. The one sudo command below
# writes it. An existing file is never changed. Never fails the install.

# Empty when CORE accepts this account as the owner, else CORE's own reason.
approvals_problem() {
  poetry run python -c '
import os, sys
from shared.infrastructure.principal_binding import GOVERNOR, load_principal_binding
b = load_principal_binding()
if b.role_for(os.getuid()) != GOVERNOR:
    sys.stdout.write(b.error or "another account is the governor on this machine")
' 2>/dev/null || printf 'CORE could not check %s' "$PRINCIPALS_FILE"
}

approvals_off() {
  warn "$1"
  warn "Approvals stay OFF: CORE runs, but you cannot approve proposals or onboard a repository."
}

setup_approvals() {
  step "Turning on your approvals"
  local me problem answer
  me="$(id -un)"
  if [[ -e "$PRINCIPALS_FILE" ]]; then
    problem="$(approvals_problem)"
    if [[ -z "$problem" ]]; then
      ok "approvals are on for ${me} (${PRINCIPALS_FILE})"
    else
      approvals_off "${PRINCIPALS_FILE} exists and was left unchanged: ${problem}"
    fi
    return 0
  fi
  if [[ ! "$me" =~ ^[A-Za-z0-9._@][A-Za-z0-9._@-]*$ ]]; then
    approvals_off "the account name '${me}' cannot be written to ${PRINCIPALS_FILE} safely."
    return 0
  fi
  cat <<EOF
  CORE needs to know who may approve changes here. It reads that from one file
  only: ${PRINCIPALS_FILE}, owned by root and outside this repository, so
  that no program and no AI assistant can appoint itself without your password.
  Writing it is the only step that needs sudo. It names your account: ${me}

  What this cannot do: an assistant that runs under your account looks the same
  to CORE as you do. CORE records that with every approval.

EOF
  if [[ ! -t 0 ]]; then
    approvals_off "there is no terminal to ask you at. Re-run ./install-core.sh in a terminal to turn them on."
    return 0
  fi
  read -r -p "  Write this file now with sudo? [y/N] " answer || answer=""
  case "$answer" in
    y|Y|yes|YES) ;;
    *) approvals_off "skipped. Re-run ./install-core.sh to turn them on later."; return 0 ;;
  esac
  # noclobber (set -C): a file that appeared meanwhile is not overwritten.
  if ! printf "mode: solo\nprincipals:\n  '%s': principal.governor\n" "$me" \
      | sudo sh -c 'umask 022; mkdir -p "$(dirname "$1")" && set -C && cat > "$1"' sh "$PRINCIPALS_FILE"; then
    approvals_off "the file was not written. Re-run ./install-core.sh to try again."
    return 0
  fi
  problem="$(approvals_problem)"
  if [[ -z "$problem" ]]; then
    ok "approvals are on for ${me}"
  else
    approvals_off "CORE does not accept the file: ${problem}"
  fi
}

# ---- schema-state gate (ADR-162 D2/D10, U8a) --------------------------------
# One read-only decision shared by both paths. The database is in exactly one
# of three states, and only the first one is ever written to:
#
#   absent   — no `core` namespace exists at all (schema.sql is what creates
#              it). schema.sql is loaded in ONE transaction: a failed load
#              leaves nothing behind and the installer refuses. There is no
#              drop-and-retry. The real read-only `core-admin database status`
#              then has to report CURRENT (exit 0) — a fresh install visibly
#              proves its migration ledger is complete.
#   current  — a `core` namespace exists and `core-admin database status`
#              reports CURRENT: continue. schema.sql is not reloaded and the
#              ledger is not touched.
#   other    — a `core` namespace exists but status is not CURRENT (pending
#              migrations, an empty/unledgered schema, a ledger/schema
#              contradiction, a partial or unrecognised schema) or the check
#              itself cannot run: the real diagnostic is shown and the
#              installer exits non-zero BEFORE any API or daemon is started.
#              It never runs `database migrate`, `--adopt-baseline` or any
#              other mutation, and never guesses a repair.
#
# $1 — a function that runs one read-only SQL query and prints its scalar
#      result (`psql -tAc` semantics); $2 — a function that loads schema.sql
#      atomically. Each path supplies its own pair (docker compose exec vs.
#      the operator's --db-url).
CORE_NAMESPACE_PROBE="SELECT count(*) FROM pg_namespace WHERE nspname = 'core'"
SCHEMA_APPLY_LOG="var/logs/schema-apply.log"
# The one schema source, packaged with the migrations (#1387).
SCHEMA_SQL="src/shared/_migrations/schema.sql"

# The real read-only status check, in the mode's own database. In bare mode
# the supplied --db-url is exported for the check so a pre-existing, unrelated
# .env cannot redirect it (a process-environment DATABASE_URL survives the
# dotenv cascade, #845). Never echoes the URL.
run_status_check() {
  if [[ "$BARE" -eq 1 ]]; then
    DATABASE_URL="$DB_URL_ASYNC" poetry run core-admin database status
  else
    poetry run core-admin database status
  fi
}

refuse_not_current() {
  printf '\n%s✗ The database already holds a CORE schema that is not current — refusing to continue.%s\n' "$R" "$X" >&2
  cat >&2 <<EOF
  The status report above is the diagnosis (pending migrations, an empty
  ledger, a ledger/schema contradiction, or a partial/unrecognised schema).
  Nothing was changed and no service was started. The installer never
  migrates, adopts a baseline or drops a schema.

  Upgrading a database created by a released version is an operator-run
  step, never done by the installer: follow the procedure
  "Upgrade a CORE database" in docs/upgrading.md
  (https://dariusznewecki.github.io/CORE/upgrading/),
  then re-run this installer once 'core-admin database status' exits 0.

  Diagnose again at any time (read-only):  poetry run core-admin database status
EOF
  exit 1
}

schema_state_gate() {
  local query_fn="$1" load_fn="$2" present rc
  step "Checking the database schema state (read-only)"
  present="$("$query_fn" "$CORE_NAMESPACE_PROBE" 2>/dev/null | tr -d '[:space:]')" \
    || die "Could not inspect the database schema state. Nothing was changed; no service was started."
  case "$present" in
    0)
      ok "no CORE schema present — this is a fresh database"
      step "Applying the constitutional schema (one transaction)"
      if "$load_fn"; then
        ok "schema applied from schema.sql"
      else
        die "Schema load failed and was rolled back — the database still holds no CORE schema. Nothing was started. Details: ${SCHEMA_APPLY_LOG}"
      fi
      step "Verifying the migration ledger of the fresh install (read-only)"
      rc=0; run_status_check || rc=$?
      [[ "$rc" -eq 0 ]] \
        || die "A fresh schema.sql load did not produce a current ledger (status exit ${rc}). This is a packaging defect — do not start CORE against this database."
      ok "migration ledger is current — verified by 'core-admin database status'"
      ;;
    1)
      ok "a CORE schema is present — verifying it is current (never reloaded, never migrated)"
      rc=0; run_status_check || rc=$?
      case "$rc" in
        0) ok "database is current — continuing" ;;
        2) refuse_not_current ;;
        *) die "The schema status check itself failed (exit ${rc}). Nothing was changed; no service was started. Run 'poetry run core-admin database status' to see why." ;;
      esac
      ;;
    *)
      die "Unexpected schema probe result. Nothing was changed; no service was started."
      ;;
  esac
}

# ===========================================================================
# DOCKER PATH
# ===========================================================================
run_docker() {
  need() { command -v "$1" >/dev/null 2>&1 || die "Missing '$1'. $2"; ok "$1"; }

  step "Checking prerequisites"
  need docker "Install Docker Engine: https://docs.docker.com/engine/install/"
  docker compose version >/dev/null 2>&1 \
    || die "Docker Compose v2 is required (the 'docker compose' subcommand)."
  ok "docker compose"
  docker info >/dev/null 2>&1 \
    || die "Docker is installed but the daemon is not running ('docker info' failed). Start it (e.g. 'sudo systemctl start docker', or open Docker Desktop), make sure your user can reach it, and re-run."
  ok "docker daemon"
  need poetry "Install Poetry: https://python-poetry.org/docs/#installation"
  check_python

  install_deps
  write_env

  # ---- start services --------------------------------------------------------
  step "Starting Postgres + Qdrant"
  docker compose up -d
  # Wait for Postgres to be truly ready. On first start the official image runs
  # initdb behind a temporary socket-only server, then restarts — so pg_isready
  # can race the schema apply. Reliable signal: the log line that appears after
  # "PostgreSQL init process complete" (or any ready line on existing volumes).
  printf '  waiting for Postgres'
  db_ready=0
  for i in $(seq 1 90); do
    logs="$(docker compose logs postgres 2>/dev/null)"
    if printf '%s\n' "$logs" | grep -q 'PostgreSQL init process complete'; then
      if printf '%s\n' "$logs" | sed -n '/PostgreSQL init process complete/,$p' \
           | grep -q 'database system is ready to accept connections'; then
        db_ready=1; printf '\n'; ok "Postgres ready (fresh init)"; break
      fi
    elif [[ "$i" -ge 6 ]] \
         && printf '%s\n' "$logs" | grep -q 'database system is ready to accept connections' \
         && ! printf '%s\n' "$logs" | grep -q 'shutting down'; then
      db_ready=1; printf '\n'; ok "Postgres ready (existing volume)"; break
    fi
    printf '.'; sleep 2
  done
  [[ "$db_ready" -eq 1 ]] \
    || die "Postgres did not become ready within 180s. Check 'docker compose logs postgres'."

  # The log signal above can still precede the first accepted connection;
  # confirm with a real query before deciding anything about the schema.
  printf '  confirming a connection'
  db_ok=0
  for i in $(seq 1 30); do
    if docker compose exec -T postgres psql -U postgres -d core -tAc 'SELECT 1' 2>/dev/null \
         | grep -q '^1$'; then
      db_ok=1; printf '\n'; ok "Postgres accepting connections"; break
    fi
    printf '.'; sleep 2
  done
  [[ "$db_ok" -eq 1 ]] \
    || die "Postgres is not accepting connections. Check 'docker compose logs postgres'."

  # ---- schema state (read-only decision; see schema_state_gate) --------------
  docker_db_query() {
    docker compose exec -T postgres psql -U postgres -d core -tAc "$1"
  }
  docker_db_load_schema() {
    # One transaction: either the whole schema lands or nothing does.
    docker compose exec -T postgres psql -v ON_ERROR_STOP=1 --single-transaction -q \
      -U postgres -d core < "$SCHEMA_SQL" > "$SCHEMA_APPLY_LOG" 2>&1
  }
  schema_state_gate docker_db_query docker_db_load_schema

  # ---- verify ----------------------------------------------------------------
  verify_offline_audit docker

  ensure_master_key

  # ---- start API -------------------------------------------------------------
  step "Starting the CORE API"
  if curl -fsS "http://${API_HOST}:${API_PORT}/health" >/dev/null 2>&1; then
    ok "API already running at http://${API_HOST}:${API_PORT}"
    [[ -S "$API_SOCKET" ]] \
      || warn "it runs without the socket approvals need (${API_SOCKET}). Stop it with 'make stop', then re-run this installer."
  else
    rm -f "$API_SOCKET"   # left by an API that was stopped
    nohup poetry run python -m api.serve \
      --uds "$API_SOCKET" --host "$API_HOST" --port "$API_PORT" \
      >>"$API_LOG" 2>&1 &
    echo $! > "$API_PID_FILE"
    printf '  waiting for the API'
    for i in $(seq 1 30); do
      if curl -fsS "http://${API_HOST}:${API_PORT}/health" >/dev/null 2>&1; then
        printf '\n'; ok "API up (PID $(cat "$API_PID_FILE"), logs: ${API_LOG})"; break
      fi
      printf '.'; sleep 2
      [[ "$i" -lt 30 ]] || { printf '\n'; die "API did not respond within 60s. Check ${API_LOG}."; }
    done
  fi

  setup_models
  setup_approvals

  # ---- done ------------------------------------------------------------------
  # ADR-155 D1: installation must NOT run the demo. The isolated
  # consequence-chain demo is offered as an explicit, opt-in command below — it
  # spins up its own disposable infrastructure and never touches this checkout.
  step "CORE is yours"
  cat <<EOF

  CORE is installed and running.

  See CORE govern itself, end to end, in one isolated run (opt-in, needs Docker):
    poetry run core-admin demo consequence-chain

  Try it yourself:
    poetry run core-admin code audit --offline      # audit this repo, no services
    poetry run core-admin runtime dashboard         # governor situational awareness

  Approve what CORE proposes (when approvals are on):
    export CORE_API_URL="unix://$(pwd)/${API_SOCKET}"
    poetry run core proposals list
    poetry run core proposals approve <id>

  Turn on autonomy (needed to approve proposals; CORE then repairs small
  violations and commits them on its own, and with a model connected it also
  writes tests, up to a daily limit: see docs/getting-started.md):
    make daemon-start

  Watch CORE write code (uses the models set up above):
    poetry run core-admin workers remediate <rule>

  Check or change the models:
    poetry run core-admin llm-resources check
    poetry run core-admin llm-resources setup --help

  Docs: https://dariusznewecki.github.io/CORE/
EOF
}

# ===========================================================================
# BARE PATH
# ===========================================================================
run_bare() {
  need() { command -v "$1" >/dev/null 2>&1 || die "Missing '$1'. $2"; ok "$1"; }

  step "Checking prerequisites"
  need poetry "Install Poetry: https://python-poetry.org/docs/#installation"
  check_python
  need psql "Install the PostgreSQL client: https://www.postgresql.org/download/"

  # Pre-flight: verify DB and Qdrant are reachable before touching anything.
  step "Verifying connectivity"
  # The URL carries credentials — never echo it in an error.
  psql "${DB_URL_LIBPQ}" -c "SELECT 1" >/dev/null 2>&1 \
    || die "Cannot connect to the database with the supplied --db-url. Verify the URL and that the server is reachable."
  ok "Postgres reachable"
  curl -fsS "${QDRANT_URL}/collections" >/dev/null 2>&1 \
    || die "Cannot reach Qdrant at ${QDRANT_URL}. Verify the URL and that the server is running."
  ok "Qdrant reachable"

  install_deps
  write_env

  # A pre-existing .env is left untouched (above) — but start.sh's runtime
  # reads it. Say so when it names a different database than --db-url; the
  # schema check below inspects --db-url, as asked. Values are never printed.
  if [[ -n "$(env_file_value DATABASE_URL)" && "$(env_file_value DATABASE_URL)" != "$DB_URL_ASYNC" ]]; then
    warn "the existing .env names a DATABASE_URL different from --db-url; the schema check uses --db-url, start.sh will use .env"
  fi

  # ---- schema state (read-only decision; see schema_state_gate) --------------
  bare_db_query() {
    psql "${DB_URL_LIBPQ}" -tAc "$1"
  }
  bare_db_load_schema() {
    # One transaction: either the whole schema lands or nothing does. Output
    # goes to the log — psql's messages must never carry the URL to the terminal.
    psql "${DB_URL_LIBPQ}" -v ON_ERROR_STOP=1 --single-transaction -q -f "$SCHEMA_SQL" \
      > "$SCHEMA_APPLY_LOG" 2>&1
  }
  schema_state_gate bare_db_query bare_db_load_schema

  ensure_master_key

  # ---- write start.sh / stop.sh ----------------------------------------------
  step "Writing start.sh and stop.sh"

  cat > start.sh <<'STARTEOF'
#!/usr/bin/env bash
# Start the CORE API and daemon (bare mode — you supply the infra).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p var/run var/logs
API_HOST="${CORE_API_HOST:-127.0.0.1}"
API_PORT="${CORE_API_PORT:-8000}"

echo "Starting CORE API..."
rm -f var/run/core-api.sock   # left by an API that was stopped
nohup poetry run python -m api.serve \
  --uds var/run/core-api.sock --host "$API_HOST" --port "$API_PORT" \
  >> var/logs/core-api.log 2>&1 &
echo $! > var/run/core-api.pid
echo "  API PID $(cat var/run/core-api.pid) — logs: var/logs/core-api.log"

# The daemon, the proposal worker and the audit sensors; fails when one does.
if ! CORE_DAEMON_LOG_DIR=var/logs infra/scripts/core-daemon.sh start; then
  echo "CORE did NOT start. Stopping the API again." >&2
  ./stop.sh
  exit 1
fi

echo "CORE is running."
STARTEOF
  chmod +x start.sh
  ok "start.sh written"

  cat > stop.sh <<'STOPEOF'
#!/usr/bin/env bash
# Stop the CORE API and daemon.
set -euo pipefail
cd "$(dirname "$0")"
stop_pid() {
  local f="$1" name="$2"
  if [[ -f "$f" ]]; then
    pid=$(cat "$f")
    if kill "$pid" 2>/dev/null; then
      for _ in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
      kill -KILL "$pid" 2>/dev/null || true
      echo "  stopped ${name} (PID ${pid})"
    else
      echo "  ${name} not running"
    fi
    rm -f "$f"
  else
    echo "  no PID file for ${name}"
  fi
}
infra/scripts/core-daemon.sh stop
stop_pid var/run/core-api.pid    "API"
STOPEOF
  chmod +x stop.sh
  ok "stop.sh written"

  # ---- verify ----------------------------------------------------------------
  verify_offline_audit bare
  setup_approvals

  # ---- done ------------------------------------------------------------------
  step "CORE is ready"
  cat <<EOF

  CORE is installed. Start it with:

    ./start.sh          # API + background work; with a model connected CORE also
                        # writes tests on its own, up to a daily limit
                        # (docs/getting-started.md)
    ./stop.sh           # graceful shutdown

  Try it:
    poetry run core-admin code audit --offline      # offline audit, no services
    poetry run core-admin runtime dashboard         # situational awareness

  Approve what CORE proposes (when approvals are on):
    export CORE_API_URL="unix://$(pwd)/${API_SOCKET}"
    poetry run core proposals list

  Then set up the models CORE uses for search and code (Ollama by default;
  --help lists the options for another server):
    poetry run core-admin llm-resources setup --write

  Docs: https://dariusznewecki.github.io/CORE/
EOF
}

# ===========================================================================
# DISPATCH
# ===========================================================================
if [[ "$BARE" -eq 1 ]]; then
  run_bare
else
  run_docker
fi

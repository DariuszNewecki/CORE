#!/usr/bin/env bash
# Start, stop or show CORE's background processes on a normal install (#1609).
# Used by `make daemon-start|stop|status` and by start.sh / stop.sh; a server
# with systemd units uses those instead.
#
# Three processes: the daemon with the light workers; proposal_consumer_worker,
# which tries, carries out and commits proposals; and the audit sensors, which
# find what is wrong (#1632). `daemon start` alone leaves the last two out
# (requires_dedicated_process), so nothing would be found and no change could
# be approved. On a server every sensor has a unit of its own.
#
# Each process writes and removes its own PID file: its PID, then the identity
# of the code it loaded, which `status` uses to say that work is paused.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

POETRY="${POETRY:-poetry}"
LOG_DIR="${CORE_DAEMON_LOG_DIR:-var/log}"
START_WAIT="${CORE_DAEMON_START_WAIT:-180}"
WORKER="proposal_consumer_worker"
NAMES=(daemon worker sensors)

title() {
  case "$1" in
    daemon) echo "Daemon" ;;
    worker) echo "Proposal worker" ;;
    sensors) echo "Audit sensors" ;;
  esac
}
# File name of process $1, without its extension.
base() {
  case "$1" in
    daemon) echo "core-daemon" ;;
    worker) echo "core-daemon-worker-${WORKER}" ;;
    sensors) echo "core-daemon-sensors" ;;
  esac
}
pid_file() { echo "var/run/$(base "$1").pid"; }
log_file() { echo "${LOG_DIR}/$(base "$1").log"; }

# True while PID $1 is a CORE daemon process, not another program that got a
# stale PID.
alive() {
  local cmd
  # The braces also silence the shell's own message when the process is gone.
  cmd="$({ tr '\0' ' ' < "/proc/$1/cmdline"; } 2>/dev/null)" || return 1
  [[ "$cmd" == *"daemon start"* ]]
}

# PID of the running process $1, or empty.
running() {
  local pid
  pid="$(head -n 1 "$(pid_file "$1")" 2>/dev/null)" || return 0
  if [[ "$pid" =~ ^[0-9]+$ ]] && alive "$pid"; then echo "$pid"; fi
}

# End the PIDs given: ask, wait up to 30 s, then force.
end() {
  local pid left
  for pid in "$@"; do kill -TERM "$pid" 2>/dev/null || true; done
  for _ in $(seq 1 60); do
    left=0
    for pid in "$@"; do if alive "$pid"; then left=1; fi; done
    [[ "$left" -eq 0 ]] && return 0
    sleep 0.5
  done
  for pid in "$@"; do
    if alive "$pid"; then
      echo "⚠️  PID ${pid} did not stop within 30 s: forced"
      kill -KILL "$pid" 2>/dev/null || true
    fi
  done
  sleep 1
}

start() {
  local name pid log failed=0
  local -A pids=() from=()
  mkdir -p var/run "$LOG_DIR"
  for name in "${NAMES[@]}"; do
    pid="$(running "$name")"
    if [[ -n "$pid" ]]; then
      echo "⚠️  $(title "$name") already running (PID ${pid})"
      continue
    fi
    echo "🟢 Starting: $(title "$name")..."
    log="$(log_file "$name")"
    touch "$log"
    from[$name]=$(( $(wc -c < "$log") + 1 ))
    local -a cmd=("$POETRY" run core-admin daemon start)
    case "$name" in
      worker) cmd+=(--only "$WORKER") ;;
      sensors) cmd+=(--sensors) ;;
    esac
    nohup "${cmd[@]}" >> "$log" 2>&1 < /dev/null &
    pids[$name]=$!
  done

  for name in "${NAMES[@]}"; do
    [[ -n "${pids[$name]:-}" ]] || continue
    pid="${pids[$name]}"
    log="$(log_file "$name")"
    local state="not ready after ${START_WAIT} s"
    for _ in $(seq 1 "$START_WAIT"); do
      if ! kill -0 "$pid" 2>/dev/null; then state="ended"; break; fi
      if tail -c +"${from[$name]}" "$log" | grep -c 'worker(s) started' >/dev/null; then
        state="ready"; break
      fi
      sleep 1
    done
    if [[ "$state" == ready ]]; then
      echo "✅ $(title "$name") started (PID ${pid}) — logs: ${log}"
    else
      failed=1
      echo "❌ $(title "$name") failed to start (${state}). The end of ${log}:"
      tail -c +"${from[$name]}" "$log" | tail -n 15
    fi
  done

  if [[ "$failed" -eq 1 ]]; then
    end "${pids[@]}"
    for name in "${!pids[@]}"; do rm -f "$(pid_file "$name")"; done
    echo "❌ CORE's background work did NOT start. What this command started was stopped again."
    return 1
  fi
}

stop() {
  local name pid
  local -a stopping=()
  for name in sensors worker daemon; do
    pid="$(running "$name")"
    if [[ -n "$pid" ]]; then
      echo "🛑 Stopping: $(title "$name") (PID ${pid})..."
      stopping+=("$pid")
    else
      echo "ℹ️  $(title "$name") not running"
    fi
  done
  [[ "${#stopping[@]}" -eq 0 ]] || end "${stopping[@]}"
  for pid in ${stopping[@]+"${stopping[@]}"}; do
    if alive "$pid"; then echo "❌ PID ${pid} is still running"; return 1; fi
  done
  for name in "${NAMES[@]}"; do rm -f "$(pid_file "$name")"; done
  [[ "${#stopping[@]}" -eq 0 ]] || echo "✅ Stopped"
}

status() {
  local name pid notice any=0
  for name in "${NAMES[@]}"; do
    pid="$(running "$name")"
    if [[ -n "$pid" ]]; then
      any=1
      echo "🟢 $(title "$name") is RUNNING (PID ${pid}) — logs: $(log_file "$name")"
    else
      echo "🔴 $(title "$name") is STOPPED"
      rm -f "$(pid_file "$name")"
    fi
  done
  # Running is not working: after a change to src/ the workers wait for a
  # restart (ADR-030). A failed check is said, never read as "not paused".
  [[ "$any" -eq 1 ]] || return 0
  if notice="$("$POETRY" run core-admin daemon paused 2>/dev/null)"; then
    [[ -z "$notice" ]] || echo "⚠️  ${notice}"
  else
    echo "⚠️  Could not check whether CORE's work is paused"
  fi
}

case "${1:-}" in
  start|stop|status) "$1" ;;
  *) echo "Usage: $0 start|stop|status" >&2; exit 2 ;;
esac

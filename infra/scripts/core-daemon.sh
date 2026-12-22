#!/usr/bin/env bash
# Start, stop or show CORE's background processes on a normal install (#1609).
# Used by `make daemon-start|stop|status` and by start.sh / stop.sh; a server
# with systemd units uses those instead.
#
# Two processes, as on a server: the daemon with the light workers, and
# proposal_consumer_worker, which tries, carries out and commits proposals. It
# needs its own process (requires_dedicated_process), so `daemon start` alone
# leaves it out and no change could ever be approved.
#
# Each process writes and removes its own PID file.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

POETRY="${POETRY:-poetry}"
LOG_DIR="${CORE_DAEMON_LOG_DIR:-var/log}"
START_WAIT="${CORE_DAEMON_START_WAIT:-180}"
WORKER="proposal_consumer_worker"
NAMES=(daemon worker)

title()    { [[ "$1" == daemon ]] && echo "Daemon" || echo "Proposal worker"; }
pid_file() { [[ "$1" == daemon ]] && echo "var/run/core-daemon.pid" || echo "var/run/core-daemon-worker-${WORKER}.pid"; }
log_file() { [[ "$1" == daemon ]] && echo "${LOG_DIR}/core-daemon.log" || echo "${LOG_DIR}/core-daemon-worker-${WORKER}.log"; }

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
  pid="$(cat "$(pid_file "$1")" 2>/dev/null)" || return 0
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
    [[ "$name" == daemon ]] || cmd+=(--only "$WORKER")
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
  for name in worker daemon; do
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
  local name pid
  for name in "${NAMES[@]}"; do
    pid="$(running "$name")"
    if [[ -n "$pid" ]]; then
      echo "🟢 $(title "$name") is RUNNING (PID ${pid}) — logs: $(log_file "$name")"
    else
      echo "🔴 $(title "$name") is STOPPED"
      rm -f "$(pid_file "$name")"
    fi
  done
}

case "${1:-}" in
  start|stop|status) "$1" ;;
  *) echo "Usage: $0 start|stop|status" >&2; exit 2 ;;
esac

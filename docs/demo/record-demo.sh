#!/usr/bin/env bash
# Records CORE's terminal demo: the README "A new project" flow, run for real
# on core-runtime from PyPI in a fresh directory outside any clone.
#
#   asciinema rec docs/demo/core-demo.cast -i 3 -c "bash docs/demo/record-demo.sh"
#   agg docs/demo/core-demo.cast docs/demo/core-demo.gif
#
# Every command is typed on screen, then run; nothing is faked.
set -euo pipefail

PYTHON=${PYTHON:-/usr/bin/python3}
TYPE_DELAY=${TYPE_DELAY:-0.03}

# A clean environment: no venv or CORE checkout on PATH, a 100x30 terminal.
export PATH=/usr/local/bin:/usr/bin:/bin
unset VIRTUAL_ENV PYTHONPATH
export COLUMNS=100 LINES=30
stty cols 100 rows 30 2>/dev/null || true
# git needs an identity for the commit; set it without showing it.
export GIT_AUTHOR_NAME=demo GIT_AUTHOR_EMAIL=demo@example.invalid
export GIT_COMMITTER_NAME=demo GIT_COMMITTER_EMAIL=demo@example.invalid
export GIT_CONFIG_COUNT=2
export GIT_CONFIG_KEY_0=init.defaultBranch GIT_CONFIG_VALUE_0=main
export GIT_CONFIG_KEY_1=advice.defaultBranchName GIT_CONFIG_VALUE_1=false

work=$(mktemp -d /tmp/core-demo.XXXXXX)
trap 'rm -rf "$work"' EXIT
cd "$work"

# Print a prompt, type the command, then run it. The exit status must be
# ${expect:-0}: a FAIL verdict that should be a PASS stops the recording.
run() {
    printf '\033[1;32m$\033[0m '
    local i
    for ((i = 0; i < ${#1}; i++)); do
        printf '%s' "${1:i:1}"
        sleep "$TYPE_DELAY"
    done
    sleep 0.4
    printf '\n'
    local status=0
    eval "$1" || status=$?
    if [ "$status" != "${expect:-0}" ]; then
        echo "record-demo: exit $status, expected ${expect:-0}: $1" >&2
        exit 1
    fi
}

# Hold the screen on a verdict. Recorded with an idle limit (-i 3) so the
# silent install is cut short; a no-op reset each second keeps the hold.
hold() {
    local i
    for ((i = 0; i < $1; i++)); do
        printf '\033[0m'
        sleep 1
    done
}

say() { printf '\033[1;36m# %s\033[0m\n' "$1"; sleep 1; }

clear
say "CORE: the rulebook your AI agent has to pass before its changes merge"
run "python3 -m venv .venv && . .venv/bin/activate"
run "pip install -q core-runtime"
# The caption names the version; stop if PyPI served another.
version=$(pip show core-runtime | sed -n 's/^Version: //p')
[ "$version" = "3.3.0" ] || { echo "expected core-runtime 3.3.0, got $version" >&2; exit 1; }

run "core-admin project new myproject --write"
run "cd myproject"
run "git init"
run "core-admin project adopt-pack core/starter-python --write"
run "git add -A && git commit -m 'Adopt core/starter-python'"
clear
say "A clean project: the audit passes"
run "core-admin code audit --offline"
hold 4

clear
say "Add the kind of code an agent often writes: a bare except"
cat_cmd=$(cat <<'CMD'
cat > src/myproject/agent_code.py <<'EOF'
"""Code an AI agent might write."""


def read_config(path):
    """Return the file's text, or an empty string if it cannot be read."""
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except:
        return ""
EOF
CMD
)
run "$cat_cmd"
expect=1 run "core-admin code audit --offline --verbose"
hold 7

clear
say "Name the exception, and the audit passes again"
run "sed -i.bak 's/except:/except OSError:/' src/myproject/agent_code.py && rm src/myproject/agent_code.py.bak"
run "core-admin code audit --offline"
hold 4

printf '\nWhere CORE gets it wrong: https://dariusznewecki.github.io/CORE/cold-reviewer/#known-limits\n'
hold 4

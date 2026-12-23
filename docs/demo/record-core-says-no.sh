#!/usr/bin/env bash
# Records "CORE says no": an assistant's change puts a secret key into the code,
# and a running CORE refuses it. Run for real; nothing is faked.
#
#   asciinema rec raw.cast --cols 72 --rows 18 -c "bash docs/demo/record-core-says-no.sh"
#   python3 docs/demo/speed-up-waits.py raw.cast docs/demo/core-says-no.cast
#
# Needs a full install with its API running (docs/getting-started.md); CORE_DIR names
# that checkout (default: this one). The change, core-says-no.patch, was written on
# purpose with a fake key; the first screen says so. The wait prints real seconds, and
# speed-up-waits.py plays only that part faster. The GIF was rendered from the cast
# with asciinema-player and ffmpeg.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "${CORE_DIR:-$here/../..}"
venv=$(poetry env info -p)
export PATH="$venv/bin:$PATH" GIT_PAGER=cat
stty cols 72 rows 18
mkdir -p var/tmp
cp "$here/core-says-no.patch" var/tmp/change.patch
cp "$here/core-says-no-ask.py" var/tmp/ask_core.py

title() { printf '\n  \033[1;37m%s\033[0m\n' "$1"; }
say()   { printf '  \033[1;33m%s\033[0m\n' "$1"; }
type_() { printf '\n  \033[1;36m$\033[0m '; local i; for ((i=0;i<${#1};i++)); do printf '%s' "${1:i:1}"; sleep 0.03; done; sleep 0.3; printf '\n'; }
hold()  { local i; for ((i=0;i<$1;i++)); do printf '\033[0m'; sleep 1; done; }

clear
title "CORE says no"
echo
say "An AI assistant changes some code."
say "CORE checks the change before it is accepted."
echo
printf '  \033[2mA real run. The bad change was planted on purpose.\033[0m\n'
hold 5

clear; echo
say "The assistant puts a secret key into the code:"
type_ "grep '^+API_KEY' var/tmp/change.patch"
grep '^+API_KEY' var/tmp/change.patch | sed 's/^/  /'
hold 4

clear; echo
say "It sends the change to CORE."
type_ "python var/tmp/ask_core.py var/tmp/change.patch"
if python var/tmp/ask_core.py var/tmp/change.patch; then echo "accepted?" >&2; exit 1; fi
echo
say "The tests pass. CORE still says no."
hold 7

clear; echo
say "The project is unchanged. Nothing was committed:"
type_ "git status"
git status | sed 's/^/  /'
hold 3
echo
say "The key has to go before CORE will accept the change."
printf '\n  \033[2mgithub.com/DariuszNewecki/CORE\033[0m\n'
hold 5

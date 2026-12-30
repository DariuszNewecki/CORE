#!/usr/bin/env bash
# List the newest PyPI release of core-runtime in the MCP registry.
#
#   bash /opt/dev/CORE/scripts/publish_mcp_registry.sh
#
# Run by the governor, as themselves: the registry accepts only the GitHub
# login that owns the name. No arguments. Safe to run again: a version that is
# already listed is left alone. See docs/release.md, "Cutting a release".
set -euo pipefail

name="io.github.DariuszNewecki/core"
raw="https://raw.githubusercontent.com/DariuszNewecki/CORE"
registry="https://registry.modelcontextprotocol.io/v0/servers"
releases="https://github.com/modelcontextprotocol/registry/releases/latest/download"

say() { printf '%s\n' "$*"; }
die() { printf 'STOPPED: %s\n' "$*" >&2; exit 1; }

listed() {
    curl -fsS "$registry?search=$name&version=latest" | python3 -c '
import json, sys
for entry in json.load(sys.stdin)["servers"]:
    if entry["server"]["name"] == sys.argv[1]:
        print(entry["server"]["version"])' "$name"
}

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cd "$work"

version="$(curl -fsS https://pypi.org/pypi/core-runtime/json |
    python3 -c 'import json, sys; print(json.load(sys.stdin)["info"]["version"])')"
current="$(listed)"
say "On PyPI: $version. In the MCP registry: ${current:-nothing}."
if [ "$current" = "$version" ]; then
    say "DONE: nothing to do."
    exit 0
fi

curl -fsSLO "$raw/v$version/server.json" || die "no server.json at tag v$version"
python3 -c '
import json, sys
server = json.load(open("server.json"))
found = {server["version"], *(p["version"] for p in server["packages"])}
sys.exit(found != {sys.argv[1]})' "$version" || die "server.json at v$version names another version"

publisher="$(command -v mcp-publisher || true)"
if [ -z "$publisher" ]; then
    os="$(uname -s | tr '[:upper:]' '[:lower:]')"
    case "$(uname -m)" in
        x86_64) arch=amd64 ;;
        arm64 | aarch64) arch=arm64 ;;
        *) die "no mcp-publisher for $(uname -m)" ;;
    esac
    say "mcp-publisher is not installed; using a temporary copy from its official release."
    curl -fsSL "$releases/mcp-publisher_${os}_${arch}.tar.gz" | tar -xz mcp-publisher
    publisher="$work/mcp-publisher"
fi

say "Next: open the address shown, enter the code, approve. The rest runs by itself."
"$publisher" login github
"$publisher" publish

for _ in 1 2 3 4 5 6; do
    if [ "$(listed)" = "$version" ]; then
        say "DONE: the MCP registry lists $version."
        exit 0
    fi
    sleep 5
done
die "published, but the registry does not show $version yet; run this again in a minute"

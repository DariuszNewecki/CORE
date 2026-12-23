"""Send one patch to CORE over MCP, as an assistant does, and print CORE's answer in plain words.

Every result below is read from CORE's reply; the rule's text comes from CORE's law_rule tool.
"""

from __future__ import annotations

import asyncio
import json
import sys
import textwrap
import time

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


B, G, R, D, X = "\033[1m", "\033[1;32m", "\033[1;31m", "\033[2m", "\033[0m"
FF, PLAY = "\033]9;ff\007", "\033]9;play\007"  # marks for speed-up-waits.py; invisible
CHECKS = {"tests": "Tests", "ruff": "Code style", "full_audit": "Project rules"}


async def main(patch, server, devnull):
    params = StdioServerParameters(command=server["command"], args=server["args"])
    async with stdio_client(params, errlog=devnull) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()

            async def call(tool, **args):
                res = await s.call_tool(tool, args)
                return json.loads("".join(c.text for c in res.content))

            run = (await call("validate_change", patch=patch))["validation_run_id"]
            t0 = time.time()
            print(FF, end="")
            nxt = 0
            while True:
                el = int(time.time() - t0)
                print(
                    f"\r  CORE is checking it … {el} s {D}(real seconds, sped up){X} ",
                    end="",
                    flush=True,
                )
                if el >= nxt:
                    a = await call(
                        "submit_change",
                        patch=patch,
                        validation_run_id=run,
                        goal="Log in without configuration",
                        anchor_kind="governor_request",
                        anchor_refs=["log in without configuration"],
                        producer="Claude (AI assistant, via MCP)",
                    )
                    if a.get("submitted") or a.get("validation_status") in (
                        "failed",
                        "completed",
                    ):
                        break
                    nxt = el + 5
                await asyncio.sleep(1)
            print(PLAY + "\n")
            for key, label in CHECKS.items():
                ok = a["validation_results"][key]
                print(
                    f"  {label:<15}{G + 'pass' if ok else R + 'REFUSED'}{X}", flush=True
                )
                await asyncio.sleep(1)
            for f in a["blocking_findings"]:
                law = await call("law_rule", rule_id=f["rule_id"])
                text = law["answer"]["statement"]
                print(f"\n  {B}The rule it breaks:{X}")
                print(
                    textwrap.fill(text, 64, initial_indent="  ", subsequent_indent="  ")
                )
                print(
                    f"  {D}{f['file_path'].rsplit('/', 1)[1]}, line {f['line_number']}{X}",
                    flush=True,
                )
            return 0 if a.get("submitted") else 1


with (
    open(sys.argv[1], encoding="utf-8") as change,
    open(".mcp.json", encoding="utf-8") as config,
    open("/dev/null", "w") as devnull,
):
    core = json.load(config)["mcpServers"]["core"]
    sys.exit(asyncio.run(main(change.read(), core, devnull)))

#!/bin/sh
# Stop hook: a reply to the governor is at most 5 lines outside code blocks.
# The governor's standing rule ("outcome + decision, <=5 lines, no progress
# narration"), repeated for months as text, enforced here instead (L46).
#
# The reply judged is the event's last_assistant_message: Claude Code writes
# the transcript asynchronously, so at Stop time transcript_path may not hold
# this turn's reply yet (hooks reference, "Stop input"). An event without
# the field is a failure (exit 1, a visible "hook failed" notice), not a pass:
# a Stop hook cannot block on its own failure, so it must at least be seen.
exec python3 -I -c '
import json, sys
LIMIT = 5
event = json.load(sys.stdin)
if event.get("stop_hook_active"):
    sys.exit(0)  # one rewrite per reply; never loop
text = event.get("last_assistant_message")
if not isinstance(text, str):
    print("core-chat-length: the Stop event has no last_assistant_message; "
          "this Claude Code is too old for the hook", file=sys.stderr)
    sys.exit(1)
lines, fenced = 0, False
for line in text.splitlines():
    if line.strip().startswith("```"):
        fenced = not fenced
        continue
    if not fenced and line.strip():
        lines += 1
if lines > LIMIT:
    print(json.dumps({"decision": "block", "reason": (
        f"Your reply has {lines} lines outside code blocks; the governor allows {LIMIT}. "
        "Rewrite it: the outcome in one line, then the one decision or action needed. "
        "No progress narration. Detail belongs in commits, ADRs or docs/.")}))
'

#!/bin/sh
# Stop hook (#1307): one line, the UTC time, in ~/.cache/governor-questions.log
# for each final reply that ends with "?". Counts questions to the governor;
# never blocks. A rewrite forced by another Stop hook is not counted twice.
#
# The reply judged is the event's last_assistant_message, not the transcript,
# which Claude Code writes asynchronously and may lag this turn's reply
# (hooks reference, "Stop input"). An event without the field is a failure
# (exit 1, a visible "hook failed" notice), never a silent "no question".
exec python3 -I -c '
import json, os, sys, datetime
event = json.load(sys.stdin)
if event.get("stop_hook_active"):
    sys.exit(0)
text = event.get("last_assistant_message")
if not isinstance(text, str):
    print("core-question-count: the Stop event has no last_assistant_message; "
          "this Claude Code is too old for the hook", file=sys.stderr)
    sys.exit(1)
if text.rstrip().endswith("?"):
    log = os.path.expanduser("~/.cache/governor-questions.log")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "a", encoding="utf-8") as fh:
        fh.write(datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") + "\n")
'

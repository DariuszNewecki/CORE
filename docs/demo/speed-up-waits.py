"""Play the marked waits faster. Usage: speed-up-waits.py raw.cast movie.cast

Only timestamps between the marks change (each wait lasts about 5 s in the movie);
the text on screen is untouched, so its counter still shows the real seconds.
"""

from __future__ import annotations

import json
import sys


FF, PLAY, WAIT = "\x1b]9;ff\x07", "\x1b]9;play\x07", 5.0
lines = open(sys.argv[1], encoding="utf-8").read().splitlines()
events = [json.loads(x) for x in lines[1:]]
spans, start = [], None
for t, _, d in events:
    if FF in d:
        start = t
    if PLAY in d and start is not None:
        spans.append((start, t))
        start = None


def new_time(t):
    out = t
    for a, b in spans:
        if b - a > WAIT:
            out -= (min(max(t, a), b) - a) * (1 - WAIT / (b - a))
    return round(out, 6)


with open(sys.argv[2], "w", encoding="utf-8") as f:
    f.write(lines[0] + "\n")
    for t, k, d in events:
        f.write(
            json.dumps(
                [new_time(t), k, d.replace(FF, "").replace(PLAY, "")],
                ensure_ascii=False,
            )
            + "\n"
        )
print(
    "real",
    events[-1][0],
    "s; movie",
    new_time(events[-1][0]),
    "s; waits",
    [round(b - a) for a, b in spans],
)

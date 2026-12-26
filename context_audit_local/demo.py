"""Reproducible, offline failure-triage tasks. No real sessions or model calls."""

import json

from .audit import audit


# The task is to identify which checks failed in the *latest* test run.
CHECKS = (
    "parser preserves quoted delimiters when importing a multi-line customer record",
    "export preserves line boundaries when the final record has no trailing newline",
)
TASKS = (
    ((False, False), (False, True)),  # Only an unchanged pass is redundant.
    ((True, False), (True, False)),   # All evidence disappears. Request a reread.
    ((True, False), (True, True)),    # A new failure masks a still-failing check.
)


def _log(failures):
    return "".join(("FAIL " if failed else "PASS ") + name + "\n"
                   for name, failed in zip(CHECKS, failures))


def _result(text):
    return json.dumps({"content": [{"type": "tool_result", "content": text}]})


def _shorten(previous, current):
    # Apply the same default threshold and one-based ranges as the CLI.
    report = audit([_result(previous), _result(current)])
    omitted = {line for hit in report["matches"] for line in range(hit["first"], hit["last"] + 1)}
    return "".join(line for i, line in enumerate(current.splitlines(keepends=True), 1)
                   if i not in omitted)


def _response(index, inputs):
    # Fixed mock usage to exercise accounting, independent of character counts.
    return json.dumps({"type": "assistant", "message": {"id": str(index), "usage": {
        "input_tokens": inputs, "output_tokens": 10,
        "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
    }}})


def _run(previous, latest, shortened):
    previous_log, current = _log(previous), _log(latest)
    visible = _shorten(previous_log, current) if shortened else current
    events = [_result(previous_log), _response(1, 100), _result(visible),
              _response(2, 60 if visible != current else 100)]
    retries = 0
    if not visible:
        retries = 1
        visible = current
        events.extend([_result(visible), _response(3, 100)])
    failures = {line[5:] for line in visible.splitlines() if line.startswith("FAIL ")}
    tests = {name: (name in failures) == expected for name, expected in zip(CHECKS, latest)}
    return audit(events), retries, tests


def tasks():
    for previous, latest in TASKS:
        yield _run(previous, latest, False), _run(previous, latest, True)

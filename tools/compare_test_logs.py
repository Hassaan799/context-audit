"""Measure failure identification on the actual Context Audit regression suite."""

import argparse
import itertools
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from context_audit_local.audit import audit

ROOT = Path(__file__).resolve().parents[1]
BEFORE = "67a4756ce5dba4cdcf7da578caf0dab053763d28"
AFTER = "2eb1850ca1650bc0d8fc9d48b559cc4613526f7f"
STATES = ("before", "partial", "fixed")
POLICIES = ("full", "omit_repeats", "omit_passes")
MODULES = ("__init__", "audit", "benchmark", "demo", "feedback", "html", "usage")
CODE = ["context_audit.py", "context_audit_benchmark.py", "tools/validate_sessions.py"]
CODE += [f"context_audit_local/{name}.py" for name in MODULES]
FIXTURES = ["example.jsonl", "test_context_audit.py", "test_benchmark.py",
            "test_reports.py", "test_usage.py", "test_validation.py"]

# Keep the oracle separate from the log reader. Never export tracebacks or raw logs.
RUNNER = """
import io, json, sys, unittest
sys.path.insert(0, '.')
suite = unittest.defaultTestLoader.discover('.')
out = io.StringIO()
result = unittest.TextTestRunner(stream=out, verbosity=2, descriptions=False).run(suite)
print(json.dumps({
    'count': result.testsRun,
    'failed': [test.id() for test, _ in result.failures + result.errors],
    'lines': out.getvalue().splitlines()[:result.testsRun],
}))
"""


def snapshot(state):
    """Run only the pinned project code and tests, in a fresh temporary directory."""
    with tempfile.TemporaryDirectory() as work:
        for name in CODE + FIXTURES:
            fixed = state == "fixed" or name in FIXTURES or (
                state == "partial" and name == "context_audit_local/usage.py")
            revision = AFTER if fixed else BEFORE
            data = subprocess.check_output(
                ["git", "--no-replace-objects", "show", f"{revision}:{name}"],
                cwd=ROOT, stderr=subprocess.DEVNULL)
            target = Path(work, name)
            target.parent.mkdir(exist_ok=True)
            target.write_bytes(data)
        env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update(HOME=work, TMPDIR=work, NO_COLOR="1", PYTHON_COLORS="0", PYTHONNOUSERSITE="1")
        proc = subprocess.run([sys.executable, "-I", "-B", "-c", RUNNER], cwd=work, env=env,
                              capture_output=True, timeout=120, check=True)
        result = json.loads(proc.stdout)
    outcomes = result["lines"]
    if result["count"] != 48 or len(outcomes) != 48:
        raise ValueError("Unexpected suite size")
    # Normalize Python's version-specific verbose test labels to method names.
    names = [line.split(" ", 1)[0] for line in outcomes]
    failures = {name.rsplit(".", 1)[-1] for name in result["failed"]}
    if (len(set(names)) != 48 or any(not name.startswith("test_") for name in names)
            or any(not line.endswith((" ... ok", " ... FAIL", " ... ERROR")) for line in outcomes)
            or {line.split()[0] for line in outcomes if not line.endswith(" ... ok")} != failures):
        raise ValueError("Test log does not match the runner's failure list")
    return outcomes, failures


def repeated_lines(previous, current):
    def record(lines):
        return json.dumps({"content": [{"type": "tool_result", "content": "".join(lines)}]})

    matches = audit([record(previous), record(current)])["matches"]
    return {i for hit in matches for i in range(hit["first"] - 1, hit["last"])}


def visible_lines(previous, current, policy):
    if policy not in POLICIES:
        raise ValueError("Unknown log policy")
    omitted = repeated_lines(previous, current) if policy != "full" else set()
    return [line for i, line in enumerate(current) if i not in omitted
            or (policy == "omit_passes" and not line.endswith(" ... ok\n"))]


def evaluate(previous, current, expected, policy):
    """Classify a rerun by its visible result lines, rereading an empty log once."""
    visible = visible_lines(previous, current, policy)
    retries = int(not visible)
    if retries:
        visible = current
    found = {line.split()[0] for line in visible if line.endswith((" ... ERROR\n", " ... FAIL\n"))}
    return {
        "correct": int(found == expected),
        "missed": len(expected - found),
        "false_alarms": len(found - expected),
        "rereads": retries,
        "characters": sum(map(len, previous)) + sum(map(len, visible)),
    }


def run_suite():
    snapshots = {name: snapshot(name) for name in STATES}
    if snapshots["fixed"][1]:
        raise ValueError("Fixed reference suite failed")
    names = [{line.split()[0] for line in lines} for lines, _ in snapshots.values()]
    if not names[0] == names[1] == names[2]:
        raise ValueError("Test sets differ")
    return snapshots


def experiment(snapshots):
    trials = []
    for first, last in itertools.product(STATES, repeat=2):
        previous = [line + "\n" for line in snapshots[first][0]]
        current = [line + "\n" for line in snapshots[last][0]]
        expected = snapshots[last][1]
        scores = {p: evaluate(previous, current, expected, p) for p in POLICIES}
        trials.append({"previous": first, "current": last, "failures": len(expected), "scores": scores})
    totals = {p: {k: sum(trial["scores"][p][k] for trial in trials)
                  for k in trials[0]["scores"][p]} for p in POLICIES}
    return {
        "source": "unittest_replay", "python": sys.version.split()[0], "tokens": None,
        "suite": {name: {"passed": len(lines) - len(failed), "total": len(lines)}
                  for name, (lines, failed) in snapshots.items()},
        "totals": totals, "trials": trials,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="print counts only")
    output.add_argument("--html", type=Path, help="write a new offline comparison")
    output.add_argument("--trial-dir", type=Path, help="create a new folder of offline developer trials")
    args = parser.parse_args()
    try:
        snapshots = run_suite()
        if args.trial_dir:
            from tools.developer_trial import write_trials
            write_trials(args.trial_dir, snapshots, visible_lines)
            return
        report = experiment(snapshots)
        if args.html:
            from tools.replay_report import render
            page = render(report)
            with args.html.open("x", encoding="utf-8") as file:
                file.write(page)
            return
    except FileExistsError:
        parser.error("Choose a new output file or directory")
    except (OSError, ValueError, subprocess.SubprocessError):
        parser.error("Replay failed. Check the pinned Git history and test environment.")
    if args.json:
        print(json.dumps(report, indent=2))
        return
    print("Automated unittest replay · No model calls or token measurements")
    for policy, row in report["totals"].items():
        print(f"{policy:<14} {row['correct']}/{len(report['trials'])} exact, {row['missed']} missed, "
              f"{row['false_alarms']} false alarms, {row['rereads']} rereads, {row['characters']:,} characters")


if __name__ == "__main__":
    main()

"""Compare paired full and shortened logs from local, independently recorded runs."""

import argparse
import json
from pathlib import Path

from . import __version__
from .audit import audit


VARIANTS = ("full", "shortened")


def run_metrics(report, retries, tests):
    """Export counts only. Keep the individual test identities local to comparison."""
    return {
        "retries": retries,
        "tests_passed": sum(tests.values()),
        "tests_total": len(tests),
        "tool_characters": report["characters"],
        "usage": report["usage"],
    }


def compare(full, shortened):
    baseline, candidate = run_metrics(*full), run_metrics(*shortened)
    before, after = full[2], shortened[2]
    if before.keys() != after.keys():
        raise ValueError("Both runs must cover the same tests")
    token_delta = None
    if baseline["usage"]["status"] == candidate["usage"]["status"] == "complete":
        token_delta = candidate["usage"]["total_tokens"] - baseline["usage"]["total_tokens"]
    return {
        "full": baseline,
        "shortened": candidate,
        "regressions": sum(before[key] and not after[key] for key in before),
        "recoveries": sum(after[key] and not before[key] for key in before),
        "retry_delta": candidate["retries"] - baseline["retries"],
        "tool_character_delta": candidate["tool_characters"] - baseline["tool_characters"],
        "token_delta": token_delta,
    }


def summarize(pairs, source):
    totals = {}
    for variant in VARIANTS:
        runs = [pair[variant] for pair in pairs]
        totals[variant] = {key: sum(run[key] for run in runs)
                           for key in ("tests_passed", "tests_total", "retries", "tool_characters")}
        complete = all(run["usage"]["status"] == "complete" for run in runs)
        totals[variant]["total_tokens"] = (
            sum(run["usage"]["total_tokens"] for run in runs) if complete else None
        )
    for key in ("regressions", "recoveries", "retry_delta", "tool_character_delta"):
        totals[key] = sum(pair[key] for pair in pairs)
    comparable = [pair["token_delta"] for pair in pairs if pair["token_delta"] is not None]
    totals["pairs_with_complete_usage"] = len(comparable)
    totals["token_delta"] = sum(comparable) if len(comparable) == len(pairs) else None
    totals["pairs_with_regressions"] = sum(pair["regressions"] > 0 for pair in pairs)
    totals["pairs_with_extra_retries"] = sum(pair["retry_delta"] > 0 for pair in pairs)
    return {
        "version": 1,
        "source": source,
        "token_source": "simulated" if source == "synthetic" else "reported",
        "summary": totals,
        "pairs": pairs,
    }


def _unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("Duplicate key in benchmark manifest")
        result[key] = value
    return result


def _read_run(spec, root, seen):
    if not isinstance(spec, dict) or set(spec) != {"transcript", "retries", "tests"}:
        raise ValueError("Expected transcript, retries and tests")
    name, retries, tests = spec["transcript"], spec["retries"], spec["tests"]
    if type(retries) is not int or retries < 0:
        raise ValueError("Retries must be a non-negative integer")
    if not isinstance(tests, dict) or not tests or not all(
        key.strip() and type(value) is bool for key, value in tests.items()
    ):
        raise ValueError("Expected nonempty test names with true or false outcomes")
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError("Expected a relative transcript path")
    try:
        path = (root / name).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() != ".jsonl":
            raise ValueError("Expected a local JSONL file inside the manifest directory")
        stat = path.stat()
        identity = (stat.st_dev, stat.st_ino)
        if identity in seen:
            raise ValueError("Each run needs a distinct transcript")
        seen.add(identity)
        with path.open(encoding="utf-8") as stream:
            report = audit(stream)
    except (OSError, RuntimeError, UnicodeError, TypeError):
        raise ValueError("Cannot read local transcript") from None
    if not report["results"]:
        raise ValueError("Transcript has no text tool results")
    return report, retries, tests


def benchmark(manifest):
    """Read only explicitly paired local files. Never execute commands in the manifest."""
    try:
        path = Path(manifest).resolve(strict=True)
        if not path.is_file():
            raise ValueError("Expected a benchmark manifest file")
        data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
    except (OSError, UnicodeError, RuntimeError, json.JSONDecodeError):
        raise ValueError("Cannot read benchmark manifest as UTF-8 JSON") from None
    if (not isinstance(data, dict) or set(data) != {"version", "pairs"}
            or type(data["version"]) is not int or data["version"] != 1
            or not isinstance(data["pairs"], list) or not data["pairs"]):
        raise ValueError("Expected a version 1 manifest with at least one pair")
    seen = set()
    pairs = []
    for index, pair in enumerate(data["pairs"], 1):
        if not isinstance(pair, dict) or set(pair) != set(VARIANTS):
            raise ValueError(f"Pair {index} requires full and shortened runs")
        runs = []
        for variant in VARIANTS:
            try:
                runs.append(_read_run(pair[variant], path.parent, seen))
            except ValueError as err:
                raise ValueError(f"Pair {index} ({variant}) — {err}") from None
        try:
            pairs.append(compare(*runs))
        except ValueError as err:
            raise ValueError(f"Pair {index} — {err}") from None
    return summarize(pairs, "local")


def _row(run):
    usage = run.get("usage")
    tokens = usage["total_tokens"] if usage else run["total_tokens"]
    amount = "unknown" if tokens is None else str(tokens)
    if usage and usage["status"] == "partial":
        amount += " partial"
    return (f"{run['tests_passed']}/{run['tests_total']} passed, retries {run['retries']}, "
            f"{run['tool_characters']} tool characters, {amount} tokens")


def display(report):
    if report["source"] == "synthetic":
        print("Synthetic benchmark v1 | Simulated token counts only")
    else:
        print("Local benchmark | Reported usage and supplied test outcomes")
    print("Changes are shortened minus full. Unknown totals indicate incomplete usage.")
    for index, pair in enumerate(report["pairs"], 1):
        print(f"\nPair {index}")
        for variant in VARIANTS:
            print(f"  {variant:<10} {_row(pair[variant])}")
        delta = pair["token_delta"]
        change = "unknown" if delta is None else f"{delta:+d}"
        print(f"  Regressions {pair['regressions']}, recoveries {pair['recoveries']}, "
              f"retry change {pair['retry_delta']:+d}, token change {change}")
    totals = report["summary"]
    print(f"\nOverall | Regressions {totals['regressions']} | Affected pairs {totals['pairs_with_regressions']}"
          f" | Pairs with extra retries {totals['pairs_with_extra_retries']}")
    for variant in VARIANTS:
        print(f"  {variant:<10} {_row(totals[variant])}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--manifest", type=Path, help="local benchmark manifest (version 1)")
    source.add_argument("--demo", action="store_true", help="run deterministic synthetic tasks")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--html", type=Path, metavar="FILE", help="create a new offline comparison dashboard")
    output.add_argument("--json", action="store_true", help="emit aggregate and per-pair metrics")
    parser.add_argument("--fail-on-regression", action="store_true",
                        help="exit 1 if any previously passing test fails")
    args = parser.parse_args()
    if args.demo:
        from .demo import tasks
        report = summarize([compare(*task) for task in tasks()], "synthetic")
    else:
        try:
            report = benchmark(args.manifest)
        except ValueError as err:
            parser.error(str(err))
    if args.html:
        from .html import render_benchmark
        page = render_benchmark(report)
        try:
            with args.html.open("x", encoding="utf-8") as destination:
                destination.write(page)
        except FileExistsError:
            parser.error("Dashboard destination already exists. Choose a new file.")
        except OSError:
            parser.error("Cannot write benchmark dashboard")
    elif args.json:
        print(json.dumps(report, indent=2))
    else:
        display(report)
    if args.fail_on_regression and report["summary"]["regressions"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

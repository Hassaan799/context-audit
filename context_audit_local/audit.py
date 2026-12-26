"""Find repeated tool output in a local Claude Code JSONL transcript."""
import argparse
import json
from pathlib import Path

from . import __version__
from .usage import FIELDS, LABELS, Usage, error_notice, estimate_cost, parse_rates


def results(stream, usage=None):
    reads = {}
    seen = set()
    for line, raw in enumerate(stream, 1):
        if not raw.strip():
            continue
        try:
            event = json.loads(raw)
        except ValueError:
            raise ValueError(f"Invalid JSON at line {line}") from None
        if not isinstance(event, dict):
            raise ValueError(f"Expected an object at line {line}")
        if usage is not None:
            usage.observe(event)
        msg = event.get("message", event)
        blocks = msg.get("content") if isinstance(msg, dict) else None
        if not isinstance(blocks, list):
            continue
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use" and b.get("name") == "Read":
                args = b.get("input")
                if isinstance(args, dict) and args.get("file_path") and b.get("id"):
                    reads[b["id"]] = tuple(args.get(k) for k in ("file_path", "offset", "limit", "pages"))
            if b.get("type") != "tool_result":
                continue
            uid = b.get("tool_use_id")
            if uid and uid in seen:
                continue
            if uid:
                seen.add(uid)
            body = b.get("content")
            if isinstance(body, list):
                body = "\n".join(x["text"] for x in body if isinstance(x, dict)
                                 and x.get("type") == "text" and isinstance(x.get("text"), str))
            if isinstance(body, str) and body:
                yield line, reads.get(uid), body


def audit(stream, minimum=80, rates=None):
    prices = parse_rates(rates) if rates is not None else None
    usage = Usage()
    previous = {}
    hits = []
    total = count = repeated = 0
    for line, read, body in results(stream, usage):
        count += 1
        total += len(body)
        lines = body.splitlines(keepends=True)
        i = 0
        while i < len(lines):
            prior = previous.get(lines[i])
            if not prior:
                i += 1
                continue
            old_line, old_read, old, j = prior
            size = 1
            while (i + size < len(lines) and j + size < len(old)
                   and lines[i + size] == old[j + size]):
                size += 1
            chars = sum(map(len, lines[i:i+size]))
            if chars >= minimum:
                kind = "unchanged read" if read and read == old_read and lines == old else "repeated output"
                hits.append(dict(kind=kind, source=old_line, result=line,
                                 first=i+1, last=i+size, characters=chars))
                repeated += chars
            i += size
        for j, text in enumerate(lines):
            previous[text] = (line, read, lines, j)
    report = dict(results=count, characters=total, repeated_characters=repeated,
                  estimated_repeated_tokens=round(repeated / 4), matches=hits,
                  usage=usage.summary())
    if prices is not None:
        report["cost"] = estimate_cost(report["usage"], prices)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("transcript", type=Path)
    parser.add_argument("--min-chars", type=int, default=80, help="minimum exact block length (default 80)")
    parser.add_argument("--rates", nargs=4, metavar=("INPUT", "OUTPUT", "CACHE_READ", "CACHE_WRITE"),
                        help="estimate API cost using four USD rates per million tokens")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--html", type=Path, metavar="FILE", help="create a new offline HTML dashboard")
    output.add_argument("--json", action="store_true", help="print machine-readable report")
    args = parser.parse_args()
    if args.min_chars < 1:
        parser.error("--min-chars must be positive")
    try:
        with args.transcript.open(encoding="utf-8") as stream:
            report = audit(stream, args.min_chars, args.rates)
        if args.html:
            from .html import render
            page = render(report)
            with args.html.open("x", encoding="utf-8") as destination:
                destination.write(page)
            return
    except FileExistsError:
        parser.error("Dashboard destination already exists. Choose a new file.")
    except OSError as err:
        parser.error(err.strerror or "Cannot read transcript or write report")
    except UnicodeError:
        parser.error("Expected UTF-8 text")
    except (ValueError, TypeError) as err:
        parser.error(str(err))
    if args.json:
        print(json.dumps(report, indent=2))
        return
    usage = report["usage"]
    tokens = usage["total_tokens"]
    print(f"Reported tokens ({usage['status']}): {tokens if tokens is not None else 'unknown'}")
    if notice := error_notice(usage):
        print(notice)
    if usage["messages_with_usage"]:
        print(" | ".join(f"{label}: {usage[key] if usage[key] is not None else 'unknown'}"
                         for label, key in zip(LABELS, FIELDS)))
    if "cost" in report:
        total = report["cost"]["total_usd"]
        amount = "unavailable" if total is None else f"${total}"
        print(f"Estimated API cost (USD, {usage['status']}): {amount}. Subscription limits are separate.")
    print(f"{report['results']} tool results | {report['repeated_characters']} repeated characters "
          f"(~{report['estimated_repeated_tokens']} tokens by character count)")
    for hit in report["matches"]:
        print("{kind}: record {result}, lines {first}-{last} match record {source}".format(**hit))


if __name__ == "__main__":
    main()

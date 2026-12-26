"""Cross-check explicit local JSONL files. Emit only aggregate validation counts."""

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from context_audit_local.audit import audit, results
from context_audit_local.html import render
from context_audit_local.usage import FIELDS, is_error_placeholder


def check_usage(stream, usage):
    """Compare final complete assistant snapshots against the cumulative accounting."""
    final = {}
    for raw in stream:
        if not raw.strip():
            continue
        event = json.loads(raw)
        if event.get("type") in ("message_start", "message_delta", "stream_event"):
            return "usage_unchecked"
        msg = event.get("message", event)
        if not isinstance(msg, dict):
            continue
        if event.get("type") not in ("assistant", "message", None):
            continue
        if event.get("type") != "assistant" and msg.get("role") != "assistant":
            continue
        if is_error_placeholder(event, msg, msg.get("usage", event.get("usage"))):
            continue
        uid = msg.get("id")
        if not isinstance(uid, str) or not uid:
            return "usage_unchecked"
        final[uid] = msg.get("usage")
    if not final and usage.get("synthetic_error_records") and not usage["messages"]:
        return "error_only"
    if not final or any(not isinstance(row, dict) or any(
        type(row.get(field)) is not int or row[field] < 0 for field in FIELDS
    ) for row in final.values()):
        return "usage_unchecked"
    expected = {key: sum(row[key] for row in final.values()) for key in FIELDS}
    if (usage["messages"] != len(final) or usage["status"] != "complete"
            or any(usage[key] != value for key, value in expected.items())
            or usage["total_tokens"] != sum(expected.values())):
        return "usage_disagreements"
    return "usage_verified"


def check_ranges(stream, report):
    """Verify each emitted slice exists verbatim in its earlier source."""
    bodies = defaultdict(list)
    size = 0
    count = 0
    for line, _, body in results(stream):
        bodies[line].append(body.splitlines(keepends=True))
        size += len(body)
        count += 1
    if size != report["characters"] or count != report["results"]:
        return False
    repeated = 0
    for hit in report["matches"]:
        source, later = hit["source"], hit["result"]
        start, end = hit["first"] - 1, hit["last"]
        if not (source <= later and 0 <= start < end):
            return False
        found = False
        for position, lines in enumerate(bodies[later]):
            block = lines[start:end]
            if end > len(lines) or sum(map(len, block)) != hit["characters"]:
                continue
            earlier = bodies[source] if source < later else bodies[source][:position]
            if any(old[i:i+len(block)] == block for old in earlier
                   for i, text in enumerate(old) if text == block[0]):
                found = True
                break
        if not found:
            return False
        repeated += hit["characters"]
    return repeated == report["repeated_characters"] and repeated <= size


def validate(paths):
    counts = Counter(files=len(paths), checked=0, invalid=0, changed=0, duplicate=0,
                     unsupported=0, error_only=0, usage_verified=0, usage_unchecked=0, usage_disagreements=0,
                     tool_results=0, ranges=0, range_disagreements=0, dashboards=0)
    seen = set()
    for path in paths:
        try:
            if path.suffix.lower() != ".jsonl" or path.is_symlink() or not path.is_file():
                counts["invalid"] += 1
                continue
            before = path.stat()
            identity = (before.st_dev, before.st_ino)
            if identity in seen:
                counts["duplicate"] += 1
                continue
            seen.add(identity)
            with path.open(encoding="utf-8") as stream:
                report = audit(stream)
                stream.seek(0)
                status = check_usage(stream, report["usage"])
                stream.seek(0)
                consistent = check_ranges(stream, report)
            after = path.stat()
            if (identity != (after.st_dev, after.st_ino) or before.st_size != after.st_size
                    or before.st_mtime_ns != after.st_mtime_ns):
                counts["changed"] += 1
                continue
            if not report["results"] and not report["usage"]["messages"] and status != "error_only":
                counts["unsupported"] += 1
                continue
            page = render(report)
            counts["dashboards"] += int("default-src 'none'" in page and "</html>" in page)
            counts["checked"] += 1
            counts[status] += 1
            counts["tool_results"] += report["results"]
            counts["ranges"] += len(report["matches"])
            counts["range_disagreements"] += int(not consistent)
        except (OSError, ValueError, TypeError, RecursionError):
            counts["invalid"] += 1
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="authorized, completed session files")
    counts = validate(parser.parse_args().files)
    print(json.dumps(counts, indent=2))
    if (counts["checked"] != counts["files"] or counts["dashboards"] != counts["checked"]
            or counts["range_disagreements"] or counts["usage_disagreements"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

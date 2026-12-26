"""Find repeated tool output in a local Claude Code JSONL transcript."""
import argparse
import json
from pathlib import Path


def results(stream):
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


def audit(stream, minimum=80):
    previous = {}
    hits = []
    total = count = repeated = 0
    for line, read, body in results(stream):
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
    return dict(results=count, characters=total, repeated_characters=repeated,
                estimated_repeated_tokens=round(repeated / 4), matches=hits)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    parser.add_argument("--min-chars", type=int, default=80, help="minimum exact block length (default 80)")
    parser.add_argument("--json", action="store_true", help="print machine-readable report")
    args = parser.parse_args()
    if args.min_chars < 1:
        parser.error("--min-chars must be positive")
    try:
        with args.transcript.open(encoding="utf-8") as stream:
            report = audit(stream, args.min_chars)
    except (ValueError, OSError, TypeError) as err:
        parser.error(str(err))
    if args.json:
        print(json.dumps(report, indent=2))
        return
    print(f"{report['results']} tool results | {report['repeated_characters']} repeated characters "
          f"(~{report['estimated_repeated_tokens']} tokens)")
    for hit in report["matches"]:
        print("{kind}: record {result}, lines {first}-{last} match record {source}".format(**hit))


if __name__ == "__main__":
    main()

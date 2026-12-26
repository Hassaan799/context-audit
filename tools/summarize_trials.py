"""Summarize manually returned, fixed-choice triage responses offline."""

import argparse
import json
from pathlib import Path

from tools.developer_trial import CASES, POLICIES, VERSIONS, treatment


def parse(text):
    """Reject extra text, unknown responses and reordered or missing tasks."""
    lines = text.strip().splitlines()
    if len(lines) != len(CASES) + 1:
        raise ValueError
    version = next((v for v in VERSIONS if lines[0] == f"Context Audit triage v1 · {v}"), None)
    if version is None:
        raise ValueError
    for index, line in enumerate(lines[1:]):
        task, outcome, view = line.split(" · ")
        if (task != f"Task {index+1}" or outcome not in ("correct", "incorrect", "skipped")
                or view not in ("initial", "revealed")):
            raise ValueError
        yield treatment(version, index), outcome, view


def summarize(paths):
    counts = {key: dict(correct=0, incorrect=0, skipped=0, revealed=0, correct_without_reveal=0)
              for key in POLICIES}
    seen = set()
    for number, path in enumerate(paths, 1):
        try:
            if path.is_symlink() or path.suffix.lower() != ".txt" or not path.is_file():
                raise ValueError
            stat = path.stat()
            identity = (stat.st_dev, stat.st_ino)
            if identity in seen or stat.st_size > 1024:
                raise ValueError
            seen.add(identity)
            rows = list(parse(path.read_text(encoding="utf-8")))
        except (ValueError, OSError):
            raise ValueError(f"Invalid or repeated response file {number}. Use the exact draft format.") from None
        for key, outcome, view in rows:
            counts[key][outcome] += 1
            counts[key]["revealed"] += int(view == "revealed")
            counts[key]["correct_without_reveal"] += int(outcome == "correct" and view == "initial")
    return {"response_files": len(seen), "by_treatment": counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("responses", type=Path, nargs="+")
    try:
        print(json.dumps(summarize(parser.parse_args().responses), indent=2))
    except ValueError as err:
        parser.error(str(err))


if __name__ == "__main__":
    main()

# Context Audit

Which tool outputs repeat across a Claude Code session? This read-only Python CLI highlights exact repeated lines so you can decide where to shorten a test log or narrow a file read. No model calls, telemetry or third-party packages.

## Try it

Run from the repository root with Python 3.9 or newer.

```sh
python3 context_audit.py example.jsonl
python3 context_audit.py example.jsonl --json --min-chars 40
python3 -m unittest -v
```

The synthetic example reads a settings file twice, then changes the timeout.

```text
3 tool results | 191 repeated characters (~48 tokens)
unchanged read: record 4, lines 1-2 match record 2
repeated output: record 5, lines 1-1 match record 4
```

Record numbers are physical JSONL line numbers. Line ranges are one-based within the later tool output. The changed timeout on line 2 of record 5 stays outside the match.

## Audit a session

```sh
python3 context_audit.py /path/to/session.jsonl --min-chars 120
```

Use a local transcript you are authorized to inspect. Keep real transcripts out of Git. Reports contain counts and locations, without source snippets or file names. Input remains on your machine and is never edited.

## How to interpret results

- Reads text in tool_result blocks inside message.content or top-level content arrays. Ignores other messages, non-text parts and repeated tool-use IDs on replayed results.
- Matches contiguous exact lines against the most recent prior occurrence of the first line. Default minimum is 80 characters per block. Common blank lines and repeated headers can cause missed matches. Memory use grows with session size.
- Marks a complete matching Read result with the same path and range as an unchanged read. This describes the observed output only.
- Divides matched characters by four for a rough token estimate. This is not a tokenizer, cost estimate or claim of savings. Caching, compaction and necessary rereads can change the practical benefit.

## Contributing

Run the tests and include a minimal synthetic example with any bug report. Please do not attach private session logs. Useful next steps include more transcript formats and reproducible comparisons of test outcomes with shorter logs.

Independent project. MIT licensed.

# Context Audit

Inspect reported token usage, estimate API costs and find repeated tool output in a local Claude Code JSONL transcript. Context Audit uses the Python standard library and runs offline. It makes no model calls and collects no telemetry.

## Try it

For a no-install walkthrough, download [the synthetic demo](docs/demo.html) using GitHub’s **Download raw file** button and open the saved HTML in a browser. Switch between Session and Benchmark without starting a server. [Try the developer tasks](FEEDBACK.md) and review any feedback before sharing it.

Run from the repository root with Python 3.9 or newer.

```sh
python3 context_audit.py example.jsonl
python3 context_audit.py example.jsonl --json --min-chars 40
python3 context_audit.py example.jsonl --rates 3 15 0.30 3.75 --html report.html
```

Open `report.html` directly in a browser. Select any column heading to sort, select it again to reverse the order, or filter by match type. The table starts with the largest ranges. Enter a JSONL record number to find matches where it appears on either side. Use Min. chars to narrow the results further. Reset filters restores the original set. The subtotal covers all matching pages, and printing includes all matching rows. Session totals stay fixed. The report is self-contained and requires no server. Choose a new filename each time. Existing files are never overwritten.

The synthetic example reads a settings file twice, then changes a timeout. It reports 9,216 tokens across two assistant messages. The two repeated ranges contain 191 characters, or about 48 tokens by a separate character-based estimate. When the estimated cost is positive, switch between **Tokens** and **Cost** to compare each category’s share of usage and spending. The table keeps the exact amounts visible.

```text
Reported tokens (complete): 9216
Uncached input: 2048 | Output: 1024 | Cache reads: 4096 | Cache writes: 2048
3 tool results | 191 repeated characters (~48 tokens by character count)
unchanged read: record 4, lines 1-2 match record 2
repeated output: record 5, lines 1-1 match record 4
```

## Install from a checkout

This project uses the distribution name **context-audit-local**. The [PyPI project named `context-audit`](https://pypi.org/project/context-audit/) belongs to a different developer. From this repository, create an isolated environment and install the local source.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install .
context-audit-local --version
context-audit-local-benchmark --demo
```

Installation may fetch build tools. Both commands work offline after installation. On Windows, activate the environment with `.venv\Scripts\Activate.ps1` in PowerShell.

## Audit a session

```sh
context-audit-local /path/to/session.jsonl --min-chars 120
context-audit-local /path/to/session.jsonl --html session.html
```

Use only local transcripts you are authorized to inspect. Keep private transcripts out of Git. The CLI reads the input once without editing it. Reports include counts, record numbers, match types, ranges and any supplied rates. They omit transcript content, file paths, model names and message IDs. Treat usage patterns and prices as potentially sensitive.

### Reported usage

The JSON `usage` object sums four disjoint fields. A reported zero counts as data. Missing, negative, fractional, boolean and nonnumeric counts are ignored. A field with no valid observations is `null`.

| Field | What it counts |
| --- | --- |
| `input_tokens` | Uncached input |
| `output_tokens` | Generated output |
| `cache_read_input_tokens` | Input served from cache |
| `cache_creation_input_tokens` | Input written to cache |

When the cache write total is absent, the tool uses the sum of both reported five-minute and one-hour creation counts. See [Anthropic's token breakdown](https://platform.claude.com/docs/en/build-with-claude/prompt-caching).

Assistant snapshots use `message.usage` or top-level `usage`. For each message ID the largest valid count per field wins, so replayed snapshots and [cumulative streaming updates](https://platform.claude.com/docs/en/build-with-claude/streaming) count once. Request IDs serve as a fallback. Separate unidentified snapshots count individually. Raw and wrapped stream events associate deltas with the active message per parent tool call. Interleaved streams without identifiers can be ambiguous.

- **Complete** means all four fields were observed for every identified assistant message.
- **Partial** means the total and any costs cover only the available counts.
- **Unavailable** means there are no usable counts. The total and any requested cost are `null`.

Claude Code can log an API error as a synthetic assistant message. When both the API error flag and the synthetic model marker are present with no positive token counts, the report excludes that record from usage and shows a notice. JSON includes `usage.synthetic_error_records` when any were excluded. An error-only transcript has unavailable usage and cost. Ordinary reported zeros still count.

These totals describe the records present. They can differ from billing if the transcript is truncated, contains placeholder values or omits calls. The tool includes assistant records from subagents in the file and skips aggregate SDK result records to avoid double counting. See [Claude usage tracking](https://code.claude.com/docs/en/agent-sdk/cost-tracking).

### Optional API cost

Supply all four `--rates` in **USD per million tokens**, in the table order above. Use non-negative fixed-point numbers with up to 12 digits on either side of the decimal point. No prices are built in or fetched.

```sh
context-audit-local example.jsonl --rates 3 15 0.30 3.75 --json
```

These illustrative rates produce $0.0304128 for the synthetic example. Each category costs its reported count times its rate divided by one million. JSON returns exact decimal strings in `cost.rates_usd_per_million`, `cost.breakdown_usd` and `cost.total_usd`. Without rates the `cost` object is omitted. One rate per category applies across all models and cache durations in the file. The estimate excludes other fees and says nothing about subscription limits or remaining quota.

### Repeated output

Record numbers refer to physical JSONL lines. Ranges are one-based within the later tool output. The changed timeout on line 2 of record 5 stays outside the match.

- Reads text in `tool_result` blocks inside `message.content` or top-level `content` arrays. Ignores non-text parts and repeated tool-use IDs on replayed results.
- Matches contiguous exact lines against the most recent prior occurrence of the first line. The default minimum is 80 characters per block. Common blank lines and repeated headers can cause missed matches. Memory use grows with session size.
- Marks a complete matching Read result with the same path and range as an unchanged read. This describes the observed output only.
- Divides matched characters by four for a rough token estimate. This figure never enters usage or cost calculations. Repeated characters alone cannot establish savings. Caching, compaction and necessary rereads can change the practical benefit.

## Benchmark full and shortened logs

Run three deterministic failure-triage tasks and open the resulting offline report.

```sh
python3 context_audit_benchmark.py --demo --html benchmark.html
```

The demo uses simulated token counts. For authorized local sessions, use `context-audit-local-benchmark --manifest trial.benchmark.json` after installation. The comparison tracks test outcomes, regressions, retries, tool characters and reported tokens for each pair. The [benchmark guide](BENCHMARK.md) covers reproducible trials, manifest format, privacy and CI exit codes.

## Validate sessions and give feedback

From a checkout, run `python3 -m tools.validate_sessions example.jsonl` to try the read-only cross-check. Supply explicit authorized files to validate local sessions. The checker prints aggregate counts and never searches your session directories.

Select **Feedback** in either dashboard to draft a response from fixed choices. Review it before copying it manually. Nothing is submitted automatically. See [the developer trial guide](FEEDBACK.md) for tasks, privacy limits and expected results.

To see when shortening test output can hide a failure, try the [controlled triage pilot](TRIALS.md). It uses pinned Git revisions and includes three offline exercises for volunteers. The replay tools require a checkout with the relevant Git history.

## Contributing

Run `python3 -m unittest -v` and include a minimal synthetic example with any bug report. Please do not attach private session logs.

Independent project. MIT licensed.

# Changelog

## Unreleased

- Open both synthetic dashboards in one offline HTML file. Compare token and cost shares, and see both warnings when a pair has a regression and extra retries.
- Exclude synthetic API error placeholders from usage and pricing. Show unavailable totals for error-only sessions.
- Filter by minimum range length and browse 25 matches at a time. Printing includes all matching ranges.
- Prepare an optional feedback draft locally using fixed choices. The draft excludes session metrics and content.
- Cross-check explicitly selected Claude Code logs with the local validation script in the checkout.
- Replay a regression suite under three log treatments, inspect missed failures and rereads, and generate offline volunteer exercises from a Git checkout.

## 0.1.0 · Initial release candidate

- Inspect repeated tool output in Claude Code JSONL files without sending data off the machine.
- See reported input, output, cache read and cache write counts with streaming updates deduplicated. Estimate API costs using four explicit rates.
- Explore repeated ranges by type and record number in a self-contained HTML dashboard.
- Compare full and shortened logs for test regressions, retries and token changes. Try three synthetic tasks with simulated usage.
- Install the `context-audit-local` and `context-audit-local-benchmark` commands. The source scripts still work without installation.

Validation uses synthetic sessions. Repeated characters do not establish savings, and estimated costs cannot predict subscription limits.

# Context Audit developer trial

Can you find repeated output and identify when shortening a log hides a failure? This short trial works offline with synthetic data. You can participate without access to any private transcript.

## Try both reports

Download [demo.html](docs/demo.html) using GitHub’s **Download raw file** button. Open the saved file in a browser with JavaScript enabled. Both dashboards work offline in one file. Use **Session** and **Benchmark** to switch views. Filters stay in place until you reset them or reload.

Alternatively, generate separate reports from the checkout using unused output names.

```sh
python3 context_audit.py example.jsonl --rates 3 15 0.30 3.75 --html trial-session.html
python3 context_audit_benchmark.py --demo --html trial-benchmark.html
```

Open the HTML files directly. The prices and benchmark usage are illustrative.

1. Find the total reported tokens and the separate estimate for repeated text. Which figure drives the cost estimate? Switch to **Cost** and find the category with the highest spend.
2. Find ranges involving record 4. Set Min. chars to 100. Which records share the remaining range? Reset the filters.
3. In the benchmark, find the pair where a test regressed. Then find the pair that needed another attempt. What would you keep in the log?
4. Try the same steps by keyboard or on a narrow screen. Note any control that was hard to find or use.

<details>
<summary>Check your answers after the trial</summary>

The session reports 9,216 tokens and estimates 48 repeated tokens. Pricing uses the reported categories. Cache reads lead by volume, but output costs the most at the example rates. The 102-character range connects records 2 and 4. In the benchmark, pair 3 loses a persistent failure and pair 2 needs a retry. The benchmark cannot establish real token savings.
</details>

## Prepare a response

Choose **Feedback** on either dashboard. Select a task and an outcome, and optionally an improvement area. The preview contains only these choices and the application version. Select the draft and use your device's Copy command if you want to share it. The report never sends feedback, reads the clipboard or stores choices in browser storage. Clear choices to discard the draft.

Review the text first. Share it through an agreed channel or use the developer feedback issue template when available. Public issues are visible to everyone. Keep transcripts, dashboards, screenshots, manifests, paths, identifiers, private metrics and credentials out of issues. Describe unexpected behavior with a minimal synthetic example. For a privacy incident, stop the trial and contact the maintainer privately without sending the affected files.

## Optional local checks on authorized data

Choose completed Claude Code sessions that you have permission to inspect. Use a private directory outside the checkout or the ignored `.context-audit/` directory. Run this from the checkout with explicit local filenames.

```sh
python3 -m tools.validate_sessions .context-audit/first.jsonl .context-audit/second.jsonl
```

The checker reads selected files in multiple passes, renders each dashboard in memory and prints only aggregate counts. No directory discovery or uploads occur. The filenames can remain in your own shell history. Keep validation output local.

- `usage_verified` counts sessions whose final complete assistant snapshots, grouped by message ID, agree with the auditor across all four categories. This checks internal consistency, not a provider invoice.
- `error_only` counts sessions with only synthetic API error placeholders for assistant usage. Token counts and cost are unavailable for these sessions.
- `usage_unchecked` covers missing IDs or counters, unsupported streaming records or no assistant snapshots. A zero exit code can include unchecked usage.
- `usage_disagreements` can indicate stale replays or changed counters. Inspect privately before drawing conclusions.
- `range_disagreements` means a reported slice, source match or character total could not be verified using the parser's extracted results. The check cannot detect all missed matches.
- `dashboards` counts reports rendered in memory with the offline policy. The checker does not open a browser.
- Exit 1 indicates an unreadable, invalid, duplicate, changing or unsupported file, a verification disagreement or a missing dashboard. Exit 2 indicates incorrect command syntax.

A validation pass is separate from measuring whether shorter logs affect real task outcomes. That requires independent paired runs as described in [the benchmark guide](BENCHMARK.md).

## Independent triage pilot

The separate [controlled pilot](TRIALS.md) uses anonymized results from the project’s own regression suite. Assign one offline HTML file to each volunteer before showing them the automated comparison. The guide covers consent, rotation, scoring and the limits of the experiment.

## Maintainer review

After changing a report, run `python3 -m tools.build_demo` in the checkout to refresh only `docs/demo.html`. The generator checks the bundled example against its expected digest. The test suite checks that the committed demo matches the generated page. Never substitute a personal report.

Group responses by version and task. Keep incomplete attempts visible. Prioritize privacy and correctness issues before convenience changes. Reproduce each issue with a synthetic test, then ask for a retest. Never infer adoption, savings or independent developer counts from drafts, downloads or synthetic runs.

# Comparing full and shortened logs

The benchmark checks whether shorter logs affect test outcomes, retries and token usage. You can run three built-in tasks or compare independent local sessions. Both modes use the same accounting and comparison code. No model calls, session discovery, uploads or commands from manifests are involved.

## Reproduce the synthetic benchmark

Run from the repository root with Python 3.9 or newer.

```sh
python3 context_audit_benchmark.py --demo
python3 context_audit_benchmark.py --demo --json
python3 context_audit_benchmark.py --demo --html benchmark.html
```

Open the new HTML file and expand a task pair to compare the two runs. Filter for regressions or extra retries. Expand all shows the visible pairs together. Printing expands the visible pairs temporarily. An existing file is never overwritten. After installing the package, use `context-audit-local-benchmark` in place of `python3 context_audit_benchmark.py`.

### What the demo measures

The task is to identify the failing checks in the latest of two test logs. Each log contains one parser check and one export check. The full run sees both logs. The shortened run drops exact repeated ranges from the latest log using the auditor's default 80-character minimum. This transformation happens only on generated text in memory.

A deterministic reader identifies failure lines in the visible latest log. If the entire log disappears, it requests the full log once. Two independent assertions compare the reader's answer against the known status of each check. A pass in the benchmark means the reader classified that check correctly, even when the underlying check failed.

| Pair | What changed | Full passes | Shortened passes | Extra retries | New failures |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Export starts failing. An unchanged pass disappears. | 2/2 | 2/2 | 0 | 0 |
| 2 | Both results repeat. The reader needs the full log again. | 2/2 | 2/2 | 1 | 0 |
| 3 | Export starts failing while the parser still fails. The parser failure disappears. | 2/2 | 1/2 | 0 | 1 |

**The demo measures deterministic behavior on synthetic tasks.** It uses simulated usage fields to exercise the token accounting code. Each full read has 100 input tokens, each shortened read has 60, and each response has 10 output tokens. Cache counts are zero. No token count is derived from character length. These fixtures provide no evidence of real token savings or model behavior.

The third pair shows why repeat detection alone is insufficient for deciding which lines to remove. A repeated failure can remain relevant even when a new one appears.

## Replay a real regression suite

The checkout-only [failure-triage pilot](TRIALS.md) compares full output, removal of every repeated range, and removal of repeated passes only. It also generates three offline versions for independent testers. Run `python3 -m tools.compare_test_logs` in a checkout with the pinned Git history. These measurements cover test result characters and failure identification. No token usage is inferred.

## Compare authorized local sessions

1. Choose a reproducible task and a fixed suite of tests. Record the starting revision, environment, task instructions, model configuration, shortening rule and retry policy in local notes.
2. Run the task in independent sessions from the same starting state. Change only the log presentation. Alternate which variant runs first across trials, and record unsuccessful trials too.
3. Save a distinct UTF-8 JSONL transcript for each run, including all attempts. Count retries as additional attempts after the first. Record each test's final boolean outcome using the same test identifiers in both runs. Exclude incomplete pairs until all checks have run.
4. Store the files in a private directory. Create a version 1 JSON manifest alongside them. Each pair represents one trial. Pair numbers follow array order, starting at 1.

```json
{
  "version": 1,
  "pairs": [
    {
      "full": {
        "transcript": "full.jsonl",
        "retries": 0,
        "tests": {"parser": true, "export": true}
      },
      "shortened": {
        "transcript": "shortened.jsonl",
        "retries": 1,
        "tests": {"parser": false, "export": true}
      }
    }
  ]
}
```

Use a manifest you trust. Paths must be relative to its directory and resolve to regular `.jsonl` files inside that directory. The runner rejects reused files, empty tool logs, duplicate keys, unknown fields and mismatched test sets. The CLI trusts the recorded test outcomes and retry counts. It cannot verify that session settings were identical or that a run used the intended shortening policy.

```sh
context-audit-local-benchmark --manifest .context-audit/trial.benchmark.json
context-audit-local-benchmark --manifest .context-audit/trial.benchmark.json --json --fail-on-regression
context-audit-local-benchmark --manifest .context-audit/trial.benchmark.json --html comparison.html
```

Keep manifests and sessions private. This repository ignores `.context-audit/`, `*.benchmark.json`, generated HTML files and private JSONL logs. The reports omit paths, test names, transcript text and session identifiers. Aggregate usage and failure counts can still be sensitive.

## Interpret the results

- **Regressions** count tests passing with the full log and failing with the shortened log. Recoveries count the reverse transition. A recovery cannot cancel a regression. The same test failing in two trials contributes two regressions if both corresponding baselines passed.
- **Retries** and **tool characters** include additional attempts. A shortened run can produce more output overall. The character count covers all text tool results in that session.
- **Token changes** use the reported counts for the entire transcript, including cache reads and writes. The auditor deduplicates streaming and replayed records. Keep the original usage fields intact. Editing a captured transcript cannot measure the token effect of an alternative run.
- All changes use shortened minus full. Per-run JSON retains known counts with their coverage status. A pair's token change is `null` unless both runs have complete usage. A variant's overall total requires complete usage for every run of that variant. The overall token change requires complete usage throughout.
- The default exit code is 0 for a valid comparison. With `--fail-on-regression`, the CLI produces the report and exits 1 if any test regressed. Extra retries and token increases are reported separately. Invalid input or an output error returns 2.

These comparisons are descriptive. Inspect the individual trials and controls before attributing a difference to log length.

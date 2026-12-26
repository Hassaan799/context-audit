# Controlled failure-triage pilot

The question is whether removing repeated result lines can hide a test that is still failing. This pilot uses the project's own regression tests. No private sessions, API calls or credentials are required.

## Reproduce the automated comparison

Use a checkout containing both pinned commits and the replay tools. These commands execute trusted project code from those revisions in temporary directories. Run them only in a checkout you trust. They require Git and Python 3.9 or newer.

```sh
python3 -m tools.compare_test_logs
python3 -m tools.compare_test_logs --json
python3 -m tools.compare_test_logs --html replay.html
```

The runner takes the 48 tests from `2eb1850` and runs them against three code states. The starting state is `67a4756`, before synthetic API error handling. The intermediate state applies only the new usage module to that revision. The last state is the full fix in `2eb1850`. Each state runs once. The result lines are reused for every ordered combination of previous and current states, including three unchanged controls.

Each treatment sees the full previous set of test status lines. The current set is shown in full, stripped of all exact repeat ranges of at least 80 characters, or stripped only of passing lines within those ranges. The scripted reader identifies every visible FAIL or ERROR in the current set. It requests a full reread once if no lines remain. Correctness requires exact agreement with the test runner's failure and error IDs. Character totals include the previous result lines, the current visible lines and any reread. Timings, stack traces and summaries are excluded.

The nine comparisons reuse three executions. They are correlated and involve one regression suite. Python versions can format test labels differently. The results describe failure identification from test status lines. They cannot establish token savings, model performance, real-world adoption or developer behavior.

## Invite independent testers

```sh
python3 -m tools.compare_test_logs --trial-dir trial
```

1. Invite volunteers who have not seen the answers. Use an agreed channel. Participation is optional.
2. Assign one HTML file per person in rotation A, B, C. Send only the assigned file. Keep this guide and the automated comparison separate until they finish.
3. Ask the tester to open the file in a browser and complete the three tasks once. They may request full results, skip any task or discard the response. The file runs offline and includes the answers. Use it for usability testing only.
4. If they choose to share, collect only their reviewed four-line response. Avoid names, screenshots, logs and other attachments. Save each response in its own UTF-8 text file under the ignored `.context-audit/` directory.
5. Summarize only returned drafts. Report the number of submitted files and skipped tasks. Keep pilot and automated results separate.

Suggested invitation

> Would you try a brief offline test-triage exercise? Open the attached HTML file in a browser, work through three tasks and review the optional response at the end. You can skip questions or discard it. If you choose to reply, send only the four lines in the response box. No installation, sign-in or private code is needed.

## Interpret voluntary responses

```sh
python3 -m tools.summarize_trials .context-audit/response-01.txt .context-audit/response-02.txt
```

Each task presents six anonymous checks from the same real test runs. Four checks failed in at least one state and two passed throughout. The three transitions are before to partial, partial to before, and before to fixed. Each participant sees every treatment once. Across three versions each transition uses every treatment once. This balances presentation across versions, but volunteers can still learn as they work. A request to reveal the full results is counted even when it confirms an already complete view.

The summary includes exact answers, incorrect answers, skips, requests for full results and correct answers without revealing the full run. It rejects a repeated file, extra text and unexpected formats. Distinct files do not establish distinct participants. A response can be edited. These counts are descriptive and should not be used as evidence of adoption.

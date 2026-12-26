"""Offline dashboard for the controlled unittest replay."""

from html import escape

from context_audit_local.html import _page

POLICIES = {
    "full": "Full results",
    "omit_repeats": "Remove all repeats",
    "omit_passes": "Remove repeated passes",
}
STATES = {"before": "Before fix", "partial": "Partial fix", "fixed": "Fixed"}


def render(report):
    baseline = report["totals"]["full"]["characters"]
    count = len(report["trials"])
    passes = report["totals"]["omit_passes"]
    change = (baseline - passes["characters"]) / baseline if baseline else 0
    result = (f"Removing repeated passes kept {passes['correct']} of {count} answers exact "
              f"with {abs(change):.1%} {'fewer' if change >= 0 else 'more'} characters read than full results.")
    rows = []
    for policy, name in POLICIES.items():
        scores = report["totals"][policy]
        ratio = scores["characters"] / baseline if baseline else 0
        rows.append(f"""
        <tr><th scope="row">{name}</th>
          <td data-label="Exact">{scores['correct']}/{count}</td>
          <td data-label="Missed">{scores['missed']}</td><td data-label="False alarms">{scores['false_alarms']}</td>
          <td data-label="Rereads">{scores['rereads']}</td>
          <td data-label="Characters read"><span class="rail"><span style="width:{ratio:.2%}"></span></span>
            <b>{scores['characters']:,}</b></td></tr>""")
    cases = []
    for trial in report["trials"]:
        cells = []
        affected = False
        for key in POLICIES:
            score = trial["scores"][key]
            if not score["correct"]:
                status, label = "risk", f"{score['missed']} missed" if score["missed"] else "False alarm"
                affected = True
            elif score["rereads"]:
                status, label = "retry", "Reread"
                affected = True
            else:
                status, label = "exact", "Exact"
            cells.append(f'<td data-label="{POLICIES[key]}"><span class="tag {status}">{label}</span></td>')
        cases.append(f"""<tr data-affected="{int(affected)}">
          <th scope="row">{STATES[trial['previous']]} → {STATES[trial['current']]}</th>
          <td data-label="Current failures">{trial['failures']}</td>{''.join(cells)}</tr>""")
    states = " · ".join(f"{STATES[name]} {stats['passed']}/{stats['total']}"
                        for name, stats in report["suite"].items())
    headings = "".join(f'<th>{name}</th>' for name in POLICIES.values())
    body = f"""
    <p>Automated replay · Python {escape(report["python"])} · {count} ordered comparisons · No model calls or token measurements</p>
    <section class="replay">
      <h2>Which failures survived shortening?</h2>
      <p class="finding">{result}</p>
      <p>An exact answer identifies every current failure and includes no passing tests.</p>
      <div class="scroll"><table aria-label="Policy comparison">
        <thead><tr><th>Log treatment</th><th>Exact</th><th>Missed</th><th>False alarms</th>
        <th>Rereads</th><th>Characters read</th></tr></thead><tbody>{''.join(rows)}</tbody>
      </table></div>
      <p>Characters include the previous log, the visible current results and any full reread.
      Test output length does not establish token savings.</p>
    </section>
    <section class="replay">
      <div class="heading"><h2>Test transitions</h2>
        <div class="filters" role="group" aria-label="Filter transitions">
          <button aria-pressed="true" data-view="all">All</button>
          <button aria-pressed="false" data-view="affected">Misses or rereads</button>
        </div>
      </div>
      <p>Tests passed · {states}</p>
      <div class="scroll"><table aria-label="Results by transition">
        <thead><tr><th>Previous → current</th><th>Current failures</th>{headings}</tr></thead>
        <tbody>{''.join(cases)}</tbody></table></div>
      <p id="empty" hidden>No missed failures or rereads.</p>
      <p>A reread means the current log was empty and the reader requested the full results once.
      A repeated failure can disappear while another failure remains visible.</p>
    </section>
    <section class="replay"><h2>Scope</h2>
      <p>One regression suite ran on three code states. The partial state uses only the accounting fix.
      Each treatment reused the same captured lines. The nine comparisons include unchanged states
      and are correlated. No independent developer or Claude sessions were measured.</p>
    </section>"""
    return _page("Failure detection", body, STYLE, SCRIPT)


STYLE = """
.replay { margin-top:20px }
.replay .finding { color:#3730a3; font-weight:600; margin:10px 0 4px }
.replay .scroll { margin:16px 0 }
.replay th,.replay td { padding:12px 8px; white-space:normal; min-width:78px }
.replay th:first-child { min-width:116px }
.replay td { white-space:nowrap }
.replay tr:hover { background:#fafaff }
.replay tbody th { font-weight:600 }
.rail { display:inline-block; width:100px; height:8px; border-radius:4px;
        overflow:hidden; background:#edf0f6; margin-right:12px }
.rail span { display:block; height:100%; background:#5146cd }
.exact { background:#e2f7f1; color:#086551 }
.risk { background:#fce8e7; color:#992524 }
.retry { background:#fff1df; color:#874511 }
@media(max-width:850px) {
  .rail { display:none }
  .replay th,.replay td { padding:10px 4px; min-width:58px }
  .replay th:first-child { position:sticky; left:0; background:white; min-width:85px }
}
@media screen and (max-width:580px) {
  .replay table,.replay tbody,.replay tr:not([hidden]),.replay th { display:block }
  .replay thead { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%) }
  .replay th:first-child { position:static; color:#3730a3; padding:10px 0 6px }
  .replay td { display:flex; align-items:center; justify-content:space-between; padding:4px 0 }
  .replay td:before { content:attr(data-label); color:var(--muted); font-weight:400 }
  .replay tr { padding-bottom:10px }
  .replay .tag { white-space:nowrap }
}
@media print { .rail { display:none } .replay { break-inside:auto } }
"""

SCRIPT = """
const views = document.querySelectorAll('[data-view]');
views.forEach(button => button.addEventListener('click', () => {
  views.forEach(item => item.setAttribute('aria-pressed', item === button));
  let shown = 0;
  document.querySelectorAll('[data-affected]').forEach(row => {
    row.hidden = button.dataset.view === 'affected' && row.dataset.affected === '0';
    if (!row.hidden) shown++;
  });
  document.querySelector('#empty').hidden = shown > 0;
}));
"""

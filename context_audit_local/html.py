"""Standalone offline report. Render only aggregate numbers and fixed labels."""

from decimal import Decimal
from html import escape

from . import feedback
from .usage import FIELDS, LABELS, error_notice


def number(value):
    return "—" if value is None else f"{value:,}"


def money(value):
    return "—" if value is None else "$" + escape(value)


def _ring(values, total, display, label):
    offset = 0
    arcs = []
    for index, field in enumerate(FIELDS):
        count = values[field]
        if count is not None and Decimal(count) > 0 and total:
            length = float(Decimal(count) / Decimal(total)) * 100
            arcs.append(f'<circle class="color{index}" cx="60" cy="60" r="52" pathLength="100" '
                        f'stroke-dasharray="{length:.6f} 100" stroke-dashoffset="{-offset:.6f}"/>')
            offset += length
    if len(display) > 12:
        label = "Cost share" if display.startswith("$") else "Token share"
        display = ""
    size = "compact" if len(display) > 8 else ""
    return f"""<svg viewBox="0 0 120 120" aria-hidden="true">
        <circle cx="60" cy="60" r="52"/>{''.join(arcs)}
      </svg><div><b class="{size}">{display}</b>{label}</div>"""


def usage_panel(usage, cost):
    total = usage["total_tokens"]
    token_ring = _ring(usage, total, number(total), "Reported tokens")
    large_total = (f'<p>Reported tokens · {number(total)}</p>' if len(number(total)) > 12 else "")
    toggle = cost_ring = ""
    if cost and cost["total_usd"] and Decimal(cost["total_usd"]) > 0:
        toggle = """<div class="filters" role="group" aria-label="Chart breakdown">
          <button data-chart="tokens" aria-pressed="true">Tokens</button>
          <button data-chart="cost" aria-pressed="false">Cost</button></div>"""
        amount = cost["total_usd"]
        chart = _ring(cost["breakdown_usd"], amount, money(amount), "Estimated USD")
        cost_ring = f'<div class="ring" id="cost" hidden>{chart}</div>'
    rows = []
    for index, (field, label) in enumerate(zip(FIELDS, LABELS)):
        count = usage[field]
        price = ""
        if cost:
            price = (f'<td>{money(cost["rates_usd_per_million"][field])}</td>'
                     f'<td>{money(cost["breakdown_usd"][field])}</td>')
        rows.append(f'<tr><th scope="row"><i class="color{index}"></i>{label}</th>'
                    f'<td>{number(count)}</td>{price}</tr>')

    columns = "<th>Rate / 1M</th><th>Cost</th>" if cost else ""
    if total is None:
        pricing = 'Estimated API cost <strong>—</strong>'
        note = 'No reported tokens are available for pricing.'
        if not cost:
            note += ' Supply <code>--rates</code> for sessions with usage.'
    elif cost:
        pricing = f'Estimated API cost <strong>{money(cost["total_usd"])}</strong>'
        note = "USD at supplied rates. Subscription limits are separate."
    else:
        pricing = 'Estimated API cost <strong>—</strong>'
        note = 'Supply <code>--rates</code> to estimate API costs in USD.'
    status = usage["status"]
    coverage = {
        "complete": "All fields reported",
        "partial": "Partial usage · known counts only",
        "unavailable": "No usage reported",
    }[status]
    return f"""
    <section>
      <div class="heading"><h2>Token usage</h2><span class="status {status}">{coverage}</span></div>
      <div class="breakdown">
        <div class="chart">
          <div class="ring" id="tokens">{token_ring}</div>
          {cost_ring}{toggle}
        </div>
        <div class="scroll"><table aria-label="Reported token breakdown">
          <thead><tr><th>Category</th><th>Tokens</th>{columns}</tr></thead>
          <tbody>{''.join(rows)}</tbody>
        </table></div>
      </div>
      {large_total}<div class="summary">{pricing}</div>
      <p>{note}</p>
    </section>"""


def output_panel(report):
    repeated = report["repeated_characters"]
    total = report["characters"]
    percent = repeated / total * 100 if total else 0
    share = f"{percent:.1f}%" if total else "—"
    return f"""
    <section class="output">
      <div class="heading"><h2>Tool output</h2><span>{number(report["results"])} results</span></div>
      <div class="share">{share}</div>
      <div class="track" aria-hidden="true"><div style="width:{percent:.5f}%"></div></div>
      <div><b>{number(repeated)}</b> of {number(total)} characters repeated</div>
      <div class="summary">Repeated tokens <strong>≈ {number(report["estimated_repeated_tokens"])}</strong></div>
      <p>Estimated at 4 characters per token. Actual savings are unknown.</p>
    </section>"""


def ranges_panel(matches):
    rows = []
    largest = max((hit["characters"] for hit in matches), default=0)
    for hit in sorted(matches, key=lambda hit: -hit["characters"]):
        read = hit["kind"] == "unchanged read"
        label = "<span>Unchanged </span>read" if read else "<span>Repeated </span>output"
        first, last = hit["first"], hit["last"]
        lines = number(first) if first == last else f"{number(first)}–{number(last)}"
        size = hit["characters"]
        rows.append(f"""
        <tr data-kind="{'read' if read else 'output'}">
          <td><span class="tag">{label}</span></td>
          <td data-value="{hit['source']}">{number(hit['source'])}</td>
          <td data-value="{hit['result']}">{number(hit['result'])}</td>
          <td data-value="{first}" data-end="{last}">{lines}</td>
          <td data-value="{size}"><span class="bar" style="width:{size / largest * 54:.2f}px"></span>{number(size)}</td>
        </tr>""")
    columns = ("Type", "Source record", "Later record", "Lines in later result", "Characters")
    short = ("Type", "From", "To", "Lines", "Chars")
    headers = "".join(
        f'<th scope="col" aria-sort="{"descending" if index == 4 else "none"}">'
        f'<button type="button" aria-label="{name}"><span>{name}</span>'
        f'<span class="short">{short[index]}</span></button></th>'
        for index, name in enumerate(columns)
    )
    if not rows:
        return '<section><h2>Repeated ranges</h2><p>No repeated ranges met the minimum length.</p></section>'
    return f"""
    <section class="ranges">
      <div class="heading">
        <h2 tabindex="-1">Repeated ranges <span id="count" aria-live="polite">{number(len(rows))}</span></h2>
        <div class="filters" role="group" aria-label="Filter ranges">
          <button data-filter="all" aria-pressed="true">All</button>
          <button data-filter="read" aria-pressed="false">Unchanged reads</button>
          <button data-filter="output" aria-pressed="false">Repeated output</button>
        </div>
      </div>
      <div class="tools">
        <div class="criteria">
          <label>Record <input id="record" type="search" inputmode="numeric" autocomplete="off"
            placeholder="Any" aria-label="Source or later record number"></label>
          <label>Min. chars <input id="minimum" type="number" min="0" inputmode="numeric"
            autocomplete="off" placeholder="Any" aria-label="Minimum characters"></label>
          <button id="reset" type="button" disabled>Reset filters</button>
        </div>
        <span id="subtotal" aria-live="polite">{number(sum(hit['characters'] for hit in matches))} characters shown</span>
      </div>
      <div class="scroll">
        <table aria-label="Repeated ranges"><thead><tr>{headers}</tr></thead>
        <tbody>{''.join(rows)}</tbody></table>
      </div>
      <nav id="pages" hidden aria-label="Range pages">
        <button type="button" id="prev">Previous</button>
        <span id="position" aria-live="polite"></span>
        <button type="button" id="next">Next</button>
      </nav>
      <p id="empty" hidden>No matching ranges. Reset filters to show all ranges.</p>
      <p>Records refer to JSONL line numbers. Each result starts at line 1.</p>
    </section>"""


def _session_body(report):
    usage = report["usage"]
    notice = error_notice(usage)
    warning = f'<p class="notice">{notice}</p>' if notice else ""
    return f"""
  <p>{number(usage['messages_with_usage'])} of {number(usage['messages'])} assistant messages with usage ·
  {number(report['results'])} tool results analyzed</p>
  {warning}
  <div class="panels">{usage_panel(usage, report.get("cost"))}{output_panel(report)}</div>
  {ranges_panel(report['matches'])}
    """


def render(report):
    return _page("Session overview", _session_body(report), script=SCRIPT)


def _page(title, body, extra_style="", script=""):
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Context Audit · {title}</title>
<style>{STYLE}{extra_style}{feedback.STYLE}</style></head>
<body>
<header><div class="wrap">
  <div class="brand"><svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
    <rect width="32" height="32" rx="8" fill="#3730a3"/>
    <path d="M8 11h10M8 16h16M8 21h10" stroke="white" stroke-width="3" stroke-linecap="round"/>
    <circle cx="24" cy="21" r="1.7" fill="#5eead4"/></svg>Context Audit</div>
  <div class="local"><svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">
    <g fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="7" width="10" height="8" rx="2"/>
    <path d="M5 7V5a3 3 0 0 1 6 0v2"/></g></svg>Offline report</div>
  <button id="open-feedback" aria-haspopup="dialog">Feedback</button>
  <button id="print">Print report</button>
</div></header>
<main class="wrap">
  <h1>{title}</h1>
  {body}
  <footer>Generated locally by Context Audit · Transcript text, paths and IDs omitted</footer>
</main>
{feedback.DIALOG}
<script>
{feedback.SCRIPT}
document.querySelector('#print').addEventListener('click', () => window.print());
{script}</script></body></html>"""


SCRIPT = """
const charts = document.querySelectorAll('[data-chart]');
charts.forEach(button => button.addEventListener('click', () => {
  charts.forEach(item => {
    item.setAttribute('aria-pressed', item === button);
    document.getElementById(item.dataset.chart).hidden = item !== button;
  });
  document.querySelector('.breakdown').classList.toggle('by-cost', button.dataset.chart === 'cost');
}));
const ranges = document.querySelector('.ranges');
if (ranges) {
  const headers = ranges.querySelectorAll('th');
  const body = ranges.querySelector('tbody');
  const rows = Array.from(body.rows);
  const filters = ranges.querySelectorAll('[data-filter]');
  const record = ranges.querySelector('#record');
  const minimum = ranges.querySelector('#minimum');
  const reset = ranges.querySelector('#reset');
  const pages = ranges.querySelector('#pages');
  const prev = ranges.querySelector('#prev');
  const next = ranges.querySelector('#next');
  const pageSize = 25;
  let filtered = [], start = 0;

  function showPage(offset) {
    start = offset;
    const end = Math.min(start + pageSize, filtered.length);
    body.replaceChildren(...filtered.slice(start, end));
    pages.hidden = filtered.length <= pageSize;
    prev.disabled = start === 0;
    next.disabled = end === filtered.length;
    ranges.querySelector('#position').textContent = (start + 1) + '–' + end + ' of ' + filtered.length;
  }

  function updateRanges() {
    const kind = ranges.querySelector('[data-filter][aria-pressed=true]').dataset.filter;
    const query = record.value.trim();
    const threshold = minimum.valueAsNumber || 0;
    let characters = 0;
    filtered = rows.filter(row => {
      if (kind !== 'all' && row.dataset.kind !== kind) return false;
      if (query && row.cells[1].dataset.value !== query && row.cells[2].dataset.value !== query) return false;
      const size = Number(row.cells[4].dataset.value);
      if (size < threshold) return false;
      characters += size;
      return true;
    });
    reset.disabled = kind === 'all' && !query && minimum.value === '' && !minimum.validity.badInput;
    ranges.querySelector('#count').textContent = filtered.length.toLocaleString('en-US');
    const suffix = filtered.length > pageSize ? ' characters across all pages' : ' characters shown';
    ranges.querySelector('#subtotal').textContent = characters.toLocaleString('en-US') + suffix;
    ranges.querySelector('#empty').hidden = filtered.length !== 0;
    showPage(0);
  }

  function setKind(filter) {
    filters.forEach(button => button.setAttribute('aria-pressed', button === filter));
    updateRanges();
  }
  filters.forEach(button => button.addEventListener('click', () => setKind(button)));
  for (const input of [record, minimum]) input.addEventListener('input', updateRanges);
  reset.addEventListener('click', () => {
    record.value = minimum.value = '';
    setKind(filters[0]);
    record.focus();
  });
  for (const button of [prev, next]) button.addEventListener('click', () => {
    showPage(start + (button === next ? pageSize : -pageSize));
    ranges.querySelector('h2').focus({preventScroll:true});
    ranges.scrollIntoView({block:'start'});
  });
  headers.forEach((header, index) => {
    header.querySelector('button').addEventListener('click', () => {
      const ascending = header.getAttribute('aria-sort') !== 'ascending';
      headers.forEach(h => h.setAttribute('aria-sort', 'none'));
      header.setAttribute('aria-sort', ascending ? 'ascending' : 'descending');
      rows.sort((a, b) => {
        const x = a.cells[index], y = b.cells[index];
        const diff = index === 0 ? x.textContent.localeCompare(y.textContent)
          : x.dataset.value - y.dataset.value || (x.dataset.end || 0) - (y.dataset.end || 0);
        return ascending ? diff : -diff;
      });
      updateRanges();
    });
  });
  window.addEventListener('beforeprint', () => {
    const fragment = document.createDocumentFragment();
    for (const row of filtered) fragment.appendChild(row);
    body.replaceChildren(fragment);
  });
  window.addEventListener('afterprint', () => showPage(start));
  updateRanges();
}
"""

STYLE = """
* { box-sizing:border-box }
body { margin:0; color:#192238; background:#f6f7fb; font:14px/1.5 system-ui,sans-serif;
       font-variant-numeric:tabular-nums; --line:#e1e5ef; --muted:#57627a }
.wrap { width:min(1160px,93%); margin:auto }
header { background:white; border-bottom:1px solid var(--line) }
header .wrap,.heading,.brand,.local,.summary { display:flex; align-items:center; gap:10px }
header .wrap { height:70px }
.brand { font-size:19px; font-weight:700; letter-spacing:-.6px; margin-right:auto }
.local { color:var(--muted); font-size:13px; margin-right:12px; gap:6px }
.tools { display:flex; flex-wrap:wrap; gap:8px; align-items:center; justify-content:space-between;
         margin-top:14px; color:var(--muted); font-size:13px }
.criteria,#pages:not([hidden]) { display:flex; flex-wrap:wrap; gap:12px; align-items:center }
#pages:not([hidden]) { justify-content:center; padding:14px 0; border-top:1px solid var(--line) }
#position { color:var(--muted); font-size:13px }
#reset,#pages button { border-radius:7px; color:#4338ca; padding:7px }
#pages button { border:1px solid var(--line); padding-inline:12px }
#pages button:disabled,#reset:disabled { color:#6d7588; cursor:default; background:none }
#record,#minimum { border:1px solid #cbd2e0; padding:7px 9px; width:84px; color:inherit;
          background:white; border-radius:7px; margin-left:6px; font:inherit }
:focus-visible { outline:3px solid #5146cd; outline-offset:3px }
button { font:inherit; font-weight:550; color:inherit; cursor:pointer; background:none; border:0 }
#print { padding:7px 14px; border:1px solid #d5dae7; background:white; border-radius:8px }
#print:hover,button:hover { color:#4338ca; background:#f4f4ff }
h1,h2,p { margin:0 }
h1 { margin-top:32px; font-size:32px; letter-spacing:-1.2px }
h2 { font-size:18px; letter-spacing:-.45px }
p,footer,.heading>span { color:var(--muted); font-size:13px }
h1+p { font-size:14px; margin-top:2px }
.notice { padding:10px 14px; color:#76410e; background:#fff3dc; margin-top:16px;
          border-radius:8px; border-left:3px solid #d88a26 }
.panels { display:grid; grid-template-columns:minmax(0,1.9fr) minmax(330px,1fr); gap:20px; margin:24px 0 20px }
section { padding:24px; border:1px solid var(--line); background:white; border-radius:16px;
          box-shadow:0 2px 4px #19223804; min-width:0 }
.heading,.summary { justify-content:space-between; flex-wrap:wrap }
.heading .status,.tag,#count,.pair-count { font-size:12px; font-weight:600; padding:4px 9px; border-radius:6px; background:#f1f3f8 }
.heading .complete { color:#086551; background:#e2f7f1 }
.heading .partial { color:#874511; background:#fff1df }
.panels p { overflow-wrap:anywhere }
.breakdown { display:flex; align-items:center; gap:5%; margin:22px 0 }
.chart { width:27%; min-width:146px; max-width:177px; flex-shrink:0 }
.ring { position:relative }
.chart .filters { margin:10px auto 0; width:fit-content }
.chart .filters button { padding:4px 10px }
.breakdown:has([data-chart]) tr > :nth-child(2) { background:#f6f7ff; color:#3730a3 }
.breakdown.by-cost tr > :nth-child(2) { background:transparent; color:inherit }
.breakdown.by-cost tr > :last-child { background:#f6f7ff; color:#3730a3 }
.ring svg { display:block; transform:rotate(-90deg); fill:none; stroke:#edf0f6; stroke-width:11 }
.ring div { position:absolute; inset:0; display:grid; place-content:center; text-align:center;
            font-size:12px; color:var(--muted); overflow-wrap:anywhere; padding:10% }
.ring b { font-size:clamp(20px,2.1vw,28px); color:#192238; letter-spacing:-1px }
.ring b.compact { font-size:15px; letter-spacing:-.4px }
.short { display:none }
.color0 { color:#5146cd }
.color1 { color:#e58438 }
.color2 { color:#149688 }
.color3 { color:#8299e9 }
circle[class] { stroke:currentColor }
i { display:inline-block; background:currentColor; width:10px; height:10px; margin-right:8px; border-radius:3px }
.scroll { flex:1; overflow:auto }
table { width:100%; border-collapse:collapse; text-align:right; white-space:nowrap; font-size:13px }
th,td { padding:9px 5px; font-weight:500; text-align:right }
th:first-child,td:first-child { text-align:left }
thead { color:var(--muted); font-size:12px }
tbody tr { border-top:1px solid #ecedf3 }
.summary { border-top:1px solid var(--line); padding-top:14px; font-weight:550; margin-top:auto }
.summary strong { font-size:19px; letter-spacing:-.5px; overflow-wrap:anywhere }
section p { margin-top:6px }
.panels section { display:flex; flex-direction:column }
.share { font-size:42px; margin-top:30px; letter-spacing:-2px; font-weight:650 }
.track { background:#eeeefa; height:12px; border-radius:5px; overflow:hidden; margin:10px 0 12px }
.track div { height:100%; background:#5146cd }
.track+div { color:var(--muted); margin-bottom:28px }
.track+div b { color:#192238 }
#count,.pair-count { vertical-align:2px; color:var(--muted); margin-left:5px }
.filters { background:#f3f4f9; padding:4px; display:flex; border-radius:9px; color:var(--muted); font-size:13px }
.filters button { padding:6px 12px; border-radius:6px }
[aria-pressed=true] { color:#3730a3; background:white; box-shadow:0 1px 3px #19223820 }
.ranges { scroll-margin-top:12px }
.ranges .scroll { margin:14px -24px 0 }
.ranges table { font-size:14px }
.ranges td,.ranges th { padding:14px 24px }
.ranges thead { background:#f7f8fc; border-block:1px solid var(--line) }
.ranges th { padding-block:10px }
.ranges th button { padding:2px 0 }
th button:after { content:' ↕'; color:#77829b }
th[aria-sort=ascending] button:after { content:' ↑'; color:#4338ca }
th[aria-sort=descending] button:after { content:' ↓'; color:#4338ca }
.ranges tbody tr:hover { background:#fafaff }
.ranges p { border-top:1px solid var(--line); padding:16px 24px 0; margin:0 -24px }
.tag { color:#3549a2; background:#eef1ff }
[data-kind=read] .tag { color:#086551; background:#e2f7f1 }
.bar { display:inline-block; height:6px; vertical-align:middle; background:#aaa6ec; border-radius:3px; margin-right:10px }
footer { margin:24px 0 32px; text-align:center }
@media(max-width:1050px) {
  .panels { grid-template-columns:1fr }
  .share { margin-top:12px }
}
@media(max-width:850px) {
  .ranges td,.ranges th { padding-inline:12px }
  .ranges th span { display:none }
  .ranges th .short { display:inline }
}
@media(max-width:630px) {
  .local { display:none }
  h1 { font-size:27px; margin-top:22px }
  section { padding:16px }
  .breakdown { flex-direction:column; gap:12px }
  .chart { width:156px }
  .scroll { width:100% }
  .ranges .scroll,.ranges p { margin-inline:-16px; width:auto }
  .ranges p { padding-inline:16px }
  .ranges td,.ranges th { padding-inline:5px }
  .ranges table { font-size:13px }
  .ranges .bar,.tag span { display:none }
  .tag { text-transform:capitalize; display:inline-block; padding:3px 6px }
  .breakdown th,.breakdown td { padding-inline:3px }
  .breakdown table { font-size:12px }
  .breakdown i { margin-right:4px }
  .filters { font-size:12px }
  .filters button { padding:8px }
  .criteria { gap:8px }
  #record,#minimum { width:68px; margin-left:2px }
  #reset { padding-inline:2px }
}
@media(max-width:370px) {
  .ranges th,.breakdown thead { font-size:11px }
  .ranges th,.ranges td { padding-inline:3px }
  .breakdown th:first-child { white-space:normal }
  .breakdown i { width:6px; height:6px; margin-right:3px }
  .breakdown th,.breakdown td { padding-inline:2px }
}
@media print {
  #print,.filters,.bar,.criteria,.controls,#pages:not([hidden]) { display:none }
  body { background:white; print-color-adjust:exact }
  .wrap { width:100% }
  .ranges td,.ranges th { padding:8px }
  .scroll { overflow:visible }
  section,tr { break-inside:avoid }
}
"""


def _change(value):
    return "—" if value is None else f"{value:+,}" if value else "0"


def _comparison_table(pair):
    def row(label, run):
        usage = run.get("usage")
        tokens = number(usage["total_tokens"] if usage else run["total_tokens"])
        if usage and usage["status"] == "partial":
            tokens += " (partial)"
        return f"""<tr><th scope="row">{label}</th>
          <td>{number(run['tests_passed'])}/{number(run['tests_total'])}</td>
          <td>{number(run['retries'])}</td><td>{number(run['tool_characters'])}</td>
          <td>{tokens}</td></tr>"""

    return f"""<div class="scroll"><table aria-label="Run comparison">
      <thead><tr><th>Log</th><th>Tests passed</th><th>Retries</th>
        <th><span class="long">Tool characters</span><span class="short">Chars</span></th><th>Tokens</th></tr></thead>
      <tbody>{row('Full', pair['full'])}{row('Shortened', pair['shortened'])}
      <tr class="change"><th scope="row">Change</th>
        <td>{_change(pair['recoveries'] - pair['regressions'])}</td>
        <td>{_change(pair['retry_delta'])}</td><td>{_change(pair['tool_character_delta'])}</td>
        <td>{_change(pair['token_delta'])}</td></tr></tbody></table></div>"""


def _benchmark_body(report):
    totals = report["summary"]
    pairs = report["pairs"]
    demo = report["source"] == "synthetic"
    notice = ("Synthetic tasks · Token counts are simulated" if demo
              else "Local sessions · Test outcomes and retries supplied by the operator")
    details = []
    for index, pair in enumerate(pairs, 1):
        regressions = pair["regressions"]
        badges = []
        if regressions:
            badges.append('<span class="tag risk">Test regression</span>')
        if pair["retry_delta"] > 0:
            badges.append('<span class="tag retry">Extra retries</span>')
        if not badges:
            badges.append('<span class="tag stable">No new failures</span>')
        details.append(f"""
        <details data-failed="{int(regressions > 0)}" data-retry="{int(pair['retry_delta'] > 0)}">
          <summary><b>Pair {index}</b> {''.join(badges)}
            <span class="delta">Token change {_change(pair['token_delta'])}</span></summary>
          <p>New failures {number(regressions)} · Recoveries {number(pair['recoveries'])}
             · Retry change {_change(pair['retry_delta'])}</p>
          {_comparison_table(pair)}
        </details>""")
    count = len(pairs)
    failed = totals["pairs_with_regressions"]
    retries = totals["pairs_with_extra_retries"]
    complete = totals["pairs_with_complete_usage"]
    return f"""
    <p>{notice}</p>
    <div class="benchmark">
      <div class="metrics">
        <section class="failures"><h2>New failures</h2><strong>{number(totals['regressions'])}</strong>
          <p>Affected pairs · {number(failed)} of {number(count)}</p>
          <div class="meter" aria-hidden="true"><div style="width:{failed/count:.2%}"></div></div></section>
        <section class="retries"><h2>Retry change</h2><strong>{_change(totals['retry_delta'])}</strong>
          <p>Pairs with extra retries · {number(retries)} of {number(count)}</p>
          <div class="meter" aria-hidden="true"><div style="width:{retries/count:.2%}"></div></div></section>
        <section><h2>{'Simulated token change' if demo else 'Token change'}</h2>
          <strong>{_change(totals['token_delta'])}</strong>
          <p>Complete usage · {number(complete)} of {number(count)} pairs</p>
          <div class="meter" aria-hidden="true"><div style="width:{complete/count:.2%}"></div></div></section>
      </div>
      <section><h2>Full vs shortened logs</h2>
        {_comparison_table(totals)}
        <p>Changes are shortened minus full. Dashes indicate incomplete usage.</p>
      </section>
      <section>
        <div class="heading">
          <h2>Task pairs <span class="pair-count" aria-live="polite">{number(count)}</span></h2>
          <div class="controls">
            <div class="filters" role="group" aria-label="Filter task pairs">
              <button data-pair="all" aria-pressed="true">All</button>
              <button data-pair="failed" aria-pressed="false">Regressions</button>
              <button data-pair="retry" aria-pressed="false">Extra retries</button>
            </div>
            <button type="button" id="expand">Expand all</button>
          </div>
        </div>
        <p hidden id="none">No pairs match this filter.</p>
        {''.join(details)}
      </section>
    </div>"""


def render_benchmark(report):
    return _page("Benchmark results", _benchmark_body(report), BENCHMARK_STYLE, BENCHMARK_SCRIPT)


BENCHMARK_SCRIPT = """
const details = Array.from(document.querySelectorAll('.benchmark details'));
const filters = document.querySelectorAll('[data-pair]');
const expand = document.querySelector('#expand');
function syncControls() {
  const visible = details.filter(pair => !pair.hidden);
  expand.disabled = visible.length === 0;
  expand.textContent = visible.length && visible.every(pair => pair.open) ? 'Collapse all' : 'Expand all';
  document.querySelector('.pair-count').textContent = visible.length.toLocaleString('en-US');
  document.querySelector('#none').hidden = visible.length > 0;
}
filters.forEach(button => button.addEventListener('click', () => {
  const key = button.dataset.pair;
  filters.forEach(item => item.setAttribute('aria-pressed', item === button));
  details.forEach(pair => pair.hidden = key !== 'all' && pair.dataset[key] !== '1');
  syncControls();
}));
expand.addEventListener('click', () => {
  const open = details.some(pair => !pair.hidden && !pair.open);
  details.forEach(pair => { if (!pair.hidden) pair.open = open; });
  syncControls();
});
details.forEach(pair => pair.addEventListener('toggle', syncControls));
let collapsed = [];
window.addEventListener('beforeprint', () => {
  collapsed = details.filter(pair => !pair.hidden && !pair.open);
  collapsed.forEach(pair => pair.open = true);
});
window.addEventListener('afterprint', () => collapsed.forEach(pair => pair.open = false));
"""


BENCHMARK_STYLE = """
.controls { display:flex; align-items:center; gap:8px; flex-wrap:wrap }
#expand { color:#4338ca; min-width:105px; padding:8px; border-radius:6px }
#expand:disabled { color:var(--muted); cursor:default }
.meter { height:6px; background:#edf0f6; border-radius:6px; overflow:hidden; margin-top:14px; grid-column:1/-1 }
.meter div { height:100%; background:#5146cd }
.failures .meter div { background:#cc4c53 }
.retries .meter div { background:#db8525 }
.benchmark .metrics { display:grid; grid-template-columns:repeat(3,1fr); gap:18px }
.benchmark section { margin-top:18px }
.benchmark strong { font-size:32px; letter-spacing:-1px; overflow-wrap:anywhere }
.benchmark .scroll { margin:12px 0 }
.benchmark table { font-size:14px; table-layout:fixed; min-width:575px }
.benchmark td,.benchmark th { padding:10px 6px }
.benchmark .change { background:#f6f7fb; color:#3730a3 }
.benchmark details { border-top:1px solid var(--line); margin-top:14px }
.benchmark summary { cursor:pointer; padding:14px 0 2px }
.benchmark summary:hover { color:#4338ca }
.benchmark .tag { margin-left:12px }
.benchmark .risk { background:#fce8e7; color:#992524 }
.benchmark .retry { background:#fff1df; color:#874511 }
.benchmark .stable { background:#e2f7f1; color:#086551 }
.benchmark .delta { float:right; color:var(--muted) }
@media(max-width:750px) {
  .benchmark .metrics { display:block }
  .benchmark .metrics section { display:grid; grid-template-columns:1fr auto; align-items:center }
  .benchmark strong { grid-row:1/3; grid-column:2 }
  .benchmark .delta { display:block; float:none; margin-top:8px }
  .benchmark table { min-width:0; table-layout:auto; white-space:normal; font-size:12px }
  .benchmark th,.benchmark td { padding:8px 3px }
  .benchmark th { white-space:nowrap }
  .benchmark thead th:nth-child(2) { white-space:normal }
  .benchmark .short { display:inline }
  .benchmark .long { display:none }
}
@media(max-width:370px) {
  .benchmark table,.benchmark thead { font-size:11px }
}
"""

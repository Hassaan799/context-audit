"""Generate counterbalanced, standalone triage exercises from the pinned test suite."""

import json

from context_audit_local.html import STYLE


CASES = (("before", "partial"), ("partial", "before"), ("before", "fixed"))
POLICIES = ("full", "omit_repeats", "omit_passes")
VERSIONS = "ABC"


def treatment(version, index):
    return POLICIES[(VERSIONS.index(version) + index) % len(POLICIES)]


def exercises(snapshots, visible_lines, version):
    tracked = sorted(set().union(*(failures for _, failures in snapshots.values())))
    if len(tracked) != 4:
        raise ValueError("Unexpected number of failing checks")

    controls = sorted({line.split()[0] for line in snapshots["fixed"][0]} - set(tracked))
    if len(controls) < 2:
        raise ValueError("Missing stable passing controls")
    tracked = sorted(tracked + controls[:2])

    def statuses(lines, order):
        # Encode only fixed result categories, never test names or source output.
        values = {line.split()[0]: line.split()[-1] for line in lines}
        return [("ok", "FAIL", "ERROR").index(values[name]) if name in values else -1
                for name in order]

    cases = []
    for index, (previous, current) in enumerate(CASES):
        before = [line + "\n" for line in snapshots[previous][0]]
        after = [line + "\n" for line in snapshots[current][0]]
        shown = visible_lines(before, after, treatment(version, index))
        order = tracked[index:] + tracked[:index]
        cases.append({"previous": statuses(before, order), "shown": statuses(shown, order),
                      "full": statuses(after, order)})
    return cases


def write_trials(directory, snapshots, visible_lines):
    pages = {}
    for version in VERSIONS:
        data = exercises(snapshots, visible_lines, version)
        pages[version] = (PAGE.replace("{{style}}", STYLE).replace("{{version}}", version)
                          .replace("{{cases}}", json.dumps(data)))
    directory.mkdir()
    for version, page in pages.items():
        with (directory / f"trial-{version}.html").open("x", encoding="utf-8") as file:
            file.write(page)


PAGE = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Context Audit · Developer trial</title>
<style>
{{style}}
.wrap { max-width:700px }
.brand i { width:20px; height:20px; border:5px solid #5146cd; border-radius:50%; margin:0 }
header .wrap { height:60px }
header span,small { color:var(--muted) }
main { padding-bottom:28px }
h1 { font-size:clamp(23px,5vw,31px); line-height:1.2; margin-bottom:10px }
section { margin-top:20px }
section p { font-size:14px }
progress { width:100%; height:12px; accent-color:#5146cd }
#checks { margin:16px 0; border-top:1px solid var(--line) }
#checks label,.columns { display:grid; grid-template-columns:1fr 1fr 1fr;
  align-items:center; gap:4px; padding:11px 6px; border-bottom:1px solid var(--line) }
#checks label,.none { cursor:pointer; font-weight:550 }
#checks label:has(:checked) { background:#f4f3ff }
.columns { color:var(--muted); font-size:13px }
.sr-only { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%) }
input { accent-color:#5146cd; width:17px; height:17px; vertical-align:middle; margin:0 6px 0 0 }
.badge { justify-self:start; font-size:13px; font-weight:600; padding:4px 8px; border-radius:6px;
  color:#57627a; background:#f1f3f8 }
.good { color:#086551; background:#e2f7f1 }
.bad { color:#98251d; background:#fce8e7 }
.actions { display:flex; flex-wrap:wrap; gap:8px; justify-content:space-between; margin-top:20px }
button { padding:10px 14px; border:1px solid var(--line); border-radius:8px; font-size:14px }
.primary { background:#4338ca; color:white }
.primary:hover { color:white; background:#342ba7 }
button:disabled { background:#f1f3f8; color:#626a7b; cursor:default }
#reveal { color:#4338ca; padding:7px; font-size:13px }
#reveal:disabled { color:var(--muted) }
#help { margin:12px 0; font-size:13px }
textarea { width:100%; padding:14px; border:1px solid var(--line); background:#f6f7fb;
  color:inherit; margin-top:12px; border-radius:8px; font:14px/1.6 monospace }
@media(max-width:480px) {
  .wrap { width:94% }
  section { padding:14px }
  .columns,#checks label { font-size:12px }
  .badge { padding:4px; font-size:12px }
  button { padding:10px }
}
</style></head>
<body>
<header><div class="wrap"><div class="brand"><i></i>Context Audit</div><span>Offline trial · {{version}}</span></div></header>
<main class="wrap">
  <h1 id="title" tabindex="-1">Which checks failed this time?</h1>
  <p>Three short tasks based on project test runs. No sign-in, tracking or automatic submission.</p>
  <noscript>Enable JavaScript locally to run the trial.</noscript>
  <section id="exercise" hidden>
    <div class="heading"><h2 id="step" aria-live="polite"></h2>
      <button id="reveal">Show full results</button></div>
    <progress id="progress" max="3" aria-label="Task number"></progress>
    <p>Pick every check that failed or errored in the <b>current</b> run. An omitted line could
    have any outcome. You may reveal the full results or skip the task.</p>
    <div id="checks" role="group" aria-label="Select failed or errored checks"></div>
    <label class="none"><input type="checkbox" id="none" autocomplete="off">No failures this time</label>
    <div class="actions">
      <button id="skip">Skip task</button><button class="primary" id="next" disabled>Next task</button>
    </div>
    <p id="help">Each task is separate. Your draft will show correctness, skips and full-result requests.</p>
  </section>
  <section id="finish" hidden>
    <h2 id="score"></h2>
    <p>Review this optional response. It contains the trial version and outcomes only.
    Share the text manually with the person who invited you if you choose.</p>
    <textarea id="response" rows="5" readonly spellcheck="false" aria-label="Response preview"></textarea>
    <div class="actions">
      <button id="clear">Discard response</button><button class="primary" id="select">Select response</button>
    </div>
    <p id="status" role="status">No response has been sent.</p>
  </section>
</main>
<script>
const data = {{cases}};
const get = id => document.getElementById(id);
let index = 0, revealed = false;
const responses = [];
function choices() { return Array.from(get('checks').querySelectorAll('input')); }
function badge(n, column) {
  const b = document.createElement('span');
  const prefix = document.createElement('span');
  prefix.className = 'sr-only';
  prefix.textContent = column + ' ';
  b.className = 'badge ' + (n === 0 ? 'good' : n > 0 ? 'bad' : '');
  b.append(prefix, ['Omitted','Pass','Fail','Error'][n+1]);
  return b;
}
function enableNext() {
  get('next').disabled = !(get('none').checked || choices().some(c => c.checked));
}
function draw() {
  const task = data[index];
  revealed = false;
  get('exercise').hidden = false;
  get('reveal').disabled = false;
  get('reveal').textContent = 'Show full results';
  get('step').textContent = 'Task ' + (index+1) + ' of ' + data.length;
  get('progress').value = index+1;
  get('checks').innerHTML = '<div class="columns"><span>Check</span><span>Previous</span><b>Current</b></div>';
  task.shown.forEach((value,i) => {
    const row = document.createElement('label');
    const name = document.createElement('span');
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.autocomplete = 'off';
    input.onchange = () => { get('none').checked = false; enableNext(); };
    name.append(input,'Test '+(i+1));
    row.append(name, badge(task.previous[i], 'Previous'), badge(value, 'Current'));
    get('checks').append(row);
  });
  get('none').checked = false;
  get('next').textContent = index+1 === data.length ? 'Review results' : 'Next task';
  enableNext();
}
get('none').onchange = () => {
  if (get('none').checked) choices().forEach(c => c.checked = false);
  enableNext();
};
get('reveal').onclick = () => {
  revealed = true;
  get('checks').querySelectorAll('label').forEach((row,i) => {
    row.lastElementChild.replaceWith(badge(data[index].full[i], 'Current'));
  });
  get('reveal').textContent = 'Full results shown';
  get('reveal').disabled = true;
};
function record(skip) {
  const exact = choices().every((c,i) => c.checked === (data[index].full[i] > 0));
  responses.push([skip ? 'skipped' : exact ? 'correct' : 'incorrect', revealed ? 'revealed' : 'initial']);
  index++;
  get('title').focus();
  if (index < data.length) { draw(); return; }
  get('exercise').hidden = true;
  get('finish').hidden = false;
  get('title').textContent = 'Trial complete';
  get('score').textContent = responses.filter(r => r[0] === 'correct').length + ' of 3 exact answers';
  get('response').value = ['Context Audit triage v1 · {{version}}',
    ...responses.map((r,i) => 'Task '+(i+1)+' · '+r.join(' · '))].join('\\n');
}
get('skip').onclick = () => record(true);
get('next').onclick = () => record(false);
get('select').onclick = () => {
  get('response').select();
  get('status').textContent = 'Use Copy to copy the selection. Nothing was sent.';
};
get('clear').onclick = () => {
  responses.length = 0;
  get('checks').replaceChildren();
  get('none').checked = false;
  get('response').value = '';
  get('finish').replaceChildren('Response discarded. You can close this tab.');
};
draw();
</script></body></html>"""

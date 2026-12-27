"""Rebuild the public, synthetic HTML demo from the checkout. No session inputs."""

import argparse
from hashlib import sha256
from pathlib import Path

from context_audit_local.audit import audit
from context_audit_local.benchmark import compare, summarize
from context_audit_local.demo import tasks
from context_audit_local.html import (
    BENCHMARK_SCRIPT, BENCHMARK_STYLE, SCRIPT, _benchmark_body, _page, _session_body,
)

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "docs" / "demo.html"
EXAMPLE_SHA256 = "a7f7b9245749f46d4327d983b6269656f6af0b63661c374363b98cbfe3d04474"


def build():
    # Reject a locally replaced example before parsing or exporting any metrics.
    source = ROOT / "example.jsonl"
    if source.is_symlink() or not source.is_file():
        raise ValueError("Expected the bundled synthetic example")
    data = source.read_bytes().replace(b"\r\n", b"\n")
    if sha256(data).hexdigest() != EXAMPLE_SHA256:
        raise ValueError("The bundled synthetic example has changed")
    session = audit(data.decode("utf-8").splitlines(), rates=["3", "15", "0.30", "3.75"])
    benchmark = summarize([compare(*pair) for pair in tasks()], "synthetic")
    body = f"""
    <div class="demo-nav">
      <div class="filters" role="group" aria-label="Choose a dashboard">
        <button data-view="session" aria-controls="session" aria-pressed="true">Session</button>
        <button data-view="comparison" aria-controls="comparison" aria-pressed="false">Benchmark</button>
      </div>
      <span>Synthetic data · Illustrative rates · No uploads</span>
    </div>
    <noscript>Enable JavaScript locally for interactive controls and the benchmark.</noscript>
    <div id="session" role="region" aria-label="Session overview">
      <p class="prompt">Find the most expensive token category, then filter repeated ranges by record 4.</p>
      {_session_body(session)}
      <button class="continue" data-next="comparison">Compare test runs →</button>
    </div>
    <div id="comparison" role="region" aria-label="Benchmark results" hidden>
      <p class="prompt">Find the pair that lost a passing test and the pair that needed another attempt.</p>
      {_benchmark_body(benchmark)}
      <button class="continue" data-next="session">← Back to session</button>
    </div>
    <p class="manual">Want to help? Choose Feedback to review a draft. Nothing is sent automatically.</p>"""
    page = _page("Offline demo", body, BENCHMARK_STYLE + DEMO_STYLE,
                 SCRIPT + BENCHMARK_SCRIPT + NAVIGATION)
    return "".join(line.rstrip() + "\n" for line in page.splitlines())


DEMO_STYLE = """
.demo-nav { display:flex; flex-wrap:wrap; align-items:center; gap:12px; margin:12px 0 18px }
.demo-nav span,.manual { color:var(--muted); font-size:13px }
.demo-nav .filters { border:1px solid var(--line); background:#ebedf6 }
.demo-nav button { padding:8px 18px }
.prompt { border-left:3px solid #5146cd; padding:8px 12px; color:#3730a3;
          font-size:14px; font-weight:550; margin:0 0 10px; background:#eeefff }
.continue { padding:11px 16px; border-radius:9px; margin:18px 0 10px; color:white; background:#4338ca }
.continue:hover { background:#3730a3; color:white }
@media print { .demo-nav .filters,.prompt,.continue,.manual { display:none } }
"""

NAVIGATION = """
const views = document.querySelectorAll('[data-view]');
function showView(name, focus) {
  views.forEach(button => {
    const active = name === button.dataset.view;
    button.setAttribute('aria-pressed', active);
    document.getElementById(button.dataset.view).hidden = !active;
    if (active && focus) button.focus();
  });
}
views.forEach(button => button.addEventListener('click', () => showView(button.dataset.view, false)));
document.querySelectorAll('[data-next]').forEach(button => button.addEventListener('click', () => {
  showView(button.dataset.next, true);
  window.scrollTo(0, 0);
}));
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify the committed demo without writing")
    args = parser.parse_args()
    try:
        page = build()
        if DEMO.parent.is_symlink() or DEMO.is_symlink():
            parser.error("Refusing to follow an output symlink")
        if args.check:
            if DEMO.read_text(encoding="utf-8") != page:
                parser.error("Stale demo. Run python3 -m tools.build_demo")
        else:
            DEMO.parent.mkdir(exist_ok=True)
            DEMO.write_text(page, encoding="utf-8")
    except (OSError, ValueError):
        parser.error("Check the original example and demo files")


if __name__ == "__main__":
    main()

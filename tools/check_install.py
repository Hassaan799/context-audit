"""Smoke-test installed entry points outside the checkout with synthetic input."""

import json
import subprocess
import sysconfig
import tempfile
from importlib.metadata import distribution
from pathlib import Path


def main():
    dist = distribution("context-audit-local")
    assert not dist.requires, dist.requires
    scripts = Path(sysconfig.get_path("scripts"))
    audit = scripts / "context-audit-local"
    benchmark = scripts / "context-audit-local-benchmark"
    example = Path(__file__).resolve().parents[1] / "example.jsonl"
    with tempfile.TemporaryDirectory() as work:
        def run(*args, expected=0):
            proc = subprocess.run(args, cwd=work, text=True, capture_output=True)
            assert proc.returncode == expected, (proc.returncode, proc.stderr)
            return proc.stdout

        for command in (audit, benchmark):
            assert run(command, "--version").strip().endswith(" " + dist.version)
        report = json.loads(run(audit, example, "--json", "--rates", "3", "15", "0.30", "3.75"))
        assert report["usage"]["total_tokens"] == 9216
        assert report["cost"]["total_usd"] == "0.0304128"
        run(audit, example, "--html", "session.html")
        run(benchmark, "--demo", "--html", "bench.html")
        demo = json.loads(run(benchmark, "--demo", "--json", "--fail-on-regression", expected=1))
        assert demo["summary"]["regressions"] == 1
        for filename in ("session.html", "bench.html"):
            page = Path(work, filename).read_text(encoding="utf-8")
            assert "default-src 'none'" in page and "settings.py" not in page
    print(f"Verified both commands from {dist.metadata['Name']} {dist.version}")


if __name__ == "__main__":
    main()

"""Check the exact release file lists and reject accidental private material."""

import tarfile
import zipfile
from pathlib import Path


MODULES = {f"context_audit_local/{name}.py"
           for name in ("__init__", "audit", "benchmark", "demo", "feedback", "html", "usage")}
SOURCE = MODULES | {
    "test_validation.py", "tools/validate_sessions.py", "FEEDBACK.md", "TRIALS.md",
    "context_audit.py", "context_audit_benchmark.py", "test_context_audit.py",
    "test_benchmark.py", "test_reports.py", "test_usage.py", "example.jsonl",
    "README.md", "LICENSE", "CHANGELOG.md", "BENCHMARK.md", "pyproject.toml", "MANIFEST.in",
}


def main():
    wheel, = Path("dist").glob("*.whl")
    source, = Path("dist").glob("*.tar.gz")
    prefix = source.name.removesuffix(".tar.gz")
    assert prefix.startswith("context_audit_local-") and wheel.name == prefix + "-py3-none-any.whl"
    wheel_files = MODULES | {f"{prefix}.dist-info/{name}" for name in
                             ("METADATA", "WHEEL", "entry_points.txt", "top_level.txt",
                              "licenses/LICENSE", "RECORD")}
    source_files = SOURCE | {"PKG-INFO", "setup.cfg"} | {
        "context_audit_local.egg-info/" + name for name in
        ("PKG-INFO", "SOURCES.txt", "dependency_links.txt", "entry_points.txt", "top_level.txt")
    }
    with zipfile.ZipFile(wheel) as archive:
        assert sorted(archive.namelist()) == sorted(wheel_files), set(archive.namelist()) ^ wheel_files
        for name in MODULES:
            assert archive.read(name) == Path(name).read_bytes(), name
    with tarfile.open(source) as archive:
        members = [item for item in archive if not item.isdir()]
        assert all(item.isfile() for item in members)
        actual = [item.name for item in members]
        expected = {f"{prefix}/{name}" for name in source_files}
        assert sorted(actual) == sorted(expected), set(actual) ^ expected
        for name in SOURCE:
            assert archive.extractfile(f"{prefix}/{name}").read() == Path(name).read_bytes(), name
    print(f"Verified {wheel.name} and {source.name}")


if __name__ == "__main__":
    main()

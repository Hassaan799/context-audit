# Release checklist

The distribution is `context-audit-local`. The console commands are `context-audit-local` and `context-audit-local-benchmark`. The Python package is `context_audit_local`. The shorter name `context-audit` belongs to a different project.

## Before building

1. Confirm the intended version in `context_audit_local/__init__.py` and update `CHANGELOG.md`. Review the diff for private files, credentials, paths and unsupported claims.
2. Check both the [PyPI JSON endpoint](https://pypi.org/pypi/context-audit-local/json) and [package index](https://pypi.org/simple/context-audit-local/). A missing project can still be reserved or rejected. Verify ownership before updating any existing release.
3. Check GitHub Actions for the exact commit. The tests cover Python 3.9 through 3.15. The distribution job builds a source archive and wheel, verifies their contents and tests both installations.

## Build and verify

Use a fresh checkout with an empty `dist/` directory and Python 3.14. These commands create an isolated build environment and fetch development tools.

```sh
python3.14 -m venv .venv
. .venv/bin/activate
python -m pip install build twine
python -m unittest -v
python -m build
python -m twine check --strict dist/*
python tools/check_dist.py
for artifact in dist/*.whl dist/*.tar.gz; do
  env_dir=$(mktemp -d)
  python -m venv "$env_dir"
  "$env_dir/bin/python" -m pip install "$artifact"
  "$env_dir/bin/python" -m pip check
  "$env_dir/bin/python" -I tools/check_install.py
done
(cd dist && shasum -a 256 *.whl *.tar.gz > SHA256SUMS && shasum -a 256 -c SHA256SUMS)
```

Open both synthetic HTML reports locally. Check a record filter, a regression filter, keyboard sorting, small screens and print preview. Confirm that no network requests are made. Keep all private sessions and local manifests out of Git and distribution archives.

## Publication

Review the release notes, artifact digests and CI status before approving a tag or upload. The workflow never publishes packages. Publish only the reviewed wheel and source archive. Keep the synthetic benchmark labeled as simulated, and seek developer feedback before making adoption or real-world savings claims.

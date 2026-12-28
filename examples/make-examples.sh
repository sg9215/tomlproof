#!/usr/bin/env bash
# Regenerate every committed example report from the fixtures.
# CI byte-replays this: a second run must be identical, and the
# committed reports must match byte-for-byte.
# Exit codes: audit returns 0 (clean) or 1 (findings); both are fine
# here - only 2 (refuse) would fail the script.
set -uo pipefail
cd "$(dirname "$0")/.."

ENGINE="${PYTHON:-python3}"

for f in clean loads-as broken tables hostile; do
    rc=0
    "$ENGINE" tomlproof.py audit "examples/fixtures/$f.toml" \
        --report-md "examples/reports/$f.report.md" \
        --report-json "examples/reports/$f.report.json" \
        --quiet || rc=$?
    if [ "$rc" -gt 1 ]; then
        echo "audit of $f.toml refused (exit $rc)" >&2
        exit "$rc"
    fi
done
echo "reports regenerated for: clean loads-as broken tables hostile"

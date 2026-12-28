"""Test helpers: import the engine from the repo root and give every
test file a tiny common API."""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import tomlproof as tp  # noqa: E402


def audit(text):
    """Audit a TOML string; returns (Audit, report-dict)."""
    return tp.audit_text(text, "test.toml")


def codes(text):
    """Sorted unique finding codes for a TOML string."""
    _, rep = audit(text)
    return sorted({f["code"] for f in rep["findings"]})


def verdict(text):
    _, rep = audit(text)
    return rep["verdict"]


def manifest(text):
    _, rep = audit(text)
    return rep["loads_as"]


def run_cli(*argv):
    """Run the CLI as a subprocess; returns (exit-code, stdout, stderr)."""
    proc = subprocess.run(
        [sys.executable, os.path.join(ROOT, "tomlproof.py")] + list(argv),
        capture_output=True, text=True, timeout=60, cwd=ROOT)
    return proc.returncode, proc.stdout, proc.stderr


def write_tmp(text, suffix=".toml"):
    fd, path = tempfile.mkstemp(suffix=suffix)
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return path


BOTH_WAYS = []   # filled by test modules for the differential runner

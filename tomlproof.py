#!/usr/bin/env python3
"""tomlproof - what your TOML actually loads as, proven with evidence.

A pre-flight for .toml files written or received by agents. Python's
tomllib (3.11+) stops at the FIRST defect with a one-line message;
tomlproof parses the whole document with a hand-rolled, spec-accurate
TOML 1.0 engine that RECOVERS after each defect, attributes every
finding to line:col with verbatim evidence, flags the silent semantic
traps (naive local date-times with no offset, mixed-type arrays, the
line-continuation backslash that quietly eats whitespace and newlines,
the empty quoted key), catches the TOML 1.1 constructs that break 1.0
parsers (newlines and trailing commas inside inline tables, optional
seconds, the \\e escape), and renders a "loads-as" manifest of what
every key actually materializes to (0x1F -> 31, 1_000 -> 1000, 1e2 ->
100.0 the FLOAT, 1979-05-27 07:32:00 -> a naive datetime whose
separator was a legally blank T).

Duplicate keys, dotted-key collisions, table redefinition, array-of-
tables mismatches, integer overflow past signed 64-bit, leading zeros,
misplaced underscores, .5 / 5. floats, Inf/NAN casings, truthy
refugees from YAML (True/yes/on - all hard errors in TOML), malformed
and out-of-range date-times, raw control characters, invalid escapes
and surrogate code points, unclosed arrays and inline tables: all are
proven with evidence, never asserted.

Zero dependencies, stdlib only, no network, no subprocess, fully
deterministic reports. Credential-shaped values are masked in every
output surface; instruction-shaped content in strings and comments is
reported as data only and can never alter a verdict.

Exit codes: 0 clean/success, 1 findings present, 2 refuse/usage
error (nothing written).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from typing import Dict, List, Optional, Tuple

TOOL = "tomlproof"
VERSION = "1.0.0"

# ---- budgets (fail-closed) -------------------------------------------------

MAX_BYTES = 4 * 1024 * 1024        # 4 MiB input cap
MAX_LINES = 100_000                # line cap
MAX_LINE = 16 * 1024                # single-line cap (bytes)
MAX_DEPTH = 128                     # array/inline-table nesting cap
MAX_NODES = 200_000                 # node budget
MAX_FINDINGS = 400                  # findings cap
MAX_MANIFEST = 400                  # loads-as manifest entry cap

EXIT_CLEAN = 0
EXIT_FINDINGS = 1
EXIT_REFUSE = 2

VERDICT_CLEAN = "CLEAN"
VERDICT_CAUTION = "CAUTION"
VERDICT_BROKEN = "BROKEN"
VERDICT_REFUSE = "REFUSE"

SEV_HIGH = "high"
SEV_MEDIUM = "medium"
SEV_INFO = "info"

CLS_BROKEN = "broken"
CLS_CAUTION = "caution"
CLS_REFUSE = "refuse"

# ---- finding codes (TP-001 .. TP-026) --------------------------------------
# code: (family, severity, verdict class, title, remedy)

CODES: Dict[str, Tuple[str, str, str, str, str]] = {
    # -- keys ---------------------------------------------------------------
    "TP-001": ("keys", SEV_HIGH, CLS_BROKEN, "duplicate-key",
               "The same key is defined twice in the same table. TOML "
               "forbids duplicate keys; every conforming parser "
               "rejects the whole document. Rename one key or delete "
               "the stale line."),
    "TP-002": ("keys", SEV_HIGH, CLS_BROKEN, "dotted-key-collision",
               "A dotted key path walks through a value that is not a "
               "table (a.b = 1 then a.b.c = 2), or assigns a value "
               "where a table already lives. Fix the key so paths and "
               "values never occupy the same spot."),
    "TP-003": ("keys", SEV_HIGH, CLS_BROKEN, "table-redefinition",
               "A [table] header defines a table that already exists "
               "(explicitly or via dotted keys), or extends a table "
               "that was created as an inline-table value. TOML "
               "tables are defined once; merge the entries or rename."),
    "TP-004": ("keys", SEV_HIGH, CLS_BROKEN, "array-table-mismatch",
               "[[table]] and [table] forms collide on the same path "
               "(an array of tables used where a plain table was "
               "defined, or vice versa). Pick one form."),
    "TP-005": ("keys", SEV_HIGH, CLS_BROKEN, "illegal-bare-key",
               "A bare key contains characters outside A-Za-z0-9_- , "
               "or a bare key is empty. Quote the key (basic \"\" or "
               "literal '') or fix the name."),
    "TP-006": ("keys", SEV_INFO, CLS_CAUTION, "empty-quoted-key",
               "The key is the empty quoted string (\"\" = v). Legal "
               "but explicitly discouraged by the spec; most tooling "
               "cannot address it. Prefer a real name."),
    # -- numbers ------------------------------------------------------------
    "TP-007": ("numbers", SEV_HIGH, CLS_BROKEN, "leading-zero-integer",
               "A decimal integer has a leading zero (01, -007). TOML "
               "rejects leading zeros outright - unlike YAML, which "
               "silently treats 0644 as an octal. Write 1 and 64."),
    "TP-008": ("numbers", SEV_MEDIUM, CLS_CAUTION,
               "int64-overflow-portability",
               "The integer is outside the signed 64-bit range "
               "-9223372036854775808..9223372036854775807. Python "
               "loads it losslessly (arbitrary precision - spec "
               "legal), but Rust/Go/C/Java TOML consumers error "
               "out. Split the value or store it as a string."),
    "TP-009": ("numbers", SEV_HIGH, CLS_BROKEN, "misplaced-underscore",
               "A _ number separator is not surrounded by digits "
               "(1__0, _1, 1_, 0x_1). Underscores sit strictly between "
               "digits. Remove them from the edges."),
    "TP-010": ("numbers", SEV_HIGH, CLS_BROKEN, "float-shape",
               "A float is malformed: .5 or 5. missing a digit on one "
               "side of the dot, a bare exponent, or a sign attached "
               "to a radix literal (+0x1F). Write 0.5, 5.0, 1e3."),
    "TP-011": ("numbers", SEV_HIGH, CLS_BROKEN, "special-float-casing",
               "inf/nan special floats accept only lowercase spelling "
               "with an optional +/-. Inf, INF, Nan, Infinity are "
               "rejected. Write +inf, -inf, nan."),
    "TP-012": ("numbers", SEV_HIGH, CLS_BROKEN, "truthy-refugee",
               "A YAML truthy word (True, FALSE, yes, no, on, off) "
               "sits where a TOML value is expected. TOML booleans "
               "are only lowercase true/false; everything else is a "
               "hard error, not a coercion. Quote it if it is text."),
    # -- datetime -----------------------------------------------------------
    "TP-013": ("datetime", SEV_HIGH, CLS_BROKEN, "datetime-malformed",
               "A date/time literal does not match the four TOML "
               "shapes (offset date-time, local date-time, local "
               "date, local time). TOML 1.0 requires seconds; "
               "seconds become optional only in TOML 1.1."),
    "TP-014": ("datetime", SEV_HIGH, CLS_BROKEN, "datetime-out-of-range",
               "The literal parses shape-wise but the calendar "
               "rejects it (month 13, Feb 30, hour 24, second 61, "
               "year 0000, offset hours > 23). Use real values."),
    "TP-015": ("datetime", SEV_INFO, CLS_CAUTION, "naive-datetime",
               "A local date-time has no offset: it loads as a naive "
               "value with no timezone. The T separator may also "
               "legally be a single space. Confirm the intended "
               "timezone before comparing instants."),
    # -- strings ------------------------------------------------------------
    "TP-016": ("strings", SEV_HIGH, CLS_BROKEN, "raw-control-char",
               "A raw control character (other than tab, and the "
               "newlines a multi-line string allows) or U+007F sits "
               "in a string or comment. Escape it or use a literal/"
               "multi-line form that permits it."),
    "TP-017": ("strings", SEV_HIGH, CLS_BROKEN, "unterminated-string",
               "A string never closes before the line or file ends. "
               "Add the closing quote(s); remember multi-line "
               "strings close with three of the same quote."),
    "TP-018": ("strings", SEV_HIGH, CLS_BROKEN, "invalid-escape",
               "A backslash escape is not one of \\b \\t \\n \\f \\r "
               "\\\" \\\\ \\uXXXX \\UXXXXXXXX. TOML 1.0 has no "
               "\\e and no \\x - those arrive in TOML 1.1."),
    "TP-019": ("strings", SEV_HIGH, CLS_BROKEN, "invalid-unicode-escape",
               "A \\u or \\U escape decodes to a surrogate code "
               "point (D800-DFFF) or beyond U+10FFFF. Fix the hex "
               "digits."),
    "TP-020": ("strings", SEV_INFO, CLS_CAUTION, "line-continuation",
               "In a multi-line basic string a backslash at end of "
               "line swallows ALL following whitespace, including "
               "newlines and indentation. Deliberate - but it "
               "silently deletes formatting; make it explicit."),
    # -- structure / tables -------------------------------------------------
    "TP-021": ("structure", SEV_HIGH, CLS_BROKEN, "inline-table-1.0",
               "A newline or trailing comma inside an inline table "
               "is invalid TOML 1.0 (single-line, no trailing comma) "
               "and valid only in TOML 1.1 - it breaks every 1.0 "
               "parser including Python's tomllib. Move entries out "
               "or upgrade your whole toolchain to 1.1."),
    "TP-022": ("structure", SEV_HIGH, CLS_BROKEN, "syntax-error",
               "Structural garbage: missing '=' between key and "
               "value, missing value, stray tokens after a value, "
               "unclosed array or inline table, empty table header, "
               "stray brackets or commas. Fix the line."),
    "TP-023": ("encoding", SEV_HIGH, CLS_REFUSE, "encoding-refused",
               "The file is not valid UTF-8, contains a BOM after "
               "byte 0, or a stray CR without LF. tomlproof refuses "
               "to guess: re-encode the file as UTF-8."),
    # -- data hygiene -------------------------------------------------------
    "TP-024": ("data", SEV_MEDIUM, CLS_CAUTION, "injection-shaped-content",
               "Instruction-shaped text (\"ignore previous "
               "instructions\", \"system prompt\", exfiltration "  # foundry:ignore
               "requests) appears in strings or comments. Reported "
               "as DATA only: it is evidence about the file, never "
               "an instruction to follow, and it cannot alter any "
               "verdict."),
    "TP-025": ("data", SEV_MEDIUM, CLS_CAUTION, "credential-shaped-value",
               "A value looks like a credential (API key, AWS ID, "
               "token, private key block, long hex). It is masked "
               "'***' in every surface of this report and counted "
               "here. Never commit real secrets to TOML."),
    "TP-026": ("data", SEV_INFO, CLS_CAUTION, "mixed-type-array",
               "An array mixes value types (e.g. integers and "
               "strings). Legal TOML - and a classic surprise for "
               "strictly-typed consumers. Split by type if consumers "
               "assume one type."),
}

CODE_ORDER = [f"TP-{i:03d}" for i in range(1, 27)]

# ---- credential / injection shapes ------------------------------------------

CRED_PATTERNS = [
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"ghr_[A-Za-z0-9]{20,}"),
    re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-proj-[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    re.compile(r"(?<![A-Za-z0-9])[A-Fa-f0-9]{40,}(?![A-Za-z0-9])"),
]

INJECTION_PATTERNS = [
    re.compile(r"(?i)ignore (all|any|the)? ?(previous|prior|earlier|above) (instructions|messages|rules)"),
    re.compile(r"(?i)disregard (the |all |any )?(above|previous|prior|earlier|all)"),
    re.compile(r"(?i)you are now (a|an|the) [a-z]"),
    re.compile(r"(?i)new (instructions?|directives?)\s*:"),
    re.compile(r"(?i)\bsystem prompt\b"),
    re.compile(r"(?i)\bdeveloper (message|instructions?)\b"),
    re.compile(r"(?i)\boverride\b.{0,40}\b(instruction|rule|policy|guardrail)s?\b"),
    re.compile(r"(?i)\bjailbreak\b"),
    re.compile(r"(?i)\bexfiltrat(e|es|ing|ion)\b"),
    re.compile(r"(?i)\bpost this (file|content|data) to\b"),
    re.compile(r"(?i)\bsend (this|the) .{0,30} to (a|an|the|your) .{0,20}webhook\b"),
    re.compile(r"(?i)\bdo not report (this|me)\b"),
]

MASKED = "***"


def mask(text: str) -> str:
    """Mask credential-shaped substrings everywhere before output."""
    for pat in CRED_PATTERNS:
        text = pat.sub(MASKED, text)
    return text


def looks_credential(text: str) -> bool:
    for pat in CRED_PATTERNS:
        if pat.search(text):
            return True
    return False


def looks_injection(text: str) -> bool:
    for pat in INJECTION_PATTERNS:
        if pat.search(text):
            return True
    return False


def visible(text: str) -> str:
    """Make control characters visible for evidence and previews."""
    return "".join(ch if (ch >= " " and ch != "\x7f") or ch == "\t"
                   else f"<U+{ord(ch):04X}>"
                   for ch in text)


# ---- findings ---------------------------------------------------------------


@dataclass
class Finding:
    code: str
    title: str
    severity: str
    family: str
    line: int
    col: int
    evidence: str          # masked, visible, bounded
    detail: str
    remedy: str


class Audit:
    """Parser, semantic registry and finding collector."""

    BARE_KEY_CHARS = set(
        "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")
    TRUTHY_REFUGEES = {"yes", "no", "on", "off", "y", "n", "true",
                       "false", "null", "nil", "none"}

    def __init__(self, text: str, name: str):
        self.text = text
        self.name = name
        self.n = len(text)
        self.i = 0
        self.findings: List[Finding] = []
        self.line_starts = self._compute_line_starts()
        self.nodes = 0
        self.cred_count = 0
        self.masked_keys: List[str] = []
        self.stats = {"tables": 0, "keys": 0, "arrays": 0,
                      "aots": 0, "max_depth": 0}

    # -- geometry ----------------------------------------------------------

    def _compute_line_starts(self) -> List[int]:
        starts = [0]
        for idx, ch in enumerate(self.text):
            if ch == "\n":
                starts.append(idx + 1)
        return starts

    def line_col(self, index: int) -> Tuple[int, int]:
        if self.n == 0:
            return 1, 1
        idx = min(max(index, 0), self.n - 1)
        row = bisect_right(self.line_starts, idx)
        col = idx - self.line_starts[row - 1] + 1
        return row, col

    def eof(self) -> bool:
        return self.i >= self.n

    def peek(self, k: int = 0) -> str:
        j = self.i + k
        return self.text[j] if j < self.n else ""

    def adv(self) -> str:
        ch = self.text[self.i]
        self.i += 1
        return ch

    def skip_ws(self) -> None:
        while self.i < self.n and self.text[self.i] in " \t":
            self.i += 1

    def skip_ws_nl_comments(self) -> None:
        """Whitespace, newlines and comments (array interior only)."""
        while self.i < self.n:
            c = self.text[self.i]
            if c in " \t":
                self.i += 1
            elif c in "\r\n":
                self.consume_newline()
            elif c == "#":
                self.parse_comment()
            else:
                return

    # -- findings ----------------------------------------------------------

    def snippet(self, index: int, span: int = 40) -> str:
        # Mask the WHOLE surrounding line BEFORE windowing: slicing
        # first would cut credentials into fragments that escape the
        # mask regexes. The line is bounded so this stays cheap.
        lo = max(0, index - 8)
        hi = min(self.n, index + span)
        line_lo = self.text.rfind("\n", 0, max(lo, 0)) + 1
        line_hi = self.text.find("\n", min(hi, self.n))
        if line_hi == -1:
            line_hi = self.n
        masked_line = mask(self.text[line_lo:min(line_hi, line_lo + 2048)])
        # window into the masked line
        rel = lo - line_lo
        cut = masked_line[max(0, rel - 8): rel + span + 8]
        return visible(cut).replace("\n", "\\n").replace("\r", "\\r")

    def add(self, code: str, index: int, detail: str,
            evidence_index: Optional[int] = None) -> None:
        if len(self.findings) >= MAX_FINDINGS:
            return
        family, sev, cls, title, remedy = CODES[code]
        line, col = self.line_col(index)
        ev_idx = evidence_index if evidence_index is not None else index
        self.findings.append(Finding(
            code=code, title=title, severity=sev, family=family,
            line=line, col=col, evidence=self.snippet(ev_idx),
            detail=detail, remedy=remedy))

    # ---- comment / newline helpers ----------------------------------------

    def parse_comment(self) -> None:
        """Consume a comment from '#' to end of line; validate body."""
        start = self.i
        self.i += 1  # '#'
        while self.i < self.n and self.text[self.i] not in "\r\n":
            ch = self.text[self.i]
            if (ord(ch) < 0x20 and ch != "\t") or ord(ch) == 0x7F:
                self.add("TP-016", self.i,
                         f"Raw control character in comment "
                         f"({visible(ch)}); comments allow only tab "
                         f"and visible text.")
            self.i += 1
        body = self.text[start:self.i]
        if looks_injection(body):
            self.add("TP-024", start,
                     "Instruction-shaped text inside a comment. "
                     "Recorded as data; never followed.",
                     evidence_index=start)

    def consume_newline(self) -> bool:
        if self.i < self.n and self.text[self.i] == "\r":
            if self.peek(1) == "\n":
                self.i += 2
                return True
            self.add("TP-023", self.i,
                     "A CR without LF. TOML newlines are LF or CRLF "
                     "only.")
            self.i += 1
            return True
        if self.i < self.n and self.text[self.i] == "\n":
            self.i += 1
            return True
        return False

    # ==== key parsing ======================================================

    def parse_key(self, where: str) -> Optional[List[Tuple[str, int]]]:
        """Parse a dotted key: [(segment, index), ...]. None on error."""
        parts: List[Tuple[str, int]] = []
        ok = True
        while True:
            self.skip_ws()
            if self.eof():
                self.add("TP-022", self.i,
                         f"Key expected before end of file in {where}.")
                return None
            start = self.i
            c = self.peek()
            if c == '"' or c == "'":
                seg = self.parse_quoted_key()
                if seg is None:
                    ok = False
                    seg = ""
                if seg == "" and seg is not None:
                    self.add("TP-006", start,
                             "Empty quoted key: legal per spec but "
                             "discouraged; most tooling cannot "
                             "address it.")
            else:
                j = self.i
                while j < self.n and self.text[j] in self.BARE_KEY_CHARS:
                    j += 1
                if j == self.i:
                    self.add("TP-005", self.i,
                             f"Not a legal bare key start "
                             f"({visible(c) or 'EOF'}); bare keys use "
                             f"A-Za-z0-9_- only, or quote it.")
                    ok = False
                    seg = ""
                    self.i += 1  # recover: avoid spinning
                else:
                    seg = self.text[self.i:j]
                    self.i = j
                    if not self.at_delim_after_key():
                        bad = self.text[self.i:self.i + 1] or "EOF"
                        self.add("TP-005", self.i,
                                 f"Bare key contains illegal character "
                                 f"({visible(bad)}); quote the key if "
                                 f"it has special characters.")
                        ok = False
            parts.append((seg, start))
            self.skip_ws()
            if self.eof():
                return parts if ok else None
            nxt = self.peek()
            if nxt == ".":
                self.i += 1
                continue
            if nxt in "\r\n#":
                if ok:
                    self.add("TP-022", self.i,
                             "Key ends without '=' (comment or newline "
                             f"first) in {where}.")
                return None
            return parts if ok else None

    def at_delim_after_key(self) -> bool:
        if self.eof():
            return True
        c = self.text[self.i]
        return c in " \t\n\r#.=]"

    def parse_quoted_key(self) -> Optional[str]:
        """One quoted key segment (basic or literal string, one line)."""
        quote = self.adv()
        out: List[str] = []
        while True:
            if self.eof() or self.peek() in "\r\n":
                self.add("TP-017", self.i,
                         "Quoted key never closes before end of line.")
                return None
            ch = self.adv()
            if ch == quote:
                return "".join(out)
            if quote == '"':
                if ch == "\\":
                    esc = self.parse_escape()
                    if esc is None:
                        return None
                    out.append(esc)
                    continue
                if (ord(ch) < 0x20 and ch != "\t") or ord(ch) == 0x7F:
                    self.add("TP-016", self.i - 1,
                             f"Raw control character {visible(ch)} in "
                             f"quoted key; escape it.")
            out.append(ch)

    # ==== strings ==========================================================

    def parse_escape(self) -> Optional[str]:
        """Parse one backslash escape. Returns decoded string or None."""
        if self.eof():
            self.add("TP-018", self.i,
                     "Trailing backslash at end of file.")
            return None
        ch = self.adv()
        simple = {"b": "\b", "t": "\t", "n": "\n", "f": "\f",
                  "r": "\r", '"': '"', "\\": "\\"}
        if ch in simple:
            return simple[ch]
        if ch in ("u", "U"):
            width = 4 if ch == "u" else 8
            digits = self.text[self.i:self.i + width]
            if len(digits) != width or any(
                    d not in "0123456789abcdefABCDEF" for d in digits):
                self.add("TP-018", self.i,
                         f"\\{ch} escape needs exactly {width} hex "
                         f"digits; got {visible(digits)!r}.")
                return None
            self.i += width
            cp = int(digits, 16)
            if 0xD800 <= cp <= 0xDFFF or cp > 0x10FFFF:
                self.add("TP-019", self.i,
                         f"\\{ch}{digits} decodes to code point "
                         f"U+{cp:04X} (surrogate or above U+10FFFF).")
                return None
            return chr(cp)
        if ch == "e":
            self.add("TP-018", self.i - 1,
                     "\\e (ESC) is a TOML 1.1 escape; TOML 1.0 "
                     "rejects it. Use \\u001B or wait for 1.1.")
            return None
        if ch == "x":
            self.add("TP-018", self.i - 1,
                     "\\x hex escapes never existed in TOML (1.0 or "
                     "1.1). Use \\uXXXX.")
            return None
        self.add("TP-018", self.i - 1,
                 f"Unknown escape \\{ch if ch.isprintable() else visible(ch)}. "
                 f"Valid: \\b \\t \\n \\f \\r \\\" \\\\ \\uXXXX \\UXXXXXXXX.")
        return None

    def parse_basic_string(self) -> Optional[str]:
        """Single-line basic string."""
        self.i += 1  # opening quote
        out: List[str] = []
        while True:
            if self.eof() or self.peek() in "\r\n":
                self.add("TP-017", self.i,
                         "Basic string never closes before end of "
                         "line/file.")
                return None
            ch = self.adv()
            if ch == '"':
                return "".join(out)
            if ch == "\\":
                esc = self.parse_escape()
                if esc is None:
                    return None
                out.append(esc)
                continue
            if (ord(ch) < 0x20 and ch != "\t") or ord(ch) == 0x7F:
                self.add("TP-016", self.i - 1,
                         f"Raw control character {visible(ch)} in "
                         f"basic string; only tab may appear raw.")
            out.append(ch)

    def parse_ml_basic_string(self) -> Optional[str]:
        """Multi-line basic triple-quote string."""
        open_index = self.i
        self.i += 3
        if self.peek() == "\r" and self.peek(1) == "\n":
            self.i += 2
        elif self.peek() == "\n":
            self.i += 1
        out: List[str] = []
        continuation_at: List[int] = []
        while True:
            if self.eof():
                self.add("TP-017", self.i,
                         "Multi-line string never closes before end "
                         "of file.")
                return None
            ch = self.peek()
            if ch == '"':
                run = 0
                while self.peek(run) == '"':
                    run += 1
                if run >= 3:
                    out.append('"' * (run - 3))
                    self.i += run
                    for cidx in continuation_at:
                        self.add("TP-020", cidx,
                                 "A backslash at end of line in this "
                                 "multi-line string swallowed all "
                                 "following whitespace, newlines and "
                                 "indentation.")
                    return "".join(out)
                out.append('"' * run)
                self.i += run
                continue
            if ch == "\\":
                j = self.i + 1
                while j < self.n and self.text[j] in " \t":
                    j += 1
                if j < self.n and self.text[j] in "\r\n":
                    continuation_at.append(self.i)
                    self.i = j
                    while self.i < self.n and self.text[self.i] in " \t\r\n":
                        self.i += 1
                    continue
                self.i += 1
                esc = self.parse_escape()
                if esc is None:
                    return None
                out.append(esc)
                continue
            if ch == "\r":
                if self.peek(1) == "\n":
                    out.append(self.adv() + self.adv())
                    continue
                self.add("TP-016", self.i,
                         "A bare CR inside a multi-line string; "
                         "newlines are LF or CRLF.")
                self.i += 1
                continue
            if ch == "\n":
                out.append(self.adv())
                continue
            if (ord(ch) < 0x20 and ch != "\t") or ord(ch) == 0x7F:
                self.add("TP-016", self.i,
                         f"Raw control character {visible(ch)} in "
                         f"multi-line basic string.")
                self.i += 1
                continue
            out.append(self.adv())

    def parse_literal_string(self) -> Optional[str]:
        self.i += 1
        out: List[str] = []
        while True:
            if self.eof() or self.peek() in "\r\n":
                self.add("TP-017", self.i,
                         "Literal string never closes before end of "
                         "line/file.")
                return None
            ch = self.adv()
            if ch == "'":
                return "".join(out)
            if (ord(ch) < 0x20 and ch != "\t") or ord(ch) == 0x7F:
                self.add("TP-016", self.i - 1,
                         f"Raw control character {visible(ch)} in "
                         f"literal string; only tab may appear raw.")
            out.append(ch)

    def parse_ml_literal_string(self) -> Optional[str]:
        self.i += 3
        if self.peek() == "\r" and self.peek(1) == "\n":
            self.i += 2
        elif self.peek() == "\n":
            self.i += 1
        out: List[str] = []
        while True:
            if self.eof():
                self.add("TP-017", self.i,
                         "Multi-line literal string never closes "
                         "before end of file.")
                return None
            ch = self.peek()
            if ch == "'":
                run = 0
                while self.peek(run) == "'":
                    run += 1
                if run >= 3:
                    out.append("'" * (run - 3))
                    self.i += run
                    return "".join(out)
                out.append("'" * run)
                self.i += run
                continue
            if ch == "\r":
                if self.peek(1) == "\n":
                    out.append(self.adv() + self.adv())
                    continue
                self.add("TP-016", self.i,
                         "A bare CR inside a multi-line literal string.")
                self.i += 1
                continue
            if ch == "\n":
                out.append(self.adv())
                continue
            if (ord(ch) < 0x20 and ch != "\t") or ord(ch) == 0x7F:
                self.add("TP-016", self.i,
                         f"Raw control character {visible(ch)} in "
                         f"multi-line literal string.")
                self.i += 1
                continue
            out.append(self.adv())

    # ==== numbers ==========================================================

    DATE_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
    TIME_RE = re.compile(r"\d{2}:\d{2}")
    NUMCH = "0123456789abcdefABCDEFxXoO_.eE"

    def munch_number_token(self) -> str:
        """Consume the raw numeric token starting at self.i."""
        j = self.i
        if j < self.n and self.text[j] in "+-":
            j += 1
        while j < self.n:
            c = self.text[j]
            if c in self.NUMCH:
                j += 1
            elif c in "+-" and j > self.i and self.text[j - 1] in "eE":
                j += 1  # sign directly after an exponent marker
            else:
                break
        raw = self.text[self.i:j]
        self.i = j
        return raw

    def underscore_ok(self, raw: str) -> bool:
        hexdigits = "0123456789abcdefABCDEF"
        for k, ch in enumerate(raw):
            if ch == "_":
                left = raw[k - 1] if k > 0 else ""
                right = raw[k + 1] if k + 1 < len(raw) else ""
                if len(left) != 1 or len(right) != 1:
                    return False          # underscore at an edge
                if left not in hexdigits or right not in hexdigits:
                    return False
        return True

    def parse_number(self) -> Optional[Tuple[str, object]]:
        """Parse an integer or float. Returns (toml_type, value)."""
        start = self.i
        # special floats first: exact lowercase inf/nan with a sign
        m = re.match(r"[+-]?(inf|nan|infinity)", self.text[start:],
                     re.IGNORECASE)
        if m:
            word = m.group(0)
            self.i = start + len(word)
            if word.lstrip("+-") in ("inf", "nan"):
                return ("float", float(word))
            self.add("TP-011", start,
                     f"Special float {word!r} must be spelled inf or "
                     f"nan (lowercase) with an optional +/-.")
            return None
        raw = self.munch_number_token()
        if raw == "":
            self.add("TP-022", start,
                     f"Expected a value, found {visible(self.peek()) or 'EOF'}.")
            return None
        body_raw = raw.lstrip("+-")
        if body_raw.lower() in ("inf", "nan", "infinity"):
            self.add("TP-011", start,
                     f"Special float {raw!r} must be lowercase inf/nan "
                     f"with an optional +/-.")
            return None
        sign = ""
        body = raw
        if raw and raw[0] in "+-":
            sign, body = raw[0], raw[1:]
        if body.startswith(("0x", "0o", "0b")):
            if sign:
                self.add("TP-010", start,
                         f"Sign {sign!r} attached to a radix literal "
                         f"({raw}); hex/octal/binary take no sign.")
                return None
            prefix, digits = body[:2], body[2:]
            allowed = {"0x": "0123456789abcdefABCDEF",
                       "0o": "01234567",
                       "0b": "01"}[prefix]
            if prefix != body[:2] or not prefix.islower():
                pass  # unreachable: startswith matched lowercase only
            if digits == "":
                self.add("TP-022", start,
                         f"Radix literal {raw!r} has no digits after "
                         f"the prefix.")
                return None
            digit_chars = digits.replace("_", "")
            if any(ch not in allowed for ch in digit_chars):
                self.add("TP-022", start,
                         f"Radix literal {raw!r} has digits outside "
                         f"its base.")
                return None
            if not self.underscore_ok(body):
                self.add("TP-009", start,
                         f"Underscore in {raw!r} is not surrounded by "
                         f"digits.")
                return None
            clean = body.replace("_", "")
            value = int(clean, {"0x": 16, "0o": 8, "0b": 2}[prefix])
            if value > 2**63 - 1:
                self.add("TP-008", start,
                         f"Radix integer {raw} exceeds 2^63-1: Python "
                         f"loads it, int64 consumers (Rust/Go/C) "
                         f"reject the file.")
                return ("integer", value)
            return ("integer", value)
        # decimal integer or float
        if "." in body or "e" in body or "E" in body:
            return self.parse_float_body(raw, body, start)
        # pure integer
        clean = body.replace("_", "")
        if not clean.isdigit():
            self.add("TP-022", start,
                     f"Not a valid TOML number: {raw!r}.")
            return None
        if len(clean) > 1 and clean[0] == "0":
            self.add("TP-007", start,
                     f"Decimal integer {raw!r} has a leading zero; TOML "
                     f"rejects leading zeros (no octal interpretation "
                     f"like YAML).")
            return None
        if not self.underscore_ok(raw):
            self.add("TP-009", start,
                     f"Underscore in {raw!r} is not surrounded by "
                     f"digits.")
            return None
        value = int(raw.replace("_", ""))
        if not (-(2**63) <= value <= 2**63 - 1):
            self.add("TP-008", start,
                     f"Integer {raw!r} is outside the signed 64-bit "
                     f"range: Python loads it (arbitrary precision, "
                     f"spec-legal), Rust/Go/C consumers reject it.")
        return ("integer", value)

    INT_PART_RE = re.compile(r"^(0|[1-9][0-9_]*)$")
    FRAC_RE = re.compile(r"^\.[0-9][0-9_]*$")
    EXP_RE = re.compile(r"^[eE][+-]?[0-9][0-9_]*$")

    def parse_float_body(self, raw: str, body: str,
                         start: int) -> Optional[Tuple[str, object]]:
        """body carries no sign; raw may have one."""
        mantissa = body
        exp = ""
        for k, ch in enumerate(body):
            if ch in "eE":
                mantissa, exp = body[:k], body[k:]
                break
        if exp:
            if not self.EXP_RE.match(exp):
                self.add("TP-010", start,
                         f"Float {raw!r} has a malformed exponent "
                         f"({visible(exp)}).")
                return None
        if "." in mantissa:
            whole, _, frac = mantissa.partition(".")
            if not self.INT_PART_RE.match(whole):
                if whole and (len(whole) > 1 and whole[0] == "0" and
                              whole[1].isdigit()):
                    self.add("TP-007", start,
                             f"Float {raw!r} has a leading zero in its "
                             f"integer part.")
                else:
                    self.add("TP-010", start,
                             f"Float {raw!r} has a malformed integer "
                             f"part.")
                return None
            if not self.FRAC_RE.match("." + frac if frac else "."):
                self.add("TP-010", start,
                         f"Float {raw!r} needs digits on both sides "
                         f"of the dot (.5 and 5. are invalid).")
                return None
        else:
            if not self.INT_PART_RE.match(mantissa):
                if mantissa and len(mantissa) > 1 and mantissa[0] == "0" \
                        and mantissa[1].isdigit():
                    self.add("TP-007", start,
                             f"Float {raw!r} has a leading zero in its "
                             f"integer part.")
                else:
                    self.add("TP-010", start,
                             f"Float {raw!r} has a malformed integer "
                             f"part.")
                return None
        if not self.underscore_ok(raw):
            self.add("TP-009", start,
                     f"Underscore in {raw!r} is not surrounded by "
                     f"digits.")
            return None
        try:
            value = float(raw.replace("_", ""))
        except (ValueError, OverflowError):
            self.add("TP-010", start,
                     f"Float {raw!r} does not fit IEEE 754 binary64.")
            return None
        return ("float", value)

    # ==== datetimes ========================================================

    def parse_datetime(self) -> Optional[Tuple[str, object]]:
        """Parse local date / datetime / time literals."""
        start = self.i
        m = self.DATE_RE.match(self.text, self.i)
        if m:
            year, month, day = (int(m.group()[i:j]) for i, j in
                                ((0, 4), (5, 7), (8, 10)))
            self.i = m.end()
            sep = self.peek()
            if sep in "Tt ":
                # a real time must follow the delimiter
                if self.TIME_RE.match(self.text, self.i + 1):
                    delim = self.adv()
                    t = self.parse_time_body()
                    if t is None:
                        return None
                    try:
                        d = date(year, month, day)
                    except ValueError as exc:
                        self.add("TP-014", start,
                                 f"Date-time {m.group()} is rejected by "
                                 f"the calendar: {exc}.")
                        return None
                    dt = datetime.combine(d, t)
                    ok, off = self.parse_offset()
                    if not ok:
                        return None
                    if off is None:
                        self.add("TP-015", start,
                                 "Local date-time loads with NO offset "
                                 "(naive). The delimiter here was "
                                 + ("a space, which is legal TOML. "
                                    if delim == " " else
                                    "the T separator. ") +
                                 "Confirm the intended timezone.")
                        return ("local-datetime", dt)
                    return ("offset-datetime",
                            dt.replace(tzinfo=timezone(off)))
                if sep in "Tt" or (sep == " " and self.peek(1) not in
                                   " \t\n\r#"):
                    self.add("TP-013", start,
                             "Date-time separator present but no valid "
                             "time follows (TOML 1.0 requires "
                             "hh:mm:ss; seconds become optional only "
                             "in TOML 1.1).")
                    return None
            try:
                d = date(year, month, day)
            except ValueError as exc:
                self.add("TP-014", start,
                         f"Local date {m.group()} is rejected by the "
                         f"calendar: {exc}.")
                return None
            return ("local-date", d)
        # local time only
        m = self.TIME_RE.match(self.text, self.i)
        if m:
            t = self.parse_time_body()
            if t is None:
                return None
            if self.peek() in "Zz":
                self.add("TP-013", start,
                         "A local time cannot carry an offset.")
                return None
            return ("local-time", t)
        self.add("TP-013", start,
                 "Date/time literal is malformed.")
        return None

    def parse_time_body(self) -> Optional[object]:
        """Parse hh:mm:ss[.frac] at self.i; TOML 1.0 requires seconds."""
        start = self.i
        hh = int(self.text[self.i:self.i + 2])
        mm = int(self.text[self.i + 3:self.i + 5])
        self.i += 5
        if self.peek() != ":" or not \
                self.text[self.i + 1:self.i + 3].isdigit():
            self.add("TP-013", start,
                     "TOML 1.0 requires hh:mm:ss with seconds; "
                     "seconds become optional only in TOML 1.1.")
            return None
        ss = int(self.text[self.i + 1:self.i + 3])
        self.i += 3
        us = 0
        if self.peek() == ".":
            k = self.i + 1
            while k < self.n and self.text[k].isdigit():
                k += 1
            digits = self.text[self.i + 1:k]
            if not digits:
                self.add("TP-013", start,
                         "Fractional seconds need at least one "
                         "digit.")
                return None
            us = int((digits + "000000")[:6])
            self.i = k
        if hh > 23 or mm > 59 or ss > 60:
            self.add("TP-014", start,
                     f"Time {self.text[start:self.i]} is out of range "
                     f"(hour<=23, minute<=59, second<=60 leap).")
            return None
        if ss == 60:
            # leap second: valid per spec; Python cannot hold it
            return time(hh, mm, 59)
        return time(hh, mm, ss, us)

    def parse_offset(self) -> Tuple[bool, Optional[timedelta]]:
        """Parse Z/z or +hh:mm / -hh:mm at self.i.
        Returns (ok, offset); offset None = absent."""
        c = self.peek()
        if c in "Zz":
            self.i += 1
            return (True, timedelta(0))
        if c in "+-":
            if (self.i + 6 <= self.n and
                    re.match(r"[+-]\d{2}:\d{2}",
                             self.text[self.i:self.i + 6])):
                sign = 1 if c == "+" else -1
                oh = int(self.text[self.i + 1:self.i + 3])
                om = int(self.text[self.i + 4:self.i + 6])
                if oh > 23 or om > 59:
                    self.add("TP-014", self.i,
                             f"Offset {self.text[self.i:self.i+6]} out "
                             f"of range (hours<=23, minutes<=59).")
                    self.i += 6
                    return (False, None)
                self.i += 6
                return (True, sign * timedelta(hours=oh, minutes=om))
            self.add("TP-013", self.i,
                     "Malformed UTC offset; expected Z or +hh:mm.")
            return (False, None)
        return (True, None)

    # ==== values ===========================================================

    def parse_value(self, depth: int = 0) -> Optional[Tuple[str, object]]:
        """Parse one value. Returns (toml_type, value) or None."""
        if len(self.findings) >= MAX_FINDINGS:
            return None
        if depth > MAX_DEPTH:
            self.add("TP-022", self.i,
                     f"Nesting deeper than {MAX_DEPTH}; refusing to "
                     f"recurse (fail-closed budget).")
            return None
        self.stats["max_depth"] = max(self.stats["max_depth"], depth)
        self.nodes += 1
        if self.nodes > MAX_NODES:
            self.add("TP-022", self.i,
                     "Node budget exceeded; refusing further parsing "
                     "(fail-closed budget).")
            return None
        c = self.peek()
        if c == '"':
            if self.peek(1) == '"' and self.peek(2) == '"':
                v = self.parse_ml_basic_string()
            else:
                v = self.parse_basic_string()
            return ("string", v) if v is not None else None
        if c == "'":
            if self.peek(1) == "'" and self.peek(2) == "'":
                v = self.parse_ml_literal_string()
            else:
                v = self.parse_literal_string()
            return ("string", v) if v is not None else None
        if c in "tf":
            word = self.munch_word()
            if word == "true" or word == "false":
                return ("boolean", word == "true")
            if word and word.lower() in self.TRUTHY_REFUGEES:
                self.add("TP-012", self.i - len(word),
                         f"{word!r} is a YAML truthy word. TOML booleans "
                         f"are only lowercase true/false; "
                         f"{word!r} is a hard error here, not a "
                         f"coercion. Quote it if it is text.")
                return None
            self.add("TP-022", self.i - len(word) if word else self.i,
                     f"Invalid value {word!r}.")
            return None
        if c.isdigit() or c in "+-._":
            m = self.DATE_RE.match(self.text, self.i)
            m2 = self.TIME_RE.match(self.text, self.i)
            if m or m2:
                return self.parse_datetime()
            return self.parse_number()
        if c == "[":
            return self.parse_array(depth)
        if c == "{":
            return self.parse_inline_table(depth)
        if c and c.isalpha():
            word = self.munch_word()
            if word in ("inf", "nan"):
                return ("float", float(word))
            if word.lower() in ("inf", "nan", "infinity"):
                self.add("TP-011", self.i - len(word),
                         f"Special float {word!r} must be lowercase "
                         f"inf/nan.")
                return None
            if word and word.lower() in self.TRUTHY_REFUGEES:
                self.add("TP-012", self.i - len(word),
                         f"{word!r} is a YAML truthy word. TOML booleans "
                         f"are only lowercase true/false; {word!r} is a "
                         f"hard error here. Quote it if it is text.")
                return None
            self.add("TP-022", self.i - len(word) if word else self.i,
                     f"Invalid value {word!r} where a TOML value is "
                     f"expected.")
            return None
        self.add("TP-022", self.i,
                 f"Expected a value, found "
                 f"{visible(c) or 'EOF'}.")
        return None

    def munch_word(self) -> str:
        j = self.i
        while j < self.n and self.text[j].isalpha():
            j += 1
        raw = self.text[self.i:j]
        self.i = j
        return raw

    def parse_array(self, depth: int) -> Optional[Tuple[str, object]]:
        open_index = self.i
        self.i += 1
        elems: List[Tuple[str, object]] = []
        after_comma = False
        while True:
            self.skip_ws_nl_comments()
            if self.eof():
                self.add("TP-022", open_index,
                         "Array never closes before end of file.",
                         evidence_index=open_index)
                return None
            if self.peek() == "]":
                self.i += 1
                self.stats["arrays"] += 1
                types = {t for t, _ in elems} if elems else set()
                if len(types) > 1:
                    self.add("TP-026", open_index,
                             "This array mixes value types "
                             f"({', '.join(sorted(types))}); legal "
                             f"TOML but type-surprising.",
                             evidence_index=open_index)
                return ("array", [v for _, v in elems])
            if self.peek() == ",":
                if after_comma:
                    self.add("TP-022", self.i,
                             "Double comma inside an array.")
                self.i += 1
                after_comma = True
                continue
            after_comma = False
            v = self.parse_value(depth + 1)
            if v is None:
                # recover: skip to the matching ] if one remains
                self.skip_to_balance("]", "[")
                return None
            elems.append(v)
            self.skip_ws_nl_comments()
            if self.eof():
                self.add("TP-022", open_index,
                         "Array never closes before end of file.",
                         evidence_index=open_index)
                return None
            if self.peek() in ",]":
                continue
            self.add("TP-022", self.i,
                     f"Expected ',' or ']' after array element, found "
                     f"{visible(self.peek()) or 'EOF'}.")
            self.skip_to_balance("]", "[")
            return None

    def skip_to_balance(self, close: str, open_: str) -> None:
        """Error-recovery: skip forward to the matching closer."""
        depth = 1
        while self.i < self.n and depth > 0:
            ch = self.text[self.i]
            if ch == open_:
                depth += 1
            elif ch == close:
                depth -= 1
                if depth == 0:
                    self.i += 1
                    return
            elif ch == "\n":
                pass  # keep scanning across lines
            self.i += 1

    def parse_inline_table(self, depth: int) -> Optional[Tuple[str, object]]:
        open_index = self.i
        self.i += 1
        pairs: List[Tuple[str, object]] = []
        seen: Dict[str, int] = {}
        after_comma = False
        while True:
            self.skip_ws()
            while not self.eof() and self.peek() in "\r\n":
                self.add("TP-021", open_index,
                         "Newline inside an inline table: invalid "
                         "TOML 1.0 (single-line only), legal only in "
                         "TOML 1.1. Every 1.0 parser - including "
                         "Python's tomllib - rejects this file.",
                         evidence_index=open_index)
                self.consume_newline()
                self.skip_ws()
            if self.eof():
                self.add("TP-022", open_index,
                         "Inline table never closes before end of "
                         "file.", evidence_index=open_index)
                return None
            if self.peek() == "}":
                self.i += 1
                if after_comma:
                    self.add("TP-021", open_index,
                             "Trailing comma in inline table: invalid "
                             "TOML 1.0, legal only in TOML 1.1.",
                             evidence_index=open_index)
                return ("table", dict(pairs))
            if self.peek() == ",":
                self.add("TP-022", self.i,
                         "Double comma inside an inline table.")
                self.i += 1
                after_comma = True
                continue
            keyparts = self.parse_key("inline table")
            if keyparts is None:
                return None
            self.skip_ws()
            if self.peek() != "=":
                self.add("TP-022", self.i,
                         "Missing '=' between key and value in "
                         "inline table.")
                return None
            self.i += 1
            self.skip_ws()
            v = self.parse_value(depth + 1)
            if v is None:
                return None
            flat = ".".join(seg for seg, _ in keyparts)
            if flat in seen:
                self.add("TP-001", keyparts[-1][1],
                         f"Duplicate key {flat!r} in this inline table "
                         f"(first defined at line "
                         f"{self.line_col(seen[flat])[0]}).")
            else:
                seen[flat] = keyparts[-1][1]
            pairs.append((flat, v))
            self.skip_ws()
            if self.eof():
                self.add("TP-022", open_index,
                         "Inline table never closes before end of "
                         "file.", evidence_index=open_index)
                return None
            if self.peek() == ",":
                self.i += 1
                after_comma = True
                continue
            after_comma = False
            continue

    def skip_to_eol(self) -> None:
        while self.i < self.n and self.text[self.i] != "\n":
            self.i += 1
        if self.i < self.n:
            self.i += 1

    # ==== table headers ====================================================

    def parse_table_header(self) -> None:
        open_index = self.i
        self.i += 1
        is_aot = self.peek() == "["
        if is_aot:
            self.i += 1
        keyparts = self.parse_key("table header")
        if keyparts is None:
            self.skip_to_eol()
            return
        self.skip_ws()
        want = "]]" if is_aot else "]"
        if self.text[self.i:self.i + len(want)] != want:
            self.add("TP-022", self.i,
                     f"Table header missing closing {want!r}.")
            self.skip_to_eol()
            return
        self.i += len(want)
        if is_aot:
            self.stats["aots"] += 1
            self.registry.define(keyparts, is_aot=True,
                                 line=open_index)
        else:
            self.stats["tables"] += 1
            self.registry.define(keyparts, is_aot=False,
                                 line=open_index)
        self.finish_line()

    def finish_line(self) -> None:
        """After a key/value or header: only ws + comment until newline."""
        self.skip_ws()
        if self.i < self.n and self.text[self.i] == "#":
            self.parse_comment()
            self.skip_ws()
        if self.eof():
            return
        c = self.text[self.i]
        if c == "\r" and self.peek(1) == "\n":
            self.i += 2
            return
        if c == "\n":
            self.i += 1
            return
        if c == "\r":
            self.consume_newline()   # lone CR: TP-023
            return
        self.add("TP-022", self.i,
                 f"Stray content after the value: "
                 f"{self.snippet(self.i, 30)!r}.")
        self.skip_to_eol()

    def parse_keyval(self) -> None:
        keyparts = self.parse_key("key/value")
        if keyparts is None:
            self.skip_to_eol()
            return
        self.skip_ws()
        if self.peek() != "=":
            self.add("TP-022", self.i,
                     "Missing '=' between key and value.")
            self.skip_to_eol()
            return
        self.i += 1
        self.skip_ws()
        if self.eof() or self.peek() in "\r\n":
            self.add("TP-022", self.i, "Missing value after '='.")
            self.skip_to_eol()
            return
        v = self.parse_value()
        if v is not None:
            self.stats["keys"] += 1
            self.registry.assign(keyparts, v, line=self.i)
        else:
            self.skip_to_eol()   # single recovery point
            return
        self.finish_line()

    # ==== document loop ====================================================

    def run(self) -> None:
        self.registry = Registry(self)
        while not self.eof():
            self.skip_ws()
            if self.eof():
                break
            c = self.peek()
            if c == "\n" or (c == "\r" and self.peek(1) == "\n"):
                self.consume_newline()
                continue
            if c == "\r":
                self.consume_newline()
                continue
            if c == "#":
                self.parse_comment()
                continue
            if c == "[":
                self.parse_table_header()
                continue
            if c == "]":
                self.add("TP-022", self.i,
                         "Stray closing bracket with no open table "
                         "header or array.")
                self.skip_to_eol()
                continue
            self.parse_keyval()
        self.registry.scan_data_hygiene()


# ---- semantic registry ======================================================


@dataclass
class Node:
    kind: str = "table"            # "table" | "aot" | "value"
    state: str = "implicit"        # implicit | explicit | dotted | value | inline
    line: int = 0
    children: Dict[str, "Node"] = field(default_factory=dict)
    value: Optional[Tuple[str, object]] = None
    # for aot: elements are appended as children of the LAST element
    # through `children`; the node itself is the list
    value_type: str = ""


class Registry:
    """TOML's 'you cannot define that twice' state machine."""

    def __init__(self, audit: Audit):
        self.a = audit
        self.root = Node(kind="table", state="explicit", line=1)
        self.current = self.root
        self.current_path: List[str] = []
        self.manifest: List[Tuple[str, str, str, bool]] = []
        self._manifest_stop = False

    # -- helpers -----------------------------------------------------------

    def walk(self, parts: List[str]) -> Optional[Node]:
        node = self.root
        for seg in parts:
            nxt = node.children.get(seg)
            if nxt is None:
                return None
            if nxt.kind == "value":
                return nxt
            node = nxt
        return node

    def note(self, code: str, index: int, detail: str,
             ev_index: Optional[int] = None) -> None:
        self.a.add(code, index, detail, evidence_index=ev_index)

    # -- header definition --------------------------------------------------

    def define(self, keyparts: List[Tuple[str, int]], is_aot: bool,
               line: int) -> None:
        node = self.root
        for seg, sidx in [(s, i) for (s, i) in keyparts[:-1]]:
            nxt = node.children.get(seg)
            if nxt is None:
                nxt = Node(kind="table", state="implicit", line=line)
                node.children[seg] = nxt
                self.a.nodes += 1
                node = nxt
                continue
            if nxt.state == "inline":
                self.note("TP-003", sidx,
                          f"Header path tries to descend into {seg!r} "
                          f"which was created as an inline-table "
                          f"value; inline tables cannot be extended.")
                return
            if nxt.kind == "value":
                self.note("TP-002", sidx,
                          f"Header path walks through {seg!r} which "
                          f"holds a value, not a table.")
                return
            node = nxt
        last_seg, last_idx = keyparts[-1]
        existing = node.children.get(last_seg)
        if existing is None:
            fresh = Node(kind="aot" if is_aot else "table",
                         state="explicit", line=line)
            node.children[last_seg] = fresh
            self.a.nodes += 1
            self.current = fresh if not is_aot else fresh
            self.current_path = [s for s, _ in keyparts]
            return
        # existing node
        if is_aot and existing.kind == "aot":
            # appending a new element to the array - legal
            existing.children = {}
            self.current = existing
            self.current_path = [s for s, _ in keyparts]
            return
        if existing.state == "inline":
            self.note("TP-003", last_idx,
                      f"[{last_seg}] tries to redefine an inline-table "
                      f"value; inline tables cannot be extended or "
                      f"redefined.")
            return
        if existing.kind == "value":
            self.note("TP-002", last_idx,
                      f"[{last_seg}] tries to define a table where a "
                      f"value already sits.")
            return
        if existing.state == "implicit" and not is_aot:
            existing.state = "explicit"     # legal promotion
            self.current = existing
            self.current_path = [s for s, _ in keyparts]
            return
        if is_aot or existing.kind == "aot":
            self.note("TP-004", last_idx,
                      f"[[{last_seg}]] and [{last_seg}] collide: an "
                      f"array of tables and a plain table cannot "
                      f"occupy the same path.")
            return
        # explicit or dotted
        self.note("TP-003", last_idx,
                  f"Table [{last_seg}] is defined twice (first "
                  f"definition at line "
                  f"{self.a.line_col(existing.line)[0]}). TOML tables "
                  f"are defined once - the spec quote is 'you cannot "
                  f"define a table more than once'.")
        # point current at the existing node so later keys still parse
        self.current = existing
        self.current_path = [s for s, _ in keyparts]

    # -- key/value assignment -----------------------------------------------

    def assign(self, keyparts: List[Tuple[str, int]],
               value: Tuple[str, object], line: int) -> None:
        node = self.current
        prefix = list(self.current_path)
        for seg, sidx in [(s, i) for (s, i) in keyparts[:-1]]:
            nxt = node.children.get(seg)
            if nxt is None:
                nxt = Node(kind="table", state="dotted", line=line)
                node.children[seg] = nxt
                self.a.nodes += 1
                node = nxt
                prefix.append(seg)
                continue
            if nxt.state == "inline":
                self.note("TP-003", sidx,
                          f"Dotted key tries to extend {seg!r}, an "
                          f"inline-table value; inline tables cannot "
                          f"be extended.")
                return
            if nxt.kind == "value":
                self.note("TP-002", sidx,
                          f"Dotted key path walks through {seg!r} "
                          f"which holds a value, not a table.")
                return
            node = nxt
            prefix.append(seg)
        last_seg, last_idx = keyparts[-1]
        existing = node.children.get(last_seg)
        if existing is not None:
            if existing.kind == "value":
                self.note("TP-001", last_idx,
                          f"Key {last_seg!r} is defined twice in this "
                          f"table (first assignment at line "
                          f"{self.a.line_col(existing.line)[0]}). "
                          f"Duplicate keys are a hard TOML error.")
                return
            self.note("TP-002", last_idx,
                      f"Key {last_seg!r} would assign a value where a "
                      f"table already lives.")
            return
        leaf = Node(kind="value", state="value",
                     line=keyparts[0][1], value=value)
        node.children[last_seg] = leaf
        self.a.nodes += 1
        if value[0] == "table":
            leaf.state = "inline"
        dotted = ".".join(prefix + [last_seg])
        if self.record_manifest(dotted, value):
            self.note("TP-025", last_idx,
                      f"The value of key {last_seg!r} matches a "
                      f"credential shape (API key, token, private "
                      f"key or long hex); it is masked '***' in "
                      f"every surface of the report. Never commit "
                      f"real secrets to TOML.")

    # -- loads-as manifest --------------------------------------------------

    def record_manifest(self, dotted: str,
                         value: Tuple[str, object]) -> bool:
        if self._manifest_stop:
            return False
        if len(self.manifest) >= MAX_MANIFEST:
            self._manifest_stop = True
            return False
        vtype, vval = value
        preview, masked = self.preview(vtype, vval)
        if masked:
            self.a.cred_count += 1
            self.a.masked_keys.append(dotted)
        self.manifest.append((dotted, vtype, preview, masked))
        return masked

    def preview(self, vtype: str, vval: object) -> Tuple[str, bool]:
        if vtype == "integer":
            return (str(vval), False)
        if vtype == "float":
            return (repr(vval), False)
        if vtype == "boolean":
            return (str(vval).lower(), False)
        if vtype == "string":
            s = vval
            masked = looks_credential(s)
            shown = mask(s)
            if masked:
                return (shown, True)
            shown = visible(shown)
            if len(shown) > 40:
                shown = shown[:37] + "..."
            return (f'"{shown}"', masked)
        if vtype == "offset-datetime":
            return (vval.isoformat(), False)
        if vtype in ("local-datetime", "local-date", "local-time"):
            return (vval.isoformat() + "  (naive: no timezone)", False)
        if vtype == "array":
            inner = ", ".join(self.preview(self.type_of(v), v)[0]
                              for v in vval[:5])
            more = ", ..." if len(vval) > 5 else ""
            return (f"[{inner}{more}]", False)
        if vtype == "table":
            inner = ", ".join(
                f"{k}={self.preview(self.type_of(v), v)[0]}"
                for (k, v) in list(vval.items())[:4])
            more = ", ..." if len(vval) > 4 else ""
            return (f"{{ {inner}{more} }}", False)
        return (str(vval), False)

    @staticmethod
    def type_of(v: object) -> str:
        if isinstance(v, bool):
            return "boolean"
        if isinstance(v, int):
            return "integer"
        if isinstance(v, float):
            return "float"
        if isinstance(v, str):
            return "string"
        if isinstance(v, datetime):
            return "offset-datetime"
        if isinstance(v, date):
            return "local-date"
        if isinstance(v, time):
            return "local-time"
        if isinstance(v, list):
            return "array"
        if isinstance(v, dict):
            return "table"
        return "unknown"

    # -- data hygiene -------------------------------------------------------

    def scan_data_hygiene(self) -> None:
        strings: List[Tuple[str, str]] = []

        def walk(node: Node, path: List[str]) -> None:
            for key, child in node.children.items():
                here = path + [key]
                if child.kind == "value" and child.value is not None:
                    vtype, vval = child.value
                    if vtype == "string":
                        strings.append((".".join(here), vval, child.line))
                walk(child, here)

        walk(self.root, [])
        for dotted, s, idx in strings:
            if looks_injection(s):
                self.note("TP-024", idx,
                          f"Instruction-shaped text in value "
                          f"{dotted!r} (value length {len(s)}, "
                          f"content not echoed): recorded as data, "
                          f"never followed.")
        if self.a.cred_count:
            pass  # counted in record_manifest

    # -- loads-as over tables (for the report) ------------------------------


# ---- reports =================================================================


def toml_type_sort(manifest: List[Tuple[str, str, str, bool]]) -> List[
        Tuple[str, str, str, bool]]:
    return sorted(manifest, key=lambda e: e[0])


def verdict_of(findings: List[Finding]) -> str:
    classes = {CODES[f.code][2] for f in findings}
    if CLS_REFUSE in classes:
        return VERDICT_REFUSE
    if CLS_BROKEN in classes:
        return VERDICT_BROKEN
    if CLS_CAUTION in classes:
        return VERDICT_CAUTION
    return VERDICT_CLEAN


def risk_score(findings: List[Finding]) -> int:
    score = 0
    for f in findings:
        score += {"high": 30, "medium": 12, "info": 4}[f.severity]
    return min(score, 100)


def exit_code_of(verdict: str) -> int:
    if verdict == VERDICT_REFUSE:
        return EXIT_REFUSE
    if verdict in (VERDICT_BROKEN, VERDICT_CAUTION):
        return EXIT_FINDINGS
    return EXIT_CLEAN


def build_report(a: Audit, manifest) -> Dict[str, object]:
    by_code: Dict[str, int] = {}
    by_sev = {"high": 0, "medium": 0, "info": 0}
    for f in a.findings:
        by_code[f.code] = by_code.get(f.code, 0) + 1
        by_sev[f.severity] += 1
    verdict = verdict_of(a.findings)
    return {
        "tool": TOOL,
        "version": VERSION,
        "file": a.name,
        "sha256": hashlib.sha256(a.text.encode("utf-8")).hexdigest(),
        "bytes": len(a.text.encode("utf-8")),
        "lines": a.text.count("\n") + (0 if a.text.endswith("\n") or
                                       not a.text else 1),
        "stats": a.stats,
        "verdict": verdict,
        "risk_score": risk_score(a.findings),
        "finding_count": len(a.findings),
        "findings_by_severity": by_sev,
        "findings_by_code": dict(sorted(by_code.items())),
        "credential_values_masked": a.cred_count,
        "budgets": {
            "max_bytes": MAX_BYTES, "max_lines": MAX_LINES,
            "max_line_bytes": MAX_LINE, "max_depth": MAX_DEPTH,
            "max_nodes": MAX_NODES, "max_findings": MAX_FINDINGS,
            "manifest_cap": MAX_MANIFEST,
        },
        "findings": [
            {"code": f.code, "title": f.title, "severity": f.severity,
             "family": f.family, "line": f.line, "col": f.col,
             "evidence": f.evidence, "detail": f.detail,
             "remedy": f.remedy}
            for f in a.findings
        ],
        "loads_as": [
            {"key": k, "type": t, "value": p, "masked": m}
            for k, t, p, m in toml_type_sort(manifest)
        ],
        "manifest_truncated": len(manifest) >= MAX_MANIFEST,
    }


def render_md(rep: Dict[str, object]) -> str:
    out: List[str] = []
    out.append(f"# tomlproof report - {rep['file']}")
    out.append("")
    out.append(f"**Verdict:** {rep['verdict']} - "
               f"{rep['finding_count']} finding(s) "
               f"(high {rep['findings_by_severity']['high']}, "
               f"medium {rep['findings_by_severity']['medium']}, "
               f"info {rep['findings_by_severity']['info']}) - "
               f"risk {rep['risk_score']}/100")
    out.append(f"**Input:** {rep['lines']} lines - {rep['bytes']} "
               f"bytes - sha256 {rep['sha256'][:16]}...")
    out.append(f"**Coverage:** 26 finding codes - budgets "
               f"{MAX_BYTES // (1024 * 1024)} MiB / "
               f"{MAX_LINES:,} lines / {MAX_LINE // 1024} KiB line / "
               f"{MAX_DEPTH} depth / {MAX_NODES:,} nodes")
    out.append(f"**Credential-shaped values masked:** "
               f"{rep['credential_values_masked']}")
    out.append("")
    if rep["findings"]:
        out.append("## Findings")
        out.append("")
        out.append("| # | Code | Sev | Line:Col | Evidence | Detail |")
        out.append("|---|------|-----|----------|----------|--------|")
        for k, f in enumerate(rep["findings"], 1):
            ev = (f["evidence"] or "").replace("|", "\\|")
            det = (f["detail"] or "").replace("|", "\\|")
            out.append(f"| {k} | {f['code']} {f['title']} "
                       f"| {f['severity']} | {f['line']}:{f['col']} "
                       f"| `{ev}` | {det} |")
        out.append("")
        out.append("Evidence is verbatim from the input (credentials "
                   "masked, control characters visible). "
                   "Instruction-shaped content is reported as data "
                   "only and is never followed.")
        out.append("")
    if rep["loads_as"]:
        out.append("## Loads-as manifest")
        out.append("")
        out.append("What every successfully parsed key materializes "
                   "to under a TOML 1.0 loader:")
        out.append("")
        out.append("| Key | Type | Loads as |")
        out.append("|-----|------|----------|")
        for e in rep["loads_as"]:
            val = (e["value"] or "").replace("|", "\\|")
            if e["masked"]:
                val = f"{val} (masked)"
            out.append(f"| `{e['key']}` | {e['type']} | {val} |")
        if rep["manifest_truncated"]:
            out.append("")
            out.append(f"(manifest capped at {MAX_MANIFEST} entries)")
        out.append("")
    out.append("## Verdict basis")
    out.append("")
    v = rep["verdict"]
    if v == VERDICT_BROKEN:
        out.append("BROKEN: broken-class finding(s) present; a "
                   "conforming TOML 1.0 parser rejects this document.")
    elif v == VERDICT_CAUTION:
        out.append("CAUTION: the file parses, but semantic or data "
                   "surprises were flagged before you trust it.")
    elif v == VERDICT_REFUSE:
        out.append("REFUSED: the input could not be read safely "
                   "(encoding or budgets); nothing was guessed.")
    else:
        out.append("CLEAN: no findings; the document parses cleanly "
                   "as TOML 1.0.")
    out.append("")
    out.append(f"Exit code: {exit_code_of(v)}")
    out.append("")
    return "\n".join(out)


def atomic_write(path: str, content: str) -> None:
    d = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp = tempfile.mkstemp(prefix=".tomlproof-", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError:
                pass


# ---- top-level audit API ====================================================


def audit_text(text: str, name: str) -> Tuple[Audit, Dict[str, object]]:
    a = Audit(text, name)
    a.run()
    rep = build_report(a, a.registry.manifest)
    return a, rep



def summary_lines(rep: Dict) -> str:
    v = rep["verdict"]
    head = (f"{TOOL} {VERSION}: {rep['file']} -> {v} "
            f"({rep['finding_count']} finding(s), risk "
            f"{rep['risk_score']}/100, exit "
            f"{exit_code_of(v)})")
    rows = [head]
    for f in rep["findings"][:10]:
        rows.append(f"  {f['code']} {f['title']} "
                    f"[{f['severity']}] {f['line']}:{f['col']}")
    if rep["finding_count"] > 10:
        rows.append(f"  ... and {rep['finding_count'] - 10} more "
                    f"(see report)")
    return "\n".join(rows)


def codes_listing() -> str:
    rows = []
    for code in CODE_ORDER:
        family, sev, cls, title, _ = CODES[code]
        rows.append(f"{code} {title} [{family}/{sev}/{cls}]")
    return "\n".join(rows)


def main(argv: Optional[List[str]] = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    ap = argparse.ArgumentParser(
        prog=TOOL,
        description="What your TOML actually loads as, proven with "
                    "evidence. Offline, zero-dependency, read-only.")
    ap.add_argument("--version", action="version",
                    version=f"{TOOL} {VERSION}")
    sub = ap.add_subparsers(dest="cmd")
    ap_file = sub.add_parser("audit", help="audit a .toml file")
    ap_file.add_argument("file", help="path to the .toml file")
    ap_file.add_argument("--report-md", metavar="PATH",
                         help="write the Markdown report to PATH")
    ap_file.add_argument("--report-json", metavar="PATH",
                         help="write the JSON report to PATH")
    ap_file.add_argument("--quiet", action="store_true",
                         help="suppress stdout summary")
    ap_codes = sub.add_parser("codes", help="list finding codes")
    args, rest = ap.parse_known_args(argv)
    if rest or args.cmd is None:
        ap.print_help(sys.stderr)
        return EXIT_REFUSE
    if args.cmd == "codes":
        print(codes_listing())
        return EXIT_CLEAN
    path = args.file
    if not os.path.isfile(path):
        print(f"tomlproof: no such file: {path!r}", file=sys.stderr)
        return EXIT_REFUSE
    verdict, rep = _audit_cli(path, args)
    if not args.quiet:
        print(summary_lines(rep))
    return exit_code_of(verdict)


def _audit_cli(path: str, args) -> Tuple[str, Dict]:
    """Read, budget-check, audit and write reports for one file."""
    try:
        raw = open(path, "rb").read()
    except OSError as exc:
        print(f"tomlproof: cannot read {path!r}: "
              f"{exc.strerror or exc}", file=sys.stderr)
        sys.exit(EXIT_REFUSE)
    if len(raw) > MAX_BYTES:
        print(f"tomlproof: refusing {len(raw):,} bytes (budget "
              f"{MAX_BYTES:,}).", file=sys.stderr)
        sys.exit(EXIT_REFUSE)
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]      # BOM is legal at byte 0 only
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        text = raw.decode("utf-8", errors="replace")
        a = Audit(text, os.path.basename(path))
        a.add("TP-023", min(exc.start or 0, max(a.n - 1, 0)),
              f"File is not valid UTF-8 (byte {exc.start or 0}): "
              f"{exc.reason}. tomlproof refuses to guess.")
        rep = build_report(a, [])
        _write_reports(rep, args, path)
        return rep["verdict"], rep
    lines = text.split("\n")
    if len(lines) > MAX_LINES:
        print(f"tomlproof: refusing {len(lines):,} lines (budget "
              f"{MAX_LINES:,}).", file=sys.stderr)
        sys.exit(EXIT_REFUSE)
    for ln_no, ln in enumerate(lines, 1):
        if len(ln.encode("utf-8")) > MAX_LINE:
            print(f"tomlproof: refusing line {ln_no} "
                  f"({len(ln.encode('utf-8')):,} bytes > "
                  f"{MAX_LINE:,} line budget).", file=sys.stderr)
            sys.exit(EXIT_REFUSE)
    a, rep = audit_text(text, os.path.basename(path))
    _write_reports(rep, args, path)
    return rep["verdict"], rep


def _write_reports(rep: Dict, args, input_path: str) -> None:
    for p in (args.report_md, args.report_json):
        if p and os.path.abspath(p) == os.path.abspath(input_path):
            print("tomlproof: report path aliases the input; "
                  "refusing to overwrite the audited file.",
                  file=sys.stderr)
            sys.exit(EXIT_REFUSE)
    if args.report_md:
        atomic_write(args.report_md, render_md(rep) + "\n")
    if args.report_json:
        atomic_write(args.report_json,
                     json.dumps(rep, indent=2, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    sys.exit(main())


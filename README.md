<p align="center"><img src="assets/banner.png" alt="tomlproof" width="880"></p>

# tomlproof

**What your TOML actually loads as, proven with evidence.**

tomlproof is a pre-flight auditor for `.toml` files written or
received by agents and humans. Python's `tomllib` stops at the FIRST
defect with a one-line message; tomlproof is a hand-rolled,
spec-accurate TOML 1.0 engine that **recovers after each defect**,
reports every one with line:col and verbatim evidence, flags the
silent semantic traps, and renders a **loads-as manifest** of what
every key actually materializes to.

It completes the config-format family for this account: JSON
(json-medic), CSV (csv-rewind), YAML (yamlproof), XML (tagmend) -
and now TOML.

[![CI](https://github.com/sg9215/tomlproof/actions/workflows/ci.yml/badge.svg)](https://github.com/sg9215/tomlproof/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/downloads/)
[![Dependencies](https://img.shields.io/badge/dependencies-0-success.svg)](#security-model)
[![Finding codes](https://img.shields.io/badge/finding%20codes-26-informational.svg)](references/finding-codes.md)
[![Tests](https://img.shields.io/badge/tests-288-brightgreen.svg)](tests/)

## The problem

Every agent that edits a `pyproject.toml`, `Cargo.toml`, or tool
config eventually writes one of these:

```toml
debug = True                 # YAML truthy refugee - hard TOML error
port  = 0755                  # leading zero - hard error, NOT octal
launched = 2026-02-30 10:15   # Feb 30 - calendar rejection
cfg = {                       # newline in inline table: TOML 1.1 only,
  a = 1,                      # breaks every 1.0 parser incl. tomllib
}
```

`tomllib.loads()` raises `TOMLDecodeError` at the FIRST one and
stops. You fix it, run again, hit the second. Poetry issue #10105
documents how unhelpful these messages are in practice. Worse, some
files PARSE but not the way the author assumed:

```toml
sci   = 1e2          # loads as FLOAT 100.0, not integer 100
naive = 1979-05-27 07:32:00   # the space is a legal T; no timezone
big   = 9223372036854775808   # Python loads it; Rust/Go/C reject it
s     = """first \
   second"""         # the backslash ate the newline AND indentation
```

And Python's own docs warn that a malicious TOML can burn unbounded
CPU and memory in a decoder.

## What tomlproof does

One command, one file, all findings with evidence:

```
$ python3 tomlproof.py audit examples/fixtures/broken.toml
tomlproof 1.0.0: broken.toml -> BROKEN (22 finding(s), risk 100/100, exit 1)
  TP-007 leading-zero-integer [high] 12:4
  TP-012 truthy-refugee [high] 10:5
  ...
```

With `--report-md` you get a table where every row carries the code,
severity, line:col, **verbatim masked evidence**, a diagnosis and a
remedy - plus a **loads-as manifest**:

```
| Key | Type | Loads as |
| hex | integer | 31 |
| sci | float | 100.0 |
| naive | local-datetime | 1979-05-27T07:32:00  (naive: no timezone) |
| secrets.api_key | string | *** (masked) |
```

The 26-code taxonomy covers: duplicate keys, dotted-key collisions,
table redefinition, array-of-tables mismatches, illegal and empty
keys, leading zeros, int64 portability, misplaced underscores, float
shapes, Inf/NAN casings, YAML truthy refugees, malformed and
out-of-range date-times, naive datetimes, raw control characters,
unterminated strings, invalid escapes, surrogate code points, the
line-continuation that quietly eats whitespace, the TOML 1.1
constructs that break 1.0 parsers, generic syntax garbage, encoding
refusal, injection-shaped content (data, never followed), credential
shaped values (masked everywhere), and mixed-type arrays.

## Why it is different

- **Error recovery with evidence.** tomllib: one message, stop.
  tomlproof: every defect, line:col, verbatim citation. The broken
  example yields 22 findings where tomllib yields one.
- **The loads-as manifest.** Not just "is it valid" but "what does
  it load as" - `0x1F` -> 31, `1e2` -> 100.0 the float, naive
  datetimes, the silently deleted whitespace.
- **1.0/1.1 portability radar.** Newlines and trailing commas in
  inline tables, optional seconds, `\e`: legal only in TOML 1.1,
  flagged as broken-for-1.0 with the explanation in the remedy.
- **Differentially tested against tomllib** on CI (Python 3.11-3.13):
  every text tomllib parses must leave us with no broken-class
  finding; every text tomllib rejects must leave us with at least
  one. The two documented divergences (leap seconds, int64 overflow)
  are asserted explicitly, not hidden.
- **Zero dependencies, offline, read-only.** One stdlib-only file,
  works on Python 3.10 (before tomllib existed). Credential-shaped
  values are masked in every surface, before windowing (a
  regression-tested order). Instruction-shaped content is flagged as
  data and structurally cannot alter verdicts.

## Installation

No dependencies, no build. Drop `tomlproof.py` anywhere (or clone the
repo) and run it with Python 3.10+:

```
python3 tomlproof.py audit <file.toml> [--report-md PATH] [--report-json PATH]
python3 tomlproof.py codes
```

## Usage

- Verdicts: `CLEAN` (exit 0), `CAUTION` / `BROKEN` (exit 1, findings
  present), `REFUSE` (exit 2 - undecodable or over budget; never
  guessed).
- Reports are deterministic: same bytes in, byte-identical reports
  out (CI re-generates the committed examples and diffs them).
- Every surface masks credential-shaped values `***`; evidence quotes
  the input verbatim with control characters made visible.

See `examples/` for five runnable fixtures - `clean.toml`,
`loads-as.toml` (valid but surprising), `broken.toml` (the trap
tour), `tables.toml` (the definition state machine),
`hostile.toml` (injection + credentials) - each with committed
reports and `make-examples.sh` to replay them.

## Security model

- **Untrusted data policy**: TOML content is data. Instruction-shaped
  text is flagged (TP-024) and never followed; it cannot alter
  verdicts or exit codes (test-pinned both directions).
- **Credential masking** before any rendering, including inside
  evidence windows - the mask-before-window order is
  regression-tested after the first implementation leaked a cut
  token fragment into a report.
- **Fail-closed budgets**: 4 MiB, 100k lines, 16 KiB line, 128 depth,
  200k nodes, 400 findings. Over budget => REFUSE, never a hang.
- **Read-only**: the audited file is never modified; report paths
  that alias the input are refused.
- **No network, no subprocess, no eval/exec** (test-pinned); stdlib
  imports only.
- Full details: `references/threat-model.md`.

## Testing

```
cd tests && python3 -m unittest discover -v     # 288 tests
```

Coverage: both directions for all 26 finding codes, the table/dotted
state machine, quote-run edge cases, CLI contract (exit codes,
reports, aliasing refusal), budgets fail-closed, masking across
every surface, injection inertness, read-only proofs, byte-identical
determinism, differential agreement with tomllib, and regressions
for every bug found while building it.

## Known limitations

- TOML 1.1 constructs are treated as broken-for-1.0 by design; fully
  1.1-only toolchains should read TP-021/TP-013/TP-018 as noise.
- Leap seconds (`23:59:60`) are spec-legal; we materialize `:59`
  because Python's datetime cannot hold 60 (documented divergence
  from tomllib, which rejects the file).
- Tokens split across multiple lines inside a multi-line string are
  only partially maskable (patterns match within one line).
- Deeply adversarial recovery: after a syntax error inside an
  unclosed array, recovery skips to the matching bracket by
  depth-counting; a `]` inside a string within that array could
  close the recovery early and produce bounded recovery noise.
- No repair: tomlproof audits and explains; it never writes to your
  TOML (yamlproof holds the repair crown in this family).

## License

MIT - see [LICENSE](LICENSE).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Bug reports welcome with a
minimal `.toml` reproducer; every accepted fix lands with a
regression test.

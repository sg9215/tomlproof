# TOML spec notes - the facts behind every code

The rules below are checked against the TOML v1.0.0 specification
(toml.io/en/v1.0.0) and cross-verified against Python's `tomllib`
(3.11-3.13 in CI) via differential tests. Where tomllib and the spec
disagree, the divergence is documented, asserted in tests, and never
hidden.

## Keys

- Bare keys are `A-Za-z0-9_-` only; quoted keys may be basic `" "`
  or literal `' '` strings; dotted keys join segments with `.`.
- The empty quoted key is legal but discouraged by the spec itself
  (`"" = "blank"  # VALID but discouraged`).
- Duplicate keys are forbidden in every conforming parser.
- Dotted keys create intermediate tables that cannot be redefined by
  a `[header]` afterwards; super-tables MAY be defined after their
  sub-tables (`[x.y.z.w]` then `[x]` is fine).
- Tables are defined once. `[a]` then `[a]` is invalid; `[a]` then
  `[a.b]` then `[a]` is invalid (the second `[a]`).
- `[[a]]` appends elements; `[a]` and `[[a]]` can never mix on the
  same path.
- Inline tables are immutable: no later `[header]` or dotted key may
  extend them.

## Numbers

- Decimal integers reject leading zeros (`01` invalid) - unlike
  YAML's silent octal, TOML makes it a hard error.
- Radix literals `0x`/`0o`/`0b` take no sign; digits must fit the
  base (`0o8` invalid); underscores must sit between digits.
- "Arbitrary 64-bit signed integers ... should be accepted and
  handled losslessly. If an integer cannot be represented losslessly,
  an error must be thrown." Python is arbitrary-precision, so tomllib
  accepts `2^63` - spec-legal; we report it as TP-008 because
  int64-bound consumers (Rust, Go, C, Java) reject the file.
- Floats need digits on both sides of the dot (`.5` and `5.`
  invalid); `inf`/`nan` are lowercase-only with an optional `+/-`.
- `1e2` is a FLOAT (100.0), not an integer. `3.10` loads as 3.1.

## Dates and times

- Four shapes: offset date-time (`1979-05-27T07:32:00Z`), local
  date-time, local date, local time. Seconds are REQUIRED in 1.0
  (optional only in the 1.1 draft).
- The T separator may be `T`, `t`, or a single space (RFC 3339 5.6,
  spec's own example: `odt4 = 1979-05-27 07:32:00Z`).
- Lowercase `z` is a valid offset marker.
- Calendar ranges are enforced (month 1-12, real month lengths,
  hour <= 23, minute <= 59, second <= 60 for leap seconds, offset
  hours <= 23).
- Leap second `:60` is spec-legal; Python's datetime cannot hold it,
  so tomllib rejects it - a documented divergence; we accept and
  materialize `:59`.

## Strings

- Basic strings must escape everything except tab among control
  characters, and U+007F; literal strings allow raw everything except
  `'` and control characters other than tab.
- Escapes: `\b \t \n \f \r \" \\ \uXXXX \UXXXXXXXX`. No `\e` and no
  `\x` in 1.0 (`\e` arrives in 1.1).
- Multi-line strings: the newline right after the opener is trimmed;
  a backslash at end of line swallows all following whitespace
  (TP-020).
- Closing rule for triple quotes: a run of N >= 3 quotes closes with
  the last three; `""""""` is empty, 7 quotes is one quote of content,
  8 is two.
- Arrays may span lines with comments and trailing commas; inline
  tables are single-line with no trailing comma in 1.0 (both relaxed
  only in TOML 1.1 - the portability trap behind TP-021).

## TOML 1.1 differences that matter (as of the 1.1 changes)

- Newlines and trailing commas become legal inside inline tables.
- Seconds become optional in date-times.
- `\e` (ESC) escape added.
Each of these is legal-only-in-1.1: a file using them breaks every
1.0 parser, including Python's tomllib - hence TP-021/TP-013/TP-018
say "1.1 only" in their remedy.

## Sources

- TOML v1.0.0 specification: https://toml.io/en/v1.0.0
- TOML 1.1 changelog:
  https://github.com/toml-lang/toml/blob/main/CHANGELOG.md
- Python tomllib docs (TOMLDecodeError, resource warnings):
  https://docs.python.org/3/library/tomllib.html
- Poetry issue #10105 (misleading pyproject.toml errors):
  https://github.com/python-poetry/poetry/issues/10105

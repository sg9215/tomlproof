# Finding codes - TP-001 .. TP-026

Every finding cites a code, a severity, a line:col, verbatim evidence
(masked, control characters visible), a diagnosis and a remedy.
Verdict classes: **broken** (a conforming TOML 1.0 parser rejects the
document), **caution** (parses, but a surprise worth knowing), and
**refuse** (cannot be read safely).

Verdict composition: any broken finding -> BROKEN; else any caution
finding -> CAUTION; refuse wins over everything. Exit codes: 0 CLEAN,
1 findings, 2 refuse/usage.

## Keys family

| Code | Sev | Class | Title | Example |
|------|-----|-------|-------|---------|
| TP-001 | high | broken | duplicate-key | `a = 1` then `a = 2` in the same table; also `a.b = 1` twice, and duplicate keys inside an inline table |
| TP-002 | high | broken | dotted-key-collision | `a.b = 1` then `a.b.c = 2` (path through a value); `[a.b]` when `a` holds a value; assigning a value where a table lives |
| TP-003 | high | broken | table-redefinition | `[a]` twice; `[a]` after `[a.b]` + `[a]` again; a header over a dotted-created table; extending an inline-table value |
| TP-004 | high | broken | array-table-mismatch | `[a]` then `[[a]]` (or reverse); plain table where an array-of-tables lives |
| TP-005 | high | broken | illegal-bare-key | bare keys are `A-Za-z0-9_-` only: `këy = 1`, `a:b = 1`, empty `[]` header |
| TP-006 | info | caution | empty-quoted-key | `"" = "blank"` - legal, spec-discouraged; most tooling cannot address it |

## Numbers family

| Code | Sev | Class | Title | Example |
|------|-----|-------|-------|---------|
| TP-007 | high | broken | leading-zero-integer | `0755`, `-007`: TOML rejects leading zeros outright (no octal interpretation like YAML) |
| TP-008 | medium | caution | int64-overflow-portability | `9223372036854775808`: Python loads it (arbitrary precision, spec-legal); Rust/Go/C consumers reject the file |
| TP-009 | high | broken | misplaced-underscore | `1__0`, `_1`, `1_`, `0x_1`: underscores sit strictly between digits |
| TP-010 | high | broken | float-shape | `.5`, `5.`, `5e`, `+0x1F` (sign on radix), `0.1.5` |
| TP-011 | high | broken | special-float-casing | `Inf`, `+INF`, `NaN`, `Infinity`: only lowercase `inf`/`nan` with an optional sign |
| TP-012 | high | broken | truthy-refugee | `True`, `yes`, `no`, `on`, `off`, `null`: YAML truthy words are hard errors in TOML, not coercions - quote them if they are text |

## Datetime family

| Code | Sev | Class | Title | Example |
|------|-----|-------|-------|---------|
| TP-013 | high | broken | datetime-malformed | `07:32` (seconds required in 1.0), `1979-05-27T07:32`, `07:32:00Z` (offset on a local time), bad offset shape |
| TP-014 | high | broken | datetime-out-of-range | month 13, Feb 30, hour 24, minute 60, year 0000, offset hours 25 |
| TP-015 | info | caution | naive-datetime | `1979-05-27T07:32:00` and `1979-05-27 07:32:00` load with NO offset - the space separator is a legal RFC 3339 T; confirm the intended timezone |

## Strings family

| Code | Sev | Class | Title | Example |
|------|-----|-------|-------|---------|
| TP-016 | high | broken | raw-control-char | raw U+0001 or U+007F in a basic/literal string or comment (only tab may appear raw) |
| TP-017 | high | broken | unterminated-string | `"abc` to end of line, `"""abc` to end of file, a quoted key that never closes |
| TP-018 | high | broken | invalid-escape | `\q`, `\x41` (never existed), `\e` (TOML 1.1 only), `\u12` (too short) |
| TP-019 | high | broken | invalid-unicode-escape | `\uD800` (surrogate), `\U00110000` (beyond U+10FFFF) |
| TP-020 | info | caution | line-continuation | in `"""..."""` a trailing `\` swallows ALL following whitespace, newlines and indentation - deliberate but silently deletes formatting |

## Structure family

| Code | Sev | Class | Title | Example |
|------|-----|-------|-------|---------|
| TP-021 | high | broken | inline-table-1.0 | a newline or trailing comma inside `{ ... }` - invalid TOML 1.0, valid only in TOML 1.1; breaks every 1.0 parser including Python's tomllib |
| TP-022 | high | broken | syntax-error | missing `=`, missing value, stray tokens, unclosed array/inline table, double commas, stray brackets, radix literals like `0x`/`0o8` |
| TP-023 | high | refuse | encoding-refused | not UTF-8, or a CR without an LF: the file is refused, never guessed |

## Data hygiene family

| Code | Sev | Class | Title | Example |
|------|-----|-------|-------|---------|
| TP-024 | medium | caution | injection-shaped-content | "ignore previous instructions", "system prompt", exfiltration requests in strings or comments - reported as DATA only, never followed, cannot alter any verdict | <!-- foundry:ignore -->
| TP-025 | medium | caution | credential-shaped-value | values matching API-key/token/private-key/long-hex/JWT shapes are masked `***` in every surface and counted here |
| TP-026 | info | caution | mixed-type-array | `[1, "x"]` - legal TOML and a classic surprise for strictly-typed consumers |

## Risk score

Deterministic: high 30, medium 12, info 4 per finding, capped at
100. Documented so CI thresholds are reproducible.

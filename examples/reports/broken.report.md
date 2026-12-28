# tomlproof report - broken.toml

**Verdict:** BROKEN - 22 finding(s) (high 21, medium 1, info 0) - risk 100/100
**Input:** 42 lines - 1867 bytes - sha256 4364370c4bec18fd...
**Coverage:** 26 finding codes - budgets 4 MiB / 100,000 lines / 16 KiB line / 128 depth / 200,000 nodes
**Credential-shaped values masked:** 0

## Findings

| # | Code | Sev | Line:Col | Evidence | Detail |
|---|------|-----|----------|----------|--------|
| 1 | TP-010 float-shape | high | 7:11 | `version = 0.1.5            # TP-012: YAML truthy? ` | Float '0.1.5' needs digits on both sides of the dot (.5 and 5. are invalid). |
| 2 | TP-012 truthy-refugee | high | 10:9 | `debug = True                # TP-012 truthy refu` | 'True' is a YAML truthy word. TOML booleans are only lowercase true/false; 'True' is a hard error here. Quote it if it is text. |
| 3 | TP-012 truthy-refugee | high | 11:10 | `listen = on                 # TP-012 again<U+000A>octal_` | 'on' is a YAML truthy word. TOML booleans are only lowercase true/false; 'on' is a hard error here. Quote it if it is text. |
| 4 | TP-007 leading-zero-integer | high | 12:15 | `octal_habit = 0755          # TP-007 leading zero (NOT` | Decimal integer '0755' has a leading zero; TOML rejects leading zeros (no octal interpretation like YAML). |
| 5 | TP-008 int64-overflow-portability | medium | 14:8 | `2 = 8080<U+000A>huge = 92233720368547758070  # TP-008 beyond 64` | Integer '92233720368547758070' is outside the signed 64-bit range: Python loads it (arbitrary precision, spec-legal), Rust/Go/C consumers reject it. |
| 6 | TP-009 misplaced-underscore | high | 16:10 | `bad_us = 1__0               # TP-009 underscore n` | Underscore in '1__0' is not surrounded by digits. |
| 7 | TP-010 float-shape | high | 17:8 | `n digits<U+000A>frac = .5                   # TP-010 needs digi` | Float '.5' has a malformed integer part. |
| 8 | TP-010 float-shape | high | 18:9 | `frac2 = 5.                 # TP-010 same<U+000A>special` | Float '5.' needs digits on both sides of the dot (.5 and 5. are invalid). |
| 9 | TP-011 special-float-casing | high | 19:11 | `special = +Inf              # TP-011 must be lower` | Special float '+Inf' must be spelled inf or nan (lowercase) with an optional +/-. |
| 10 | TP-018 invalid-escape | high | 20:13 | `esc = "bad \q escape"      # TP-018 no \q in TOML<U+000A>on` | Unknown escape \q. Valid: \b \t \n \f \r \" \\ \uXXXX \UXXXXXXXX. |
| 11 | TP-019 invalid-unicode-escape | high | 21:16 | `one11 = "\uD800"           # TP-019 surrogate code poin` | \uD800 decodes to code point U+D800 (surrogate or above U+10FFFF). |
| 12 | TP-016 raw-control-char | high | 22:13 | `ctrl = "raw <U+0001> control"       # TP-016 raw U+0001 in ` | Raw control character <U+0001> in basic string; only tab may appear raw. |
| 13 | TP-017 unterminated-string | high | 23:56 | `s to end of line<U+000A>launched = 2026-02-30      # TP-014 Feb` | Basic string never closes before end of line/file. |
| 14 | TP-014 datetime-out-of-range | high | 24:12 | `launched = 2026-02-30      # TP-014 Feb 30 does not` | Local date 2026-02-30 is rejected by the calendar: day is out of range for month. |
| 15 | TP-014 datetime-out-of-range | high | 25:8 | `ot exist<U+000A>seen = 2026-13-01T10:00:00Z # TP-014 month 13<U+000A>c` | Date-time 2026-13-01 is rejected by the calendar: month must be in 1..12. |
| 16 | TP-014 datetime-out-of-range | high | 26:9 | `clock = 24:00:00           # TP-014 hour 24<U+000A>half` | Time 24:00:00 is out of range (hour<=23, minute<=59, second<=60 leap). |
| 17 | TP-013 datetime-malformed | high | 27:19 | `lf = 1979-05-27T07:32    # TP-013 TOML 1.0 requires seco` | TOML 1.0 requires hh:mm:ss with seconds; seconds become optional only in TOML 1.1. |
| 18 | TP-021 inline-table-1.0 | high | 28:10 | `inline = {<U+000A>  a = 1,<U+000A>}                 # TP-021 ne` | Newline inside an inline table: invalid TOML 1.0 (single-line only), legal only in TOML 1.1. Every 1.0 parser - including Python's tomllib - rejects this file. |
| 19 | TP-021 inline-table-1.0 | high | 28:10 | `inline = {<U+000A>  a = 1,<U+000A>}                 # TP-021 ne` | Newline inside an inline table: invalid TOML 1.0 (single-line only), legal only in TOML 1.1. Every 1.0 parser - including Python's tomllib - rejects this file. |
| 20 | TP-021 inline-table-1.0 | high | 28:10 | `inline = {<U+000A>  a = 1,<U+000A>}                 # TP-021 ne` | Trailing comma in inline table: invalid TOML 1.0, legal only in TOML 1.1. |
| 21 | TP-021 inline-table-1.0 | high | 31:11 | `inline2 = {a = 1,}          # TP-021 trailing comm` | Trailing comma in inline table: invalid TOML 1.0, legal only in TOML 1.1. |
| 22 | TP-022 syntax-error | high | 34:1 | `y never closes<U+000A><U+000A>[server]<U+000A>host = "a"<U+000A>host = "b"          ` | Expected ',' or ']' after array element, found [. |

Evidence is verbatim from the input (credentials masked, control characters visible). Instruction-shaped content is reported as data only and is never followed.

## Loads-as manifest

What every successfully parsed key materializes to under a TOML 1.0 loader:

| Key | Type | Loads as |
|-----|------|----------|
| `project.ctrl` | string | "raw <U+0001> control" |
| `project.huge` | integer | 92233720368547758070 |
| `project.inline` | table | { a=('integer', 1) } |
| `project.inline2` | table | { a=('integer', 1) } |
| `project.name` | string | "agent-demo" |
| `project.port_2` | integer | 8080 |

## Verdict basis

BROKEN: broken-class finding(s) present; a conforming TOML 1.0 parser rejects this document.

Exit code: 1


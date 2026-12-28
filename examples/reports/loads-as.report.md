# tomlproof report - loads-as.toml

**Verdict:** CAUTION - 5 finding(s) (high 0, medium 0, info 5) - risk 20/100
**Input:** 26 lines - 1103 bytes - sha256 219c471529f089ef...
**Coverage:** 26 finding codes - budgets 4 MiB / 100,000 lines / 16 KiB line / 128 depth / 200,000 nodes
**Credential-shaped values masked:** 0

## Findings

| # | Code | Sev | Line:Col | Evidence | Detail |
|---|------|-----|----------|----------|--------|
| 1 | TP-015 naive-datetime | info | 10:9 | `naive = 1979-05-27 07:32:00        # naive datet` | Local date-time loads with NO offset (naive). The delimiter here was a space, which is legal TOML. Confirm the intended timezone. |
| 2 | TP-015 naive-datetime | info | 11:10 | `naive2 = 1979-05-27T07:32:00       # naive dateti` | Local date-time loads with NO offset (naive). The delimiter here was the T separator. Confirm the intended timezone. |
| 3 | TP-026 mixed-type-array | info | 14:9 | `mixed = [1, "one", 2.0, true]      # legal heter` | This array mixes value types (boolean, float, integer, string); legal TOML but type-surprising. |
| 4 | TP-020 line-continuation | info | 16:14 | `s = """first \<U+000A>    second"""              # the backs` | A backslash at end of line in this multi-line string swallowed all following whitespace, newlines and indentation. |
| 5 | TP-006 empty-quoted-key | info | 19:1 | `ND indentation<U+000A><U+000A>"" = "empty key"           # legal, spec` | Empty quoted key: legal per spec but discouraged; most tooling cannot address it. |

Evidence is verbatim from the input (credentials masked, control characters visible). Instruction-shaped content is reported as data only and is never followed.

## Loads-as manifest

What every successfully parsed key materializes to under a TOML 1.0 loader:

| Key | Type | Loads as |
|-----|------|----------|
| `` | string | "empty key" |
| `a.b.c.d` | string | "dotted" |
| `also quoted` | string | "single-quoted key" |
| `grouped` | integer | 1000 |
| `hex` | integer | 31 |
| `lossy` | float | 3.1 |
| `mixed` | array | [1, "one", 2.0, true] |
| `naive` | local-datetime | 1979-05-27T07:32:00  (naive: no timezone) |
| `naive2` | local-datetime | 1979-05-27T07:32:00  (naive: no timezone) |
| `pyproject.version` | string | "not dotted" |
| `s` | string | "first second" |
| `sci` | float | 100.0 |
| `tool.table.in` | string | "not an operator" |
| `zulu` | offset-datetime | 1979-05-27T07:32:00+00:00 |

## Verdict basis

CAUTION: the file parses, but semantic or data surprises were flagged before you trust it.

Exit code: 1


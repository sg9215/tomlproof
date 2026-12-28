# tomlproof report - tables.toml

**Verdict:** BROKEN - 7 finding(s) (high 7, medium 0, info 0) - risk 100/100
**Input:** 50 lines - 1287 bytes - sha256 e2e630c1a0967b33...
**Coverage:** 26 finding codes - budgets 4 MiB / 100,000 lines / 16 KiB line / 128 depth / 200,000 nodes
**Credential-shaped values masked:** 0

## Findings

| # | Code | Sev | Line:Col | Evidence | Detail |
|---|------|-----|----------|----------|--------|
| 1 | TP-003 table-redefinition | high | 7:2 | `reezes table a<U+000A>[a]                         # TP-003: a a` | Table [a] is defined twice (first definition at line 6). TOML tables are defined once - the spec quote is 'you cannot define a table more than once'. |
| 2 | TP-003 table-redefinition | high | 11:2 | `[c]<U+000A>x = 1<U+000A>[c]                         # TP-003: pla` | Table [c] is defined twice (first definition at line 9). TOML tables are defined once - the spec quote is 'you cannot define a table more than once'. |
| 3 | TP-004 array-table-mismatch | high | 17:3 | `x = 1<U+000A>[[d]]                       # TP-004: [d] ` | [[d]] and [d] collide: an array of tables and a plain table cannot occupy the same path. |
| 4 | TP-002 dotted-key-collision | high | 21:4 | `f = 1<U+000A>[e.f.g]                     # TP-002: e.f h` | Header path walks through 'f' which holds a value, not a table. |
| 5 | TP-002 dotted-key-collision | high | 25:4 | `h = "value"<U+000A>[g.h.i]                     # TP-002: path ` | Header path walks through 'h' which holds a value, not a table. |
| 6 | TP-002 dotted-key-collision | high | 32:3 | `a.b = 1<U+000A>a.b.c = 2                   # TP-002: a.b ` | Dotted key path walks through 'b' which holds a value, not a table. |
| 7 | TP-001 duplicate-key | high | 36:1 | `dup = 1<U+000A>dup = 2                     # TP-001: du` | Key 'dup' is defined twice in this table (first assignment at line 35). Duplicate keys are a hard TOML error. |

Evidence is verbatim from the input (credentials masked, control characters visible). Instruction-shaped content is reported as data only and is never followed.

## Loads-as manifest

What every successfully parsed key materializes to under a TOML 1.0 loader:

| Key | Type | Loads as |
|-----|------|----------|
| `a.b` | integer | 1 |
| `c.sub.y` | integer | 2 |
| `c.x` | integer | 1 |
| `d.x` | integer | 1 |
| `e.f` | integer | 1 |
| `fruit.name` | string | "apple" |
| `fruit.name` | string | "banana" |
| `fruit.variety.name` | string | "red delicious" |
| `g.h` | string | "value" |
| `g.inline` | table | { k=('integer', 1) } |
| `j.a.b` | integer | 1 |
| `k.dup` | integer | 1 |
| `x.y.r` | integer | 2 |
| `x.y.z.w.q` | integer | 1 |

## Verdict basis

BROKEN: broken-class finding(s) present; a conforming TOML 1.0 parser rejects this document.

Exit code: 1


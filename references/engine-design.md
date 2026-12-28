# Engine design

One file, `tomlproof.py`, ~1900 lines, stdlib only, Python 3.10+.

## Scanner and grammar

A character-stream scanner (`Audit`) walks the document. The top
level alternates between: blank lines, comments, `[table]` /
`[[array-of-tables]]` headers, and `key = value` lines. Values
dispatch on the first character into: basic/literal strings (single
and triple-quoted), booleans, date-times (recognized by
`\d{4}-\d{2}-\d{2}` / `\d{2}:\d{2}` lookahead), numbers (decimal,
radix, floats, inf/nan), arrays (recursive, multi-line), and inline
tables (recursive). Line:col geometry is computed from a precomputed
line-start index with `bisect`.

## Error recovery - the difference from tomllib

`tomllib` is a validating parser: it stops at the first defect.
tomlproof must report EVERY defect in one pass. Each value parser,
on failure, records a finding and returns None; the caller recovers
by a bounded skip: strings skip to end of line; arrays and inline
tables skip to their matching bracket (depth-counted, bounded by the
file); the document loop then resumes at the next line. Recovery
artifacts are themselves bounded by the findings cap (400). This is
why one broken file yields 22 cited findings where tomllib yields one
message.

## The definition state machine

The registry tracks every table path as a `Node` with kind
(`table` / `aot` / `value`) and state (`implicit` / `explicit` /
`dotted` / `inline`):

- `[a.b]` auto-creates `a` as implicit; `[a]` afterwards may promote
  it to explicit (legal); `[a]` after `a.b = 1` is a TP-003
  redefinition; `[a]` twice is TP-003; `a = 1` then `[a]` is TP-002.
- `[[a]]` appends; new elements start with empty children; `[a]`
  colliding with `[[a]]` is TP-004. Children of an array-of-tables
  attach to the last element (the registry models that by resetting
  children at each `[[a]]`).
- Leaf values created from inline tables are marked `inline` and are
  frozen: any later extension is TP-003.
- Dotted keys (`a.b.c = v`) create `dotted` intermediates that refuse
  later `[header]` redefinition (TP-003) and value collisions
  (TP-002).

## Loads-as manifest

Every successfully parsed key is materialized into Python values
(pure parser output - no eval, no entities, no aliases in TOML) and
rendered with its TOML type name: `integer` (hex shown as its decimal
value), `float` (`1e2` -> `100.0`), `boolean`, `string`, the four
datetime families (naive ones annotated `naive: no timezone`),
`array`, `table`. Credential-shaped strings are masked BEFORE the
preview is built. The manifest is capped at 400 entries.

## Masking order - why it is load-bearing

Masking runs before windowing, not after. The first implementation
windowed the line first and masked the fragment; a window cut a
64-char hex token into a 40-char prefix that no longer matched any
credential regex, and the fragment leaked into the committed report.
The regression test `test_committed_reports_never_contain_fixture_
credentials` pins the fix: the whole surrounding line is masked, then
the evidence window is sliced from the masked text. The same order
protects stdout summaries, both report formats and finding details.

## Determinism

Reports contain no timestamps and no randomness: same input bytes ->
byte-identical md and json reports. CI regenerates the committed
example reports and diffs them; a second regeneration is diffed
against the first.

## Budgets (all fail-closed)

4 MiB bytes, 100k lines, 16 KiB single line, 128 nesting depth,
200k nodes, 400 findings, 400 manifest entries. Budget violations
exit 2 with a message on stderr; they never hang. Depth is enforced
in the recursive value parser; the node budget counts every parsed
value.

## Differential testing

`tests/test_differential.py` (Python 3.11+) asserts two invariants
against tomllib on a corpus of valid and invalid documents: every
text tomllib parses leaves us with no broken-class finding, and
every text tomllib rejects leaves us with at least one broken/refuse
finding. Two documented divergences are asserted explicitly: leap
seconds (spec-legal, tomllib rejects) and int64 overflow (Python
loads it; we mark a portability caution).

# Example reports

The five fixtures and their committed reports:

| Fixture | What it demonstrates | Verdict |
|---------|---------------------|---------|
| `clean.toml` | every legal construct: hex/octal/binary, underscores, all four datetime shapes, arrays-of-tables, quoted keys | CLEAN |
| `loads-as.toml` | valid but surprising: `0x1F` -> 31, `1e2` -> float 100.0, naive datetimes, the space-as-T, line continuation, empty key, mixed array | CAUTION |
| `broken.toml` | the trap tour: truthy refugees, leading zeros, overflow, underscore shapes, float shapes, Inf casing, escapes, surrogate, raw control, unterminated strings, calendar rejections, seconds required, inline-table 1.1 traps, unclosed array, duplicate key | BROKEN |
| `tables.toml` | the definition state machine: dotted-created tables redefined, duplicate headers, value/table collisions, AOT mismatch, inline immutability - plus the legal counterparts | BROKEN |
| `hostile.toml` | injection-shaped strings and comments (flagged as data, never followed) and credential-shaped values (masked in every surface) | CAUTION |

Regenerate everything byte-for-byte:

```
bash examples/make-examples.sh
```

CI re-runs this and diffs against the committed reports - a second
run must be identical too (determinism proof).

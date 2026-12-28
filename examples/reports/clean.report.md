# tomlproof report - clean.toml

**Verdict:** CLEAN - 0 finding(s) (high 0, medium 0, info 0) - risk 0/100
**Input:** 53 lines - 1041 bytes - sha256 83909111dd6f40fd...
**Coverage:** 26 finding codes - budgets 4 MiB / 100,000 lines / 16 KiB line / 128 depth / 200,000 nodes
**Credential-shaped values masked:** 0

## Loads-as manifest

What every successfully parsed key materializes to under a TOML 1.0 loader:

| Key | Type | Loads as |
|-----|------|----------|
| `alarm` | local-time | 07:32:00  (naive: no timezone) |
| `birthday` | local-date | 1979-05-27  (naive: no timezone) |
| `checksum` | integer | 3735928559 |
| `enabled` | boolean | true |
| `flags` | integer | 10 |
| `limit` | float | 100.0 |
| `mask` | integer | 493 |
| `matrix` | array | [1, 2, 3] |
| `nap` | local-time | 07:32:00.500000  (naive: no timezone) |
| `neg_inf` | float | -inf |
| `nested` | array | [[1, 2], [3, 4]] |
| `notanumber` | float | nan |
| `port` | integer | 8080 |
| `ports` | array | [8000, 8001, 8002] |
| `positive` | float | 0.5 |
| `published` | offset-datetime | 1979-05-27T07:32:00+00:00 |
| `ratio` | float | 0.25 |
| `readable` | integer | 1000000 |
| `retries` | integer | 3 |
| `server.auth.token_lifetime` | integer | 3600 |
| `server.host` | string | "localhost" |
| `server.literal key` | string | "also fine" |
| `server.quoted key` | string | "value" |
| `shipped` | offset-datetime | 1979-05-27T00:32:00-07:00 |
| `tags` | array | ["a", "b", "c"] |
| `temperature` | float | -12.5 |
| `timeout_s` | integer | 30 |
| `tiny` | float | 6.626e-34 |
| `title` | string | "service-config" |
| `users.name` | string | "alice" |
| `users.name` | string | "bob" |
| `users.roles` | array | ["admin"] |
| `users.roles` | array | ["reader"] |
| `written` | offset-datetime | 1979-05-27T07:32:00.999999+07:00 |

## Verdict basis

CLEAN: no findings; the document parses cleanly as TOML 1.0.

Exit code: 0


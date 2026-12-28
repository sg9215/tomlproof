# Changelog

All notable changes to this project are documented here. The format
follows Keep a Changelog and the project adheres to semantic
versioning.

## [1.0.0] - 2026-12-28

### Added

- First release: a hand-rolled, spec-accurate TOML 1.0 audit engine
  with error recovery - reports every defect with line:col evidence
  instead of stopping at the first one.
- 26-code finding taxonomy (TP-001..TP-026) across six families:
  keys, numbers, datetime, strings, structure, data hygiene.
- Loads-as manifest: every key's materialized TOML type and value
  (hex/octal/binary shown as their decimal values, `1e2` as a float,
  naive datetimes annotated, credential-shaped values masked).
- TOML 1.1 portability radar: newlines/trailing commas in inline
  tables, optional seconds, `\e` - legal only in 1.1, reported as
  broken-for-1.0 with the reason in the remedy.
- Definition state machine for tables, dotted keys, array-of-tables
  and inline-table immutability (TP-001..TP-004).
- Credential masking before windowing in every surface (stdout,
  evidence, both report formats).
- Injection-shaped content flagged as data (TP-024), structurally
  unable to alter verdicts.
- Deterministic md+json reports with stable exit codes 0/1/2.
- Fail-closed budgets: 4 MiB / 100k lines / 16 KiB line / 128 depth
  / 200k nodes / 400 findings / 400 manifest entries.
- 288 tests including differential agreement with Python's tomllib
  (3.11-3.13) and two documented divergences (leap seconds, int64
  overflow).
- Five example fixtures with committed, byte-replayable reports.
- CI: Python 3.10-3.13 matrix, example byte-replay, determinism
  diff, taxonomy pin, masking proof, read-only proof.

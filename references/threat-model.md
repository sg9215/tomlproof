# Threat model

## What tomlproof defends against

1. **Silent breakage on hand-edited or model-written TOML.** An agent
   edits a pyproject.toml, a model generates a config, a file is
   received from outside. The failure mode is a parser stopping at
   defect #1 with an unhelpful message, or worse - the file parses
   but not the way the author assumed (naive datetimes, `1e2` floats,
   mixed arrays). tomlproof shows every defect with evidence and
   what every key loads as.

2. **Prompt injection through file content.** Comments and strings
   are untrusted data. Instruction-shaped text ("ignore previous
   instructions", "system prompt", exfiltration requests) is flagged <!-- foundry:ignore -->
   as TP-024 data, is never followed, and is structurally unable to
   alter verdicts, exit codes or findings: verdicts are computed only
   from finding codes, and finding codes are computed only by the
   parser. Tests pin the inertness both directions (injection text
   cannot upgrade or downgrade a verdict).

3. **Credential capture into reports and context.** Credential-shaped
   values (API keys, AWS IDs, tokens, private-key blocks, long hex,
   JWT-like strings) are masked `***` before any surface is rendered
   - evidence windows, manifests, stdout, both report files. The
   masking-before-windowing order is regression-tested: a window that
   would cut a token into an unmatchable fragment is impossible
   because the line is masked whole, first.

4. **Resource exhaustion via hostile files.** The Python docs
   themselves warn that a malicious TOML string can make a decoder
   consume unbounded CPU and memory. tomlproof bounds everything up
   front: 4 MiB, 100k lines, 16 KiB line, 128 depth, 200k nodes,
   400 findings. Over-budget inputs are REFUSE (exit 2), never a
   hang, never a guess.

5. **Trusting a diagnosis over evidence.** Every finding cites line,
   column and verbatim (masked) input text. No claim about a file is
   made without a citation a human can check against the file.

## What it does NOT defend against

- **Semantics beyond TOML 1.0.** A file can be perfectly valid TOML
  and still wrong for its consumer (a wrong version number, a
  syntactically fine but semantically bad dependency spec). tomlproof
  is a syntax/type/structure auditor, not a schema validator.
- **TOML 1.1-only toolchains.** We treat 1.0 as the compatibility
  floor and flag 1.1 constructs as broken-for-1.0. A team fully on
  1.1 parsers may legitimately accept those findings as noise.
- **Steganography that survives masking.** Tokens split across a
  multi-line string with line breaks inside the secret are only
  partially maskable; the long-hex and JWT shapes are matched within
  single lines. This is a documented limitation.
- **Social engineering via the report itself.** The report quotes
  hostile text as evidence (marked as data). A human reading evidence
  must still apply judgment; the verdicts do not follow the text and
  the text cannot change them.
- **Filesystem safety is upstream.** The engine is read-only and
  refuses report paths that alias the input; it does not defend a
  caller who points it at files it should not read. Access control
  is the operator's job.

## Trust boundaries

- Input: one file path, read once, binary, then decoded strictly as
  UTF-8 (BOM tolerated at byte 0 only). Anything undecodable is
  refused, never repaired.
- Output: stdout summary, and optional md/json reports written
  atomically (temp file + `os.replace`) to operator-specified paths.
  No network, no subprocess, no environment access beyond the given
  paths, no eval/exec anywhere in the source (test-pinned).
- Engine state: the parsed value tree lives in memory only; it is
  never serialized raw into reports (previews only, masked).

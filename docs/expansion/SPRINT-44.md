# Sprint 44 — Native dedicated encoder, memory admission and Debian packaging

Base `9d441ed86b3d5a37fc5ce54dc771586550d1affa`.
Exact observed native binary SHA
`4069ce832681d905a057eb2d4fde34268e1c7914752276fc747f975b38ca6086`;
492/492 native and 53 independent tests. Actual CLI, CPU constraints and
optimization/feature registry regressions passed.

- Official pinned Sentence Transformers MiniLM-L3-v2 (Apache-2.0) actual
  69,569,488-byte weight artifact, true three-layer BERT encoder, 56
  tensor roles and native WordPiece, mean/L2 384-dimensional vectors.
  Seven actual text inputs, all 2,688 independent full graph coordinates
  compared (max absolute 7.8324e-7 within 1.5e-4 tolerance; minimum cosine
  0.999999999999769), exact tokenizer IDs, 14 refusal cases, originals
  unchanged. This is genuine single-input local native embedding, not a
  fabricated generative vector. Per-token vectors, batch, API, broader
  model/semantic quality remain separate gates.
- **C13-R5 scoped CPU downshift:** exact real Qwen base context512 when
  admitted, context128 under smaller cap, voluntary interactive context128.
  All three actual outputs [271], exact same prompt/output and arithmetic,
  no truncation. Ready reservation reduced by 9,449,472 bytes, independent
  workspace/KV tier accounting and explicit GPU0, three semantic/budget
  refusals, actual finite unavailable thermal/energy refusals. No physical
  OS setting change, observed RSS/energy/speed claim or hidden fallback.
- Actual exact S44 Debian development package `altra-dev`: two
  byte-identical archives under restrictive umask, 3,361,552 bytes, all
  16 payload files checked, actual rootless extraction and native doctor
  /reference Tiny eight output IDs. Six refusals. Exact observed source
  and build provenance retained, no model/SDK/runtime scripts bundled.
  Unprivileged private dpkg transaction correctly refused root ownership
  and remained not-installed. Actual ELF DT_RELR implies libc6>=2.36;
  current observed glibc2.41. No administrator install, distribution,
  other package manager, physical older ISA or release qualification.

# Sprint 46 — Exact native chat ABI, reranking, embedding HTTP and CPU admission

Base `3131894a523b0fb02967611cb49c10a4bb39bc14`.
Exact final integrated native binary SHA-256
`db715a7cd508980d5cbf1474953eeb74efa04dafd1b5ba69b2d2511db545ca69`;
500/500 native and 53/53 independent tests, actual CLI, feature inventory,
CPU constraint and optimization regressions passed. The initial candidate
correctly failed strict JSON parsing because rerank serialized a literal
backslash-newline after the JSON close. A one-line native framing repair
was made; unchanged final actual witnesses below passed, with no client
workaround or relaxed criteria.

- **C18-R4:** actual native API all required scoped operations: separate
  35 application export +5 hook shared library, caller-owned buffers,
  exact metadata-only Qwen3 template handle with render/count/IDs and
  explicit thinking, genuine MiniLM embeddings, Tiny tokenize/count,
  native batch, callback and config introspection. Final shared library
  byte-identical to first candidate (`4e978334fca51a306e8f0dc62afb8603c01faf2e341c3a9f3a425f9135af5ed8`),
  all package hashes and exact generated header, actual C11 all three
  paths; nine native CLI chat render/ID cases, fifteen malformed and
  eighteen insufficient-buffer refusals, actual per-owner lifecycle.
  MiniLM 2,304 CLI-identical F32 outputs and legacy callback/multi-lane
  and simultaneous owner threads passed. No arbitrary Jinja, shared
  handle concurrency or general ABI/platform claim.
- **C19-R2** actual native MiniLM cosine rerank, three real query sets
  and 11 independent model pair scores, worst abs error 7.8361e-8,
  exact ranks/repeated JSON, stable ties and permutation-invariant
  scores; nine atomic refusals and exact original source. Scores are
  affine-normalized cosine, not calibrated probability or cross-encoder.
- **C19-R3** exact official MiniLM native authenticated loopback service
  and newly built offline installed dependency-free SDK. Five actual
  schema routes/16 responses, 384D normalized values and rerank scores
  exactly native CLI, input usage16/23. Actual measured latency279/381ms
  and Linux RSS109,047,808B matches independent kernel observation;
  one immutable69,569,488B snapshot. Inherited SDK compatibility passed,
  auth/model/format/bounds/refusals, no external provider.
- **C16-R4** actual Qwen3 multi-turn native CLI/HTTP: complete first
  reasoning+answer99 output IDs, actual prior answer/typed reasoning
  in next request, exact 51 prompt IDs (first18) with prior reasoning
  elision and omitted-history differential, second disabled-thinking
  24 exact output IDs and explicit cap-incomplete result, three refusals.
  Earlier actual structured/FIM and Qwen2 returned tool/error-loop
  witnesses retained. No mixed model or external agent-host compatibility.
- Actual exact official Qwen mmap or sealed-read ordinary route,
  same [271] greedy, admitted totals968,096,608/1,644,856,000 bytes,
  two one-byte-under pre-content refusals, unchanged exact source,
  direct mode explicitly refused. Actual physical 4KiB mlock/VmLck
  readback/unlock, full-model refused actual8MiB host cap, lower-limit
  child refusal. No unsupported direct IO/full-model lock assertion.
- Actual pre-execution Debian runtime floor check for exact prior
  S44 package, loader/glibc2.41 vs required2.36, ten mismatch refusals;
  actual final native doctor CPU feature intersection independently exact
  for nine inherited CPUs and actual one-CPU affinity. No compiled
  profile/older ISA/other OS or physical GPU proof inferred.
- Actual final explicit scoring-only dense attention diagnostic passed
  stringent **frozen four-position gate**: 512,000 normalized LP values,
  four exact greedy IDs, KL all <4e-14, max abs per position
  6.724e-7/1.653e-6/1.398e-6/1.245e-6. Former position-four KL
  .0011078 → 1.474e-14. Exact independent 81,920 rotary,
  2,560 QK/probability and 65,536 V components. All old native mode
  logit SHA arrays unchanged; no default change. Whole-model, context,
  task-quality and physical backend/competitive performance gates remain
  held pending actual wider validation.
- Hardened hosted schema validation: six exact official CPython3.12
  Linux test-only JSON Schema/transitive wheel pins, verified official
  PyPI wheel hashes and actual independent offline installation,
  six exact OSV queries with no active matches returned (not a
  complete security declaration), actual 375 component schemas
  validated across 15 OpenAPI documents. Pinned environment verified
  exact S46 native Tiny OpenAPI ten routes/24 requests, actual
  output IDs [9038,2501]. Mandatory new native MiniLM/Qwen JSON
  tests now use the hash-pinned existing SDK-build environment;
  no new runtime dependency.

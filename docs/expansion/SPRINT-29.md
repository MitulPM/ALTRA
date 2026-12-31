# Sprint 29 — Operator controls, native telemetry and application boundaries

Base: `04e809c210a315cb7151aac108273faffaa2e86e`.
Exact integrated native binary: `c30a25fe1924b535b6b9e7d33414b848e4e41c98416cf2d76067511a7ec89c6d`.

**67/180 accepted (37.2%), 81 partial, 32 open.** Two of the fixed 83 partial
cohort are closed (C24-R3, C26-R5); two previously open optional experience
bundles C27-R1/R3 are accepted from in-flight work. Subsequent work prioritizes
the remaining 81 original partials: see [cohort ledger](PARTIAL-CLOSURE.md).
No public release, tags, model weights, frozen v8 or benchmark recipe changed.

## Actual qualification

- Native: complete check, build, 449/449 tests. Independent 47 tests,
  reviewed inventory. CLI contract: 255 verbs, 265 forms, 48 stable.
- Queue v1.1: 80 actual schema-validated Tiny/Qwen responses, actual native
  enqueue/start/prefill/first sampled token/finish timestamps, owner-scoped
  details and aggregate metrics, independently recomputed latency and
  throughput, real mapping/workspace and slots; stale source faulted health.
  Existing queue fairness/expiry/cancel and actual token output preserved.
  First sample is not network TTFT, no continuous batching or sensor fabrication.
- Candidate lifecycle: old archive SHA
  `40c09f72511448f6e8c74682812aa76a3cf5d0a1e9443ca282d2a87b9d59da6a`,
  candidate archive SHA
  `a3b1eb21a523317c9ab070b6355803338f01b32e34755d4c846dfb5e60fb9ba7`.
  Actual separate local installation and Tiny output
  [263,931,29892,727,471,263,2217,7826], same reproducible failure output,
  byte-identical repack of same built binary; actual native receipt-gated
  stage and exact CAS promote, exact installed rollback, 10 refusal checks,
  original model/cache preserved. Disposable test receipt's review status
  is not actual user review or signature. No public publication.
- Native interactive Qwen actual Chinese UTF-8 streamed in a controlling PTY.
  Ctrl-C after 1 of 16 generated tokens, actual 136.6ms boundary in this
  witness, no partial history update. In-process regenerate with edited
  token cap matches native CLI text, 19 prompt tokens and 4 output tokens;
  unknown settings/identity/control/context refused. Prior Tiny actual PTY
  cancel and redirected legacy output/history/preset checks pass.
- Native explicit private conversation transfer: actual exact Tiny and
  Qwen start+imported continuation [9038,9038] and [14582,374] respectively.
  Exact source revisions/copy hashes, unchanged source, no overwrite, wrong
  owner/symlink/tamper/stale digest/unknown attachment suffix refusal and
  actual explicit logical erasure. No physical secure erase or general attachments.
- ABI v2: separate native library with 23 actual application exports plus
  five runtime hooks, same 11 previous API exports; two separate builds
  byte-identical SHA `99f9ec3e2d155f051b1d7568608766125265c813daf368ac84a2fa7903d2e7ed`,
  generated header and all 10 package hashes passed. Native C11/ctypes greedy
  [2501,263,931], seeded [727,471,263] match integrated CLI, pull equals batch,
  distinct owner-affine sampler/sequence and transactional/cancel/reset.
  No unqualified callbacks/async cancellation or additional model families.
- Real bounded tuning: scalar vs fast/q8a measured 1.70x/7.72x median compute
  ratios in these concurrent local witness trials, NOT whole-engine or
  competitor benchmarks. Both exact quality gates fail on state/logit
  fingerprints, **neither applied**. Both forged eligible receipts fail
  fresh remeasurement, registry stays unchanged. Positive exact-parent CAS
  unit test passed; no real successful tune application/rollback claimed.

Hosted Sprint28: five other workflows green including dense/SmoL context,
Qwen, ARM64 and MoE. Native Linux CI stopped because the new converter oracle
invoked system Python before its pinned NumPy environment was prepared.
Moved the existing checksum-pinned numeric oracle environment initialization
earlier and reused it for both converter and reference oracles, no new runtime
dependency or weakened gate. New qualification workflow exercises actual old/new
candidate build and installed rollback; hosted status separate.

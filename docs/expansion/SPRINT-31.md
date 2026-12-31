# Sprint 31 — Transport, visibility and guarded tool workflows

Base: `82238058b125234b5fcc1fb24dae3f9fd260dee1`.
Exact integrated native SHA-256:
`d11a4fc31547bbe05056f34a8726dd21d5ba3de57759a4fe2eddb331e06503e9`.

**71/180 accepted (39.4%), 77 partial, 32 open.** Six original partials of
83 closed, 77 remain. Newly closed C24-R6 and C28-R6; other additions
remain partial until their whole gate is evidenced. No release, physical
accelerator claim, credential access or change to frozen v8/model originals.

## Actual integrated evidence

- Native check/test/build: 462/462 native, 47 independent tests, reviewed
  dependency inventory. CLI contract 270 commands, 280 forms, 54 stable.
- Scoped native HTTP transport: 60 actual requests (18 Tiny, 42 Qwen),
  strict malformed/body/context/model/auth and error handling. Three actual
  slow-trickle read timeouts 5.003–5.009s. Real Tiny synchronous disconnect
  stops after 2/64 prefill boundaries; Qwen raw, Chat, Responses and Messages
  stop 1–2/59–64, subsequent ready/generation exact. Read-only synthetic real
  TCP unread-peer witness invokes same production stream_write, prefix then
  refusal of 16MiB at 200.934ms against 200ms absolute deadline. Not model
  output or hard interruption benchmark. Existing actual Tiny HTTP/Completion SSE, Qwen 32 Chat sync + 40 wire sync, genuine Chat and wire SSE with stale-copy/cancel, and actual lifecycle/router A→B→A regression all pass. Independent native Tiny/Qwen 24+24 OpenAPI responses pass. No silent network/model fallback. Separate prefix-cache service still lacks per-token peer cancellation; C15-R4 remains partial.
- Actual Tiny catalog state and Qwen native queue owner/admin read-only GET,
  explicit unknown sensors, strict model identity/scope and five malformed
  responses refused, no raw/credential echo, no mutation. Auto-plan actual
  Tiny scalar and Qwen q8zen4 with one worker, minimum context5, exact ordinary
  immutable plan receipt and independent digest, reason for selection; no
  inference or configuration mutation.
- Typed feature inventory revision2: 173 controls, 126 ordinary typed domains
  and explicitly separate diagnostics. Actual Tiny and Qwen requested/active
  state, CPU arithmetic, worker cap, F32 KV and inactive greedy sampling
  filters, unknown flag refusal. Prior exact feature inventory/runtime witness was updated for additive fields and passes. Broad config/SDK/env consolidation separate.
- Four deterministic native parser mutation domains; prior focused native
  guarded tests 4/4. Independent actual 353 process cases on exact integrated
  binary, corpus SHA
  `d958b2e486330dc6831d364ac99d736e563c37212210c64d397eb5f194586693`,
  zero unexpected exits/timeouts/crashes. Actual local ASan attempted on
  independent source branch: missing compiler-rt link, zero executed, no
  sanitizer pass. New fast native/ARM CI gates separate expensive models and
  external hardware/agent certification; hosted exact run pending.
- Native gated fetch (explicit HF repo/revision/file/digest/bytes/authority,
  secret via anonymous curl stdin config): actual two local synthetic
  servers and two live descendant curl argv/env/executable observations,
  token/signed URL absent, initial auth received, redirected bearer absent,
  exact direct/redirect payload digest and 4MiB SIGINT resume; 19 refusal
  cases. Original public acquisition regression six refusals passes.
  First test's worker-child discovery failed due hidden /proc task tree,
  corrected to verified PPid/executable observation before actual pass.
  No real gated provider or owner token accessed; no additional model weights.
- Actual constrained Qwen call under finite closed tool grammar: official
  pinned Qwen, exact native prompt identity 225 input IDs, 19 actual output
  IDs, three unequal legal native-logit branches, valid status call
  `{"level":1,"ok":true}`; actual client result roundtrip with 271 prompt
  IDs and native continuation [785,9104]. Two native same-request invocations have distinct call IDs, wrong request/receipt/result and four unbounded/unsupported pre-I/O cases refused. No external execution or repaired invalid
  model output. Multiple/parallel calls and broader server tool items still
  incomplete.

All five Sprint30 hosted qualifications were green, including the actual
quantization and Qwen longer-context/wire lanes. The new candidate has local
proof only until its own hosted runs finish.

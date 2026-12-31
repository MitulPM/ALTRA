# Separate draft cache precision

Explicit native Tiny raw-ID CPU separate draft generation now supports
`--draft-kv f32|f16|bf16` (default f32). The direct
`tiny-draft-verify` argument also accepts those names. Both draft K and V use
the selected precision. The target always retains its original flat F32 state
and independently verifies each committed greedy token. The draft's context
and memory reservation, weight identity, explicit worker policy (default one), confidence limit,
depth, deadline and reject-only fallback remain explicit. A reduced-precision
draft may make different proposals and be rejected; its results never override
the target.

The original flat F32 draft is unchanged. Explicit F16/BF16 stores real u16
planes in native 16-token pages and decodes only the requested 48-value head
slice during causal attention. Only committed draft state is retained;
speculative windows copy the raw typed committed prefix, execute in an
independent temporary cache, and discard it once the target verifies. No
persistent cache or full-size F32 shadow cache is created. Finite encoding
failure refuses inference rather than silently expanding precision.

Admission reserves two complete draft payload capacities (authoritative
and trial), with conservative existing graph workspace and target reservation.
Typed page rounding is included: one 6×288×16×2×2 page is 110,592 bytes.
Draft context11 reserves one page, context128 eight pages (884,736 bytes per
state). Actual allocated page payload may be below reserved capacity;
`ALTRA draft-state` and typed-only `ALTRA draft-kv-final` stderr records
distinguish allocation and reservation. These are KV payload bytes, not
whole-process RSS or physical memory savings.

The ordinary CLI remains exact pinned Tiny target, separately verified
Tiny-compatible draft header and weight SHA. Independently verified converted
Q4_K FFN-down and exact Q8 variants are supported on this narrow path. Any
unsupported device, worker policy, dtype, shape/tokenizer or inconsistent context
is refused. The independent pinned GGML + NumPy full-graph oracle verifies
proposals and confidence within a predeclared absolute probability tolerance,
actual target commits, page crossing, deliberately mismatched proposals,
confidence refusal and exact joint budget. No speed, universal reduced
precision quality, GPU, asymmetric K/V, trained draft or general model claim.

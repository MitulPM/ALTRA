# Explicit native MoE resident HTTP CPU route — pending actual hosted proof

Base develop `e63e312`. Source and bounded synthetic proof only; the exact
8.87GB official model is not locally available. Do not claim actual resident
MoE generation or performance until the dedicated hosted witness succeeds.

`serve-local-moe-compat /absolute/official.gguf 0 <connections>` is a separate
opt-in native raw-token CPU service, not a new general API or model routing
policy. It reuses Tiny's authenticated HTTP framing, bearer validation,
loopback-only binding, absolute read/write deadlines, no-store response
format, finite serial connection cap and ordinary local lifecycle. The
MoE-specific parser retains identical JSON/framing limits, only admits the
exact 65536-token vocabulary, 64 input/16 output token limits, and refuses
unsupported parameters. OpenAI endpoints explicitly return 404; no text,
tool, agent, stream, GPU, automatic fallback or remote service support.

The official size, complete trusted SHA256 and original stat snapshot are
verified once on the same retained regular FD used during all inference.
The descriptor graph and bounded header prefix stay resident, not all
weights: selected weights continue to be read through bounded positional
reads. Ordinary file path and retained descriptor identity are checked
before dispatch and after each full request; individual token execution
keeps existing FD stat and byte-budget checks. A discarded actual startup
token smoke precedes readiness. Fresh state is constructed for each
request by the unchanged compatibility generation logic, with a 512 MiB
observed host-memory admission threshold on startup and each request,
16 MiB max read range, 2 GiB per-token read cap and 128 MiB state cap.
The finite 30s generation deadline is checked before and after each
complete token; not a mechanism to interrupt a blocking syscall. A
deadline or changed model returns an error without publishing tokens.
No partial generation or hidden KV reuse. Explicit CPU compatibility
still commits the full generated sequence (including final/EOS), and the
response verifies committed-count and EOS semantics. CLI compatibility
uses the same generation body with deadline=0, preserving previous
no-deadline behavior.

## Local qualification

- Source check passed.
- Native focused MoE 3/3, local HTTP 7/7, HTTP CLI 1/1 passed.
- New synthetic actual positional-file Q8 two-layer compatibility graph
  witness repeats generation fresh after another prompt, verifies exact
  same emitted IDs, byte/routed counters, committed count, expired deadline
  refusal, and retained FD pathname replacement detection. Private
  fixture-only Program construction is not a production admission route;
  ordinary open_verified still requires exact official size and full SHA.
- Exact native raw reply validation and strict MoE vocabulary/shape/auth
  parser tests, all 35 independent Python tests passed.

## Actual hosted gate (not yet run)

Dedicated workflow `moe-resident-qualification.yml` is explicitly
triggered by its own path update or dispatch. Uses approved native BLOOD
0.0.28 release SHA, exact official LiquidAI checkpoint revision
145e98524a2ed11d35a45e0080febcee063749b6, bytes 8868428480 SHA256
3c16f68b363abb19ce4a210e1c6814703f703a3449ca66e79132c89a506a6f20, and
official pinned llama.cpp b13368 release SHA. No weights uploaded;
artifact only contains raw report.

The shared resident task harness adds a constrained MoE-only mode:
```
python3 tests/qualify_resident_cpu.py --profile lfm2-moe-q8 \
  --mode x86-q8-moe-comparator --repeats 5 --timeout 180 \
  --altra /absolute/altra --server /pinned/llama-server \
  --model /exact/LFM2-8B-A1B-Q8_0.gguf --output /new/moe-resident.json
```

Pin both engines and identical client to one logical Linux CPU affinity,
one warmup and five alternating measured pairs per unchanged frozen case.
Retained Program/model startup/hash/health and shutdown are untimed;
same resident client request to parsed completed JSON response boundary,
actual raw token arrays and no-history/fresh cache observation. Additional
untimed actual capability, unauthorized, unsupported OpenAI, invalid token
ID and oversized max-token requests are strict. Both frozen cases must
exactly match all five measured pairs plus warmups and have stable hashes
and cleanup. Report all samples, medians/spread and explicit mismatches.
ALTRA still commits final generated token internally; llama may not,
and selected weights streamed vs model mapping, implementation, and
response payload differ. This compares completed-task latency only,
not matching phase internals, cold model, sustained load, laptop/GPU or
total v8 performance acceptance. No speed ratio or winner is emitted.

Native build subsequently succeeded. Actual local executable refused the
valid wrong-model Tiny fixture, absent bearer, invalid port and zero
connections without listener readiness or token disclosure (4/4).
Existing default Tiny loopback HTTP, OpenAI subset and SSE real regressions
all passed. Generalized resident harness requalified Tiny 15/15 measured
plus 3 warmups exact against pinned llama.cpp; actual raw receipt
`tiny-resident-regression.json`. This confirms no observed Tiny-route
regression, not the full MoE endpoint; actual MoE remains hosted-only.

Actual hosted result: run 52924529832 passed 10/10 exact measured pairs
and warmups. [Raw report](../evidence/sprint-21-moe-resident.json).
Native medians 1.889914016 and 2.363373157 seconds; reference 0.333471172
and 0.394569709 seconds. Completed-request boundary matched, internal
phase and full v8 performance gates false. Native is slower.

# Tenth integration pass — exact SIMD, tokenizer surfaces and installed parity

Base 7cd58947054ab3414ac10e524828d2f6f7f93414.

## Native proof

- Signed integer `i8x16.sdot` Q8 activation matvec replaces the per-byte
  scalar loop. Exact widened integer groups, 4× smaller activation pack,
  original block-sum and lane floating accumulation order preserved. Scalar
  fallback arithmetic retained as independent regression oracle.
- [Matched resident benchmark](RESIDENT-CPU-WITNESS.md) records failed
  default scalar quality and 15/15 exact explicit Q8 comparator mode.
  [Optimization evidence](Q8-SIMD-WITNESS.md) records three-way paired
  native ALTRA baseline/candidate and pinned llama.cpp. All 15 measured
  outputs and three warmups exact; paired median latency reduction
  78.96–85.64% on this narrow cloud CPU task. llama.cpp still faster on
  all three case medians. Official dense LFM compatibility raw BOS/Hello
  unchanged. Physical GPU and frozen full performance gate remain open.
- Real tokenizer-info, token-count and detokenize-stream in BLOOD.
  [Actual three-model witness](../evidence/sprint-15-token-api.json):
  exact independent raw metadata/template fingerprints, split UTF-8
  bytes and text, 12/12 malformed/incomplete refusals, 12/12 token count
  matches. C06-R4 and C06-R6 close for admitted tokenizer schemes, while
  broader family coverage and SDK/HTTP remain separate.
- Ordinary local OpenAI completion endpoint accepts bounded text as well
  as raw tokens using the exact admitted vocabulary and native tokenizer;
  correct BOS policy, usage, nonstream and actual SSE. Other APIs are
  still explicitly unsupported. No external network/client fallback.
- Installed `host-session-proof` invokes the same three actual regression
  functions as the native tests separately from heavy compiler process;
  preserves original admission, 256 MiB headroom, mapping identity,
  oversized workspace refusal/recovery, dense ownership checks.
  Direct host native tests still required. This addresses prior macOS
  NoCapacity observations without lowering the capacity gate; the precise
  allocation-time pressure cause has not been established.
- Actual macOS shared/static C ABI passed; Windows DLL strict export gate
  remains failed because the pinned compiler exposes five unprefixed
  runtime aliases as well as the required twelve. New independent
  verifier collects function-level observations only if exactly the
  known aliases are present, then returns a strict failure, never
  acknowledges export acceptance or accepts arbitrary extra symbols.

Raw timing and failed evidence retained. Full MoE frozen five-pair
quality reruns after signed SIMD code change. Main, versions and
published artifacts untouched.

Integrated source check, **368/368 native BLOOD tests and 29/29 independent
harness tests**, full native build passed. Installed host-session-proof 3/3
on real Linux capacity. Integrated actual three-model tokenizer witness
re-executed and passed; 20 authenticated text/raw OpenAI connections,
actual text/raw SSE and disconnect/model-mutation refusal, and 14 native
HTTP checks passed. No production release or external Cloud GPU claim.

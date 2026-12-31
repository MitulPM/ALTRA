# Sprint 30 — Close conventional quantization partials

Base: `356fb8ed5954d70caa4cf4aa9d1af4da3073dda7`.
Exact integrated BLOOD executable SHA-256:
`447306cb1c3a82247ba30aa14ed61a837ddae8c7a3688471165d46a082fe02bf`.

**69/180 accepted (38.3%), 79 partial, 32 open.** Original partial cohort:
4 of 83 closed, 79 remaining. C02-R2 and C05-R2 close from the actual
complete conventional recipe scope. Keep typed KV, CPU platform, broader
role/backend and tool-bearing API requirements partial. Frozen v8, all 180
requirements, published tags/releases and model originals unchanged.

## Actual local qualification

- Full native check/test/build, 454/454 native tests, 47/47 independent unit
  tests, reviewed dependency inventory. Exact native CLI inventory: 263
  commands, 273 forms, 51 stable commands.
- Whole native conventional CPU graph proof: nine real mixed derived Tiny
  models, 22,464 complete selected packed rows byte-for-byte exact against
  pinned official b13368 libggml-base
  (`7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157`).
  Each full 32,000-logit graph finite, 288,000 total; max absolute independent
  error 2.003e-5, actual output [263,931] matches independent model in each.
  Existing Q8_0 native whole model and actual reference-exact Q8_1/Q8_K
  intermediate rows; these are not executable GGUF weight recipes.
- Ten supported high precision derived F32/F16/BF16 target recipes, actual
  17,280 entire selected packed rows exactly reference. Max absolute
  32,000-logit independent error 2.063e-5 and actual [263,931] each.
  Exact dry-run estimate and explicitly retained protected weights. Real
  mixed Q2_K/Q6_K/Q4_0 across eleven tensors (six high precision and five
  Q8), actual 25,816,160-byte output, exact recipe lineage and independent
  packing, max logit error 1.538e-5, 18 strict refusals, original untouched.
  The bounded anchored ASCII regex subset is not full PCRE. Derived inputs
  are not publisher-original F32 weights; no quality or performance claim.
- Typed KV: 224 independently checked codec rows and 14 actual graph
  scenarios. All nine Tiny K/V combinations cross page boundary, full
  128-committed-position F16/F16, BF16/BF16, F16/BF16, and one-position case
  pass scoped F32 argmax/free-run gate; native compressed planes contain
  actual 16-bit data without F32 shadows (full Tiny bytes 884736 vs1769472,
  not OS RSS). **One Qwen mixed F16/BF16 case diverged**, max logit error
  0.4262; not promoted. Default F32 exact, actual cache continuation and
  wrong model/dtype guards. No Q4/Q8 runtime, recurrence or broader quality.
- Actual Linux CPU policy: disposable taskset restricted to CPU0 with
  native observed allowed affinity exactly [0], one logical core and
  ordinary exact generation unchanged. Unsupported CPU controls refuse;
  unavailable sysfs/cgroup/NUMA/physical/energy observations remain null.
- Actual native Qwen Responses/Messages SSE: both protocols two real streams,
  native/CLI/sync parity, exact vendor event sequencing, IDs/usage and EOS/
  length. Native first write 213–446ms before final sample, both deliberate
  disconnects stop 1/16, both disposable model-change cases protocol error
  without successful terminal. No nontext tool item or server-side state claim.
  Prior actual 40 synchronous Responses/Messages, 32 Chat sync and real Chat SSE regressions passed on the same integrated binary. Tiny interactive/presets independently requalified.

New targeted pinned mixed-model CI lane verifies the real conventional and
high-precision recipe proof with the existing official comparator and
test-only NumPy. Existing native and Qwen lanes rerun typed KV and CPU
topology, Qwen wire SSE and prior protocols. Hosted publication separate.

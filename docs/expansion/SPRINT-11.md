# Eleventh pass — installed client integration and dense numerical requalification

The optimized signed integer SIMD binary from tenth integration passed
the full original dense LFM2.5 quality gate: 5/5 measured exact BOS and
5/5 measured exact Hello token sequences, matching pinned official
llama.cpp b13368. Both warmups exact, immutable model identities. See
[raw receipt](../evidence/sprint-17-dense-five-pair.json). Fresh CLI vs
resident reference timing remains unmatched for this model; no speed claim.

The native BLOOD engine now has a thin standard-library Python client
wheel with zero dependencies, local executable wrapper and explicit
IPv4 loopback-only authenticated HTTP. This is an integration layer,
not a second engine. Actual wheel built and installed offline, exact
native tokenization/generation/artifact identity and ordinary raw/text
completion/SSE, error/authorization boundaries verified against real
TinyStories. Wheel includes Apache-2.0 license, no weights/native executable,
no network fallback. [Install commands](../../sdk/python/README.md) and
[receipt](../evidence/sprint-17-python-sdk.json). Four additional independent
client boundary tests (33 total Python tests) pass. C18-R3 accepted; broader
native model handles, full SDK parity and other client protocols tracked
separately.

A native versioned `altra support-matrix` JSON command now separates
verified installed, verified source/build, synthetic parity, compile-only,
experimental/partial, unsupported and hardware/access-blocked outcomes.
Individual records bind exact official model digest, architecture,
tokenizer, template, target, backend, operation, configured context
limit, arithmetic mode, evidence and explicit limitation. A configured
context is not evidence that the whole window was tested. Unknown
combinations remain unqualified, and registry inspection never asserts
current runtime hardware availability. Catalog and capability wording
now reflects proven narrow MoE/dense quality and cross-OS CPU runs rather
than stale pre-qualification status. C26-R2 accepted for this status
contract; wider registry coverage and generation from CI remain separate.

Actual post-SIMD [full official MoE requalification](https://github.com/MitulPM/ALTRA/actions/runs/52921086540)
passed both frozen prompts, 10/10 measured exact token sequences plus
warmups, unchanged official weights and exact registered arithmetic.
[Raw post-SIMD evidence](../evidence/sprint-17-moe-simd-five-pair.json).
Linux x64 and ARM64 tenth integration checks also passed. No matched
full-model speed gate inferred from elapsed CLI/HTTP timing.

Independent exact Q8 prefill optimization eliminates vocabulary projection
for nonterminal prompt positions only in the explicit resident Q8 raw
route with the exact verified TinyStories digest. All transformer layers,
KV updates, final normalization, activation and shape guards remain;
default CLI/OpenAI/SSE unchanged. [Actual full-model state witness](../evidence/sprint-17-prefill-state.json)
matches 9,732,096 KV values and 96,000 terminal logits bit-for-bit.
Frozen three-way benchmark 15/15 exact; short timing improvement overlaps
noise. Separate exploratory 43-token prompt on same resident CPU boundary
reduces paired median latency 43.74% (169.914 to 91.586 ms medians),
all 5 pairs exact; llama.cpp 41.067 ms. [Reproducible details](PREFILL-OPT-WITNESS.md).

**macOS recovery closed:** [actual hosted ARM64 run 52921086623](https://github.com/MitulPM/ALTRA/actions/runs/52921086623)
passed native link, native memory observation, exact eight-token TinyStories
generation, all three installed session regression proofs and 11/11 direct
host native tests. Admission bounds observed at installed proofs
527,269,888 / 525,893,632 / 526,336,000 bytes. No change to the existing
256 MiB headroom. Hardware acceleration and broader OS packages remain
unqualified.

Integrated native source check, **371/371 native BLOOD tests**, 33/33
independent Python tests, build, real default HTTP/text/SSE and installed
wheel workflow all pass. Final static Mac evidence-row update passed its
focused native registry regression. Acceptance ledger now records
4 accepted, 134 partial and 42 open compound bundles.

The integrated 43-token benchmark independently repeated all 5 exact
measured comparisons with the previous integrated binary and pinned
llama.cpp: 29.91% paired median reduction, with one slower individual
pair. This supports a bounded improvement with noisy host timings, not
an every-run speedup or competitor win. [Integrated receipt](../evidence/sprint-17-prefill-integrated.json).

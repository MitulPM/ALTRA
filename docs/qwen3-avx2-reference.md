# Explicit native Qwen3 AVX2 arithmetic candidate

The previous hosted exact comparator gate failed. Controlled independent
b13368 CPU DSO replay reproduced the complete hosted comparator 112 IDs
with Haswell AVX2 and hosted native 99 IDs (EOS) with Zen4. The difference
is numerical, not template or token identity. Two actual dual-DSO graph
traces (18-token batched prefill and frozen teacher-forced next-token
position) aligned 898 records each. First 19 selected layer-0 tensors,
including all Q/K/V projections, normalization and RoPE, were byte-exact.
The first differing selected tensor was the QK MUL_MAT; subsequent
attention softmax/value and feed-forward states differed. The frozen
teacher-forced logits favored 220 in Haswell and 30339 in Zen4.

The opt-in qwen3-reasoning-avx2 command uses separate native scalar lane
group arithmetic reflecting the Haswell AVX2/FMA reference order:
32-element FMA dot with four eight-lane groups, eight-lane softmax
reduction, padded value dot, and AVX2's different final exponential
fused scale/add for bounded SwiGLU. The source follows mathematical
behavior of pinned b13368 MIT ggml-cpu vec.h, vec.cpp and
simd-mappings.h. Actual independent exports checked six dot cases,
16 masked padded softmax vectors and 3,072 SiLU values; native
kernel tests use the exact observed outputs. Entire graph generation
still requires separate actual qualification; this is not an implicit
CPU dispatch, default change, arbitrary model support or hosted fix.
Exact official Qwen3 artifact, original RoPE, context512, fresh F32 KV,
CPU single-worker, no persistent cache and no hidden fallback. Any
unsupported extreme in the bounded exponential refuses.

Run tests/verify_qwen3_avx2_candidate.py with the exact new executable,
official model, retained hosted negative JSON, and separate controlled
DSO full replay JSON. The old ordinary reasoning route must still
match its previous native stream, and the candidate must independently
match the controlled Haswell stream before it is called qualified.
Failure remains visible; no threshold or historical gate relaxed.

**Actual final S58:** after separately measured full AVX2 exponent-range repair, the explicit native path reproduces all112 independently controlled Haswell IDs at the predeclared cap and the ordinary native path reproduces all99 Zen4 IDs including EOS. AVX2 answer remains incomplete at cap; ordinary answer correct. The historical automatic cross-backend comparator gate remains failed and no default change. See docs/evidence/sprint-58-final-avx2-matched.json and the initial refusal receipt.

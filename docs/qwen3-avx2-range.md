# Qwen3 explicit AVX2 measured extended exponential contract

Initial S58 native AVX2 candidate failed closed without output. The
ordinary native Zen4 sequence remained exact 99/99. The original
bounded ±80 helper intentionally refused extreme inputs and that
contract remains unchanged. A separately measured finite-domain
AVX2 exponential contract implements the pinned comparator's exact
scaling/saturation/subnormal branch. Inputs outside ±512 or nonfinite
refuse; genuine exponential positive infinity is accepted only as
an intermediate of a finite SwiGLU result, genuine underflow zero
is accepted. No numeric acceptance tolerance is relaxed.

Actual controlled Haswell Qwen3 traced the same 18 prompt IDs and
35 forced previous tokens, recording 4,506,624 full gate operands,
247 exceeding the old ±80 bound; first observed crossing in
batched prefill layer27 reached −166.04097. Visible QK score row
spread never exceeded80, max35.4339979. Final decisive raw logits
and greedy 220 matched the previous independently controlled
Haswell run. This explains why the original limited kernel contract
was insufficient for this model, not the exact failing native
stage (which initially lacked its own diagnostic).

Independent actual Haswell exported kernels validated 376 extreme
SiLU inputs and 24 unnormalized exponential outputs, including
subnormal output bits and genuine zero underflow across ±512;
BLOOD kernel regression tests reproduce exact digests or F32 bits.
The explicit AVX2 command alone uses the new measured contract,
and now supplies redacted position/layer/operation on failed
native steps while withholding buffered output. Existing old
bounded helper and all ordinary modes remain unchanged.

Compile tests/reference/qwen3_range_trace.c against the pinned
b13368 headers and official DSO libraries; execute it with exact
published Qwen3 model, explicit Haswell CPU DSO and new TSV path.
Redirect stdout to new JSON and use the independent reducer
tests/verify_qwen3_avx2_observed_range.py with --trace,
--final-logits and --output. Run the exported-kernel verifier
tests/verify_qwen3_avx2_extreme_exports.py with Haswell DSO path
and new receipt. Whole graph parity still requires actual candidate
test against the frozen controlled and hosted streams. Historical
initial native candidate and hosted failures remain recorded.

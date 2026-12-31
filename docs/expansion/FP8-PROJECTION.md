# Exact Qwen3 FP8 block-weight projection

Official Qwen/Qwen3-0.6B-FP8, Apache-2.0, immutable
`e5be08033360965ceca7b0ffd72d521a51331ce0`, LFS SHA
`0ea0df1b2e16e0039d33f7381a47a157735963ac201e9dc4780be174a2283510`
(1,062,975,744 bytes). Publisher config pins dynamic activation scheme,
E4M3 and [128,128] weight blocks. Exact 507 source roles include 196
F8_E4M3 matrices and corresponding BF16 inverse multipliers, 112
layer/q/k norms and three explicitly stored BF16 head/embedding/final
norm tensors. No inferred tie or activation quantization execution.

`fp8-inspect <header prefix> <config>` verifies exact official range
and all 507 roles. `fp8-sample <header prefix> <config> <weight range>
<scale range> <new partial.gguf>` verifies exact author layer0 K range
and emits 1,048,576 F32 values. `fp8-project <official full safetensors>
<publisher SHA> <config> <GGUF role> <new partial.gguf>` checks entire
original file before/after and exports any of the 196 exact projections.

Native E4M3FN finite decode (including signed zero and subnormals; rejects
NaNs), multiply by positive finite BF16 block weight scale, exact original
row order. Shared verified private no-replace publication and independent
readback. Independent NumPy numerical decomposition compares all F32
values; six refusals, untouched original. Hosted full-source projection
includes exact K and FFN down role. See primary
[vLLM block scaled dequantization](https://github.com/vllm-project/vllm/blob/main/vllm/model_executor/layers/quantization/utils/quant_utils.py).

No full model reconstruction or inference; whole F32 output with separate
BF16 heads exceeds existing 2GiB source-backed graph cap. No general
FP8 kernels, dynamic activation emulation, model quality or speed claim.
Third-party bitsandbytes derivatives remain separate from author-verified
artifacts.

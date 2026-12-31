# Exact publisher AWQ GEMM projection export

Official Qwen/Qwen2.5-0.5B-Instruct-AWQ, Apache-2.0, immutable revision
`db09cd27ead7fee40cdee309693cf83601b9c899`, LFS SHA-256
`c50d807b7bed7ff314308972e0f4bcf4e5a70bc60ad88fc7df53940831ed0c1b`,
730,652,248 bytes. Pinned config specifies GEMM, four bits, group128,
explicit zero points. Exact 627 stored tensor roles: 168 groups of
qweight/qzeros/scales and 123 unquantized F16 roles including the separately
stored lm_head and embedding (no inference tying claim).

`awq-inspect <header prefix> <config>` authenticates exact bounded ranges
and validates every role, dtype, shape and source extent.
`awq-sample <prefix> <config> <packed range> <scale range> <new partial.gguf>`
converts the exact publisher layer0 K projection (114,688 F32 values).
`awq-project <official full safetensors> <publisher SHA> <config> <GGUF role>
<new partial.gguf>` checks the entire publisher file before/after and
converts any of the 168 validated projection roles.

Native independent AWQ GEMM unpacking uses the published inverse lane order
[0,4,1,5,2,6,3,7] for both packed qweight and qzeros
([archived AutoAWQ packing conventions](https://github.com/casper-hansen/AutoAWQ/blob/main/awq/utils/packing_utils.py)).
Input-channel group indices are defined by group128. True asymmetric zero
nibbles subtract directly (no legacy GPTQ +1); exact positive finite half
scale produces F32 output in GGUF output-major order. Shared private atomic
publication verifies complete persisted payload before link, no overwrites,
symlink ancestors or unsafe execution. No model admission.

Independent Python NumPy oracle unpacks/reorders complete real selected
matrix and compares F32 payload byte-for-byte. Hosted lane downloads only
the exact official artifact and checks selected full-source K and FFN-down
projection outputs. Ranges are not full checkpoint authentication. No full
model construction/inference, generic AWQ/GPTQ, tokenizer execution,
bitsandbytes, FP8 or quality claim.

# Exact publisher GPTQ projection export (not full model inference)

Official Qwen/Qwen2.5-0.5B-Instruct-GPTQ-Int4, immutable revision
`c1da1a1c02295e216f275064b3df494628284359`, published LFS SHA
`44a35e86a46fe9735e3d8bc85a3c015a6d5d51dbf9917f907b18593dbe8bac3a`
(459,383,592 bytes). Exact config pins four-bit, symmetric, group128,
desc_act=false. 794 exact tensor roles: 168 packed linear sets (qweight,
qzeros, scales and g_idx), F16 tied embedding and 121 vectors.
The generic HF intake remains fail-closed for arbitrary quantized formats.

`gptq-inspect <official prefix> <official config>` verifies all roles,
shapes, type and complete header payload coverage. Prefix scope is not
full source authentication. `gptq-sample <prefix> <config> <packed range>
<scale range> <new partial.gguf>` explicitly authenticates exact immutable
publisher ranges for layer0 K projection and converts all 114,688 values.
`gptq-project <official full safetensors> <publisher SHA> <config>
<GGUF role> <new partial.gguf>` additionally authenticates retained full
file before and after, supports exact 168 projection roles with the same
verified layout and rejects unsupported group/zero/scale data.

The symmetric legacy GPTQ zero point is 8 encoded as nibble7; every
g_idx must match floor(input/128), positive finite half scales required.
Native F32 dequant multiplies original 4-bit integer difference by exact
F16 scale and transposes packed input-major into GGUF output-major matrix.
No Python model code, unsafe pickle, or remote code. Private no-overwrite
partial GGUF, explicit provenance, exact readback, no admission as
ordinary inference model. Independent NumPy checks all selected values.

No full model reconstruction, tokenizer conversion, whole-model inference,
arbitrary GPTQ, AWQ, bitsandbytes, FP8 or quality equivalence claimed.

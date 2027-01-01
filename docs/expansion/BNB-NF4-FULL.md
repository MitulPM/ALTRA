# Explicit complete NF4 checkpoint conversion

`nf4-convert-full <checkpoint> <owner SHA-256> <config> <tokenizer>
<tokenizer config> <new GGUF> <output cap>` converts a **complete local**
Qwen2.5-0.5B-Instruct-shaped bitsandbytes checkpoint into a standard GGUF.
`nf4-run-ids <checkpoint> <owner SHA-256> <config> <tokenizer>
<tokenizer config> <GGUF> <GGUF SHA-256> <context> <steps> <raw IDs...>`
independently reconstructs and verifies the entire output against that source
before entering the existing native scalar CPU graph. Context is bounded to
128 and generation to 16 tokens. The receipt always leaves publisher source
identity and generation qualification false: a caller digest establishes local
checkpoint identity, not how those weights were obtained.

Only the existing exact Apache-2.0 publisher config/tokenizer/template pins
from Qwen/Qwen2.5-0.5B-Instruct revision
`7ae557604adf67be50417f59c2c2f167def9a775` are accepted. Exactly 794 Safetensors
entries must cover every role: 168 projection matrices, each with its own U8
packed bytes, F32 absmax, exact F32 16-value quant_map and U8 packed JSON state;
121 original BF16 vector roles; and the original tied BF16 embedding. No
output head is fabricated. Every packed state must declare NF4, F32, block64
and the exact matrix shape, with no other fields. Quantizer output uses the
standard high nibble first layout. Scales must be finite and nonnegative;
negative zero, nonfinite reconstruction and nonfinite preserved BF16 are
rejected. Vectors expand losslessly to F32 and embedding bytes remain BF16.
The resulting GGUF has all 290 roles, 168 F32 projection matrices and exact
publisher tokenizer arrays and verbatim chat template.

The checkpoint cap is 600 MiB, header cap 256 KiB, output cap 2 GiB and largest
matrix reconstruction 4,358,144 F32 values. Source descriptors and identities
are retained/rechecked, output is private and independently reread against
source, and publication uses an atomic no-replace link after digest and inode
checks. No Python, bitsandbytes, Torch or quantizer dependency is introduced
in ALTRA. Ordinary Qwen model admission is unchanged; the new source-backed
entry point is explicit. The output scope is
`full-owner-pinned-nf4-f32-tied`; its source digest is the local quantized
checkpoint digest and its revision explicitly disclaims inferred publisher
provenance.

## Offline qualification

`tests/verify_bnb_full.py` starts with the **entire exact original publisher
BF16 Safetensors**, 988,097,824 bytes, SHA-256
`fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe`.
It derives every projection using official bitsandbytes 0.51.0 CPU
`quantize_nf4` (block64, F32 input, uint8 storage, statistics compression off),
using the existing hash-locked `tests/bnb-cpu-oracle-requirements.lock`
(Torch 2.16.0+cpu, Python 3.12). No remote code or model acquisition occurs in
the qualifier. The source weights, disposable checkpoint and GGUF remain
outside the repository.

For each matrix the qualifier checks official dequantization against independent
NumPy nibble/codepoint/absmax arithmetic, then checks every native output byte
against its expected per-role digest. Every preserved tensor is separately
bound to the original BF16 source. It verifies tokenizer arrays and the original
template, exercises actual semantically malformed complete checkpoints with
fresh matching caller digests, and runs three native raw greedy prompt pairs
against the existing exact b13368 llama.cpp comparator on the resulting GGUF.
The detailed receipt retains each role's original, official, independent and
native hashes without weight bytes. The final receipt remains `hold` unless
all native/reference pairs and unchanged-input checks pass.

With the locked oracle installed and exact local artifacts already supplied:

```sh
python tests/verify_bnb_full.py \
  --binary /absolute/altra --bundle /absolute/original-publisher-bundle \
  --server /absolute/pinned-b13368/llama-server \
  --work /absolute/new-private-work --output /absolute/new-receipt.json
```

This is a full **derived** NF4 checkpoint conversion, not an official publisher
NF4 release, direct packed NF4 inference, generic HF auto-loading, general
bitsandbytes support or a quantization-quality assessment. Int8, nested/double
quantization, FP4, F16/BF16 quantization state, different block sizes, other
architectures and full FP8 conversion remain held. C04-R4 remains partial.

## Actual baseline-bound result

At develop baseline `021eeaa52da968b12eeb8d18fdd27f6e79683b0e`, the complete
473,807,608-byte derived checkpoint converted to a 1,709,810,272-byte GGUF.
All 494,032,768 values across 290 roles passed the independent payload
checks; all 168 NF4 matrices matched official/independent/native reconstruction.
Fifteen refusals passed, and all three raw greedy pairs matched pinned
llama.cpp exactly: `[127514,481]`, `[12095,13]`, `[220,17]`. Original source,
derived checkpoint and output identity checks passed. See
[compact actual evidence](../evidence/bnb-nf4-full-native.json); its digest also
binds the separately delivered detailed per-role receipt. This qualifies this
exact derived whole-checkpoint route and keeps the broader requirement partial.

The existing official BF16 full-conversion qualifier also passed against the
same executable: all original payload/metadata checks, eight refusals and
three native/reference raw greedy pairs. The optional test-only dependency
lock was reused without adding dependencies. BLOOD 0.0.28 check/build and the
focused native and VM NF4 test passed. Exact compiler/archive/wheel identities
and limits are retained in the compact evidence.

The integrated hosted independent test uses `tests/verify_bnb_full.py ... --source-revision <exact checkout SHA>` and retains its own complete per-tensor receipt. The separately verified worker receipt identifies prior baseline/build; no exact integrated result inferred until this hosted witness completes.

Actual [integrated S79 hosted run](https://github.com/MitulPM/ALTRA/actions/runs/53183220647) independently verified complete derived official NF4 conversion, all 494,032,768 values exact across290 roles, official CPU and independent reference, six generated native/reference IDs exact,15 refusals and source unchanged. [Receipt](../evidence/bnb-nf4-full-s79-hosted.json). Whole FP8, generic/nested/FP4/int8 and publisher NF4 release remain outside this scope.

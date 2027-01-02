# GGUF byte order

Direct generation admits only validated little-endian GGUF v2/v3. Structural
inspection can additionally read v3 big-endian data and reports byte order;
legacy v1 and old GGML are refused. No silent conversion or old-format loading.

Explicit normalization is available for conventional **single-file v3 BE**
containers with known endian wire types:

```sh
altra convert-gguf-endian /absolute/source-be.gguf /private/new-le.gguf \
  EXPECTED_SOURCE_SHA256 MAX_OUTPUT_BYTES
```

Supply a trusted exact input digest and maximum new file bytes. Output is the
same length as the source; new file publication is atomic no-replace after
independent full readback, source rehash, and verification of every payload
span by reversing the converted bytes back to the original. Unknown types,
versions, malformed headers, shared/symbolic destinations, mismatched source
identities, insufficient budget/observed space, and existing outputs are
refused. A fresh mode-0600 sibling temporary is used; an interrupted operation
cannot publish partial output. Existing Linux space checking requires the full
copy plus 64 MiB reserve and fails closed when unavailable. It is an observation,
not an exclusive disk reservation. No source file is opened for writing.

All valid typed metadata values, nested arrays, string bytes, tensor names,
shapes, alignment, physical tensor ordering, inter-tensor gaps and trailing
bytes are preserved. Numeric field widths are reversed **bitwise**, including
NaNs and negative zero. Packed quantized payloads reverse only their documented
multibyte fields; byte/nibble arrays never undergo an indiscriminate reversal.
The explicit allowlist follows pinned llama.cpp b13368:

- F32, F16, F64, BF16; I8, I16, I32, I64.
- Q4_0, Q4_1, Q5_0, Q5_1, Q8_0, Q2_K, Q3_K, Q4_K, Q5_K, Q6_K.
- IQ4_NL, IQ4_XS, TQ1_0, TQ2_0, Q1_0, Q2_0, MXFP4, NVFP4, F8_E4M3, PTQ1_0.

Other recognized container types, including Q8_1/Q8_K and unqualified IQ
variants, are refused rather than guessed. A normalized file is not proof of
inference compatibility; ordinary graph/digest/type admission still applies.
The explicit v2 little-endian migration is:

```sh
altra upgrade-gguf-v2 /absolute/source-v2.gguf /private/new-v3.gguf \
  EXPECTED_SOURCE_SHA256 MAX_OUTPUT_BYTES
```

The supported conventional v2 and v3 little-endian layouts share the same
field widths. Only the version word is changed after both headers independently
validate; the staged output is read back in full, compared against every source
byte with the version restored, and published using the same no-replace
transaction. Neither tensor format conversion nor semantic generation admission
is implied. [Pinned upstream GGUF parser](https://github.com/ggml-org/llama.cpp/blob/c27251e0be69269a3b3fd356f7148fbb5df51bf7/ggml/src/gguf.cpp)
also refuses v1; no guessed legacy GGML/v1 migrations.

BE runtime execution, split-BE normalization, v2 BE, older legacy formats, and
unlisted endian wire types are not claimed. The test derives BE and v2 copies from a pinned
publisher LE TinyStories model; these are **not independently published BE/v2
models**. Separate patterned synthetic containers establish all allowlisted
wire fields, not whole-model inference with those other quant types.

Primary source references at b13368:

- [GGUF endian converter](https://github.com/ggml-org/llama.cpp/blob/b13368/gguf-py/gguf/scripts/gguf_convert_endian.py), blob `c8d14b1fce568f53dbf8901278a2fac2f5c5a0e2`.
- [Quantized endian fields](https://github.com/ggml-org/llama.cpp/blob/b13368/gguf-py/gguf/quants.py), blob `4d0159af46d68f2f9e083156b51e4c1f9a42a1ba`.
- [Wire type IDs](https://github.com/ggml-org/llama.cpp/blob/b13368/gguf-py/gguf/constants.py), blob `e84fedfad5749a263625fa6ad87c9416a2a24371`.
- [Packed block layout definitions](https://github.com/ggml-org/llama.cpp/blob/b13368/ggml/src/ggml-common.h), blob `45fceebe2ac5e26f928aec12bb4849c4033ba1fb`.

The conversion path is independently implemented in BLOOD. Python is used only
for independent fixture transformation and verification.

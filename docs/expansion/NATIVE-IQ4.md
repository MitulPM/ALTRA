# Actual native IQ4 bulk encoder and calibrated recipe (C02-R3 partial)

The two real wire codes IQ4_NL (20: 32 values/18 bytes) and IQ4_XS
(23: 256 values/136 bytes) use a native BLOOD scalar implementation of
pinned llama.cpp b13368 bulk quantization conventions. The nonlinear
codebook, signed scale initialization, finite weighted least-squares
candidate search, 6-bit grouped scale encoding and packed nibbles are
defined separately from recipe labels. Reference:
[official b13368 ggml-quants.c](https://github.com/ggml-org/llama.cpp/blob/b13368/ggml/src/ggml-quants.c)
(MIT, retained docs/licenses/llama.cpp-MIT.txt). The implementation
independently expresses the mathematical fit; it does not load the
upstream quantizer into ALTRA.

The public quantize-row uses the bulk ntry=7 IQ4 convention, not the
distinct IQ4_NL ntry=-1 reference-row interface. The frozen C ABI v1 IQ4
flags and encoder refusal remain decode-only for older consumers.

The explicit quantize-iq4-importance INPUT OUTPUT SHA allow-lossy 20|23
MATRIX MATRIX_SHA requires exact official Tiny Q8 source identity and an
owner-pinned actual calibration matrix (six FFN-down roles ×768 columns).
The immutable normalized measured F32 weights are passed to the native
fit for all six selected projections. Output is a mixed-precision derived
model; the other 51 tensors are preserved, source/recipe/calibration/weight
digests retained, and publication remains atomic/no-replace. Generic
unweighted conversion of IQ4 is scoped to the same six logical Q8 FFN-down
roles; incompatible role/shape/source fails. No automatic conversion or
source mutation.

The independent test checks all 1,728 selected rows per format byte-for-byte
against the pinned official GGML bulk quantizer using exact native measured
weights, then all decoded row digests, real native full graph logits and
tokens against independent decoded math. It also tests patterned unweighted
rows, actual weighted-vs-flat output differences, wrong digest/role/shape
and no-overwrite refusal. Two native isolated unit tests use four externally
recorded official weighted/unweighted pattern hashes.

This is not an official Q4_K_M-imatrix/UD recipe, universal IQ encoding,
semantic improvement, or physical backend qualification. IQ1/2/3 encoders
and UD variants remain held.

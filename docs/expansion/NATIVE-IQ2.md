# Native IQ2 family scoped weighted encoders

Three independent native BLOOD IQ2 encoders target the exact pinned GGML
wire layouts IQ2_XXS (16), IQ2_XS (17), IQ2_S (22); format constants and
decoder convention are described by
[ggml-quants.c b13368](https://github.com/ggml-org/llama.cpp/blob/b13368/ggml/src/ggml-quants.c)
(MIT; retained notice). This is an ALTRA coordinate fit, not a port of
upstream search or asserted identical packs.

The fit uses actual calibrated positive weights to select magnitude vectors
from the fixed 256/512/1024 grids. IQ2_XXS and IQ2_XS enforce the even-parity
compressed sign mask by jointly choosing the candidate vector and least
weighted sign mismatch if necessary; IQ2_S permits all 256 sign masks.
Group scales are fitted then quantized to actual stored FP16 shared base
and odd scale coefficient. Stable lowest-index tie breaking, explicit
nonfinite and malformed input refusal.

- `quantize-row <16|17|22> <256 finite floats>`: unweighted deterministic block.
- `quantize-iq2-importance <official Tiny> <new output> <trusted model SHA>
  allow-lossy <16|17|22> <matrix> <matrix SHA>`: exact source-bound native
  calibration over six eligible Tiny FFN-down roles. 51 other tensors
  preserved. Explicit lossy authority, private atomic verified new artifact.
- General explicit code16/17/22 requantization remains bounded to the same
  Tiny FFN-down source geometry. Frozen C ABI v1 stays decode-only.

Independent qualification obtains each public format grid via actual pinned
GGML decoder, compares four unweighted blocks (including odd sign parity)
and 54 weighted packs per format, checks all 1,728 real selected decoded
rows per format, independently evaluates derived model logits and greedy IDs.
One disposable model at a time. Reports native vs upstream weighted
reconstruction error rather than asserting upstream search equivalence,
quality superiority or speed. No IQ1, IQ3_XXS encoding or official UD recipe
claim.

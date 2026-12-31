# Native remaining IQ1 / IQ3_XXS weighted encoders

Independent native BLOOD coordinate fit for IQ3_XXS (18), IQ1_S (19),
IQ1_M (29). The fixed format grid and wire layout are from
[ggml-quants.c b13368](https://github.com/ggml-org/llama.cpp/blob/b13368/ggml/src/ggml-quants.c)
(MIT; retained notice). Search is ALTRA's, not claimed byte-equivalent
to the upstream bulk encoder.

- IQ3_XXS: jointly choose two four-coordinate grid entries and compressed
  even-parity sign mask. Consider best natural and minimum weighted
  single-flip choice in each half, use lowest total residual.
- IQ1_S: shared ±1/8 trinary-grid offset per 32 values, optimize each
  eight-vector conditional on shared offset.
- IQ1_M: independent ±1/8 offset per eight values, scale per 16 values,
  actual IEEE FP16 base split across four exact high nibbles.
- Fit group scales, quantize to actual stored FP16 and nearest permitted
  odd coefficient, repeat final weighted nearest-grid assignment. Stable
  ties and strict finite/bounded input. No implicit fallback.

`quantize-row <18|19|29> <256 finite floats>` is explicit unweighted block
encoding. `quantize-iq13-importance <official Tiny> <new output>
<trusted source SHA> allow-lossy <18|19|29> <matrix> <matrix SHA>`
converts six selected actual Tiny FFN-down weights from source-bound
calibration, leaves 51 other tensor payloads unchanged, verifies private
atomic publication and source identity; frozen C ABI v1 remains decode-only.
Explicit requantization also limited to the exact tested Tiny geometry.

Independent witness extracts all exact grids from actual pinned GGML
dequantization and compares 4 unweighted cases (including odd signs),
54 weighted algorithm packs and 1,728 complete decoded rows per format.
Independently compute entire model logits/IDs, unchanged weights, and
real native vs upstream weighted reconstruction losses. No semantic quality
or speed claim. Official UD recipes and generalized mixed model scopes
remain outside this evidence even after all nine IQ wire encoders qualify.

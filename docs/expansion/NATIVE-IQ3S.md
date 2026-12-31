# Native IQ3_S scoped weighted encoder

ALTRA's BLOOD encoder uses the pinned GGML IQ3_S (code21) 256-element,
110-byte wire layout and 512-grid format constants; see upstream
[ggml-quants.c b13368](https://github.com/ggml-org/llama.cpp/blob/b13368/ggml/src/ggml-quants.c)
and the redistributed MIT notices. This independently written coordinate
fit is **not** claimed to be the exact upstream quantize_chunk search.

It fits eight 32-value group scales with positive calibration weights,
uses the actual stored IEEE FP16 shared scale and nearest odd group
coefficients, and chooses each four-value grid vector by weighted squared
error with a stable lowest-index tie. Every sign bit is preserved. Input
bounds reject nonfinite data, invalid weights, wrong block geometry and
unrepresentable FP16 scaling.

- `quantize-row 21 <256 finite floats>`: deterministic unweighted block.
- `quantize-iq3s-importance <official Tiny> <new output> <trusted model SHA>
  allow-lossy 21 <matrix> <matrix SHA>`: source-bound actual calibration,
  six exact Tiny FFN-down roles; 51 other roles unchanged. Private atomic
  publication and independent native readback, source preserved.
- General requantization with explicit code21 selectors remains restricted
  to the same eligible Tiny FFN-down geometry, not all architectures.
- Frozen C ABI v1 remains decode-only; no unannounced capability changes.

The independent hosted witness obtains the exact 512-point grid from
pinned GGML dequantization, compares patterned unweighted packs and
54 selected weighted algorithm blocks, checks all 1,728 native packed
rows/decoded hashes, preserves every other tensor, and independently
evaluates the whole derived graph and greedy IDs. It records ALTRA and
upstream's actual weighted reconstruction error for each selected tensor;
no quality or performance superiority is asserted, and this is not an
official UD recipe. IQ1 and IQ2, IQ3_XXS encoding and broader model recipes
remain held. Source-level compilation alone does not establish acceptance.

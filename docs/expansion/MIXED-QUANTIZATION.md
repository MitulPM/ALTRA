# Conventional model weight quantization: exact scoped proof

The native ordinary `quantize` / `requantize-gguf` command accepts explicit regular absolute local GGUF input, trusted SHA256, new output, one supported type code and `allow-lossy`. Its supported model-weight source types are F32, F16, BF16 and Q8_0. Selected source rows must be smaller in the target and have compatible block width; supported targets are Q4_0 (2), Q4_1 (3), Q5_0 (6), Q5_1 (7), Q8_0 (8, high precision input), Q2_K (10), Q3_K (11), Q4_K (12), Q5_K (13), Q6_K (14). The explicit opt-in applies to all conversions, including existing Q8 re-quantization. Result reports separately counts of high precision and requantized selected tensors. Model source identity, exact encoded bytes, unselected tensor bytes, and durable private no-replace output are checked.

```
altra quantize-plan /private/source.gguf <trusted SHA> 12 allow-lossy blk.0.ffn_down.weight
altra quantize /private/source.gguf /private/new.gguf <trusted SHA> 12 allow-lossy blk.0.ffn_down.weight
```

The plan computes exact output file bytes (header/alignment included), target/source role bytes and selections using the same graph-independent conversion planner; validates entire source identity, writes no payload or destination. Exact role selectors retain all other tensors, including output and embeddings; norms/embeddings/biases and incompatible block widths cannot be forced via selector. `all-linear` remains strict rather than silently skipping incompatible selected shapes; choose exact eligible names. Explicit mixed recipes use bounded full-match anchored tensor-name regexes and retain overrides:

```
altra quantize-mixed-plan /private/source.gguf <trusted SHA> allow-lossy '10:^blk\.[0-2]\.ffn_down\.weight$' '14:^blk\.[3-5]\.ffn_down\.weight$'
altra quantize-mixed /private/source.gguf /private/mixed.gguf <trusted SHA> allow-lossy '10:^blk\.[0-2]\.ffn_down\.weight$' '14:^blk\.[3-5]\.ffn_down\.weight$'
```

Rules not matching any tensor, overlap of two quantization rules, protected/incompatible selected roles or syntax outside the documented bounded ASCII subset refuse instead of silently substituting. Unmatched tensors retain exact bytes. `keep:^output\.weight$` explicitly overrides a matched quantization rule for output; no rule can force an incompatible or protected role. Regex supports literals, escaped punctuation, wildcard dot, positive character classes/ranges, and `?`, `*`, `+` repetitions. It is a deterministic full-match DP, not PCRE (no groups, alternatives, backreferences, lookaround or counted repeats); 32 rules, 256 pattern bytes, 512 name bytes, 4096 tensors and aggregate 64M transition budget. Mixed recipe metadata includes a digest of the exact complete ordered tensor-role plan instead of a false global type. Importance/calibration recipes, broad architecture/role qualification and GPU/different backend proof remain separate.

Q8_1 and Q8_K are native intermediate/activation row codecs; GGML reference has row encoder for both, but they are deliberately refused as executable GGUF weight targets. Neither is misrepresented as a qualified model-weight recipe. Q8_0 native whole-model CPU evidence exists independently.

Two independent Python verification entry points use a specifically pinned official b13368 Linux libggml-base (test-only, never engine dependency):
- `tests/verify_whole_model_quantization.py`: actual nine mixed TinyStories derived whole models, all six FFN-down roles (K width 768), extra Q projection roles for baseline 32-wide types, complete reference-packed byte comparison, every unchanged tensor exact, 32,000 native logits and actual generated IDs compared with independent NumPy model. Direct Q8_1/Q8_K row checks use actual source values; model-weight role misuse explicitly refused.
- `tests/verify_high_precision_quantization.py`: actual GGUF with six FFN-down roles derived independently from original Q8 into F32/F16/BF16 (two each), ten native weight recipes, exact plan/file size and complete official reference-packing comparison, actual generic model generation/logits versus independent NumPy. These are derived high-precision representations of publisher Q8 values, not publisher F32 weights or an assertion of unchanged model quality.

Both require `--altra <actual native binary> --tiny <pinned TinyStories> --reference-library <official b13368 libggml-base> --reference-sha <trusted library SHA256>`. The tested local official library SHA is `7fa0705384a118153ba04a9d8a4c46dc340b3acf18a562fa846df1e0853c2157`. No network/model download, no benchmark, no blanket unsupported layout/device quality claim. Temporary models are removed one at a time; the publisher original is rehashed.

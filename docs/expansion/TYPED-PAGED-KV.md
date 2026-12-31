# Explicit typed paged F16/BF16 KV reference lanes

Ordinary generation, serving, and existing prefix caches remain F32. These bounded explicit commands use the exact TinyStories Q8_0 scalar reference or pinned Qwen2.5 Q8_0 q8zen4 CPU graph, context 1–128, up to 16 decoded tokens, with separately selected K/V dtypes `f32`, `f16`, `bf16`:

```sh
altra llama-kv-run-ids MODEL TRUSTED_SHA 33 3 f16 bf16 1 306 1724
altra llama-kv-compare MODEL TRUSTED_SHA 33 3 f16 bf16 1 306 1724
```

Actual pages contain separate F32 or u16 planes; a compressed plane has no retained F32 shadow. Finite F32 writes use the existing IEEE round-to-nearest-even codec; attention reads decode only the needed row into temporary F32 scratch and maintain existing causal attention order. No claim of speedup. Payload bytes are measured by actual vector lengths and independently checked against page/dimension arithmetic; workspace admission remains conservatively F32 (comparison additionally reserves both live states and prefix-copy witness). No OS RSS or GPU memory-saving claim.

The standalone run generates actual typed greedy output. The compare path executes F32 and typed graph states on identical prompt and teacher-forced baseline decode tokens, records every prefill/decode argmax pair and max absolute logit error. The independent verification then checks free-running typed output against the F32 baseline. Exact argmax is the bounded token-quality gate, **not** broad numerical/model qualification; any divergent positions remain explicit. An actual typed prefix copy checks next-step F32 logit bits, unchanged encoded payload size, wrong dtype copy refusal and changed model identity refusal before state mutation. This is native paged causal dense attention, not general attention mask support or recurrent/SSM state.

`kv-precision-codec f16|bf16 <decimal FP32 bit words...>` is a bounded diagnostic calling the exact graph KV codec. Python independent IEEE half and BF16 integer rounding oracles exercise signed zero, subnormal/tie and finite extremes; overflow/nonfinite refuses.

All alternate dtype paths remain explicit experimental until the exact per-model/dtype/context evidence is reviewed. No generalized full model family, long Qwen context, Q4/Q8 compressed runtime, general masks, recurrence or physical-device qualification. Existing LFM Q4/Q8 diagnostic remains distinct; C09-R2/C09-R6 cannot be globally promoted solely from these narrow lanes.

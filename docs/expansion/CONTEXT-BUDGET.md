# Exact artifact context budget and original RoPE policy

The native CPU-only planning command is:

`altra context-budget /absolute/model.gguf TRUSTED_SHA q8zen4 256 144 1 original`

Arguments are exact local pinned GGUF path and trusted digest, explicit
arithmetic mode, requested context, actual prompt token count, maximum
output and RoPE policy (none or original, equivalent unscaled execution).
It refuses unsupported scaling before opening any path. Exact graph
metadata and tensor roles must preflight; model-specific metadata RoPE
scaling other than none/factor 1 refuses. Full artifact identity is
verified without a model mapping. No alternative quantization or offload
is chosen automatically.

The receipt distinguishes the declared model context from the engine/mode
cap and actual observed host RAM upper bound. It uses the same native
resource plan as resource-estimate and a bounded monotone search for the
maximum fitting context, including FP32 KV, recurrent state, scratch,
weight mapping (or conservative streamed-expert reserve) and host headroom.
Swap is not admission memory. Unknown available RAM refuses. Tiny's state
allocation remains fixed at 128 even for a smaller logical request;
Dense compat is capped at 128, other admitted dense modes and decoder-only
at the engine cap 8192 or narrower model/state budget, and the separate
MoE compat path caps 4096. Model metadata longer than these limits is not
a claim of executable context.

Ordinary generate explicitly checks prompt count plus maximum output
against requested context. The conservative ordinary contract includes
the last output slot even when it needn't be fed back; legacy raw entry
points retain their documented separate boundaries. A smaller requested
context never silently truncates, shifts or resets input. Tiny/Dense
ordinary generate now repeats their header semantic validation before
mapping weights; decoder-only graph preflight already did so. Runtime
allocation and exact arithmetic eligibility still govern execution.

The estimated maximum fitting context is not a long-context retrieval,
numerical-quality, timing or physical GPU guarantee. A generation request
must still use its exact artifact and normal runtime admission. No
unsupported RoPE extrapolation or long-context variant is claimed.

Run `python3 tests/verify_context_budget.py /absolute/altra --tiny /exact/tiny.gguf --qwen /exact/qwen.gguf --smol /exact/smol.gguf --dense /exact/lfm.gguf`
for actual artifact fit math, larger raw token streams with repetition and
distinct model-tokenized IDs, default vs explicit context and input-source
parity, actual active runtime context and KV allocation, smaller-context
and model cap refusal, changed weights/unsupported RoPE refusal, and
separate bounded dense compat execution. Omit unavailable model
arguments; evidence lists only actual exercised profiles.

S73 adds an explicit pinned Qwen 768/736/32 HTTP profile (`serve-local-qwen-api-context-prefill`), which skips the output-head projection only at nonterminal prefill positions. The terminal logits and complete initialized KV state must match the same arithmetic full-head profile. The original ordinary profile and 90-second inference deadline are unchanged. A separate actual 481-token public synthetic test compares complete KV/first logits/one generated token and actual HTTP text, usage, and exact skip count, while refusing an over-limit message. This is a bounded test of native prefill execution; it does not imply successful OpenCode integration or automatically promote the profile.

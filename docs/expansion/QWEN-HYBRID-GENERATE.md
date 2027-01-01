# Qwen2.5 explicit hybrid generation candidate

Same ordinary explicit `generate --backend opencl --device gpu` route and
caps as the [LFM hybrid candidate](HYBRID-GENERATE.md), now with the exact
publisher Qwen2.5-0.5B-Instruct Q8_0 GGUF only:

- SHA256: `ca59ca7f13d0e15a8cfa77bd17e65d24f6844b554a7b6c12e07a5f89ff76844e`
- Publisher: Qwen/Qwen2.5-0.5B-Instruct-GGUF revision
  `9217f5db79a29953eb74d5343926648285ec7e67`; 675710816 bytes
- Context up to 128, 1–32 output tokens, raw IDs <151936; `151643` is a
  suitable first raw test token. F32 KV and scalar activation arithmetic.
- 169 validated Q8 projection roles (24 layers × seven projections and
  untied output head); embedding lookup, norm, QKV bias, RoPE, GQA attention,
  KV state, residual and SwiGLU remain the same native scalar CPU graph.
- A pure CPU projection callback keeps existing CPU callers capability-free;
  only the candidate constructs the bounded OpenCL runtime. No actual GPU
  operation occurs in the ordinary CPU, mask, trace or comparator paths.
- Source identity is streamed through a retained no-follow descriptor
  before mapping and revalidated by ordinary mapped compile. All IDs remain
  buffered until final retained-source verification passes.
- The first actual complete mixed decoder step must have all 151936 logits
  bit-identical to scalar CPU and identical raw allocated KV payload SHA.
  Both CPU and device rows must be positive and fallback zero. No claim of
  equivalence for arbitrary later steps, model families or arithmetic.

For a no-device witness, the existing `verify_hybrid_generate_refusals.py`
also exercises an exact-size Qwen sparse counterfeit with zero open/access
events. For an independent CPU regression, run
`verify_qwen_hybrid_cpu_regression.py` with the prior S88 binary, exact integrated
candidate and official model. This checks full printed logits for one- and
two-token prompts and ordinary generated IDs against the previous native build.

Physical laptop qualification remains separate: on independently identified
hardware, run the same command with Qwen pin and exact caps. Compare the
ordinary scalar CPU output for at least three held-out prompts across stream
serial/overlap and resident serial/overlap; preserve all complete first-step
logit/KV hashes, row/event/reuse/transfer counts, exact model+binary identities,
memory admission/observed peak, cold vs warm timing, power and thermal limits.
Timing claims require matched repeatable improvements; unsupported counters stay
unknown. Do not label software CPU ICD as physical device or qualify UMA merely
from declared capacity. No automatic policy promotion.

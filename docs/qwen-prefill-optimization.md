# Qwen2 explicit nonterminal output-projection skipping

Ordinary typed chat previously evaluated the 151,936-token vocabulary
projection after every prompt token, then discarded all but the last
logits. This explicitly opt-in candidate executes the same Q8 Zen4
transformer layers, native paged K/V and final sampling, while skipping
final norm and output projection only after nonterminal teacher-forced
prompt tokens. No required K/V operation is skipped, and model identity
is checked before and after each step. Full final logits and all subsequent
autoregressive decode logits are still computed normally.

Use q8zen4-measure as the unchanged arithmetic baseline and q8zen4-prefill
as the candidate in qwen-chat or qwen-chat-ids.
Both are restricted to the existing exact Qwen2 published model,
context<=384 and fresh F32 K/V state. They report the actual first-logit
and full packed KV digests, skipped count and internal prompt prefill
time; receipt export and decoding are not counted as prefill. Ordinary
q8zen4 and other modes remain unchanged. This is an optimization
experiment, not a new quality mode or a claim about the previous
retrieval/LP failures.

The independent witness tests/verify_qwen_prefill_optimization.py runs
two samples per mode and predeclared task, alternating execution order.
It requires byte-identical complete first-logit and KV digest, every
emitted output token and final position/finish condition before
reporting paired timing. Actual speed claims are limited to this
host/run, not laptop/GPU or comparator throughput.

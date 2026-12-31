# Explicit Qwen2 comparator SwiGLU arithmetic experiment

For the exact published Qwen2.5-0.5B-Instruct Q8 artifact, the existing
`q8zen4` decoder uses libm scalar exp for feed-forward SwiGLU. On the
pinned independent llama.cpp b13368 CPU Zen4 backend callback, 24 layers
and four actual serial positions (151644, 8948, 198, 5598) provided
466,944 gate/up/SwiGLU outputs. Evaluating the same recorded gate/up
operands independently, the scalar libm expression matched 324,521
while the previously verified native polynomial arithmetic matched
466,944 exactly; all fell inside its admitted range. Representative
actual vectors are frozen in BLOOD native tests.

The new ordinary typed-chat diagnostic `q8serial-swiglu` is separately
opt-in on `qwen-chat` and `qwen-chat-ids`. It requires the exact admitted
Qwen2 publisher artifact, original RoPE, F32 K/V, fresh ephemeral state,
single CPU worker and context at most 384. It uses the existing bounded
native comparator polynomial for SwiGLU only. Nonfinite or extreme
values refuse rather than falling back. Existing `q8zen4` graph,
old precision receipts, default mode and all serving profiles remain
unchanged. This is not a claim of whole-graph bit-exactness, broader
model quality, restored retrieval, or speed until actual independent
comparison has passed. Frozen retrieval and log-probability failures
must remain in the evidence ledger.

The independent representative witness is
`tests/verify_qwen_task_quality.py --task-id retrieval --mode q8serial-swiglu`.

For reproduction, compile the independent test consumer
`tests/reference/qwen_serial_swiglu_trace.c` against the pinned b13368
headers and official CPU DSOs (test only, not linked into ALTRA). Verify
the published Qwen artifact SHA first; run the consumer with
`/absolute/official-qwen.gguf /new/trace.tsv`, from the official comparator
binary directory to resolve backend plugins. Then execute
`python3 tests/verify_qwen_serial_swiglu_trace.py /new/trace.tsv /new/receipt.json`.
This requires NumPy for independent arithmetic and libm on Linux; the
script checks the exact 96 layer/position records and all 466,944 values.

**Actual integrated S54 result:** the frozen 292-token retrieval still returned 167 rather than the independent correct 726, both EOS. Correcting the isolated SwiGLU operator alone does not establish whole-graph parity. The existing explicitly selected q8compat path returned 726 with exact emitted IDs on S53. The new mode is diagnostic only, not a default or a quality promotion.
